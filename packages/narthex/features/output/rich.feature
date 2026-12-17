Feature: Rich as the output of an app
  With Rich installed, what an app returns is laid out for the terminal: a list of
  records is a table, a record is key and value, and a terminal without Unicode
  gets plain text.

  Scenario: a list of records is a table
    When Rich shows the records:
      | id  | amount | state |
      | a-1 | 12.5   | open  |
      | b-2 | 3      | paid  |
    Then the output is:
      """
      ┌─────┬────────┬───────┐
      │ id  │ amount │ state │
      ├─────┼────────┼───────┤
      │ a-1 │   12.5 │ open  │
      │ b-2 │      3 │ paid  │
      └─────┴────────┴───────┘
      """

  Scenario: a record is key and value
    When Rich shows the record:
      | name | probe |
      | tags | x     |
    Then the output is:
      """
      name: probe
      tags: x
      """

  Scenario: a terminal without Unicode gets ASCII boxes
    Given a terminal without Unicode
    When Rich shows the records:
      | id  | amount |
      | a-1 | 12.5   |
    Then the output is:
      """
      +--------------+
      | id  | amount |
      |-----+--------|
      | a-1 |   12.5 |
      +--------------+
      """
