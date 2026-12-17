Feature: What a command is given
  A command takes what it depends on as a parameter with Depends(...). The engine
  resolves each dependency once per invocation, the innermost first, and unwinds
  them in reverse order when the command is over.

  Scenario: the inner dependency is resolved first and unwound last
    Given a command that depends on "outer", which depends on "inner"
    When I run "go"
    Then the output is "inner+outer"
    And the order was "inner before, outer before, handler, outer after, inner after"

  Scenario: a dependency that is asked for twice is resolved once
    Given a command that depends on "inner" twice
    When I run "go"
    Then the output is "inner inner"
    And the order was "inner before, handler, inner after"

  Scenario: an override reaches the dependency of a dependency
    Given a command that depends on "outer", which depends on "inner"
    And "inner" is overridden with "fake"
    When I run "go"
    Then the output is "fake+outer"
    And the order was "outer before, handler, outer after"
