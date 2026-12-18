"""Keeps every test away from the reader's own books, settings and keys."""

import os
import tempfile

import pytest
import wx

# Set before any test module imports the app, which reads it at call time.
_HOME = tempfile.TemporaryDirectory(prefix="amr-tests-", ignore_cleanup_errors=True)
os.environ["APPDATA"] = _HOME.name
os.environ["LOCALAPPDATA"] = _HOME.name

# Nor may a test find, and spend, the keys of whoever runs it.
for _name in [name for name in os.environ if name.endswith("_API_KEY")]:
    del os.environ[_name]


@pytest.fixture(scope="session")
def app() -> wx.App:
    """What every window needs to exist. One serves all tests; none shows a window."""
    return wx.App()
