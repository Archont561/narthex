//! Policy: what the run admits before the handler sees anything
//! (task-34, doc-13 §2.3's `policy` stage).
//!
//! The binder owns argv, the environment and the defaults; this stage is
//! what is left of the admission rules: an argument the command does not
//! declare is a usage error, a required input nothing supplies is a
//! question put to the host — and when nobody can be asked, the host
//! answers with the usage error Python's `Interaction` raises
//! (`missing --state`), never a silent default. The loop continues from
//! where the binder stopped, so a prompt and the environment behind it
//! interleave in declaration order exactly as Python's `_complete` does.

use std::collections::HashMap;

use serde_json::{Map, Value};

use crate::argv::{Origin, Source, Supply, humanize, supply_with};
use crate::failures::Failure;
use crate::host::{Cx, Host, PromptKind, Question};
use crate::ir::model::{Descriptor, Input};
use crate::ir::types::{self, TypeExpr};

use super::di::Resolver;

/// Every value the line produced belongs to a parameter the command
/// declares: the engine's unknown-argument check, kept because a parser
/// that grows a way to fill an undeclared name must not grow a way to
/// reach the handler with one.
pub fn known_arguments(desc: &Descriptor, values: &Map<String, Value>) -> Result<(), Failure> {
    for name in values.keys() {
        if !desc.params.iter().any(|param| &param.name == name) {
            return Err(Failure::usage(format!("unknown argument '{name}'")));
        }
    }
    Ok(())
}

/// Finish the inputs the binder stopped at: ask for the parameter it
/// named, then carry the loop on over the rest of the declaration —
/// environment, default, or ask again for a required one.
///
/// `missing` is `None` on a line the binder completed on its own, and
/// there is nothing left to do.
pub async fn complete<H: Host>(
    desc: &Descriptor,
    missing: Option<&str>,
    values: &mut Map<String, Value>,
    origins: &mut Vec<Origin>,
    env: &HashMap<String, String>,
    host: &H,
    cx: &Cx<'_>,
) -> Result<(), Failure> {
    let Some(missing) = missing else {
        return Ok(());
    };
    let start = desc
        .params
        .iter()
        .position(|param| param.name == missing)
        .expect("the binder named a parameter of the command");
    // The prompt stands where the loop stopped: ask for it first.
    ask(&desc.params[start], values, origins, host, cx).await?;
    // The rest of the declaration, in order.
    let mut convert = |path: &[String], param: &Input, raw: &str, what: &str, item: bool| {
        host.convert(path, param, raw, what, item)
    };
    for param in &desc.params[start + 1..] {
        match supply_with(param, values, origins, env, cx.path, &mut convert)? {
            Supply::Done => {}
            Supply::Prompt => ask(param, values, origins, host, cx).await?,
        }
    }
    Ok(())
}

/// Finish a pre-bound invocation. Values supplied by a non-argv caller are
/// already converted; mark them as supplied without converting them a second
/// time, then apply the usual environment/default/prompt precedence to the
/// parameters that are absent.
pub async fn complete_prebound<H: Host>(
    desc: &Descriptor,
    values: &mut Map<String, Value>,
    origins: &mut Vec<Origin>,
    env: &HashMap<String, String>,
    host: &H,
    cx: &Cx<'_>,
) -> Result<(), Failure> {
    let mut convert = |path: &[String], param: &Input, raw: &str, what: &str, item: bool| {
        host.convert(path, param, raw, what, item)
    };
    for param in &desc.params {
        if values.contains_key(&param.name) {
            if !origins.iter().any(|origin| origin.name == param.name) {
                origins.push(Origin {
                    name: param.name.clone(),
                    source: Source::Argv,
                });
            }
            continue;
        }
        match supply_with(param, values, origins, env, cx.path, &mut convert)? {
            Supply::Done => {}
            Supply::Prompt => ask(param, values, origins, host, cx).await?,
        }
    }
    Ok(())
}

/// Complete every input in declaration order with the invocation's resolver.
///
/// The binder has already converted argv and environment values and may have
/// stopped at a required prompt. This routine keeps those settled values,
/// resolves a selected default factory at its own position, and asks for the
/// remaining required inputs. In particular, a factory never runs after a
/// later prompt or dependency: Python's `_complete` resolves it inline.
pub async fn complete_all<H: Host>(
    desc: &Descriptor,
    values: &mut Map<String, Value>,
    origins: &mut Vec<Origin>,
    env: &HashMap<String, String>,
    host: &H,
    cx: &Cx<'_>,
    resolver: &mut Resolver<'_, H>,
) -> Result<(), Failure> {
    let previous = origins.clone();
    let mut completed: Vec<Origin> = Vec::new();
    let mut convert = |path: &[String], param: &Input, raw: &str, what: &str, item: bool| {
        host.convert(path, param, raw, what, item)
    };
    let result: Result<(), Failure> = async {
        for param in &desc.params {
            let existing = previous
                .iter()
                .find(|origin| origin.name == param.name)
                .cloned();
            if let Some(origin) = existing {
                if origin.source == Source::Default {
                    if let Some(function) = host.default_factory(cx.path, param)? {
                        let value = resolver.resolve(&function, false).await?;
                        values.insert(param.name.clone(), value);
                    }
                }
                completed.push(origin);
                continue;
            }

            // A pre-bound caller, or a value the binder parsed after an
            // earlier prompt, is already converted. Only its provenance is
            // missing; do not convert it a second time.
            if values.contains_key(&param.name) {
                completed.push(Origin {
                    name: param.name.clone(),
                    source: Source::Argv,
                });
                continue;
            }

            let factory = host.default_factory(cx.path, param)?;
            match supply_with(param, values, &mut completed, env, cx.path, &mut convert)? {
                Supply::Done => {
                    let is_default = completed
                        .last()
                        .is_some_and(|origin| origin.source == Source::Default);
                    if is_default && let Some(function) = factory {
                        match resolver.resolve(&function, false).await {
                            Ok(value) => {
                                values.insert(param.name.clone(), value);
                            }
                            Err(failure) => {
                                // A factory that fails is not an origin in
                                // Python: its value and provenance are both
                                // absent from the invocation.
                                completed.pop();
                                return Err(failure);
                            }
                        }
                    }
                }
                Supply::Prompt => ask(param, values, &mut completed, host, cx).await?,
            }
        }
        Ok(())
    }
    .await;
    // Keep the successful prefix even when a later body fails; after hooks
    // and failure reporting use the same provenance as the reference.
    *origins = completed;
    result
}

/// One question, one answer in the values: the host applies the field's
/// own conversion and rule (it can ask again; the core cannot), and the
/// provenance says `prompt`, the way Python's `_complete` records it.
async fn ask<H: Host>(
    param: &Input,
    values: &mut Map<String, Value>,
    origins: &mut Vec<Origin>,
    host: &H,
    cx: &Cx<'_>,
) -> Result<(), Failure> {
    let answer = host.ask(question(param), cx).await?;
    values.insert(param.name.clone(), answer);
    origins.push(Origin {
        name: param.name.clone(),
        source: Source::Prompt,
    });
    Ok(())
}

/// The question one required input asks when nothing supplies it: the
/// label the field chose (its `prompt`, its help, else the humanized
/// name), the widget its type implies, and how the input is named in
/// messages — Python's `prompt_spec`, over the IR's own words.
fn question(param: &Input) -> Question {
    let (repeatable, negatable) = shape(param);
    let kind = if param.secret {
        PromptKind::Password
    } else if negatable {
        PromptKind::Confirm
    } else if repeatable && param.choices.is_some() {
        PromptKind::Checkbox
    } else if repeatable {
        PromptKind::Lines
    } else if param.choices.is_some() {
        PromptKind::Select
    } else {
        PromptKind::Text
    };
    let label = param
        .prompt
        .clone()
        .or_else(|| param.help.clone())
        .unwrap_or_else(|| humanize(&param.name));
    Question {
        label,
        kind,
        what: param
            .flag
            .clone()
            .unwrap_or_else(|| format!("<{}>", param.name)),
        choices: param.choices.clone().unwrap_or_default(),
        // Only a required input reaches a prompt, and a required input
        // has no default to fall back on.
        default: None,
        r#type: param.r#type.clone(),
        secret: param.secret,
    }
}

/// What the input's type says about its widget: a sequence takes one
/// entry per line (or a checkbox when it has choices), and a plain or
/// optional `bool` is a confirmation — Python's `is_sequence` and
/// `base` over the type the IR spells.
fn shape(param: &Input) -> (bool, bool) {
    let Ok(expr) = types::parse(&param.r#type) else {
        return (false, false);
    };
    let base = base(&expr);
    let repeatable = match base {
        TypeExpr::Generic { name, .. } => matches!(
            name.as_str(),
            "list"
                | "List"
                | "tuple"
                | "Tuple"
                | "set"
                | "Set"
                | "frozenset"
                | "FrozenSet"
                | "Sequence"
                | "Iterable"
        ),
        _ => false,
    };
    let negatable = matches!(base, TypeExpr::Bool) && !repeatable;
    (repeatable, negatable)
}

/// Strip a single `| None` the way Python's `base` does.
fn base(expr: &TypeExpr) -> &TypeExpr {
    if let TypeExpr::Union(members) = expr
        && members.len() == 2
        && let Some(only) = members
            .iter()
            .find(|member| !matches!(member, TypeExpr::NoneType))
    {
        return only;
    }
    expr
}
