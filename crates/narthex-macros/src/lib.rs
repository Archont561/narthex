//! The attribute macros (task-36): the Rust authoring experience,
//! expanding to the builder API of task-35.
//!
//! `#[app]` assembles the application and implements `narthex::Application`;
//! `#[commands]` + `#[command]` read a function's signature — parameters
//! marked `#[option]` / `#[argument]` become inputs, the doc comment
//! becomes summary and description — and the `Schema` derive gives a
//! custom type its IR name. `#[command(plan)]` injects a leading `plan: Plan`
//! parameter for commands that declare writes. Dependencies, hooks, providers,
//! renderers, and explicit command metadata use the same builder expansion.
//! Every expansion is builder calls, so the API underneath works without any
//! macros at all (doc-30 §6's
//! embedder rule), and `narthex`'s parity test asserts the document is
//! byte-identical to the one the builder spells by hand.
//!
//! A misuse the macros can detect answers with a [`syn::Error`] at the
//! author's own span; the `tests/ui` fixtures are the words it answers
//! in (AC#3).

use proc_macro::TokenStream;
use proc_macro2::Span;
use quote::{quote, quote_spanned};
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
            .is_some_and(|segment| segment.ident == name)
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
/// optional version and help line, the `#[settings]` model it mounts the
/// `config` group of, and whether a `#[commands] impl` block contributes
/// the commands.
struct AppArguments {
    name: Option<LitStr>,
    version: Option<Expr>,
    help: Option<LitStr>,
    output: Option<LitStr>,
    on_build: Option<Expr>,
    settings: Option<Expr>,
    agent: bool,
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
            output: None,
            on_build: None,
            settings: None,
            agent: false,
            with_commands: false,
        };
        for argument in arguments {
            match argument {
                Meta::NameValue(named) => {
                    if named.path.is_ident("name") {
                        parsed.name = Some(lit_string(&named.value)?);
                    } else if named.path.is_ident("version") {
                        // The version is an expression so an application can
                        // share its package's `env!`-based version constant.
                        parsed.version = Some(named.value);
                    } else if named.path.is_ident("help") {
                        parsed.help = Some(lit_string(&named.value)?);
                    } else if named.path.is_ident("output") {
                        parsed.output = Some(lit_string(&named.value)?);
                    } else if named.path.is_ident("settings") {
                        // The `#[settings]` model the app mounts the `config`
                        // group of: `settings = Prefs::settings()`, or any
                        // expression that answers one (task-95).
                        parsed.settings = Some(named.value);
                    } else if named.path.is_ident("on_build") {
                        // A composition root can register the assembled
                        // document without hand-writing `Application`.
                        parsed.on_build = Some(named.value);
                    } else {
                        return Err(unknown_argument(&named.path));
                    }
                }
                Meta::Path(path) if path.is_ident("commands") => parsed.with_commands = true,
                // The agent surface: what an agent sees of the app, and the
                // `agents` group that serves it (task-96, task-98).
                Meta::Path(path) if path.is_ident("agent") => parsed.agent = true,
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
    if let Some(output) = &arguments.output {
        let layout = match output.value().as_str() {
            "plain" => quote!(::narthex::render::Layout::Plain),
            "rich" => quote!(::narthex::render::Layout::Rich),
            other => {
                return refuse(
                    format!("unknown app output `{other}`; expected `plain` or `rich`"),
                    output.span(),
                );
            }
        };
        builder = quote!(#builder.output(#layout));
    }
    if let Some(settings) = &arguments.settings {
        builder = quote!(#builder.settings(#settings));
    }
    if arguments.agent {
        builder = quote!(#builder.agent(::narthex::agents::Agent::new()));
    }
    let builder = if arguments.with_commands {
        quote!(<Self as ::narthex::Commands>::commands(#builder))
    } else {
        builder
    };
    let ident = &structure.ident;
    let on_build = arguments.on_build.map(|callback| {
        quote! {
            let app = #builder.build();
            #callback(app.document().clone());
            app
        }
    });
    let app_body = match on_build {
        Some(body) => body,
        None => quote!(#builder.build()),
    };
    quote! {
        #structure

        impl ::narthex::Application for #ident {
            fn app() -> ::narthex::App {
                #app_body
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
/// every handler. `#[command(plan)]` injects the first `plan: Plan`
/// parameter from the host instead of declaring it as a CLI input.
fn declare_command(
    function: &syn::ImplItemFn,
    attribute: &Attribute,
    module: &proc_macro2::TokenStream,
) -> Result<proc_macro2::TokenStream, Error> {
    let signature = &function.sig;

    let mut command_name: Option<LitStr> = None;
    let mut summary_override: Option<LitStr> = None;
    let mut description_override: Option<LitStr> = None;
    let mut returns: Option<LitStr> = None;
    let mut returns_qualnames: Option<Expr> = None;
    let mut command_module: Option<LitStr> = None;
    let mut planned = false;
    let mut mcp: Option<LitBool> = None;
    if !matches!(attribute.meta, Meta::Path(_)) {
        attribute.parse_nested_meta(|meta| {
            if meta.path.is_ident("name") {
                command_name = Some(meta.value()?.parse()?);
                Ok(())
            } else if meta.path.is_ident("summary") {
                summary_override = Some(meta.value()?.parse()?);
                Ok(())
            } else if meta.path.is_ident("description") {
                description_override = Some(meta.value()?.parse()?);
                Ok(())
            } else if meta.path.is_ident("returns") {
                returns = Some(meta.value()?.parse()?);
                Ok(())
            } else if meta.path.is_ident("qualnames") {
                returns_qualnames = Some(meta.value()?.parse()?);
                Ok(())
            } else if meta.path.is_ident("module") {
                command_module = Some(meta.value()?.parse()?);
                Ok(())
            } else if meta.path.is_ident("mcp") {
                // Whether an agent may call this command: the author's own
                // answer, which wins over the group's (task-96, task-98).
                mcp = Some(meta.value()?.parse()?);
                Ok(())
            } else if meta.path.is_ident("plan") {
                planned = true;
                Ok(())
            } else {
                Err(unknown_argument(&meta.path))
            }
        })?;
    }
    let module = command_module
        .map(|module| quote!(#module))
        .unwrap_or_else(|| module.clone());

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
    let mut has_plan = false;
    let mut typed_index = 0;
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
            FnArg::Typed(parameter) => {
                if planned && typed_index == 0 {
                    let Pat::Ident(pattern) = &*parameter.pat else {
                        return Err(Error::new(
                            parameter.pat.span(),
                            "a planned command takes `plan: Plan` first",
                        ));
                    };
                    let Type::Path(path) = &*parameter.ty else {
                        return Err(Error::new(
                            parameter.ty.span(),
                            "a planned command takes `plan: Plan` first",
                        ));
                    };
                    let is_plan = path
                        .path
                        .segments
                        .last()
                        .is_some_and(|segment| segment.ident == "Plan");
                    if pattern.ident != "plan" || !is_plan {
                        return Err(Error::new(
                            parameter.ty.span(),
                            "a planned command takes `plan: Plan` first",
                        ));
                    }
                    has_plan = true;
                } else {
                    parameters.push(ParamSpec::parse(parameter)?);
                }
                typed_index += 1;
            }
        }
    }
    if planned && !has_plan {
        return Err(Error::new(
            signature.ident.span(),
            "a planned command takes `plan: Plan` first",
        ));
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
    let summary = summary_override.or(summary);
    let description = description_override.or(description);
    let qualname = LitStr::new(&signature.ident.to_string(), signature.ident.span());
    let name = command_name.unwrap_or_else(|| qualname.clone());

    // The declaration's own location, carried by the `file!()` and `line!()`
    // tokens at the fn's span -- not the macro's span, which would name this
    // crate, and not the attribute's line (task-97, doc-19).
    let span = signature.ident.span();
    let file = quote_spanned!(span=> file!());
    let line = quote_spanned!(span=> line!());
    let mut command = quote!(::narthex::Command::new(#name).declared_at(#file, #line));
    if let Some(summary) = &summary {
        command = quote!(#command.summary(#summary));
    }
    if let Some(description) = &description {
        command = quote!(#command.description(#description));
    }
    if let Some(returns) = &returns {
        let qualnames = returns_qualnames
            .as_ref()
            .map(|qualnames| quote!(#qualnames))
            .unwrap_or_else(|| quote!(&[]));
        command = quote!(#command.returns(#returns, #qualnames));
    }
    if let Some(mcp) = &mcp {
        command = quote!(#command.mcp(#mcp));
    }
    for parameter in &parameters {
        if parameter.depend.is_some() {
            let expression = parameter.depend_expression(&module);
            command = quote!(#command.depend(#expression));
        } else {
            let expression = parameter.expression();
            command = quote!(#command.param(#expression));
        }
    }

    let reads: Vec<_> = parameters
        .iter()
        .map(|parameter| {
            let ident = &parameter.ident;
            let ty = &parameter.ty;
            if parameter.depend.is_some() {
                let key = parameter.dependency_key(&module);
                if let Some(fallback) = parameter
                    .depend
                    .as_ref()
                    .and_then(|dependency| dependency.fallback.as_ref())
                {
                    quote!(let #ident = ::narthex::arg::<#ty>(&__args, &#key)
                        .unwrap_or_else(|_| #fallback);)
                } else {
                    quote!(let #ident = ::narthex::arg::<#ty>(&__args, &#key)?;)
                }
            } else {
                let name = &parameter.name;
                quote!(let #ident = ::narthex::arg::<#ty>(&__args, #name)?;)
            }
        })
        .collect();
    let arguments: Vec<_> = parameters
        .iter()
        .map(|parameter| {
            let ident = &parameter.ident;
            quote!(#ident)
        })
        .collect();
    let function_name = &signature.ident;
    let call = if has_plan {
        if has_receiver {
            quote!({
                let __narthex_self = Self {};
                __narthex_self.#function_name(__plan #(, #arguments)*).await
            })
        } else {
            quote!(Self::#function_name(__plan #(, #arguments)*).await)
        }
    } else if has_receiver {
        quote!({
            let __narthex_self = Self {};
            __narthex_self.#function_name(#(#arguments),*).await
        })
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

    if has_plan {
        Ok(quote! {
            #command.handler_plan(#module, #qualname, |__plan, __args| async move {
                #(#reads)*
                #body
            })
        })
    } else {
        Ok(quote! {
            #command.handler(#module, #qualname, |__args| async move {
                #(#reads)*
                #body
            })
        })
    }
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

/// A provider dependency declared on a command parameter. The provider's
/// name is also its qualname; `module` comes from the enclosing `#[commands]`
/// block, which keeps the IR key identical to the builder's `Depend`.
struct DependSpec {
    name: LitStr,
    returns: Option<LitStr>,
    qualnames: Option<Expr>,
    fresh: bool,
    fallback: Option<Expr>,
}

impl DependSpec {
    fn parse(attribute: &Attribute) -> Result<Self, Error> {
        let mut name = None;
        let mut returns = None;
        let mut qualnames = None;
        let mut fresh = false;
        let mut fallback = None;
        if !matches!(attribute.meta, Meta::Path(_)) {
            attribute.parse_nested_meta(|meta| {
                if meta.path.is_ident("returns") {
                    returns = Some(meta.value()?.parse()?);
                    Ok(())
                } else if meta.path.is_ident("qualnames") {
                    qualnames = Some(meta.value()?.parse()?);
                    Ok(())
                } else if meta.path.is_ident("fresh") {
                    fresh = true;
                    Ok(())
                } else if meta.path.is_ident("fallback") {
                    fallback = Some(meta.value()?.parse()?);
                    Ok(())
                } else if name.is_none() && meta.path.get_ident().is_some() {
                    let ident = meta.path.get_ident().expect("checked identifier");
                    name = Some(LitStr::new(&ident.to_string(), ident.span()));
                    Ok(())
                } else {
                    Err(unknown_argument(&meta.path))
                }
            })?;
        }
        let Some(name) = name else {
            return Err(Error::new(
                attribute.path().span(),
                "a dependency needs a provider name, for example #[depend(get_store)]",
            ));
        };
        Ok(Self {
            name,
            returns,
            qualnames,
            fresh,
            fallback,
        })
    }

    fn expression(&self, module: &proc_macro2::TokenStream) -> proc_macro2::TokenStream {
        let name = &self.name;
        let mut expression = quote!(::narthex::Depend::new(#name, #module, #name));
        if let Some(returns) = &self.returns {
            let qualnames = self
                .qualnames
                .as_ref()
                .map(|qualnames| quote!(#qualnames))
                .unwrap_or_else(|| quote!(&[]));
            expression = quote!(#expression.returns(#returns, #qualnames));
        }
        if self.fresh {
            expression = quote!(#expression.fresh());
        }
        // Where the dependency is declared: the provider name's own span, so
        // the IR says what a Python `Depends(...)` says beside it (task-97).
        let span = self.name.span();
        let file = quote_spanned!(span=> file!());
        let line = quote_spanned!(span=> line!());
        quote!(#expression.declared_at(#file, #line))
    }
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
    depend: Option<DependSpec>,
}

impl ParamSpec {
    /// One parameter through its `#[option]` / `#[argument]` / `#[depend]`
    /// mark: an unmarked parameter is the error that names it (AC#3).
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
        let mut depend_attribute = None;
        for attribute in parameter.attrs.iter().chain(pattern_attributes) {
            if let Some(kind) = marking(attribute) {
                if mark.is_some() {
                    return Err(Error::new(
                        attribute.path().span(),
                        "a parameter takes one of #[option] / #[argument]",
                    ));
                }
                mark = Some((kind, attribute));
            } else if attribute.path().is_ident("depend") {
                if depend_attribute.is_some() {
                    return Err(Error::new(
                        attribute.path().span(),
                        "a parameter takes one #[depend] marker",
                    ));
                }
                depend_attribute = Some(attribute);
            }
        }
        if depend_attribute.is_some() && mark.is_some() {
            return Err(Error::new(
                ident.span(),
                "a parameter is either a CLI input or a dependency, not both",
            ));
        }
        let (kind, attribute, depend) = if let Some(attribute) = depend_attribute {
            (Kind::Option, attribute, Some(DependSpec::parse(attribute)?))
        } else {
            let Some((kind, attribute)) = mark else {
                return Err(Error::new(
                    ident.span(),
                    format!("the parameter `{ident}` needs #[option(...)] or #[argument(...)]"),
                ));
            };
            (kind, attribute, None)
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
            depend,
        };
        if spec.depend.is_none() && !matches!(attribute.meta, Meta::Path(_)) {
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
        if spec.depend.is_none() {
            spec.ty_expr = ir_type(&spec.ty)?;
        }
        Ok(spec)
    }

    fn dependency_key(&self, module: &proc_macro2::TokenStream) -> proc_macro2::TokenStream {
        let name = self
            .depend
            .as_ref()
            .expect("dependency parameter")
            .name
            .clone();
        quote!(format!("{}:{}", #module, #name))
    }

    fn depend_expression(&self, module: &proc_macro2::TokenStream) -> proc_macro2::TokenStream {
        self.depend
            .as_ref()
            .expect("dependency parameter")
            .expression(module)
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

/// Read the optional `module = "..."` argument of `#[commands]`. The
/// default remains `module_path!()`, while an explicit module is useful for
/// an app whose public IR uses a stable Python-compatible name.
fn commands_module(attribute: TokenStream) -> Result<Option<LitStr>, Error> {
    let arguments = syn::parse::<AppAttribute>(attribute)?.0;
    let mut module = None;
    for argument in arguments {
        match argument {
            Meta::NameValue(named) if named.path.is_ident("module") => {
                module = Some(lit_string(&named.value)?);
            }
            Meta::NameValue(named) => return Err(unknown_argument(&named.path)),
            Meta::Path(path) => return Err(unknown_argument(&path)),
            Meta::List(list) => return Err(unknown_argument(&list.path)),
        }
    }
    Ok(module)
}

/// The non-command declarations a `#[commands]` block can contribute.
enum BodyDeclaration {
    Before { planned: bool },
    After { planned: bool },
    Provider,
    Renderer(LitStr),
}

fn body_declaration(attribute: &Attribute) -> Result<BodyDeclaration, Error> {
    let before = attribute.path().is_ident("before");
    let after = attribute.path().is_ident("after");
    if before || after {
        let mut planned = false;
        if !matches!(&attribute.meta, Meta::Path(_)) {
            attribute.parse_nested_meta(|meta| {
                if meta.path.is_ident("plan") {
                    planned = true;
                    Ok(())
                } else {
                    Err(unknown_argument(&meta.path))
                }
            })?;
        }
        return Ok(if before {
            BodyDeclaration::Before { planned }
        } else {
            BodyDeclaration::After { planned }
        });
    }
    if attribute.path().is_ident("provider") {
        if !matches!(&attribute.meta, Meta::Path(_)) {
            return Err(Error::new(
                attribute.path().span(),
                "a provider declaration takes no arguments",
            ));
        }
        return Ok(BodyDeclaration::Provider);
    }
    if attribute.path().is_ident("renderer") {
        let Meta::List(list) = &attribute.meta else {
            return Err(Error::new(
                attribute.path().span(),
                "a renderer declaration needs a type name, for example #[renderer(\"Invoice\")]",
            ));
        };
        let name = syn::parse2::<LitStr>(list.tokens.clone())?;
        return Ok(BodyDeclaration::Renderer(name));
    }
    Err(Error::new(
        attribute.path().span(),
        "unknown command-block declaration",
    ))
}

/// Call a hook/provider/renderer method from its generated builder closure.
/// Hooks and providers receive the args map; planned hooks also receive the
/// invocation's plan. The method remains an ordinary async inherent method.
fn body_call(function: &syn::ImplItemFn, planned: bool) -> Result<proc_macro2::TokenStream, Error> {
    let signature = &function.sig;
    if signature.asyncness.is_none() {
        return Err(Error::new(
            signature.ident.span(),
            "a command-block body is `async`",
        ));
    }
    if !signature.generics.params.is_empty() || signature.generics.where_clause.is_some() {
        return Err(Error::new(
            signature.ident.span(),
            "a command-block body takes no generics",
        ));
    }
    let mut has_receiver = false;
    let mut typed = 0;
    for input in &signature.inputs {
        match input {
            FnArg::Receiver(receiver) => {
                if !matches!(receiver.kind, ReceiverKind::Reference(..)) {
                    return Err(Error::new(
                        receiver.span(),
                        "a command-block body takes `&self` or no receiver",
                    ));
                }
                has_receiver = true;
            }
            FnArg::Typed(_) => typed += 1,
        }
    }
    let expected = if planned { 2 } else { 1 };
    if typed != expected {
        return Err(Error::new(
            signature.ident.span(),
            format!(
                "a {} body takes {} host argument(s), found {typed}",
                if planned { "planned" } else { "plain" },
                expected
            ),
        ));
    }
    let arguments = if planned {
        quote!(__plan, __args)
    } else {
        quote!(__args)
    };
    let function_name = &signature.ident;
    Ok(if has_receiver {
        quote!({
            let __narthex_self = Self {};
            __narthex_self.#function_name(#arguments).await
        })
    } else {
        quote!(Self::#function_name(#arguments).await)
    })
}

/// One builder method and its arguments, ready for the `Commands` impl to
/// chain onto the builder supplied by `#[app]`.
struct BodyExpansion {
    method: Ident,
    arguments: proc_macro2::TokenStream,
}

fn declare_body(
    function: &syn::ImplItemFn,
    attribute: &Attribute,
    module: &proc_macro2::TokenStream,
) -> Result<BodyExpansion, Error> {
    let declaration = body_declaration(attribute)?;
    let planned = matches!(
        &declaration,
        BodyDeclaration::Before { planned: true } | BodyDeclaration::After { planned: true }
    );
    let call = body_call(function, planned)?;
    let span = function.sig.ident.span();
    let qualname = LitStr::new(&function.sig.ident.to_string(), span);
    // The declaration's own file and line, not this crate's: the built-in
    // macros answer with the span they are expanded under (task-97).
    let file = quote_spanned!(span=> file!());
    let line = quote_spanned!(span=> line!());
    let (method, arguments) = match declaration {
        BodyDeclaration::Before { planned: false } => (
            "before_at",
            quote!(#module, #qualname, #file, #line, |__args| async move { #call }),
        ),
        BodyDeclaration::Before { planned: true } => (
            "before_plan_at",
            quote!(#module, #qualname, #file, #line, |__plan, __args| async move { #call }),
        ),
        BodyDeclaration::After { planned: false } => (
            "after_at",
            quote!(#module, #qualname, #file, #line, |__args| async move { #call }),
        ),
        BodyDeclaration::After { planned: true } => (
            "after_plan_at",
            quote!(#module, #qualname, #file, #line, |__plan, __args| async move { #call }),
        ),
        BodyDeclaration::Provider => (
            "provider",
            quote!(
                #module,
                #qualname,
                ::narthex::Provider::new(|__args| async move { #call })
            ),
        ),
        BodyDeclaration::Renderer(name) => (
            "renderer_at",
            quote!(#name, #module, #qualname, #file, #line, |__args| async move { #call }),
        ),
    };
    Ok(BodyExpansion {
        method: Ident::new(method, Span::call_site()),
        arguments,
    })
}

/// Take all declaration marks with one of the supplied names.
fn take_declaration_marks(attributes: &mut Vec<Attribute>, names: &[&str]) -> Vec<Attribute> {
    let mut marks = Vec::new();
    for name in names {
        while let Some(mark) = take_attr(attributes, name) {
            marks.push(mark);
        }
    }
    marks
}

/// `#[commands]`: the inherent impl keeps its functions — declaration and
/// parameter marks are read, never seen by the compiler — and the block
/// becomes the `narthex::Commands` impl `#[app(..., commands)]` chains onto.
#[proc_macro_attribute]
pub fn commands(attribute: TokenStream, item: TokenStream) -> TokenStream {
    let module = match commands_module(attribute) {
        Ok(module) => module
            .map(|module| quote!(#module))
            .unwrap_or_else(|| quote!(module_path!())),
        Err(error) => return error.to_compile_error().into(),
    };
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

    let mut chain = quote!(builder);
    let mut items = std::mem::take(&mut implementation.items);
    for item in &mut items {
        let ImplItem::Fn(function) = item else {
            continue;
        };
        let mut marks = take_declaration_marks(
            &mut function.attrs,
            &["command", "before", "after", "provider", "renderer"],
        );
        if marks.len() > 1 {
            return refuse(
                "a command-block method takes one declaration mark",
                marks[1].path().span(),
            );
        }
        if let Some(mark) = marks.pop() {
            if mark.path().is_ident("command") {
                match declare_command(function, &mark, &module) {
                    Ok(declaration) => chain = quote!(#chain.command(#declaration)),
                    Err(error) => return error.to_compile_error().into(),
                }
            } else {
                match declare_body(function, &mark, &module) {
                    Ok(expansion) => {
                        let method = expansion.method;
                        let arguments = expansion.arguments;
                        chain = quote!(#chain.#method(#arguments));
                    }
                    Err(error) => return error.to_compile_error().into(),
                }
            }
            strip_marks(function);
        } else if let Some(offender) = first_marked_parameter(function) {
            return refuse(
                format!(
                    "`{}` needs a command or body declaration to read its parameters",
                    function.sig.ident
                ),
                offender,
            );
        }
    }
    implementation.items = items;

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
    for name in ["command", "before", "after", "provider", "renderer"] {
        while take_attr(&mut function.attrs, name).is_some() {}
    }
    for input in &mut function.sig.inputs {
        if let FnArg::Typed(parameter) = input {
            for name in ["option", "argument", "depend"] {
                while take_attr(&mut parameter.attrs, name).is_some() {}
            }
            if let Pat::Ident(pattern) = &mut *parameter.pat {
                for name in ["option", "argument", "depend"] {
                    while take_attr(&mut pattern.attrs, name).is_some() {}
                }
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
            if marking(attribute).is_some() || attribute.path().is_ident("depend") {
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

/// `#[depend]` is read by the enclosing `#[commands]` block, like the
/// parameter marks above. This fallback gives an author a useful error if the
/// marker is used without that block.
#[proc_macro_attribute]
pub fn depend(_attribute: TokenStream, _item: TokenStream) -> TokenStream {
    refuse(
        "`#[depend]` marks a parameter of a command inside `#[commands]`",
        Span::call_site(),
    )
}

/// The app-level declaration marks are consumed by `#[commands]`; these
/// fallbacks keep misuse at the author's code rather than a compiler's
/// unknown-attribute error.
#[proc_macro_attribute]
pub fn before(_attribute: TokenStream, _item: TokenStream) -> TokenStream {
    refuse(
        "`#[before]` belongs inside a `#[commands] impl` block",
        Span::call_site(),
    )
}

#[proc_macro_attribute]
pub fn after(_attribute: TokenStream, _item: TokenStream) -> TokenStream {
    refuse(
        "`#[after]` belongs inside a `#[commands] impl` block",
        Span::call_site(),
    )
}

#[proc_macro_attribute]
pub fn provider(_attribute: TokenStream, _item: TokenStream) -> TokenStream {
    refuse(
        "`#[provider]` belongs inside a `#[commands] impl` block",
        Span::call_site(),
    )
}

#[proc_macro_attribute]
pub fn renderer(_attribute: TokenStream, _item: TokenStream) -> TokenStream {
    refuse(
        "`#[renderer]` belongs inside a `#[commands] impl` block",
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

// ---------------------------------------------------------------------------
// #[settings]
// ---------------------------------------------------------------------------

/// What `#[settings(...)]` carries: the model's name, its file format and the
/// file the `global` scope reads.
struct SettingsArguments {
    name: Option<LitStr>,
    format: Option<LitStr>,
    global: Option<LitStr>,
}

/// The raw `#[settings(...)]` argument list, as `syn::parse` reads it.
struct SettingsAttribute(Punctuated<Meta, Token![,]>);

impl syn::parse::Parse for SettingsAttribute {
    fn parse(input: syn::parse::ParseStream) -> syn::Result<Self> {
        Punctuated::<Meta, Token![,]>::parse_terminated(input).map(SettingsAttribute)
    }
}

impl SettingsArguments {
    fn parse(attribute: TokenStream) -> Result<Self, Error> {
        let arguments = syn::parse::<SettingsAttribute>(attribute)?.0;
        let mut parsed = SettingsArguments {
            name: None,
            format: None,
            global: None,
        };
        for argument in arguments {
            match argument {
                Meta::NameValue(named) => {
                    if named.path.is_ident("name") {
                        parsed.name = Some(lit_string(&named.value)?);
                    } else if named.path.is_ident("format") {
                        parsed.format = Some(lit_string(&named.value)?);
                    } else if named.path.is_ident("global") {
                        parsed.global = Some(lit_string(&named.value)?);
                    } else {
                        return Err(unknown_argument(&named.path));
                    }
                }
                Meta::Path(path) => {
                    return Err(Error::new(
                        path.span(),
                        "expected `name = \"...\"`, `format = \"...\"` or `global = \"...\"`",
                    ));
                }
                Meta::List(list) => return Err(unknown_argument(&list.path)),
            }
        }
        Ok(parsed)
    }
}

/// What one `#[setting(...)]` field carries: its initial value, whether it is
/// secret, and what it is for.
#[derive(Default)]
struct FieldArguments {
    default: Option<Expr>,
    secret: bool,
    help: Option<LitStr>,
}

impl FieldArguments {
    fn parse(attribute: &Attribute) -> Result<Self, Error> {
        let mut parsed = FieldArguments::default();
        let arguments = attribute
            .parse_args_with(Punctuated::<Meta, Token![,]>::parse_terminated)
            .unwrap_or_default();
        for argument in arguments {
            match argument {
                Meta::NameValue(named) if named.path.is_ident("default") => {
                    parsed.default = Some(named.value);
                }
                Meta::NameValue(named) if named.path.is_ident("help") => {
                    parsed.help = Some(lit_string(&named.value)?);
                }
                Meta::Path(path) if path.is_ident("secret") => parsed.secret = true,
                other => {
                    return Err(Error::new(
                        other.span(),
                        "a `#[setting]` takes `default = ...`, `secret` or `help = \"...\"`",
                    ));
                }
            }
        }
        Ok(parsed)
    }
}

/// The IR type text of a setting's Rust type: `bool`, an integer, a float, a
/// string, a path, or a `Vec` of one of those.
fn setting_type(ty: &Type) -> Result<String, Error> {
    let Type::Path(path) = ty else {
        return Err(Error::new(
            ty.span(),
            "a setting is owned: `String`, not `&str`",
        ));
    };
    let Some(segment) = path.path.segments.last() else {
        return Err(Error::new(ty.span(), "a setting needs a type"));
    };
    let name = segment.ident.to_string();
    let text = match name.as_str() {
        "bool" => "bool".to_string(),
        "i8" | "i16" | "i32" | "i64" | "isize" | "u8" | "u16" | "u32" | "u64" | "usize" => {
            "int".to_string()
        }
        "f32" | "f64" => "float".to_string(),
        "String" | "str" => "str".to_string(),
        "PathBuf" | "Path" => "Path".to_string(),
        "Vec" => {
            let PathArguments::AngleBracketed(arguments) = &segment.arguments else {
                return Err(Error::new(
                    ty.span(),
                    "`Vec` needs its item type: `Vec<String>`",
                ));
            };
            let Some(syn::GenericArgument::Type(item)) = arguments.args.first() else {
                return Err(Error::new(ty.span(), "`Vec` needs a type, not a lifetime"));
            };
            format!("list[{}]", setting_type(item)?)
        }
        other => {
            return Err(Error::new(
                ty.span(),
                format!(
                    "`{other}` is not a settings type; a setting is `bool`, an integer, a float, \
                     `String`, `PathBuf` or a `Vec` of one of those"
                ),
            ));
        }
    };
    Ok(text)
}

/// The first line of a field's doc comment: what the setting is for, unless
/// `help` says it another way.
fn doc_help(attributes: &[Attribute]) -> Option<String> {
    for attribute in attributes {
        if !attribute.path().is_ident("doc") {
            continue;
        }
        let Meta::NameValue(named) = &attribute.meta else {
            continue;
        };
        let Expr::Lit(ExprLit {
            lit: Lit::Str(text),
            ..
        }) = &named.value
        else {
            continue;
        };
        let line = text.value().trim().to_string();
        if !line.is_empty() {
            return Some(line);
        }
    }
    None
}

/// `#[settings]`: a struct becomes the typed settings model of an app.
///
/// Every field is one setting, in the order it is declared: `#[setting(default
/// = ..., secret, help = "...")]` says how it starts, whether it may be
/// printed, and what it is for (a doc comment is the help when the attribute
/// says nothing). The expansion is builder calls -- `Settings::new(..)` with one
/// `Setting::new(name, type)` per field -- so the same model can be spelled by
/// hand, and `#[settings]` adds the typed reading of it: `load(host, app)` is
/// the merged model as this struct.
#[proc_macro_attribute]
pub fn settings(attribute: TokenStream, item: TokenStream) -> TokenStream {
    let arguments = match SettingsArguments::parse(attribute) {
        Ok(arguments) => arguments,
        Err(error) => return error.to_compile_error().into(),
    };
    let mut structure = parse_macro_input!(item as ItemStruct);
    if !structure.generics.params.is_empty() || structure.generics.where_clause.is_some() {
        return refuse("a settings model takes no generics", structure.ident.span());
    }
    let Fields::Named(fields) = &mut structure.fields else {
        return refuse(
            "a settings model has named fields: one setting each",
            structure.ident.span(),
        );
    };

    let mut declarations = Vec::with_capacity(fields.named.len());
    let mut readers = Vec::with_capacity(fields.named.len());
    for field in fields.named.iter_mut() {
        let Some(ident) = field.ident.clone() else {
            continue;
        };
        let Some(kind) = take_attr(&mut field.attrs, "setting") else {
            return refuse(
                format!("`{ident}` needs a `#[setting(...)]`: every field is a setting"),
                ident.span(),
            );
        };
        let declared = match FieldArguments::parse(&kind) {
            Ok(declared) => declared,
            Err(error) => return error.to_compile_error().into(),
        };
        let text = match setting_type(&field.ty) {
            Ok(text) => text,
            Err(error) => return error.to_compile_error().into(),
        };
        let name = ident.to_string();
        let help = match declared.help {
            Some(help) => Some(help),
            None => doc_help(&field.attrs).map(|text| LitStr::new(&text, ident.span())),
        };
        let mut chain = quote!(::narthex::settings::Setting::new(#name, #text));
        if let Some(default) = &declared.default {
            chain = quote! { #chain.default(::narthex::serde_json::json!(#default)) };
        }
        if declared.secret {
            chain = quote! { #chain.secret() };
        }
        if let Some(help) = help {
            chain = quote! { #chain.help(#help) };
        }
        let setting = quote! { .setting(#chain) };
        declarations.push(setting);
        readers.push(quote! {
            #ident: match merged.get(#name) {
                Some(value) => ::narthex::serde_json::from_value(value.clone()).map_err(|error| {
                    ::narthex::failures::Failure::internal(format!(
                        "setting {:?} cannot be read as {}: {}",
                        #name, #text, error,
                    ))
                })?,
                None => return Err(::narthex::failures::Failure::internal(format!(
                    "missing required setting {:?}",
                    #name,
                ))),
            },
        });
    }

    let ident = &structure.ident;
    let name = match arguments.name {
        Some(name) => quote!(#name),
        None => {
            let default = ident.to_string();
            quote!(#default)
        }
    };
    let format = match arguments.format {
        Some(format) => quote!(.format(#format)),
        None => quote!(.format("toml")),
    };
    let global = match arguments.global {
        Some(global) => quote!(.global_path(#global)),
        None => quote!(),
    };
    quote! {
        #structure

        impl #ident {
            /// The model this struct declares: one setting per field, in the
            /// order they are written.
            pub fn settings() -> ::narthex::settings::Settings {
                ::narthex::settings::Settings::new(#name)
                    #format
                    #global
                    #(#declarations)*
            }

            /// The merged model, read as this struct: the same layers in the
            /// same order the command line reads, and the same refusals.
            pub fn load(
                host: &dyn ::narthex::host::Host,
                app: &str,
            ) -> ::std::result::Result<Self, ::narthex::failures::Failure> {
                let merged = Self::settings().merge(
                    app,
                    &host.environment(),
                    &host
                        .working_directory()
                        .unwrap_or_else(|| ::std::path::PathBuf::from(".")),
                    &host.overrides(),
                )?;
                Ok(Self {
                    #(#readers)*
                })
            }
        }
    }
    .into()
}
