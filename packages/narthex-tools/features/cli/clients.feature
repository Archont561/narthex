Feature: narthex clients
  `clients` writes a typed client for an app, from the app's manifest. The client
  builds the command line and decodes the `--json` answer; it has no dependency
  on narthex, so a project can hand it to a caller who does not have this package.

  The types it says a command returns come from its return annotation and, for
  models, the schema in `$defs` -- so a method is `Invoice`, not `unknown`. A
  manifest without `$defs` can still describe primitive and container results;
  unresolved model results stay open rather than pretending to know their fields.

  Background:
    Given a project whose command "greet" returns a model

  Scenario: a language is written as one file
    When I run "narthex clients" in that project
    Then the exit code is 0
    And the file in the project "client.py" exists

  Scenario: the language decides the file name
    When I run "narthex clients --lang typescript" in that project
    Then the exit code is 0
    And the file in the project "client.ts" exists

  Scenario: Rust is the third target
    When I run "narthex clients --lang rust" in that project
    Then the exit code is 0
    And the file in the project "client.rs" exists

  Scenario: the client says a command returns the model it returns
    When I run "narthex clients --lang typescript" in that project
    Then the exit code is 0
    And the file in the project "client.ts" contains "export interface Greeting {"
    And the file in the project "client.ts" contains "Promise<Greeting>"

  Scenario: a language nobody writes is refused, with the ones there are
    When I run "narthex clients --lang cobol" in that project
    Then the exit code is 5
    And the error says "unknown target language"

  Scenario: a file that is there is left alone
    Given a project that already has the client "python"
    When I run "narthex clients" in that project
    Then the exit code is 5
    And the error says "already there"

  Scenario: a refused write leaves the file it refused to replace exactly as it was
    Given a project whose client "python" is edited by hand
    When I run "narthex clients" in that project
    Then the exit code is 5
    And the file in the project "client.py" contains "edited by a person"

  Scenario: --force replaces it
    Given a project that already has the client "python"
    When I run "narthex clients --force" in that project
    Then the exit code is 0
    And the error says "wrote"
    And the file in the project "client.py" does not contain "edited by a person"

  Scenario: --out decides where it goes
    When I run "narthex clients --out generated" in that project
    Then the exit code is 0
    And the file in the project "generated/client.py" exists
