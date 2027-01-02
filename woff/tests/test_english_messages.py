"""Every message the application shows, logs or writes is in English."""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SHIPPED = sorted(
    path for path in (*(ROOT / "woff").rglob("*.py"), *ROOT.glob("*.py"))
    if "tests" not in path.parts
)
PORTUGUESE = re.compile(
    r"[ãõçÃÕÇ]|\b(não|ficheiros?|erro|falha|nenhuma?|piloto|caminho|vazio|nome|dados"
    r"|esquadr\w+|miss[aã]o|vitórias|pressiona|edita|exemplo|uso|aviso|analisando"
    r"|detectado|atualizado|fadiga|moral|patente|aeronave|resultado|ferido|danos"
    r"|monitorizar|catalogar|padrão|registos?|chaves|campo|biografia|medalhas)\b", re.I)
# Not messages: words read from game files or from files older versions wrote.
SOURCE_VOCABULARY = {
    ("maps.py", "aeronautique"),
    ("discovery.py", "SESSÃO DE DESCOBERTA"),
    # The French title of a source.
    ("squadron_past.py", "Source: Albin Denis, Les escadrilles françaises, albindenis.free.fr"),
}


def _messages(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {
        id(node.body[0].value) for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.body and isinstance(node.body[0], ast.Expr)
    }
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docstrings
                and (path.name, node.value) not in SOURCE_VOCABULARY):
            yield node.lineno, node.value


@pytest.mark.parametrize("path", SHIPPED, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_shipped_messages_are_in_english(path: Path) -> None:
    found = [(line, text) for line, text in _messages(path) if PORTUGUESE.search(text)]
    if path.name == "narrative_generator.py":
        pytest.skip("diary prose has its own language test")
    assert not found
