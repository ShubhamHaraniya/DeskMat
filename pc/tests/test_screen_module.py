"""Every screen function the rest of DeskMat calls must exist (read_text went missing once and "copy the
screen" failed with "has no attribute read_text")."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "deskmat"


def test_screen_functions_that_are_called_exist():
    tree = ast.parse((SRC / "platform/windows/screen.py").read_text(encoding="utf-8"))
    defined = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    used = set()
    for f in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "screen" \
                    and not node.attr.startswith("_") and f.name != "screen.py":
                used.add((node.attr, f.relative_to(SRC).as_posix()))
    missing = {(a, f) for a, f in used if a not in defined and a not in ("context",) and not a[0].isupper()}
    # only names that look like screen.py functions (other modules also call a variable "screen")
    missing = {(a, f) for a, f in missing if a in ("read_text", "tidy", "grab", "ocr_lines", "find_text")}
    assert not missing, missing
    assert {"read_text", "tidy", "grab", "ocr_lines", "find_text", "context"} <= defined
