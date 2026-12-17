"""The CLI reads and checks the manifest it writes for an app."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.cli.support import python
from tests.support import SRC, Sandbox

if TYPE_CHECKING:
    from pathlib import Path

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
        sandbox.project({"shop/__init__.py": "", "shop/models.py": MODELS, "shop/cli.py": STORE_CLI})
        written = python("narthex_tools", "manifest", "--path", str(sandbox.tmp), cwd=sandbox.tmp, path=str(SRC))
        assert written.returncode == 0, written.stderr
        assert '"shop.models.Invoice"' in written.stdout
        (sandbox.tmp / "narthex.json").write_text(written.stdout, encoding="utf-8")
        fresh = python("narthex_tools", "check", "--path", str(sandbox.tmp), cwd=sandbox.tmp, path=str(SRC))
        assert fresh.returncode == 0, fresh.stdout + fresh.stderr

        models = sandbox.tmp / "shop" / "models.py"
        moved_to = sandbox.tmp / "shop" / "billing.py"
        moved_to.write_text(models.read_text(encoding="utf-8"), encoding="utf-8")
        models.unlink()
        sandbox.project({"shop/cli.py": STORE_CLI.replace("shop.models import Invoice", "shop.billing import Invoice")})
        moved = python("narthex_tools", "check", "--path", str(sandbox.tmp), cwd=sandbox.tmp, path=str(SRC))
        assert moved.returncode == 1
        assert "the manifest has gone stale" in moved.stdout
        assert "shop.billing.Invoice" in moved.stdout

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
