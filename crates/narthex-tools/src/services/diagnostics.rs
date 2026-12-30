//! Native diagnostics for Rust application IR and project layout.

use std::path::{Path, PathBuf};

use narthex::ir::model::{Descriptor, Document, Node};
use narthex::serde_json::{Value, json};

use super::ir::{commands, manifest_difference};

/// One stable finding record.
#[derive(Debug, Clone)]
pub(crate) struct Finding {
    pub rule: String,
    pub message: String,
    pub path: Vec<String>,
    pub file: Option<String>,
    pub line: Option<i64>,
}

/// The JSON-ready result of `narthex check`.
#[derive(Debug, Clone)]
pub(crate) struct Report {
    pub app: String,
    pub commands: usize,
    pub params: usize,
    pub findings: Vec<Finding>,
}

impl Report {
    pub fn ok(&self) -> bool {
        self.findings.is_empty()
    }

    pub fn record(&self) -> Value {
        json!({
            "app": self.app,
            "ok": self.ok(),
            "commands": self.commands,
            "params": self.params,
            "findings": self.findings.iter().map(Finding::record).collect::<Vec<_>>(),
        })
    }

    pub fn text(&self) -> String {
        if self.findings.is_empty() {
            return format!(
                "{}: ok, {} command(s), {} input(s)",
                self.app, self.commands, self.params
            );
        }
        let mut lines = vec![format!("{}: {} problem(s)", self.app, self.findings.len())];
        for finding in &self.findings {
            let location = match (&finding.file, finding.line) {
                (Some(file), Some(line)) => format!(" ({file}:{line})"),
                _ => String::new(),
            };
            lines.push(format!(
                "  {}{}: {}",
                finding.path.join(" "),
                location,
                finding.message
            ));
        }
        lines.join("\n")
    }
}

impl Finding {
    fn record(&self) -> Value {
        let location = match (&self.file, self.line) {
            (Some(file), Some(line)) => Value::String(format!("{file}:{line}")),
            _ => Value::Null,
        };
        json!({
            "rule": self.rule,
            "path": self.path,
            "where": if self.path.is_empty() { "(root)".to_string() } else { self.path.join(" ") },
            "location": location,
            "message": self.message,
        })
    }
}

/// Lint a validated document and compare a stored manifest byte for byte.
/// Formatting and key-order drift are findings too: the manifest is a stored
/// contract, not merely a semantic JSON value.
pub(crate) fn check(
    document: &Document,
    stored_manifest: Option<&Path>,
    project_root: &Path,
) -> Report {
    let mut report = Report {
        app: document.node.name.clone(),
        commands: 0,
        params: 0,
        findings: Vec::new(),
    };
    for problem in &document.node.problems {
        report.findings.push(Finding {
            rule: "problem".to_string(),
            message: problem.message.clone(),
            path: if problem.path.is_empty() {
                vec![document.node.name.clone()]
            } else {
                problem.path.clone()
            },
            file: problem.file.clone(),
            line: problem.line,
        });
    }
    if !valid_name(&document.node.name) {
        report.findings.push(Finding {
            rule: "root-name".to_string(),
            message: "is not a valid command name: it must start with a letter or digit and have no spaces".to_string(),
            path: vec![document.node.name.clone()],
            file: None,
            line: None,
        });
    }
    for entry in commands(document) {
        report.commands += 1;
        report.params += entry.descriptor.params.len();
        lint_descriptor(&entry.descriptor, &entry.path, &mut report.findings);
    }
    lint_node_problems(&document.node, &mut report.findings);
    if let Some(stored) = stored_manifest
        && stored.is_file()
        && let Ok(written) = std::fs::read_to_string(stored)
        && let Some(difference) = manifest_difference(&written, document)
    {
        report.findings.push(Finding {
            rule: "manifest-stale".to_string(),
            message: format!("the manifest has gone stale: {difference}"),
            path: vec!["tool".to_string()],
            file: Some(stored.display().to_string()),
            line: None,
        });
    }
    if project_root.join("Cargo.toml").is_file()
        && !project_root.join("src/main.rs").is_file()
        && !project_root.join("src/lib.rs").is_file()
    {
        report.findings.push(Finding {
            rule: "layout-missing".to_string(),
            message: format!(
                "Rust project {} has no src/main.rs or src/lib.rs",
                project_root.display()
            ),
            path: vec![document.node.name.clone()],
            file: Some(project_root.join("Cargo.toml").display().to_string()),
            line: None,
        });
    }
    report
}

fn lint_node_problems(node: &Node, findings: &mut Vec<Finding>) {
    for problem in &node.problems {
        if findings
            .iter()
            .any(|finding| finding.rule == "problem" && finding.message == problem.message)
        {
            continue;
        }
        findings.push(Finding {
            rule: "problem".to_string(),
            message: problem.message.clone(),
            path: if problem.path.is_empty() {
                vec![node.name.clone()]
            } else {
                problem.path.clone()
            },
            file: problem.file.clone(),
            line: problem.line,
        });
    }
    if let Some(full) = &node.full {
        for app in &full.apps {
            lint_node_problems(app, findings);
        }
    }
}

fn lint_descriptor(descriptor: &Descriptor, path: &[String], findings: &mut Vec<Finding>) {
    let file = descriptor.file.clone();
    let line = descriptor.line;
    if descriptor.summary.is_empty() {
        findings.push(Finding {
            rule: "docstring".to_string(),
            message: "has no docstring, so its help shows nothing".to_string(),
            path: path.to_vec(),
            file: file.clone(),
            line,
        });
    }
    for param in &descriptor.params {
        let what = param
            .flag
            .clone()
            .unwrap_or_else(|| format!("<{}>", param.name));
        if !param.required && param.help.is_none() && param.prompt.is_none() {
            findings.push(Finding {
                rule: "input-help".to_string(),
                message: format!(
                    "input {what} has no help text; give it Option(help=...) or Argument(help=...)"
                ),
                path: path.to_vec(),
                file: file.clone(),
                line,
            });
        }
        if param.declared == "Field" {
            let wanted = if param.positional {
                "Argument"
            } else {
                "Option"
            };
            findings.push(Finding {
                rule: "field-in-handler".to_string(),
                message: format!(
                    "input {what} is declared with Field(...), which a settings model uses; a handler declares it with {wanted}(...)"
                ),
                path: path.to_vec(),
                file: file.clone(),
                line,
            });
        }
        if param.secret && param.env.is_none() && param.prompt.is_none() {
            findings.push(Finding {
                rule: "secret-on-the-command-line".to_string(),
                message: format!(
                    "input {what} is a secret with no env= and no prompt: typing it leaves it in ps and the shell history; give it Option(env=\"...\") so it can arrive from the environment"
                ),
                path: path.to_vec(),
                file: file.clone(),
                line,
            });
        }
        if param.required && param.positional && param.r#type == "Any" {
            findings.push(Finding {
                rule: "required-untyped".to_string(),
                message: format!("input {what} is required but untyped: nothing checks its value"),
                path: path.to_vec(),
                file: file.clone(),
                line,
            });
        }
    }
}

fn valid_name(name: &str) -> bool {
    let mut chars = name.chars();
    let Some(first) = chars.next() else {
        return false;
    };
    first.is_alphanumeric() && !name.chars().any(char::is_whitespace)
}

/// Environment facts for `doctor`. Missing optional tools are records, not a
/// failure; the Rust tools themselves always report their own version.
pub(crate) fn doctor(target: Option<&LoadedDoctorTarget>) -> Value {
    let mut records = Vec::new();
    for (name, found, what) in environment_rows() {
        records.push(json!({"check": name, "found": found, "what": what}));
    }
    if let Some(target) = target {
        records.push(json!({
            "check": "target",
            "found": target.document.node.name,
            "what": target.manifest.display().to_string(),
        }));
        records.push(json!({
            "check": "manifest",
            "found": if target.manifest.is_file() { "present" } else { "missing" },
            "what": target.manifest.display().to_string(),
        }));
    }
    Value::Array(records)
}

/// The small target view needed by `doctor`, kept separate from the loader's
/// public-in-crate target type to make the environment service easy to test.
pub(crate) struct LoadedDoctorTarget {
    pub document: Document,
    pub manifest: PathBuf,
}

fn environment_rows() -> Vec<(&'static str, String, String)> {
    vec![
        (
            "rustc",
            tool_version("rustc"),
            "the Rust compiler".to_string(),
        ),
        (
            "cargo",
            tool_version("cargo"),
            "the Rust build tool".to_string(),
        ),
        (
            "narthex",
            env!("CARGO_PKG_VERSION").to_string(),
            "cargo-narthex".to_string(),
        ),
        (
            "narthex-core",
            env!("CARGO_PKG_VERSION").to_string(),
            "the portable Rust core".to_string(),
        ),
    ]
}

fn tool_version(tool: &str) -> String {
    std::process::Command::new(tool)
        .arg("--version")
        .output()
        .ok()
        .filter(|output| output.status.success())
        .and_then(|output| String::from_utf8(output.stdout).ok())
        .and_then(|text| text.lines().next().map(str::to_string))
        .unwrap_or_else(|| format!("missing; install {tool}"))
}

#[cfg(test)]
mod tests {
    use super::*;
    use narthex::{App, Command, Param};

    #[test]
    fn a_document_without_help_is_reported() {
        let document = App::builder("demo")
            .command(Command::new("bare").param(Param::option("x")))
            .build();
        let report = check(document.document(), None, Path::new("."));
        assert!(!report.ok());
        assert!(
            report
                .findings
                .iter()
                .any(|finding| finding.rule == "docstring")
        );
        assert!(
            report
                .findings
                .iter()
                .any(|finding| finding.rule == "input-help")
        );
    }
}
