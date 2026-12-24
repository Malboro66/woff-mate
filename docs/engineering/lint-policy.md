# Lint policy

Issue #30. The canonical command is `ruff check .`, run from the repository root
with the version fixed in `requirements/dev.txt`. The Pyright job in CI runs the
same command, so one revision gives the same result in both places.

The rules are in `ruff.toml`, not in `pyproject.toml`, because
`tests/test_ui_adoption.py` authenticates every byte of `pyproject.toml` as part
of the recorded UI evidence. The target is Python 3.10.

## Baseline

Measured with Ruff 0.17.8 on 2026-12-23, before any correction:

| Rules | Subject | Findings | State |
|---|---|---|---|
| `F` | Unused or repeated names, empty f-strings | 81 | Required |
| `E4`, `E7`, `E9` | Import and statement form | 117 | Required |
| `BLE` | Broad `except Exception` | 30 | Required |
| `I` | Import order | 136 | Required |
| `UP` | Older `typing` forms | 678 | Next batches |
| `W` | Trailing and missing white space | 289 | Required |

`E501` (line length) and `ruff format` are not used: they would rewrite most of
the repository without finding a defect.

## Rules for a batch

- One pull request handles one category and changes no behavior. For a change of
  form only, compare the syntax tree of each file before and after.
- Do not mix a batch with a feature or a bug fix, and do not correct findings in
  a source file that another open pull request is changing.
- An exception is a `# noqa: RULE` on the line, with the reason, or an entry in
  `per-file-ignores` with a comment that says why.
- Recorded evidence under `docs/ui/evidence` is excluded and never edited.
- `tests/test_ui_adoption.py` compares a few source files byte by byte with that
  evidence. They have a permanent entry in `per-file-ignores`; do not reformat them.
