"""Project and settings diagnostics exposed by ``check`` and ``doctor``."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.cli.support import canonical_project, run

if TYPE_CHECKING:
    from tests.support import Sandbox


APP = '''from narthex import App

app = App("{name}")

@app.cmd
def hello() -> str:
    """Say hello."""
    return "hello"
'''

SETTINGS = """from dataclasses import dataclass
from narthex import Field

@dataclass
class Config:
    name: str = Field(default="demo")
"""

SETTINGS_APP = '''from narthex import App, Settings
from .settings import Config

app = App("{name}", settings=Settings(Config))

@app.cmd
def hello() -> str:
    """Say hello."""
    return "hello"
'''


def project_files(package: str, source: str, *, module: str = "app", declarations: str = "", src: bool = True) -> dict[str, str]:
    """A loadable project with the canonical tree and explicit declarations."""
    entry = f"{package}.{module}:app"
    metadata = f'[project]\nname = "{package}"\n\n[tool.narthex]\npackage = "{package}"\nentry_point = "{entry}"\n{declarations}'
    return canonical_project(package, source.format(name=package), module=module, src=src, extra={"pyproject.toml": metadata})


class TestProjectDiagnostics:
    def test_a_declared_settings_model_must_be_on_the_app(self, sandbox: Sandbox) -> None:
        package = "missing_settings"
        files = project_files(package, APP, declarations=f'settings = "{package}.settings:Config"\n')
        files[f"src/{package}/settings.py"] = SETTINGS
        sandbox.project(files)

        code, _, out, _ = run("--json", "check", "--path", str(sandbox.tmp))

        assert code == 1
        findings = json.loads(out)["findings"]
        assert [item["rule"] for item in findings] == ["settings"]
        assert "has no Settings service" in findings[0]["message"]
        assert f"{package}.settings:Config" in findings[0]["message"]

    def test_an_invalid_project_settings_declaration_is_a_finding(self, sandbox: Sandbox) -> None:
        package = "invalid_project_settings"
        sandbox.project(project_files(package, APP, declarations='settings = "not-a-target"\n'))

        code, _, out, _ = run("--json", "check", "--path", str(sandbox.tmp))

        assert code == 1
        findings = json.loads(out)["findings"]
        assert len(findings) == 1
        assert findings[0]["rule"] == "project"
        assert "settings.model must be a module:attribute reference" in findings[0]["message"]

    def test_invalid_settings_are_reported_as_findings(self, sandbox: Sandbox) -> None:
        package = "invalid_settings"
        source = """from narthex import App, Settings

class Config:
    pass

app = App("invalid_settings", settings=Settings(Config))
"""
        sandbox.project(project_files(package, source))

        code, _, out, _ = run("--json", "check", "--path", str(sandbox.tmp))

        assert code == 1
        findings = json.loads(out)["findings"]
        assert len(findings) == 1
        assert "settings: the model must be a dataclass" in findings[0]["message"]

    def test_a_non_settings_service_is_a_finding_not_a_traceback(self, sandbox: Sandbox) -> None:
        package = "wrong_settings"
        source = 'from narthex import App\napp = App("wrong_settings", settings=object())\n'
        sandbox.project(project_files(package, source))

        code, _, out, err = run("--json", "check", "--path", str(sandbox.tmp))

        assert code == 1
        assert err == ""
        findings = json.loads(out)["findings"]
        assert len(findings) == 1
        assert findings[0]["rule"] == "settings"
        assert "must be a Settings service" in findings[0]["message"]

    def test_a_missing_required_generated_file_names_its_template(self, sandbox: Sandbox) -> None:
        package = "missing_generated"
        declarations = f"""[[tool.narthex.generated]]
path = "src/{package}/__main__.py"
template = "scaffold/__main__.py.j2"
sha256 = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
"""
        files = project_files(package, APP, declarations=declarations)
        files.pop(f"src/{package}/__main__.py")
        sandbox.project(files)

        code, _, out, _ = run("--json", "check", "--path", str(sandbox.tmp))

        assert code == 1
        finding = json.loads(out)["findings"][0]
        assert finding["rule"] == "layout-missing"
        assert f"src/{package}/__main__.py" in finding["message"]
        assert "scaffold/__main__.py.j2" in finding["message"]

    def test_a_declared_src_project_reports_the_one_missing_canonical_file(self, sandbox: Sandbox) -> None:
        package = "missing_provider"
        files = project_files(package, APP)
        files.pop(f"src/{package}/providers.py")
        sandbox.project(files)

        code, _, out, _ = run("--json", "check", "--path", str(sandbox.tmp))

        assert code == 1
        findings = json.loads(out)["findings"]
        assert [item["rule"] for item in findings] == ["layout-missing"]
        assert findings[0]["message"] == f"src/{package}/providers.py: required canonical file is missing"

    def test_a_flat_canonical_app_does_not_require_a_cli_directory(self, sandbox: Sandbox) -> None:
        package = "flat_demo"
        files = project_files(package, APP, src=False)
        assert f"{package}/app.py" in files
        assert not any(path.startswith("src/") for path in files)
        sandbox.project(files)

        code, _, out, _ = run("--json", "check", "--path", str(sandbox.tmp))

        assert code == 0, out
        assert json.loads(out)["findings"] == []

    def test_target_doctor_reports_settings_and_optional_config_presence(self, sandbox: Sandbox) -> None:
        package = "settings_demo"
        files = project_files(
            package,
            SETTINGS_APP,
            declarations=f'settings = "{package}.settings:Config"\n',
        )
        files[f"src/{package}/settings.py"] = SETTINGS
        sandbox.project(files)
        code, _, out, err = run("--json", "check", "--path", str(sandbox.tmp))
        assert code == 0, out + err
        assert json.loads(out)["findings"] == []

        argv = ("--json", "doctor", "--target", f"{package}.app:app", "--path", str(sandbox.tmp))
        code, _, out, err = run(*argv)
        assert code == 0, err
        rows = {row["check"]: row for row in json.loads(out)}
        assert rows["target"]["found"] == f"{package}.app:app"
        assert rows["settings"]["found"] == "Config"
        assert f"{package}.settings:Config" in rows["settings"]["what"]
        assert rows["config"]["found"] == "absent"

        (sandbox.tmp / f"{package}.toml").write_text('name = "local"\n', encoding="utf-8")
        code, _, out, err = run(*argv)
        assert code == 0, err
        rows = {row["check"]: row for row in json.loads(out)}
        assert rows["config"]["found"] == f"{package}.toml"

    def test_target_doctor_distinguishes_missing_settings_from_missing_config(self, sandbox: Sandbox) -> None:
        package = "doctor_without_settings"
        files = project_files(package, APP, declarations=f'settings = "{package}.settings:Config"\n')
        files[f"src/{package}/settings.py"] = SETTINGS
        sandbox.project(files)

        code, _, out, err = run("--json", "doctor", "--target", f"{package}.app:app", "--path", str(sandbox.tmp))

        assert code == 0, err
        rows = {row["check"]: row for row in json.loads(out)}
        assert rows["settings"]["found"] == "missing"
        assert f"{package}.settings:Config" in rows["settings"]["what"]
        assert rows["config"]["found"] == "absent"
