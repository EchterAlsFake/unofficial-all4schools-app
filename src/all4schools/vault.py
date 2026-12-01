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


# Each version fixes memory in KiB and iterations. PINs use a higher cost while
# passphrase vaults keep the original RFC 9106 memory-constrained profile.
_PASSPHRASE_VERSION = b"Schulplan credentials\x01"
_PIN_VERSION = b"Schulplan credentials\x02"
_KDF_PROFILES = {_PASSPHRASE_VERSION: (64 * 1024, 3), _PIN_VERSION: (128 * 1024, 5)}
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

    def _derive_key(self, secret: str, salt: bytes, version: bytes) -> bytes:
        from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

        memory_cost, iterations = _KDF_PROFILES[version]
        with self._deriving:
            return Argon2id(salt=salt, length=32, iterations=iterations, lanes=4, memory_cost=memory_cost).derive(
                secret.encode("utf-8")
            )

    def encrypt(self, username: str, password: str, secret: str) -> bytes:
        return self._encrypt(username, password, secret)[0]

    def encrypt_for_biometrics(self, username: str, password: str, secret: str) -> tuple[bytes, bytes]:
        data, key = self._encrypt(username, password, secret)
        return data, sha256(data).digest() + key

    def _encrypt(self, username: str, password: str, secret: str) -> tuple[bytes, bytes]:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if unlock_secret_problem(secret):
            raise ValueError("Invalid vault unlock secret")
        payload = json.dumps([username, password], ensure_ascii=False).encode("utf-8")
        if not username or not password or len(payload) + _HEADER_BYTES + 16 > _MAX_FILE_BYTES:
            raise ValueError("Invalid vault payload")
        salt = token_bytes(_SALT_BYTES)
        nonce = token_bytes(_NONCE_BYTES)
        version = _PIN_VERSION if is_pin(secret) else _PASSPHRASE_VERSION
        header = version + salt + nonce
        key = self._derive_key(secret, salt, version)
        return header + AESGCM(key).encrypt(nonce, payload, header), key

    def _read(self) -> bytes:
        with self.path.open("rb") as handle:
            data = handle.read(_MAX_FILE_BYTES + 1)
        version = data[:_VERSION_BYTES]
        if not _HEADER_BYTES + 16 <= len(data) <= _MAX_FILE_BYTES or version not in _KDF_PROFILES:
            raise VaultUnlockError
        return data

    def _key_from_secret(self, data: bytes, secret: str) -> bytes:
        version = data[:_VERSION_BYTES]
        if not 0 < len(secret) <= MAX_PASSPHRASE_LENGTH:
            raise VaultUnlockError
        if version == _PIN_VERSION and not is_pin(secret):
            raise VaultUnlockError
        return self._derive_key(secret, data[_VERSION_BYTES:_VERSION_BYTES + _SALT_BYTES], version)

    @staticmethod
    def _decrypt(data: bytes, key: bytes) -> tuple[str, str]:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        header = data[:_HEADER_BYTES]
        nonce = header[-_NONCE_BYTES:]
        try:
            payload = AESGCM(key).decrypt(nonce, data[_HEADER_BYTES:], header)
            credentials = json.loads(payload)
        except (InvalidTag, ValueError) as exc:
            raise VaultUnlockError from exc
        if (not isinstance(credentials, list) or len(credentials) != 2
                or not all(isinstance(value, str) and value for value in credentials)):
            raise VaultUnlockError
        return credentials[0], credentials[1]

    def unlock(self, secret: str) -> tuple[str, str]:
        data = self._read()
        return self._decrypt(data, self._key_from_secret(data, secret))

    def biometric_key(self, secret: str) -> bytes:
        data = self._read()
        key = self._key_from_secret(data, secret)
        self._decrypt(data, key)
        # Bind the protected key to this particular vault.
        return sha256(data).digest() + key

    def unlock_with_biometrics(self, envelope: bytes) -> tuple[str, str]:
        data = self._read()
        if len(envelope) != 64 or not compare_digest(envelope[:32], sha256(data).digest()):
            raise VaultUnlockError
        return self._decrypt(data, envelope[32:])

    def save(self, data: bytes) -> None:
        save_private(self.path, data)

    def remove(self) -> None:
        self.path.unlink(missing_ok=True)
