"""Check every version pinned in requirements/*.txt for known vulnerabilities.

pip-audit only sees the pins whose markers match the machine it runs on. This
script audits all of them, so one run covers every platform and Python version.
Install requirements/audit.txt first. The policy for findings and exceptions is
docs/engineering/dependency-policy.md.
"""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", re.MULTILINE)
# Vulnerability IDs accepted by the policy document. Each needs a row there.
EXCEPTIONS: tuple[str, ...] = ()


def locked_versions(texts: Iterable[str]) -> dict[str, set[str]]:
    """Return every pinned version of each package, whatever its marker."""
    versions: dict[str, set[str]] = {}
    for text in texts:
        for name, version in PIN.findall(text):
            versions.setdefault(name, set()).add(version)
    return versions


def audit_batches(versions: dict[str, set[str]]) -> list[list[str]]:
    """Split the pins into lists that name each package once, as pip-audit requires."""
    batches: list[list[str]] = []
    for name, pinned in sorted(versions.items()):
        for index, version in enumerate(sorted(pinned)):
            if index == len(batches):
                batches.append([])
            batches[index].append(f"{name}=={version}")
    return batches


def main() -> int:
    locks = sorted((ROOT / "requirements").glob("*.txt"))
    batches = audit_batches(locked_versions(p.read_text(encoding="utf-8") for p in locks))
    if not batches:
        print("No pinned versions found in requirements/", file=sys.stderr)
        return 1
    ignored = [part for item in EXCEPTIONS for part in ("--ignore-vuln", item)]
    failed = False
    with tempfile.TemporaryDirectory() as directory:
        for index, batch in enumerate(batches):
            path = Path(directory) / f"pins-{index}.txt"
            path.write_text("\n".join(batch) + "\n", encoding="utf-8")
            print(f"Auditing {len(batch)} pinned versions", flush=True)
            command = [
                sys.executable, "-m", "pip_audit", "--strict", "--disable-pip",
                "--no-deps", "-r", str(path), *ignored,
            ]
            failed |= subprocess.run(command, check=False).returncode != 0
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
