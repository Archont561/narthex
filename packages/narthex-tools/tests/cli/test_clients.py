"""``narthex clients``: a typed client for an app, generated from its manifest.

The claim this module checks is not "the generator ran". It is that the file it
writes is a *client*: it compiles under the target's own strictest setting, it runs
against a live app, and what it returns is the model the command returns rather
than `unknown`.

The second half only works because the manifest carries `$defs` (TASK-51). Without
it a generator can see the name `Invoice` and nothing about its fields, and
emitting `interface Invoice {}` would typecheck and then lie to every caller.

Compiling is done by the real tools, not by a parser of this package's own:

===========  =========================================
python       ``compile()`` of the generated file
typescript   ``tsc --strict --noEmit`` (skipped without `tsc`)
rust         ``rustc --edition 2021`` (skipped without `rustc`)
===========  =========================================

A missing tool skips only outside Pixi, so a developer with a bare Python
installation can still run the rest of the suite. Inside the locked Pixi `py`
environment, a missing compiler or runtime fails: the dependency is part of the
gate, not optional coverage.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import types
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, parsers, scenarios, then
from tests.cli.support import GOLDEN, run

from narthex import App, NarthexError
from narthex.templating.environment import environment
from narthex_tools.adapters import clients
from narthex_tools.adapters.clientgen.schema_names import field_identifiers, identifiers
from narthex_tools.providers import client_generator

if TYPE_CHECKING:
    from tests.support import Sandbox

scenarios("cli/clients.feature")


def run_client_process(args: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
    """Run a test-owned compiler or generated probe with an argv list and no shell."""
    return subprocess.run(args, shell=False, **options)  # noqa: S603


@given('a project whose command "greet" returns a model', target_fixture="project")
def a_project_with_a_model(sandbox: Sandbox) -> Path:
    return model_project(sandbox)


def model_project(sandbox: Sandbox, name: str = "shop") -> Path:
    """A project with one command, and the command returns a dataclass.

    Written rather than scaffolded: ``narthex new`` refuses a directory that is
    already there, and three scenarios want this same project in three different
    states. The template it would have copied is checked by its own tests; what
    these scenarios need is the one thing that matters here, which is a model in
    ``$defs``.
    """
    root = sandbox.tmp / name
    source = root / "src" / name / "cli.py"
    source.parent.mkdir(parents=True, exist_ok=True)
    # `narthex` finds the app through the project's script entry point, the same
    # way it does for any project, so the manifest here is the scaffold's own.
    (root / "pyproject.toml").write_text(f'[project]\nname = "{name}"\n\n[project.scripts]\n{name} = "{name}.cli:main"\n', encoding="utf-8")
    source.write_text(
        f'"""{name}: a tool with a model-returning command."""\n'
        "\n"
        "from __future__ import annotations\n"
        "\n"
        "from dataclasses import dataclass\n"
        "\n"
        "from narthex import App\n"
        "\n"
        f'app = App("{name}", help="A shop.")\n'
        "\n"
        "\n"
        "@dataclass\n"
        "class Greeting:\n"
        '    """One greeting."""\n'
        "\n"
        "    text: str\n"
        "\n"
        "\n"
        "@app.cmd\n"
        'def greet(*, name: str = "world") -> Greeting:\n'
        '    """Greet someone."""\n'
        '    return Greeting(f"Hello, {name}!")\n'
        "\n"
        "\n"
        "def main() -> None:\n"
        '    """Run the command line."""\n'
        "    app.run()\n",
        encoding="utf-8",
    )
    return root


@given('a project that already has the client "python"', target_fixture="project")
def a_project_that_already_has_the_client(sandbox: Sandbox) -> Path:
    """The model project with a client in it, written by the tool that writes clients."""
    root = model_project(sandbox, "greeter")
    code, _, _, err = run("clients", cwd=root)
    assert code == 0, err
    return root


@given('a project whose client "python" is edited by hand', target_fixture="project")
def a_project_whose_client_is_edited(sandbox: Sandbox) -> Path:
    """The same, with the file changed -- the case a generator must not silently discard."""
    root = a_project_that_already_has_the_client(sandbox)
    (root / "client.py").write_text("edited by a person\n", encoding="utf-8")
    return root


APP = '''\
"""A cafe."""

from dataclasses import dataclass

from narthex import App, Option


@dataclass
class Invoice:
    """One invoice."""

    id: int
    customer: str


app = App("cafe-cli", help="A cafe.")


@app.cmd
def show(invoice_id: int, *, verbose: bool = Option(False, help="Say more")) -> Invoice:
    """Show one invoice."""
    return Invoice(invoice_id, "Ada")


@app.cmd
def count() -> int:
    """How many."""
    return 3


@app.cmd
def nothing() -> None:
    """Nothing at all."""


@app.cmd
def enabled(*, enabled: bool = Option(True, env="CAFE_ENABLED", help="Whether it is enabled")) -> bool:
    """Return the explicit or default enabled state."""
    return enabled


@app.cmd
def maybe_text() -> str | None:
    """Return a nullable scalar with no value."""
    return None


@app.cmd
def from_env(*, token: str = Option(env="CAFE_TOKEN")) -> str:
    """Return a required value supplied by the environment."""
    return token
'''


@dataclass
class Receipt:
    """A model at module level, so its fields are readable where it is defined."""

    id: int


@dataclass
class NullableResult:
    """A result that distinguishes required and optional nullable fields."""

    required: str | None
    optional: str | None = None


class Shade(Enum):
    """A string enum returned by the Rust regression app."""

    RED = "red"
    BLUE = "blue"


MAIN = '''\
"""``python -m cafe``."""

import sys

from cafe.cli import app

sys.exit(app.run(sys.argv[1:]))
'''

MATRIX_COMMAND = '''\\

@app.cmd
def matrix() -> list[list[int]]:
    """Return a nested list of integers."""
    return [[1, 2], [3, 4]]
'''


def project(sandbox: Sandbox) -> Path:
    """A project with one command that returns a model, one that returns an int, one that returns nothing."""
    return sandbox.project({"cafe/__init__.py": "", "cafe/cli.py": APP, "cafe/__main__.py": MAIN})


def project_with_matrix(sandbox: Sandbox) -> Path:
    """The live client project also returns a nested primitive list."""
    return sandbox.project({"cafe/__init__.py": "", "cafe/cli.py": APP + MATRIX_COMMAND, "cafe/__main__.py": MAIN})


class TestManifestVersion:
    def test_client_generation_requires_the_current_ir_marker(self) -> None:
        with pytest.raises(NarthexError, match="missing IR version"):
            client_generator.generate({"name": "shop", "commands": []}, "python")
        with pytest.raises(NarthexError, match="unsupported IR version 2"):
            client_generator.generate({"ir": 2, "name": "shop", "commands": []}, "python")


def special_types_document() -> dict[str, Any]:
    """A manifest exercising enum and nullable model results."""
    app = App("special-types")

    @app.cmd
    def nullable() -> NullableResult:
        """Return nullable data."""
        return NullableResult(None)

    @app.cmd
    def shade() -> Shade:
        """Return a string enum."""
        return Shade.RED

    @app.cmd
    def maybe_text() -> str | None:
        """Return a nullable scalar."""
        return None

    return app.document()


def nested_list_document() -> dict[str, Any]:
    """An app with a nested primitive result and no `$defs`."""
    app = App("nested-results")

    @app.cmd
    def matrix() -> list[list[int]]:
        """Return nested integer rows."""
        return [[1, 2], [3, 4]]

    return app.document()


def _manifest_param(name: str, *, flag: str | None = None, typ: str = "str", required: bool = False) -> dict[str, Any]:
    """One minimal, manifest-shaped command input for generator edge cases."""
    return {
        "name": name,
        "type": typ,
        "positional": False,
        "flag": flag if flag is not None else f"--{name.replace('_', '-')}",
        "required": required,
        "default": None,
        "choices": None,
        "help": None,
        "variadic": False,
        "secret": False,
        "env": None,
    }


def _manifest_command(
    name: str,
    *,
    params: list[dict[str, Any]] | None = None,
    returns: str = "str",
    qualnames: list[str] | None = None,
) -> dict[str, Any]:
    """One leaf in the shape the manifest reader consumes."""
    return {
        "kind": "command",
        "name": name,
        "command": {
            "summary": f"Run {name}.",
            "description": "",
            "returns": {"type": returns, "qualnames": qualnames or []},
            "params": params or [],
            "mcp": None,
            "builtin": False,
        },
    }


def identifier_audit_document() -> tuple[dict[str, Any], dict[str, Any]]:
    """A hand-authored manifest with keywords, invalid names and normalization collisions."""
    properties = {
        "type": {"type": "string"},
        "self": {"type": "string"},
        "a-b": {"type": "string"},
        "a_b": {"type": "integer"},
        "2value": {"type": "boolean"},
        "gen": {"type": "string"},
        "__proto__": {"type": "string"},
        "class": {"type": "string"},
        "class_": {"type": "string"},
        "__post_init__": {"type": "string"},
        "_": {"type": "string"},
    }
    defs = {
        "pkg.models.3DModel": {"type": "object", "properties": properties, "required": list(properties)},
        "legacy.models.3DModel": {"type": "object", "properties": {}, "required": []},
        "pkg.models.type": {"type": "object", "properties": {}, "required": []},
        "pkg.models.ClientError": {"type": "object", "properties": {}, "required": []},
        "pkg.models.RunOptions": {"type": "object", "properties": {}, "required": []},
        "pkg.models.String": {"type": "object", "properties": {}, "required": []},
        "pkg.models.Json": {"type": "object", "properties": {}, "required": []},
        "pkg.models.CafeCliClient": {"type": "object", "properties": {}, "required": []},
        "pkg.models.CafeCliError": {"type": "object", "properties": {}, "required": []},
        "pkg.models.Any": {"type": "object", "properties": {}, "required": []},
        "pkg.models.Error": {"type": "object", "properties": {}, "required": []},
        "pkg.models.Object": {"type": "object", "properties": {}, "required": []},
        "pkg.models.execFile": {"type": "object", "properties": {}, "required": []},
        "pkg.models.JSON": {"type": "object", "properties": {}, "required": []},
        "pkg.models.i64": {"type": "object", "properties": {}, "required": []},
    }
    params = [
        _manifest_param("class", flag="--class"),
        _manifest_param("type", flag="--type"),
        _manifest_param("self", flag="--self"),
        _manifest_param("a-b", flag="--dash-a"),
        _manifest_param("a_b", flag="--underscore-a"),
        _manifest_param("options", flag="--options"),
        _manifest_param("__proto__", flag="--proto"),
    ]
    command_rows = [
        _manifest_command("1-run", params=params, returns="3DModel", qualnames=["pkg.models.3DModel"]),
        _manifest_command("1_run"),
        _manifest_command("run"),
        _manifest_command("call"),
        _manifest_command("buildArgv"),
        _manifest_command("execFile"),
        _manifest_command("Error"),
        _manifest_command("Object"),
        _manifest_command("JSON"),
        _manifest_command("run_json"),
        _manifest_command("eval"),
        _manifest_command("arguments"),
        _manifest_command("class"),
        _manifest_command("foo"),
        _manifest_command("afoo"),
        _manifest_command("foo-bar"),
        _manifest_command("foo_bar"),
    ]
    return {"ir": 1, "name": "cafe-cli", "commands": command_rows}, defs


def generate(sandbox: Sandbox, lang: str, out: str = ".") -> Path:
    """Run ``narthex clients`` from the sandbox project and return the file it wrote.

    ``--out`` is relative to the directory the tool runs in, which is the same rule
    ``narthex docs --out`` follows, so the caller passes ``cwd`` rather than
    ``--path``.
    """
    code, _, stdout, stderr = run("clients", "--lang", lang, "--out", out, cwd=sandbox.tmp)
    assert code == 0, stderr or stdout
    return sandbox.tmp / out / clients.FILENAMES[lang]


def require_client_tool(name: str) -> str:
    """Find a client compiler/runtime; a missing Pixi dependency is a test failure, not a skip."""
    executable = shutil.which(name)
    if executable is not None:
        return executable
    message = f"{name} is required by the client conformance tests"
    if os.environ.get("PIXI_PROJECT_ROOT"):
        pytest.fail(f"{message}, but it is missing from the active Pixi environment")
    pytest.skip(f"{message}; install the Pixi `py` environment to run these checks")


def write_app_executable(root: Path) -> Path:
    """Create the small executable adapter the generated clients invoke."""
    script = root / "cafe-cli"
    script.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -m cafe "$@"\n', encoding="utf-8")
    script.chmod(0o755)
    return script


def write_node_types(directory: Path) -> Path:
    """Declare the small Node API the generated TypeScript client uses."""
    declarations = directory / "node-child-process.d.ts"
    declarations.write_text(
        'declare module "node:child_process" {\n'
        "  interface ExecError extends Error { code?: number | string }\n"
        "  export function execFile(\n"
        "    file: string,\n"
        "    args: readonly string[],\n"
        "    options: { cwd?: string; maxBuffer?: number },\n"
        "    callback: (error: ExecError | null, stdout: string, stderr: string) => void,\n"
        "  ): void;\n"
        "}\n",
        encoding="utf-8",
    )
    return declarations


def run_rust_tests(
    sandbox: Sandbox,
    source: str,
    rustc: str,
    *,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
    edition: str = "2021",
) -> None:
    """Compile and execute unit tests appended to one generated Rust client."""
    test_file = sandbox.tmp / "client_generated_tests.rs"
    test_file.write_text(source, encoding="utf-8")
    binary = sandbox.tmp / "client_generated_tests"
    compiled = run_client_process(
        [rustc, "--edition", edition, "--test", str(test_file), "-o", str(binary)],
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
        cwd=sandbox.tmp,
    )
    assert compiled.returncode == 0, compiled.stdout + compiled.stderr
    executed = run_client_process(
        [str(binary)],
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
        cwd=cwd or sandbox.tmp,
        env={**os.environ, **(env or {})},
    )
    assert executed.returncode == 0, executed.stdout + executed.stderr


class TestOneFilePerTarget:
    """AC#1: ``--lang`` writes one file, and ``--out`` decides where."""

    @pytest.mark.parametrize("lang", sorted(clients.FILENAMES))
    def test_it_writes_the_file_the_target_names(self, lang: str, sandbox: Sandbox) -> None:
        project(sandbox)
        written = generate(sandbox, lang, out="generated")
        assert written.is_file()
        assert written.parent == sandbox.tmp / "generated"
        assert "Generated by `narthex clients`" in written.read_text(encoding="utf-8")

    def test_an_unknown_language_is_refused_and_nothing_is_written(self, sandbox: Sandbox) -> None:
        project(sandbox)
        code, _, out, err = run("clients", "--lang", "cobol", cwd=sandbox.tmp)
        assert code != 0
        assert "cobol" in (out + err)
        assert not (sandbox.tmp / "out").exists()


class TestCodegenFeatureFlag:
    """A project can disable the client-code generation command in pyproject.toml."""

    def test_codegen_is_enabled_by_default(self, sandbox: Sandbox) -> None:
        project(sandbox)

        written = generate(sandbox, "python")

        assert written.is_file()

    def test_codegen_is_disabled_when_the_project_flag_is_false(self, sandbox: Sandbox) -> None:
        project(sandbox)
        (sandbox.tmp / "pyproject.toml").write_text("[tool.narthex]\ncodegen = false\n", encoding="utf-8")

        code, _, stdout, stderr = run("clients", cwd=sandbox.tmp)

        assert code != 0
        assert "client code generation is disabled" in stdout + stderr
        assert not (sandbox.tmp / "client.py").exists()

    def test_codegen_can_be_enabled_explicitly(self, sandbox: Sandbox) -> None:
        project(sandbox)
        (sandbox.tmp / "pyproject.toml").write_text("[tool.narthex]\ncodegen = true\n", encoding="utf-8")

        written = generate(sandbox, "python")

        assert written.is_file()

    def test_codegen_flag_must_be_a_boolean(self, sandbox: Sandbox) -> None:
        project(sandbox)
        (sandbox.tmp / "pyproject.toml").write_text('[tool.narthex]\ncodegen = "false"\n', encoding="utf-8")

        code, _, stdout, stderr = run("clients", cwd=sandbox.tmp)

        assert code != 0
        assert "codegen must be true or false" in stdout + stderr
        assert not (sandbox.tmp / "client.py").exists()


class TestOverwrite:
    """AC#6: a file that is there is left alone, and ``--force`` is how it is replaced."""

    def test_a_second_run_without_force_refuses(self, sandbox: Sandbox) -> None:
        project(sandbox)
        first = generate(sandbox, "python")
        before = first.read_text(encoding="utf-8")
        code, _, out, err = run("clients", "--lang", "python", cwd=sandbox.tmp)
        assert code != 0
        assert "already there" in (out + err)
        assert first.read_text(encoding="utf-8") == before

    def test_force_replaces_it(self, sandbox: Sandbox) -> None:
        project(sandbox)
        first = generate(sandbox, "python")
        first.write_text("edited by a person", encoding="utf-8")
        code, _, _, stderr = run("clients", "--lang", "python", "--force", cwd=sandbox.tmp)
        assert code == 0, stderr
        assert first.read_text(encoding="utf-8") != "edited by a person"


class TestTheClientTemplates:
    """Each language template produces typed command methods and model declarations."""

    @pytest.mark.parametrize(
        "lang, fragments",
        [
            (
                "python",
                ["class SpecialTypesClient:", "def maybe_text(self) -> str | None:", "class NullableResult:"],
            ),
            (
                "typescript",
                ["export class SpecialTypesClient", "maybe_text(): Promise<string | null>", "export interface NullableResult"],
            ),
            (
                "rust",
                ["pub fn maybe_text(&self) -> Result<Option<String>, ClientError>", "pub struct NullableResult", "pub enum Shade"],
            ),
        ],
        ids=["python", "typescript", "rust"],
    )
    def test_template_renders_each_language_client(self, lang: str, fragments: list[str]) -> None:
        """The per-language Jinja template is the path through the public generator."""
        template = {"python": "client.py.j2", "typescript": "client.ts.j2", "rust": "client.rs.j2"}[lang]
        # Both public logical prefixes remain aliases for the moved packaged files.
        environment().get_template(f"cli/clientgen/{template}")
        environment().get_template(f"narthex/cli/clientgen/{template}")
        document = special_types_document()
        generated = clients.generate(document, lang, defs=document.get("$defs")).text
        for fragment in fragments:
            assert fragment in generated


class TestTheClientIsTheGolden:
    """AC#4: one golden per target, compared byte for byte.

    A generator's real output is its interface. A test that only asserts a
    substring cannot notice that the order of two ``argv.push`` lines changed, and
    that order is what a caller depends on. The goldens are also what a review
    reads: a diff in ``tests/golden/clients`` is the change in the client, nothing
    else. Re-bake with ``TestTheClientIsTheGolden.test_rebake`` and read the diff.
    """

    @staticmethod
    def golden(lang: str) -> Path:
        return GOLDEN / "clients" / f"cafe.{ {'python': 'py', 'typescript': 'ts', 'rust': 'rs'}[lang] }"

    @pytest.mark.parametrize("lang", sorted(clients.FILENAMES))
    def test_the_file_is_the_golden(self, lang: str, sandbox: Sandbox) -> None:
        project(sandbox)
        written = generate(sandbox, lang)
        expected = self.golden(lang)
        assert expected.is_file(), f"bake it: pytest {__file__} -k rebake"
        assert written.read_text(encoding="utf-8") == expected.read_text(encoding="utf-8"), (
            f"{lang} drifted from {expected}; if the change is intended, re-bake and read `git diff`"
        )

    @pytest.mark.parametrize("lang", sorted(clients.FILENAMES))
    def test_rebake(self, lang: str, sandbox: Sandbox, request: pytest.FixtureRequest) -> None:
        """Write the golden instead of comparing -- opt-in, because rebaking on every run compares nothing."""
        if not request.config.getoption("--update-goldens", default=False):
            pytest.skip("pass --update-goldens to re-bake the client goldens")
        project(sandbox)
        written = generate(sandbox, lang)
        target = self.golden(lang)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(written.read_text(encoding="utf-8"), encoding="utf-8")


class TestTheClientsCompile:
    """AC#2: each target passes its own strictest check, run by the real tool."""

    def test_python_compiles(self, sandbox: Sandbox) -> None:
        project(sandbox)
        written = generate(sandbox, "python")
        compile(written.read_text(encoding="utf-8"), str(written), "exec")  # noqa: S102 - this *is* the check

    def test_typescript_compiles_under_strict(self, sandbox: Sandbox) -> None:
        tsc = require_client_tool("tsc")
        project(sandbox)
        written = generate(sandbox, "typescript")
        # The generated client uses one Node built-in. Declare the small portion of
        # that API it calls so this Python test environment does not need an npm
        # install of @types/node just to type-check the generated code.
        node_types = write_node_types(sandbox.tmp)
        done = run_client_process(
            [tsc, "--strict", "--noEmit", "--module", "commonjs", "--target", "es2022", str(node_types), str(written)],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
            cwd=sandbox.tmp,
        )
        assert done.returncode == 0, done.stdout + done.stderr

    def test_rust_compiles(self, sandbox: Sandbox) -> None:
        rustc = require_client_tool("rustc")
        project(sandbox)
        written = generate(sandbox, "rust")
        done = run_client_process(
            [rustc, "--edition", "2021", "--crate-type", "lib", str(written), "-o", str(sandbox.tmp / "client.rlib")],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
            cwd=sandbox.tmp,
        )
        assert done.returncode == 0, done.stdout + done.stderr

    def test_rust_without_defs_decodes_nested_list_results(self, sandbox: Sandbox) -> None:
        rustc = require_client_tool("rustc")
        document = nested_list_document()
        generated = clients.generate(document, "rust", defs=document.get("$defs")).text
        stub = sandbox.tmp / "emit-matrix"
        stub.write_text("#!/bin/sh\nprintf '[[1,2],[3,4]]\n'\n", encoding="utf-8")
        stub.chmod(0o755)
        regression_lines = [
            r"#[cfg(test)]",
            r"mod nested_list_regressions {",
            r"    use super::Client;",
            r"",
            r"    #[test]",
            r"    fn decodes_nested_arrays_without_model_definitions() {",
            r'        let executable = std::env::current_exe().unwrap().parent().unwrap().join("emit-matrix");',
            r"        let client = Client { executable: executable.to_string_lossy().into_owned() };",
            r"        assert_eq!(client.matrix().unwrap(), vec![vec![1, 2], vec![3, 4]]);",
            r"    }",
            r"}",
        ]
        source = generated + "\n" + "\n".join(regression_lines) + "\n"
        run_rust_tests(sandbox, source, rustc)

    def test_rust_json_reader_preserves_values_and_rejects_invalid_input(self, sandbox: Sandbox) -> None:
        rustc = require_client_tool("rustc")
        project(sandbox)
        generated = generate(sandbox, "rust")
        regression_lines = [
            r"#[cfg(test)]",
            r"mod json_reader_regressions {",
            r"    use super::Json;",
            r"",
            r"    #[test]",
            r"    fn decodes_json_string_escapes_and_surrogate_pairs() {",
            r'        let value = Json::parse(r#"{"text":"line\nbreak\tcaf\u00e9 \ud83d\ude00 \"quoted\" \\ path \/"}"#).unwrap();',
            r"        assert_eq!(",
            r'            value.get("text").unwrap().as_str(),',
            r'            "line\nbreak\tcafé 😀 \"quoted\" \\ path /"',
            r"        );",
            r"    }",
            r"",
            r"    #[test]",
            r"    fn keeps_large_json_integers_exact() {",
            r'        let value = Json::parse("9007199254740993").unwrap();',
            r"        assert_eq!(value.as_i64(), 9007199254740993i64);",
            r"    }",
            r"",
            r"    #[test]",
            r"    fn rejects_trailing_data_and_malformed_json() {",
            r'        assert!(Json::parse(r#"{"ok":true}warning"#).is_err());',
            r'        assert!(Json::parse("truex").is_err());',
            r'        assert!(Json::parse("[1,]").is_err());',
            r'        assert!(Json::parse(r#""bad\qescape""#).is_err());',
            r"    }",
            r"}",
        ]
        source = generated.read_text(encoding="utf-8") + "\n" + "\n".join(regression_lines) + "\n"
        run_rust_tests(sandbox, source, rustc)

    def test_rust_preserves_nullable_fields_and_enum_values(self, sandbox: Sandbox) -> None:
        rustc = require_client_tool("rustc")
        document = special_types_document()
        defs = document["$defs"]
        generated = clients.generate(document, "rust", defs=defs).text
        stub = sandbox.tmp / "emit-null"
        stub.write_text("#!/bin/sh\nprintf 'null\n'\n", encoding="utf-8")
        stub.chmod(0o755)
        regression_lines = [
            r"#[cfg(test)]",
            r"mod schema_regressions {",
            r"    use super::*;",
            r"",
            r"    #[test]",
            r"    fn nullable_fields_distinguish_null_from_absence() {",
            r'        let explicit_null = Json::parse(r#"{"required":null,"optional":null}"#).unwrap();',
            r"        let decoded = NullableResult::from_json(&explicit_null);",
            r"        assert_eq!(decoded.required, None);",
            r"        assert_eq!(decoded.optional, Some(None));",
            r"",
            r'        let absent = Json::parse(r#"{"required":"value"}"#).unwrap();',
            r"        let decoded = NullableResult::from_json(&absent);",
            r'        assert_eq!(decoded.required, Some("value".to_string()));',
            r"        assert_eq!(decoded.optional, None);",
            r"    }",
            r"",
            r"    #[test]",
            r"    fn enum_value_decodes_to_its_variant() {",
            r'        let json = Json::parse("\"red\"").unwrap();',
            r"        assert_eq!(Shade::from_json(&json), Shade::Red);",
            r"    }",
            r"",
            r"    #[test]",
            r"    fn nullable_scalar_return_uses_option() {",
            r'        let executable = std::env::current_exe().unwrap().parent().unwrap().join("emit-null");',
            r"        let client = Client { executable: executable.to_string_lossy().into_owned() };",
            r"        assert_eq!(client.maybe_text().unwrap(), None);",
            r"    }",
            r"}",
        ]
        source = generated + "\n" + "\n".join(regression_lines) + "\n"
        run_rust_tests(sandbox, source, rustc)


class TestTheTypeScriptClientRuns:
    """The generated TypeScript module runs against a real project CLI."""

    def test_it_invokes_commands_and_decodes_results(self, sandbox: Sandbox) -> None:
        node = require_client_tool("node")
        tsc = require_client_tool("tsc")
        root = project_with_matrix(sandbox)
        written = generate(sandbox, "typescript")
        node_types = write_node_types(sandbox.tmp)
        build = sandbox.tmp / "typescript-build"
        compiled = run_client_process(
            [
                tsc,
                "--strict",
                "--module",
                "commonjs",
                "--target",
                "es2022",
                "--outDir",
                str(build),
                str(node_types),
                str(written),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
            cwd=sandbox.tmp,
        )
        assert compiled.returncode == 0, compiled.stdout + compiled.stderr

        executable = write_app_executable(root)
        probe = sandbox.tmp / "drive.cjs"
        probe.write_text(
            'const assert = require("node:assert/strict");\n'
            f"const api = require({json.dumps(str(build / 'client.js'))});\n"
            f"const options = {{ executable: {json.dumps(str(executable))}, cwd: {json.dumps(str(root))} }};\n"
            "const client = new api.CafeCliClient(options);\n"
            "(async () => {\n"
            '  assert.deepEqual(await client.show({ invoice_id: 7, verbose: true }), { id: 7, customer: "Ada" });\n'
            "  assert.equal(await client.count(), 3);\n"
            "  assert.equal(await client.nothing(), undefined);\n"
            "  assert.equal(await client.maybe_text(), null);\n"
            "  process.env.CAFE_TOKEN = 'from-env';\n"
            "  assert.equal(await client.from_env({}), 'from-env');\n"
            "  delete process.env.CAFE_TOKEN;\n"
            "  assert.equal(await client.enabled({}), true);\n"
            "  process.env.CAFE_ENABLED = 'false';\n"
            "  assert.equal(await client.enabled({}), false);\n"
            "  assert.equal(await client.enabled({ enabled: true }), true);\n"
            "  process.env.CAFE_ENABLED = 'true';\n"
            "  assert.equal(await client.enabled({ enabled: false }), false);\n"
            "  delete process.env.CAFE_ENABLED;\n"
            "  assert.deepEqual(await client.matrix(), [[1, 2], [3, 4]]);\n"
            "})().catch((error) => { console.error(error); process.exitCode = 1; });\n",
            encoding="utf-8",
        )
        done = run_client_process(
            [node, str(probe)],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
            cwd=root,
        )
        assert done.returncode == 0, done.stdout + done.stderr


class TestTheRustClientRuns:
    """The generated Rust module compiles its caller and runs against a real project CLI."""

    def test_it_invokes_commands_and_decodes_models_and_nested_lists(self, sandbox: Sandbox) -> None:
        rustc = require_client_tool("rustc")
        root = project_with_matrix(sandbox)
        written = generate(sandbox, "rust")
        executable = write_app_executable(root)
        regression_lines = [
            r"#[cfg(test)]",
            r"mod live_client_integration {",
            r"    use super::*;",
            r"",
            r"    #[test]",
            r"    fn calls_the_project_and_decodes_typed_results() {",
            r'        let executable = std::env::var("NARTHEX_TEST_APP").unwrap();',
            r"        let client = Client { executable };",
            r"        let args = ShowArgs { invoice_id: 7, verbose: Some(true) };",
            r"        let invoice = client.show(&args).unwrap();",
            r"        assert_eq!(invoice.id, 7);",
            r'        assert_eq!(invoice.customer, "Ada");',
            r"        assert_eq!(client.count().unwrap(), 3);",
            r"        assert_eq!(client.nothing().unwrap(), ());",
            r"        assert_eq!(client.maybe_text().unwrap(), None);",
            r'        assert_eq!(client.from_env(&FromEnvArgs::default()).unwrap(), "from-env");',
            r"        assert!(!client.enabled(&EnabledArgs::default()).unwrap());",
            r"        let enabled = EnabledArgs { enabled: Some(true) };",
            r"        assert!(client.enabled(&enabled).unwrap());",
            r"        let disabled = EnabledArgs { enabled: Some(false) };",
            r"        assert!(!client.enabled(&disabled).unwrap());",
            r"        assert_eq!(client.matrix().unwrap(), vec![vec![1, 2], vec![3, 4]]);",
            r"    }",
            r"}",
        ]
        source = written.read_text(encoding="utf-8") + "\n" + "\n".join(regression_lines) + "\n"
        run_rust_tests(
            sandbox,
            source,
            rustc,
            env={"NARTHEX_TEST_APP": str(executable), "CAFE_TOKEN": "from-env", "CAFE_ENABLED": "false"},
            cwd=root,
        )


class TestThePythonClientRuns:
    """AC#3: a generated client, spawned against the real app, gets the real answer."""

    def test_it_returns_models_scalars_and_nested_lists(self, sandbox: Sandbox) -> None:
        root = project_with_matrix(sandbox)
        written = generate(sandbox, "python")
        script = write_app_executable(root)
        # The client is a file, not a package: it is imported by path, from a process
        # whose cwd is the project, which is what a user of a generated client has.
        probe = root / "drive.py"
        probe.write_text(
            "import asyncio, json, os, sys\n"
            "from dataclasses import asdict\n"
            "sys.path.insert(0, '.')\n"
            "from client import CafeCliClient, Invoice\n"
            f"client = CafeCliClient(executable={str(script)!r}, cwd={str(root)!r})\n"
            "show = client.show(7, verbose=True)\n"
            "async_show = asyncio.run(client.ashow(7, verbose=True))\n"
            "matrix = client.matrix()\n"
            "async_matrix = asyncio.run(client.amatrix())\n"
            "os.environ['CAFE_TOKEN'] = 'from-env'\n"
            "from_env = client.from_env()\n"
            "async_from_env = asyncio.run(client.afrom_env())\n"
            "os.environ.pop('CAFE_TOKEN')\n"
            "nullable = client.maybe_text()\n"
            "async_nullable = asyncio.run(client.amaybe_text())\n"
            "os.environ.pop('CAFE_ENABLED', None)\n"
            "enabled = client.enabled()\n"
            "os.environ['CAFE_ENABLED'] = 'false'\n"
            "env_disabled = client.enabled()\n"
            "async_env_disabled = asyncio.run(client.aenabled())\n"
            "os.environ['CAFE_ENABLED'] = 'true'\n"
            "disabled = client.enabled(enabled=False)\n"
            "async_disabled = asyncio.run(client.aenabled(enabled=False))\n"
            "os.environ.pop('CAFE_ENABLED')\n"
            "assert isinstance(show, Invoice) and isinstance(async_show, Invoice)\n"
            "result = {'show': asdict(show), 'async_show': asdict(async_show), 'count': client.count()}\n"
            "result.update({'matrix': matrix, 'async_matrix': async_matrix})\n"
            "result.update({'from_env': from_env, 'async_from_env': async_from_env, 'nullable': nullable, 'async_nullable': async_nullable})\n"
            "result.update({'enabled': enabled, 'env_disabled': env_disabled, 'async_env_disabled': async_env_disabled})\n"
            "result.update({'disabled': disabled, 'async_disabled': async_disabled})\n"
            "print(json.dumps(result))\n",
            encoding="utf-8",
        )
        done = run_client_process(
            [sys.executable, str(probe)],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
            cwd=root,
            env={
                **os.environ,
                "PYTHONPATH": os.pathsep.join(
                    (
                        str(Path(__file__).resolve().parents[2] / "src"),
                        str(Path(__file__).resolve().parents[2].parent / "narthex" / "src"),
                    )
                ),
            },
        )
        assert done.returncode == 0, done.stderr + done.stdout
        assert written.is_file()
        answer = json.loads(done.stdout)
        assert answer["show"] == {"id": 7, "customer": "Ada"}
        assert answer["async_show"] == {"id": 7, "customer": "Ada"}
        assert answer["count"] == 3
        assert answer["enabled"] is True
        assert answer["env_disabled"] is False
        assert answer["async_env_disabled"] is False
        assert answer["disabled"] is False
        assert answer["async_disabled"] is False
        assert answer["matrix"] == [[1, 2], [3, 4]]
        assert answer["async_matrix"] == [[1, 2], [3, 4]]
        assert answer["from_env"] == "from-env"
        assert answer["async_from_env"] == "from-env"
        assert answer["nullable"] is None
        assert answer["async_nullable"] is None


class TestTheTypesAreTheModels:
    """AC#5: with ``$defs`` a typed command returns its model, not ``unknown``."""

    def test_typescript_returns_the_interface(self, sandbox: Sandbox) -> None:
        project(sandbox)
        text = generate(sandbox, "typescript").read_text(encoding="utf-8")
        assert "export interface Invoice {" in text
        assert "): Promise<Invoice> {" in text
        # and a command that returns a str stays a str, not a model
        assert "): Promise<void> {" in text

    def test_rust_returns_the_struct(self, sandbox: Sandbox) -> None:
        project(sandbox)
        text = generate(sandbox, "rust").read_text(encoding="utf-8")
        assert "pub struct Invoice {" in text
        assert "Result<Invoice, ClientError>" in text

    def test_enum_definitions_are_emitted_as_value_types(self) -> None:
        document = special_types_document()
        defs = document["$defs"]
        typescript = clients.generate(document, "typescript", defs=defs).text
        python = clients.generate(document, "python", defs=defs).text
        rust = clients.generate(document, "rust", defs=defs).text
        assert 'export type Shade = "red" | "blue";' in typescript
        assert "Shade = Literal['red', 'blue']" in python
        assert "pub enum Shade" in rust
        assert "    Red," in rust
        assert "    Blue," in rust
        assert "pub struct Shade" not in rust
        assert "Promise<string | null>" in typescript
        assert "def maybe_text(self) -> str | None:" in python
        assert "Result<Option<String>, ClientError>" in rust

    def test_nested_primitive_results_remain_typed_without_defs(self) -> None:
        """Primitive JSON schemas are enough to type nested containers without model definitions."""
        document = nested_list_document()
        assert "$defs" not in document
        expected = {
            "python": "def matrix(self) -> list[list[int]]:",
            "typescript": "): Promise<number[][]> {",
            "rust": "pub fn matrix(&self) -> Result<Vec<Vec<i64>>, ClientError> {",
        }
        for target, marker in expected.items():
            text = clients.generate(document, target, defs=document.get("$defs")).text
            assert marker in text, f"{target} lost the primitive result type: {marker}"

    def test_without_defs_the_result_stays_open(self) -> None:
        """An unresolved model stays open when `$defs` is absent, while primitive types are still known.

        This is the case that decides what an unknown model must become: emitting
        `interface Invoice {}` -- a model with no fields -- would typecheck and then
        tell every caller their data has nothing in it. `unknown` says "I do not
        know", which is true and is what a caller can act on.

        The model is a module-level class for a reason: a class defined inside a
        function has `<locals>` in its qualified name and no readable globals, so
        its fields cannot be found -- and that is the framework's limit, not this
        test's subject.
        """
        app = App("shop")

        @app.cmd
        def show(invoice_id: int) -> Receipt:
            """Show one."""
            return Receipt(invoice_id)

        document = {key: value for key, value in app.document().items() if key != "$defs"}
        assert "$defs" not in document
        expected = {"python": "-> Any:", "typescript": "Promise<unknown>", "rust": "Result<String, ClientError>"}
        for target, marker in expected.items():
            text = clients.generate(document, target, defs=None).text
            assert marker in text, f"{target} should stay open: {marker}"
            # and no half-known model is emitted
            assert "interface Receipt {" not in text
            assert "pub struct Receipt {" not in text
            assert "class Receipt:" not in text

    def test_python_returns_the_dataclass(self, sandbox: Sandbox) -> None:
        project(sandbox)
        text = generate(sandbox, "python").read_text(encoding="utf-8")
        assert "class Invoice:" in text
        assert "-> Invoice:" in text


def _run_python_identifier_client(python: str, payload: dict[str, Any], sandbox: Sandbox) -> Any:
    """Call the generated Python client's command method and return its decoded model."""
    python_path = sandbox.tmp / "identifier_client.py"
    python_path.write_text(python, encoding="utf-8")
    module = types.ModuleType("narthex_generated_identifier_audit")
    sys.modules[module.__name__] = module
    try:
        exec(compile(python, str(python_path), "exec"), module.__dict__)  # noqa: S102 - generated-code conformance
        executable = sandbox.tmp / "identifier_cli"
        encoded = json.dumps(payload, separators=(",", ":"))
        executable.write_text(chr(10).join([f"#!{sys.executable}", f"print({encoded!r})", ""]), encoding="utf-8")
        executable.chmod(0o755)
        client = module.CafeCliClient(executable=str(executable), cwd=str(sandbox.tmp))
        return client._1_run()
    finally:
        del sys.modules[module.__name__]


class TestIdentifierAudit:
    """Untrusted manifest spellings stay distinct and valid in generated source."""

    def test_python_signature_allows_required_options_after_optional_arguments(self, sandbox: Sandbox) -> None:
        path = _manifest_param("path")
        path["positional"] = True
        path["flag"] = None
        token = _manifest_param("token", required=True)
        document = {"ir": 1, "name": "shop", "commands": [_manifest_command("deploy", params=[path, token])]}
        generated = clients.generate(document, "python").text
        compile(generated, "generated-client.py", "exec")  # noqa: S102 - generated-code conformance
        assert "def deploy(self, path: str | None = None, *, token: str)" in generated

    def test_required_environment_inputs_can_be_omitted_by_each_target(self) -> None:
        token = _manifest_param("token", required=True)
        token["env"] = "SHOP_TOKEN"
        document = {"ir": 1, "name": "shop", "commands": [_manifest_command("deploy", params=[token])]}
        python = clients.generate(document, "python").text
        typescript = clients.generate(document, "typescript").text
        rust = clients.generate(document, "rust").text
        assert "def deploy(self, token: str | None = None)" in python
        assert "token?: string" in typescript
        assert "pub token: Option<String>" in rust

    def test_emitters_honor_manifest_flag_spellings(self) -> None:
        document = {
            "ir": 1,
            "name": "flagged-app",
            "commands": [
                _manifest_command(
                    "toggle",
                    params=[_manifest_param("enabled", typ="bool", flag="--switch")],
                )
            ],
        }
        python = clients.generate(document, "python").text
        typescript = clients.generate(document, "typescript").text
        rust = clients.generate(document, "rust").text
        assert "'enabled': '--switch'" in python
        assert 'argv.append(flag if value else "--no-" + flag[2:])' in python
        assert '"enabled": "--switch"' in typescript
        assert 'argv.push(value ? flag : "--no-" + flag.slice(2));' in typescript
        assert '"--switch"' in rust
        assert '"--no-switch"' in rust

    def test_normalized_names_compile_and_model_fields_keep_wire_keys(self, sandbox: Sandbox) -> None:
        document, defs = identifier_audit_document()
        python = clients.generate(document, "python", defs=defs).text
        assert "def _1_run(" in python
        assert "def _1_run_2(" in python
        assert "def call_2(" in python
        assert "def afoo_2(" in python
        payload = {
            "type": "kind",
            "self": "instance parameter name",
            "a-b": "hyphen",
            "a_b": 7,
            "2value": True,
            "gen": "Rust 2024 keyword",
            "__proto__": "prototype key",
            "class": "keyword field",
            "class_": "collision field",
            "__post_init__": "dataclass hook key",
            "_": "single underscore",
        }
        decoded = _run_python_identifier_client(python, payload, sandbox)
        assert vars(decoded) == {
            "type": "kind",
            "self_2": "instance parameter name",
            "a_b": "hyphen",
            "a_b_2": 7,
            "_2value": True,
            "gen": "Rust 2024 keyword",
            "__proto__": "prototype key",
            "class_": "keyword field",
            "class__2": "collision field",
            "post_init": "dataclass hook key",
            "_": "single underscore",
        }

        typescript = clients.generate(document, "typescript", defs=defs).text
        typescript_path = sandbox.tmp / "identifier_client.ts"
        typescript_path.write_text(typescript, encoding="utf-8")
        tsc = require_client_tool("tsc")
        node_types = write_node_types(sandbox.tmp)
        checked = run_client_process(
            [tsc, "--strict", "--noEmit", "--module", "commonjs", "--target", "es2022", str(node_types), str(typescript_path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
            cwd=sandbox.tmp,
        )
        assert checked.returncode == 0, checked.stdout + checked.stderr
        assert "export class CafeCliClient_2 {" in typescript
        assert "  _1_run(" in typescript
        assert "  _1_run_2(" in typescript
        assert "  buildArgv(" in typescript
        assert "  eval_(" in typescript
        assert "  arguments_(" in typescript
        assert "export function " not in typescript

        rust = clients.generate(document, "rust", defs=defs).text
        rustc = require_client_tool("rustc")
        model_name = identifiers(defs, "rust")["pkg.models.3DModel"]
        rust_fields = field_identifiers(defs["pkg.models.3DModel"]["properties"], "rust")
        encoded = json.dumps(payload, separators=(",", ":"))
        regression = [
            "#[cfg(test)]",
            "mod identifier_regressions {",
            "    use super::*;",
            "",
            "    #[test]",
            "    fn safe_fields_decode_their_original_json_keys() {",
            f'        let value = Json::parse(r#"{encoded}"#).unwrap();',
            f"        let model = {model_name}::from_json(&value);",
            f'        assert_eq!(model.{rust_fields["type"]}, "kind");',
            f'        assert_eq!(model.{rust_fields["self"]}, "instance parameter name");',
            f'        assert_eq!(model.{rust_fields["a-b"]}, "hyphen");',
            f"        assert_eq!(model.{rust_fields['a_b']}, 7);",
            f"        assert!(model.{rust_fields['2value']});",
            f'        assert_eq!(model.{rust_fields["gen"]}, "Rust 2024 keyword");',
            f'        assert_eq!(model.{rust_fields["__proto__"]}, "prototype key");',
            f'        assert_eq!(model.{rust_fields["class"]}, "keyword field");',
            f'        assert_eq!(model.{rust_fields["class_"]}, "collision field");',
            f'        assert_eq!(model.{rust_fields["__post_init__"]}, "dataclass hook key");',
            f'        assert_eq!(model.{rust_fields["_"]}, "single underscore");',
            "    }",
            "}",
        ]
        run_rust_tests(sandbox, rust + "\n" + "\n".join(regression) + "\n", rustc, edition="2024")


@then(parsers.parse('the file in the project "{name}" does not contain "{text}"'))
def the_file_in_the_project_does_not_contain(project: Path, name: str, text: str) -> None:
    """The other half of overwriting: not just that a file changed, but what it stopped saying."""
    assert text not in (project / name).read_text(encoding="utf-8")
