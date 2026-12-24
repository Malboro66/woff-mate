"""Contracts for reproducible dependency and CI action inputs (#153)."""
from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

import yaml

from scripts.audit_dependency_locks import (
    EXCEPTIONS,
    audit_batches,
    current_exceptions,
    locked_versions,
)
from scripts.update_dependency_locks import LOCKS

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
POLICY = ROOT / "docs" / "engineering" / "dependency-policy.md"


def _lock(name: str) -> str:
    return (ROOT / "requirements" / f"{name}.txt").read_text(encoding="utf-8")


def test_every_action_uses_a_full_commit_sha_with_its_version() -> None:
    uses = [
        line.split("uses:", 1)[1].strip()
        for path in WORKFLOWS
        for line in path.read_text(encoding="utf-8").splitlines()
        if "uses:" in line
    ]
    assert uses
    for reference in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+", reference), reference


def test_workflows_install_only_hashed_locks_and_the_project() -> None:
    commands = [
        line.strip()
        for path in WORKFLOWS
        for job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values()
        for step in job["steps"]
        for line in step.get("run", "").splitlines()
        if "pip install" in line
    ]
    assert commands
    allowed = re.compile(
        r"\S*python -m pip install "
        r"(--require-hashes -r requirements/(runtime|dev|ui|audit)\.txt"
        r"|--no-build-isolation --no-deps \.)"
    )
    for command in commands:
        assert allowed.fullmatch(command), command


def test_locks_pin_and_hash_every_requirement() -> None:
    assert {path.stem for path in (ROOT / "requirements").glob("*.txt")} == set(LOCKS)
    for name in LOCKS:
        entries = re.split(r"\n(?=[A-Za-z0-9])", re.sub(r"(?m)^\s*#.*\n?", "", _lock(name)))
        assert entries
        for entry in entries:
            assert re.match(r"[\w.-]+==[^\s;]+", entry), entry
            assert "--hash=sha256:" in entry, entry


def test_locks_cover_the_declared_dependencies() -> None:
    runtime, dev = (set(locked_versions([_lock(name)])) for name in ("runtime", "dev"))
    assert {"watchdog", "setuptools"} == runtime
    assert runtime | {"psutil", "pyyaml", "pyright", "pytest", "build", "pyinstaller"} <= dev
    assert not any("pyside" in name for name in runtime | dev)
    assert "pyside6==6.11.2" in _lock("ui")


def test_shared_packages_have_one_version_set_across_ci_locks() -> None:
    runtime, dev, ui = (locked_versions([_lock(name)]) for name in ("runtime", "dev", "ui"))
    different = {
        name
        for left, right in ((runtime, dev), (runtime, ui), (dev, ui))
        for name in left.keys() & right.keys()
        if left[name] != right[name]
    }
    assert different == {"pyinstaller-hooks-contrib"}


def test_audit_covers_every_version_whatever_its_marker() -> None:
    versions = locked_versions(
        ["a==1 ; python_full_version < '3.11' \\\n    --hash=sha256:0\na==2\nb==3 \\\n"]
    )
    assert versions == {"a": {"1", "2"}, "b": {"3"}}
    assert audit_batches(versions) == [["a==1", "b==3"], ["a==2"]]


def test_audit_exceptions_are_recorded_in_the_policy() -> None:
    policy = POLICY.read_text(encoding="utf-8")
    for identifier, review_by in EXCEPTIONS.items():
        assert re.search(rf"\| {re.escape(identifier)} \| .+ \| .+ \| {review_by} \|", policy)


def test_expired_or_distant_exception_is_not_applied() -> None:
    today = date(2026, 12, 23)
    exceptions = {
        str(days): today + timedelta(days=days) for days in (-1, 0, 90, 91)
    }
    assert current_exceptions(exceptions, today) == ["0", "90"]
