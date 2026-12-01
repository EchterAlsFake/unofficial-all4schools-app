"""Optional platform-protected access to a single vault encryption key."""

import asyncio
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
import sys
from typing import Protocol

from .vault import save_private


class Result(IntEnum):
    PENDING = 0
    SUCCESS = 1
    CANCELLED = 2
    UNAVAILABLE = 3
    INVALIDATED = 4
    FAILED = 5


class BiometricError(Exception):
    def __init__(self, result: Result) -> None:
        super().__init__(result.name)
        self.result = result


@dataclass(frozen=True)
class Prompt:
    title: str
    reason: str
    cancel: str


class NativeBiometrics(Protocol):
    @property
    def method(self) -> str: ...

    def available(self) -> bool: ...

    def forget(self) -> bool: ...

    async def authorize(self, enroll: bool, data: bytes, prompt: Prompt) -> bytes: ...


def _completed(status: int, data: bytes) -> bytes:
    if status == Result.SUCCESS:
        return data
    raise BiometricError(Result(status))


class AndroidBiometrics:
    method = "generic"

    def __init__(self) -> None:
        from ctypes import CDLL, POINTER, c_char_p, c_int, c_ubyte

        self._bridge = CDLL("libschulplan_biometrics.so")
        self._byte = c_ubyte
        self._bridge.vault_available.argtypes = []
        self._bridge.vault_forget.argtypes = []
        self._bridge.vault_begin.argtypes = [c_int, c_char_p, c_int, c_char_p, c_char_p, c_char_p]
        self._bridge.vault_poll.argtypes = [c_int, POINTER(c_ubyte), POINTER(c_int)]
        self._bridge.vault_cancel.argtypes = [c_int]
        self._bridge.vault_cancel.restype = None

    def available(self) -> bool:
        return bool(self._bridge.vault_available())

    def forget(self) -> bool:
        return bool(self._bridge.vault_forget())

    async def authorize(self, enroll: bool, data: bytes, prompt: Prompt) -> bytes:
        from ctypes import byref, c_int

        request = self._bridge.vault_begin(
            enroll, data, len(data), prompt.title.encode(), prompt.reason.encode(), prompt.cancel.encode()
        )
        if not request:
            raise BiometricError(Result.FAILED)
        try:
            buffer = (self._byte * 128)()
            length = c_int()
            while (status := self._bridge.vault_poll(request, buffer, byref(length))) == Result.PENDING:
                await asyncio.sleep(0.05)
            try:
                return _completed(status, bytes(buffer[:length.value]))
            finally:
                for index in range(length.value):
                    buffer[index] = 0
        finally:
            self._bridge.vault_cancel(request)


class IOSBiometrics:
    def __init__(self) -> None:
        import _schulplan_biometrics

        self._bridge = _schulplan_biometrics

    def available(self) -> bool:
        return self._bridge.available()

    @property
    def method(self) -> str:
        return self._bridge.method()

    def forget(self) -> bool:
        return self._bridge.forget()

    async def authorize(self, enroll: bool, data: bytes, prompt: Prompt) -> bytes:
        context = self._bridge.context(prompt.reason, prompt.cancel)
        operation = asyncio.create_task(asyncio.to_thread(self._bridge.authorize, context, enroll, data))
        try:
            status, output = await asyncio.shield(operation)
        except asyncio.CancelledError:
            self._bridge.cancel(context)
            await operation
            raise
        return _completed(status, output)


class BiometricVault:
    def __init__(self, file: Path, native: NativeBiometrics) -> None:
        self._file = file
        self._native = native

    @property
    def available(self) -> bool:
        return self._native.available()

    @property
    def enabled(self) -> bool:
        return self._file.is_file()

    @property
    def method(self) -> str:
        return self._native.method

    async def enable(self, key: bytes, prompt: Prompt) -> None:
        self.remove()
        try:
            wrapped = await self._native.authorize(True, key, prompt)
            save_private(self._file, wrapped)
        except (Exception, asyncio.CancelledError):
            try:
                self.remove()
            except OSError:
                pass
            raise

    async def unlock(self, prompt: Prompt) -> bytes:
        with self._file.open("rb") as handle:
            wrapped = handle.read(129)
        if len(wrapped) > 128:
            raise BiometricError(Result.INVALIDATED)
        return await self._native.authorize(False, wrapped, prompt)

    def remove(self) -> None:
        if not self._native.forget():
            raise OSError("Could not remove the device's biometric vault key")
        self._file.unlink(missing_ok=True)


def platform_biometrics(vault: Path) -> BiometricVault | None:
    try:
        if sys.platform == "android":
            native = AndroidBiometrics()
        elif sys.platform == "ios":
            native = IOSBiometrics()
        else:
            return None
    except (ImportError, OSError, AttributeError):
        return None
    return BiometricVault(vault.with_suffix(".biometric"), native)
