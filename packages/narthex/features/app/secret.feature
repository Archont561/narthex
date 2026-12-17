Feature: Secrets
  A secret is declared in a type, not in a flag. An input annotated Secret[T] is a
  secret input: the framework marks it so, its prompt hides what is typed, and the
  value is read once, with expose(), and printed as ******** everywhere else.

  Scenario: a token arrives as a secret of the type it wraps
    Given the app "demo" with a command that takes a secret port
    When I run "--json port 8080"
    Then the record is {"port": 8080, "kind": "int"}

  Scenario: a token that is not the type its secret wraps is a usage error
    Given the app "demo" with a command that takes a secret port
    When I run "port eighty"
    Then the exit code is 2
    And the error says "invalid value for <token>"

  Scenario: a record that holds a secret is written with the mask
    Given the app "demo" with a command that returns its secret
    When I run "--json deploy s3cret"
    Then the output does not hold "s3cret"
    And the output holds "********"
    And the record holds a secret the command may read

  Scenario: a secret default is redacted in help
    Given the app "demo" with a command that has a secret default
    When I run "deploy --help"
    Then the output does not hold "canary"
    And the output holds "********"

  Scenario: a token given in the wrong place is not echoed back
    Given the app "demo" with a command that has a secret default
    When I run "deploy canary-value"
    Then the error does not hold "canary-value"
    And the exit code is 2
