"""The rules on which doskeep modules each module may import.

A rule names the doskeep modules one module may import; a module that does
not exist yet satisfies its rule, so the test holds as modules are added.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Final

import pytest

import doskeep

pytestmark = pytest.mark.unit

PACKAGE: Final = Path(doskeep.__file__).parent
# Each top-level module, and the doskeep modules it may import; None means any.
ALLOWED: Final[dict[str, frozenset[str] | None]] = {
    "recipe": frozenset(),
    "config": frozenset(),
    "builder": frozenset({"config", "recipe"}),
    "lint": frozenset({"builder", "recipe"}),
    "packaging": frozenset({"builder", "recipe", "packaging"}),
    "game": frozenset(),
    "log": frozenset(),
    "command": frozenset({"config", "log"}),
    "launcher": frozenset({"command", "config", "game", "log"}),
    "cli": None,
}
SOURCES: Final = sorted(
    path for path in PACKAGE.rglob("*.py") if path != PACKAGE / "__init__.py"
)


def module_of(path: Path) -> list[str]:
    """Return a source file's dotted module path inside doskeep."""
    parts = list(path.relative_to(PACKAGE).with_suffix("").parts)
    return parts[:-1] if parts[-1] == "__init__" else parts


def imported(source: str, package: list[str]) -> set[str]:
    """Return the top-level doskeep modules some source imports.

    Args:
        source: The module's text.
        package: The package a relative import starts from, inside doskeep.
    """
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            dotted = [alias.name.split(".") for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                start = ["doskeep", *package[: len(package) - node.level + 1]]
            else:
                start = []
            base = [*start, *(node.module or "").split(".")]
            base = [part for part in base if part]
            dotted = [base, *([*base, alias.name] for alias in node.names)]
        else:
            continue
        found |= {
            parts[1]
            for parts in dotted
            if len(parts) > 1 and parts[0] == "doskeep" and parts[1] in ALLOWED
        }
    return found


def package_of(path: Path) -> list[str]:
    module = module_of(path)
    return module if path.stem == "__init__" else module[:-1]


SPELLINGS: Final[list[tuple[str, list[str], set[str]]]] = [
    ("import doskeep.config\n", [], {"config"}),
    ("from doskeep import game, log\n", [], {"game", "log"}),
    ("from doskeep.builder import BuildError\n", [], {"builder"}),
    ("from . import recipe\n", [], {"recipe"}),
    ("from .packaging import rpm\n", [], {"packaging"}),
    ("from .. import builder\n", ["packaging"], {"builder"}),
    ("from . import deb\n", ["packaging"], {"packaging"}),
    ("import configparser\nfrom typing import Final\n", [], set()),
    ('"""Imports doskeep.cli in prose only."""\n', [], set()),
]


@pytest.mark.parametrize(("source", "package", "modules"), SPELLINGS)
def test_the_check_sees_each_spelling_of_an_import(
    source: str, package: list[str], modules: set[str]
) -> None:
    assert imported(source, package) == modules


def test_every_module_has_a_rule() -> None:
    assert SOURCES
    assert {module_of(path)[0] for path in SOURCES} <= set(ALLOWED)


@pytest.mark.parametrize(
    "path", SOURCES, ids=[".".join(module_of(path)) for path in SOURCES]
)
def test_a_module_imports_only_what_its_rule_allows(path: Path) -> None:
    own = module_of(path)[0]
    allowed = ALLOWED[own]
    found = imported(path.read_text(encoding="utf-8"), package_of(path))

    assert allowed is None or found - allowed - {own} == set()
