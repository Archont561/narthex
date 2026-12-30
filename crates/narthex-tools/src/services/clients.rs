//! Typed clients generated from a native IR document.
//!
//! The manifest is the only input. A client invokes the native executable with
//! `--json`; it never imports the application or starts a Python interpreter.

use std::collections::{BTreeMap, BTreeSet};

use narthex::failures::Failure;
use narthex::ir::model::{Descriptor, Document, Input};
use narthex::serde_json::{Map, Value, json};

use super::ir::{CommandEntry, commands};

/// One generated source file.
pub(crate) struct Generated {
    pub filename: &'static str,
    pub text: String,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Language {
    Python,
    TypeScript,
    Rust,
}

impl Language {
    fn parse(value: &str) -> Option<Self> {
        match value {
            "python" => Some(Self::Python),
            "typescript" => Some(Self::TypeScript),
            "rust" => Some(Self::Rust),
            _ => None,
        }
    }

    fn filename(self) -> &'static str {
        match self {
            Self::Python => "client.py",
            Self::TypeScript => "client.ts",
            Self::Rust => "client.rs",
        }
    }
}

/// Generate a client in one of the three supported target languages.
pub(crate) fn generate(document: &Document, language: &str) -> Result<Generated, Failure> {
    let Some(language) = Language::parse(language) else {
        return Err(
            Failure::conflict(format!("unknown target language '{language}'"))
                .with_hint("choose one of python, rust, typescript"),
        );
    };
    // Shell service declarations describe a Python host crossing. They are
    // intentionally not exposed as runnable methods of a native executable.
    let entries = commands(document)
        .into_iter()
        .filter(|entry| !entry.descriptor.builtin)
        .collect::<Vec<_>>();
    let names = Names::new(document, language);
    let methods = method_names(&entries, language);
    let text = match language {
        Language::Python => python(document, &entries, &names, &methods),
        Language::TypeScript => typescript(document, &entries, &names, &methods),
        Language::Rust => rust(document, &entries, &names, &methods),
    };
    Ok(Generated {
        filename: language.filename(),
        text,
    })
}

fn entry_key(entry: &CommandEntry) -> String {
    entry.path.join("\u{1f}")
}

fn method_names(entries: &[CommandEntry], language: Language) -> BTreeMap<String, String> {
    let reserved: &[&str] = match language {
        Language::Python => &["__init__", "_argv", "call", "acall", "executable", "cwd"],
        Language::TypeScript => &["clientOptions", "constructor"],
        Language::Rust => &["run", "decode", "new", "drop"],
    };
    let mut used = reserved
        .iter()
        .map(|name| (*name).to_string())
        .collect::<BTreeSet<_>>();
    let mut found = BTreeMap::new();
    for entry in entries {
        let words = entry.path.iter().skip(1).cloned().collect::<Vec<_>>();
        let mut base = identifier(&words.join("_"), language, "command");
        if language == Language::Python && base.starts_with("__") && base.ends_with("__") {
            let stripped = base.trim_matches('_');
            base = format!(
                "command_{}",
                if stripped.is_empty() {
                    "root"
                } else {
                    stripped
                }
            );
        }
        let mut name = base.clone();
        let mut suffix = 2;
        while used.contains(&name) || used.contains(&format!("a{name}")) {
            name = format!("{base}_{suffix}");
            suffix += 1;
        }
        used.insert(name.clone());
        used.insert(format!("a{name}"));
        found.insert(entry_key(entry), name);
    }
    found
}

fn app_base_name(name: &str) -> String {
    let mut result = String::new();
    for word in name.split(['-', '_', '.', ' ']) {
        if word.is_empty() {
            continue;
        }
        let mut chars = word.chars();
        if let Some(first) = chars.next() {
            result.extend(first.to_uppercase());
            result.push_str(&chars.as_str().to_lowercase());
        }
    }
    if result.is_empty() {
        "App".to_string()
    } else {
        result
    }
}

/// Stable, collision-free names for models and the generated client class.
struct Names {
    by_qualified: BTreeMap<String, String>,
    client: String,
    error: String,
}

impl Names {
    fn new(document: &Document, language: Language) -> Self {
        let app_base = app_base_name(&document.node.name);
        let python_base = identifier(&app_base, Language::Python, "App");
        let python_client = format!("{python_base}Client");
        let python_error = format!("{python_base}Error");
        let python_reserved = [
            "ArithmeticError",
            "AssertionError",
            "AttributeError",
            "BaseException",
            "BlockingIOError",
            "BrokenPipeError",
            "BufferError",
            "BytesWarning",
            "ChildProcessError",
            "ConnectionError",
            "ConnectionAbortedError",
            "ConnectionRefusedError",
            "ConnectionResetError",
            "DeprecationWarning",
            "EOFError",
            "Ellipsis",
            "EncodingWarning",
            "EnvironmentError",
            "Exception",
            "False",
            "FileExistsError",
            "FileNotFoundError",
            "FloatingPointError",
            "FutureWarning",
            "GeneratorExit",
            "IOError",
            "ImportError",
            "ImportWarning",
            "IndentationError",
            "IndexError",
            "InterruptedError",
            "IsADirectoryError",
            "KeyError",
            "KeyboardInterrupt",
            "LookupError",
            "MemoryError",
            "NameError",
            "None",
            "NotADirectoryError",
            "NotImplemented",
            "NotImplementedError",
            "OSError",
            "OverflowError",
            "PendingDeprecationWarning",
            "PermissionError",
            "ProcessLookupError",
            "RecursionError",
            "ReferenceError",
            "ResourceWarning",
            "RuntimeError",
            "RuntimeWarning",
            "StopAsyncIteration",
            "StopIteration",
            "SyntaxError",
            "SyntaxWarning",
            "SystemError",
            "SystemExit",
            "TabError",
            "TimeoutError",
            "True",
            "TypeError",
            "UnboundLocalError",
            "UnicodeError",
            "UnicodeDecodeError",
            "UnicodeEncodeError",
            "UnicodeTranslateError",
            "UnicodeWarning",
            "UserWarning",
            "ValueError",
            "Warning",
            "ZeroDivisionError",
            "__build_class__",
            "__debug__",
            "__doc__",
            "__import__",
            "__name__",
            "__package__",
            "abs",
            "aiter",
            "all",
            "anext",
            "any",
            "ascii",
            "bin",
            "bool",
            "breakpoint",
            "bytearray",
            "bytes",
            "callable",
            "chr",
            "classmethod",
            "compile",
            "complex",
            "delattr",
            "dict",
            "dir",
            "divmod",
            "enumerate",
            "eval",
            "exec",
            "filter",
            "float",
            "format",
            "frozenset",
            "getattr",
            "globals",
            "hasattr",
            "hash",
            "help",
            "hex",
            "id",
            "input",
            "int",
            "isinstance",
            "issubclass",
            "iter",
            "len",
            "list",
            "locals",
            "map",
            "max",
            "memoryview",
            "min",
            "next",
            "object",
            "oct",
            "open",
            "ord",
            "pow",
            "print",
            "property",
            "range",
            "repr",
            "reversed",
            "round",
            "set",
            "setattr",
            "slice",
            "sorted",
            "staticmethod",
            "str",
            "sum",
            "super",
            "tuple",
            "type",
            "vars",
            "zip",
            "Any",
            "Callable",
            "Literal",
            "Type",
            "TypeVar",
            "cast",
            "T",
            "_NO_OUTPUT",
            "_MODEL_SCHEMAS",
            "_MODEL_TYPES",
            "_MODEL_FIELDS",
            "_matches_schema",
            "_decode_value",
            "asyncio",
            "json",
            "shlex",
            "subprocess",
            "dataclass",
        ];
        let typescript_reserved = [
            "Array",
            "Boolean",
            "Error",
            "Number",
            "Object",
            "Promise",
            "Record",
            "String",
            "Symbol",
            "ClientError",
            "RunOptions",
            "buildArgv",
            "run",
            "execFile",
            "JSON",
        ];
        let rust_reserved = [
            "Client",
            "ClientError",
            "Json",
            "Value",
            "Command",
            "String",
            "Vec",
            "Option",
            "Result",
            "Default",
            "bool",
            "char",
            "str",
            "i8",
            "i16",
            "i32",
            "i64",
            "i128",
            "isize",
            "u8",
            "u16",
            "u32",
            "u64",
            "u128",
            "usize",
            "f32",
            "f64",
        ];
        let reserved: &[&str] = match language {
            Language::Python => &python_reserved,
            Language::TypeScript => &typescript_reserved,
            Language::Rust => &rust_reserved,
        };
        let mut used = reserved
            .iter()
            .map(|name| (*name).to_string())
            .collect::<BTreeSet<_>>();
        if language == Language::Python {
            used.insert(python_client.clone());
            used.insert(python_error.clone());
        }
        let mut by_qualified = BTreeMap::new();
        for (qualified, _) in definitions(document) {
            let base = model_base_name(qualified, language);
            let name = allocate_with_separator(base, &mut used, "");
            by_qualified.insert(qualified.clone(), name);
        }
        let client = match language {
            Language::Python => python_client.clone(),
            Language::TypeScript => {
                let mut model_names = by_qualified.values().cloned().collect::<BTreeSet<_>>();
                allocate(
                    identifier(
                        &format!("{app_base}Client"),
                        Language::TypeScript,
                        "AppClient",
                    ),
                    &mut model_names,
                )
            }
            Language::Rust => "Client".to_string(),
        };
        let error = if language == Language::Python {
            python_error
        } else {
            "ClientError".to_string()
        };
        Self {
            by_qualified,
            client,
            error,
        }
    }

    fn get(&self, qualified: &str) -> Option<&str> {
        self.by_qualified.get(qualified).map(String::as_str)
    }
}

fn definitions(document: &Document) -> Vec<(&String, &Value)> {
    document
        .defs
        .as_ref()
        .map(|defs| defs.iter().collect())
        .unwrap_or_default()
}

fn allocate_with_separator(base: String, used: &mut BTreeSet<String>, separator: &str) -> String {
    let base = if base.is_empty() {
        "value".to_string()
    } else {
        base
    };
    let mut name = base.clone();
    let mut suffix = 2;
    while used.contains(&name) {
        name = format!("{base}{separator}{suffix}");
        suffix += 1;
    }
    used.insert(name.clone());
    name
}

fn allocate(base: String, used: &mut BTreeSet<String>) -> String {
    allocate_with_separator(base, used, "_")
}

fn normalized(name: &str, language: Language) -> String {
    name.chars()
        .map(|character| {
            if character.is_ascii_alphanumeric()
                || character == '_'
                || (language == Language::TypeScript && character == '$')
            {
                character
            } else {
                '_'
            }
        })
        .collect()
}

fn identifier(name: &str, language: Language, fallback: &str) -> String {
    let mut result = normalized(name, language);
    if result.is_empty() || (language == Language::Rust && result == "_") {
        result = fallback.to_string();
    }
    if result
        .chars()
        .next()
        .is_some_and(|first| first.is_ascii_digit())
    {
        result.insert(0, '_');
    }
    let reserved: &[&str] = match language {
        Language::Python => &[
            "False", "None", "True", "and", "as", "assert", "async", "await", "break", "class",
            "continue", "def", "del", "elif", "else", "except", "finally", "for", "from", "global",
            "if", "import", "in", "is", "lambda", "nonlocal", "not", "or", "pass", "raise",
            "return", "try", "while", "with", "yield",
        ],
        Language::TypeScript => &[
            "abstract",
            "any",
            "as",
            "asserts",
            "bigint",
            "boolean",
            "break",
            "case",
            "catch",
            "class",
            "const",
            "constructor",
            "continue",
            "debugger",
            "declare",
            "default",
            "delete",
            "do",
            "else",
            "enum",
            "eval",
            "export",
            "extends",
            "false",
            "finally",
            "for",
            "from",
            "function",
            "get",
            "if",
            "implements",
            "import",
            "in",
            "infer",
            "instanceof",
            "interface",
            "is",
            "keyof",
            "let",
            "module",
            "namespace",
            "never",
            "new",
            "null",
            "number",
            "object",
            "package",
            "arguments",
            "private",
            "protected",
            "public",
            "readonly",
            "require",
            "global",
            "return",
            "set",
            "static",
            "string",
            "super",
            "switch",
            "symbol",
            "this",
            "throw",
            "true",
            "try",
            "type",
            "typeof",
            "undefined",
            "unique",
            "unknown",
            "var",
            "void",
            "while",
            "with",
            "yield",
            "async",
            "await",
            "override",
            "satisfies",
            "using",
        ],
        Language::Rust => &[
            "as", "async", "await", "break", "const", "continue", "crate", "dyn", "else", "enum",
            "extern", "false", "fn", "for", "gen", "if", "impl", "in", "let", "loop", "match",
            "mod", "move", "mut", "pub", "ref", "return", "self", "Self", "static", "struct",
            "super", "trait", "true", "type", "unsafe", "use", "where", "while", "abstract",
            "become", "box", "do", "final", "macro", "override", "priv", "typeof", "unsized",
            "virtual", "yield", "try", "union",
        ],
    };
    if reserved.contains(&result.as_str()) {
        result.push('_');
    }
    result
}

fn model_base_name(qualified: &str, language: Language) -> String {
    let leaf = qualified.rsplit('.').next().unwrap_or(qualified);
    let base = normalized(leaf, language).trim_matches('_').to_string();
    identifier(
        if base.is_empty() { "Model" } else { &base },
        language,
        "Model",
    )
}

fn python_field_name(name: &str) -> String {
    const RESERVED: &[&str] = &[
        "__class__",
        "__delattr__",
        "__dir__",
        "__doc__",
        "__eq__",
        "__format__",
        "__ge__",
        "__getattribute__",
        "__getstate__",
        "__gt__",
        "__hash__",
        "__init__",
        "__init_subclass__",
        "__le__",
        "__lt__",
        "__ne__",
        "__new__",
        "__reduce__",
        "__reduce_ex__",
        "__repr__",
        "__setattr__",
        "__sizeof__",
        "__str__",
        "__subclasshook__",
        "self",
        "__annotations__",
        "__builtins__",
        "__classcell__",
        "__module__",
        "__name__",
        "__qualname__",
        "__dataclass_fields__",
        "__dataclass_params__",
        "__match_args__",
        "__post_init__",
        "__slots__",
        "__weakref__",
    ];
    if RESERVED.contains(&name) {
        return name.trim_matches('_').to_string();
    }
    if name.starts_with("__") && !name.ends_with("__") {
        return format!("field_{}", name.trim_start_matches('_'));
    }
    name.to_string()
}

fn field_names(schema: &Value, language: Language) -> BTreeMap<String, String> {
    let mut used = BTreeSet::new();
    if language == Language::Python {
        used.extend(
            [
                "__class__",
                "__delattr__",
                "__dir__",
                "__doc__",
                "__eq__",
                "__format__",
                "__ge__",
                "__getattribute__",
                "__getstate__",
                "__gt__",
                "__hash__",
                "__init__",
                "__init_subclass__",
                "__le__",
                "__lt__",
                "__ne__",
                "__new__",
                "__reduce__",
                "__reduce_ex__",
                "__repr__",
                "__setattr__",
                "__sizeof__",
                "__str__",
                "__subclasshook__",
                "self",
                "__annotations__",
                "__builtins__",
                "__classcell__",
                "__module__",
                "__name__",
                "__qualname__",
                "__dataclass_fields__",
                "__dataclass_params__",
                "__match_args__",
                "__post_init__",
                "__slots__",
                "__weakref__",
            ]
            .into_iter()
            .map(str::to_string),
        );
    }
    let mut found = BTreeMap::new();
    if let Some(properties) = schema.get("properties").and_then(Value::as_object) {
        for (wire, _) in properties {
            let source = if language == Language::Python {
                python_field_name(wire)
            } else {
                wire.clone()
            };
            let base = identifier(&source, language, "field");
            let local = allocate(base, &mut used);
            found.insert(wire.clone(), local);
        }
    }
    found
}

fn json_string(value: &str) -> String {
    Value::String(value.to_string()).to_string()
}

fn rust_string(value: &str) -> String {
    let mut out = String::from("\"");
    for character in value.chars() {
        match character {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\0' => out.push_str("\\0"),
            c if c <= '\u{1f}' || c == '\u{7f}' => {
                out.push_str(&format!("\\u{{{:x}}}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn python_literal(value: &Value) -> String {
    match value {
        Value::Null => "None".to_string(),
        Value::Bool(value) => if *value { "True" } else { "False" }.to_string(),
        Value::Number(value) => value.to_string(),
        Value::String(value) => json_string(value),
        Value::Array(values) => format!(
            "[{}]",
            values
                .iter()
                .map(python_literal)
                .collect::<Vec<_>>()
                .join(", ")
        ),
        Value::Object(values) => format!(
            "{{{}}}",
            values
                .iter()
                .map(|(key, value)| format!("{}: {}", json_string(key), python_literal(value)))
                .collect::<Vec<_>>()
                .join(", ")
        ),
    }
}

fn open_type(language: Language) -> &'static str {
    match language {
        Language::Python => "Any",
        Language::TypeScript => "unknown",
        Language::Rust => "Value",
    }
}

fn nullable(schema: &Value) -> bool {
    schema.get("type").and_then(Value::as_str) == Some("null")
        || schema
            .get("anyOf")
            .and_then(Value::as_array)
            .is_some_and(|parts| parts.iter().any(nullable))
}

fn schema_type(schema: &Value, language: Language, names: &Names) -> String {
    if let Some(reference) = schema.get("$ref").and_then(Value::as_str) {
        let key = reference.rsplit('/').next().unwrap_or(reference);
        return names
            .get(key)
            .map(str::to_string)
            .unwrap_or_else(|| open_type(language).to_string());
    }
    if let Some(values) = schema.get("enum").and_then(Value::as_array) {
        return match language {
            Language::Python => {
                if values.is_empty() {
                    "Any".to_string()
                } else {
                    format!(
                        "Literal[{}]",
                        values
                            .iter()
                            .map(python_literal)
                            .collect::<Vec<_>>()
                            .join(", ")
                    )
                }
            }
            Language::TypeScript => {
                if values.is_empty() {
                    "never".to_string()
                } else {
                    values
                        .iter()
                        .map(|value| value.to_string())
                        .collect::<Vec<_>>()
                        .join(" | ")
                }
            }
            Language::Rust => {
                if values.iter().all(|value| value.is_string()) {
                    "String".to_string()
                } else if values.iter().all(|value| value.is_boolean()) {
                    "bool".to_string()
                } else if values.iter().all(|value| value.as_i64().is_some()) {
                    "i64".to_string()
                } else if values.iter().all(|value| value.is_number()) {
                    "f64".to_string()
                } else {
                    "Value".to_string()
                }
            }
        };
    }
    if let Some(parts) = schema.get("anyOf").and_then(Value::as_array) {
        let non_null = parts
            .iter()
            .filter(|part| !nullable(part))
            .collect::<Vec<_>>();
        if non_null.len() == 1 && non_null.len() != parts.len() {
            let inner = schema_type(non_null[0], language, names);
            return match language {
                Language::Python => format!("{inner} | None"),
                Language::TypeScript => format!("{inner} | null"),
                Language::Rust => format!("Option<{inner}>"),
            };
        }
        if non_null.len() == 1 {
            return schema_type(non_null[0], language, names);
        }
        return open_type(language).to_string();
    }
    match schema.get("type").and_then(Value::as_str) {
        Some("array") => {
            let inner = schema_type(schema.get("items").unwrap_or(&Value::Null), language, names);
            match language {
                Language::Python => format!("list[{inner}]"),
                Language::TypeScript => format!("{inner}[]"),
                Language::Rust => format!("Vec<{inner}>"),
            }
        }
        Some("object") => {
            if let Some(additional) = schema.get("additionalProperties")
                && additional.is_object()
            {
                let inner = schema_type(additional, language, names);
                return match language {
                    Language::Python => format!("dict[str, {inner}]"),
                    Language::TypeScript => format!("Record<string, {inner}>"),
                    Language::Rust => format!("std::collections::HashMap<String, {inner}>"),
                };
            }
            match language {
                Language::Python => "dict[str, Any]".to_string(),
                Language::TypeScript => "Record<string, unknown>".to_string(),
                Language::Rust => "Value".to_string(),
            }
        }
        Some("string") => match language {
            Language::Python => "str",
            Language::TypeScript => "string",
            Language::Rust => "String",
        }
        .to_string(),
        Some("integer") => match language {
            Language::Python => "int",
            Language::TypeScript => "number",
            Language::Rust => "i64",
        }
        .to_string(),
        Some("number") => match language {
            Language::Python => "float",
            Language::TypeScript => "number",
            Language::Rust => "f64",
        }
        .to_string(),
        Some("boolean") => match language {
            Language::Python => "bool",
            Language::TypeScript => "boolean",
            Language::Rust => "bool",
        }
        .to_string(),
        Some("null") => match language {
            Language::Python => "None",
            Language::TypeScript => "null",
            Language::Rust => "()",
        }
        .to_string(),
        _ => open_type(language).to_string(),
    }
}

fn annotation_schema(text: &str, descriptor: Option<&Descriptor>, document: &Document) -> Value {
    let text = text.trim();
    if text.is_empty() {
        return json!({});
    }
    if text == "None" || text == "null" || text == "()" {
        return json!({"type": "null"});
    }
    for (prefix, suffix) in [
        ("list[", "]"),
        ("List[", "]"),
        ("set[", "]"),
        ("frozenset[", "]"),
        ("tuple[", "]"),
        ("Vec<", ">"),
    ] {
        if let Some(inner) = text
            .strip_prefix(prefix)
            .and_then(|value| value.strip_suffix(suffix))
        {
            return json!({"type": "array", "items": annotation_schema(inner, descriptor, document)});
        }
    }
    if text.contains(" | ") {
        let parts = text
            .split(" | ")
            .map(|part| annotation_schema(part, descriptor, document))
            .collect::<Vec<_>>();
        return json!({"anyOf": parts});
    }
    for (prefix, suffix) in [("dict[", "]"), ("Dict[", "]"), ("Mapping[", "]")] {
        if let Some(inner) = text
            .strip_prefix(prefix)
            .and_then(|value| value.strip_suffix(suffix))
        {
            let mut parts = inner.splitn(2, ',');
            let _key = parts.next();
            let value = parts.next().unwrap_or("Any");
            return json!({"type": "object", "additionalProperties": annotation_schema(value, descriptor, document)});
        }
    }
    let primitives = match text {
        "str" | "String" | "string" => Some(json!({"type": "string"})),
        "int" | "i64" | "u64" => Some(json!({"type": "integer"})),
        "float" | "f64" => Some(json!({"type": "number"})),
        "bool" | "boolean" => Some(json!({"type": "boolean"})),
        "Any" | "any" => Some(json!({})),
        _ => None,
    };
    if let Some(schema) = primitives {
        return schema;
    }
    if let Some(document_defs) = document.defs.as_ref() {
        if let Some(descriptor) = descriptor {
            for qualified in &descriptor.returns.qualnames {
                if document_defs.contains_key(qualified) {
                    return json!({"$ref": format!("#/$defs/{qualified}")});
                }
            }
        }
        if document_defs.contains_key(text) {
            return json!({"$ref": format!("#/$defs/{text}")});
        }
        for qualified in document_defs.keys() {
            if qualified.rsplit('.').next() == Some(text) {
                return json!({"$ref": format!("#/$defs/{qualified}")});
            }
        }
    }
    json!({})
}

fn return_schema(descriptor: &Descriptor, document: &Document) -> Value {
    match descriptor.returns.r#type.as_deref() {
        None | Some("") | Some("None") => json!({"type": "null"}),
        Some(text) => annotation_schema(text, Some(descriptor), document),
    }
}

fn return_type(
    descriptor: &Descriptor,
    document: &Document,
    language: Language,
    names: &Names,
) -> String {
    let schema = return_schema(descriptor, document);
    if matches!(
        descriptor.returns.r#type.as_deref(),
        None | Some("") | Some("None")
    ) {
        return match language {
            Language::Python => "None",
            Language::TypeScript => "void",
            Language::Rust => "()",
        }
        .to_string();
    }
    schema_type(&schema, language, names)
}

fn input_schema(param: &Input, document: &Document) -> Value {
    if let Some(choices) = &param.choices {
        return json!({"enum": choices});
    }
    annotation_schema(&param.r#type, None, document)
}

fn repeats(param: &Input) -> bool {
    param.variadic
        || ["list[", "List[", "set[", "frozenset[", "tuple[", "Vec<"]
            .iter()
            .any(|prefix| param.r#type.starts_with(prefix))
}

fn client_required(param: &Input) -> bool {
    param.required && param.env.is_none()
}

fn strip_rust_option(text: &str) -> &str {
    text.strip_prefix("Option<")
        .and_then(|value| value.strip_suffix('>'))
        .unwrap_or(text)
}

fn rust_input_type(param: &Input, document: &Document, names: &Names) -> String {
    let schema = input_schema(param, document);
    let mut base = if param.choices.is_some() {
        "String".to_string()
    } else {
        schema_type(&schema, Language::Rust, names)
    };
    if repeats(param) && schema.get("type").and_then(Value::as_str) != Some("array") {
        base = format!("Vec<{base}>");
    }
    base = strip_rust_option(&base).to_string();
    if !client_required(param) {
        format!("Option<{base}>")
    } else {
        base
    }
}

fn python_input_type(param: &Input, document: &Document, names: &Names) -> String {
    let schema = input_schema(param, document);
    let mut result = schema_type(&schema, Language::Python, names);
    if repeats(param) && schema.get("type").and_then(Value::as_str) != Some("array") {
        result = format!("list[{result}]");
    }
    result
}

fn typescript_input_type(param: &Input, document: &Document, names: &Names) -> String {
    let schema = input_schema(param, document);
    let mut result = schema_type(&schema, Language::TypeScript, names);
    if repeats(param) && schema.get("type").and_then(Value::as_str) != Some("array") {
        result = format!("{result}[]");
    }
    result
}

fn flag(param: &Input) -> String {
    param
        .flag
        .clone()
        .unwrap_or_else(|| format!("--{}", param.name.replace('_', "-")))
}

fn negative_flag(flag: &str) -> String {
    flag.strip_prefix("--")
        .map(|rest| format!("--no-{rest}"))
        .unwrap_or_else(|| format!("--no-{flag}"))
}

fn path_words(entry: &CommandEntry) -> Vec<String> {
    entry.path.iter().skip(1).cloned().collect()
}

fn python(
    document: &Document,
    entries: &[CommandEntry],
    names: &Names,
    methods: &BTreeMap<String, String>,
) -> String {
    let mut out = String::from(
        "from __future__ import annotations\n\nimport asyncio\nimport json\nimport subprocess\nfrom typing import Any, Callable, TypeVar\n",
    );
    if definitions(document)
        .iter()
        .any(|(_, schema)| schema.get("enum").is_some())
        || entries.iter().any(|entry| {
            entry
                .descriptor
                .params
                .iter()
                .any(|param| param.choices.is_some())
        })
    {
        out.push_str("from typing import Literal\n");
    }
    if definitions(document)
        .iter()
        .any(|(_, schema)| schema.get("enum").is_none())
    {
        out.push_str("from dataclasses import dataclass\n");
    }
    out.push_str("\nT = TypeVar(\"T\")\n_NO_OUTPUT = object()\n\n");
    out.push_str(&python_models(document, names));
    if !document.defs.as_ref().is_none_or(Map::is_empty) {
        out.push_str(&python_decoder(document, names));
    }
    out.push_str(&python_runtime(
        document.node.name.as_str(),
        &names.client,
        &names.error,
    ));
    for entry in entries {
        let descriptor = &entry.descriptor;
        let method = &methods[&entry_key(entry)];
        let result = return_type(descriptor, document, Language::Python, names);
        let parameter_names = python_parameter_names(descriptor);
        let params = python_signature(descriptor, document, names, &parameter_names);
        let argv = python_argv(entry, descriptor, &parameter_names);
        let schema = return_schema(descriptor, document);
        let decoder = if document.defs.as_ref().is_some_and(|defs| !defs.is_empty()) {
            format!(
                "lambda value: _decode_value(value, {})",
                python_literal(&schema)
            )
        } else {
            "lambda value: value".to_string()
        };
        let empty = if nullable(&schema)
            || matches!(
                descriptor.returns.r#type.as_deref(),
                None | Some("") | Some("None")
            ) {
            ", None"
        } else {
            ""
        };
        let doc = if descriptor.summary.is_empty() {
            method.as_str()
        } else {
            descriptor.summary.as_str()
        }
        .replace("\"\"\"", "'''");
        out.push_str(&format!("    def {method}({params}) -> {result}:\n        \"\"\"{doc}\"\"\"\n        return self.call({argv}, {decoder}{empty})\n\n"));
        out.push_str(&format!("    async def a{method}({params}) -> {result}:\n        \"\"\"{doc} (async).\"\"\"\n        return await self.acall({argv}, {decoder}{empty})\n\n"));
    }
    out
}

fn python_models(document: &Document, names: &Names) -> String {
    let mut out = String::new();
    for (qualified, schema) in definitions(document) {
        let name = names.get(qualified).unwrap_or("Model");
        if schema.get("enum").is_some() {
            let values = schema
                .get("enum")
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();
            let alias = if values.is_empty() {
                "Any".to_string()
            } else {
                format!(
                    "Literal[{}]",
                    values
                        .iter()
                        .map(python_literal)
                        .collect::<Vec<_>>()
                        .join(", ")
                )
            };
            out.push_str(&format!("{name} = {alias}\n\n"));
            continue;
        }
        out.push_str(&format!("@dataclass\nclass {name}:\n"));
        let properties = schema
            .get("properties")
            .and_then(Value::as_object)
            .cloned()
            .unwrap_or_default();
        let required = schema
            .get("required")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default();
        let local = field_names(schema, Language::Python);
        let mut fields = properties.iter().collect::<Vec<_>>();
        fields.sort_by_key(|(wire, _)| {
            !required
                .iter()
                .any(|item| item.as_str() == Some(wire.as_str()))
        });
        if fields.is_empty() {
            out.push_str("    pass\n");
        } else {
            for (wire, field_schema) in fields {
                let field = local.get(wire).map(String::as_str).unwrap_or("field");
                let mut kind = schema_type(field_schema, Language::Python, names);
                let is_required = required
                    .iter()
                    .any(|item| item.as_str() == Some(wire.as_str()));
                if !is_required {
                    if !kind.ends_with(" | None") {
                        kind.push_str(" | None");
                    }
                    out.push_str(&format!("    {field}: {kind} = None\n"));
                } else {
                    out.push_str(&format!("    {field}: {kind}\n"));
                }
            }
        }
        out.push_str("\n\n");
    }
    out
}

fn python_decoder(document: &Document, names: &Names) -> String {
    let defs = document.defs.as_ref().cloned().unwrap_or_default();
    let mut types = String::new();
    let mut fields = String::new();
    for (qualified, schema) in &defs {
        if schema.get("enum").is_some() {
            continue;
        }
        if let Some(name) = names.get(qualified) {
            types.push_str(&format!(
                "    {}: {},\n",
                python_literal(&Value::String(qualified.clone())),
                name
            ));
        }
        let local = field_names(schema, Language::Python);
        let mapping = local
            .iter()
            .map(|(wire, local)| {
                format!(
                    "{}: {}",
                    python_literal(&Value::String(wire.clone())),
                    python_literal(&Value::String(local.clone()))
                )
            })
            .collect::<Vec<_>>()
            .join(", ");
        fields.push_str(&format!(
            "    {}: {{{}}},\n",
            python_literal(&Value::String(qualified.clone())),
            mapping
        ));
    }
    format!(
        "_MODEL_SCHEMAS: dict[str, Any] = {}\n_MODEL_TYPES: dict[str, Any] = {{\n{}}}\n_MODEL_FIELDS: dict[str, dict[str, str]] = {{\n{}}}\n\n{}",
        python_literal(&Value::Object(defs)),
        types,
        fields,
        PYTHON_DECODER
    )
}

const PYTHON_DECODER: &str = r#"def _matches_schema(value: Any, schema: dict[str, Any]) -> bool:
    if not schema: return True
    if "$ref" in schema:
        model = _MODEL_SCHEMAS.get(schema["$ref"].rsplit("/", 1)[-1])
        if model is None: return True
        if "enum" in model: return value in model["enum"]
        return isinstance(value, dict) and set(model.get("required") or ()).issubset(value)
    if "enum" in schema: return value in schema["enum"]
    if "anyOf" in schema: return any(_matches_schema(value, part) for part in schema["anyOf"])
    kind = schema.get("type")
    if kind == "null": return value is None
    if kind == "string": return isinstance(value, str)
    if kind == "integer": return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number": return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "boolean": return isinstance(value, bool)
    if kind == "array": return isinstance(value, list)
    if kind == "object": return isinstance(value, dict)
    return True

def _decode_value(value: Any, schema: dict[str, Any]) -> Any:
    if not schema: return value
    if "$ref" in schema:
        key = schema["$ref"].rsplit("/", 1)[-1]
        model = _MODEL_SCHEMAS.get(key)
        model_type = _MODEL_TYPES.get(key)
        if model is None or model_type is None or "enum" in model: return value
        if not isinstance(value, dict): raise TypeError(f"expected an object for {key}")
        properties = model.get("properties") or {}
        required = set(model.get("required") or ())
        fields = {}
        for name, field_schema in properties.items():
            if name in value: fields[_MODEL_FIELDS[key][name]] = _decode_value(value[name], field_schema)
            elif name in required: raise ValueError(f"missing required field {name!r} in {key}")
        return model_type(**fields)
    if "enum" in schema: return value
    if "anyOf" in schema:
        for part in schema["anyOf"]:
            if _matches_schema(value, part): return _decode_value(value, part)
        raise ValueError("value does not match any JSON Schema branch")
    if schema.get("type") == "array":
        if not isinstance(value, list): raise TypeError("expected a JSON array")
        item_schema = schema.get("items") or {}
        return [_decode_value(item, item_schema) for item in value]
    if schema.get("type") == "object" and "additionalProperties" in schema:
        if not isinstance(value, dict): raise TypeError("expected a JSON object")
        item_schema = schema["additionalProperties"]
        return {key: _decode_value(item, item_schema) for key, item in value.items()}
    return value

"#;

fn python_runtime(app: &str, client: &str, error: &str) -> String {
    format!(
        r#"class {error}(Exception):
    pass

class {client}:
    def __init__(self, executable: str = {app_json}, cwd: str | None = None) -> None:
        self.executable = executable
        self.cwd = cwd

    def _argv(self, words: list[str], positional: tuple[str, ...], values: dict[str, Any], flags: dict[str, str]) -> list[str]:
        argv = [self.executable, *words]
        for key in positional:
            value = values.get(key)
            if value is not None:
                if isinstance(value, (list, tuple)):
                    argv.extend(str(item) for item in value)
                else:
                    argv.append(str(value))
        for key, value in values.items():
            if key in positional or value is None:
                continue
            flag = flags.get(key, "--" + key.replace("_", "-"))
            if isinstance(value, bool):
                argv.append(flag if value else "--no-" + flag[2:])
            elif isinstance(value, (list, tuple)):
                for item in value:
                    argv.extend([flag, str(item)])
            else:
                argv.extend([flag, str(value)])
        argv.append("--json")
        return argv

    def call(self, argv: list[str], decode: Callable[[Any], T], empty: Any = _NO_OUTPUT) -> T:
        done = subprocess.run([*argv], cwd=self.cwd, capture_output=True, text=True, check=False)
        if done.returncode:
            raise {error}(done.stderr.strip() or done.stdout.strip())
        if not done.stdout.strip():
            if empty is _NO_OUTPUT: raise {error}("expected JSON output")
            return empty
        return decode(json.loads(done.stdout))

    async def acall(self, argv: list[str], decode: Callable[[Any], T], empty: Any = _NO_OUTPUT) -> T:
        process = await asyncio.create_subprocess_exec(*argv, cwd=self.cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await process.communicate()
        if process.returncode:
            raise {error}((err or out).decode().strip())
        text = out.decode()
        if not text.strip():
            if empty is _NO_OUTPUT: raise {error}("expected JSON output")
            return empty
        return decode(json.loads(text))

"#,
        app_json = json_string(app)
    )
}

fn python_parameter_names(descriptor: &Descriptor) -> Vec<String> {
    let mut used = BTreeSet::from(["self".to_string()]);
    descriptor
        .params
        .iter()
        .map(|param| {
            allocate(
                identifier(&param.name, Language::Python, "value"),
                &mut used,
            )
        })
        .collect()
}

fn python_signature(
    descriptor: &Descriptor,
    document: &Document,
    names: &Names,
    parameter_names: &[String],
) -> String {
    let mut parts = Vec::new();
    let mut optional_seen = false;
    let mut keyword_only_options = false;
    for param in &descriptor.params {
        if !client_required(param) {
            optional_seen = true;
        } else if optional_seen && !param.positional {
            keyword_only_options = true;
            break;
        }
    }
    let mut star_inserted = false;
    for (param, name) in descriptor.params.iter().zip(parameter_names) {
        if keyword_only_options && !param.positional && !star_inserted {
            parts.push("*".to_string());
            star_inserted = true;
        }
        let kind = python_input_type(param, document, names);
        if client_required(param) {
            parts.push(format!("{name}: {kind}"));
        } else if repeats(param) {
            parts.push(format!("{name}: {kind} = ()"));
        } else {
            if !kind.ends_with(" | None") {
                parts.push(format!("{name}: {kind} | None = None"));
            } else {
                parts.push(format!("{name}: {kind} = None"));
            }
        }
    }
    if parts.is_empty() {
        "self".to_string()
    } else {
        format!("self, {}", parts.join(", "))
    }
}

fn python_argv(
    entry: &CommandEntry,
    descriptor: &Descriptor,
    parameter_names: &[String],
) -> String {
    let words = path_words(entry)
        .iter()
        .map(|word| json_string(word))
        .collect::<Vec<_>>()
        .join(", ");
    let positional = descriptor
        .params
        .iter()
        .filter(|param| param.positional)
        .map(|param| json_string(&param.name))
        .collect::<Vec<_>>()
        .join(", ");
    let values = descriptor
        .params
        .iter()
        .zip(parameter_names)
        .map(|(param, name)| format!("{}: {}", json_string(&param.name), name))
        .collect::<Vec<_>>()
        .join(", ");
    let flags = descriptor
        .params
        .iter()
        .filter(|param| !param.positional)
        .map(|param| {
            format!(
                "{}: {}",
                json_string(&param.name),
                json_string(&flag(param))
            )
        })
        .collect::<Vec<_>>()
        .join(", ");
    format!(
        "self._argv([{words}], ({positional}{}), {{{values}}}, {{{flags}}})",
        if positional.is_empty() { "" } else { "," }
    )
}

fn typescript(
    document: &Document,
    entries: &[CommandEntry],
    names: &Names,
    methods: &BTreeMap<String, String>,
) -> String {
    let mut out = String::from(
        "import { execFile } from \"node:child_process\";\n\nexport class ClientError extends Error {\n  constructor(message: string, readonly exitCode: number) { super(message); this.name = \"ClientError\"; }\n}\n\nexport type RunOptions = { executable?: string; cwd?: string };\n\n",
    );
    out.push_str(&typescript_models(document, names));
    out.push_str(&typescript_runtime(&document.node.name, &names.client));
    for entry in entries {
        let descriptor = &entry.descriptor;
        let method = &methods[&entry_key(entry)];
        let result = return_type(descriptor, document, Language::TypeScript, names);
        let (signature, values, positional, flags, default) =
            typescript_arguments(descriptor, document, names);
        let words = path_words(entry)
            .iter()
            .map(|word| json_string(word))
            .collect::<Vec<_>>()
            .join(", ");
        let schema = return_schema(descriptor, document);
        let flags_arg = if flags.is_empty() {
            if nullable(&schema) {
                ", {}".to_string()
            } else {
                String::new()
            }
        } else {
            format!(", {flags}")
        };
        let empty = if nullable(&schema) { ", null" } else { "" };
        out.push_str(&format!("  async {method}({signature}): Promise<{result}> {{\n    return run([{words}], [{positional}], {values}, this.clientOptions{flags_arg}{empty}) as Promise<{result}>;\n  }}\n\n"));
        let _ = default;
    }
    out.push_str("}\n");
    out
}

fn typescript_models(document: &Document, names: &Names) -> String {
    let mut out = String::new();
    for (qualified, schema) in definitions(document) {
        let name = names.get(qualified).unwrap_or("Model");
        if let Some(values) = schema.get("enum").and_then(Value::as_array) {
            let alias = if values.is_empty() {
                "never".to_string()
            } else {
                values
                    .iter()
                    .map(|value| value.to_string())
                    .collect::<Vec<_>>()
                    .join(" | ")
            };
            out.push_str(&format!("export type {name} = {alias};\n\n"));
            continue;
        }
        out.push_str(&format!("export interface {name} {{\n"));
        let required = schema
            .get("required")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default();
        if let Some(properties) = schema.get("properties").and_then(Value::as_object) {
            for (wire, field_schema) in properties {
                let property = typescript_property(wire);
                let optional = if required
                    .iter()
                    .any(|item| item.as_str() == Some(wire.as_str()))
                {
                    ""
                } else {
                    "?"
                };
                out.push_str(&format!(
                    "  {property}{optional}: {};\n",
                    schema_type(field_schema, Language::TypeScript, names)
                ));
            }
        }
        out.push_str("}\n\n");
    }
    out
}

fn typescript_property(name: &str) -> String {
    let mut chars = name.chars();
    let valid = chars
        .next()
        .is_some_and(|first| first.is_ascii_alphabetic() || first == '_' || first == '$')
        && chars.all(|character| {
            character.is_ascii_alphanumeric() || character == '_' || character == '$'
        });
    if valid {
        name.to_string()
    } else {
        json_string(name)
    }
}

fn typescript_runtime(app: &str, client: &str) -> String {
    format!(
        r#"function buildArgv(words: readonly string[], positional: readonly string[], values: Record<string, unknown>, flags: Record<string, string>): string[] {{
  const argv = [...words];
  for (const key of positional) {{
    const value = values[key];
    if (value !== undefined && value !== null) {{
      if (Array.isArray(value)) for (const item of value) argv.push(String(item));
      else argv.push(String(value));
    }}
  }}
  for (const [key, value] of Object.entries(values)) {{
    if (positional.includes(key) || value === undefined || value === null) continue;
    const flag = (Object.prototype.hasOwnProperty.call(flags, key) ? flags[key] : undefined) ?? "--" + key.replace(/_/g, "-");
    if (typeof value === "boolean") argv.push(value ? flag : "--no-" + flag.slice(2));
    else if (Array.isArray(value)) for (const item of value) argv.push(flag, String(item));
    else argv.push(flag, String(value));
  }}
  argv.push("--json");
  return argv;
}}

function run(words: string[], positional: string[], values: Record<string, unknown>, options: RunOptions, flags: Record<string, string> = {{}}, empty: unknown = undefined): Promise<unknown> {{
  const executable = options.executable ?? {app};
  return new Promise((resolve, reject) => {{
    execFile(executable, buildArgv(words, positional, values, flags), {{ cwd: options.cwd, maxBuffer: 64 * 1024 * 1024 }}, (error, stdout, stderr) => {{
      if (error) {{ reject(new ClientError(stderr.trim() || stdout.trim() || error.message, typeof error.code === "number" ? error.code : 1)); return; }}
      if (stdout.trim() === "") {{ resolve(empty); return; }}
      try {{ resolve(JSON.parse(stdout)); }} catch {{ reject(new ClientError("expected JSON output", 1)); }}
    }});
  }});
}}

export class {client} {{
  constructor(private readonly clientOptions: RunOptions = {{}}) {{}}

"#,
        app = json_string(app)
    )
}

fn typescript_arguments(
    descriptor: &Descriptor,
    document: &Document,
    names: &Names,
) -> (String, String, String, String, bool) {
    let params = &descriptor.params;
    if params.is_empty() {
        return (
            String::new(),
            "{}".to_string(),
            String::new(),
            String::new(),
            false,
        );
    }
    let mut used = ["options", "run", "arguments", "eval", "Object"]
        .into_iter()
        .map(str::to_string)
        .collect::<BTreeSet<_>>();
    let mut bindings = Vec::new();
    let mut arguments = Vec::new();
    let mut values = Vec::new();
    let mut entries = Vec::new();
    let mut positional = Vec::new();
    let mut flags = Vec::new();
    let mut flag_entries = Vec::new();
    let mut required = false;
    for param in params {
        let base = identifier(&param.name, Language::TypeScript, "value");
        let local = allocate(base, &mut used);
        let property = typescript_property(&param.name);
        bindings.push(if property == local {
            local.clone()
        } else {
            format!("{property}: {local}")
        });
        let optional = if client_required(param) {
            required = true;
            ""
        } else {
            "?"
        };
        arguments.push(format!(
            "{property}{optional}: {}",
            typescript_input_type(param, document, names)
        ));
        values.push(format!("{property}: {local}"));
        entries.push(format!("[{}, {}]", json_string(&param.name), local));
        if param.positional {
            positional.push(json_string(&param.name));
        } else {
            flags.push(format!(
                "{}: {}",
                json_string(&param.name),
                json_string(&flag(param))
            ));
            flag_entries.push(format!(
                "[{}, {}]",
                json_string(&param.name),
                json_string(&flag(param))
            ));
        }
    }
    let signature = format!(
        "{{ {} }}: {{ {} }}{}",
        bindings.join(", "),
        arguments.join("; "),
        if required { "" } else { " = {}" }
    );
    let flags = if flags.is_empty() {
        String::new()
    } else if params.iter().any(|param| param.name == "__proto__") {
        format!("Object.fromEntries([{}])", flag_entries.join(", "))
    } else {
        format!("{{{}}}", flags.join(", "))
    };
    let value_expression = if params.iter().any(|param| param.name == "__proto__") {
        format!("Object.fromEntries([{}])", entries.join(", "))
    } else {
        format!("{{ {} }}", values.join(", "))
    };
    (
        signature,
        value_expression,
        positional.join(", "),
        flags,
        !required,
    )
}

fn rust(
    document: &Document,
    entries: &[CommandEntry],
    names: &Names,
    methods: &BTreeMap<String, String>,
) -> String {
    let mut out = String::from(
        "use serde_json::Value;\nuse std::process::Command;\n\n#[derive(Debug)]\npub struct ClientError(pub String);\nimpl std::fmt::Display for ClientError {\n    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result { write!(f, \"{}\", self.0) }\n}\nimpl std::error::Error for ClientError {}\n\n",
    );
    out.push_str(r#"
#[derive(Debug, Clone, PartialEq)]
pub enum Json {
    Null,
    Bool(bool),
    Number(String),
    String(String),
    Array(Vec<Json>),
    Object(Vec<(String, Json)>),
}
impl Default for Json {
    fn default() -> Self { Self::Null }
}
impl Json {
    pub fn parse(text: &str) -> Result<Json, ClientError> {
        let value: Value = serde_json::from_str(text).map_err(|error| ClientError(error.to_string()))?;
        Ok(value.into())
    }
    pub fn into_value(self) -> Value {
        match self {
            Json::Null => Value::Null,
            Json::Bool(value) => Value::Bool(value),
            Json::Number(value) => serde_json::from_str(&value).unwrap_or(Value::Null),
            Json::String(value) => Value::String(value),
            Json::Array(values) => Value::Array(values.into_iter().map(Json::into_value).collect()),
            Json::Object(values) => Value::Object(values.into_iter().map(|(key, value)| (key, value.into_value())).collect()),
        }
    }
    pub fn get(&self, key: &str) -> Option<&Json> {
        match self {
            Json::Object(values) => values.iter().find(|(name, _)| name == key).map(|(_, value)| value),
            _ => None,
        }
    }
    pub fn as_str(&self) -> String {
        match self {
            Json::Null => String::new(),
            Json::Bool(value) => value.to_string(),
            Json::Number(value) | Json::String(value) => value.clone(),
            other => format!("{:?}", other),
        }
    }
    pub fn as_i64(&self) -> i64 {
        match self {
            Json::Number(value) => value.parse::<i64>().unwrap_or_else(|_| value.parse::<f64>().map(|number| number as i64).unwrap_or(0)),
            Json::String(value) => value.parse().unwrap_or(0),
            _ => 0,
        }
    }
    pub fn as_f64(&self) -> f64 {
        match self {
            Json::Number(value) => value.parse().unwrap_or(0.0),
            Json::String(value) => value.parse().unwrap_or(0.0),
            _ => 0.0,
        }
    }
    pub fn as_bool(&self) -> bool { matches!(self, Json::Bool(true)) }
    pub fn as_array(&self) -> &[Json] {
        match self {
            Json::Array(values) => values,
            _ => &[],
        }
    }
}
impl From<Value> for Json {
    fn from(value: Value) -> Self {
        match value {
            Value::Null => Json::Null,
            Value::Bool(value) => Json::Bool(value),
            Value::Number(value) => Json::Number(value.to_string()),
            Value::String(value) => Json::String(value),
            Value::Array(values) => Json::Array(values.into_iter().map(Json::from).collect()),
            Value::Object(values) => Json::Object(values.into_iter().map(|(key, value)| (key, value.into())).collect()),
        }
    }
}
#[allow(dead_code)]
fn deserialize_nullable_option<'de, D, T>(deserializer: D) -> Result<Option<Option<T>>, D::Error>
where
    D: serde::Deserializer<'de>,
    T: serde::Deserialize<'de>,
{
    let value = <Option<T> as serde::Deserialize>::deserialize(deserializer)?;
    Ok(Some(value))
}

"#);
    out.push_str(&rust_models(document, names));
    let structs = rust_struct_names(entries, methods, names);
    out.push_str(
        r#"pub struct Client {
    pub executable: String,
}

impl Client {
    pub fn new(executable: impl Into<String>) -> Self {
        Self { executable: executable.into() }
    }

    fn run(&self, path: &[&str], args: &[String]) -> Result<Value, ClientError> {
        let output = Command::new(&self.executable)
            .args(path)
            .args(args)
            .arg("--json")
            .output()
            .map_err(|error| ClientError(error.to_string()))?;
        if !output.status.success() {
            return Err(ClientError(String::from_utf8_lossy(&output.stderr).trim().to_string()));
        }
        if output.stdout.iter().all(|byte| byte.is_ascii_whitespace()) {
            return Ok(Value::Null);
        }
        serde_json::from_slice(&output.stdout).map_err(|error| ClientError(error.to_string()))
    }

    fn decode<T: serde::de::DeserializeOwned>(value: Value) -> Result<T, ClientError> {
        serde_json::from_value(value).map_err(|error| ClientError(error.to_string()))
    }

"#,
    );
    for entry in entries {
        let descriptor = &entry.descriptor;
        let method = &methods[&entry_key(entry)];
        let result = return_type(descriptor, document, Language::Rust, names);
        let words = path_words(entry)
            .iter()
            .map(|word| rust_string(word))
            .collect::<Vec<_>>()
            .join(", ");
        let struct_name = structs
            .get(&entry_key(entry))
            .map(String::as_str)
            .unwrap_or("CommandArgs");
        let fields = rust_field_names(descriptor);
        let (signature, actions) = rust_method_arguments(descriptor, struct_name, &fields);
        let argv = if actions.is_empty() {
            "let argv: Vec<String> = Vec::new();"
        } else {
            "let mut argv: Vec<String> = Vec::new();"
        };
        out.push_str(&format!("    pub fn {method}(&self{signature}) -> Result<{result}, ClientError> {{\n        {argv}\n{actions}        let value = self.run(&[{words}], &argv)?;\n"));
        if matches!(
            descriptor.returns.r#type.as_deref(),
            None | Some("") | Some("None")
        ) {
            out.push_str("        let _ = value;\n        Ok(())\n");
        } else {
            out.push_str("        Self::decode(value)\n");
        }
        out.push_str("    }\n\n");
    }
    out.push_str("}\n\n");
    out.push_str(&format!(
        "impl Default for Client {{\n    fn default() -> Self {{\n        Self {{ executable: {}.to_string() }}\n    }}\n}}\n\n",
        rust_string(&document.node.name)
    ));
    for entry in entries {
        if entry.descriptor.params.is_empty() {
            continue;
        }
        let struct_name = &structs[&entry_key(entry)];
        let fields = rust_field_names(&entry.descriptor);
        out.push_str(&rust_args_struct(
            &entry.descriptor,
            document,
            names,
            struct_name,
            &fields,
        ));
    }
    out
}

fn rust_models(document: &Document, names: &Names) -> String {
    let mut out = String::new();
    for (qualified, schema) in definitions(document) {
        let name = names.get(qualified).unwrap_or("Model");
        if let Some(values) = schema.get("enum").and_then(Value::as_array) {
            if values.iter().all(Value::is_string) && !values.is_empty() {
                let mut used = BTreeSet::from(["Unknown".to_string()]);
                let mut variants = Vec::new();
                for (index, value) in values.iter().enumerate() {
                    let text = value.as_str().unwrap_or_default();
                    let base = variant_name(text, index + 1);
                    let variant = allocate(base, &mut used);
                    variants.push((variant, text));
                }
                out.push_str(&format!(
                    "#[derive(Debug, Clone, PartialEq, serde::Deserialize)]\npub enum {name} {{\n"
                ));
                for (variant, text) in &variants {
                    out.push_str(&format!(
                        "    #[serde(rename = {})]\n    {},\n",
                        rust_string(text),
                        variant
                    ));
                }
                out.push_str("    #[serde(other)]\n    Unknown,\n}\n");
                let default = variants
                    .first()
                    .map(|(name, _)| name.as_str())
                    .unwrap_or("Unknown");
                out.push_str(&format!("impl Default for {name} {{\n    fn default() -> Self {{ Self::{default} }}\n}}\n\n"));
                out.push_str(&format!(
                    "impl {name} {{\n    pub fn from_json(value: &Json) -> Self {{\n        serde_json::from_value(value.clone().into_value()).unwrap_or_default()\n    }}\n}}\n\n"
                ));
            } else {
                let kind = schema_type(schema, Language::Rust, names);
                out.push_str(&format!("pub type {name} = {kind};\n\n"));
            }
            continue;
        }
        out.push_str(&format!(
            "#[derive(Debug, Clone, Default, serde::Deserialize)]\npub struct {name} {{\n"
        ));
        let required = schema
            .get("required")
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default();
        let local = field_names(schema, Language::Rust);
        if let Some(properties) = schema.get("properties").and_then(Value::as_object) {
            for (wire, field_schema) in properties {
                let field = local.get(wire).map(String::as_str).unwrap_or("field");
                let mut kind = schema_type(field_schema, Language::Rust, names);
                let is_required = required
                    .iter()
                    .any(|item| item.as_str() == Some(wire.as_str()));
                let nullable_option = !is_required && kind.starts_with("Option<");
                if !is_required {
                    kind = format!("Option<{kind}>");
                }
                if nullable_option {
                    out.push_str(&format!(
                        "    #[serde(rename = {}, default, deserialize_with = \"deserialize_nullable_option\")]\n    pub {field}: {kind},\n",
                        rust_string(wire)
                    ));
                } else if !is_required {
                    out.push_str(&format!(
                        "    #[serde(rename = {}, default)]\n    pub {field}: {kind},\n",
                        rust_string(wire)
                    ));
                } else {
                    out.push_str(&format!(
                        "    #[serde(rename = {})]\n    pub {field}: {kind},\n",
                        rust_string(wire)
                    ));
                }
            }
        }
        out.push_str("}\n\n");
        out.push_str(&format!(
            "impl {name} {{\n    pub fn from_json(value: &Json) -> Self {{\n        serde_json::from_value(value.clone().into_value()).unwrap_or_default()\n    }}\n}}\n\n"
        ));
    }
    out
}

fn variant_name(text: &str, index: usize) -> String {
    let words = text
        .split(|character: char| !character.is_ascii_alphanumeric())
        .filter(|word| !word.is_empty())
        .collect::<Vec<_>>();
    let mut base = words
        .iter()
        .map(|word| {
            let mut chars = word.chars();
            chars
                .next()
                .map(|first| first.to_uppercase().collect::<String>() + chars.as_str())
                .unwrap_or_default()
        })
        .collect::<String>();
    if base.is_empty()
        || base
            .chars()
            .next()
            .is_some_and(|first| first.is_ascii_digit())
        || [
            "Self", "Super", "Crate", "Type", "Match", "Ref", "Move", "Loop", "Use", "Mod", "Pub",
            "Fn", "Let", "Enum", "Struct", "Trait", "Impl", "Const", "Static", "Where", "Async",
            "Await", "Dyn",
        ]
        .contains(&base.as_str())
    {
        base = format!("Value{index}");
    }
    base
}

fn rust_param_name(name: &str) -> String {
    let mut result = String::new();
    let mut separator = false;
    for character in name.to_lowercase().chars() {
        if character.is_ascii_alphanumeric() {
            if separator && !result.is_empty() {
                result.push('_');
            }
            separator = false;
            result.push(character);
        } else {
            separator = true;
        }
    }
    if result.is_empty() {
        "value".to_string()
    } else {
        result
    }
}

fn rust_field_names(descriptor: &Descriptor) -> BTreeMap<String, String> {
    let mut used = BTreeSet::new();
    let mut fields = BTreeMap::new();
    for param in &descriptor.params {
        let base = identifier(&rust_param_name(&param.name), Language::Rust, "value");
        let field = allocate(base, &mut used);
        fields.insert(param.name.clone(), field);
    }
    fields
}

fn command_class_name(entry: &CommandEntry) -> String {
    let path = entry
        .path
        .iter()
        .skip(1)
        .cloned()
        .collect::<Vec<_>>()
        .join("_");
    let mut base = String::new();
    for word in path.split(['-', '_', '.', ' ']) {
        if word.is_empty() {
            continue;
        }
        let mut chars = word.chars();
        if let Some(first) = chars.next() {
            base.extend(first.to_uppercase());
            base.push_str(&chars.as_str().to_lowercase());
        }
    }
    identifier(&format!("{base}Args"), Language::Rust, "CommandArgs")
}

fn rust_struct_names(
    entries: &[CommandEntry],
    _methods: &BTreeMap<String, String>,
    names: &Names,
) -> BTreeMap<String, String> {
    let mut used = names
        .by_qualified
        .values()
        .cloned()
        .collect::<BTreeSet<_>>();
    used.extend(
        ["Client", "ClientError", "Json", "Value", "Command"]
            .into_iter()
            .map(str::to_string),
    );
    let mut structs = BTreeMap::new();
    for entry in entries {
        if entry.descriptor.params.is_empty() {
            continue;
        }
        let name = allocate(command_class_name(entry), &mut used);
        structs.insert(entry_key(entry), name);
    }
    structs
}

fn rust_method_arguments(
    descriptor: &Descriptor,
    struct_name: &str,
    fields: &BTreeMap<String, String>,
) -> (String, String) {
    if descriptor.params.is_empty() {
        return (String::new(), String::new());
    }
    let mut actions = String::new();
    for param in &descriptor.params {
        let field = fields
            .get(&param.name)
            .map(String::as_str)
            .unwrap_or("value");
        let flag = flag(param);
        let negative = negative_flag(&flag);
        if param.positional {
            if repeats(param) {
                if client_required(param) {
                    actions.push_str(&format!(
                        "        for item in &args.{field} {{ argv.push(item.to_string()); }}\n"
                    ));
                } else {
                    actions.push_str(&format!("        if let Some(values) = &args.{field} {{ for item in values {{ argv.push(item.to_string()); }} }}\n"));
                }
            } else if client_required(param) {
                actions.push_str(&format!("        argv.push(args.{field}.to_string());\n"));
            } else {
                actions.push_str(&format!("        if let Some(value) = &args.{field} {{ argv.push(value.to_string()); }}\n"));
            }
        } else if param.r#type == "bool" && !repeats(param) {
            let positive = rust_string(&flag);
            let negative = rust_string(&negative);
            if client_required(param) {
                actions.push_str(&format!("        argv.push((if args.{field} {{ {positive} }} else {{ {negative} }}).to_string());\n"));
            } else {
                actions.push_str(&format!("        if let Some(value) = args.{field} {{ argv.push((if value {{ {positive} }} else {{ {negative} }}).to_string()); }}\n"));
            }
        } else if repeats(param) {
            let flag = rust_string(&flag);
            if client_required(param) {
                actions.push_str(&format!("        for item in &args.{field} {{ argv.push({flag}.to_string()); argv.push(item.to_string()); }}\n"));
            } else {
                actions.push_str(&format!("        if let Some(values) = &args.{field} {{ for item in values {{ argv.push({flag}.to_string()); argv.push(item.to_string()); }} }}\n"));
            }
        } else {
            let flag = rust_string(&flag);
            if client_required(param) {
                actions.push_str(&format!("        argv.push({flag}.to_string());\n        argv.push(args.{field}.to_string());\n"));
            } else {
                actions.push_str(&format!("        if let Some(value) = &args.{field} {{ argv.push({flag}.to_string()); argv.push(value.to_string()); }}\n"));
            }
        }
    }
    (format!(", args: &{struct_name}"), actions)
}

fn rust_args_struct(
    descriptor: &Descriptor,
    document: &Document,
    names: &Names,
    struct_name: &str,
    fields: &BTreeMap<String, String>,
) -> String {
    let mut out = format!("#[derive(Debug, Default, Clone)]\npub struct {struct_name} {{\n");
    for param in &descriptor.params {
        let field = fields
            .get(&param.name)
            .map(String::as_str)
            .unwrap_or("value");
        let kind = rust_input_type(param, document, names);
        out.push_str(&format!("    pub {field}: {kind},\n"));
    }
    out.push_str("}\n\n");
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use narthex::{App, Command};

    #[test]
    fn emitters_cover_all_three_languages() {
        let document = App::builder("demo")
            .command(Command::new("hello").returns("str", &[]))
            .build();
        let document = document.document().clone();
        for language in ["python", "typescript", "rust"] {
            let generated = generate(&document, language).expect("a supported emitter");
            assert!(generated.text.contains("Client"));
        }
        assert!(generate(&document, "cobol").is_err());
    }

    #[test]
    fn hostile_manifest_names_stay_valid_and_keep_wire_keys() {
        let app = App::builder("cafe-cli")
            .command(
                Command::new("1-run")
                    .returns("3DModel", &["pkg.models.3DModel"])
                    .param(narthex::Param::option("class"))
                    .param(narthex::Param::option("type"))
                    .param(narthex::Param::option("self"))
                    .param(narthex::Param::option("a-b"))
                    .param(narthex::Param::option("a_b"))
                    .param(narthex::Param::option("options"))
                    .param(narthex::Param::option("__proto__")),
            )
            .command(Command::new("1_run"))
            .command(Command::new("call"))
            .command(Command::new("__"))
            .command(
                Command::new("nullable").returns("NullableResult", &["pkg.models.NullableResult"]),
            )
            .build();
        let mut document = app.document().clone();
        let mut defs = Map::new();
        defs.insert(
            "pkg.models.3DModel".to_string(),
            json!({
                "type": "object",
                "properties": {
                    "type": {"type": "string"},
                    "self": {"type": "string"},
                    "a-b": {"type": "string"},
                    "a_b": {"type": "integer"},
                    "2value": {"type": "boolean"},
                    "gen": {"type": "string"},
                    "__proto__": {"type": "string"},
                    "class": {"type": "string"},
                    "class_": {"type": "string"},
                    "__post_init__": {"type": "string"},
                    "_": {"type": "string"}
                },
                "required": ["type", "self", "a-b", "a_b", "2value", "gen", "__proto__", "class", "class_", "__post_init__", "_"]
            }),
        );
        defs.insert(
            "pkg.models.NullableResult".to_string(),
            json!({
                "type": "object",
                "properties": {
                    "required": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    "optional": {"anyOf": [{"type": "string"}, {"type": "null"}]}
                },
                "required": ["required"]
            }),
        );
        for name in [
            "pkg.models.CafeCliClient",
            "pkg.models.String",
            "pkg.models.ClientError",
        ] {
            defs.insert(
                name.to_string(),
                json!({"type": "object", "properties": {}}),
            );
        }
        document.defs = Some(defs);

        let python = generate(&document, "python").unwrap().text;
        assert!(python.contains("class CafeCliClient:"));
        assert!(python.contains("self_2: str | None"));
        assert!(python.contains("a_b_2: str | None"));
        assert!(python.contains("class_: str | None"));
        assert!(python.contains("def _1_run_2("));
        assert!(python.contains("def call_2("));
        assert!(python.contains("def command_root("));

        let typescript = generate(&document, "typescript").unwrap().text;
        assert!(typescript.contains("export class CafeCliClient_2"));
        assert!(typescript.contains("Object.fromEntries"));
        assert!(typescript.contains("hasOwnProperty.call(flags, key)"));

        let rust = generate(&document, "rust").unwrap().text;
        assert!(rust.contains("pub struct _3DModel"));
        assert!(rust.contains("pub struct String2"));
        assert!(rust.contains("pub gen_: String"));
        assert!(rust.contains("pub self_: String"));
        assert!(rust.contains("pub struct _1RunArgs"));
        assert!(rust.contains("pub optional: Option<Option<String>>"));
        assert!(rust.contains("deserialize_with = \"deserialize_nullable_option\""));
        assert!(rust.contains("pub fn from_json(value: &Json)"));
        assert!(rust.contains("pub executable: String"));
        assert!(rust.contains("impl Default for Client"));
        assert!(!rust.contains("pub gen: String"));
    }

    #[test]
    fn rust_client_decodes_primitive_results_and_builds_nested_paths() {
        let document = App::builder("demo")
            .command(Command::new("hello").returns("str", &[]))
            .build();
        let document = document.document().clone();
        let generated = generate(&document, "rust").unwrap();
        assert!(generated.text.contains("Result<String, ClientError>"));
        assert!(generated.text.contains("Self::decode(value)"));
        assert!(!generated.text.contains("Result<Value, Box<dyn"));
    }
}
