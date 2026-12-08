"""Dependencies must point inward: domain <- application <- adapters."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).parents[1] / "src" / "stock_advisor"
VENDORS = {"streamlit", "openai", "anthropic", "yfinance", "sqlite3", "requests", "httpx"}
FORBIDDEN = {
    "domain": VENDORS | {"stock_advisor.adapters", "stock_advisor.application",
                         "stock_advisor.bootstrap"},
    "application": VENDORS | {"stock_advisor.adapters", "stock_advisor.bootstrap"},
}


def imported_modules(path: Path):
    package = ["stock_advisor", *path.relative_to(SRC).parts[:-1]]
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            yield from (f"{module}.{alias.name}" for alias in node.names)


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_inner_layers_do_not_import_outer_ones(layer):
    files = list((SRC / layer).rglob("*.py"))
    assert files
    broken = [
        f"{path.name} imports {module}"
        for path in files
        for module in imported_modules(path)
        if any(module == bad or module.startswith(bad + ".") for bad in FORBIDDEN[layer])
    ]
    assert not broken
