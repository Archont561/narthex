Feature: What runs around every command
  A hook applies to every command of its app and of the sub-apps mounted under it.
  A before hook runs before the command, the innermost app first; an after hook
  runs when the command is over and sees what it produced.

  Scenario: before hooks run inwards and after hooks outwards
    Given the app "root" has the sub-app "sub", and both have a before hook and an after hook
    When I run "sub go"
    Then the output is "ok"
    And the order was "before root, before sub, handler, after sub, after root"

  Scenario: a before hook that refuses stops the command before anything is asked
    Given the app "root" has a before hook that refuses with "not today"
    And the command "go" asks for a Name
    When I run "go" on the terminal with "acme"
    Then the exit code is 3
    And the error says "error: not today"
    And the error says "hint: try tomorrow"
    And nothing was asked

  Scenario: an after hook sees what the command produced
    Given the app "root" has an after hook that records the outcome
    And the command "bad" fails with "broken"
    When I run "bad"
    Then the exit code is 1
    And the outcome had the exit code 1 and the error "broken"

  Scenario: an after hook that fails becomes the failure of a command that worked
    Given the app "root" has an after hook that refuses with "the output is not acceptable"
    When I run "go"
    Then the exit code is 3
    And the output is "ok"
    And the error says "the output is not acceptable"
