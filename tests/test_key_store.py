"""The one test that uses the real Credential Manager, under a name of its own."""

import uuid
from collections.abc import Iterator

import pytest
from win32ctypes.pywin32 import pywintypes, win32cred

from core import config, key_store

# As they are before the fixture windows_keys replaces them.
REAL = {name: getattr(key_store, name) for name in ("_read", "_write", "_delete")}


@pytest.fixture(autouse=True)
def for_real(windows_keys: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(config, "APP_NAME", f"Test {uuid.uuid4()}")
    for name, function in REAL.items():
        monkeypatch.setattr(key_store, name, function)
    yield
    key_store.save("gemini", [])


def test_windows_gives_back_what_it_was_given() -> None:
    assert key_store.load("gemini") == []
    # As long as the longest we know, and a character beyond ASCII.
    keys = ["k" * 200, "sleutel-é", "third"]
    key_store.save("gemini", keys)
    assert key_store.load("gemini") == keys
    assert key_store.load("openai") == []
    key_store.save("gemini", keys[1:2])
    assert key_store.load("gemini") == keys[1:2]


def test_a_key_that_is_too_long_is_refused_in_words() -> None:
    with pytest.raises(key_store.KeyStoreError) as caught:
        key_store.save("gemini", ["k" * 2000])
    assert str(caught.value)


def test_a_key_is_still_there_after_a_restart_of_windows() -> None:
    key_store.save("gemini", ["key"])
    entry = win32cred.CredRead(f"{config.APP_NAME}: gemini key 1", win32cred.CRED_TYPE_GENERIC)
    assert entry["Persist"] == win32cred.CRED_PERSIST_LOCAL_MACHINE


def test_trouble_in_windows_is_not_taken_for_having_no_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def denied(*_anything: object) -> None:
        raise pywintypes.error(5, "CredRead", "Access is denied.")

    with monkeypatch.context() as broken:
        broken.setattr(win32cred, "CredRead", denied)
        with pytest.raises(key_store.KeyStoreError, match="Access is denied"):
            key_store.load("gemini")
