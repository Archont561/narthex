Feature: Shell completion
  An app completes its commands for bash, zsh, fish and PowerShell: one script
  each, and a README that says where the shell loads it from.

  Scenario Outline: the script of each shell is named for the app
    When <shell> is asked for the completion script of "myapp"
    Then the script is called "<filename>"
    And the script mentions "myapp"

    Examples:
      | shell      | filename    |
      | bash       | myapp.bash  |
      | zsh        | _myapp      |
      | fish       | myapp.fish  |
      | powershell | myapp.ps1   |

  Scenario: completions writes every script and the README
    When I write the completions of "myapp" into a directory
    Then the directory holds "myapp.bash", "_myapp", "myapp.fish", "myapp.ps1" and "README.md"
    And the README says "# Shell completion for myapp"

  Scenario: an app may replace the README
    Given the app "probe" has a README template of its own
    When the app writes its completions into a directory
    Then the directory holds "probe.bash", "_probe", "probe.fish", "probe.ps1" and "README.md"
    And the README says "readme for probe: bash, zsh, fish, powershell"
