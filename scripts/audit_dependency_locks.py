"""Check every version pinned in requirements/*.txt for known vulnerabilities.

pip-audit only sees the pins whose markers match the machine it runs on. This
script audits all of them, so one run covers every platform and Python version.
Install requirements/audit.txt first. The policy for findings and exceptions is
docs/engineering/dependency-policy.md.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)", re.MULTILINE)
# Vulnerability IDs accepted by the policy document, with the date to review each
# one again. Each needs a row there with the same date.
EXCEPTIONS: dict[str, date] = {}
MAX_REVIEW_PERIOD = timedelta(days=90)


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


def current_exceptions(exceptions: Mapping[str, date], today: date) -> list[str]:
    """Return the IDs still inside their review period; the others are audited."""
    return [
        identifier for identifier, review_by in exceptions.items()
        if today <= review_by <= today + MAX_REVIEW_PERIOD
    ]


def main() -> int:
    locks = sorted((ROOT / "requirements").glob("*.txt"))
    batches = audit_batches(locked_versions(p.read_text(encoding="utf-8") for p in locks))
    if not batches:
        print("No pinned versions found in requirements/", file=sys.stderr)
        return 1
    accepted = current_exceptions(EXCEPTIONS, date.today())
    for identifier in sorted(set(EXCEPTIONS) - set(accepted)):
        print(
            f"Exception {identifier} is not applied: its review date is past or "
            f"more than {MAX_REVIEW_PERIOD.days} days ahead", file=sys.stderr,
        )
    ignored = [part for item in accepted for part in ("--ignore-vuln", item)]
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
