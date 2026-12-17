@environment
Feature: narthex doctor

  Every scenario here inherits the @environment tag: doctor answers with facts of the
  machine it runs on -- the interpreter's path, whether narthex is installed -- so
  what it says is checked by the steps and not by a golden. A golden of a fact of
  the machine is a diff waiting for the first CI run.
  doctor says what the toolchain found: the interpreter, this tool, and the packages
  some commands need. A missing optional package is a warning, not a failure.

  Scenario: the report names the interpreter and the tool
    When I run "narthex doctor"
    Then the exit code is 0
    And the output says "python"
    And the output says "narthex"
    And the output says "jinja2"

  Scenario: a package that is present says so
    When I run "narthex doctor"
    Then the exit code is 0
    And the output says "rich"

  Scenario: the report is a record per check under --json
    When I run "narthex --json doctor"
    Then the exit code is 0
    And the output says "check"
