Feature: Asking the user in the middle of a command
  A command that needs an answer asks for it. pick shows a list and hands back the
  member that was chosen; ask reads a line. Without a terminal there is nobody to
  ask: the default answers, and without a default it is a usage error.

  Scenario Outline: pick lists the members and takes the one that was chosen
    Given a command that picks an Environment
    When the user answers "<answer>" on the terminal
    Then the output is "<member>"
    And the question was "Environment\n  1) dev\n  2) staging\n  3) prod\nChoose: "

    Examples:
      | answer  | member  |
      | 2       | staging |
      | staging | staging |
      | prod    | prod    |

  Scenario: an answer that is not a member is refused, and the question is asked again
    Given a command that picks an Environment
    When the user answers "nope\ndev" on the terminal
    Then the output is "dev"
    And the refusal says "'nope' is not one of dev, staging, prod"

  Scenario: without a terminal the default is used
    Given a command that picks an Environment with the default dev
    When there is no terminal
    Then the output is "dev"

  Scenario: without a terminal and without a default it is a usage error
    Given a command that picks an Environment
    When there is no terminal
    Then the exit code is 2
    And the error says "error: missing answer to 'Environment'"

  Scenario: ask reads the line that was typed
    Given a command that asks for a Customer
    When the user answers "  acme " on the terminal
    Then the output is "acme"
    And the question was "Customer: "

  Scenario: an empty line gives the default of ask
    Given a command that asks for a Customer with the default "acme"
    When the user answers nothing on the terminal
    Then the output is "acme"
    And the question was "Customer [acme]: "
