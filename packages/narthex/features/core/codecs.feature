Feature: How a value is written
  A value that a command returns has a text form for the terminal, a JSON form for
  an agent, and a form for a config file. A codec of your own replaces any of them.

  Scenario Outline: the text form of a value
    When I write <value> as text
    Then the text is "<text>"

    Examples:
      | value     | text |
      | None      | null |
      | True      | true |
      | 3         | 3    |
      | 1.5       | 1.5  |
      | "x"       | x    |
      | Mode.dev  | dev  |
      | Level.low | 1    |

  Scenario Outline: the JSON form of a value
    When I write <value> as JSON
    Then the JSON is <json>

    Examples:
      | value                  | json               |
      | None                   | null               |
      | True                   | true               |
      | 3                      | 3                  |
      | 1.5                    | 1.5                |
      | "x"                    | "x"                |
      | Decimal("1.50")        | "1.50"             |
      | Mode.dev               | "dev"              |
      | Level.low              | 1                  |
      | [1, Decimal("2")]      | [1, "2"]           |
      | Money(Decimal("1.50")) | {"amount": "1.50"} |

  Scenario Outline: the form of a value in a config file
    When I write <value> in a config file
    Then the config file has <toml>

    Examples:
      | value           | toml  |
      | True            | true  |
      | 3               | 3     |
      | 1.5             | 1.5   |
      | "x"             | "x"   |
      | Decimal("1.50") | 1.50  |
      | Mode.dev        | "dev" |
      | Level.low       | 1     |

  Scenario: a value JSON has no form for is an error
    When I write float("nan") as JSON
    Then the refusal is "cannot encode nan at $: JSON has no such number"

  Scenario: a value no JSON codec is registered for is refused where it is
    When I write {"a": [b"x"]} as JSON
    Then the refusal is "cannot encode bytes at $.a[0]: no JSON codec is registered for bytes"

  Scenario: a codec of your own writes a type of your own
    Given a text codec and a JSON codec for Money
    When I write Money(Decimal("1.50")) as text
    Then the text is "$1.50"
    When I write Money(Decimal("1.50")) as JSON
    Then the JSON is 1.5
