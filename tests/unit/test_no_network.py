from __future__ import annotations

import ast
from pathlib import Path

import pytest

import doskeep

pytestmark = pytest.mark.unit

PACKAGE = Path(doskeep.__file__).parent
# Modules that reach the network, or exist only to.
NETWORK_MODULES = frozenset(
    {
        "socket",
        "ssl",
        "http",
        "urllib",
        "ftplib",
        "smtplib",
        "poplib",
        "imaplib",
        "telnetlib",
        "xmlrpc",
        "socketserver",
        "asyncio",
        "requests",
        "httpx",
        "urllib3",
        "aiohttp",
        "pycurl",
        "websocket",
        "websockets",
    }
)


def network_imports(source: str) -> list[str]:
    """Return every module a piece of source imports from the network set."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name | ast.Attribute)
            and getattr(node.func, "attr", getattr(node.func, "id", ""))
            in {"import_module", "__import__"}
            and node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            names = [node.args[0].value]
        else:
            continue
        found += [name for name in names if name.split(".")[0] in NETWORK_MODULES]
    return found


@pytest.mark.parametrize(
    "source",
    [
        "import socket\n",
        "import urllib.request\n",
        "from http import client\n",
        "from ssl import create_default_context\n",
        "import requests as r\n",
        "import importlib\nimportlib.import_module('ftplib')\n",
        "__import__('socket')\n",
    ],
)
def test_the_guard_sees_a_network_import(source: str) -> None:
    assert network_imports(source)


@pytest.mark.parametrize(
    "source",
    [
        "import subprocess\n",
        "from xml.sax.saxutils import escape\n",
        '"""Never imports socket or urllib."""\n',
        "from . import http_like\n",
    ],
)
def test_the_guard_ignores_the_rest(source: str) -> None:
    assert not network_imports(source)


def test_no_module_imports_a_network_library() -> None:
    modules = sorted(PACKAGE.rglob("*.py"))
    assert modules

    found = {
        path.relative_to(PACKAGE).as_posix(): names
        for path in modules
        if (names := network_imports(path.read_text(encoding="utf-8")))
    }

    assert found == {}
