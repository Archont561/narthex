# Contributing

## Set up

```console
$ pixi install --locked
$ pixi run --locked -e lint crossgrain run install-hooks
```

## The loop

```console
$ pixi run --locked -e lint crossgrain run repo-format-check   # what the hook will run
$ pixi run --locked -e lint crossgrain run python-lint
$ pixi run --locked -e py crossgrain run narthex:test            # runtime package tests
$ pixi run --locked -e py crossgrain run narthex-tools:test      # CLI package tests
$ pixi run --locked -e py crossgrain run examples:test           # invoice and wrapper examples
$ pixi run --locked -e py crossgrain run python-test             # package, examples, tools and Isolock
$ pixi run --locked -e py crossgrain run narthex:goldens         # runtime goldens
$ pixi run --locked -e py crossgrain run narthex-tools:goldens   # CLI goldens
```

Repository-wide task definitions, dependencies, Pixi environments, and artifacts
live in the root `crossgrain.toml`; runtime and tools tasks live in
`packages/narthex/crossgrain.toml` and `packages/narthex-tools/crossgrain.toml`,
and runnable examples have their own test orchestration in
`examples/crossgrain.toml`. The docs site also owns `docs/crossgrain.toml`. Put simple
tool invocations in the manifest that owns their scope. Keep Python modules for
dynamic file selection and nontrivial logic; do not register tasks with decorators
or duplicate the graph in Pixi.

## Documentation site

`docs/` also contains the Fumadocs site. The canonical tutorial and API reference
live in `docs/src/content/docs/tutorials/ten-minute-cli.md` and
`docs/src/content/docs/reference/api-reference.md`; do not maintain root-level copies.
The site is an npm workspace under the root manifest and has an isolated Node.js 22 environment:

```console
$ pixi install --locked -e docs
$ pixi run --locked -e docs crossgrain run docs:install
$ pixi run --locked -e docs npm --prefix docs run dev
$ pixi run --locked -e docs crossgrain run docs:build
```

The site build is a separate CI job from the Python repository gate.

## Agent skills

The root `package.json` pins the npm `skills` CLI. `skills-lock.json` pins
the upstream skill revisions, and `.agents/skills/` contains the checked-in
copies used by repository agents. A pinned `tar` override keeps the CLI's
archive extractor on a patched 8.x release; retain it until `skills` updates
its dependency range. Restore the pinned set with Node 22.20+:

```console
$ pixi run --locked -e docs npm ci
$ pixi run --locked -e docs npm run skills:install
```

To update skills intentionally, run `pixi run --locked -e docs npm run skills:update`,
review both the skill files and `skills-lock.json`, then commit them.

Declare generated files under the task's `outputs` in the owning Crossgrain
manifest. Commands should write to those declared paths directly; avoid wrapper
scripts whose only job is to spawn a command or forward an output path.

## Commits

Conventional Commits, enforced by `convco` in the `commit-msg` hook. The scopes
this repository accepts are listed in `.convco`; the same file decides which
sections a changelog renders, so a message that passes the hook is a message
that appears in the release notes.

```text
feat(cli): add `narthex routes`
fix(runtime): let an option's value stay out of the rest of the line
docs(backlog): reconcile the Rust decision
```

## Versioning

`narthex` and `narthex-tools` are separate distributions and separate fixed
Crossgrain release units, but they share one release version. Both package
manifests, the Pixi `workspace.version`, the fixed units in `crossgrain.toml`,
and the release tag must agree. Check the release units with
`pixi run --locked -e lint crossgrain release status`.

When preparing a release, bump both units by the same level. For a patch release:

```console
$ pixi run --locked -e lint crossgrain release bump narthex patch
$ pixi run --locked -e lint crossgrain release bump narthex-tools patch
```

Use `minor` or `major` instead of `patch` when appropriate. The `narthex` unit
stamps `packages/narthex/pyproject.toml` and root `pixi.toml`; the `narthex-tools`
unit stamps `packages/narthex-tools/pyproject.toml`. Do not bump or release only
one distribution. `crossgrain run check` checks release-manifest sync, and the
`narthex:check-tag` release task verifies that both package versions, the Pixi
workspace, the Crossgrain units, and the tools-to-runtime dependency range agree
with the tag. When moving to a new breaking runtime line (for example, from
`0.1.x` to `0.2.x`), update the `narthex-tools` requirement in
`packages/narthex-tools/pyproject.toml` to the new compatible range (for example,
`>=0.2.0,<0.3.0`); the tag check rejects a stale or unbounded range.

`narthex.__version__` and `narthex_tools.__version__` read their respective
package manifests in a source checkout and installed distribution metadata in a
wheel.

## Isolock dependency storage

`.github/workflows/isolock.yml` is manually dispatched from the default branch. Its
`payloads` operation acquires only exact pins from the tracked `isolock.ingest.json`,
verifies their SHA-256 values, and publishes them to the separate `isolock/v1` storage
ref. It never resolves versions or force-pushes.

The manifest enumerates the whole closure of the locked plan -- the cargo, conda and PyPI
artifacts plus the two bootstrap seeds -- and it is derived rather than hand-written:

```console
$ isolock plan --config isolock.toml          # the plan, from the locks the tree carries
$ isolock ingest-pins --config isolock.toml --manifest-only > isolock.ingest.json
```

Review every record that lands, then publish it by registry, because a dispatch selects
one registry at a time. `isolock plan --check` prints the selections a missing closure
needs, already spelled as the dispatches below:

```console
$ gh workflow run isolock.yml --ref main -f operation=payloads -f registry=cargo \
    -f packages='<NAME==VERSION ...>'
```

The `generic` registry is the two seeds (`isolock==0.3.0 pixi==0.87.0`), whose bytes come
from reviewed release URLs. The plan and the manifests beside it are derived, never
hand-written: `isolock-plan.yml` runs `isolock plan` and `ingest-pins` on a runner and
commits `.isolock/plans/dev-linux-64.lock`, `isolock.ingest.json` and
`isolock.inputs.json` back to the branch under review. The plan and the pinned manifest go
stale whenever a lock moves, so re-run it after a lock or a seed changes rather than
editing either by hand.

A profile closure also pins the lockfile inputs themselves, and those records carry a
`file://` source: `ingest --download` refuses one by design, so they publish by supplying
the bytes the checkout already has, from `isolock.inputs.json`:

```console
$ gh workflow run isolock.yml --ref main -f operation=payloads -f registry=generic \
    -f manifest=isolock.inputs.json -f generic_source=workspace \
    -f packages='<NAME==VERSION ...>'
```

The `profile` operation is the second phase: it requires the tracked
`.isolock/plans/dev-linux-64.lock` and every payload its closure names already published to
`isolock/v1`; it verifies the locked plan before publishing the profile. `isolock fetch`
then `isolock sync --locked --offline` materializes the activation a checkout builds with.

Three profiles are declared, so every command names one: `dev` materializes the `py`
environment the gate and the Rust toolchain run in, `lint` materializes `lint` (the
closure a task needs for `taplo`, `vale`, `alint`, `hadolint`, `lychee`, `convco` and
`rumdl` to be present), and `gherkin` materializes `gherkin` for `gherlint`. The manifests
hold the union of the closures, so publishing the pins once fills the store for all three.

```console
$ isolock fetch --profile dev && isolock sync --profile dev --locked --offline
$ isolock fetch --profile lint && isolock sync --profile lint --locked --offline
$ isolock fetch --profile gherkin && isolock sync --profile gherkin --locked --offline
$ . .isolock/activate/dev-linux-64     # or lint-linux-64, gherkin-linux-64
```

An environment whose PyPI dependencies have never been installed is completed once, while
the channel is still reachable, with `pixi install -e <env>`; after that the conda half
comes from the profile and the wheels from the cache, and the environment runs offline.

Running tasks from the restored activation does not pass flags down: Crossgrain re-enters
Pixi itself, as `pixi run --locked --environment=<env> -- <command>`, and carries nothing
else from the invocation that started it. So an outer `--offline` protects only the outer
call, and a task needing another environment still reaches for a channel. `--offline` has
an environment variable and children inherit it:

```console
$ export PIXI_OFFLINE=1
$ pixi run --locked --offline --as-is -e py crossgrain run check
```

`--as-is` is `--no-install --frozen`: a missing environment then fails at once with what is
absent, instead of retrying a channel that may not be reachable. Inside the activation
`crossgrain` alone is enough when the task stays in its own environment -- with no
`PIXI_EXE` it refuses the ones that do not, naming the environment they require.

The link checks read the same flag: under `PIXI_OFFLINE` they verify local files and
anchors and report external URLs as excluded instead of failing every one of them on a
connection that is not there, which is the half of the question a checkout can answer
unaided.

## Workflow commands

Every GitHub Actions `run:` step must be a single inline command of the form
`pixi run --locked -e <environment> crossgrain run <task>`. Put shell, Git, and
Python logic in a repository helper and expose it as a Crossgrain task instead of
embedding scripts in workflow YAML. `workflow-run-lint` enforces the rule in the
repository check and the pre-commit hook.

## Publishing

A `vMAJOR.MINOR.PATCH` tag starts `.github/workflows/release.yml`. Create it
only for a commit already reachable from the default branch; the release job
checks that ancestry. The tagged workflow does not rely on a separate
branch-triggered CI run: it repeats the
repository gate, dependency audit, Isolock configuration check, coverage suite,
docs build, and both golden suites, and tests the supported Python 3.11 and
3.13–3.15 interpreters (the regular gate uses the pinned 3.12 environment).
Only after those checks pass does it build both wheels and both source
distributions. The artifact gate checks filenames and embedded metadata, then
installs each wheel and source distribution in a fresh environment and runs
the installed `narthex --help` command before upload.

The workflow publishes with PyPI trusted publishing; the OIDC write permission
is limited to the publish job. It generates the GitHub Release body from
Conventional Commits using `.convco` and creates or updates the GitHub Release
after PyPI publication. To preview the notes locally, use a full Git checkout
with tags and run:

```console
$ pixi run --locked -e lint crossgrain run release-changelog
```

`RELEASE_NOTES.md` is generated and ignored; there is no hand-maintained
changelog to edit. Commit scopes and visible/hidden sections are configured in
`.convco`.

Before the first publish, configure trusted publishers for both PyPI projects
using the canonical GitHub repository, this workflow file, and the GitHub
`pypi` environment. Confirm the repository's protected-branch rules require the
CI checks, and configure any environment approval/tag restrictions in GitHub.
Those registry and repository settings are not stored in this checkout.

Crossgrain generates README and AGENTS files for both distributions. Run
their `docs-generate` tasks directly or use the repository-wide `docs-generate`
task to refresh all generated documentation.

## Pull requests

After changing a generated document's template, run
`pixi run --locked -e lint crossgrain run docs-generate`. Then
`pixi run --locked -e lint crossgrain run check` must be green. CI also runs
the coverage and golden tasks from the `py` environment and tests all package,
example, and repository-script suites on Python 3.11 and 3.13–3.15.

Follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) in project spaces. For vulnerability
reports, follow [SECURITY.md](SECURITY.md); do not post sensitive details publicly.
