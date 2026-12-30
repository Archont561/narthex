"""The CLI reads and checks the manifest it writes for an app, and projects it as OpenCLI."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from pytest_bdd import given, parsers, scenarios, then
from tests.cli.support import GOLDEN, canonical_project, python
from tests.support import SRC, Result, Sandbox

from narthex_tools.services import opencli

scenarios("cli/manifest.feature")

#: A package a sandbox writes: the model in a module of its own, so its import path is not the app's.
MODELS = '''\
"""Models."""

from dataclasses import dataclass


@dataclass
class Invoice:
    """One invoice."""

    number: int
    customer: str
'''


#: The app that returns one, in the package with the model.
STORE_CLI = '''\
"""A CLI."""

from narthex import App

from shop.models import Invoice

app = App("store")


@app.cmd
def show() -> Invoice:
    """Show one."""
    return Invoice(1, "Ada")
'''


#: What a process without the app on its path reads out of the manifest.
READER = '''\
"""Read a manifest the way a client generator would, with nothing of the app importable."""

import json
import pathlib

written = json.loads(pathlib.Path(r"MANIFEST").read_text(encoding="utf-8"))
returns = written["commands"][0]["command"]["returns"]
qualname = returns["qualnames"][0]
body = written["$defs"][qualname]
print(
    json.dumps(
        {
            "qualname": qualname,
            "ref": "#/$defs/" + qualname,
            "kind": body["x-narthex-model"],
            "fields": list(body["properties"]),
        }
    )
)
'''


class TestManifestQualnames:
    """Qualified model names let a CLI reader resolve definitions without importing the app."""

    def test_a_moved_model_makes_the_manifest_stale(self, sandbox: Sandbox) -> None:
        """The class moves to another module; the stored manifest records that its import path changed."""
        source = STORE_CLI.replace("shop.models", "shop.services.models")
        sandbox.project(canonical_project("shop", source, extra={"shop/services/models.py": MODELS}))
        written = python("narthex_tools", "manifest", "--path", str(sandbox.tmp), cwd=sandbox.tmp, path=str(SRC))
        assert written.returncode == 0, written.stderr
        assert '"shop.services.models.Invoice"' in written.stdout
        (sandbox.tmp / "narthex.json").write_text(written.stdout, encoding="utf-8")
        fresh = python("narthex_tools", "check", "--path", str(sandbox.tmp), cwd=sandbox.tmp, path=str(SRC))
        assert fresh.returncode == 0, fresh.stdout + fresh.stderr

        models = sandbox.tmp / "shop" / "services" / "models.py"
        moved_to = sandbox.tmp / "shop" / "services" / "billing.py"
        moved_to.write_text(models.read_text(encoding="utf-8"), encoding="utf-8")
        models.unlink()
        moved_source = source.replace("shop.services.models", "shop.services.billing")
        sandbox.project(canonical_project("shop", moved_source))
        moved = python("narthex_tools", "check", "--path", str(sandbox.tmp), cwd=sandbox.tmp, path=str(SRC))
        assert moved.returncode == 1
        assert "the manifest has gone stale" in moved.stdout
        assert "shop.services.billing.Invoice" in moved.stdout

    def test_a_manifest_is_read_by_a_process_that_never_imported_the_app(self, tmp_path: Path, sandbox: Sandbox) -> None:
        """The generated definitions resolve in a process where the app package is unavailable."""
        sandbox.project({"shop/__init__.py": "", "shop/models.py": MODELS, "shop/cli.py": STORE_CLI})
        printed = python("narthex_tools", "manifest", "--path", str(sandbox.tmp), cwd=sandbox.tmp, path=str(SRC))
        assert printed.returncode == 0, printed.stderr
        (sandbox.tmp / "narthex.json").write_text(printed.stdout, encoding="utf-8")
        assert '"shop.models.Invoice"' in printed.stdout

        elsewhere = tmp_path / "elsewhere"
        elsewhere.mkdir()
        reader = elsewhere / "read.py"
        reader.write_text(READER.replace("PACKAGE", "shop").replace("MANIFEST", str(sandbox.tmp / "narthex.json")), encoding="utf-8")
        blind = python("shop.models", cwd=elsewhere, path=str(elsewhere))
        assert blind.returncode != 0
        assert "No module named" in blind.stderr
        done = python("read", cwd=elsewhere, path=str(elsewhere))
        assert done.returncode == 0, done.stderr
        report = json.loads(done.stdout)
        assert report["ref"] == f"#/$defs/{report['qualname']}"
        assert report["qualname"] == "shop.models.Invoice"
        assert report["kind"] == "dataclass"
        assert report["fields"] == ["number", "customer"]


#: The app the OpenCLI scenarios and goldens describe: a command with a model
#: return, a command with a positional, a flag with a default and a flag with
#: choices, and a group mounted under the app -- the nesting the projection has
#: to find in the IR's ``apps``, not ``commands``.
OCS_CLI = '''\
"""A store that sells and refunds."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from narthex import App, CommandGroup

app = App("store", help="A store.")


@dataclass
class Invoice:
    """One invoice."""

    number: int
    customer: str


@app.cmd
def show() -> Invoice:
    """Show one."""
    return Invoice(1, "Ada")


@app.cmd
def sell(sku: str, *, times: int = 2, mode: Literal["retail", "wholesale"] = "retail") -> str:
    """Sell one SKU."""
    return f"{times} x {sku} ({mode})"


billing = CommandGroup("billing", help="Money back.")


@billing.cmd
def refund(invoice: int, *, reason: str = "unknown") -> str:
    """Refund one invoice."""
    return f"refunded {invoice}: {reason}"


app.include(billing)


def main() -> None:
    """Run the command line."""
    app.run()
'''


def ocs_project(sandbox: Sandbox, name: str = "store") -> Path:
    """The OCS app as a project a ``narthex`` command line finds through its script entry point."""
    root = sandbox.tmp / name
    source = root / "src" / name / "cli.py"
    source.parent.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(f'[project]\nname = "{name}"\n\n[project.scripts]\n{name} = "{name}.cli:main"\n', encoding="utf-8")
    source.write_text(OCS_CLI, encoding="utf-8")
    return root


@given("a store that sells and refunds", target_fixture="project")
def a_store_that_sells_and_refunds(sandbox: Sandbox) -> Path:
    """The project every OpenCLI scenario runs against."""
    return ocs_project(sandbox)


@then(parsers.parse('the JSON output says "{path}" is {value}'))
def the_json_output_says(result: Result, path: str, value: str) -> None:
    """What the document on stdout holds at a dotted path, compared as JSON.

    A Gherkin string cannot carry the quotes the assertion needs without a
    backslash that would then be searched for, so the quotes live in the JSON
    value instead -- the step says the path, the value says itself.
    """
    found: object = json.loads(result.out)
    for key in path.split("."):
        found = found[key]  # type: ignore[index]
    assert found == json.loads(value)


class TestTheOpenCLIFormat:
    """TASK-49: ``--format opencli`` is a projection that validates, and changes nothing else.

    The schema is vendored from upstream (``spectreconsole/open-cli``, the
    repository behind opencli.org) and the two pins -- the OCS version and the
    schema URL -- are asserted against the projection's own constants, because
    upstream calls the specification a proposal and a proposal moves.
    """

    @staticmethod
    def schema() -> dict:
        return json.loads((Path(__file__).parent.parent / "fixtures" / "opencli.schema.json").read_text(encoding="utf-8"))

    @staticmethod
    def emitted(sandbox: Sandbox, *flags: str) -> dict:
        root = ocs_project(sandbox)
        written = python("narthex_tools", "manifest", "--format", "opencli", *flags, "--path", str(root), cwd=root, path=str(SRC))
        assert written.returncode == 0, written.stdout + written.stderr
        return json.loads(written.stdout)

    def test_the_document_validates_against_the_upstream_schema(self, sandbox: Sandbox) -> None:
        """AC#1: what the command emits is an OpenCLI Description the published schema accepts."""
        document = self.emitted(sandbox)
        jsonschema.validate(document, self.schema())
        assert document["opencli"] == opencli.OPENCLI
        assert document["$schema"] == opencli.SCHEMA_URL

    def test_the_nested_group_is_in_the_document(self, sandbox: Sandbox) -> None:
        """The spike's finding: a mounted group lives in the IR's ``apps`` and must survive the walk."""
        document = self.emitted(sandbox)
        billing = next(child for child in document["command"]["commands"] if child["name"] == "billing")
        assert billing["description"] == "Money back."
        assert [grandchild["name"] for grandchild in billing["commands"]] == ["refund"]
        refund = billing["commands"][0]
        assert refund["arguments"][0]["name"] == "invoice"
        assert refund["options"][0]["name"] == "--reason"

    def test_the_default_format_is_still_the_ir(self, sandbox: Sandbox) -> None:
        """AC#2: without ``--format`` the output is the narthex document, byte for byte as before."""
        root = ocs_project(sandbox)
        written = python("narthex_tools", "manifest", "--path", str(root), cwd=root, path=str(SRC))
        assert written.returncode == 0, written.stdout + written.stderr
        document = json.loads(written.stdout)
        assert document["ir"] == 1
        assert "$schema" not in document

    def test_check_stays_narthex_only(self, sandbox: Sandbox) -> None:
        """AC#2: the drift check has no opinion about a projection."""
        root = ocs_project(sandbox)
        checked = python("narthex_tools", "manifest", "--check", "--format", "opencli", "--path", str(root), cwd=root, path=str(SRC))
        assert checked.returncode == 2, checked.stdout + checked.stderr
        assert "narthex manifest only" in checked.stdout + checked.stderr

    def test_an_unknown_format_is_refused_with_the_ones_there_are(self, sandbox: Sandbox) -> None:
        root = ocs_project(sandbox)
        refused = python("narthex_tools", "manifest", "--format", "yaml", "--path", str(root), cwd=root, path=str(SRC))
        assert refused.returncode == 2, refused.stdout + refused.stderr
        assert "unknown format" in refused.stdout + refused.stderr


class TestTheOpenCLIIsTheGolden:
    """TASK-49 AC#3: the projection for the reference app, pinned byte for byte.

    A golden is what a review reads: a diff in ``tests/golden/opencli`` is the
    change in the projection, nothing else. Re-bake with ``test_rebake`` and
    read the diff, as with the client goldens.
    """

    GOLDEN = GOLDEN / "opencli" / "store.json"

    @staticmethod
    def text(sandbox: Sandbox) -> str:
        root = ocs_project(sandbox)
        written = python("narthex_tools", "manifest", "--format", "opencli", "--path", str(root), cwd=root, path=str(SRC))
        assert written.returncode == 0, written.stdout + written.stderr
        return written.stdout

    def test_the_file_is_the_golden(self, sandbox: Sandbox) -> None:
        expected = self.GOLDEN
        assert expected.is_file(), f"bake it: pytest {__file__} -k rebake"
        assert self.text(sandbox) == expected.read_text(encoding="utf-8"), (
            f"the OpenCLI document drifted from {expected}; if the change is intended, re-bake and read `git diff`"
        )

    def test_rebake(self, sandbox: Sandbox, request: pytest.FixtureRequest) -> None:
        """Write the golden instead of comparing -- opt-in, because rebaking on every run compares nothing."""
        if not request.config.getoption("--update-goldens", default=False):
            pytest.skip("pass --update-goldens to re-bake the OpenCLI golden")
        self.GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        self.GOLDEN.write_text(self.text(sandbox), encoding="utf-8")
