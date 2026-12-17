Feature: Converting what a user types into the value a command needs
  A command declares what it takes: an annotation. What arrives — a token from the
  command line, a JSON value from an agent — is converted to that type. What cannot
  be converted is refused with a message that names the input.

  Scenario Outline: a token becomes the value of the annotation
    When I convert the token "<token>" to <type>
    Then the value is <value>

    Examples:
      | type      | token | value           |
      | bool      | true  | True            |
      | bool      | off   | False           |
      | int       | 12    | 12              |
      | int       | -3    | -3              |
      | float     | 1.5   | 1.5             |
      | Decimal   | 1.50  | Decimal("1.50") |
      | str       | x     | "x"             |
      | Path      | a/b   | Path("a/b")     |
      | State     | open  | State.open      |
      | date      | 2026-12-03 | date(2026, 12, 3) |
      | datetime  | 2026-12-03T09:30 | datetime(2026, 12, 3, 9, 30) |
      | time      | 09:30 | time(9, 30)     |

  Scenario Outline: a token that is not a value of the annotation is refused
    When I convert the token "<token>" to <type>
    Then the refusal is "invalid value for --thing: <message>"

    Examples:
      | type    | token | message                                        |
      | bool    | maybe | 'maybe' is not a boolean                       |
      | State   | nope  | 'nope' is not one of ['draft', 'open', 'paid']; did you mean 'open'? |
      | Level   | 2     | '2' is not one of [1, 2]; did you mean '2'?    |
      | date    | 03/12/2026 | '03/12/2026' is not a date; write one as YYYY-MM-DD |
      | time    | 9am   | '9am' is not a time; write one as HH:MM         |
      | int     | x     | invalid literal for int() with base 10: 'x'    |
      | float   | x     | could not convert string to float: 'x'         |
      | Decimal | many  | 'many' is not a number                         |

  Scenario Outline: a JSON value from an agent becomes the value of the annotation
    When I convert the JSON value <json> to <type>
    Then the value is <value>

    Examples:
      | type        | json             | value                    |
      | bool        | true             | True                     |
      | int         | 12               | 12                       |
      | int         | "12"             | 12                       |
      | float       | 1                | 1.0                      |
      | Decimal     | 1.5              | Decimal("1.5")           |
      | State       | "open"           | State.open               |
      | list[int]   | [1, "2"]         | [1, 2]                   |
      | list[State] | ["open", "paid"] | [State.open, State.paid] |

  Scenario Outline: a JSON value that is not a value of the annotation is refused
    When I convert the JSON value <json> to <type>
    Then the refusal is "invalid value for thing: <message>"

    Examples:
      | type      | json  | message             |
      | bool      | 1     | expected a boolean  |
      | int       | true  | expected an integer |
      | int       | 1.5   | expected an integer |
      | str       | 1     | expected a string   |
      | list[int] | "x"   | expected a list     |

  Scenario: a type of your own is converted by the conversion declared for it
    Given a conversion of Temperature from a number
    When I convert the token "21.5" to Temperature
    Then the value is Temperature(21.5)
    When I convert the JSON value 21.5 to Temperature
    Then the value is Temperature(21.5)

  Scenario Outline: an agent is told what a command takes
    When I ask what <type> looks like to an agent
    Then the schema is <schema>

    Examples:
      | type      | schema                                                |
      | str       | {"type": "string"}                                    |
      | int       | {"type": "integer"}                                   |
      | float     | {"type": "number"}                                    |
      | bool      | {"type": "boolean"}                                   |
      | Decimal   | {"type": "number"}                                    |
      | State     | {"enum": ["draft", "open", "paid"], "type": "string"} |
      | list[int] | {"type": "array", "items": {"type": "integer"}}       |

  Scenario Outline: a value that is nearly one of the choices says which one
    When I convert the token "<token>" to <type>
    Then the refusal is "invalid value for --thing: <message>"

    Examples:
      | type  | token  | message                                                     |
      | State | opne   | 'opne' is not one of ['draft', 'open', 'paid']; did you mean 'open'? |
      | State | paidx  | 'paidx' is not one of ['draft', 'open', 'paid']; did you mean 'paid'? |

  Scenario: a value that is nowhere near a choice gets no suggestion
    When I convert the token "zzz" to State
    Then the refusal is "invalid value for --thing: 'zzz' is not one of ['draft', 'open', 'paid']"
