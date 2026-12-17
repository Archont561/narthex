Feature: The services of an app
  An app is made of services: the settings it is configured with, the agent
  surface it shows an agent, and the shell that completes it. Each service owns
  its command group and is taken as a dependency; a test replaces one with
  app.dependency_overrides.

  Scenario Outline: each service owns its command group
    When I ask <service> for its command group
    Then the group is called "<group>"

    Examples:
      | service  | group  |
      | settings | config |
      | agent    | agents |
      | shell    | shell  |

  Scenario Outline: an app mounts the groups of the services it has
    Given the app "demo" has <services>
    When I ask the app for its IR
    Then its sub-apps are "<apps>"

    Examples:
      | services              | apps                  |
      | nothing               | shell                 |
      | settings              | config, shell         |
      | an agent              | agents, shell         |
      | settings and an agent | config, agents, shell |

  Scenario: what an app has when it is given nothing
    Given the app "demo" has nothing
    Then its shell service is a Shell
    And its output is a RichOutput
    And a new context is an AppContext

  Scenario: a command takes the services as dependencies
    Given the app "demo" has settings and an agent
    And the command "show", which names the services it is given
    When I run "show"
    Then the output is "Model demo Shell"

  Scenario: the built-in commands take their service
    Given the app "demo" has an agent
    And its agent service is replaced with a fake one
    And its shell service is replaced with a fake one
    When I run "agents skill"
    Then the output is "# demo for agents"
    When I run "shell completion zsh"
    Then the output is "# zsh script for demo"

  Scenario: an app can be given another shell service
    Given the app "demo" with a shell service of its own
    When I run "shell completion fish"
    Then the output is "# fish script for demo"
    When I run "__complete sh"
    Then the output is:
      """
      :none
      shell	An interactive session, and the completion scripts for bash, zsh, fish and PowerShell.
      """

  Scenario: the shell service answers completions
    Given the app "demo" with a shell service that completes:
      | word | description |
      | one  | the first   |
      | two  |             |
    When I run "__complete x"
    Then the output is:
      """
      :file
      one	the first
      two
      """

  Scenario: the services of an app can be replaced in a test
    Given the app "demo" has settings and an agent
    And its settings service is replaced with another one
    And its agent service is replaced with a fake one
    When I run "--json config list"
    Then the record is [{"key": "only", "value": "other", "source": "default"}]
    When I run "agents skill"
    Then the output is "# demo for agents"

  Scenario: the host is a dependency too
    Given the app "demo" with the command "streams", which counts the streams of its host
    When I run "streams"
    Then the output is "3"
