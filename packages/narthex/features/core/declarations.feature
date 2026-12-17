Feature: What an app declares
  An app is a group of commands. A command declares the inputs it takes, what it
  depends on, what it returns and how that is written; a group declares the hooks
  that run around every command and the renderers that write what a command returns.

  Scenario: a command takes an option with a default
    Given the app "probe" with the command "greet"
    When I run "greet"
    Then the output is "hello, world!"
    When I run "greet --who Ada"
    Then the output is "hello, Ada!"

  Scenario: an input is converted, and a value it cannot convert is refused
    Given the app "probe" with the command "double", which takes a number
    When I run "double 21"
    Then the output is "42"
    When I run "double many"
    Then the exit code is 2
    And the error says "invalid value for <number>: invalid literal for int() with base 10: 'many'"

  Scenario: what a command declares is what an agent is told
    Given the app "probe" with the command "greet"
    When I ask the app for its IR
    Then the command "greet" declares the input "who" with the default "world"
    And the command "greet" depends on "get_prefix"
    And the command "greet" returns "str"

  Scenario: Option declares a value typed after its flag, Argument one typed by position
    Given the app "probe" with a command that takes an Argument and an Option
    When I run "shout Ada"
    Then the output is "ADA!"
    When I run "shout --loud Ada"
    Then the output is "ADA!!"

  Scenario: Option written for a positional is refused, naming Argument
    Given an app whose command declares a positional with Option
    When I ask for its tree
    Then the declaration fails saying "but 'word' would be positional: use Argument"

  Scenario: Argument written for an option is refused, naming Option
    Given an app whose command declares an option with Argument
    When I ask for its tree
    Then the declaration fails saying "but 'force' would be --force: use Option"

  Scenario: a settings model declares its fields with Field
    Given a settings model whose field is declared with Option
    Then the settings say "a settings model uses Field(...)"
