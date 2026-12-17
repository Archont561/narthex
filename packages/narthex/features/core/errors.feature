Feature: The exit status of a failure an app declares
  An app declares its own failure as a subclass of one of the framework's errors,
  and chooses the exit status it answers with. Four statuses belong to the engine
  -- success and help, a usage error, an interrupt, a closed pipe -- and a failure
  that took one of them could not be told apart from the framework's own. Taking
  one is refused when the class is declared, while the app is being written, not
  when a user finally hits that path.

  Scenario: an app chooses a status the engine does not use
    When an app declares a failure with exit status 7
    Then the failure is accepted with status 7

  Scenario: an app takes the status of a usage error
    When an app declares a failure with exit status 2
    Then the declaration is refused
    And the refusal says "E2.exit_code is 2, which is what the framework exits with for a usage error"

  Scenario: an app takes the status of an interrupt
    When an app declares a failure with exit status 130
    Then the declaration is refused
    And the refusal says "which is what the framework exits with for an interrupt"

  Scenario: a new kind of usage failure inherits the usage status
    When an app declares a new kind of usage failure that names no status
    Then the failure is accepted with status 2
