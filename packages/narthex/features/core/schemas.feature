Feature: The shapes a command returns
  A manifest is read by processes that never imported the app: a client generator, a
  language server, a consumer of a checked-in `narthex.json`. For those, the name of a
  returned class is not enough -- they need to import it, and they need its fields. So a
  return says where its model lives, and the document says what the model is.

  Scenario: a return names the module its model lives in
    Given an app whose command returns an invoice
    When I ask the app for its IR
    Then the command "show" returns "Order" from "tests.core.test_schemas"

  Scenario: the document describes the model it names
    Given an app whose command returns an invoice
    When I ask the app for its IR
    Then the definition of "Order" is a "dataclass" whose required fields are "number, sku, colour, shipping"

  Scenario: a command that returns a string needs nothing imported
    Given an app whose command returns a string
    When I ask the app for its IR
    Then the command "greet" returns "str" from nothing
    And the document has no definitions

  Scenario: a type the document cannot describe is said so, not left out quietly
    Given an app whose command returns a model the document cannot describe
    When I ask the app for its IR with "strict"
    Then the problems say "is neither a dataclass" at "plain"
