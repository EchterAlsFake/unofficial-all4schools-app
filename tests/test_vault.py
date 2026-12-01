import asyncio
from base64 import b64decode

from PySide6.QtCore import QSettings
import pytest

from all4schools.app import AppState
from all4schools.biometrics import BiometricError, BiometricVault, Result
from all4schools.portal import AuthenticationRejected
from all4schools.schools import LEGACY_PORTAL
from all4schools.student import DemoProvider
from all4schools.vault import CredentialVault, VaultUnlockError, unlock_secret_problem


USERNAME = "student@example.test"
PASSWORD = "school password with a trailing space "
PASSPHRASE = "glass river fern orbit"
PIN = "04286195"


def test_vault_rejects_wrong_passphrases_and_tampered_files(tmp_path):
    vault = CredentialVault(tmp_path / "credentials" / "school-account.vault")
    encrypted = vault.encrypt(USERNAME, PASSWORD, PASSPHRASE)
    assert encrypted != vault.encrypt(USERNAME, PASSWORD, PASSPHRASE)
    assert all(secret.encode() not in encrypted for secret in (USERNAME, PASSWORD, PASSPHRASE))
    vault.save(encrypted)
    assert vault.unlock(PASSPHRASE) == (USERNAME, PASSWORD)
    with pytest.raises(VaultUnlockError):
        vault.unlock("wrong passphrase")
    with pytest.raises(ValueError):
        vault.encrypt(USERNAME, PASSWORD, "123456789012345")
    vault.save(encrypted[:-1] + bytes([encrypted[-1] ^ 1]))
    with pytest.raises(VaultUnlockError):
        vault.unlock(PASSPHRASE)


def test_vault_opens_a_passphrase_file_created_by_the_original_format(tmp_path):
    vault = CredentialVault(tmp_path / "saved.vault")
    # Fixed version 1 fixture produced with the original Argon2id profile.
    vault.path.write_bytes(b64decode(
        "U2NodWxwbGFuIGNyZWRlbnRpYWxzAQABAgMEBQYHCAkKCwwNDg8QERITFBUWFxgZGhsyX8UT/VuEGnAxl6v"
        "QMRm5fsutbZ9KbEVzabE5UgWwPaDjJ787ua6AngIPdHZiJ2m/ziX91rTRpeiSQ7QA/YhaHHogNagSIx25AZSmpSVRdMgV"
    ))
    assert vault.unlock(PASSPHRASE) == (USERNAME, PASSWORD)


def test_pin_enrollment_requires_eight_digits_and_rejects_obvious_patterns():
    assert unlock_secret_problem(PIN) == ""
    for pin in ("1234567", "123456789", "1234 6789", "١٢٣٤٥٦٧٨"):
        assert unlock_secret_problem(pin) == "pinFormat"
    for pin in ("00000000", "12341234", "12121212", "12345678", "10987654"):
        assert unlock_secret_problem(pin) == "predictablePin"


@pytest.mark.parametrize(("secret", "wrong_secret", "version"), [
    (PASSPHRASE, "wrong passphrase", b"\x01"),
    (PIN, "04286196", b"\x02"),
], ids=["passphrase", "pin"])
async def test_saved_sign_in_is_opt_in_and_unlocks_through_the_portal(tmp_path, secret, wrong_secret, version):
    vault = CredentialVault(tmp_path / "credentials" / "school-account.vault")
    settings = QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat)
    requests = []

    async def authenticate(origin, username, password):
        assert origin == LEGACY_PORTAL
        requests.append((username, password))
        if (username, password) != (USERNAME, PASSWORD):
            raise AuthenticationRejected
        return DemoProvider()

    state = AppState(DemoProvider(), settings, authenticate=authenticate, vault=vault)
    assert state.selectSchool(LEGACY_PORTAL)
    state.signIn(USERNAME, PASSWORD)
    await state._tasks["login"]
    assert state.offerSavedLogin and not state.onboardingBiometrics and not state.hasProvider
    state.skipSavedLogin()
    assert state.hasProvider and not state.savedLogin
    state.signOut()

    state.signIn(USERNAME, "wrong")
    await state._tasks["login"]
    assert not state.offerSavedLogin and not state.hasProvider and not vault.exists
    state.signIn(f" {USERNAME} ", PASSWORD)
    await state._tasks["login"]
    assert state.offerSavedLogin and not state.savedLogin
    state.saveLogin(secret, False)
    await state._tasks["login"]
    assert not state.offerSavedLogin and state.savedLogin and state.hasProvider
    assert vault.path.read_bytes().startswith(b"Schulplan credentials" + version)
    assert settings.allKeys() == ["school/portal"]
    await state.close()

    restored = AppState(DemoProvider(), settings, authenticate=authenticate, vault=CredentialVault(vault.path))
    assert restored.savedLogin and not restored.hasProvider
    previous_requests = len(requests)
    restored.unlockLogin(wrong_secret)
    await restored._tasks["login"]
    assert len(requests) == previous_requests
    assert not restored.hasProvider and restored.savedLogin
    restored.unlockLogin(secret)
    await restored._tasks["login"]
    assert restored.hasProvider and requests[-1] == (USERNAME, PASSWORD)
    restored.signOut()
    restored.forgetLogin()
    assert not restored.savedLogin and not vault.exists
    restored.unlockLogin(secret)
    await asyncio.sleep(0)
    assert len(requests) == previous_requests + 1
    await restored.close()


async def test_first_sign_in_can_enroll_biometrics_without_saving_on_cancel(tmp_path):
    class Device:
        method = "faceID"
        outcome = Result.CANCELLED
        envelope = None

        def available(self):
            return True

        def forget(self):
            self.envelope = None
            return True

        async def authorize(self, enroll, data, prompt):
            if self.outcome == Result.CANCELLED:
                raise BiometricError(self.outcome)
            if enroll:
                self.envelope = data
                return b"device-wrapped-key"
            return self.envelope

    requests = []

    async def authenticate(origin, username, password):
        assert origin == LEGACY_PORTAL
        requests.append((username, password))
        return DemoProvider()

    device = Device()
    vault = CredentialVault(tmp_path / "saved.vault")
    biometrics = BiometricVault(tmp_path / "saved.biometric", device)
    state = AppState(DemoProvider(), QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat),
                     authenticate=authenticate, vault=vault, biometrics=biometrics)
    assert state.selectSchool(LEGACY_PORTAL)
    state.signIn(USERNAME, PASSWORD)
    await state._tasks["login"]
    assert state.offerSavedLogin and state.onboardingBiometrics and state.biometricMethod == "faceID"

    state.saveLogin(PIN, True)
    await state._tasks["login"]
    assert state.offerSavedLogin and state.vaultMessage and not state.hasProvider
    assert not vault.exists and not biometrics.enabled

    device.outcome = Result.SUCCESS
    state.saveLogin(PIN, True)
    await state._tasks["login"]
    assert not state.offerSavedLogin and state.biometricsEnabled and state.hasProvider
    assert requests == [(USERNAME, PASSWORD)]
    assert vault.unlock(PIN) == vault.unlock_with_biometrics(device.envelope)

    state.signOut()
    state.unlockBiometrically()
    await state._tasks["login"]
    assert state.hasProvider and requests == [(USERNAME, PASSWORD), (USERNAME, PASSWORD)]

    state.signOut()
    state.signIn(USERNAME, PASSWORD)
    await state._tasks["login"]
    assert state.offerSavedLogin and not state.onboardingBiometrics
    state.skipSavedLogin()
    assert state.biometricsEnabled and state.hasProvider
    await state.close()


async def test_biometric_unlock_and_revocation_follow_saved_account_lifecycle(tmp_path):
    class Device:
        method = "generic"
        envelope = None
        outcome = Result.SUCCESS
        prompts = 0

        def available(self):
            return True

        def forget(self):
            self.envelope = None
            return True

        async def authorize(self, enroll, data, prompt):
            self.prompts += 1
            if self.outcome != Result.SUCCESS:
                raise BiometricError(self.outcome)
            if enroll:
                assert len(data) == 64
                assert all(secret.encode() not in data for secret in (USERNAME, PASSWORD, PIN))
                self.envelope = data
                return b"device-wrapped-key"
            assert data == b"device-wrapped-key"
            return self.envelope

    requests = []

    async def authenticate(origin, username, password):
        assert origin == LEGACY_PORTAL
        requests.append((username, password))
        return DemoProvider()

    device = Device()
    vault = CredentialVault(tmp_path / "saved.vault")
    sidecar = tmp_path / "saved.biometric"
    biometrics = BiometricVault(sidecar, device)
    state = AppState(DemoProvider(), QSettings(str(tmp_path / "app.ini"), QSettings.Format.IniFormat),
                     authenticate=authenticate, vault=vault, biometrics=biometrics)
    assert not state.biometricsAvailable
    vault.save(vault.encrypt(USERNAME, PASSWORD, PIN))
    assert state.selectSchool(LEGACY_PORTAL)
    assert state.biometricsAvailable

    async def enable():
        state.enableBiometrics(PIN)
        await state._tasks["biometrics"]
        assert state.biometricsEnabled and sidecar.is_file()

    state.enableBiometrics("04286196")
    await state._tasks["biometrics"]
    assert not device.prompts and not state.biometricsEnabled and state.biometricMessage

    device.outcome = Result.CANCELLED
    state.enableBiometrics(PIN)
    await state._tasks["biometrics"]
    assert not state.biometricsEnabled and not sidecar.exists() and device.envelope is None

    device.outcome = Result.SUCCESS
    await enable()
    device.outcome = Result.CANCELLED
    state.unlockBiometrically()
    await state._tasks["login"]
    assert not requests and not state.hasProvider and state.biometricsEnabled

    device.outcome = Result.SUCCESS
    state.unlockBiometrically()
    await state._tasks["login"]
    assert state.hasProvider and requests == [(USERNAME, PASSWORD)]
    state.signOut()

    # Even a successfully unwrapped envelope cannot open a different vault.
    vault.save(vault.encrypt(USERNAME, "new school password", PIN))
    state.unlockBiometrically()
    await state._tasks["login"]
    assert not state.biometricsEnabled and not state.hasProvider and len(requests) == 1
    assert device.envelope is None and not sidecar.exists()
    state.unlockLogin(PIN)
    await state._tasks["login"]
    assert state.hasProvider and requests[-1] == (USERNAME, "new school password")

    await enable()
    state.disableBiometrics()
    assert state.savedLogin and not state.biometricsEnabled and device.envelope is None
    await enable()
    state.forgetLogin()
    assert not state.savedLogin and not state.biometricsEnabled and device.envelope is None
    await state.close()
