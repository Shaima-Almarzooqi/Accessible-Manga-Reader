"""API keys in the Windows Credential Manager, encrypted for this Windows account.

Every key has an entry of its own, since an entry holds 1,280 characters and some
readers have ten keys. They stay on this computer, and Windows lists them under
"Windows Credentials" by the name of this app.
"""

from collections.abc import Sequence

from win32ctypes.pywin32 import pywintypes, win32cred

from . import config

_NOT_FOUND = 1168


class KeyStoreError(Exception):
    """Windows would not read or keep a key."""


def load(service: str) -> list[str]:
    """The keys saved for a service, in their order."""
    keys: list[str] = []
    while key := _read(_entry(service, len(keys) + 1)):
        keys.append(key)
    return keys


def save(service: str, keys: Sequence[str]) -> None:
    """Make these the keys of a service. Writes nothing when they already are."""
    saved = load(service)
    if list(keys) == saved:
        return
    for position, key in enumerate(keys, start=1):
        _write(_entry(service, position), service, key)
    # From the end, because loading stops at the first gap.
    for position in range(len(saved), len(keys), -1):
        _delete(_entry(service, position))


def _entry(service: str, position: int) -> str:
    return f"{config.APP_NAME}: {service} key {position}"


def _read(entry: str) -> str:
    try:
        found = win32cred.CredRead(entry, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as error:
        if error.winerror == _NOT_FOUND:
            return ""
        raise KeyStoreError(error.strerror) from error
    return str(found["CredentialBlob"].decode("utf-16-le"))


def _write(entry: str, service: str, key: str) -> None:
    credential = {
        "Type": win32cred.CRED_TYPE_GENERIC,
        "TargetName": entry,
        "UserName": service,
        "CredentialBlob": key,
        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
    }
    try:
        win32cred.CredWrite(credential, 0)
    except pywintypes.error as error:
        raise KeyStoreError(error.strerror) from error


def _delete(entry: str) -> None:
    try:
        win32cred.CredDelete(entry, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as error:
        raise KeyStoreError(error.strerror) from error
