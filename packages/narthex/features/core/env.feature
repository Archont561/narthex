Feature: An input bound to an environment variable, and where its value came from
  An input may name an environment variable with env=. The value is taken from
  the first of these that is present: the token, the variable, the default, and
  -- for a required input with none of them -- a prompt. A command can ask which
  one won, through ctx.origin and ctx.origins, and is given a record with no
  value in it, so it can say what it acted on without having anything to leak.

  Scenario: the variable is read when no token is given
    Given the app "demo" with a command whose token may come from the environment
    When I run "deploy" with DEMO_TOKEN=from-the-environment
    Then the record is {"token": "env"}

  Scenario: the token beats the environment
    Given the app "demo" with a command whose token may come from the environment
    When I run "deploy --token from-the-line" with DEMO_TOKEN=from-the-environment
    Then the record is {"token": "token"}

  Scenario: the default is what is left when neither is present
    Given the app "demo" with a command whose token may come from the environment
    When I run "deploy"
    Then the record is {"token": "default"}

  Scenario: a required input with a variable is not asked for
    Given the app "demo" with a command that needs a token from the environment
    When I run "deploy" with DEMO_TOKEN=s3cret
    Then the exit code is 0
    And the record is {"source": "env"}

  Scenario: a required input with no variable and no token is refused
    Given the app "demo" with a command that needs a token from the environment
    When I run "deploy"
    Then the exit code is 2
    And the error says "missing --token"

  Scenario: the value of the variable never reaches what the framework writes
    Given the app "demo" with a command whose token may come from the environment
    When I run "--json deploy" with DEMO_TOKEN=canary-value-4b1
    Then the output does not hold "canary-value-4b1"
    And the error does not hold "canary-value-4b1"

  Scenario: the origin says the value is secret without holding it
    Given the app "demo" with a command that reports the origin of its token
    When I run "deploy" with DEMO_TOKEN=canary-value-4b1
    Then the record is {"name": "token", "source": "env", "secret": true}
