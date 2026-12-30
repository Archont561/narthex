Feature: narthex explain
  explain says what a run would do without doing it: the command it reaches, the
  dependencies it would build, and the values it resolves. The line is walked the
  way the engine walks it, so a typo fails here as it fails at run time.

  Scenario: an explained run names the command and its summary
    When I run "narthex explain -- check"
    Then the exit code is 0
    And the output says "Check an app"

  Scenario: an explained run says what it would depend on
    When I run "narthex explain -- check"
    Then the exit code is 0
    And the output says "depends on get_toolchain_service"

  Scenario: the values are the ones the handler would receive
    When I run "narthex --json explain -- check --target narthex_tools.app:app"
    Then the exit code is 0
    And the output says "called"
    And the output says "narthex_tools.app:app"

  Scenario: a line that names no command is the same mistake a run makes
    When I run "narthex explain -- nonsense"
    Then the exit code is 2
    And the error says "unknown command 'nonsense'"

  Scenario: a line that names a group is refused, because there is nothing to run
    When I run "narthex explain -- agents"
    Then the exit code is 1
    And the error says "is a group"

  Scenario: explain with no line says what it needs
    When I run "narthex explain"
    Then the exit code is 1
    And the error says "explain needs a command line"
