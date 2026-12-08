"""The package does not reach the network, and it does not run caption text."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "living_canvas"
FORBIDDEN = {
    "requests",
    "urllib",
    "http",
    "socket",
    "ftplib",
    "smtplib",
    "telnetlib",
    "openai",
    "anthropic",
}


def _modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append(node.module.split(".")[0])
    return found


def test_no_network_or_ai_imports():
    for path in ROOT.rglob("*.py"):
        bad = [name for name in _modules(path) if name in FORBIDDEN]
        assert not bad, f"{path.name} imports {bad}"


def test_no_shell_eval_or_urls():
    for path in ROOT.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "http://" not in text
        assert "https://" not in text
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name) and func.id in {"eval", "exec", "compile"}:
                raise AssertionError(f"{path.name} calls {func.id}")
            if isinstance(func, ast.Attribute) and func.attr in {"system", "popen"}:
                raise AssertionError(f"{path.name} calls {func.attr}")
            for keyword in node.keywords:
                if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant):
                    assert keyword.value.value is False
