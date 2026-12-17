Feature: A positional that takes every word left on the line
  A command that wraps another tool hands it the rest of the line. `args: list[str]`
  as a positional says "everything from here on". Once it begins, every word is one
  of its own -- a wrapper does not know its tool's flags -- except a flag of the
  framework itself, which has no other spelling. `--` still says "words from here,
  even before the rest of the line has begun".

  Scenario: every word after the command reaches the handler
    Given an app "wrap" with a command that forwards the rest of the line
    When I run "forward a b c"
    Then the record is {"args": ["a", "b", "c"], "verbose": false}

  Scenario: the rest of the line may be empty
    Given an app "wrap" with a command that forwards the rest of the line
    When I run "forward"
    Then the record is {"args": [], "verbose": false}

  Scenario: after a double dash, an option is a value
    Given an app "wrap" with a command that forwards the rest of the line
    When I run "forward -- -c --flag"
    Then the record is {"args": ["-c", "--flag"], "verbose": false}

  Scenario: the command's own options may stand before the rest of the line
    Given an app "wrap" with a command that forwards the rest of the line
    When I run "forward --verbose a b"
    Then the record is {"verbose": true, "args": ["a", "b"]}

  Scenario: a word of the tool's that looks like an option is a word
    Given an app "wrap" with a command that forwards the rest of the line
    When I run "forward ps -a"
    Then the record is {"args": ["ps", "-a"], "verbose": false}

  Scenario: before the rest of the line, an option is still the command's
    Given an app "wrap" with a command that forwards the rest of the line
    When I run "forward -v"
    Then the exit code is 2
    And the error says "unknown option -v"

  Scenario: the framework's own flags still mean what they mean
    Given an app "wrap" with a command that forwards the rest of the line
    When I run "forward ps --json"
    Then the record is {"args": ["ps"], "verbose": false}

  Scenario: help says the positional takes the rest of the line, and is not required
    Given an app "wrap" with a command that forwards the rest of the line
    When I run "forward --help"
    Then the output says "ARGS ..."
    And the output omits "[required]"

  Scenario: an option of the command is not a word wherever it stands
    Given an app "wrap" whose command takes a value option and the rest of the line
    When I run "show --target x a"
    Then the record is {"args": ["a"], "target": "x"}

  Scenario: an option after the rest of the line has begun is still the command's
    Given an app "wrap" whose command takes a value option and the rest of the line
    When I run "show a --target x"
    Then the record is {"args": ["a"], "target": "x"}

  Scenario: after a double dash, an option of the command is a word again
    Given an app "wrap" whose command takes a value option and the rest of the line
    When I run "show a -- --target x"
    Then the record is {"args": ["a", "--target", "x"], "target": "."}
