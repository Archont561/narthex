---
id: doc-14
title: Python authoring, with an HTTP surface
type: specification
created_date: '2026-12-03T23:04:30Z'
updated_date: '2026-12-03T23:19:17Z'
---

# Python authoring, with an HTTP surface

> Moved from the workspace root on 2026-12-03; see the design notes index (doc-1) for the other notes.

Design note: the Python API as the primary authoring experience, with the same declarations reachable from the CLI, REST, SSE, WebSocket and MCP. The runtime is the Rust core from doc-13 (One Rust runtime, three authoring experiences); the framework is called `narthex`.

---

## 1. The idea

A command is a typed async function. It returns data. Two things are decided around it:

- **The renderer decides the representation** — table, JSON, CSV, HTML — chosen by `--format` on the CLI and by `Accept` or `?format=` over HTTP.
- **The transport decides how interaction works** — what `ctx.confirm` means, where progress goes, how cancellation arrives.

Everything else is shared: validation, dependency injection, loaders, settings, policy, errors, exit codes and status codes.

| Declaration | CLI | REST | SSE | WebSocket | MCP |
| --- | --- | --- | --- | --- | --- |
| `users list --limit 20` | table on a TTY, JSON when piped | `GET /users?limit=20` | — | — | tool call |
| `users get 123` | row | `GET /users/123` | — | — | tool call |
| `users create --name ada` | prompts for what is missing | `POST /users` | — | — | tool call |
| `users delete 123` | confirm prompt or `--yes` | `DELETE /users/123` + `X-Confirm` | — | prompt frame | elicitation or refusal |
| `events` (async iterator) | `--format jsonl` to stdout | — | `text/event-stream` | frames | progress notifications |

---

## 2. The Python API

### 2.1 Application and routing

```python
# myapp/app.py
from narthex import App, HttpConfig
from myapp.config import Settings

app = App(
    name="myapp",
    version="1.0.0",
    commands="myapp.commands",
    config=Settings,
    http=HttpConfig(prefix="/v1", style="rest", expose="opt-in"),
)
```

Both layouts work, and can be mixed:

```text
commands/
├── users.py            # several @command functions: users list, users get
├── projects/
│   ├── _scope.py       # group dependencies, middleware, settings
│   ├── list.py         # one @command function: projects list
│   └── deploy.py
└── events.py
```

In a leaf module the command name comes from the path, so the function can be called `main`. In a module with several commands the function names are the leaf names.

### 2.2 A command

```python
# myapp/commands/users/list.py
from typing import Annotated
from narthex import Context, Depends, Option, command
from myapp.models import User
from myapp.services.users import UserService

@command(renderer="table", columns=["id", "name", "email"], http="rest")
async def main(
    ctx: Context,
    service: UserService = Depends(),
    active: bool = True,
    limit: Annotated[int, Option(ge=1, le=100)] = 20,
) -> list[User]:
    """List users."""
    return await service.list(active=active, limit=limit)
```

`@command` registers metadata and returns the function unchanged, so a unit test is a plain call:

```python
users = await main(ctx=test_ctx, service=FakeUserService(), active=True, limit=5)
```

The runtime always calls handlers with keyword arguments. Author signatures as **context, injected dependencies, user parameters** — Python forbids a parameter without a default after one with a default, so if ordering gets awkward use `Annotated[UserService, Depends()]` or make the injected parameters keyword-only.

### 2.3 Parameter kinds

| In the signature | CLI | HTTP |
| --- | --- | --- |
| `ctx: Context` | injected | injected |
| `service: UserService = Depends()` | injected | injected |
| `user_id: int` (no default) | positional argument | path segment |
| `limit: int = 20` | option `--limit` | query (GET) or body field (POST) |
| `Annotated[int, Option(...)]` | option, with metadata | same, plus `http=Header("X-…")` |
| `Annotated[Path, Argument(exists=True)]` | positional, with checks | path segment |
| `tags: list[str] = []` | `--tags a --tags b` | `?tags=a&tags=b` or `["a","b"]` |
| `token: Secret[str]` | hidden from help and provenance | never bound to a query string |

Metadata vocabulary: `Option(short, help, env, choices, ge, le, pattern, negatable, hidden, deprecated, http=…)`, `Argument(...)`, `Depends(...)`, `Secret`, `Http(...)`.

### 2.4 Context

```python
ctx.app, ctx.command, ctx.scope, ctx.config, ctx.env, ctx.logger, ctx.paths, ctx.cache
ctx.console, ctx.progress, ctx.cancel, ctx.state, ctx.metadata
ctx.transport        # "cli" | "http" | "sse" | "ws" | "mcp"
ctx.auth             # Principal | None
ctx.request          # HTTP only: method, path, headers, client, request_id
ctx.response         # HTTP only: status, headers (a no-op sink on the CLI)
ctx.provenance       # where each value came from, without the value

await ctx.confirm("Delete?"); await ctx.prompt("Name"); await ctx.select("Env", choices=[...])
ctx.print("done"); ctx.fail("Deployment failed", code="DEPLOY_FAILED")
ctx.require(UserService); await ctx.resolve(UserService)
```

### 2.5 Dependencies, loaders, renderers, middleware

```python
@scope.provide
async def user_service(ctx: Context) -> AsyncIterator[UserService]:
    async with UserService(database=ctx.require(Database)) as service:
        yield service
```

The core owns the graph — resolution order, scopes, caching, LIFO cleanup — and calls these bodies. Lazy by contract: `--help`, usage errors, `openapi.json` and 404s never construct anything.

```python
@loader(cache=Cache(ttl=60, http="public"), timeout=5, retry=3)
async def user_loader(user_id: int, service: UserService = Depends()) -> User: ...

@command(http="rest")
async def get(user: Annotated[User, Depends(user_loader)]) -> User: ...
```

The loader's cache policy is cross-surface: an in-process cache on the CLI, `Cache-Control` and `ETag` over HTTP with `If-None-Match` → `304`.

```python
@renderer("html", media_type="text/html")
def render_html(users: list[User], cx: RenderContext) -> Rendered:
    return Rendered(render_template("users.html", users=users))
```

```python
@middleware
async def audit(ctx: Context, next):
    ctx.logger.info("running", command=ctx.command.path, transport=ctx.transport)
    return await next()
```

### 2.6 Errors, effects, auth

```python
class UserNotFound(NarthexError):
    code = "USER_NOT_FOUND"
    exit_code = 4
    status = 404

@command(effects="destructive", requires="admin")
async def delete(user_id: int, ctx: Context, service: UserService = Depends()) -> None:
    await ctx.confirm(f"Delete user {user_id}?")
    await service.delete(user_id)
```

One declaration drives the exit code on the CLI and the status code over HTTP.

### 2.7 Sharp edges to design around

- **Annotation resolution.** `get_type_hints` evaluates string annotations, so types imported only under `if TYPE_CHECKING` fail at import. Either import them for real, or build the manifest in CI where they resolve. `from __future__ import annotations` is fine as long as names are in module globals.
- **Reflection cost.** Introspection of a large tree is 10–100 ms. Cache it in the manifest and import leaf modules lazily.
- **No `*args` or `**kwargs`.** The signature is the interface; variadics have no schema.
- **Decorator order.** `@command` must be outermost so it sees the final signature.
- **Typing.** Injected parameters are annotated with the concrete class, so mypy checks handler bodies normally.

---

## 3. The HTTP surface

### 3.1 Turning it on

Exposure is opt-in per command (`http=True`, `http="rest"`, `http=Http(...)`) unless the app sets `expose="all"`. `http=False` hides a command; `expose=["http"]` makes it HTTP-only (health checks, webhooks).

```bash
myapp serve --host 0.0.0.0 --port 8080
myapp openapi --format yaml > openapi.yaml
myapp asyncapi --format yaml > asyncapi.yaml
```

### 3.2 Route conventions

Two styles, chosen per app, group or command.

**`rpc` (default, literal):** the command path is the URL. Positional parameters become path segments in order; options are query parameters for safe methods and JSON body fields for unsafe ones.

```text
myapp users get 123            → GET  /users/get/123
myapp users create --name ada  → POST /users/create      {"name": "ada"}
```

**`rest`:** a small verb table maps leaves to methods and resource paths.

| Leaf | Method | Path |
| --- | --- | --- |
| `list`, `index` | GET | `/users` |
| `get`, `show` | GET | `/users/{user_id}` |
| `create`, `add` | POST | `/users` |
| `update`, `edit` | PATCH | `/users/{user_id}` |
| `delete`, `remove` | DELETE | `/users/{user_id}` |
| anything else | POST | `/users/deploy` |

Explicit override for the exceptions:

```python
@command(http=Http(method="GET", path="/users/{user_id}/audit", status=200))
```

### 3.3 Content negotiation

Renderers declare media types; the core picks one:

1. `?format=csv` (same names as `--format`)
2. `Accept` with q-values
3. default `json`

Unsupported combinations return `406`. TTY-only renderers such as `rich` are never selected over HTTP. `?fields=`, `?sort=`, `?filter=` and `?limit=` are the same table-query options the CLI exposes, applied by the core before rendering. `Vary: Accept` is always set.

### 3.4 Streaming

A command whose return annotation is `AsyncIterator[T]` is a streaming command.

```python
@command(http="rest")
async def events(ctx: Context, since: datetime | None = None) -> AsyncIterator[Event]:
    """Stream events."""
    async for event in ctx.require(EventBus).subscribe(since):
        yield event
```

- **CLI:** items go to stdout as they arrive (`--format jsonl` by default when piped); Ctrl-C trips cancellation.
- **SSE:** `Accept: text/event-stream` (or `?stream=1`). Each item is one `data:` frame; `Event(name=…, data=…)` sets `event:`; `id:` supports `Last-Event-ID` resume; keep-alive comments every 15 s; `X-Accel-Buffering: no`. An error after the headers are sent becomes an `event: error` frame, because the status is already `200`.
- **WebSocket:** `ws://…/events`. Frames are `{"type": "item" | "progress" | "prompt" | "error" | "done", …}`. Prompts are answered with `{"type": "answer", "id": …}`; `{"type": "cancel"}` or a close trips `ctx.cancel`. Backpressure uses a bounded channel per connection.

### 3.5 Interaction primitives per transport

This is where the interaction policy earns its keep. One `Policy.resolve(request, capabilities)` decides each of these, and a refusal is a typed error, never a silent downgrade.

| Primitive | CLI on a TTY | CLI piped | REST | SSE | WebSocket |
| --- | --- | --- | --- | --- | --- |
| `ctx.confirm` | prompt | fail unless `--yes` | `409 CONFIRMATION_REQUIRED` unless `X-Confirm` or a token | fail | prompt frame |
| `ctx.prompt` / `select` | prompt | fail unless supplied | `400 INPUT_REQUIRED` | fail | prompt frame |
| `ctx.progress` | bar on stderr | silent | dropped | `event: progress` | progress frame |
| `ctx.print` | stderr | stderr | server log | `event: log` | log frame |
| `ctx.cancel` | Ctrl-C | SIGTERM | client disconnect | client disconnect | close frame |

**Confirmation tokens for REST.** The first `DELETE /users/123` returns:

```json
{ "code": "CONFIRMATION_REQUIRED", "message": "Delete user 123?",
  "confirmation": { "token": "c_9f2…", "expires_in": 300,
                    "retry_with": { "header": "X-Confirm-Token", "value": "c_9f2…" } } }
```

The token is an HMAC over command, input hash, principal and expiry, so no server state is needed. `X-Confirm: yes` is the simple form for scripts.

### 3.6 Errors, pagination, caching, deprecation

| `Failure.kind` / code | Exit | Status |
| --- | --- | --- |
| usage (unparseable) | 2 | 400 |
| validation | 2 | 422 |
| auth | 3 | 401 / 403 |
| not found | 4 | 404 |
| conflict, confirmation required | 5 | 409 |
| rate limited | 6 | 429 + `Retry-After` |
| cancelled | 130 | 499 (client closed) |
| execution | 1 | 500 |

All of them share one body schema: `{"code", "message", "hint", "details", "request_id"}`. Clients key off `code`, not status.

- **Pagination:** return `Page[T]` (`items`, `next_cursor`); `?limit=&cursor=` in, `Link: <…>; rel="next"` out. On the CLI, `--all` walks the pages and streams.
- **Idempotency:** `Idempotency-Key` header or `--idempotency-key`; commands marked `idempotent=True` replay the stored result with `Idempotent-Replayed: true`.
- **Deprecation:** `@command(deprecated="use users search", removed_in="2.0")` warns on stderr, prints `Deprecation` and `Sunset` headers, and marks the operation `deprecated` in OpenAPI.
- **Caching:** from loader policy, as above.

### 3.7 OpenAPI and AsyncAPI

Both are pure functions of the IR, so they cannot drift from the routes:

```bash
myapp openapi --format json     # served at /openapi.json
myapp asyncapi --format yaml
```

- OpenAPI 3.1: `operationId` from the command path, tags from groups, summaries from docstrings, `parameters` for path and query, `requestBody` for unsafe methods, response schemas from return annotations, the shared failure schema for errors, `security` from `requires`, `text/event-stream` for streaming commands, and an `x-renderers` extension listing the formats each operation can produce.
- OpenAPI cannot describe WebSockets. Emit AsyncAPI 3.0 for those, plus a minimal `x-websocket` extension so the endpoint is discoverable in the OpenAPI document.

### 3.8 Security defaults

Exposing a CLI over HTTP changes the threat model, so the defaults must be conservative:

- Nothing is exposed unless the command or app opts in.
- Secret parameters are never bound to query strings; they must arrive in a body or header.
- `effects="destructive"` requires confirmation on every transport.
- Per-command auth (`requires=`), rate limits, body-size limits and request deadlines are declared once and enforced by the core.
- `--filter` and `--sort` operate on the returned data, never as a pass-through to a database.
- Audit records carry command, principal, transport, provenance and result code — never values.

---

## 4. How this maps onto the Rust core

### 4.1 IR additions

```json
"http": {
  "expose": true, "style": "rest", "method": "GET", "path": "/users/{user_id}",
  "status": 200, "params": { "user_id": "path", "limit": "query" },
  "stream": ["sse", "ws"], "security": ["admin"], "cache": "public, max-age=60"
}
```

### 4.2 One invocation API, five transports

```rust
pub struct Invocation {
    pub command: CommandId,
    pub input: Value,
    pub transport: Transport,                 // Cli | Rest | Sse | Ws | Mcp
    pub principal: Option<Principal>,
    pub confirmation: Confirmation,           // PreAuthorized | Token | Interactive
    pub idempotency_key: Option<String>,
    pub render: RenderRequest,                // format, fields, sort, filter
}

pub enum Event { Item(Value), Progress(Progress), Prompt(Question), Diagnostic(Diagnostic), Done(Result<Value, Failure>) }

pub trait Sink { async fn send(&mut self, event: Event) -> Result<()>; }
```

The pipeline is `core.invoke(invocation, host, sink)`. Each transport is a small adapter:

| Transport | Builds the invocation from | Sink writes |
| --- | --- | --- |
| CLI | argv, env, config | rendered items to stdout, diagnostics to stderr |
| REST | path, query, body, headers | buffers the result, renders one response |
| SSE | same as REST | `data:` frames |
| WebSocket | handshake headers and first message | frames; prompts read from the socket |
| MCP | JSON-RPC params | tool results and progress notifications |

The interaction policy, DI, loaders, renderers, errors and exit/status mapping exist once, in the core.

### 4.3 Two server adapters

| | ASGI adapter (recommended first) | Rust server (axum) |
| --- | --- | --- |
| Start | `uvicorn myapp.asgi:app`, or mount into an existing FastAPI app | `myapp serve` |
| Pipeline | core invoked as an awaitable from the ASGI loop | core-owned on Tokio |
| Ecosystem | full ASGI middleware, auth libraries, serverless | none of Python's web ecosystem |
| Concurrency | one event loop per process, as with any ASGI app | same; Python handlers still run on the asyncio loop |
| Single binary | no | only with an embedded CPython directory |

The ASGI adapter is roughly: scope → `Invocation`, `receive`/`send` → `Sink`. Mounting is the pragmatic path for teams that already run FastAPI — the CLI and the API stay one declaration, and the existing app keeps its middleware.

---

## 5. Testing

```python
from narthex.testing import TestClient, assert_parity, run

result = run(app, ["users", "list", "--limit", "5"])          # CLI: exit code, stdout, stderr
client = TestClient(app)                                        # HTTP in-process, no sockets
response = client.get("/v1/users", params={"limit": 5}, headers={"Accept": "text/csv"})
events = await client.sse("/v1/events").collect(timeout=2)
async with client.ws("/v1/events") as ws:
    await ws.send_json({"type": "cancel"})

assert_parity(app, "users.list", {"limit": 5}, transports=["cli", "http", "ws"])
```

Inherited contract tests: every route appears in OpenAPI; every error has the shared schema; destructive commands without confirmation return `409`; secret parameters never appear in a query string; no stack traces leak; CLI and HTTP return the same data for the same input.

---

## 6. Risks and limits

1. **The value is consistency, not speed.** Over HTTP the bottleneck is the Python handler. The argument for the core is that the CLI and the API cannot drift, and that help, completions and `openapi.json` come from one schema.
2. **FastAPI is the incumbent.** If the API is the only goal, FastAPI is fine. This design wins when the same operation must be a good terminal command *and* a good endpoint.
3. **Security surface.** An HTTP-exposed CLI inherits every dangerous command. Opt-in exposure, per-command auth, confirmation and rate limits are not optional.
4. **Long-lived connections.** SSE and WebSocket need heartbeats, per-connection limits, backpressure and graceful drain on SIGTERM.
5. **CPU-bound handlers.** They block the loop; the framework needs a `ctx.run_in_thread` / process-pool escape hatch.
6. **API versioning.** A breaking change to the CLI is a breaking change to the API. Use a prefix (`/v1`) and the deprecation headers from day one.
7. **Two event loops** when the Rust server hosts Python handlers. The ASGI adapter avoids the cross-thread case.

---

## 7. Incremental path

1. Python API for the CLI only: commands, DI, loaders, renderers, settings, errors. Prove the DX.
2. `openapi` generation from the IR — no server yet. It validates the IR and gives the HTTP contract.
3. REST through the ASGI adapter, `rpc` style, JSON only.
4. `rest` style, content negotiation, SSE.
5. WebSocket with prompts, confirmation tokens, AsyncAPI.
6. The Rust server, if a single-binary deployment is wanted.
