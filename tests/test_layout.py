"""The package's import rules (specs/project.md, "Layout"): the capabilities apart from the app, and
from each other, so they can later be installed into any WICA Interaction app; and none of them
needing the robot's libraries, so both import on a base install."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

_PKG = Path(__file__).resolve().parents[1] / "src" / "pictionagent"
_CAPABILITIES = ("game", "celebrate")

# What no capability imports, whichever it is.
_NEVER_IN_A_CAPABILITY = (
    "pictionagent.app",
    "wica_interaction.app",
    "wica_interaction.embodiments",
    "reachy_mini_bridge",
    "reachy_mini",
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
