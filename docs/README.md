# Narthex documentation site

This is the Fumadocs site for Narthex. The reader-facing tutorial and API
guide live in Fumadocs' content tree at
`src/content/docs/tutorials/ten-minute-cli.md` and
`src/content/docs/reference/api-reference.md`; those files are the canonical
sources, not copies of Markdown kept at the package root. The generated Python
API reference lives at `src/content/docs/reference/python-api/`: Fumero builds
it from the public exports and docstrings in `packages/narthex/src/narthex`. Do not edit
the generated pages by hand; `docs:api-generate` rewrites them. The sdist
includes the tutorial and API guide for its Python documentation tests, while
excluding the Next.js app and Node dependencies.

## Node environment

Pixi provides Node.js 22.20 or newer in the isolated `docs` environment. The
root `package.json` is the npm-workspace root, and `docs/package.json` remains
the site workspace. The root lockfile installs the site, Backlog.md CLI, and
pinned Skills CLI together; the Python package environment remains separate.

```console
$ pixi install --locked -e docs
$ pixi run --locked -e docs crossgrain run docs:install
$ pixi run --locked -e docs crossgrain run docs:api-generate
$ pixi run --locked -e docs crossgrain run docs:dev
```

UnoCSS generates the utility style sheet from the site and Fumadocs sources.
`@unocss/reset/tailwind-v4.css` supplies Tailwind Preflight; the project does not
use Tailwind CSS or a PostCSS integration. The generated `src/app/uno.generated.css`
is local build output and is not checked in.

The development server listens on `0.0.0.0:3000`. Build the static site and run
the TypeScript check through Crossgrain:

```console
$ pixi run --locked -e docs crossgrain run docs:build
```

The build writes the static export to `docs/out/`. Set `NEXT_BASE_PATH=/narthex` when building for a project site.

## Site deployment

`../.github/workflows/pages.yml` builds the static site and deploys it from `main`
with GitHub's Pages artifact actions. The workflow reads the Pages base path at
build time, so the same export supports a project site (for example, `/narthex`)
and a user or custom-domain site. The search endpoint and generated API links use
the same base path. `public/.nojekyll` keeps the exported Next.js asset directory
intact when GitHub Pages serves it.

Before the first deployment, open the repository's **Settings → Pages** and
select **GitHub Actions** as the build and deployment source. After a successful
push to `main` (or a manual run on `main`), GitHub publishes the site at the
address shown in the workflow's `github-pages` environment. Pull requests still
build the docs in CI but do not deploy them.
