//! Plain output at a width: the whole of ``output/plain.py`` (task-33).
//!
//! Every method of the output protocol, laid out with nothing but this
//! package: a record one ``name: value`` per line, a uniform list an aligned
//! table, a tree indented two spaces per level, panels and rules in ASCII.
//! Widths are characters, which is what the reference counts with ``len``;
//! the shared width fixture of decision-10 is measured separately and is
//! not what pads a cell here.

use super::value::Cell;

/// The plain renderer at one width -- the terminal's, at least one column.
#[derive(Debug, Clone, Copy)]
pub struct Plain {
    pub width: usize,
}

impl Plain {
    /// One value as the plain view: nothing for ``None``, a record its
    /// fields, a uniform list a table, everything else its lines (the
    /// reference's ``view``).
    pub fn view(&self, value: &Cell) -> String {
        if matches!(value, Cell::Null) {
            return String::new();
        }
        if let Some(text) = value.scalar() {
            return text;
        }
        if let Cell::Record(entries) = value {
            return self.fields(entries);
        }
        let Cell::List(items) = value else {
            return value.inline();
        };
        if items.is_empty() {
            return String::new();
        }
        let records: Vec<&[(String, Cell)]> = items.iter().filter_map(Cell::as_record).collect();
        if records.len() == items.len() {
            let signatures: Vec<Vec<&str>> = records
                .iter()
                .map(|fields| fields.iter().map(|(name, _)| name.as_str()).collect())
                .collect();
            let uniform = signatures
                .iter()
                .skip(1)
                .all(|other| other == &signatures[0]);
            if uniform {
                let names: Vec<&str> = signatures[0].clone();
                let rows: Vec<Vec<Cell>> = records
                    .iter()
                    .map(|fields| {
                        names
                            .iter()
                            .map(|name| {
                                fields
                                    .iter()
                                    .find(|(key, _)| key == name)
                                    .map(|(_, item)| item.clone())
                                    .unwrap_or(Cell::Null)
                            })
                            .collect()
                    })
                    .collect();
                return self.table(&names, &rows, None, None);
            }
        }
        items
            .iter()
            .map(|item| self.view(item))
            .collect::<Vec<_>>()
            .join("\n")
    }

    /// A record one ``name: value`` per line, names padded to the column
    /// their own width opens, two spaces before every value (the
    /// reference's ``_fields``).
    pub fn fields(&self, entries: &[(String, Cell)]) -> String {
        if entries.is_empty() {
            return String::new();
        }
        let width = entries
            .iter()
            .map(|(name, _)| name.chars().count())
            .max()
            .unwrap_or_default();
        entries
            .iter()
            .map(|(name, item)| {
                format!(
                    "{}  {}",
                    pad(name, width - name.chars().count()),
                    item.inline()
                )
            })
            .collect::<Vec<_>>()
            .join("\n")
    }

    /// A table as text: its columns, its rows, a title above it and a
    /// caption below the header (the reference's ``table``). Cells are the
    /// one-line text of every value; a row shorter than the columns is
    /// simply short, and a trailing cell's padding is stripped.
    pub fn table(
        &self,
        columns: &[&str],
        rows: &[Vec<Cell>],
        title: Option<&str>,
        caption: Option<&str>,
    ) -> String {
        let cells: Vec<Vec<String>> = rows
            .iter()
            .map(|row| row.iter().map(Cell::inline).collect())
            .collect();
        let mut widths: Vec<usize> = columns.iter().map(|name| name.chars().count()).collect();
        for row in &cells {
            for (index, value) in row.iter().enumerate() {
                if let Some(width) = widths.get_mut(index) {
                    *width = (*width).max(value.chars().count());
                }
            }
        }
        let mut lines: Vec<String> = Vec::new();
        if let Some(title) = title {
            lines.push(title.to_string());
            lines.push(String::new());
        }
        let header: Vec<String> = columns
            .iter()
            .enumerate()
            .map(|(index, name)| pad(name, widths[index] - name.chars().count()))
            .collect();
        lines.push(header.join("  ").trim_end().to_string());
        lines.push(rule_of(&widths));
        if let Some(caption) = caption {
            lines.push(caption.to_string());
            lines.push(rule_of(&widths));
        }
        for row in &cells {
            let cells: Vec<String> = row
                .iter()
                .enumerate()
                .map(|(index, value)| match widths.get(index) {
                    Some(width) => pad(value, width - value.chars().count()),
                    None => value.clone(),
                })
                .collect();
            lines.push(cells.join("  ").trim_end().to_string());
        }
        lines.join("\n")
    }

    /// A nested mapping or sequence as an indented tree: a record's names
    /// with their values inline, a nested one walked a level deeper, a
    /// list's items inline on their own lines (the reference's ``tree``).
    pub fn tree(&self, value: &Cell) -> String {
        let mut lines: Vec<String> = Vec::new();
        walk(value, 0, &mut lines);
        lines.join("\n")
    }

    /// The help text as it is, ending with a newline (the reference's
    /// ``help``).
    pub fn help(&self, text: &str) -> String {
        if text.ends_with('\n') {
            text.to_string()
        } else {
            format!("{text}\n")
        }
    }

    /// A rule of dashes across the width, with an optional title at its
    /// start (the reference's ``rule``).
    pub fn rule(&self, title: &str) -> String {
        let rule = "-".repeat(self.width);
        if title.is_empty() {
            return rule;
        }
        let cut = self.width.saturating_sub(title.chars().count() + 1);
        format!("{title} {}", truncate(&rule, cut))
    }

    /// The text as it is: emphasis without colour is noise (the
    /// reference's ``style``).
    pub fn style(&self, text: &str) -> String {
        text.to_string()
    }

    /// The text in a box of ASCII, with an optional title on its top edge
    /// (the reference's ``panel``).
    pub fn panel(&self, text: &str, title: Option<&str>) -> String {
        let title = title.unwrap_or("");
        let inner = text
            .split('\n')
            .map(|line| line.chars().count())
            .chain([title.chars().count(), 1])
            .max()
            .unwrap_or(1);
        let top = format!(
            "+-{title}{}+",
            "-".repeat(inner.saturating_sub(title.chars().count()) + 1)
        );
        let body: Vec<String> = text
            .split('\n')
            .map(|line| format!("| {} |", pad(line, inner - line.chars().count())))
            .collect();
        let bottom = format!("+-{}-+", "-".repeat(inner));
        let mut lines = vec![top];
        lines.extend(body);
        lines.push(bottom);
        lines.join("\n")
    }

    /// Texts side by side, as many to a line as the width takes (the
    /// reference's ``columns``).
    pub fn columns(&self, items: &[String]) -> String {
        if items.is_empty() {
            return String::new();
        }
        let width = items
            .iter()
            .map(|item| item.chars().count())
            .max()
            .unwrap_or_default()
            + 2;
        let per_line = (self.width / width).max(1);
        items
            .chunks(per_line)
            .map(|chunk| {
                chunk
                    .iter()
                    .map(|item| pad(item, width - item.chars().count()))
                    .collect::<Vec<_>>()
                    .join("")
                    .trim_end()
                    .to_string()
            })
            .collect::<Vec<_>>()
            .join("\n")
    }

    /// The text with ``size`` blank columns either side of every line and
    /// ``size`` blank lines above and below (the reference's ``padding``).
    pub fn padding(&self, text: &str, size: usize) -> String {
        let blank = " ".repeat(size);
        let body: Vec<String> = text
            .split('\n')
            .map(|line| format!("{blank}{line}"))
            .collect();
        let mut lines: Vec<String> = vec![String::new()];
        lines.extend(vec![String::new(); size.saturating_sub(1)]);
        lines.extend(body);
        lines.extend(vec![String::new(); size.saturating_sub(1)]);
        lines.push(String::new());
        lines.join("\n")
    }

    /// The text aligned in a field of columns, the width's by default: the
    /// right edge, the center (its own padding stripped), or the left as it
    /// stands (the reference's ``align``).
    pub fn align(&self, text: &str, where_: &str, width: Option<usize>) -> String {
        let span = width.unwrap_or(self.width);
        text.split('\n')
            .map(|line| match where_ {
                "right" => {
                    let gap = span.saturating_sub(line.chars().count());
                    format!("{}{line}", " ".repeat(gap))
                }
                "center" => {
                    let gap = span.saturating_sub(line.chars().count());
                    let left = gap - gap / 2;
                    format!("{}{line}{}", " ".repeat(left), " ".repeat(gap - left))
                        .trim_end()
                        .to_string()
                }
                _ => line.to_string(),
            })
            .collect::<Vec<_>>()
            .join("\n")
    }

    /// Markdown as its source: laying it out is what a markup library is
    /// for (the reference's ``markdown``).
    pub fn markdown(&self, text: &str) -> String {
        text.to_string()
    }

    /// Code as it is written; ``line_numbers`` numbers the lines four wide
    /// and two spaces in (the reference's ``syntax``).
    pub fn syntax(&self, code: &str, line_numbers: bool) -> String {
        if !line_numbers {
            return code.to_string();
        }
        code.split('\n')
            .enumerate()
            .map(|(index, line)| format!("{:4}  {line}", index + 1))
            .collect::<Vec<_>>()
            .join("\n")
    }
}

/// The tree's walk: a record's names with their values inline or a walk a
/// level deeper, a list's items inline, a scalar as it stands.
fn walk(value: &Cell, depth: usize, lines: &mut Vec<String>) {
    if let Cell::Record(entries) = value {
        for (name, child) in entries {
            let nested = matches!(child, Cell::Record(_) | Cell::List(_));
            lines.push(format!(
                "{}{name}{}",
                "  ".repeat(depth),
                if nested {
                    String::new()
                } else {
                    format!(": {}", child.inline())
                }
            ));
            if nested {
                walk(child, depth + 1, lines);
            }
        }
        return;
    }
    if let Cell::List(items) = value {
        for child in items {
            lines.push(format!("{}{}", "  ".repeat(depth), child.inline()));
        }
        return;
    }
    lines.push(format!("{}{}", "  ".repeat(depth), value.inline()));
}

/// The rule under a table's header and caption: one ``-`` per column.
fn rule_of(widths: &[usize]) -> String {
    widths
        .iter()
        .map(|width| "-".repeat(*width))
        .collect::<Vec<_>>()
        .join("  ")
}

/// Text right-padded to a width's worth of characters.
fn pad(text: &str, width: usize) -> String {
    let mut out = text.to_string();
    out.push_str(&" ".repeat(width));
    out
}

/// The first ``width`` characters of a rule.
fn truncate(text: &str, width: usize) -> String {
    text.chars().take(width).collect()
}
