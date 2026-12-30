//! Rich-layout output: the box table and the tree of ``output/rich.py``
//! (task-74), drawn as the reference draws them.
//!
//! The reference delegates this drawing to Rich, so the bytes are Rich's:
//! a boxed grid whose columns are as wide as their widest cell, one space of
//! padding on either side of every cell, the header ruled off from the body,
//! numeric columns on the right; a tree whose hidden root is not drawn and
//! whose levels carry ``├──``, ``└──`` and ``│``. Both depend on *display*
//! width, not characters, so a wide character takes two cells here the way
//! it does in Rich (``format::display_width`` is that table).
//!
//! What is not here is Rich's styling: with colour off (which is what the
//! engine writes without a terminal) the bold header and the dimmed guide
//! are the same bytes as the plain ones, and a style nothing reads would be
//! a lie in the output. The caption row of a table (the reference's
//! ``_captioned``, a row spliced above the header) has no caller in the
//! engine and is not drawn, and a table wider than the terminal is drawn at
//! its natural width rather than folded: Rich would wrap its cells, and no
//! table the engine draws is that wide.

use super::format::display_width;
use super::value::Cell;

/// One box's characters: Rich's ``Box`` cut down to what a table draws.
struct Edges {
    top_left: &'static str,
    top: &'static str,
    top_divider: &'static str,
    top_right: &'static str,
    head_left: &'static str,
    head: &'static str,
    head_cross: &'static str,
    head_right: &'static str,
    row_left: &'static str,
    row_divider: &'static str,
    row_right: &'static str,
    bottom_left: &'static str,
    bottom: &'static str,
    bottom_divider: &'static str,
    bottom_right: &'static str,
}

/// ``box.SQUARE``: the box a terminal that writes Unicode gets.
const SQUARE: Edges = Edges {
    top_left: "┌",
    top: "─",
    top_divider: "┬",
    top_right: "┐",
    head_left: "├",
    head: "─",
    head_cross: "┼",
    head_right: "┤",
    row_left: "│",
    row_divider: "│",
    row_right: "│",
    bottom_left: "└",
    bottom: "─",
    bottom_divider: "┴",
    bottom_right: "┘",
};

/// ``box.ASCII``: the same table for a terminal that may not.
const ASCII: Edges = Edges {
    top_left: "+",
    top: "-",
    top_divider: "-",
    top_right: "+",
    head_left: "|",
    head: "-",
    head_cross: "+",
    head_right: "|",
    row_left: "|",
    row_divider: "|",
    row_right: "|",
    bottom_left: "+",
    bottom: "-",
    bottom_divider: "-",
    bottom_right: "+",
};

/// The rich renderer at one width: the terminal's, and whether it may be
/// written to with box-drawing characters.
#[derive(Debug, Clone, Copy)]
pub struct Rich {
    /// The terminal's width, for the drawing that folds (which the table
    /// here does not -- see the module note).
    pub width: usize,
    /// Whether the terminal may be written to with box-drawing characters:
    /// ``box.SQUARE`` for it, ``box.ASCII`` for one that may not.
    pub unicode: bool,
}

impl Rich {
    /// One value as the rich view: nothing for ``None``, a record a grid of
    /// ``name: value``, a sequence a table or its lines, a scalar as it is
    /// (the reference's ``view``).
    pub fn view(&self, value: &Cell) -> String {
        if matches!(value, Cell::Null) {
            return String::new();
        }
        if let Some(text) = value.scalar() {
            return text;
        }
        match value {
            Cell::Record(entries) => self.fields(entries),
            Cell::List(items) => self.sequence(items),
            other => other.inline(),
        }
    }

    /// One record as a grid of ``name: value``, the names in one column and
    /// the values in the next, one space between them (the reference's
    /// ``_record``, a padded Rich grid).
    pub fn fields(&self, entries: &[(String, Cell)]) -> String {
        let mut width = 0;
        for (name, _) in entries {
            width = width.max(display_width(name) + 1);
        }
        let mut lines: Vec<String> = Vec::with_capacity(entries.len());
        for (name, item) in entries {
            let label = format!("{name}:");
            let pad = width - display_width(&label);
            lines.push(format!("{label}{} {}", " ".repeat(pad), self.fixed(item)));
        }
        lines.join("\n")
    }

    /// A sequence as the reference draws one: records a table with a header,
    /// scalars a line each, sequences a table without one.
    fn sequence(&self, items: &[Cell]) -> String {
        if items.is_empty() {
            return String::new();
        }
        if items.iter().all(Cell::is_record) {
            let records: Vec<_> = items.iter().filter_map(Cell::as_record).collect();
            // Every key any record has, in the order they first name them.
            let mut names: Vec<String> = Vec::new();
            for fields in &records {
                for (name, _) in fields.iter() {
                    if !names.iter().any(|seen| seen == name) {
                        names.push(name.clone());
                    }
                }
            }
            let mut rows: Vec<Vec<Cell>> = Vec::with_capacity(records.len());
            for fields in &records {
                let mut line: Vec<Cell> = Vec::with_capacity(names.len());
                for name in &names {
                    let found = fields.iter().find(|(key, _)| key == name);
                    let item = found.map(|(_, item)| item.clone());
                    line.push(item.unwrap_or(Cell::Null));
                }
                rows.push(line);
            }
            let columns: Vec<&str> = names.iter().map(String::as_str).collect();
            return self.table(&columns, &rows, None);
        }
        if items.iter().all(|item| item.scalar().is_some()) {
            let lines: Vec<String> = items.iter().map(Cell::inline).collect();
            return lines.join("\n");
        }
        if items.iter().all(|item| matches!(item, Cell::List(_))) {
            let mut rows: Vec<Vec<Cell>> = Vec::new();
            for item in items {
                let line = match item {
                    Cell::List(cells) => cells.clone(),
                    other => vec![other.clone()],
                };
                rows.push(line);
            }
            return self.table(&[], &rows, None);
        }
        let mut lines: Vec<String> = Vec::new();
        for item in items {
            lines.push(self.view(item));
        }
        lines.join("\n")
    }

    /// A cell of the record grid: its value inline, a nested one as itself.
    fn fixed(&self, item: &Cell) -> String {
        match item {
            Cell::Record(entries) => self.fields(entries),
            Cell::List(items) => self.sequence(items),
            other => other.inline(),
        }
    }

    /// A boxed table: its columns, its rows and an optional title above the
    /// box (the reference's ``_grid``, a Rich table of ``box.SQUARE`` with
    /// one space of padding a side, the header in bold and numeric columns
    /// on the right).
    pub fn table(&self, columns: &[&str], rows: &[Vec<Cell>], title: Option<&str>) -> String {
        let edges = if self.unicode { &SQUARE } else { &ASCII };
        let mut count = columns.len();
        for row in rows {
            count = count.max(row.len());
        }
        if count == 0 {
            return String::new();
        }
        let mut cells: Vec<Vec<String>> = Vec::with_capacity(rows.len());
        for row in rows {
            let mut line: Vec<String> = Vec::with_capacity(count);
            for index in 0..count {
                let text = match row.get(index) {
                    Some(item) => item.inline(),
                    None => String::new(),
                };
                line.push(text);
            }
            cells.push(line);
        }
        // A column is numeric when every cell of it is: what Rich justifies
        // to the right, off the text rather than the JSON type.
        let mut numeric: Vec<bool> = Vec::with_capacity(count);
        for index in 0..count {
            let all = cells.iter().all(|row| number(&row[index]));
            numeric.push(!cells.is_empty() && all);
        }
        let mut widths: Vec<usize> = Vec::with_capacity(count);
        for index in 0..count {
            let mut widest = columns.get(index).map_or(0, |name| display_width(name));
            for row in &cells {
                widest = widest.max(display_width(&row[index]));
            }
            widths.push(widest + 2);
        }
        let span = widths.iter().sum::<usize>() + count.saturating_sub(1) + 2;
        let mut lines: Vec<String> = Vec::new();
        if let Some(title) = title {
            // Rich writes the title on a line of the box's own width, the
            // rest of it spaces (`title_justify="left"`).
            let pad = span.saturating_sub(display_width(title));
            lines.push(format!("{title}{}", " ".repeat(pad)));
        }
        lines.push(rule(
            edges.top_left,
            edges.top,
            edges.top_divider,
            edges.top_right,
            &widths,
        ));
        if !columns.is_empty() {
            let mut header: Vec<String> = Vec::with_capacity(count);
            for index in 0..count {
                let name = columns.get(index).copied().unwrap_or_default();
                header.push(self.cell(name, widths[index], numeric[index]));
            }
            lines.push(body(edges, &header));
            lines.push(rule(
                edges.head_left,
                edges.head,
                edges.head_cross,
                edges.head_right,
                &widths,
            ));
        }
        for line in &cells {
            let mut drawn: Vec<String> = Vec::with_capacity(count);
            for index in 0..count {
                drawn.push(self.cell(&line[index], widths[index], numeric[index]));
            }
            lines.push(body(edges, &drawn));
        }
        lines.push(rule(
            edges.bottom_left,
            edges.bottom,
            edges.bottom_divider,
            edges.bottom_right,
            &widths,
        ));
        lines.join("\n")
    }

    /// One cell, padded to the column's width and aligned by its column's
    /// side: a numeric column on the right, every other on the left.
    fn cell(&self, text: &str, width: usize, numeric: bool) -> String {
        let inner = width.saturating_sub(2);
        let fill = inner.saturating_sub(display_width(text));
        let pad = " ".repeat(fill);
        if numeric {
            format!(" {pad}{text} ")
        } else {
            format!(" {text}{pad} ")
        }
    }

    /// A nested value as a tree: the hidden root draws its children at the
    /// margin, and every level below carries Rich's guides (the reference's
    /// ``tree``).
    pub fn tree(&self, value: &Cell) -> String {
        if let Some(text) = value.scalar() {
            return text;
        }
        let mut lines: Vec<String> = Vec::new();
        for node in &nodes(value) {
            // The hidden root's own children stand at the margin, so only
            // their children carry a guide.
            draw(
                node,
                String::new(),
                None,
                self.unicode,
                self.width,
                &mut lines,
            );
        }
        lines.join("\n")
    }
}

/// One node of a tree: a label, and the children under it when it has any.
enum Node {
    Leaf(String),
    Branch(String, Vec<Node>),
}

/// The nodes one value is drawn as (the reference's ``_branch``): a record's
/// entries labelled, a sequence's items unlabelled, a scalar itself.
fn nodes(value: &Cell) -> Vec<Node> {
    match value {
        Cell::Record(entries) => {
            let mut nodes: Vec<Node> = Vec::with_capacity(entries.len());
            for (name, item) in entries {
                nodes.push(branch(name, item));
            }
            nodes
        }
        Cell::List(items) => {
            let mut nodes: Vec<Node> = Vec::with_capacity(items.len());
            for item in items {
                nodes.push(branch("", item));
            }
            nodes
        }
        other => vec![Node::Leaf(other.inline())],
    }
}

/// One entry of a record or item of a sequence, labelled or not.
fn branch(label: &str, item: &Cell) -> Node {
    if let Some(text) = item.scalar() {
        return Node::Leaf(join(label, &text));
    }
    match item {
        Cell::Record(entries) => {
            let children = entries
                .iter()
                .map(|(name, child)| branch(name, child))
                .collect();
            Node::Branch(titled(label), children)
        }
        Cell::List(items) => Node::Branch(
            titled(label),
            items.iter().map(|child| branch("", child)).collect(),
        ),
        other => Node::Leaf(join(label, &other.inline())),
    }
}

/// ``label: text``, or the text alone when there is no label.
fn join(label: &str, text: &str) -> String {
    if label.is_empty() {
        text.to_string()
    } else {
        format!("{label}: {text}")
    }
}

/// ``label:``, or nothing when the node has no label.
fn titled(label: &str) -> String {
    if label.is_empty() {
        String::new()
    } else {
        format!("{label}:")
    }
}

/// One node and its children as lines: `prefix` is what stands before this
/// node's own guide, `edge` the guide itself — absent for a child of the
/// hidden root, which Rich draws at the margin.
fn draw(
    node: &Node,
    prefix: String,
    edge: Option<&str>,
    unicode: bool,
    width: usize,
    out: &mut Vec<String>,
) {
    let head = match edge {
        Some(edge) => format!("{prefix}{edge}"),
        None => prefix.clone(),
    };
    let (last_edge, other_edge, vertical) = if unicode {
        ("└── ", "├── ", "│   ")
    } else {
        ("`-- ", "+-- ", "|   ")
    };
    // What this node's own children and continuation lines stand after: the
    // margin for the hidden root's, otherwise the guide continued or blanked.
    let under = match edge {
        Some(edge) if edge == last_edge => format!("{prefix}    "),
        Some(_) => format!("{prefix}{vertical}"),
        None => prefix,
    };
    let label = match node {
        Node::Leaf(label) | Node::Branch(label, _) => label,
    };
    let children: &[Node] = match node {
        Node::Leaf(_) => &[],
        Node::Branch(_, children) => children,
    };
    let available = width.saturating_sub(display_width(&head)).max(1);
    for (index, line) in crate::help::wrap_line(label, available).iter().enumerate() {
        let line_head = if index == 0 { &head } else { &under };
        out.push(format!("{line_head}{}", line.trim_end()));
    }
    for (index, child) in children.iter().enumerate() {
        let last = index + 1 == children.len();
        let edge = if last { last_edge } else { other_edge };
        draw(child, under.clone(), Some(edge), unicode, width, out);
    }
}

/// A horizontal rule between two edges, a divider between every column.
fn rule(left: &str, fill: &str, divider: &str, right: &str, widths: &[usize]) -> String {
    let parts: Vec<String> = widths.iter().map(|width| fill.repeat(*width)).collect();
    format!("{left}{}{right}", parts.join(divider))
}

/// One line of the table's body: every cell between the box's edges, a
/// divider between neighbours.
fn body(edges: &Edges, cells: &[String]) -> String {
    let left = edges.row_left;
    format!("{left}{}{}", cells.join(edges.row_divider), edges.row_right)
}

/// True when the cell's text is a number, which Rich justifies to the right:
/// what `float(text)` accepts, which is what the reference asks.
fn number(text: &str) -> bool {
    text.trim().parse::<f64>().is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The renderer under test: an 80-column terminal that writes Unicode.
    fn drawn() -> Rich {
        Rich {
            width: 80,
            unicode: true,
        }
    }

    /// One string cell, spelled the way a record's value arrives.
    fn text(value: &str) -> Cell {
        Cell::Str(value.to_string())
    }

    /// A record of the pairs given, in the order they are written.
    fn record(entries: Vec<(&str, Cell)>) -> Cell {
        let mut pairs: Vec<(String, Cell)> = Vec::with_capacity(entries.len());
        for (name, item) in entries {
            pairs.push((name.to_string(), item));
        }
        Cell::Record(pairs)
    }

    /// The two records of `--table report`: a name, a count and an amount.
    fn list_of_records() -> Cell {
        let ada = record(vec![
            ("customer", text("Ada Lovelace")),
            ("count", Cell::Int(1)),
            ("amount", Cell::Float(1200.0)),
        ]);
        let grace = record(vec![
            ("customer", text("Grace Hopper")),
            ("count", Cell::Int(1)),
            ("amount", Cell::Float(300.5)),
        ]);
        Cell::List(vec![ada, grace])
    }

    #[test]
    fn a_box_table_is_drawn_the_way_rich_draws_it() {
        let want = [
            "┌──────────────┬───────┬────────┐",
            "│ customer     │ count │ amount │",
            "├──────────────┼───────┼────────┤",
            "│ Ada Lovelace │     1 │ 1200.0 │",
            "│ Grace Hopper │     1 │  300.5 │",
            "└──────────────┴───────┴────────┘",
        ]
        .join("\n");
        assert_eq!(drawn().view(&list_of_records()), want);
    }

    #[test]
    fn a_title_spans_the_box() {
        let rows = vec![vec![text("Ada Lovelace"), Cell::Int(1)]];
        let frame = drawn().table(&["customer", "count"], &rows, Some("T"));
        // The box is 24 wide: 14, the divider, 7, and the two outer edges,
        // so the title spans the rest of it.
        let want = [
            format!("T{}", " ".repeat(23)),
            "┌──────────────┬───────┐".to_string(),
            "│ customer     │ count │".to_string(),
            "├──────────────┼───────┤".to_string(),
            "│ Ada Lovelace │     1 │".to_string(),
            "└──────────────┴───────┘".to_string(),
        ]
        .join("\n");
        assert_eq!(frame, want);
    }

    #[test]
    fn a_terminal_without_unicode_gets_ascii() {
        let ascii = Rich {
            width: 80,
            unicode: false,
        };
        let rows = vec![vec![Cell::Int(1), Cell::Int(22)]];
        let frame = ascii.table(&["a", "bb"], &rows, None);
        let want = [
            "+--------+",
            "| a | bb |",
            "|---+----|",
            "| 1 | 22 |",
            "+--------+",
        ]
        .join("\n");
        assert_eq!(frame, want);
    }

    #[test]
    fn a_record_is_a_two_column_grid() {
        let value = record(vec![("a", Cell::Int(1)), ("bb", text("x y"))]);
        assert_eq!(drawn().view(&value), "a:  1\nbb: x y");
    }

    #[test]
    fn a_failure_is_a_tree_under_the_apps_name() {
        let error = text("there is no invoice 99");
        let hint = text("run `invoice list`");
        let failure = record(vec![("error", error), ("hint", hint)]);
        let value = record(vec![("invoice", failure)]);
        let want = [
            "invoice:",
            "├── error: there is no invoice 99",
            "└── hint: run `invoice list`",
        ]
        .join("\n");
        assert_eq!(drawn().tree(&value), want);
    }

    #[test]
    fn a_terminal_without_unicode_gets_ascii_tree_guides() {
        let ascii = Rich {
            width: 80,
            unicode: false,
        };
        let failure = record(vec![("error", text("bad")), ("hint", text("try again"))]);
        let value = record(vec![("demo", failure)]);
        let want = ["demo:", "+-- error: bad", "`-- hint: try again"].join("\n");
        assert_eq!(ascii.tree(&value), want);
    }

    #[test]
    fn long_tree_labels_wrap_with_their_guide() {
        let ascii = Rich {
            width: 80,
            unicode: false,
        };
        let failure = record(vec![
            (
                "error",
                text("invalid value for <token>: invalid literal for int() with base 10: 'eighty'"),
            ),
            ("hint", text("try again")),
        ]);
        let value = record(vec![("demo", failure)]);
        let want = [
            "demo:",
            "+-- error: invalid value for <token>: invalid literal for int() with base 10:",
            "|   'eighty'",
            "`-- hint: try again",
        ]
        .join("\n");
        assert_eq!(ascii.tree(&value), want);
    }

    #[test]
    fn a_nested_branch_keeps_its_guide() {
        let c = record(vec![("c", Cell::Int(1))]);
        let b = record(vec![("b", c), ("d", Cell::Int(2))]);
        let value = record(vec![("a", b)]);
        let want = ["a:", "├── b:", "│   └── c: 1", "└── d: 2"].join("\n");
        assert_eq!(drawn().tree(&value), want);
    }

    #[test]
    fn a_top_level_leaf_stands_at_the_margin() {
        // The hidden root's children carry no guide, so a second entry of the
        // report's own record starts at the margin, under the first's tree.
        let c = record(vec![("c", Cell::Int(1))]);
        let b = record(vec![("b", c)]);
        let value = record(vec![("a", b), ("d", Cell::Int(2))]);
        let want = ["a:", "└── b:", "    └── c: 1", "d: 2"].join("\n");
        assert_eq!(drawn().tree(&value), want);
    }

    #[test]
    fn a_deep_branch_keeps_its_ancestors_guide() {
        let y = record(vec![("y", Cell::Int(1))]);
        let x = record(vec![("x", y)]);
        let inner = record(vec![("inner", x), ("z", Cell::Int(2))]);
        let value = record(vec![("outer", inner)]);
        let want = [
            "outer:",
            "├── inner:",
            "│   └── x:",
            "│       └── y: 1",
            "└── z: 2",
        ]
        .join("\n");
        assert_eq!(drawn().tree(&value), want);
    }
}
