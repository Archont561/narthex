Feature: narthex check
  check loads the app of a project and lints what it declares. A finding says where
  it was found, and the exit code says whether the app is sound.

  Scenario: the project of the working directory is ok
    When I run "narthex check"
    Then the exit code is 0
    And the output says "narthex: ok,"

  Scenario: the report is a JSON record under --json
    When I run "narthex --json check --target narthex_tools.cli:app"
    Then the exit code is 0
    And the JSON output says "app" is "narthex"
    And the JSON output says "ok" is true
    And the JSON output says "findings" is []

  Scenario: a command without a docstring or help text is a finding
    Given the project "undocumented" has the command "bare", which has no docstring and an input without help
    When I run "narthex check --path ." in a directory of its own
    Then the exit code is 1
    And the output says "undocumented: 2 problem(s)"
    And the output says "undocumented bare (undocumented/cli.py:9): has no docstring, so its help shows nothing"
    And the output says "undocumented bare (undocumented/cli.py:9): input --x has no help text; give it Option(help=...) or Argument(help=...)"

  Scenario: a command that prints to the process is a finding
    Given the project "noisy" has the command "loud", which prints to the process
    When I run "narthex check --path ." in a directory of its own
    Then the exit code is 1
    And the output says "noisy loud (noisy/cli.py:11): print()"

  Scenario: an app that cannot be imported is an error
    When I run "narthex check --target no_such_module:app"
    Then the exit code is 1
    And the error says "cannot import 'no_such_module'"
