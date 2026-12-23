"""Regenerate the hashed dependency locks in requirements/.

Run from any directory with the uv version named below installed:

    python scripts/update_dependency_locks.py             # keep current pins
    python scripts/update_dependency_locks.py --upgrade   # planned update

See docs/engineering/dependency-policy.md for when each form is allowed.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
UV_VERSION = "0.11.32"
LOCKS: dict[str, tuple[str, ...]] = {
    "runtime": ("pyproject.toml", "requirements/runtime.in"),
    "dev": (
        "pyproject.toml", "--extra", "dev",
        "requirements/runtime.in", "requirements/dev.in",
    ),
    "ui": (
        "pyproject.toml", "--extra", "ui",
        "requirements/runtime.in", "requirements/ui.in",
    ),
    "audit": ("requirements/audit.in",),
}
# The audit tool runs only on this Python; the others cover the supported range.
MINIMUM_PYTHON = {"audit": "3.14"}


def lock_command(name: str, *, upgrade: bool = False) -> list[str]:
    """Return the uv command that writes one lock for every supported platform."""
    command = [
        "uv", "pip", "compile", *LOCKS[name],
        "--universal", "--python-version", MINIMUM_PYTHON.get(name, "3.10"),
        "--generate-hashes", "--quiet",
        "--custom-compile-command", "python scripts/update_dependency_locks.py",
        "--output-file", f"requirements/{name}.txt",
    ]
    return [*command, "--upgrade"] if upgrade else command


def main() -> int:
    parser = argparse.ArgumentParser(description="Regenerate requirements/*.txt")
    parser.add_argument("--upgrade", action="store_true", help="move pins to newer versions")
    arguments = parser.parse_args()
    try:
        version = subprocess.run(
            ["uv", "--version"], check=True, capture_output=True, text=True
        ).stdout.split()[1]
    except FileNotFoundError:
        version = "none"
    if version != UV_VERSION:
        print(
            f"uv {UV_VERSION} is required, found {version}. "
            f"Install it with: python -m pip install uv=={UV_VERSION}",
            file=sys.stderr,
        )
        return 1
    for name in LOCKS:
        subprocess.run(lock_command(name, upgrade=arguments.upgrade), cwd=ROOT, check=True)
        print(f"requirements/{name}.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
