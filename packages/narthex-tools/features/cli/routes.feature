Feature: narthex routes
  routes prints the resolved tree: every command, the flags it takes, and where it is
  defined. It is the CLI half of a route; the HTTP half is doc-14's and is not here.

  Scenario: every command of the project is listed
    When I run "narthex routes"
    Then the exit code is 0
    And the output says "command"
    And the output says "flags"
    And the output says "routes"
    And the output says "check"

  Scenario: a route says where the command is defined
    When I run "narthex routes"
    Then the output says "command_groups/routes.py"

  Scenario: the flags of a route are written as they are typed
    When I run "narthex routes"
    Then the output says "--target <target>"

  Scenario: the tree is a record per command under --json
    When I run "narthex --json routes"
    Then the exit code is 0
    And the output says "has_http"
    And the output says "flags"

  Scenario: no command claims an HTTP route yet
    When I run "narthex --json routes"
    Then the exit code is 0
    And the output does not hold "has_http: true"
