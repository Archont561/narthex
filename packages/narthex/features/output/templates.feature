Feature: The text view of a shape, through a renderer function
  A renderer function returns custom text or asks the app context to render a
  Jinja2 template with the value and output. Everything the engine prints is
  still what the function returned: JSON never calls it.

  Scenario: a renderer function uses a template for a record
    Given the app "demo" with a renderer function that writes an invoice
    When I run "show"
    Then the exit code is 0
    And the output is:
      """
      +-------------------+
      | Invoice (a-1: 12) |
      |-------------------|
      | item     |    qty |
      |----------+--------|
      | x        |      1 |
      | y        |      2 |
      +-------------------+
      """

  Scenario: the caption of a table is one row across it, above the header
    Given the app "demo" with a renderer function that writes an invoice
    When I run "show"
    Then the output says "| Invoice (a-1: 12) |"
    And the output says "|-------------------|"
    And the output does not contain "| Invoice (a-1: 12) |     |"

  Scenario: a renderer function renders every item through a template
    Given the app "demo" with a renderer function that writes an invoice
    When I run "many"
    Then the exit code is 0
    And the output says "a-1: 12"
    And the output says "b-2: 3"

  Scenario: under --json the value is encoded, not rendered
    Given the app "demo" with a renderer function that writes an invoice
    When I run "--json show"
    Then the exit code is 0
    And the output is:
      """
      {"name":"a-1","total":12,"lines":[["x",1],["y",2]]}
      """

  Scenario: a renderer function naming a missing template reports it
    Given the app "demo" with a renderer function that names a missing template
    When I run "--no-color show" on a wide terminal
    Then the exit code is 1
    And the error says "the renderer template 'missing.txt.j2' was not found"
    And the error says "put it in a directory of App(..., templates=...)"

  Scenario: two renderer functions for one shape are a startup error
    Given the app "demo" with two renderer functions for one shape
    When I run "show"
    Then the exit code is 1
    And the error says "startup failed"
    And the error says "two renderers for"

  Scenario: a group renderer function can render a template
    Given the app "demo" with a group renderer function that writes an invoice
    When I run "tools one"
    Then the exit code is 0
    And the output says "g-1: 7"
    And the output says "Invoice"

  Scenario: a renderer function can use output blocks in a template
    Given the app "demo" with a renderer function that asks a template for every block
    When I run "blocks" on a small terminal
    Then the exit code is 0
    And the output is:
      """
      Blocks -------------
      one two
             centre

       * a
      x = 1
      a: 1
      """
