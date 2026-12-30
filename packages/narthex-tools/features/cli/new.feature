Feature: narthex new
  new writes a tool that is a narthex app: a package, a command, a test of its own
  and a pyproject that declares it. What it writes may be replaced by the project.

  Scenario: the new tool is written
    When I run "narthex new demo-tool" in a directory of its own
    Then the exit code is 0
    And the error says "wrote 20 files"
    And the file "demo-tool/src/demo_tool/app.py" exists
    And the file "demo-tool/pyproject.toml" contains demo-tool = "demo_tool.app:main"

  Scenario: a dry run writes nothing
    When I run "narthex new dry-tool --dry-run" in a directory of its own
    Then the exit code is 0
    And the output says "would write 20 file(s)"
    And there is no file "dry-tool"

  Scenario: an existing tool is kept unless it is forced
    Given the file "twice/README.md" holds mine
    When I run "narthex new twice" in a directory of its own
    Then the exit code is 5
    And the error says "already exists"
    And the file "twice/README.md" holds mine
    When I run "narthex new twice --force" in a directory of its own
    Then the exit code is 0
    And the file "twice/README.md" contains twice
