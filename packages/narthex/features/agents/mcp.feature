Feature: The MCP server
  <app> agents mcp serves the exposed commands as MCP tools. A typed MCP client
  opens a session with the server, asks it for its tools and calls them; a tool
  call runs the command the way the command line does: its records are the
  result, a failure is a tool error, and what the command writes for a human goes
  to the log of the server.

  Background:
    Given the app "demo" declares:
      | path     |
      | greet    |
      | work     |
      | many     |
      | quiet    |
      | plan     |
      | fail     |
      | chatty   |
      | files    |
      | wipe     |
      | schedule |

  Scenario: the server introduces itself
    When the client starts a session
    Then the server is called "demo"
    And the server's instructions are "A demo app."
    And the client and the server agree on the protocol

  Scenario: the tools are the exposed commands
    When the client asks for the tools
    Then the server's tools are "demo_greet, demo_work, demo_many, demo_quiet, demo_plan, demo_fail, demo_chatty, demo_files, demo_wipe, demo_schedule"

  Scenario: calling a tool runs the command
    When the client calls "demo_greet" with {"name": "Ada"}
    Then the tool returns "Hello Ada"
    And the tool answered with:
      """
      "Hello Ada"
      """

  Scenario: a command that writes several records returns them all
    When the client calls "demo_many" with {}
    Then the tool returns [1, 2]
    And the tool answered with the lines of text:
      | 1 |
      | 2 |

  Scenario: a command that writes nothing returns no content
    When the client calls "demo_quiet" with {}
    Then the tool answers with no text

  Scenario: a dry run returns the plan of the command, and not its work
    When the client calls "demo_plan" with {"dry_run": true}
    Then the tool returns [{"dry_run": true, "steps": ["do it"]}, "done"]

  Scenario: a tool call that leaves out a required input is a tool error
    When the client calls "demo_greet" with {}
    Then the tool fails with:
      """
      {"kind": "usage", "code": "UsageError", "message": "missing <name>; pass it as a tool argument", "exit_code": 2}
      """

  Scenario: a tool call with an argument the command does not take is a tool error
    When the client calls "demo_greet" with {"name": "Ada", "nope": 1}
    Then the tool fails with:
      """
      {"kind": "usage", "code": "UsageError", "message": "unknown argument 'nope' for demo_greet", "exit_code": 2, "hint": "known arguments: dry_run, name, times"}
      """

  Scenario: a command that fails is a tool error
    When the client calls "demo_fail" with {}
    Then the tool fails with:
      """
      {"kind": "internal", "code": "NarthexError", "message": "not today", "exit_code": 1, "hint": "try tomorrow"}
      """

  Scenario: a command that needs a confirmation is refused
    When the client calls "demo_wipe" with {}
    Then the tool fails with:
      """
      {"kind": "refused", "code": "Refused", "message": "confirmation is required and this client cannot ask: Delete everything?", "exit_code": 3}
      """

  Scenario: an input with a converter of its own arrives as text, and is converted
    When the client calls "demo_schedule" with {"when": "2026-12", "tags": [" a ", "b "]}
    Then the tool returns "scheduled for 12 with ['a', 'b']"

  Scenario: a tool that does not exist is a protocol error
    When the client calls "nope" with {}
    Then the client is refused with "unknown tool 'nope'"

  Scenario: what a command writes for a human goes to the log of the server
    When the client calls "demo_chatty" with {}
    Then the tool returns "done"
    And the output says "working on it"

  Scenario: a client that asks for progress is told how far the command is
    When the client calls "demo_files" for its progress
    Then the progress is:
      | 0 | 2 | files   |
      | 1 | 2 | copying |
      | 2 | 2 | copying |
    And the tool returns "downloaded"
    And the progress was reported under one token

  Scenario: a client that sends its requests at once is answered for all of them
    When the client sends two requests at once:
      | the tools      |
      | demo_greet Ada |
    Then the request for the tools includes "demo_greet"
    And the tool "demo_greet" returns "Hello Ada"

  Scenario: the server speaks over the streams of its own process
    When a client process asks the server for the tools
    Then the server's tools include "demo_greet"
