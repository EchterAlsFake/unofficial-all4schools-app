"""A versioned encrypted vault holding one school account."""

from hashlib import sha256
from hmac import compare_digest
import json
import os
from pathlib import Path
from secrets import token_bytes
import sys
from tempfile import mkstemp
from threading import Lock

from .schools import LEGACY_PORTAL, normalize_portal


# Each version fixes memory in KiB and iterations. PINs use a higher cost while
# passphrase vaults keep the original RFC 9106 memory-constrained profile.
_PASSPHRASE_VERSION = b"Schulplan credentials\x01"
_PIN_VERSION = b"Schulplan credentials\x02"
_SCHOOL_PASSPHRASE_VERSION = b"Schulplan credentials\x03"
_SCHOOL_PIN_VERSION = b"Schulplan credentials\x04"
_PIN_VERSIONS = (_PIN_VERSION, _SCHOOL_PIN_VERSION)
_SCHOOL_VERSIONS = (_SCHOOL_PASSPHRASE_VERSION, _SCHOOL_PIN_VERSION)
_KDF_PROFILES = {
    _PASSPHRASE_VERSION: (64 * 1024, 3), _PIN_VERSION: (128 * 1024, 5),
    _SCHOOL_PASSPHRASE_VERSION: (64 * 1024, 3), _SCHOOL_PIN_VERSION: (128 * 1024, 5),
}
_SALT_BYTES = 16
_NONCE_BYTES = 12
_VERSION_BYTES = len(_PASSPHRASE_VERSION)
_HEADER_BYTES = _VERSION_BYTES + _SALT_BYTES + _NONCE_BYTES
_MAX_FILE_BYTES = 16 * 1024
PIN_LENGTH = 8
MIN_PASSPHRASE_LENGTH = 15
MAX_PASSPHRASE_LENGTH = 256


class VaultUnlockError(Exception):
    """The file could not be authenticated with the supplied passphrase."""


def is_pin(secret: str) -> bool:
    return len(secret) == PIN_LENGTH and secret.isascii() and secret.isdecimal()


def unlock_secret_problem(secret: str) -> str:
    if len(secret) > MAX_PASSPHRASE_LENGTH:
        return "tooLong"
    if "".join(secret.split()).isdecimal():
        if not is_pin(secret):
            return "pinFormat"
        repeated = any(secret == secret[:size] * (PIN_LENGTH // size) for size in (1, 2, 4))
        sequential = secret in "01234567890123456789" or secret in "98765432109876543210"
        return "predictablePin" if repeated or sequential else ""
    if len(secret.strip()) < MIN_PASSPHRASE_LENGTH:
        return "tooShort"
    return ""


def _exclude_ios_backup(directory: Path) -> None:
    from ctypes import CDLL, c_bool, c_char_p, c_long, c_void_p

    cf = CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cf.CFURLCreateFromFileSystemRepresentation.argtypes = [c_void_p, c_char_p, c_long, c_bool]
    cf.CFURLCreateFromFileSystemRepresentation.restype = c_void_p
    cf.CFURLSetResourcePropertyForKey.argtypes = [c_void_p, c_void_p, c_void_p, c_void_p]
    cf.CFURLSetResourcePropertyForKey.restype = c_bool
    cf.CFRelease.argtypes = [c_void_p]
    cf.CFRelease.restype = None
    key = c_void_p.in_dll(cf, "kCFURLIsExcludedFromBackupKey")
    value = c_void_p.in_dll(cf, "kCFBooleanTrue")
    path = os.fsencode(directory)
    url = cf.CFURLCreateFromFileSystemRepresentation(None, path, len(path), True)
    if not url:
        raise OSError("Could not open the vault directory for backup exclusion")
    try:
        if not cf.CFURLSetResourcePropertyForKey(url, key, value, None):
            raise OSError("Could not exclude the vault directory from backups")
    finally:
        cf.CFRelease(url)


def save_private(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if sys.platform == "ios":
        _exclude_ios_backup(path.parent)
    descriptor, temporary = mkstemp(dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


class CredentialVault:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._deriving = Lock()

    @property
    def exists(self) -> bool:
        return self.path.is_file()

    @property
    def portal(self) -> str:
        # This header identifies the saved account while locked. The unlock
        # methods verify it again with the ciphertext's authentication tag.
        try:
            return self._read()[2]
        except (OSError, VaultUnlockError):
            return ""

    def _derive_key(self, secret: str, salt: bytes, version: bytes) -> bytes:
        from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

        memory_cost, iterations = _KDF_PROFILES[version]
        with self._deriving:
            return Argon2id(salt=salt, length=32, iterations=iterations, lanes=4, memory_cost=memory_cost).derive(
                secret.encode("utf-8")
            )

    def encrypt(self, username: str, password: str, secret: str, *, portal: str = LEGACY_PORTAL) -> bytes:
        return self._encrypt(username, password, secret, portal)[0]

    def encrypt_for_biometrics(
        self, username: str, password: str, secret: str, *, portal: str = LEGACY_PORTAL,
    ) -> tuple[bytes, bytes]:
        data, key = self._encrypt(username, password, secret, portal)
        return data, sha256(data).digest() + key

    def _encrypt(self, username: str, password: str, secret: str, portal: str) -> tuple[bytes, bytes]:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if unlock_secret_problem(secret):
            raise ValueError("Invalid vault unlock secret")
        portal = normalize_portal(portal)
        salt = token_bytes(_SALT_BYTES)
        nonce = token_bytes(_NONCE_BYTES)
        if portal == LEGACY_PORTAL:
            version = _PIN_VERSION if is_pin(secret) else _PASSPHRASE_VERSION
            header = version + salt + nonce
        else:
            version = _SCHOOL_PIN_VERSION if is_pin(secret) else _SCHOOL_PASSPHRASE_VERSION
            address = portal.encode("ascii")
            header = version + salt + nonce + len(address).to_bytes(2, "big") + address
        payload = json.dumps([username, password], ensure_ascii=False).encode("utf-8")
        if not username or not password or len(payload) + len(header) + 16 > _MAX_FILE_BYTES:
            raise ValueError("Invalid vault payload")
        key = self._derive_key(secret, salt, version)
        return header + AESGCM(key).encrypt(nonce, payload, header), key

    def _read(self, expected_portal: str | None = None) -> tuple[bytes, int, str]:
        with self.path.open("rb") as handle:
            data = handle.read(_MAX_FILE_BYTES + 1)
        version = data[:_VERSION_BYTES]
        if not _HEADER_BYTES + 16 <= len(data) <= _MAX_FILE_BYTES or version not in _KDF_PROFILES:
            raise VaultUnlockError
        header_end = _HEADER_BYTES
        portal = LEGACY_PORTAL
        if version in _SCHOOL_VERSIONS:
            start = _HEADER_BYTES + 2
            header_end = start + int.from_bytes(data[_HEADER_BYTES:start], "big")
            if header_end + 16 > len(data):
                raise VaultUnlockError
            try:
                portal = data[start:header_end].decode("ascii")
                if portal != normalize_portal(portal):
                    raise ValueError
            except ValueError as exc:
                raise VaultUnlockError from exc
        if expected_portal is not None and portal != expected_portal:
            raise VaultUnlockError
        return data, header_end, portal

    def _key_from_secret(self, data: bytes, secret: str) -> bytes:
        version = data[:_VERSION_BYTES]
        if not 0 < len(secret) <= MAX_PASSPHRASE_LENGTH:
            raise VaultUnlockError
        if version in _PIN_VERSIONS and not is_pin(secret):
            raise VaultUnlockError
        return self._derive_key(secret, data[_VERSION_BYTES:_VERSION_BYTES + _SALT_BYTES], version)

    @staticmethod
    def _decrypt(data: bytes, key: bytes, header_end: int) -> tuple[str, str]:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        header = data[:header_end]
        nonce = data[_HEADER_BYTES - _NONCE_BYTES:_HEADER_BYTES]
        try:
            payload = AESGCM(key).decrypt(nonce, data[header_end:], header)
            credentials = json.loads(payload)
        except (InvalidTag, ValueError) as exc:
            raise VaultUnlockError from exc
        if (not isinstance(credentials, list) or len(credentials) != 2
                or not all(isinstance(value, str) and value for value in credentials)):
            raise VaultUnlockError
        return credentials[0], credentials[1]

    def unlock(self, secret: str, *, portal: str | None = None) -> tuple[str, str]:
        data, header_end, _ = self._read(portal)
        return self._decrypt(data, self._key_from_secret(data, secret), header_end)

    def biometric_key(self, secret: str, *, portal: str | None = None) -> bytes:
        data, header_end, _ = self._read(portal)
        key = self._key_from_secret(data, secret)
        self._decrypt(data, key, header_end)
        # Bind the protected key to this particular vault.
        return sha256(data).digest() + key

    def unlock_with_biometrics(self, envelope: bytes, *, portal: str | None = None) -> tuple[str, str]:
        data, header_end, _ = self._read(portal)
        if len(envelope) != 64 or not compare_digest(envelope[:32], sha256(data).digest()):
            raise VaultUnlockError
        return self._decrypt(data, envelope[32:], header_end)

    def save(self, data: bytes) -> None:
        save_private(self.path, data)

    def remove(self) -> None:
        self.path.unlink(missing_ok=True)
