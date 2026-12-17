Feature: Which commands an agent may call
  An agent calls the commands of an app as MCP tools, each named for the path of
  the command. A command is exposed unless something nearer says otherwise: its
  own mcp=, then the mcp= of the nearest group, then the top-level names the
  agent service lists. A built-in command is never exposed.

  Scenario: every command is a tool, named for its path
    Given the app "demo" declares:
      | path          |
      | greet         |
      | invoice total |
    When I ask the agent which commands it exposes
    Then the tools are "demo_greet, demo_invoice_total"

  Scenario: a command that says no agent may call it is not a tool
    Given the app "demo" declares:
      | path   | mcp   |
      | greet  |       |
      | secret | false |
    When I ask the agent which commands it exposes
    Then the tools are "demo_greet"

  Scenario: a group that says no agent may call it hides the commands under it
    Given the app "demo" declares:
      | path           | mcp   |
      | invoice total  |       |
      | report         | false |
      | report summary |       |
    When I ask the agent which commands it exposes
    Then the tools are "demo_invoice_total"

  Scenario: a command under a hidden group may say an agent may call it
    Given the app "demo" declares:
      | path           | mcp   |
      | report         | false |
      | report summary |       |
      | report forced  | true  |
    When I ask the agent which commands it exposes
    Then the tools are "demo_report_forced"

  Scenario: the agent service exposes only the top-level names it lists
    Given the app "demo" declares:
      | path          |
      | greet         |
      | invoice total |
    And the agent service exposes only "invoice"
    When I ask the agent which commands it exposes
    Then the tools are "demo_invoice_total"

  Scenario: a built-in command is never a tool
    Given the app "demo" with settings and an agent
    When I ask the agent which commands it exposes
    Then no command is exposed

  Scenario: what an agent is told about a command
    Given the app "demo" declares:
      | path  |
      | greet |
    When I ask the agent which commands it exposes
    Then the tool "demo_greet" is:
      """
      {
        "name": "demo_greet",
        "description": "Say hello.\n\nA longer description.",
        "inputSchema": {
          "type": "object",
          "properties": {
            "name": {"type": "string"},
            "times": {"type": "integer", "description": "How often", "default": 1},
            "dry_run": {"type": "boolean", "description": "Run the command's plan steps without their bodies."}
          },
          "required": ["name"],
          "additionalProperties": false
        }
      }
      """

  Scenario: a command with no summary is described by its tool name
    Given the app "demo" declares:
      | path |
      | bare |
    When I ask the agent which commands it exposes
    Then the tool "demo_bare" is described as "demo_bare"

  Scenario: an input with a converter of its own is a string, or a list of strings
    Given the app "demo" declares:
      | path     |
      | schedule |
    When I ask the agent which commands it exposes
    Then the input "when" of the tool "demo_schedule" is {"type": "string", "description": "The month"}
    And the input "tags" of the tool "demo_schedule" is {"type": "array", "items": {"type": "string"}, "description": "Tags"}

  Scenario: a command that needs a secret cannot be exposed
    Given the app "demo" declares:
      | path  |
      | login |
    When the app builds its command tree
    Then the app does not build: "agents mcp: demo login needs the secret input 'password' and cannot be exposed; add mcp=False to the command or give the input a default"

  Scenario: two commands that would be one tool name
    Given the app "demo" declares:
      | path           |
      | report_summary |
      | report summary |
    When the app builds its command tree
    Then the app does not build: "agents mcp: two tools would be named 'demo_report_summary'"
