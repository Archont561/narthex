//! The completion scripts in a terminal: TAB inside `<app> shell` (task-94).
//!
//! The reference binds completion through `readline`
//! (`narthex/shell/session.py`): the word being typed is completed from the
//! same command tree the scripts ask `<app> __complete` about, with the
//! description shown beside each candidate. This is the same binding for the
//! line editor the Rust session reads with, and it is a function of the
//! document and the line -- no terminal, no stream -- so a test drives it
//! directly (task-94's sixth criterion).

use narthex_core::ir::model::Node;
use rustyline::completion::{Completer, Pair};
use rustyline::highlight::Highlighter;
use rustyline::hint::Hinter;
use rustyline::validate::Validator;
use rustyline::{Context, Helper};

use super::complete;

/// A line editor that completes from the app's own tree.
pub(super) struct Tree {
    /// The document the session completes from: the same one the command line
    /// binds against.
    page: Node,
}

impl Tree {
    /// A completer for one document.
    pub(super) fn new(page: Node) -> Tree {
        Tree { page }
    }

    /// The candidates for the word that ends at `position` in `line`, with the
    /// index the word starts at -- what `readline`'s completer is handed.
    pub(super) fn found(&self, line: &str, position: usize) -> (usize, Vec<(String, String)>) {
        let position = position.min(line.len());
        let before = &line[..position];
        let start = before
            .char_indices()
            .rev()
            .take_while(|(_, character)| !character.is_whitespace())
            .last()
            .map(|(index, _)| index)
            .unwrap_or(position);
        let mut words = match super::session::words(&line[..start]) {
            Ok(words) => words,
            // A line that will not split completes nothing rather than
            // refusing: the reference splits the same way and falls back to
            // whitespace.
            Err(_) => line[..start]
                .split_whitespace()
                .map(|word| word.to_string())
                .collect(),
        };
        words.push(line[start..position].to_string());
        (start, complete::complete(&self.page, &words).candidates)
    }
}

impl Completer for Tree {
    type Candidate = Pair;

    fn complete(
        &self,
        line: &str,
        position: usize,
        _context: &Context<'_>,
    ) -> rustyline::Result<(usize, Vec<Pair>)> {
        let (start, candidates) = self.found(line, position);
        let pairs = candidates
            .into_iter()
            .map(|(value, description)| Pair {
                display: description,
                replacement: value,
            })
            .collect();
        Ok((start, pairs))
    }
}

impl Helper for Tree {}
impl Highlighter for Tree {}
impl Hinter for Tree {
    type Hint = String;
}
impl Validator for Tree {}

#[cfg(test)]
mod tests {
    use super::Tree;
    use narthex_core::ir::read::document;

    /// One app with two commands, a flag and a choice: what the editor has to
    /// complete over without a terminal.
    const FIXTURE: &str = r#"
    {
      "ir": 1, "kind": "app", "name": "demo", "help": "A demo.", "mcp": null,
      "hooks": [], "renderers": [], "command": null, "apps": [], "problems": [],
      "settings": null,
      "commands": [
        {"kind": "command", "name": "greet", "command": {
          "kind": "command", "name": "greet", "summary": "Say hello.",
          "description": "", "mcp": null, "builtin": false, "context": false,
          "depends": [], "module": "demo", "qualname": "greet", "problems": [],
          "returns": {"kind": "return", "type": "str", "qualnames": []},
          "params": [
            {"kind": "input", "name": "loud", "type": "bool", "positional": false,
             "flag": "--loud", "required": false, "default": false, "choices": null,
             "help": "Shout it.", "prompt": null, "secret": false, "env": null,
             "declared": "Option", "variadic": false}
          ]}},
        {"kind": "command", "name": "shout", "command": {
          "kind": "command", "name": "shout", "summary": "Shout.",
          "description": "", "mcp": null, "builtin": false, "context": false,
          "depends": [], "module": "demo", "qualname": "shout", "problems": [],
          "returns": {"kind": "return", "type": "str", "qualnames": []},
          "params": [
            {"kind": "input", "name": "tone", "type": "str", "positional": true,
             "flag": null, "required": true, "default": null,
             "choices": ["loud", "soft"], "help": null, "prompt": null,
             "secret": false, "env": null, "declared": "Argument", "variadic": false}
          ]}}
      ]
    }
    "#;

    fn tree() -> Tree {
        Tree::new(
            document(narthex_core::serde_json::from_str(FIXTURE).expect("JSON"))
                .expect("a document")
                .node,
        )
    }

    #[test]
    fn tab_completes_the_word_that_is_being_typed() {
        let (start, candidates) = tree().found("gr", 2);
        assert_eq!(start, 0);
        assert_eq!(
            candidates,
            [("greet".to_string(), "Say hello.".to_string())]
        );
    }

    #[test]
    fn a_word_after_a_space_replaces_only_the_word() {
        let (start, candidates) = tree().found("greet --lo", 10);
        assert_eq!(start, 6);
        assert_eq!(
            candidates,
            [("--loud".to_string(), "Shout it.".to_string())]
        );
    }

    #[test]
    fn an_empty_line_offers_every_name() {
        let (start, candidates) = tree().found("", 0);
        assert_eq!(start, 0);
        let offered: Vec<&str> = candidates.iter().map(|(value, _)| value.as_str()).collect();
        assert_eq!(offered, ["greet", "shout"]);
    }

    #[test]
    fn a_command_with_nothing_left_to_take_offers_nothing() {
        let (start, candidates) = tree().found("greet ", 6);
        assert_eq!(start, 6);
        assert_eq!(candidates, Vec::new());
    }

    #[test]
    fn a_quoted_word_before_the_cursor_does_not_shift_the_word_being_typed() {
        // The words before the cursor are split the way the session splits a
        // line, so a quoted argument keeps its spaces and the replacement still
        // starts where the word being typed starts.
        let (start, _) = tree().found("shout 'two words' so", 20);
        assert_eq!(start, 18);
    }
}
