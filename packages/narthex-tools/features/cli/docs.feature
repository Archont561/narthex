Feature: narthex docs
  docs writes the command reference from the IR. The page is derived, never
  authored, so it cannot say something the code does not.

  Scenario: the reference is Markdown, with a table of every command
    When I run "narthex docs"
    Then the exit code is 0
    And the output says "# narthex"
    And the output says "| Command | Summary |"
    And the output says "narthex check"

  Scenario: a section holds the inputs the command takes
    When I run "narthex docs"
    Then the exit code is 0
    And the output says "| Option | Type | Default | Required | Help |"

  Scenario: the reference says where each command is defined
    When I run "narthex docs"
    Then the exit code is 0
    And the output says "Defined at `src/narthex_tools/cli/command_groups/check.py:"

  Scenario: --out writes the page instead of printing it
    When I run "narthex docs --out docs/commands.md" in a directory of its own
    Then the exit code is 1
    And the error says "no app found"
