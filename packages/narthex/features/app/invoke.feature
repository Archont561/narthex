Feature: Running an app
  App.invoke runs one command line in-process and gives back the exit code and
  the records; what a human reads goes to the streams it was given. App.run runs
  the same command line on the streams of the process and exits with its code.

  Scenario: what a command returns is a record, written for a human
    Given the app "demo" with the command "total", which returns a record
    When I run "total"
    Then the exit code is 0
    And the output is:
      """
      amount: 10
      tax:    2
      total:  12
      """
    And the record is {"amount": 10, "tax": 2, "total": 12}

  Scenario: under --json a record is one line of JSON
    Given the app "demo" with the command "total", which returns a record
    When I run "--json total"
    Then the output is the JSON {"amount": 10, "tax": 2, "total": 12}
    And the record is {"amount": 10, "tax": 2, "total": 12}

  Scenario: a failure is a tree on stderr, and its exit code says what it was
    Given the app "demo" with the command "refuse", which refuses with a hint
    When I run "refuse"
    Then the exit code is 1
    And the error says "error: not today"
    And the error says "hint: try tomorrow"
    And the output is empty

  Scenario: a failure says what caused it
    Given the app "demo" with the command "crash", which fails with a cause
    When I run "crash"
    Then the exit code is 1
    And the error says "error: the failure"
    And the error says "caused by: ValueError: the cause"

  Scenario Outline: a command line that is wrong is refused before the command runs
    Given the app "demo" with the command "greet", which takes a name
    When I run "<command>"
    Then the exit code is 2
    And the error says "<message>"
    And the output is empty

    Examples:
      | command                | message                                                                           |
      | greet                  | error: missing <name>                                                             |
      | greet Ada x            | error: unexpected argument 'x'                                                    |
      | greet Ada --times many | error: invalid value for --times: invalid literal for int() with base 10: 'many' |
      | greet --nope           | error: unknown option --nope                                                      |
      | nope                   | error: unknown command 'nope' under demo                                          |
      | --nope greet Ada       | error: unknown option --nope                                                      |

  Scenario Outline: a root flag that is not one is refused by name, wherever it stands
    Given the app "demo" with the command "greet", which takes a name
    When I run "<command>"
    Then the exit code is 2
    And the error says "<message>"
    And the output is empty

    Examples:
      | command          | message                     |
      | --jso greet Ada  | error: unknown option --jso |
      | --nocolor greet Ada | error: unknown option --nocolor |
      | -j greet Ada     | error: unknown option -j    |

  Scenario: a near miss of a root flag is refused with the flag it nearly is
    Given the app "demo" with the command "greet", which takes a name
    When I run "--jsn greet Ada"
    Then the exit code is 2
    And the error says "unknown option --jsn; did you mean --json?"

  Scenario: an app that does not build is described by its problems, and does not run
    Given the app "demo" with a command that cannot be declared
    When I ask the app for its document
    Then the document has the problem "dependency needs_input: parameter 'value' has no default; a dependency takes the context or other dependencies, not inputs" at "demo bad"
    When I run "bad"
    Then the exit code is 1
    And the error says "startup failed"
    And the error says "demo bad: dependency needs_input"

  Scenario: an app whose context cannot be made without arguments does not build
    Given the app "demo" with a context that takes an argument
    When I ask the app for its document
    Then the document has the problem "Ctx must be constructible without arguments" at "demo"
    When I run "greet"
    Then the exit code is 1
    And the error says "startup failed"

  Scenario: an app whose context is not an AppContext does not build
    Given the app "demo" with a context that is not an AppContext
    When I ask the app for its document
    Then the document has the problem "ctx must be an AppContext subclass, not <class 'object'>" at "demo"

  Scenario: run writes to the streams of the process and exits with the code
    Given the app "demo" with the command "greet", which takes a name
    When the app runs "greet Ada"
    Then the exit code is 0
    And the output is "Hello Ada"

  Scenario: ainvoke runs on the caller's event loop
    Given the app "demo" with the command "greet", which takes a name
    When I run "greet Ada" on the event loop
    Then the exit code is 0
    And the output is "Hello Ada"
    And the record is "Hello Ada"

  Scenario: under --json, help is one JSON object and not help text
    Given the app "demo" with the command "total", which returns a record
    When I run "--json total --help"
    Then the output is one JSON object whose "asked" is true

  Scenario: a group with no command of its own answers in JSON under --json
    Given the app "demo" with a sub-app "sub"
    When I run "--json sub"
    Then the output is one JSON object whose "asked" is false
    And the JSON lists the command "total" under "sub"

  Scenario: a command that is nearly one says which one it nearly is
    Given the app "demo" with the command "total", which returns a record
    When I run "totl"
    Then the exit code is 2
    And the error says "unknown command 'totl' under demo; did you mean 'total'?"

  Scenario: a command that is nowhere near one gets no suggestion
    Given the app "demo" with the command "total", which returns a record
    When I run "zzz"
    Then the exit code is 2
    And the error says "unknown command 'zzz' under demo"

  Scenario: a command that yields writes each record as it is produced
    Given the app "demo" with the command "count", which yields records
    When I run "count"
    Then the exit code is 0
    And the output is:
      """
      1
      2
      3
      """
    And the records are 1, 2 and 3

  Scenario: under --json a stream is one line per record
    Given the app "demo" with the command "count", which yields records
    When I run "--json count"
    Then the output is:
      """
      1
      2
      3
      """

  Scenario: a stream that fails partway keeps what it already wrote
    Given the app "demo" with the command "count", which yields records and then fails
    When I run "count"
    Then the exit code is 1
    And the output is:
      """
      1
      2
      """
    And the records are 1 and 2
    And the error says "RuntimeError: the source went away"

  Scenario: a handler that yields must say what one record is
    Given the app "demo" with a command that yields but does not say what a record is
    When I ask the app for its document
    Then the document has the problem "a handler that yields must annotate its return as the shape each record is: Iterator[Invoice], not None" at "demo bad"
