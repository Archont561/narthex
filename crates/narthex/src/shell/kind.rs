//! The shells completion is written for (task-94): what each one is called,
//! what its script is called, and where that script is loaded from.
//!
//! The reference is `narthex/shell/kinds.py`, whose `ShellKind` answers the
//! same questions so that a command only has to name a shell. Everything that
//! differs between bash, zsh, fish and PowerShell is a method here, and the
//! decisions are the reference's: `$SHELL` names the shell to install for,
//! `PSModulePath` stands in for it on a PowerShell without one, and a shell
//! that has no programmable completion is refused with the reason.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use super::script;

/// The shells narthex writes completion scripts for.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    /// `bash`, whose completions live in `bash-completion`'s directory.
    Bash,
    /// `zsh`, whose completions are functions in an `fpath` directory.
    Zsh,
    /// `fish`, whose completions are files under its config directory.
    Fish,
    /// `powershell`, whose completions are a module on `PSModulePath`.
    PowerShell,
}

impl Kind {
    /// Every shell, in the order the reference enumerates them.
    pub const ALL: [Kind; 4] = [Kind::Bash, Kind::Zsh, Kind::Fish, Kind::PowerShell];

    /// Every shell, as it is typed: `bash, zsh, fish, powershell`.
    pub fn names() -> String {
        Kind::ALL
            .iter()
            .map(|kind| kind.name())
            .collect::<Vec<_>>()
            .join(", ")
    }

    /// What this shell is typed as.
    pub fn name(self) -> &'static str {
        match self {
            Kind::Bash => "bash",
            Kind::Zsh => "zsh",
            Kind::Fish => "fish",
            Kind::PowerShell => "powershell",
        }
    }

    /// The shell a token names, with the reference's refusals: `cmd` and
    /// `sh` have no programmable completion, so there is no script to write.
    pub fn parse(raw: &str) -> Result<Kind, String> {
        match raw {
            "bash" => Ok(Kind::Bash),
            "zsh" => Ok(Kind::Zsh),
            "fish" => Ok(Kind::Fish),
            "powershell" => Ok(Kind::PowerShell),
            "cmd" | "cmd.exe" => Err(
                "cmd.exe has no programmable completion, so there is no script to write for it"
                    .to_string(),
            ),
            "sh" | "dash" | "ash" => Err(format!(
                "{raw} has no programmable completion, so there is no script to write for it"
            )),
            other => Err(format!("'{other}' is not one of {}", Kind::names())),
        }
    }

    /// The shell a run is under: what `$SHELL` names, `PSModulePath` on a
    /// PowerShell without one, and a refusal when neither can be read.
    pub fn detect(env: &HashMap<String, String>) -> Result<Kind, String> {
        let variable = env.get("SHELL").filter(|value| !value.is_empty());
        if variable.is_none()
            && env
                .get("PSModulePath")
                .is_some_and(|value| !value.is_empty())
        {
            return Ok(Kind::PowerShell);
        }
        let name = variable
            .map(|value| value.rsplit(['/', '\\']).next().unwrap_or(value))
            .unwrap_or_default();
        Kind::parse(name).map_err(|_| {
            format!(
                "cannot tell which shell to use from SHELL={}",
                variable.map(String::as_str).unwrap_or("(unset)")
            )
        })
    }

    /// What this shell's script is called in a directory of scripts:
    /// `myapp.bash`, `_myapp`, `myapp.fish`, `myapp.ps1`.
    pub fn filename(self, app: &str) -> String {
        match self {
            Kind::Bash => format!("{app}.bash"),
            Kind::Zsh => format!("_{app}"),
            Kind::Fish => format!("{app}.fish"),
            Kind::PowerShell => format!("{app}.ps1"),
        }
    }

    /// Where this shell loads the completion script of `app` from.
    pub fn default_path(self, app: &str, env: &HashMap<String, String>, home: &Path) -> PathBuf {
        match self {
            Kind::Bash => {
                let data = env
                    .get("XDG_DATA_HOME")
                    .filter(|value| !value.is_empty())
                    .map(PathBuf::from)
                    .unwrap_or_else(|| home.join(".local").join("share"));
                data.join("bash-completion").join("completions").join(app)
            }
            Kind::Zsh => home.join(".zfunc").join(format!("_{app}")),
            Kind::Fish => {
                let config = env
                    .get("XDG_CONFIG_HOME")
                    .filter(|value| !value.is_empty())
                    .map(PathBuf::from)
                    .unwrap_or_else(|| home.join(".config"));
                config
                    .join("fish")
                    .join("completions")
                    .join(format!("{app}.fish"))
            }
            Kind::PowerShell => {
                let separator = if cfg!(windows) { ';' } else { ':' };
                let entry = env
                    .get("PSModulePath")
                    .map(|path| {
                        path.split(separator)
                            .find(|entry| !entry.is_empty())
                            .unwrap_or_default()
                            .to_string()
                    })
                    .unwrap_or_default();
                let modules = if entry.is_empty() {
                    if cfg!(windows) {
                        home.join("Documents").join("PowerShell").join("Modules")
                    } else {
                        home.join(".local")
                            .join("share")
                            .join("powershell")
                            .join("Modules")
                    }
                } else {
                    PathBuf::from(entry)
                };
                modules.join(app).join(format!("{app}.psm1"))
            }
        }
    }

    /// What to tell the user once this shell's script is in `target`.
    pub fn next_steps(self, target: &Path) -> Vec<String> {
        let shown = target.display();
        let parent = target
            .parent()
            .map(|parent| parent.display().to_string())
            .unwrap_or_default();
        let stem = target
            .file_stem()
            .map(|stem| stem.to_string_lossy().into_owned())
            .unwrap_or_default();
        match self {
            Kind::Bash => vec![
                format!("bash-completion loads {shown} by itself; start a new shell."),
                format!("Without that package, add this to ~/.bashrc: source {shown}"),
            ],
            Kind::Zsh => vec![
                "Add these lines to ~/.zshrc, then start a new shell:".to_string(),
                format!("fpath=({parent} $fpath)"),
                "autoload -Uz compinit && compinit".to_string(),
            ],
            Kind::Fish => vec![format!("fish loads {shown} by itself; start a new shell.")],
            Kind::PowerShell => vec![
                "Add this line to your $PROFILE, then start a new shell:".to_string(),
                format!("Import-Module {stem}"),
            ],
        }
    }

    /// This shell's completion script for the command `app`.
    pub fn script(self, app: &str) -> String {
        script::script(self.name(), app).unwrap_or_default()
    }
}

/// The README of a directory of completion scripts: every file, and where its
/// shell loads it from. The reference is `shell/readme.md.j2`.
pub fn readme(app: &str, env: &HashMap<String, String>, home: &Path) -> String {
    let mut sections: Vec<String> = Vec::new();
    for kind in Kind::ALL {
        let filename = kind.filename(app);
        let target = kind.default_path(app, env, home).display().to_string();
        let section = if kind == Kind::PowerShell {
            format!(
                "## {}: `{filename}`\n\n`{app} shell install {}` writes it as the module `{target}`. \
                 To use this file instead, add this line to your $PROFILE: `. <dir>/{filename}`",
                kind.name(),
                kind.name()
            )
        } else {
            format!(
                "## {}: `{filename}`\n\nCopy it to `{target}`, or run `{app} shell install {}`.",
                kind.name(),
                kind.name()
            )
        };
        sections.push(section);
    }
    format!(
        "# Shell completion for {app}\n\nGenerated by `{app} shell completions <dir>`. \
         `{app} shell install <shell>` writes one script where that shell loads it from.\n\n{}\n",
        sections.join("\n\n")
    )
}

#[cfg(test)]
mod tests {
    use super::Kind;
    use std::path::Path;

    #[test]
    fn a_shell_that_has_no_completion_is_refused_with_its_reason() {
        assert_eq!(
            Kind::parse("cmd").expect_err("cmd has none"),
            "cmd.exe has no programmable completion, so there is no script to write for it"
        );
        assert_eq!(
            Kind::parse("sh").expect_err("sh has none"),
            "sh has no programmable completion, so there is no script to write for it"
        );
        assert_eq!(
            Kind::parse("tcsh").expect_err("unknown"),
            "'tcsh' is not one of bash, zsh, fish, powershell"
        );
    }

    #[test]
    fn the_shell_is_read_from_the_environment() {
        let mut env = std::collections::HashMap::new();
        env.insert("SHELL".to_string(), "/usr/bin/zsh".to_string());
        assert_eq!(Kind::detect(&env), Ok(Kind::Zsh));
        env.clear();
        env.insert("PSModulePath".to_string(), "/modules".to_string());
        assert_eq!(Kind::detect(&env), Ok(Kind::PowerShell));
        env.clear();
        assert_eq!(
            Kind::detect(&env).expect_err("nothing to detect"),
            "cannot tell which shell to use from SHELL=(unset)"
        );
    }

    #[test]
    fn a_script_is_named_and_placed_the_way_each_shell_reads_it() {
        let env = std::collections::HashMap::new();
        let home = Path::new("/home/ada");
        assert_eq!(Kind::Bash.filename("myapp"), "myapp.bash");
        assert_eq!(
            Kind::Bash
                .default_path("myapp", &env, home)
                .display()
                .to_string(),
            "/home/ada/.local/share/bash-completion/completions/myapp"
        );
        assert_eq!(
            Kind::Zsh
                .default_path("myapp", &env, home)
                .display()
                .to_string(),
            "/home/ada/.zfunc/_myapp"
        );
        assert_eq!(
            Kind::Fish
                .default_path("myapp", &env, home)
                .display()
                .to_string(),
            "/home/ada/.config/fish/completions/myapp.fish"
        );
        assert_eq!(
            Kind::PowerShell
                .default_path("myapp", &env, home)
                .display()
                .to_string(),
            "/home/ada/.local/share/powershell/Modules/myapp/myapp.psm1"
        );
    }
}
