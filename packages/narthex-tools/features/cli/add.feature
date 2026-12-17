Feature: narthex add
  add writes one command module into a project that already exists. The file holds
  the function; registering it is a change to a module add did not write.

  Background:
    Given the project "shop" is scaffolded

  Scenario: the module is written where the registration will find it
    When I run "narthex add users/search" in that project
    Then the exit code is 0
    And the file in the project "src/shop/commands/users/search.py" exists
    And the file in the project "src/shop/commands/users/search.py" contains "def search("

  Scenario: the module is a function only, and says so
    When I run "narthex add invoice/list" in that project
    Then the exit code is 0
    And the file in the project "src/shop/commands/invoice/list.py" holds the docstring "The invoice/list command."

  Scenario: a module that is already there is kept unless it is forced
    Given the project "shop" already has the command "users/search"
    When I run "narthex add users/search" in that project
    Then the exit code is 5
    And the error says "already exists"

  Scenario: a path that is not a command path is refused
    When I run "narthex add 'not a path'" in that project
    Then the exit code is 1
    And the error says "is not a command path"
