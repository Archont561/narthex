# Vale style presets

The rule sets are vendored so that prose linting works offline and is the same
version in the hook, in CI, and on a laptop. They are Vale-compatible
implementations, not official Google or Microsoft products.

| Style | Version | Source | License |
| --- | --- | --- | --- |
| Microsoft | v0.15.2 | [vale-cli/Microsoft](https://github.com/vale-cli/Microsoft/tree/v0.15.2) | MIT |
| Google | v0.7.2 | [vale-cli/Google](https://github.com/vale-cli/Google/tree/v0.7.2) | MIT |
| write-good | v0.4.1 | [vale-cli/write-good](https://github.com/vale-cli/write-good/tree/v0.4.1) | MIT |

Each style directory carries its upstream license. The project's own vocabulary
is `styles/config/vocabularies/Narthex/accept.txt`: the tool names, the domain
terms and the British spellings this repository uses, so that `Vale.Spelling`
reports a typo rather than a correct word it has not seen.

`.vale.ini` applies the builtin `Vale` checks everywhere, and the three upstream
styles only under `docs/` — the tutorial and the API reference, which are
read by someone learning the tool. Four upstream rules are off:

- `Google.EmDash` and `Microsoft.Dashes` want unspaced em dashes; this repository
  spaces them, deliberately, as `AGENTS.md` states.
- `Google.Quotes` and `Microsoft.Quotes` want punctuation inside the closing
  quote; the house style is logical punctuation, and a quotation around a code
  span decides it.

`MinAlertLevel = warning` makes the gate fail on errors only. The warnings and
suggestions a strict style guide reports are review prompts — passive voice,
wordiness, E-Prime — and a documentation change that reads well may have several.
Treat them as a second opinion, not a verdict.

To update a style, replace its directory and license from the pinned upstream tag,
bump the version above, and run `pixi run --locked -e lint crossgrain run repo-vale`. No
`vale sync` and no network access is needed for ordinary linting.
