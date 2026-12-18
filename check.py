"""Every check in one go, stopping at the first that fails: python check.py"""

import subprocess
import sys

CHECKS = (
    ("ruff", "format", "--check", "."),
    ("ruff", "check", "."),
    ("mypy",),
    ("pytest",),
)

for check in CHECKS:
    print("---", *check, flush=True)
    if code := subprocess.run([sys.executable, "-m", *check]).returncode:
        sys.exit(code)
print("All checks passed.")
