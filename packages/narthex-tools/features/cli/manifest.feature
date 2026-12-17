Feature: narthex manifest
  The manifest is the IR of an app as one file, and `--check` is the comparison
  of that file with the code. `--format opencli` writes a projection instead:
  the OpenCLI Specification (opencli.org) document of the same app, for a reader
  that has never heard of narthex. The projection is lossy by decision -- hooks,
  renderers and the types behind a flag survive only in metadata -- and the
  drift check has no opinion about it.

  Background:
    Given a store that sells and refunds

  Scenario: the default format is the IR
    When I run "narthex manifest" in that project
    Then the exit code is 0
    And the JSON output says "ir" is 1

  Scenario: the OpenCLI document says which specification it speaks
    When I run "narthex manifest --format opencli" in that project
    Then the exit code is 0
    And the JSON output says "opencli" is "0.1"
    And the JSON output says "info.title" is "store"

  Scenario: --check compares the narthex manifest only
    When I run "narthex manifest --check --format opencli" in that project
    Then the exit code is 2
    And the error says "narthex manifest only"

  Scenario: a format nobody wrote is refused with the ones there are
    When I run "narthex manifest --format yaml" in that project
    Then the exit code is 2
    And the error says "unknown format"
