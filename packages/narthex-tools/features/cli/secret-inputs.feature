Feature: A secret that can only be typed
  The framework masks a secret everywhere it writes. It cannot unsay what the
  shell recorded, though: a secret whose only source is the command line is in
  the shell history and in ps. An input with env= can come from the environment,
  and one with a prompt from a terminal that does not echo. narthex check asks
  for one of those, as advice rather than a refusal.

  Scenario: a secret that can only be typed is reported by the linter
    Given an app whose secret input has no env= and no prompt
    Then the linter reports "is a secret with no env= and no prompt"

  Scenario: a secret that names a variable is not reported
    Given an app whose secret input names an environment variable
    Then the linter reports nothing about it
