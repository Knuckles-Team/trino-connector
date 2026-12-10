"""Negative test for the retired-connector gate (CONN-TRINO-CONNECTOR-R013).

``scripts/check_connector_contract.py`` must (a) pass on this repository and
(b) actually reject a project that imports the retired ``agent_utilities``
runtime or the retired ``MCP_TOOL_MODE`` setting. A gate that cannot fail is
not a gate; the synthetic fixture proves detection, the repo run proves
cleanliness.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.spec("CONN-TRINO-CONNECTOR-R013")


REPO_ROOT = Path(__file__).resolve().parents[1]
CHECKER_PATH = REPO_ROOT / "scripts" / "check_connector_contract.py"
FIXTURE_ROOT = Path(__file__).resolve().parent / "_stale_import_fixture"

_STALE_PYPROJECT = """\
[project]
name = "stale-connector"
version = "0.0.0"
dependencies = ["agent-connector-sdk"]
"""

_STALE_MODULE = """\
import agent_utilities
from agent_utilities.core import runner

MODE = "MCP_TOOL_MODE"
"""


def _load_checker():
    spec = importlib.util.spec_from_file_location(
        "check_connector_contract", CHECKER_PATH
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("check_connector_contract", module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def stale_project():
    """A synthetic retired-API project, removed after the test."""
    (FIXTURE_ROOT / "stale_connector").mkdir(parents=True, exist_ok=True)
    (FIXTURE_ROOT / "pyproject.toml").write_text(_STALE_PYPROJECT, encoding="utf-8")
    (FIXTURE_ROOT / "stale_connector" / "__init__.py").write_text(
        _STALE_MODULE, encoding="utf-8"
    )
    try:
        yield FIXTURE_ROOT
    finally:
        import shutil

        shutil.rmtree(FIXTURE_ROOT, ignore_errors=True)


def test_repo_passes_the_contract_gate():
    checker = _load_checker()
    violations = checker.check_project(REPO_ROOT, "trino_connector")
    assert violations == [], f"contract gate violations: {violations}"


def test_repo_dependency_is_the_real_sdk():
    import tomllib

    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    names = {
        dep.split("[")[0].split("<")[0].split(">")[0].split("=")[0].strip().lower()
        for dep in project.get("dependencies", [])
    }
    assert "scion-sdk" in names
    assert "agent-connector-sdk" not in names


def test_stale_import_is_detected(stale_project):
    checker = _load_checker()
    violations = checker.check_project(stale_project, "stale_connector")
    joined = "\n".join(violations)
    assert "agent_utilities" in joined
    assert "MCP_TOOL_MODE" in joined


def test_missing_sdk_dependency_is_detected(stale_project):
    checker = _load_checker()
    (stale_project / "pyproject.toml").write_text(
        '[project]\nname = "x"\nversion = "0"\ndependencies = ["httpx"]\n',
        encoding="utf-8",
    )
    violations = checker.check_project(stale_project, "stale_connector")
    assert any("scion-sdk" in violation for violation in violations)
