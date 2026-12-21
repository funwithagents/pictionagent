"""The package's import rules (specs/project.md, "Layout"): the capabilities apart from the app, and
from each other, so they can later be installed into any WICA Interaction app; none of them
needing a robot's libraries, so each imports on a base install; and the app naming no robot type,
so any body WICA Interaction offers runs it."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_PKG = Path(__file__).resolve().parents[1] / "src" / "pictionagent"
# Every capability of the package: each folder of `capabilities/` that is a package.
_CAPABILITIES = tuple(
    sorted(path.parent.name for path in (_PKG / "capabilities").glob("*/__init__.py"))
)
# The robots' type names, as a config's `type` gives them: never in the app's code.
_ROBOT_TYPES = ("reachy", "naoqi")

# What no capability imports, whichever it is.
_NEVER_IN_A_CAPABILITY = (
    "pictionagent.app",
    "wica_interaction.app",
    "wica_interaction.embodiments",
    "reachy_mini_bridge",
    "reachy_mini",
    "naoqi_bridge",
    "qi",
)


def _imports(path: Path) -> set[str]:
    """The modules *path* imports, absolute names, wherever in the file the import sits."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            # `from pictionagent import app` imports the app too.
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def _within(name: str, package: str) -> bool:
    return name == package or name.startswith(package + ".")


@pytest.mark.parametrize("capability", _CAPABILITIES)
def test_a_capability_imports_nothing_of_the_app_the_other_or_a_body(
    capability: str,
) -> None:
    forbidden = _NEVER_IN_A_CAPABILITY + tuple(
        f"pictionagent.capabilities.{other}"
        for other in _CAPABILITIES
        if other != capability
    )
    modules = sorted((_PKG / "capabilities" / capability).rglob("*.py"))
    assert modules

    offending = {
        f"{path.relative_to(_PKG)}: {name}"
        for path in modules
        for name in _imports(path)
        if any(_within(name, package) for package in forbidden)
    }

    assert not offending, sorted(offending)


def test_the_rule_reads_every_form_of_import(tmp_path: Path) -> None:
    module = tmp_path / "m.py"
    module.write_text(
        "import reachy_mini_bridge.errors\n"
        "from pictionagent import app\n"
        "def later():\n"
        "    from wica_interaction.embodiments.reachy import ReachyEmbodiment\n",
        encoding="utf-8",
    )

    found = _imports(module)

    assert _within("reachy_mini_bridge.errors", "reachy_mini_bridge")
    assert "pictionagent.app" in found
    assert "wica_interaction.embodiments.reachy" in found
    assert "reachy_mini_bridge.errors" in found


def _code_strings(path: Path) -> set[str]:
    """The string constants of *path*'s code, its docstrings left out."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
        ):
            body = node.body
            if body and isinstance(body[0], ast.Expr):
                docstrings.add(id(body[0].value))
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    }


def test_there_is_a_capability_to_check() -> None:
    assert "game" in _CAPABILITIES


def test_the_package_names_no_robot_type_in_its_code() -> None:
    # What is said of one body is that body's part of the persona (specs/persona.md); the code
    # decides nothing by a robot's type.
    offending = {
        f"{path.relative_to(_PKG)}: {value!r}"
        for path in sorted(_PKG.rglob("*.py"))
        for value in _code_strings(path)
        if any(robot in value.lower() for robot in _ROBOT_TYPES)
    }

    assert not offending, sorted(offending)


def test_the_robot_type_rule_reads_code_not_docstrings(tmp_path: Path) -> None:
    module = tmp_path / "m.py"
    module.write_text(
        '"""On a Reachy Mini."""\n'
        "def f():\n"
        '    """For the naoqi body."""\n'
        '    return body == "reachy"\n',
        encoding="utf-8",
    )

    assert _code_strings(module) == {"reachy"}
