//! The stage itself (task-31): find the command the line names, parse its
//! tokens, and say where every value came from -- argv, environment or
//! default, in that order (doc-18 §6), with a prompt as what is left for a
//! required input nothing supplies.
//!
//! Order of refusals is Python's engine order: `--version` before anything
//! is walked, help before every mistake on the line (§11.2), then the
//! walk's unknown word, then the parse queue, then the environment's own
//! conversion. The source literal of the stage's provenance is `argv`,
//! `env` or `default` -- the user's choice for this port (decision recorded
//! in task-47's Reconciliation), where Python's `Origin` words the first
//! `token`.

use std::collections::HashMap;

use serde_json::{Map, Value};

use crate::failures::Failure;
use crate::ir::model::{Descriptor, Input, Node};

use super::parsing::{self, Collected, Raw};
use super::token::is_option;
use super::vocab;
use super::walk::{self, Nav};
use super::{Refusal, convert};

/// Where a value came from, in the stage's words.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Source {
    Argv,
    Env,
    Default,
    /// A prompt: the engine asked its host, and the host answered.
    Prompt,
}

impl Source {
    /// The source as the fixtures spell it.
    pub fn as_str(self) -> &'static str {
        match self {
            Source::Argv => "argv",
            Source::Env => "env",
            Source::Default => "default",
            Source::Prompt => "prompt",
        }
    }
}

/// One input's provenance: its name and the source, no value (doc-23).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Origin {
    pub name: String,
    pub source: Source,
}

/// The root flags of one invocation, as `Options` in the Python runtime.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Options {
    pub json: bool,
    pub table: bool,
    pub dry_run: bool,
    pub no_input: bool,
    pub yes: bool,
    pub debug: bool,
    pub no_color: bool,
    pub overrides: Map<String, Value>,
}

/// A line that runs: the command's path, its values, each one's provenance,
/// and the root flags.
#[derive(Debug, Clone, PartialEq)]
pub struct Bound {
    pub path: Vec<String>,
    pub values: Map<String, Value>,
    pub origins: Vec<Origin>,
    pub options: Options,
}

/// What the stage answers for one line.
#[derive(Debug, Clone, PartialEq)]
pub enum Outcome {
    Version,
    Help {
        path: Vec<String>,
        /// True when a help flag asked for it; false when the line named a
        /// group that has no command of its own to run (§11.2) — both are
        /// help, but they answer different questions (`help_asked`).
        asked: bool,
    },
    /// A required parameter nothing supplies: the engine asks its host.
    ///
    /// The partial `bound` is what the loop had assembled when it stopped —
    /// the values and provenances of the parameters before this one, and
    /// the root flags — so the pipeline can ask, record the answer, and
    /// continue the loop from `name` onwards exactly as Python's `_complete`
    /// does, interleaving prompts with the environment in declaration order.
    Prompt {
        name: String,
        bound: Box<Bound>,
    },
    Run(Bound),
}

/// What one parameter needs from the line, the environment or the prompt.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Supply {
    /// The value is in place — argv, environment or default — with its provenance recorded.
    Done,
    /// A required parameter nothing supplies: the engine asks its host.
    Prompt,
}

/// Give one parameter its value under the precedence of doc-18 §6: the
/// line, then a non-empty environment variable, then the declared default
/// — or say that a prompt is what is left. The pipeline continues the
/// loop the binder stopped at with this same function, so both halves of
/// the precedence live in one place.
pub(crate) fn supply(
    param: &Input,
    values: &mut Map<String, Value>,
    origins: &mut Vec<Origin>,
    env: &HashMap<String, String>,
) -> Result<Supply, Refusal> {
    let mut convert = |_path: &[String], param: &Input, raw: &str, what: &str, item: bool| {
        if item {
            convert::for_item(param, raw, what)
        } else {
            convert::for_param(param, raw, what)
        }
    };
    supply_with(param, values, origins, env, &[], &mut convert)
}

/// The same precedence with a host supplied conversion.  Keeping the error
/// type generic lets the pure stage return `Refusal` and the PyO3 pipeline
/// return the host's complete `Failure`.
pub(crate) fn supply_with<E, F>(
    param: &Input,
    values: &mut Map<String, Value>,
    origins: &mut Vec<Origin>,
    env: &HashMap<String, String>,
    path: &[String],
    convert: &mut F,
) -> Result<Supply, E>
where
    F: FnMut(&[String], &Input, &str, &str, bool) -> Result<Value, E>,
{
    if values.contains_key(&param.name) {
        origins.push(Origin {
            name: param.name.clone(),
            source: Source::Argv,
        });
        return Ok(Supply::Done);
    }
    if let Some(variable) = &param.env
        && let Some(text) = env.get(variable)
        && !text.is_empty()
    {
        let value = convert(path, param, text, variable, false)?;
        values.insert(param.name.clone(), value);
        origins.push(Origin {
            name: param.name.clone(),
            source: Source::Env,
        });
        return Ok(Supply::Done);
    }
    if param.required {
        return Ok(Supply::Prompt);
    }
    values.insert(param.name.clone(), param.default.clone());
    origins.push(Origin {
        name: param.name.clone(),
        source: Source::Default,
    });
    Ok(Supply::Done)
}

/// What `tokens` resolved to: the node, the tokens left for its own command,
/// and whether help was asked for.
struct Resolved<'a> {
    node: Nav<'a>,
    tokens: Vec<String>,
    help: bool,
}

/// Find the node `tokens` name and refuse what they do not (Python's
/// `resolve`): help dominates everything the line got wrong, an option that
/// is not a root flag and not the command's ends the walk and is refused by
/// name, and a word that names nothing is refused against the group it
/// stood under.
fn resolve<'a>(root: &'a Node, tokens: &[String]) -> Result<Resolved<'a>, Refusal> {
    let walked = walk::walk(root, tokens);
    let walk::Walk {
        node,
        tokens: handoff,
        help,
        stuck,
    } = walked;
    if let Some(stuck) = stuck {
        // A help flag before `--` is a request, whether the walk found it or
        // the word it could not place came first (§11.2).
        if walk::wants_help(tokens) {
            return Ok(Resolved {
                node,
                tokens: Vec::new(),
                help: true,
            });
        }
        if is_option(&stuck) {
            return Err(Refusal::new(vocab::unknown_option(&stuck)));
        }
        let under = node.under();
        return Err(Refusal::new(vocab::unknown_command(
            node.path(),
            &stuck,
            &under,
        )));
    }
    let asked = help || walk::wants_help(&handoff);
    Ok(Resolved {
        node,
        tokens: if asked { Vec::new() } else { handoff },
        help: asked,
    })
}

/// True for a line whose `--version` stands before the `--` that ends the
/// option region: read before anything is parsed, exact spelling only.
fn version_flag(argv: &[String]) -> bool {
    for token in argv {
        if token == vocab::END_OF_OPTIONS {
            return false;
        }
        if token == vocab::VERSION_FLAG {
            return true;
        }
    }
    false
}

/// One command line against one tree: the outcome the stage fixtures pin.
///
/// `env` is the environment the line may take values from; only non-empty
/// variables count (doc-18 §6).
pub fn bind(
    root: &Node,
    argv: &[String],
    env: &HashMap<String, String>,
) -> Result<Outcome, Refusal> {
    if version_flag(argv) {
        return Ok(Outcome::Version);
    }
    let resolved = resolve(root, argv)?;
    if resolved.help {
        return Ok(Outcome::Help {
            path: resolved.node.path().to_vec(),
            asked: true,
        });
    }
    let Some(desc) = resolved.node.command() else {
        // A group that names no command of its own answers with its help
        // (§11.2): the empty line and `inner` both land here.
        return Ok(Outcome::Help {
            path: resolved.node.path().to_vec(),
            asked: false,
        });
    };
    let collected = parsing::collect(desc, &resolved.tokens)?;

    // Precedence of doc-18 §6, parameter by parameter in declaration order:
    // the line, then a non-empty environment variable, then the declared
    // default -- and a required parameter with neither is a prompt. The
    // line's own conversions ran above, so an argv error and an env error
    // cannot trade places.
    let mut values = convert_all(desc, &collected)?;
    let mut origins: Vec<Origin> = Vec::new();
    for param in &desc.params {
        // The precedence of doc-18 §6, in the one function the pipeline
        // continues with: line, environment, default — or a prompt.
        match supply(param, &mut values, &mut origins, env) {
            Ok(Supply::Done) => {}
            Ok(Supply::Prompt) => {
                // The partial state is what the loop had assembled: the
                // parameters before this one, and the root flags, so the
                // pipeline can ask and carry on from `name` onwards.
                return Ok(Outcome::Prompt {
                    name: param.name.clone(),
                    bound: Box::new(Bound {
                        path: resolved.node.path().to_vec(),
                        values,
                        origins,
                        options: collected.options,
                    }),
                });
            }
            Err(refusal) => return Err(refusal),
        }
    }
    Ok(Outcome::Run(Bound {
        path: resolved.node.path().to_vec(),
        values,
        origins,
        options: collected.options,
    }))
}

/// Host-aware binding for an embedding pipeline.  Parsing and provenance are
/// identical to [`bind`], but conversion failures retain the host's complete
/// `Failure` rather than being flattened to a message.
pub fn bind_with<F>(
    root: &Node,
    argv: &[String],
    env: &HashMap<String, String>,
    mut convert: F,
) -> Result<Outcome, Failure>
where
    F: FnMut(&[String], &Input, &str, &str, bool) -> Result<Value, Failure>,
{
    if version_flag(argv) {
        return Ok(Outcome::Version);
    }
    let resolved = resolve(root, argv).map_err(|refusal| Failure::usage(refusal.message()))?;
    if resolved.help {
        return Ok(Outcome::Help {
            path: resolved.node.path().to_vec(),
            asked: true,
        });
    }
    let Some(desc) = resolved.node.command() else {
        return Ok(Outcome::Help {
            path: resolved.node.path().to_vec(),
            asked: false,
        });
    };
    let collected = parsing::collect(desc, &resolved.tokens)
        .map_err(|refusal| Failure::usage(refusal.message()))?;
    let path = resolved.node.path().to_vec();
    let mut values = convert_all_with(desc, &collected, &path, &mut convert)?;
    let mut origins: Vec<Origin> = Vec::new();
    for param in &desc.params {
        match supply_with(param, &mut values, &mut origins, env, &path, &mut convert)? {
            Supply::Done => {}
            Supply::Prompt => {
                return Ok(Outcome::Prompt {
                    name: param.name.clone(),
                    bound: Box::new(Bound {
                        path,
                        values,
                        origins,
                        options: collected.options,
                    }),
                });
            }
        }
    }
    Ok(Outcome::Run(Bound {
        path,
        values,
        origins,
        options: collected.options,
    }))
}

/// The answer of an inspection: a command with only its explicitly supplied
/// values, or the node that named no command.  Unlike [`bind`], this never
/// reads the environment, applies defaults, or asks for a missing input.
#[derive(Debug, Clone, PartialEq)]
pub enum Inspection {
    Help {
        path: Vec<String>,
        asked: bool,
    },
    Run {
        path: Vec<String>,
        values: Map<String, Value>,
        options: Options,
    },
}

/// Resolve and parse a line for `narthex explain` and other inspection
/// callers.  Conversion still goes through the host, but no value is filled
/// from the environment or a declaration default.
pub fn inspect_with<F>(root: &Node, argv: &[String], mut convert: F) -> Result<Inspection, Failure>
where
    F: FnMut(&[String], &Input, &str, &str, bool) -> Result<Value, Failure>,
{
    let resolved = resolve(root, argv).map_err(|refusal| Failure::usage(refusal.message()))?;
    let path = resolved.node.path().to_vec();
    if resolved.help {
        return Ok(Inspection::Help { path, asked: true });
    }
    let Some(desc) = resolved.node.command() else {
        return Ok(Inspection::Help { path, asked: false });
    };
    let collected = parsing::collect(desc, &resolved.tokens)
        .map_err(|refusal| Failure::usage(refusal.message()))?;
    let values = convert_all_with(desc, &collected, &path, &mut convert)?;
    Ok(Inspection::Run {
        path,
        values,
        options: collected.options,
    })
}

/// The value of every input that was given, in the order the command declares
/// them (Python's `_convert`): conversions run before the environment is
/// looked at, so an argv error and an env error cannot trade places.
fn convert_all(desc: &Descriptor, collected: &Collected) -> Result<Map<String, Value>, Refusal> {
    let mut convert = |_path: &[String], param: &Input, raw: &str, what: &str, item: bool| {
        if item {
            convert::for_item(param, raw, what)
        } else {
            convert::for_param(param, raw, what)
        }
    };
    convert_all_with(desc, collected, &[], &mut convert)
}

/// Convert every explicitly supplied input, with the caller's conversion.
/// The path is the resolved command path, not the individual token's position.
fn convert_all_with<E, F>(
    desc: &Descriptor,
    collected: &Collected,
    path: &[String],
    convert: &mut F,
) -> Result<Map<String, Value>, E>
where
    F: FnMut(&[String], &Input, &str, &str, bool) -> Result<Value, E>,
{
    let mut values: Map<String, Value> = Map::new();
    for param in &desc.params {
        let Some(raw) = collected.raw.get(&param.name) else {
            continue;
        };
        if param.variadic {
            let words: &[String] = match raw {
                Raw::Many(words) => words,
                Raw::One(Some(word)) => std::slice::from_ref(word),
                _ => &[],
            };
            let mut items = Vec::with_capacity(words.len());
            for word in words {
                items.push(convert(path, param, word, &parsing::what(param), true)?);
            }
            values.insert(param.name.clone(), Value::Array(items));
            continue;
        }
        if param.positional {
            let Raw::One(Some(word)) = raw else {
                continue;
            };
            let value = convert(path, param, word, &parsing::what(param), false)?;
            values.insert(param.name.clone(), value);
            continue;
        }
        if parsing::negatable(param) {
            // A switch whose `=`-value was not a boolean is reported now --
            // not when it was written, so it cannot jump the queue (§5).
            let value = match collected.invalid.get(&param.name) {
                Some(Value::String(raw)) => {
                    convert(path, param, raw, &parsing::what(param), false)?
                }
                Some(_) => continue,
                None => match raw {
                    Raw::Flag(Some(truth)) => Value::Bool(*truth),
                    _ => continue,
                },
            };
            values.insert(param.name.clone(), value);
            continue;
        }
        if parsing::repeatable(param) {
            let Raw::Many(words) = raw else {
                continue;
            };
            let mut items = Vec::with_capacity(words.len());
            for word in words {
                items.push(convert(path, param, word, &parsing::what(param), true)?);
            }
            values.insert(param.name.clone(), Value::Array(items));
            continue;
        }
        let Raw::One(Some(word)) = raw else {
            continue;
        };
        let value = convert(path, param, word, &parsing::what(param), false)?;
        values.insert(param.name.clone(), value);
    }
    Ok(values)
}
