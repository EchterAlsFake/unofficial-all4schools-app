from urllib.parse import urlsplit

from PySide6.QtCore import QSettings
import pytest

from all4schools.app import AppState
from all4schools.biometrics import BiometricVault
from all4schools.schools import LEGACY_PORTAL, SCHOOLS, normalize_portal
from all4schools.student import DemoProvider
from all4schools.vault import CredentialVault, VaultUnlockError


OTHER = "https://north-school.example.test/"
PIN = "04286195"


def test_directory_uses_distinct_https_roots_and_published_sources():
    assert LEGACY_PORTAL in {school["url"] for school in SCHOOLS}
    assert len({school["url"] for school in SCHOOLS}) == len(SCHOOLS)
    for school in SCHOOLS:
        assert school["name"] and school["url"] == normalize_portal(school["url"])
        assert urlsplit(school["source"]).scheme == "https"


@pytest.mark.parametrize("address", [
    "  North-School.example.test  ",
    "https://north-school.example.test:443/modules/Login.aspx?ReturnUrl=%2fmodules#/login",
    "north-school.example.test/login?next=https://north-school.example.test/modules",
])
def test_pasted_portal_links_are_reduced_to_their_https_root(address):
    assert normalize_portal(address) == OTHER


@pytest.mark.parametrize("address", [
    "", "http://north-school.example.test/", "file:///tmp/portal", "https://trusted.example@other.example/",
    "https://north-school.example.test:0/", "north-school.example.test:", "not a school", "localhost",
    "https://north-school.example.test\\@other.example/", "https://north-school.example.test\t.other.example/",
])
def test_ambiguous_or_insecure_addresses_are_rejected(address):
    with pytest.raises(ValueError):
        normalize_portal(address)


@pytest.mark.parametrize("secret", [PIN, "glass river fern orbit"])
def test_vault_checks_the_portal_and_authenticates_the_header(tmp_path, secret):
    vault = CredentialVault(tmp_path / "saved.vault")
    encrypted, envelope = vault.encrypt_for_biometrics("student", "secret password", secret, portal=OTHER)
    vault.save(encrypted)
    assert vault.portal == OTHER
    assert vault.unlock(secret, portal=OTHER) == ("student", "secret password")
    assert vault.unlock_with_biometrics(envelope, portal=OTHER) == ("student", "secret password")
    with pytest.raises(VaultUnlockError):
        vault.unlock(secret, portal=LEGACY_PORTAL)
    with pytest.raises(VaultUnlockError):
        vault.unlock_with_biometrics(envelope, portal=LEGACY_PORTAL)

    changed = "https://south-school.example.test/"
    vault.save(encrypted.replace(OTHER.encode(), changed.encode()))
    assert vault.portal == changed
    with pytest.raises(VaultUnlockError):
        vault.unlock(secret, portal=changed)
    with pytest.raises(VaultUnlockError):
        vault.unlock_with_biometrics(envelope, portal=changed)


async def test_switching_school_never_reuses_or_discards_existing_credentials(tmp_path):
    calls = []

    async def authenticate(portal, username, password):
        calls.append((portal, username, password))
        return DemoProvider()

    class Device:
        def forget(self):
            return True

    settings = QSettings(str(tmp_path / "preferences.ini"), QSettings.Format.IniFormat)
    vault = CredentialVault(tmp_path / "saved.vault")
    original = vault.encrypt("old-account", "old password", PIN)
    vault.save(original)
    sidecar = tmp_path / "saved.biometric"
    sidecar.write_bytes(b"old-wrapped-key")
    biometrics = BiometricVault(sidecar, Device())
    state = AppState(DemoProvider(), settings, authenticate=authenticate, vault=vault, biometrics=biometrics)
    assert state.schoolPortal == LEGACY_PORTAL and state.biometricsEnabled
    assert state.selectSchool(OTHER) and not state.savedLogin and not state.biometricsEnabled
    state.unlockLogin(PIN)
    state.unlockBiometrically()
    assert not state.loginBusy and not calls

    state.signIn("new-account", "new password")
    assert not state.selectSchool(LEGACY_PORTAL)
    await state._tasks["login"]
    assert state.offerSavedLogin and not state.selectSchool(LEGACY_PORTAL)
    state.skipSavedLogin()
    assert calls == [(OTHER, "new-account", "new password")]
    assert vault.path.read_bytes() == original and sidecar.is_file()
    assert not state.selectSchool(LEGACY_PORTAL)
    state.signOut()
    assert state.selectSchool(LEGACY_PORTAL) and state.biometricsEnabled
    state.unlockLogin(PIN)
    await state._tasks["login"]
    assert calls[-1] == (LEGACY_PORTAL, "old-account", "old password")

    state.signOut()
    assert state.selectSchool(OTHER)
    state.signIn("new-account", "new password")
    await state._tasks["login"]
    state.saveLogin(PIN, False)
    await state._tasks["login"]
    await state.close()
    assert vault.portal == OTHER and not sidecar.exists()
    restored = AppState(DemoProvider(), settings, authenticate=authenticate, vault=vault, biometrics=biometrics)
    assert restored.savedLogin and restored.schoolPortal == OTHER
    restored.unlockLogin(PIN)
    await restored._tasks["login"]
    assert calls[-1] == (OTHER, "new-account", "new password")
    await restored.close()
