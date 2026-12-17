---
id: doc-6
title: TUI component model
type: specification
created_date: '2026-12-03T22:58:45Z'
updated_date: '2026-12-03T22:58:45Z'
---

# TUI component model

One renderer in the core (ratatui), one portable component model, and a component registry per language. A custom component is ordinary code in the author's language that returns a tree of nodes, and the core draws it. Per-language adapters are needed only for the thin bridge that calls that code. The shell is not built in each toolkit (Textual, Ink, ratatui): that costs as much as the single renderer and delivers less.

## 1. Why

| | One renderer + per-language registry | Shell per language (native toolkits) |
| --- | --- | --- |
| Screens generated from the IR (forms, tables, streams, approvals) | written once | written three times, and they drift |
| Look, keys, focus, modals | identical in every language | different per toolkit |
| Custom components | host language, limited to the node vocabulary plus escape hatches | full native toolkit |
| Headless tests | one set of cell-buffer goldens | semantic assertions per toolkit |
| Terminal edge cases (CJK width, colour depth, mouse, resize) | solved once | per toolkit |
| Browser view of the same TUI | the tree is data; community backends already stream ratatui frames to xterm.js | only where the toolkit offers it |
| Rust authors | full ratatui as a native leaf | full ratatui |
| Python and TS authors | node tree with Rich or ANSI bridges | Textual, Ink, OpenTUI |
| Build cost | a widget set and a runtime | three integrations, forever |

The promise of the framework is that one declaration behaves the same everywhere, and the TUI is part of that. ratatui is used as the drawing layer, not as the application model; the retained tree and dirty tracking sit above it.

## 2. The component model

Three tiers:

1. **View function** — stateless: `(data, area) -> Node`. This is most custom components: a bespoke display of a result type.
2. **Stateful component** — `init`, `update(msg) -> Cmd`, `view(state) -> Node`.
3. **Native leaf** — draws cells itself.

```rust
#[narthex::component(id = "users.table", for_type = UserList)]
fn users_table(data: &UserList, _area: Size) -> Node {
    ui::table()
        .column("Name", |u| ui::text(&u.name))
        .column("Role", |u| ui::text(u.role.to_string()))
        .rows(&data.items)
        .row_key(|u| u.id)
        .on_select(ui::invoke("users.get", |u| json!({ "user_id": u.id })))
        .into()
}
```

```python
@narthex.component("users.table", for_type=UserList)
def users_table(data: UserList, area: Size) -> ui.Node:
    return ui.table(
        columns=[ui.col("Name", key="name"), ui.col("Role", key="role")],
        rows=data.items,
        row_key=lambda u: u.id,
        on_select=ui.invoke("users.get", user_id=ui.selected),
    )

@narthex.screen("monitor")
class Monitor(narthex.Screen):
    def init(self, cx):
        return State(), cx.invoke("cluster.status", to=self)

    def update(self, state, msg):
        match msg:
            case ui.Item(data):   state.status = data
            case ui.Key("r"):     return cx.invoke("cluster.restart", to=self)
            case ui.Key("q"):     return cx.quit()
        return None

    def view(self, state, area):
        return ui.column(ui.gauge(state.status.load), ui.log(state.events, follow=True))
```

TypeScript gets `defineComponent({ id, forType, view })` and `defineScreen({ id, init, update, view })`, with the node builders usable as TSX through `/** @jsxImportSource @narthex/tui */`.

The node vocabulary is deliberately small:

- **Layout**: `row`, `column`, `grid`, `block`, `tabs`, `scroll`, `modal`.
- **Content**: `text`, `paragraph`, `markdown`, `code`, `table`, `list`, `tree`, `key_value`, `log`.
- **Input**: `input`, `select`, `checkbox`, `radio`.
- **Feedback**: `progress`, `gauge`, `sparkline`, `chart`.
- **IR-aware**: `form(command)`, `stream(command)`, `approvals()`, `timeline(journal)`.
- **Escape hatches**: `runs`, `canvas`, `native`.

Rules that keep components portable:

- **State lives in the host.** The core never inspects it.
- **Components never call the core directly.** They return `Cmd` values (`invoke`, `subscribe`, `tick`, `ask`, `focus`, `quit`); the core runs them and delivers results back as messages (`Item`, `Progress`, `Prompt`, `Diagnostic`, `Done`). A component can be tested by feeding it messages.
- **Trees are plain data** with stable `id`s, theme tokens instead of raw colours, and a versioned schema.
- **No I/O in `view` or `update`.** Work goes through `Cmd`; budgets are enforced at runtime and shown in the dev trace.

## 3. Who owns what

| Core (Rust, ratatui) | Host (author's language) |
| --- | --- |
| terminal, raw mode, input decoding, resize | component state and logic |
| focus graph, modal stack, global keys, command palette | the tree for dirty components |
| layout, reconciliation, buffer diff, theme | |
| standard widgets | |
| running commands, subscriptions, timers | |

The frame loop:

1. Collect input and messages.
2. Route each to the focused component's `update`.
3. Apply the returned `Cmd`s.
4. Ask the host for the trees of dirty components in one batched call.
5. Reconcile, lay out, diff, write.

A component is re-rendered only when it is dirty, so the boundary is not crossed every frame. All host calls for the UI happen on one host thread, and the core never calls into the host from a runtime worker thread.

The standard widget set should be exactly what the IR projections need plus a few generic ones. The node schema is a spec with a JSON Schema, so another renderer can implement it.

## 4. Escape hatches

- **Rust**: `ui::native(my_widget)` accepts any `ratatui_core::widgets::Widget`. Since 0.30, widget authors depend on `ratatui-core` for stability.
- **Any language**: `ui::canvas(|area, buffer| …)` draws cells directly.
- **Any language**: `ui::runs(segments)` takes styled text runs. Python authors pass Rich segments; TypeScript authors pass ANSI or chalk output. ANSI must be parsed rather than passed through, because raw escape codes show up as garbage in a cell buffer; `ansi-to-tui` is the crate that does the conversion.

A native leaf is not portable to another backend; everything else is.

## 5. Binding and registries

There are two registries:

- **Core widgets** (Rust): built-ins, plus optional Rust widget packs that register under a node name so every language can use them.
- **Host components** (per language): the view functions, stateful components and screens above.

Binding:

- **By result type**: `for_type = UserList` is used automatically whenever that type is shown, and the `v` key cycles the views registered for it.
- **By command**: `view = "users.table"` on a command.
- **Screens**: `@screen("monitor")` adds a palette entry and `myapp tui monitor`.

Registration is explicit and listed in the manifest. A new lint family `T` checks unknown ids, type mismatches, duplicate node ids, components invoking commands that are not exposed on `tui`, and interactive nodes without ids. View bindings are TUI-only; CLI renderers and HTTP media types are unaffected.

## 6. Testing

`HeadlessTUI` in the conformance suite scripts keys and asserts on two things:

- **the tree**: focus, visible text, open modal, submitted values;
- **the buffer**: cell goldens from the core renderer, identical in every language.

Parity is testable by implementing the same component in each language and comparing buffers. Component unit tests need no terminal.

## 7. The native alternative, honestly

The native toolkits are strong. Textual 8 has headless `Pilot` tests, SVG snapshots and browser serving through `textual-serve`. Ink 8 is React with Yoga layout and `ink-testing-library`. OpenTUI is a Zig core with TypeScript, React and Solid bindings. If the TUI is the product, authors should use them.

So keep two doors open:

- **TUI as a library**: `invoke`, `Sink`, policy and journal are public, so anyone can build a Textual or Ink app on top and ignore the `tui` facet.
- **Optional native backend later**: split the runtime into a backend-agnostic part (state routing, focus, commands, reconciliation) and a backend (terminal, layout, drawing). ratatui is the default backend; a Textual backend could draw the same tree with Textual widgets, with non-portable native leaves. Do this only if Python authors ask for it.

The risk to accept: Python authors will compare the generated TUI with Textual and find it less rich. The mitigations are the Rich bridge, a widget set maintained by the framework instead of by each author, and docs that say plainly that the TUI facet is for tools, not for TUI-first products.

## 8. Decisions

1. **Layout language**: ratatui constraints (length, percentage, min, fill) as the node vocabulary. Recommended.
2. **State model**: Elm-style `init/update/view` in all three languages, or React hooks for TypeScript and Elm-style for Rust and Python? Recommended: one model.
3. **Python and TS escape hatch**: cell canvas plus styled runs — enough for v1, or is a Textual backend needed at launch?
4. **Phase 1 scope**: node schema, component declarations in the IR and tree assertions, with a minimal reference renderer for goldens; no real TUI yet.
5. **Third-party widget packs**: may they extend the core vocabulary, or only the host registries?

## Sources checked on 2026-12-03

- ratatui 0.30 modular crates: <https://ratatui.rs/highlights/v030/>
- ratatui FAQ (ANSI in a cell buffer): <https://ratatui.rs/faq/>
- ansi-to-tui: <https://github.com/ratatui/ansi-to-tui>
- tui2web (ratatui frames to xterm.js): <https://github.com/randymarsh77/tui2web>
- Textual testing: <https://textual.textualize.io/guide/testing/>
- Textual on PyPI (8.2.8, textual-serve): <https://pypi.org/project/textual/>
- Ink 8: <https://github.com/vadimdemedes/ink/releases/tag/v8.0.0>
- OpenTUI: <https://github.com/anomalyco/opentui>
