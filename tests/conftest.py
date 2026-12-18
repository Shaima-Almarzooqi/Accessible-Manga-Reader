"""Keeps every test away from the reader's own books and settings."""

import os
import tempfile

# Set before any test module imports the app, which reads it at call time.
_HOME = tempfile.TemporaryDirectory(prefix="amr-tests-", ignore_cleanup_errors=True)
os.environ["APPDATA"] = _HOME.name
os.environ["LOCALAPPDATA"] = _HOME.name
