Feature: narthex deps
  deps prints the dependency graph: what each command asks for, and whether the
  answer is cached for the life of one request.

  Scenario: every dependency a command asks for is listed
    When I run "narthex deps"
    Then the exit code is 0
    And the output says "get_toolchain_service"
    And the output says "ToolchainPort"
    And the output says "cached"

  Scenario: a provider is listed once per command that asks for it
    When I run "narthex deps"
    Then the exit code is 0
    And the output says "check"

  Scenario: --why narrows it to the commands that ask for one provider
    When I run "narthex deps --why get_toolchain_service"
    Then the exit code is 0
    And the output says "get_toolchain_service"
    And the output does not hold "get_scaffold_service"

  Scenario: a provider nothing asks for is an empty answer, not a failure
    When I run "narthex deps --why nobody_asks_for_this"
    Then the exit code is 0
    And the output does not hold "get_toolchain_service"
