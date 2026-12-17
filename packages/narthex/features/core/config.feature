Feature: The config commands of an app
  An app that has settings has a config group: where its settings come from, what
  each is set to, and where to write one. The layers are read in order: what the
  command line sets, then the environment, then the file of the working directory,
  then what the model declares. The app of these examples is demo; its settings are
  url, token (a secret), retries, tags and mode.

  Scenario: path names the files in use
    When I run "--json config path"
    Then the exit code is 0
    And the record is {"format": "toml", "global": null, "local": null}

  Scenario: list shows every setting with its value and where that value comes from
    When I run "--json config list"
    Then "url" is "https://example.test" from "default"
    And "token" is "********" from "default"
    And "retries" is 3 from "default"
    And "tags" is [] from "default"
    And "mode" is "dev" from "default"

  Scenario: a secret is masked unless it is revealed
    When I run "--json config list" with DEMO_TOKEN=s3cret
    Then "token" is "********" from "env"
    When I run "--json config list --reveal" with DEMO_TOKEN=s3cret
    Then "token" is "s3cret" from "env"

  Scenario: the layers override each other
    Given the file ".demo.toml" holds retries = 5
    When I run "--json config list"
    Then "retries" is 5 from "local"
    When I run "--json config list" with DEMO_RETRIES=7
    Then "retries" is 7 from "env"
    When I run "--json --set retries=9 config list"
    Then "retries" is 9 from "override"

  Scenario: get prints one setting
    When I run "config get retries"
    Then the output is "3"
    When I run "config get nope"
    Then the exit code is 2
    And the error says "unknown setting 'nope'"

  Scenario: set writes the file of the working directory and keeps the rest
    Given the file "demo.toml" holds url = "https://kept.test"
    When I run "config set retries=7"
    Then the exit code is 0
    And the file "demo.toml" contains url = "https://kept.test"
    And the file "demo.toml" contains retries = 7
    When I run "--json config list"
    Then "retries" is 7 from "local"

  Scenario: a value that is not the type of the setting changes nothing
    When I run "config set retries=many"
    Then the exit code is 2
    And the error says "invalid value for retries"
    And there is no file "demo.toml"

  Scenario: init writes the current values and leaves secrets empty
    When I run "config init" with DEMO_RETRIES=7
    Then the exit code is 0
    And the file "demo.toml" contains url = "https://example.test"
    And the file "demo.toml" contains token = ""
    And the file "demo.toml" contains retries = 7
    When I run "config init"
    Then the exit code is 5
    And the error says "already exists"
