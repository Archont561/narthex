Feature: The agents commands
  An app with an agent service has the built-in agents commands: skill prints the
  skill document and mcp serves the tools. They are the agent service's own
  group, and no agent ever calls them.

  Scenario: the commands of the agents group
    Given the app "demo" with settings and an agent
    When I run "agents --help"
    Then the output says "usage: demo agents"
    And the output says "mcp"
    And the output says "skill"

  Scenario: an app without an agent service has no agents commands
    Given the app "demo"
    When I run "agents skill"
    Then the exit code is 2
    And the error says "unknown command 'agents' under demo"

  Scenario: a command that asks for the agent of an app that has none is refused
    Given the app "demo" with the command "show", which asks for the agent service
    When I run "show"
    Then the exit code is 1
    And the error says "this app has no agent surface"

  Scenario: no agent ever calls the agents commands
    Given the app "demo" with settings and an agent
    When I ask the agent which commands it exposes
    Then no command is exposed

  Scenario: the skill document is the one the agent service writes
    Given the app "demo" with an agent whose skill document is its own
    When I run "agents skill"
    Then the output is "# demo for agents"
