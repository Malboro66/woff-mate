"""Contracts for the threat model and SEC-GATE (#154)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

from scripts.validate_project_graph import load_graph
from woff.parsers.xml_parser import WoFFXMLParser

ROOT = Path(__file__).resolve().parents[2]
THREAT_MODEL = ROOT / "docs" / "security" / "threat-model.md"
QUALITY_GATES = ROOT / "docs" / "engineering" / "quality-gates.md"
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))

CREDENTIAL_FORMATS = re.compile(
    rb"-----BEGIN [A-Z ]*PRIVATE KEY"
    rb"|gh[pousr]_[A-Za-z0-9]{36}"
    rb"|github_pat_[A-Za-z0-9_]{50,}"
    rb"|(?:AKIA|ASIA)[0-9A-Z]{16}"
    rb"|xox[baprs]-[A-Za-z0-9-]{10,}"
    rb"|sk-[A-Za-z0-9_-]{32,}"
    rb"|AIza[0-9A-Za-z_-]{35}"
    rb"|pypi-[A-Za-z0-9_-]{50,}"
)
LOCAL_DATA_FILES = re.compile(
    r"(?:^|/)(?:config\.json|\.env)$"
    r"|\.(?:db|sqlite3?|log|pem|key|pfx|p12)$",
    re.IGNORECASE,
)


def _graph() -> dict[str, Any]:
    return cast(dict[str, Any], load_graph(ROOT / "docs/architecture/project-graph.yaml"))


def _tracked_files() -> list[str]:
    output = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True
    ).stdout.decode("utf-8")
    return [name for name in output.split("\0") if name]


def _triggers(workflow: dict[Any, Any]) -> set[str]:
    # YAML 1.1 reads the unquoted key `on` as the boolean True.
    declared = workflow["on"] if "on" in workflow else workflow[True]
    return {declared} if isinstance(declared, str) else set(declared)


def test_repository_tracks_no_known_credential_format() -> None:
    offenders = [
        name
        for name in _tracked_files()
        if (ROOT / name).is_file() and CREDENTIAL_FORMATS.search((ROOT / name).read_bytes())
    ]
    # Report names only: the message must not repeat a credential.
    assert offenders == []


@pytest.mark.parametrize(
    "parts",
    [
        ("-----BEGIN RSA ", "PRIVATE KEY-----"),
        ("ghp", "_" + "a1" * 18),
        ("AKIA", "ABCDEFGHIJKLMNOP"),
    ],
)
def test_credential_formats_detect_synthetic_examples(parts: tuple[str, str]) -> None:
    assert CREDENTIAL_FORMATS.search("".join(parts).encode("ascii"))


def test_repository_tracks_no_local_data_file() -> None:
    assert [name for name in _tracked_files() if LOCAL_DATA_FILES.search(name)] == []


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: path.name)
def test_workflows_stay_read_only_and_without_secrets(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    workflow = yaml.safe_load(text)

    assert workflow["permissions"] == {"contents": "read"}
    assert all("permissions" not in job for job in workflow["jobs"].values())
    assert _triggers(workflow) <= {"push", "pull_request", "schedule", "workflow_dispatch"}
    assert not re.search(r"\bsecrets\b|github\.token", text)
    # Text chosen by a contributor must not be expanded into a command.
    assert not re.search(r"\$\{\{[^}]*github\.(?:event|head_ref)", text)


def test_xml_entity_expansion_is_refused(caplog: pytest.LogCaptureFixture) -> None:
    levels = "".join(
        f'<!ENTITY e{level} "{f"&e{level - 1};" * 10}">' for level in range(1, 9)
    )
    document = (
        f'<?xml version="1.0"?><!DOCTYPE pilot [<!ENTITY e0 "{"x" * 100}">{levels}]>'
        "<pilot><name>&e8;</name></pilot>"
    )

    parser = WoFFXMLParser()

    assert parser.parse_bytes(document.encode("utf-8"), "synthetic.xml") is False
    assert parser.pilot is None
    assert "amplification" in caplog.text


def test_threat_model_covers_the_required_threats_with_existing_evidence() -> None:
    model = THREAT_MODEL.read_text(encoding="utf-8")
    rows = {
        cells[0]: cells
        for line in model.splitlines()
        if re.match(r"\| T\d+ \|", line)
        for cells in [[cell.strip() for cell in line.strip("|").split("|")]]
    }
    assert set(rows) == {f"T{number}" for number in range(1, 8)}
    for identifier, (_, _, kind, controls, remaining) in rows.items():
        assert kind in {"Adversarial", "Data safety", "Both"}, identifier
        evidence = re.findall(r"`([^`]+/[^`]+)`", controls)
        assert evidence and remaining, identifier
        for path in evidence:
            assert (ROOT / path).is_file(), path

    owners = {f"issue-{number}" for number in re.findall(r"#(\d+)", model)}
    assert owners <= set(_graph()["work_items"])
    for heading in ("## Two kinds of finding", "## Evidence gaps", "## When to review again"):
        assert heading in model
    assert re.search(r"`main` at `[0-9a-f]{40}`", " ".join(model.split()))


def test_sec_gate_is_part_of_every_product_gate_decision() -> None:
    graph = _graph()
    assert "security_gate" in graph["gates"]["Q5"]["required_evidence"]
    assert graph["gates"]["SEC-GATE"]["policy"] == "docs/security/threat-model.md"

    quality = QUALITY_GATES.read_text(encoding="utf-8")
    product_gates = quality.split("## Q5:", 1)[1].split("## Q6-", 1)[0]
    section = " ".join(product_gates.split("### SEC-GATE:", 1)[1].split("\n### ", 1)[0].split())
    for phrase in (
        "every Gate A-D decision",
        "exact `main` commit SHA",
        "`priority:P0` or `priority:P1`",
        "evidence gap",
        "Gate D only",
        "#155",
    ):
        assert phrase in section
