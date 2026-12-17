Feature: The skill document
  <app> agents skill prints what an agent reads about an app: its name, what it
  is for, every exposed command with its inputs, the global flags and the
  settings.

  Scenario: what an agent reads about an app
    Given the app "demo" declares:
      | path          |
      | greet         |
      | invoice total |
    When I run "agents skill"
    Then the output is:
      """
      ---
      name: demo
      description: A demo app.
      ---

      # demo

      A demo app.

      ## Commands

      ### `demo greet`

      Say hello.

      A longer description.

      - `name`, str, required
      - `times`, int, optional, default `1`: How often

      ### `demo invoice total`

      Add up the invoices.

      ## Global flags

      - `-h, --help`: Show this help and exit.
      - `--json`: Write records as NDJSON, one JSON document per line.
      - `--table`: Lay records out as a table even when stdout is not a terminal.
      - `--dry-run`: Run a command's plan steps without their bodies.
      - `--no-input`: Never prompt; a missing input is an error.
      - `-y, --yes`: Answer every confirmation with yes.
      - `--set KEY=VALUE`: Override one setting; may be repeated.
      - `--debug`: Print a traceback when a command fails.
      - `--no-color`: Write no ANSI styles.
      - `--version`: Print the version of the app and exit.
      """

  Scenario: what an agent reads about the inputs of a command
    Given the app "demo" declares:
      | path   |
      | deploy |
    When I run "agents skill"
    Then the output says "- `target`, Literal['dev', 'prod'], required, choices: `dev`, `prod`: Where to deploy"
    And the output says "- `token`, str, optional, default ``, secret: The token"

  Scenario: only the commands an agent may call are in the document
    Given the app "demo" declares:
      | path           | mcp   |
      | greet          |       |
      | secret         | false |
      | report         | false |
      | report summary |       |
    When I run "agents skill"
    Then the output says "### `demo greet`"
    And the output does not say "secret"
    And the output does not say "summary"

  Scenario: the settings of an app are in the document, and a secret is marked
    Given the app "demo" with settings and an agent
    When I run "agents skill"
    Then the output says "## Settings"
    And the output says "- `token`, str, secret: API token"

  Scenario: an app without settings has no settings in the document
    Given the app "demo" declares:
      | path  |
      | greet |
    When I run "agents skill"
    Then the output does not say "## Settings"

  Scenario: the agent service names the document
    Given the app "demo" with an agent named "demo-agent"
    When I run "agents skill"
    Then the output says "name: demo-agent"
    And the output says "# demo-agent"

  Scenario: an app may replace one block of the template of the document
    Given the app "demo" with a skill template of its own
    When I run "agents skill"
    Then the output says "- `demo greet`: Say hello."
    And the output says "- `demo invoice total`: Add up the invoices."
    And the output does not say "## Commands"
    And the output says "## Global flags"
