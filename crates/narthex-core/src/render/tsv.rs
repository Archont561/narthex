//! One value as tab-separated lines: the records view of ``output/tsv.py``
//! (task-33).
//!
//! A record one ``key<TAB>value`` line per field; a list of records a table
//! with its header; a list of lists one line per item -- every leaf cell the
//! same one-line text a table cell writes, with the four characters that
//! would break a line doubled. A scalar is not records: the reference's
//! ``records()`` answers ``None`` for it and the engine falls through to the
//! plain view.

use super::value::Cell;

/// One field as a table cell writes it: no cell for ``None`` (the empty
/// cell Python writes), then the one-line text with the separators doubled.
pub fn field(value: &Cell) -> String {
    if matches!(value, Cell::Null) {
        return String::new();
    }
    escape(&value.inline())
}

/// One row: the fields, tab-separated.
pub fn row(values: &[Cell]) -> String {
    values.iter().map(field).collect::<Vec<_>>().join("\t")
}

/// One value as records with their header, or ``None`` when it is not
/// records at all (a scalar, a mixed list -- what the engine then views
/// plain).
pub fn records(value: &Cell, header: bool, columns: Option<&[String]>) -> Option<String> {
    if value.is_scalar() {
        return None;
    }
    if let Cell::Record(entries) = value {
        let rows: Vec<String> = entries
            .iter()
            .map(|(name, item)| row(&[Cell::Str(name.clone()), item.clone()]))
            .collect();
        return Some(rows.join("\n"));
    }
    let Cell::List(items) = value else {
        return None;
    };
    if items.is_empty() {
        return Some(String::new());
    }
    if items.iter().all(Cell::is_record) {
        let names: Vec<String> = match columns {
            Some(columns) => columns.to_vec(),
            None => items[0]
                .as_record()
                .expect("a record")
                .iter()
                .map(|(name, _)| name.clone())
                .collect(),
        };
        let mut lines: Vec<String> = Vec::new();
        if header {
            lines.push(row(&names
                .iter()
                .map(|name| Cell::Str(name.clone()))
                .collect::<Vec<_>>()));
        }
        for item in items {
            lines.push(row(&names
                .iter()
                .map(|name| item.get(name))
                .collect::<Vec<_>>()));
        }
        return Some(lines.join("\n"));
    }
    if items.iter().all(|item| !matches!(item, Cell::List(_)))
        && items
            .iter()
            .all(|item| item.is_scalar() || !item.inline().is_empty())
    {
        return Some(items.iter().map(field).collect::<Vec<_>>().join("\n"));
    }
    if items.iter().all(|item| matches!(item, Cell::List(_))) {
        let rows: Vec<String> = items
            .iter()
            .map(|item| match item {
                Cell::List(row) => self::row(row),
                _ => unreachable!("checked above"),
            })
            .collect();
        return Some(rows.join("\n"));
    }
    None
}

/// The four characters a cell could hide behind a tab or a line break,
/// doubled so one cell stays one cell.
fn escape(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for character in text.chars() {
        match character {
            '\\' => out.push_str("\\\\"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            _ => out.push(character),
        }
    }
    out
}
