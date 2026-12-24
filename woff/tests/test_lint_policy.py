"""The lint policy stays complete, pinned and enforced by CI (#30)."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = {"BLE", "E4", "E7", "E9", "F", "I", "UP", "W"}


def _section(name: str) -> str:
    text = (ROOT / "ruff.toml").read_text(encoding="utf-8")
    return text.split(f"[{name}]\n", 1)[1].split("\n[", 1)[0]


def _steps(job: str) -> list[dict[str, object]]:
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    return workflow["jobs"][job]["steps"]


def test_every_rule_of_the_policy_is_selected() -> None:
    selected = set(re.findall(r'^    "([A-Z]+\d*)",', _section("lint"), re.MULTILINE))
    assert selected == REQUIRED

    policy = (ROOT / "docs/engineering/lint-policy.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (`[^|]+) \|[^|]+\|[^|]+\| ([^|]+) \|$", policy, re.MULTILINE)
    assert {rule for rules, _ in rows for rule in re.findall(r"`(\w+)`", rules)} == REQUIRED
    assert {state for _, state in rows} == {"Required"}


def test_no_setting_turns_a_selected_rule_off() -> None:
    text = (ROOT / "ruff.toml").read_text(encoding="utf-8")
    before_exceptions = text.split("[lint.per-file-ignores]\n", 1)[0]
    settings = set(re.findall(r"^\s*([^#\s=]+)\s*=", before_exceptions, re.MULTILINE))
    assert settings == {"target-version", "extend-exclude", "select"}
    assert re.findall(r"^\[(.+)\]$", text, re.MULTILINE) == ["lint", "lint.per-file-ignores"]
    assert 'extend-exclude = ["docs/ui/evidence", "build", "dist"]' in text


def test_the_target_is_the_oldest_supported_python() -> None:
    text = (ROOT / "ruff.toml").read_text(encoding="utf-8")
    assert re.search(r'^target-version = "py310"$', text, re.MULTILINE)


def test_file_exceptions_have_a_reason_and_name_existing_files() -> None:
    lines = [line for line in _section("lint.per-file-ignores").splitlines() if line]
    assert lines[0].startswith("# ")
    for line in lines:
        if not line.startswith("#"):
            assert (ROOT / line.split('"')[1]).is_file(), line


def test_ci_runs_the_canonical_command_with_the_pinned_version() -> None:
    commands = [str(step.get("run", "")) for step in _steps("pyright")]
    assert any(re.search(r"(^|/)ruff check \.$", command) for command in commands)
    pins = (ROOT / "requirements/dev.txt").read_text(encoding="utf-8")
    assert re.search(r"^ruff==\d+\.\d+\.\d+ ", pins, re.MULTILINE)
