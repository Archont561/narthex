//! The attribute macros (task-36): the Rust authoring experience,
//! expanding to the builder API of task-35.
//!
//! `#[app]` assembles the application and implements `narthex::Application`;
//! `#[commands]` + `#[command]` read a function's signature — parameters
//! marked `#[option]` / `#[argument]` become inputs, the doc comment
//! becomes summary and description — and the `Schema` derive gives a
//! custom type its IR name. Every expansion is builder calls, so the
//! API underneath works without any macros at all (doc-30 §6's
//! embedder rule), and `narthex`'s parity test asserts the document is
//! byte-identical to the one the builder spells by hand.
//!
//! A misuse the macros can detect answers with a [`syn::Error`] at the
//! author's own span; the `tests/ui` fixtures are the words it answers
//! in (AC#3).

use proc_macro::TokenStream;
use proc_macro2::Span;
use quote::quote;
use syn::punctuated::Punctuated;
use syn::spanned::Spanned;
use syn::{
    Attribute, Error, Expr, ExprLit, Fields, FnArg, Ident, ImplItem, ItemFn, ItemImpl, ItemStruct,
    Lit, LitBool, LitStr, Meta, Pat, PathArguments, ReceiverKind, ReturnType, Safety, Token, Type,
    parse_macro_input,
};

/// The whole expansion of a failed macro: one `compile_error!` at the
/// span the author wrote, so the message points at their code.
fn refuse(message: impl std::fmt::Display, span: Span) -> TokenStream {
    Error::new(span, message).to_compile_error().into()
}

/// The error for an attribute argument the macro does not know.
fn unknown_argument(path: &syn::Path) -> Error {
    let name = match path.get_ident() {
        Some(ident) => ident.to_string(),
        None => "...".to_string(),
    };
    Error::new(path.span(), format!("unknown argument `{name}`"))
}

/// One string literal argument's value.
fn lit_string(value: &Expr) -> Result<LitStr, Error> {
    match value {
        Expr::Lit(ExprLit {
            lit: Lit::Str(text),
            ..
        }) => Ok(text.clone()),
        other => Err(Error::new(other.span(), "expected a string literal")),
    }
}

/// The macro attribute named `name`, taken out of `attrs` so the
/// re-emitted item never sees it again.
fn take_attr(attributes: &mut Vec<Attribute>, name: &str) -> Option<Attribute> {
    let position = attributes.iter().position(|attribute| {
        attribute
            .path()
            .segments
            .last()
            .is_some_and(|segment| segment.ident.to_string() == name)
    })?;
    Some(attributes.remove(position))
}

/// Which marking an attribute is, if it is one of the parameter marks.
fn marking(attribute: &Attribute) -> Option<Kind> {
    let segment = attribute.path().segments.last()?;
    if segment.ident == "option" {
        Some(Kind::Option)
    } else if segment.ident == "argument" {
        Some(Kind::Argument)
    } else {
        None
    }
}

/// What a marked parameter is: an option on the line or a positional.
#[derive(Clone, Copy)]
enum Kind {
    Option,
    Argument,
}

// ---------------------------------------------------------------------------
// #[app]
// ---------------------------------------------------------------------------

/// What `#[app(...)]` carries: the name the app is declared under, the
/// optional version and help line, and whether a `#[commands] impl`
/// block contributes the commands.
struct AppArguments {
    name: Option<LitStr>,
    version: Option<LitStr>,
    help: Option<LitStr>,
    with_commands: bool,
}

/// The raw `#[app(...)]` argument list as `syn::parse` can read it:
/// `Punctuated` parses itself through `parse_terminated`, so it needs
/// a `Parse` wrapper to be a parser's output type.
struct AppAttribute(Punctuated<Meta, Token![,]>);

impl syn::parse::Parse for AppAttribute {
    fn parse(input: syn::parse::ParseStream) -> syn::Result<Self> {
        Punctuated::<Meta, Token![,]>::parse_terminated(input).map(AppAttribute)
    }
}

impl AppArguments {
    fn parse(attribute: TokenStream) -> Result<Self, Error> {
        let arguments = syn::parse::<AppAttribute>(attribute)?.0;
        let mut parsed = AppArguments {
            name: None,
            version: None,
            help: None,
            with_commands: false,
        };
        for argument in arguments {
            match argument {
                Meta::NameValue(named) => {
                    let value = lit_string(&named.value)?;
                    if named.path.is_ident("name") {
                        parsed.name = Some(value);
                    } else if named.path.is_ident("version") {
                        parsed.version = Some(value);
                    } else if named.path.is_ident("help") {
                        parsed.help = Some(value);
                    } else {
                        return Err(unknown_argument(&named.path));
                    }
                }
                Meta::Path(path) if path.is_ident("commands") => parsed.with_commands = true,
                Meta::Path(path) if path.is_ident("name") => {
                    return Err(Error::new(path.span(), "expected `name = \"...\"`"));
                }
                Meta::Path(path) => return Err(unknown_argument(&path)),
                Meta::List(list) => return Err(unknown_argument(&list.path)),
            }
        }
        Ok(parsed)
    }
}

/// `#[app]`: the struct becomes the marker `Application` is implemented
/// for, its body the builder calls — `#[app(..., chains)]` onto
/// `narthex::Commands` when the author says so.
#[proc_macro_attribute]
pub fn app(attribute: TokenStream, item: TokenStream) -> TokenStream {
    let arguments = match AppArguments::parse(attribute) {
        Ok(arguments) => arguments,
        Err(error) => return error.to_compile_error().into(),
    };
    let structure = parse_macro_input!(item as ItemStruct);
    if !matches!(structure.fields, Fields::Unit) {
        return refuse(
            "the `#[app]` struct is a marker: declare it without fields",
            structure.ident.span(),
        );
    }
    if !structure.generics.params.is_empty() || structure.generics.where_clause.is_some() {
        return refuse(
            "an `#[app]` struct takes no generics",
            structure.ident.span(),
        );
    }
    let Some(name) = arguments.name else {
        return refuse(
            "the `#[app]` attribute needs `name = \"...\"`",
            structure.ident.span(),
        );
    };

    let mut builder = quote!(::narthex::App::builder(#name));
    if let Some(version) = &arguments.version {
        builder = quote!(#builder.version(#version));
    }
    if let Some(help) = &arguments.help {
        builder = quote!(#builder.help(#help));
    }
    let builder = if arguments.with_commands {
        quote!(<Self as ::narthex::Commands>::commands(#builder))
    } else {
        builder
    };
    let ident = &structure.ident;
    quote! {
        #structure

        impl ::narthex::Application for #ident {
            fn app() -> ::narthex::App {
                #builder.build()
            }
        }
    }
    .into()
}

// ---------------------------------------------------------------------------
// #[commands] + #[command]
// ---------------------------------------------------------------------------

/// The `Command` one `#[command]` function declares: its doc comment as
/// summary and description, its marked parameters as inputs, and its
/// body filed under `module_path!():name` the way the builder files
/// every handler.
fn declare_command(
    function: &syn::ImplItemFn,
    attribute: &Attribute,
) -> Result<proc_macro2::TokenStream, Error> {
    let signature = &function.sig;

    let mut returns: Option<LitStr> = None;
    if !matches!(attribute.meta, Meta::Path(_)) {
        attribute.parse_nested_meta(|meta| {
            if meta.path.is_ident("returns") {
                returns = Some(meta.value()?.parse()?);
                Ok(())
            } else {
                Err(unknown_argument(&meta.path))
            }
        })?;
    }

    if signature.constness.is_some() {
        return Err(Error::new(
            signature.ident.span(),
            "a command is not `const`",
        ));
    }
    if !matches!(signature.safety, Safety::Default) {
        return Err(Error::new(
            signature.ident.span(),
            "a command is not `unsafe`",
        ));
    }
    if signature.abi.is_some() {
        return Err(Error::new(signature.ident.span(), "a command has no ABI"));
    }
    if signature.variadic.is_some() {
        return Err(Error::new(
            signature.ident.span(),
            "a command takes declared parameters",
        ));
    }
    if signature.asyncness.is_none() {
        return Err(Error::new(
            signature.ident.span(),
            "a command handler is `async`",
        ));
    }
    if !signature.generics.params.is_empty() || signature.generics.where_clause.is_some() {
        return Err(Error::new(
            signature.ident.span(),
            "a command takes no generics",
        ));
    }

    let mut has_receiver = false;
    let mut parameters: Vec<ParamSpec> = Vec::new();
    for input in &signature.inputs {
        match input {
            FnArg::Receiver(receiver) => {
                if !matches!(receiver.kind, ReceiverKind::Reference(..)) {
                    return Err(Error::new(
                        receiver.span(),
                        "a command takes `&self` or no receiver",
                    ));
                }
                has_receiver = true;
            }
            FnArg::Typed(parameter) => parameters.push(ParamSpec::parse(parameter)?),
        }
    }

    match &signature.output {
        ReturnType::Default => {}
        ReturnType::Type(_, ty) => {
            if !returns_value_failure(ty) {
                return Err(Error::new(
                    signature.ident.span(),
                    "a command handler returns `Result<Value, Failure>` or nothing",
                ));
            }
        }
    }

    let (summary, description) = docs(&function.attrs);
    let name = LitStr::new(&signature.ident.to_string(), signature.ident.span());

    let mut command = quote!(::narthex::Command::new(#name));
    if let Some(summary) = &summary {
        command = quote!(#command.summary(#summary));
    }
    if let Some(description) = &description {
        command = quote!(#command.description(#description));
    }
    if let Some(returns) = &returns {
        command = quote!(#command.returns(#returns, &[]));
    }
    for parameter in &parameters {
        let expression = parameter.expression();
        command = quote!(#command.param(#expression));
    }

    let reads = parameters.iter().map(|parameter| {
        let ident = &parameter.ident;
        let name = &parameter.name;
        let ty = &parameter.ty;
        quote!(let #ident = ::narthex::arg::<#ty>(&__args, #name)?;)
    });
    let arguments = parameters.iter().map(|parameter| &parameter.ident);
    let function_name = &signature.ident;
    let call = if has_receiver {
        quote!(Self.#function_name(#(#arguments),*).await)
    } else {
        quote!(Self::#function_name(#(#arguments),*).await)
    };
    let body = match &signature.output {
        ReturnType::Default => quote! {
            #call;
            Ok(::narthex::serde_json::Value::Null)
        },
        _ => quote!(#call),
    };

    Ok(quote! {
        #command.handler(module_path!(), #name, |__args| async move {
            #(#reads)*
            #body
        })
    })
}

/// Whether the return type is `Result<Value, Failure>`: the handler
/// contract the `Body` type spells, matched by name so a path to either
/// type reads the same.
fn returns_value_failure(ty: &Type) -> bool {
    let Type::Path(path) = ty else {
        return false;
    };
    let Some(segment) = path.path.segments.last() else {
        return false;
    };
    if segment.ident != "Result" {
        return false;
    }
    let PathArguments::AngleBracketed(arguments) = &segment.arguments else {
        return false;
    };
    let names: Vec<String> = arguments
        .args
        .iter()
        .map(|argument| match argument {
            syn::GenericArgument::Type(Type::Path(path)) => path
                .path
                .segments
                .last()
                .map(|segment| segment.ident.to_string())
                .unwrap_or_default(),
            _ => String::new(),
        })
        .collect();
    names.len() == 2 && names[0] == "Value" && names[1] == "Failure"
}

/// The summary and description a doc comment spells (AC#2): the first
/// line, then the rest — the builder's `description` calls it "the doc
/// comment beyond its first line". Each line is trimmed the way
/// Python's `inspect.cleandoc` trims a docstring.
fn docs(attributes: &[Attribute]) -> (Option<LitStr>, Option<LitStr>) {
    let mut lines: Vec<String> = attributes
        .iter()
        .filter(|attribute| attribute.path().is_ident("doc"))
        .filter_map(|attribute| match &attribute.meta {
            Meta::NameValue(named) => match &named.value {
                Expr::Lit(ExprLit {
                    lit: Lit::Str(text),
                    ..
                }) => Some(text.value()),
                _ => None,
            },
            _ => None,
        })
        .map(|line| line.trim().to_string())
        .collect();
    while lines.first().is_some_and(String::is_empty) {
        lines.remove(0);
    }
    if lines.is_empty() {
        return (None, None);
    }
    let summary = LitStr::new(&lines[0], Span::call_site());
    let description = if lines.len() > 1 {
        let rest = lines[1..].join("\n");
        let rest = rest.trim();
        if rest.is_empty() {
            None
        } else {
            Some(LitStr::new(rest, Span::call_site()))
        }
    } else {
        None
    };
    (Some(summary), description)
}

/// One marked parameter of a `#[command]` function: its name and type
/// for the input's IR, its arguments for the builder calls, and its
/// ident for the body that reads it out of the args map.
struct ParamSpec {
    ident: Ident,
    name: LitStr,
    ty: Type,
    kind: Kind,
    ty_expr: proc_macro2::TokenStream,
    flag: Option<LitStr>,
    default: Option<Expr>,
    help: Option<LitStr>,
    env: Option<LitStr>,
    prompt: Option<LitStr>,
    required: Option<LitBool>,
    choices: Option<Expr>,
    secret: bool,
    variadic: bool,
}

impl ParamSpec {
    /// One parameter through its `#[option]` / `#[argument]` mark: an
    /// unmarked parameter is the error that names it (AC#3).
    fn parse(parameter: &syn::PatType) -> Result<Self, Error> {
        let ident = match &*parameter.pat {
            Pat::Ident(pattern) => pattern.ident.clone(),
            other => return Err(Error::new(other.span(), "a parameter is a plain name")),
        };
        let name = LitStr::new(&ident.to_string(), ident.span());

        let pattern_attributes = match &*parameter.pat {
            Pat::Ident(pattern) => pattern.attrs.as_slice(),
            _ => &[],
        };
        let mut mark: Option<(Kind, &Attribute)> = None;
        for attribute in parameter.attrs.iter().chain(pattern_attributes) {
            if let Some(kind) = marking(attribute) {
                if mark.is_some() {
                    return Err(Error::new(
                        attribute.path().span(),
                        "a parameter takes one of #[option] / #[argument]",
                    ));
                }
                mark = Some((kind, attribute));
            }
        }
        let Some((kind, attribute)) = mark else {
            return Err(Error::new(
                ident.span(),
                format!("the parameter `{ident}` needs #[option(...)] or #[argument(...)]"),
            ));
        };

        let mut spec = ParamSpec {
            ident,
            name,
            ty: (*parameter.ty).clone(),
            kind,
            ty_expr: proc_macro2::TokenStream::new(),
            flag: None,
            default: None,
            help: None,
            env: None,
            prompt: None,
            required: None,
            choices: None,
            secret: false,
            variadic: false,
        };
        if !matches!(attribute.meta, Meta::Path(_)) {
            attribute.parse_nested_meta(|meta| {
                let path = &meta.path;
                if path.is_ident("long") {
                    // The default flag, spelled the way Python spells it.
                    return Ok(());
                }
                if path.is_ident("secret") {
                    spec.secret = true;
                    return Ok(());
                }
                if path.is_ident("variadic") {
                    spec.variadic = true;
                    return Ok(());
                }
                if path.is_ident("flag") {
                    spec.flag = Some(meta.value()?.parse()?);
                    return Ok(());
                }
                if path.is_ident("help") {
                    spec.help = Some(meta.value()?.parse()?);
                    return Ok(());
                }
                if path.is_ident("env") {
                    spec.env = Some(meta.value()?.parse()?);
                    return Ok(());
                }
                if path.is_ident("prompt") {
                    spec.prompt = Some(meta.value()?.parse()?);
                    return Ok(());
                }
                if path.is_ident("required") {
                    spec.required = Some(meta.value()?.parse()?);
                    return Ok(());
                }
                if path.is_ident("default") {
                    spec.default = Some(meta.value()?.parse()?);
                    return Ok(());
                }
                if path.is_ident("choices") {
                    spec.choices = Some(meta.value()?.parse()?);
                    return Ok(());
                }
                Err(unknown_argument(path))
            })?;
        }
        spec.ty_expr = ir_type(&spec.ty)?;
        Ok(spec)
    }

    /// The `Param::option` / `Param::argument` call this parameter is.
    fn expression(&self) -> proc_macro2::TokenStream {
        let name = &self.name;
        let mut expression = match self.kind {
            Kind::Option => quote!(::narthex::Param::option(#name)),
            Kind::Argument => quote!(::narthex::Param::argument(#name)),
        };
        let ty = &self.ty_expr;
        expression = quote!(#expression.r#type(#ty));
        if let Some(flag) = &self.flag {
            expression = quote!(#expression.flag(#flag));
        }
        if let Some(default) = &self.default {
            expression = quote!(#expression.default(#default));
        }
        if let Some(help) = &self.help {
            expression = quote!(#expression.help(#help));
        }
        if let Some(env) = &self.env {
            expression = quote!(#expression.env(#env));
        }
        if let Some(prompt) = &self.prompt {
            expression = quote!(#expression.prompt(#prompt));
        }
        if let Some(required) = &self.required {
            expression = quote!(#expression.required(#required));
        }
        if let Some(choices) = &self.choices {
            expression = quote!(#expression.choices(#choices));
        }
        if self.secret {
            expression = quote!(#expression.secret());
        }
        if self.variadic {
            expression = quote!(#expression.variadic());
        }
        expression
    }
}

/// The IR spelling of a parameter's type: the built-ins by name, an
/// `Option` / `Vec` around one, and a custom type through its `Schema`
/// (AC#4).
fn ir_type(ty: &Type) -> Result<proc_macro2::TokenStream, Error> {
    match ty {
        Type::Path(path) if path.qself.is_none() => {
            let Some(segment) = path.path.segments.last() else {
                return Err(Error::new(ty.span(), "unsupported parameter type"));
            };
            let leaf = path.path.segments.len() == 1;
            match segment.ident.to_string().as_str() {
                "u8" | "u16" | "u32" | "u64" | "usize" | "i8" | "i16" | "i32" | "i64" | "isize"
                    if leaf =>
                {
                    Ok(quote!("int"))
                }
                "bool" if leaf => Ok(quote!("bool")),
                "f32" | "f64" if leaf => Ok(quote!("float")),
                "String" if leaf => Ok(quote!("str")),
                "str" => Err(Error::new(
                    ty.span(),
                    "a parameter is owned: write `String`",
                )),
                "Option" => {
                    let inner = one_type_argument(segment)?;
                    let inner = ir_type(inner)?;
                    Ok(quote!(format!("{} | None", #inner)))
                }
                "Vec" => {
                    let inner = one_type_argument(segment)?;
                    let inner = ir_type(inner)?;
                    Ok(quote!(format!("list[{}]", #inner)))
                }
                _ => Ok(quote!(<#ty as ::narthex::Schema>::NAME)),
            }
        }
        Type::Reference(_) => Err(Error::new(
            ty.span(),
            "a parameter is owned: write `String`, not a reference",
        )),
        _ => Err(Error::new(ty.span(), "unsupported parameter type")),
    }
}

/// The one type argument `Option<T>` / `Vec<T>` carries.
fn one_type_argument(segment: &syn::PathSegment) -> Result<&Type, Error> {
    let PathArguments::AngleBracketed(arguments) = &segment.arguments else {
        return Err(Error::new(segment.ident.span(), "takes one type argument"));
    };
    if arguments.args.len() != 1 {
        return Err(Error::new(segment.ident.span(), "takes one type argument"));
    }
    match arguments.args.first().expect("one argument") {
        syn::GenericArgument::Type(ty) => Ok(ty),
        other => Err(Error::new(other.span(), "takes a type argument")),
    }
}

/// `#[commands]`: the inherent impl keeps its functions — `#[command]`
/// and the parameter marks read, never seen by the compiler — and the
/// block itself becomes the `narthex::Commands` impl `#[app(...,
/// commands)]` chains onto.
#[proc_macro_attribute]
pub fn commands(_attribute: TokenStream, item: TokenStream) -> TokenStream {
    let mut implementation = parse_macro_input!(item as ItemImpl);
    if implementation.trait_.is_some() {
        return refuse(
            "a `#[commands]` block is an inherent impl: drop the trait name",
            implementation.self_ty.span(),
        );
    }
    if !implementation.generics.params.is_empty() || implementation.generics.where_clause.is_some()
    {
        return refuse(
            "a `#[commands]` impl takes no generics",
            implementation.self_ty.span(),
        );
    }
    let self_ty = (*implementation.self_ty).clone();

    let mut declarations: Vec<proc_macro2::TokenStream> = Vec::new();
    let mut items = std::mem::take(&mut implementation.items);
    for item in &mut items {
        let ImplItem::Fn(function) = item else {
            continue;
        };
        let mut marks = Vec::new();
        while let Some(mark) = take_attr(&mut function.attrs, "command") {
            marks.push(mark);
        }
        if let Some(mark) = marks.first() {
            match declare_command(function, mark) {
                Ok(declaration) => declarations.push(declaration),
                Err(error) => return error.to_compile_error().into(),
            }
            strip_marks(function);
        } else if let Some(offender) = first_marked_parameter(function) {
            return refuse(
                format!(
                    "`{}` needs #[command] to read its parameters",
                    function.sig.ident
                ),
                offender,
            );
        }
    }
    implementation.items = items;

    let mut chain = quote!(builder);
    for declaration in &declarations {
        chain = quote!(#chain.command(#declaration));
    }
    quote! {
        #implementation

        impl ::narthex::Commands for #self_ty {
            fn commands(builder: ::narthex::Builder) -> ::narthex::Builder {
                #chain
            }
        }
    }
    .into()
}

/// The parameter marks, taken out of a re-emitted function: the
/// compiler must never see them, only the macro that read them.
fn strip_marks(function: &mut syn::ImplItemFn) {
    for input in &mut function.sig.inputs {
        if let FnArg::Typed(parameter) = input {
            let _ = take_attr(&mut parameter.attrs, "option");
            let _ = take_attr(&mut parameter.attrs, "argument");
            if let Pat::Ident(pattern) = &mut *parameter.pat {
                let _ = take_attr(&mut pattern.attrs, "option");
                let _ = take_attr(&mut pattern.attrs, "argument");
            }
        }
    }
}

/// The first parameter mark on a function that has no `#[command]`:
/// the span the "needs #[command]" error points at.
fn first_marked_parameter(function: &syn::ImplItemFn) -> Option<Span> {
    for input in &function.sig.inputs {
        let FnArg::Typed(parameter) = input else {
            continue;
        };
        let pattern_attributes = match &*parameter.pat {
            Pat::Ident(pattern) => pattern.attrs.as_slice(),
            _ => &[],
        };
        for attribute in parameter.attrs.iter().chain(pattern_attributes) {
            if marking(attribute).is_some() {
                return Some(attribute.path().span());
            }
        }
    }
    None
}

/// `#[command]` where the compiler applies it directly: outside a
/// `#[commands]` block the mark has nothing to expand to, so the error
/// says where it belongs (AC#3).
#[proc_macro_attribute]
pub fn command(_attribute: TokenStream, item: TokenStream) -> TokenStream {
    let function = parse_macro_input!(item as ItemFn);
    refuse(
        "a `#[command]` function belongs inside a `#[commands] impl` block",
        function.sig.ident.span(),
    )
}

/// `#[option]` where the compiler applies it directly: the mark lives
/// on a `#[command]` function's parameters, inside `#[commands]`.
#[proc_macro_attribute]
pub fn option(_attribute: TokenStream, _item: TokenStream) -> TokenStream {
    refuse(
        "`#[option]` marks a parameter of a `#[command]` function inside `#[commands]`",
        Span::call_site(),
    )
}

/// `#[argument]` where the compiler applies it directly: the mark lives
/// on a `#[command]` function's parameters, inside `#[commands]`.
#[proc_macro_attribute]
pub fn argument(_attribute: TokenStream, _item: TokenStream) -> TokenStream {
    refuse(
        "`#[argument]` marks a parameter of a `#[command]` function inside `#[commands]`",
        Span::call_site(),
    )
}

// ---------------------------------------------------------------------------
// #[derive(Schema)]
// ---------------------------------------------------------------------------

/// `#[derive(Schema)]`: the custom type's half of AC#4. It writes the
/// `narthex::Schema` impl the IR reads the type's name from, and the
/// `narthex::FromValue` impl the handler's body reads a parameter's
/// value with — an object keyed by the field names, absence reading as
/// `null` so an `Option` field is `None`.
#[proc_macro_derive(Schema)]
pub fn derive_schema(item: TokenStream) -> TokenStream {
    let structure = parse_macro_input!(item as ItemStruct);
    let ident = &structure.ident;
    if !structure.generics.params.is_empty() || structure.generics.where_clause.is_some() {
        return refuse("a Schema type takes no generics", ident.span());
    }
    let Fields::Named(fields) = &structure.fields else {
        return refuse("a Schema type has named fields", ident.span());
    };
    let name = LitStr::new(&ident.to_string(), ident.span());

    let mut idents = Vec::new();
    let mut names = Vec::new();
    for field in &fields.named {
        let Some(field_ident) = &field.ident else {
            continue;
        };
        idents.push(field_ident);
        names.push(LitStr::new(&field_ident.to_string(), field_ident.span()));
    }

    quote! {
        impl ::narthex::Schema for #ident {
            const NAME: &'static str = #name;
        }

        impl ::narthex::FromValue for #ident {
            fn from_value(
                value: &::narthex::serde_json::Value,
            ) -> ::std::result::Result<Self, ::narthex::failures::Failure> {
                let ::narthex::serde_json::Value::Object(map) = value else {
                    return Err(::narthex::failures::Failure::internal(
                        format!("{} takes an object", #name),
                    ));
                };
                Ok(Self {
                    #(
                        #idents: match map.get(#names) {
                            Some(value) => ::narthex::FromValue::from_value(value)?,
                            None => ::narthex::FromValue::from_value(
                                &::narthex::serde_json::Value::Null,
                            )?,
                        },
                    )*
                })
            }
        }
    }
    .into()
}
