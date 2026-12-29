# Antibiotic: Product Requirements Document

| | |
|---|---|
| **Product** | Antibiotic (CLI command `abx`, page extension `.abx`) |
| **One line** | ASP-style pages that compile through Blood into one native web binary, for a normal server or AWS Lambda |
| **Author and owner** | Gunesh Raj ([@GuneshRaj](https://github.com/GuneshRaj)) |
| **Status** | Version 0.1 built, 29 December 2026. See "Where things stand" |
| **Built on** | Blood `0.0.26` from `github.com/anomalyco/blood` (MIT) |
| **Visibility** | Public since 29 December 2026, on the owner's instruction |

## Where things stand

Version 0.1 works on Linux: the transpiler, runtime, server host, Lambda host and `abx` command, with 37 unit tests, 44 command tests and 93 host tests passing.

| Milestone | State |
|---|---|
| M0 Settle the unknowns | Done, except the owner's Mac |
| M1 Scanner and page model | Done |
| M2 Emitter, line maps, `abx check` | Done |
| M3 Runtime and server host | Done. nginx tested; the Caddy file is written but **not tested** |
| M4 Lambda host | Done against a stand-in for Lambda's API, on x64 and on real arm64 hardware (Linux on the owner's Mac Studio). **Not tested on AWS** |
| M5 Developer experience | `new`, `dev`, `check`, `build`, `routes`, `explain` and `doctor` done. Build errors show in the terminal, not yet in the browser |
| M6 Database, sessions, forms | Done with SQLite and a local PostgreSQL. **Not tested with Supabase** |
| M7 Hardening and real deployment | Crash recovery done; an 80-second load run, not the 1-hour one. Real AWS waits for the owner's go-ahead |
| M8 Release preparation | Repository public, MIT licence added. Contributor guide and security policy still to do |

Where this plan and the code differ, `docs/decisions.md` explains why, and the code is right. Its last section lists what version 0.1 leaves out.

How to read this: sections 1 to 4 say what and why. Sections 5 to 10 are the specification. Sections 11 to 14 are how to build, test and release it. Statements marked **[proven]** were run during preparation; the code is in `reference/`. Statements marked **[unproven]** must be tested before anything depends on them.

---

## 1. Summary

You write a page like classic ASP or PHP:

```html
<%@ page title="Orders" methods="GET" %>
<%
let min = std.num.parse_i64(Request.query("min") ?? "0") ?? 0
let rows = sql"SELECT id, customer, total FROM orders WHERE total >= $min".query_as<Order>()?
%>
<h1><%= Page.title %></h1>
<ul>
<% for o in rows { %>
  <li><%= o.customer %>: <%= o.total %></li>
<% } %>
</ul>
```

`abx build` turns every page into Blood source, and Blood compiles that into a native binary. Nothing is interpreted at run time, and no page source is on the server. The same pages build into either:

- `abx build --target server`: an HTTP server to run behind nginx, Caddy or HAProxy.
- `abx build --target lambda`: a `bootstrap` binary and zip for Lambda's `provided.al2023` runtime.

**Terminology.** Antibiotic is a *transpiler* (`.abx` to `.blood`) plus a small *runtime library* and two *hosts*. Blood does the compiling. We do not write a parser for the Blood language, a type checker or a code generator.

## 2. Goals and non-goals

### Goals

1. A page is one file, reached by its path. `site/folder_a/file_a.abx` answers `/folder_a/file_a`.
2. Code inside tags is ordinary Blood. There is no second language to learn or maintain.
3. Output is escaped correctly by default for the place it appears: text, attribute, URL or script.
4. The same site gives the same response on both hosts.
5. Errors point at the line in the `.abx` file, not the generated file.
6. Save a page and see the change in a few seconds.
7. The code can be released as a clean public repository when the owner decides.

### Non-goals for version 1

- Editing pages on a live server without rebuilding. This is the main thing given up compared with PHP.
- Running existing VBScript, JScript or PHP code.
- Client-side components, hydration or WebAssembly pages.
- TLS termination. The proxy or AWS does that.
- WebSockets, streaming responses, file uploads and Windows hosting. See the roadmap in section 14.

## 3. Should this be built? Pros, cons and alternatives

### Pros

- **One artifact.** No runtime to install, and no page source on the server.
- **Small and quick to start.** The proof Lambda zip was 1.0 MB. It started and asked for its first event in about 5 ms on a test machine, using 3.5 MB of memory **[proven, local mock, not real Lambda]**.
- **Mistakes fail at build time.** A misspelled field on a query result was refused in 0.24 seconds with a suggested correction **[proven]**.
- **Security help for free.** Blood's `html` package tracks HTML context. It escaped the same value differently in text, attributes and script, and refused a `javascript:` link **[proven]**. `sql"..."` sends values as bound parameters.
- **Page writing stays familiar.** It keeps the style of the owner's earlier JSP, PML and Go template projects.

### Cons

- **Blood is one week old and pre-alpha.** Its own README says not to use it in production and promises no backward compatibility before 1.0. Releases with breaking changes arrive every few days.
- **A crash ends the whole server.** An out-of-range index or integer overflow in one page stops the process, and every open request is lost **[proven]**. Section 8.4 deals with this.
- **TLS and cryptography are unaudited.** This matters most for outgoing HTTPS and Postgres connections. See section 9.3.
- **Known ownership-checker gaps.** Blood says it still accepts some unsafe programs.
- **Ownership rules show up in pages.** Blood is a systems language, so page authors will meet borrow errors that ASP and PHP authors never see.
- **Rebuild on every change.** PHP's edit-and-refresh becomes edit, wait a couple of seconds, refresh.

### Alternatives considered

| Option | For | Against |
|---|---|---|
| **Antibiotic on Blood** (this PRD) | The owner's goal; small native binary; strong escaping | Pre-alpha base |
| Same pages compiled to **Go** | Stable, mature TLS and Postgres drivers, already in the owner's stack | Not Blood; garbage collected |
| Same pages compiled to **Rust** | Stable, similar performance | Slower builds, harder page code |
| **`anomalyco/blood-web`** | Official | Experimental; aimed at static sites and browser islands; no ASP-style pages; its README says the HTTP host is not built |
| Interpret pages at run time | Instant edits | Not what was asked for; needs a second language implementation |

### Recommendation

Build it as an experiment and for personal or internal sites. Do not put client, banking or personal data on it until Blood drops its production warning and its TLS is audited. Keep the page parser independent of Blood, as section 6 requires, so a Go back end stays possible if Blood stalls.

## 4. Users and main stories

- **Page author** (first: the owner). "I add `site/invoice.abx`, open `/invoice`, and it works."
- **Operator.** "I copy one binary and a `public/` folder to a server, or upload one zip to Lambda."
- **Coding agent.** "I can read one short guide, write pages, and get errors I can act on."

---

## 5. Page language specification

### 5.1 Tags

| Tag | Meaning |
|---|---|
| `<% code %>` | Blood statements |
| `<%= expr %>` | Write a value, escaped for its context |
| `<%- expr %>` | Write trusted markup. The value must be of type `html.Html`; plain `str` is a compile error |
| `<%! code %>` | Declarations at file level: structs, functions, constants |
| `<%@ name key="value" %>` | Directive, processed when building |
| `<%-- text --%>` | Comment. Never reaches the output or the generated code |
| `<%%` | A literal `<%` |

Adding `-` before the closing tag (`-%>`) removes the following newline.

### 5.2 Finding the end of a tag

The scanner must understand enough Blood to skip a `%>` that is not a closing tag:

- Inside strings: `"..."`, `"""..."""` and raw strings such as `r"..."` and `r#"..."#`.
- Inside character literals such as `'"'`.
- Inside `${...}` within a string, including nested strings.
- Escapes such as `\"`.

In a `//` comment, `%>` **does** close the tag, as in classic ASP. An unclosed tag is reported at the line where it **opened**.

The throwaway transpiler in `reference/` handles only simple strings and comments. Do not copy its scanner.

### 5.3 Directives

| Directive | Purpose |
|---|---|
| `<%@ page title="" methods="GET,POST" type="html" layout="/_layout.abx" %>` | Page settings. `methods` defaults to `GET`. `type` is `html`, `json` or `text` |
| `<%@ include file="_header.abx" %>` | Insert another file at build time. It shares the page's variables |

Include rules: the path is relative to the including file, or to `site/` when it starts with `/`. Leaving `site/`, a missing file, and a cycle are build errors. Depth is limited to 16.

Unknown directives and unknown attributes are errors, not warnings.

### 5.4 Layouts

A page with `layout` is rendered first. The layout then runs with `Page.title` and `Page.body` available, where `Page.body` is `html.Html`:

```html
<!DOCTYPE html>
<html><head><title><%= Page.title %></title></head>
<body><%- Page.body %></body></html>
```

A redirect or a non-HTML response skips the layout.

### 5.5 Built-in objects

These are ordinary local variables in the page. Helper functions declared in `<%! %>` do not see them; pass them as arguments.

| Object | Members in version 1 |
|---|---|
| `Request` | `method()`, `path()`, `query(name)`, `query_all(name)`, `form(name)`, `form_all(name)`, `header(name)`, `cookie(name)`, `param(name)`, `body()`, `json<T>()`, `client_ip()`, `is_https()`, `id()` |
| `Response` | `status(code)`, `header(name, value)`, `cookie(name, value, options)`, `redirect(path)`, `json(value)`, `not_found()` |
| `Session` | `get(key)`, `set(key, value)`, `remove(key)`, `clear()` |
| `Page` | `title`, `body` (layouts only) |
| `App` | `env(name)`, `config(name)`, `is_dev()` |

Rules:

- Anything that can be absent returns `Option`, so authors write `Request.query("q") ?? ""`.
- To stop a page early, write `Response.redirect("/login"); return` with `return` on its own line or after `;` inside a block. **[proven]**
- `Response.redirect` accepts same-site paths. `redirect_external` is a separate call, so an open redirect needs a deliberate choice.
- `Response.json` discards HTML output and sets the content type.

### 5.6 Blocks split across tags

`for`, `if`, `else` and `while` may open in one tag and close in another. **[proven]** Two cases need explicit support:

1. **`else`**: `} else {` must be in one tag. `<% } %> <% else { %>` is error `ABX104`, with the fix in the message.
2. **`match`**: HTML directly between `match x {` and its first arm, or between arms, would generate invalid Blood. The scanner keeps a brace stack that records `match` openings. Whitespace there is dropped; anything else is error `ABX105`.

### 5.7 Routing

| File | URL |
|---|---|
| `site/index.abx` | `/` |
| `site/folder_a/file_a.abx` | `/folder_a/file_a` |
| `site/folder_a/index.abx` | `/folder_a/` |
| `site/user/[id].abx` | `/user/{id}`, read with `Request.param("id")` |
| `site/_header.abx` | None. A leading `_` means not routable |

- Routes are compiled in. At run time, a URL is never turned into a file path, so path traversal and source disclosure do not arise for pages.
- `extensions = true` in `abx.toml` also answers `/folder_a/file_a.abx`.
- `abx.toml` can override methods and add aliases, replacing the XML routing file used in the earlier Go project.
- Two files claiming one URL is a build error naming both.
- A wrong method returns `405` with `Allow`. `HEAD` follows `GET`.

### 5.8 Forms, cookies and sessions

- Forms: `application/x-www-form-urlencoded`. Parsing comes from Blood's `http.Form`.
- Cookies default to `HttpOnly; Secure; SameSite=Lax; Path=/`. `abx dev` drops `Secure`.
- Sessions are signed cookies, so both hosts behave the same and Lambda needs no shared store. Limit 3 KB. The contents are signed, **not encrypted**; the docs must say so plainly. Blood's signing code is unaudited.
- CSRF: requests other than `GET`, `HEAD` and `OPTIONS` that carry a session cookie must pass an `Origin` or `Sec-Fetch-Site` check. A page can opt out with `csrf="off"`.

---

## 6. Architecture

```text
 site/*.abx ─► scanner ─► page model ─► Blood emitter ─► .abx-build/gen/*.blood + line maps
                                                              │
                                 abx runtime library ─────────┤
                                                              ▼
                                                       blood check / build
                                              ┌───────────────┴───────────────┐
                                              ▼                               ▼
                                        server host                     lambda host
                                     (binary + public/)              (bootstrap + zip)
```

### 6.1 Repository layout

```text
antibiotic/
  CLAUDE.md  PRD.md  README.md  LICENSE  THIRD-PARTY-NOTICES.md
  workspace.blood
  pkg/abx_compiler/    pure: text in, Blood text + line map out. caps: []
  pkg/abx_runtime/     Request, Response, Session, Out, error pages
  pkg/abx_server/      HTTP host
  pkg/abx_lambda/      Lambda host
  apps/abx/            command-line tool
  examples/hello/  examples/orders/
  tests/golden/  tests/parity/  tests/xss/
  docs/  reference/
```

**Decision: write the tool in Blood.** Users need the Blood toolchain anyway, the project then has one language, and it tests Blood on real work. The cost is that a Blood upgrade can break the tool as well as the pages.

**Rule that keeps the exit open:** `abx_compiler` separates the *scanner and page model*, which know nothing about Blood packages, from the *emitter*. A Go emitter could then replace the Blood one.

### 6.2 The boundary with Blood

Blood's libraries will change. Therefore:

- Generated pages may name only `abx.*` types and the author's own code. They never name `http.*` or `html.*` directly, except where an author's page does.
- Each use of Blood's `http` and `html` packages lives in one adapter file per area inside `abx_runtime`, `abx_server` or `abx_lambda`.
- `toolchain: "0.0.26"` is pinned. Upgrades follow section 12.

### 6.3 Generated code

One function per page. For the page in section 1, the shape is:

```blood
namespace site.p_orders

pub fn render(mut out: abx.Out, Request: abx.Request, mut Response: abx.Response, Page: abx.PageInfo)
    needs { sql.Db, std.sys.Clock }
{
    try {
        out.lit("<h1>")
        out.val(Page.title)
        out.lit("</h1>\n<ul>\n")
        for o in rows {
            out.lit("  <li>")
            out.val(o.customer)
            out.lit("</li>\n")
        }
        out.lit("</ul>\n")
    } catch {
        _ => { Response.fail_page("orders") }
    }
}
```

Points that matter:

- **`abx.Out` wraps `html.Interpolator`**, whose public `lit` and `val` calls track context across loops and conditions **[proven]**. Do not build escaping by hand, and do not use `html.Buffer.raw_trusted`, which does **not** track context.
- **Wrapping the body in `try` with a catch-all** lets authors use `?` without declaring failure types **[proven]**. The catch-all cannot see which error it caught. Open question Q1 in section 13 covers better messages.
- **`needs`** is the full set of services enabled in `abx.toml`, on every page. Authors never write it.
- **One output line per source line** for author code. Several expressions on one source line may become several generated lines; the map handles that.
- **String emission** uses Blood's own escapes for `"`, `\`, `$`, newline and control characters. Test every byte value and invalid UTF-8.
- **Limits**: split literals above 64 KB.

### 6.4 The page service

This is the key structural decision. It came from two compiler refusals:

- Blood's `http.App` cannot be called from worker threads. The compiler refuses it because the service is not marked `shareable`.
- `sql.Db` has the same restriction, so a shareable service cannot simply declare that it needs the database.

The design that compiles and runs **[proven with SQLite and PostgreSQL]**:

```blood
pub shareable service Site {
    fn serve(mut req: abx.Request) -> abx.Response;
}

pub layer Site.Pages(pool: sql.pg.Pool): Site needs { /* std.sys services */ } {
    fn serve(mut req: abx.Request) -> abx.Response {
        provide { sql.pg.Pooled(pool) } {
            // match the route and call the page's render function
        }
    }
}
```

The connection pool is created once in `main` and passed in. The database service is provided *inside* each request. Both hosts call `Site.serve`, and nothing else in the project depends on which host is running.

### 6.5 Mapping errors back to pages

For `orders.blood`, write `orders.map.json`: for each generated line, the source file, line and column offset, or "generated".

- `blood --json check` returns a `diagnostics` array of **strings** such as `... at gen/orders.blood:23:19 (expr 63)`. There are no separate file and line fields. Parse them in one module with tests from captured output.
- Crash messages also carry the generated file and line in release builds **[proven]**. `abx` rewrites them in dev. For production logs, provide `abx explain <log line>`.
- When a diagnostic lands on generated-only code, print it unchanged and label it an Antibiotic bug.

Target output:

```text
site/orders.abx:20:22: no `totl` field on Order: did you mean `total`?
20 |     <li><%= label(o.totl) %></li>
```

---

## 7. Command line and configuration

| Command | Does |
|---|---|
| `abx new <name>` | Create a project with two pages, a layout, a test and a `CLAUDE.md` |
| `abx dev [--port 8080]` | Watch, rebuild, restart, show errors in the browser |
| `abx check` | Transpile and type-check only |
| `abx build --target server\|lambda [--arch arm64\|x64]` | Release build into `dist/` |
| `abx test` | Run page tests |
| `abx routes` | Print the route table |
| `abx explain` | Map a generated location back to a page |
| `abx doctor` | Check Blood version, Clang, cross-build tools |

Exit codes: `0` success, `1` page or build errors, `2` bad usage or missing tools. Every command accepts `--json`.

```toml
# abx.toml
[site]
root = "site"
public = "public"
extensions = false

[server]
port = 8080
workers = 4
max_in_flight = 256
trust_proxy = true

[db]
kind = "postgres"          # postgres | sqlite | none
url_env = "DATABASE_URL"

[lambda]
arch = "arm64"
```

Secrets are named in this file, never stored in it.

`abx` writes the generated project's `package.blood`, including the capability grants Blood demands for `http`, `sql` and their dependencies. Page authors never edit it. Working manifests are in `reference/`.

**Dev loop.** Measured on a 2-core cloud machine with SQLite linked: check 0.23 s, dev rebuild 2.1 s, release rebuild 4.5 s, first full release build 68 s **[proven]**. If a build fails, keep serving the last good build and show the error page.

---

## 8. Hosts

### 8.1 Server host

- Listens on `127.0.0.1` by default. Listening publicly needs an explicit setting.
- **Runs pages on a worker pool, not on the network thread.** With Blood's simple `http.serve`, one 1.8-second page delayed every other visitor by 1.7 seconds. With four workers, a fast page took 4 ms while two slow pages ran **[proven]**.
- Set `max_in_flight` deliberately. The default limit turned 18 of 100 simultaneous requests into `503`; at 256, all 200 of 200 succeeded **[proven]**.
- Stops cleanly on `SIGTERM`: finish open requests for up to 5 seconds.
- `/_abx/health` answers on the network thread, so it stays responsive when workers are busy.
- Logs one JSON line per request: time, request id, method, route pattern, status, duration. Query strings and form values are not logged.

### 8.2 Reverse proxy

Ship tested configuration for nginx and Caddy. Requirements:

- The proxy handles TLS, compression and static files from `public/`. The server can serve `public/` itself for small sites, from a file list fixed at build time.
- `X-Forwarded-For`, `X-Forwarded-Proto` and `Host` are trusted only when `trust_proxy = true`.
- **nginx must set `proxy_next_upstream off`.** With the default, nginx retried one crashing URL on each of four servers in turn and killed all four **[proven]**.

```nginx
location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_http_version 1.1;
    proxy_next_upstream off;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

### 8.3 Lambda host

- Runtime `provided.al2023`, a `bootstrap` executable at the zip root.
- Loops on the Lambda Runtime API: get next event, serve, post the response. Failures go to the `error` endpoints.
- **Version 1 accepts payload format 2.0**, which covers function URLs and API Gateway HTTP APIs. Other event shapes return a clear error.
- Map `rawPath`, `rawQueryString`, `headers`, `cookies`, `body` and `isBase64Encoded`. Bodies must be handled as **bytes**: the reference adapter converts them to text, which would break binary data.
- Return `Set-Cookie` values in the `cookies` array.
- Text responses go back as text. Binary goes back as base64. Buffered responses are limited to 6 MB, so fail at 5.5 MB with a clear log line.
- One request at a time, so no worker pool and a database pool of one connection.
- Static files belong in S3 with CloudFront. Small ones may ship in the zip.
- **Build a static `musl` binary.** x64 is **[proven]** at 2.0 MB. For arm64, a glibc cross-build ran correctly under emulation **[proven]**, but it needs glibc 2.34, exactly the version in Amazon Linux 2023, which leaves no margin. Static arm64 is **[unproven]**; M0 settles it.
- From a Mac, use a Linux container for the build unless M0 shows a direct cross-build works.
- `abx build` also writes a minimal AWS SAM template. Deploying stays a separate, explicit step.

### 8.4 Living with crashes

Blood cannot catch a runtime trap, so one can only be avoided, contained or recovered from.

1. **Avoid.** `Request` functions return `Option` or a failure, never trap. `abx check` warns (`ABX201`) on `items[i]` in a page and suggests `get_view(i)`. The guide shows `checked_add` for numbers from users.
2. **Contain.** On Lambda, a crash affects one request; AWS starts a new environment. On a server, recommend two instances for sites that matter.
3. **Recover.** Ship a systemd unit with `Restart=always` and a container example with a restart policy. Target: serving again within 1 second.
4. **Do not amplify.** Proxy retries off, as above.

---

## 9. Security requirements

### 9.1 Output

- `<%= %>` always goes through `abx.Out`. There is no setting to turn escaping off.
- In dev and tests, use strict rendering: a value in a place where it cannot be made safe is an error naming the page and line.
- In production, use the forgiving mode: a bad URL becomes `about:invalid`. If rendering returns an empty document for a page that has content, answer `500` and log it. Blood's builder returns empty HTML for a malformed template, so an unchecked result would be a silent blank page.
- Inside `<script>`, a plain string is allowed only within quotes. Use `<%= json(value) %>` for data. **[proven]**

### 9.2 Input

- Default limits: headers 8 KB, body 1 MB, 32 header fields. A page can raise its body limit.
- Use `std.SecureMap` for anything keyed by visitors' input. Blood's ordinary `Map` has a predictable hash and can be slowed deliberately.
- SQL uses `sql"..."`. `abx check` warns (`ABX202`) when a page passes a built-up string to `sql.query` or `sql.exec`.
- Error pages show details only in dev.

### 9.3 Outgoing TLS: the largest open risk

Blood's TLS is unaudited and its authors say not to use it in production. The proxy solves this for incoming traffic only. Connections **from** a page to Supabase, another Postgres server or any HTTPS API still use it.

- **On a server:** run PgBouncer or a TLS tunnel on the same machine and connect to it locally without TLS.
- **On Lambda:** there is no equally simple answer. Options are a tunnel process in a container image, linking an audited C library through Blood's FFI, or accepting the risk for non-sensitive data.
- Version 1 must print a warning when a database URL points to another machine, and document this limit in the README.
- Supabase's transaction pooler also needs attention: Blood caches prepared statements per connection, and its docs warn this can fail behind PgBouncer in transaction mode.

---

## 10. Performance targets

Measured on real targets with a page of 20 rows and no network calls, unless stated.

| Measure | Target | Seen in the proof |
|---|---|---|
| Lambda zip, no database | under 3 MB | 1.0 MB |
| Lambda init time | under 50 ms | about 5 ms, local mock |
| Server render time, median | under 1 ms | 0.09 ms, very small page |
| Postgres page, local database | under 5 ms | about 1 ms |
| Memory at idle | under 20 MB | 2.7 MB |
| Dev rebuild, 20 pages | under 4 s | 2.1 s, one page |

Do not publish comparisons with PHP, Go or Rust until a fair, repeatable benchmark is in the repository.

---

## 11. Build plan

Work in order. Each milestone ends with its checks passing and a commit. Stop and report if an exit check fails.

### M0. Settle the unknowns

- [ ] Recreate the `reference/` results on the owner's Mac and in a Linux container.
- [ ] Static `musl` builds for arm64 and x64, run in an Amazon Linux 2023 container.
- [ ] `mut Response` and the `Site` service from section 6.4 together in one page.
- [ ] Q1 to Q4 in section 13, answered in `docs/decisions.md`.

**Go or no-go:** if no Lambda-compatible arm64 or x64 binary can be produced from the owner's setup, stop and discuss.

### M1. Scanner and page model

Everything in 5.1 to 5.3 and 5.6. Pure code, `caps: []`, no file access.
**Done when:** the golden and property tests in section 12 pass, and random input never crashes it.

### M2. Emitter, line maps and `abx check`

**Done when:** the orders example compiles, and ten deliberately broken pages each report the right `.abx` file and line.

### M3. Runtime and server host

`Request`, `Response`, `Out`, routing, layouts, worker pool, health, shutdown, logs.
**Done when:** the examples run behind nginx and Caddy, a slow page does not delay others, and the XSS set passes.

### M4. Lambda host

**Done when:** the parity suite gives identical results on both hosts against a mock Runtime API, and the zip runs in an Amazon Linux 2023 container.

### M5. Developer experience

`abx new`, `abx dev`, browser error page, `routes`, `explain`, `doctor`.
**Done when:** a new user goes from install to an edited page in under 5 minutes using only the README.

### M6. Database, sessions and forms

Postgres and SQLite, signed sessions, CSRF check.
**Done when:** a login-and-list example works on both hosts, and 200 simultaneous database requests succeed.

### M7. Hardening and real deployment

Crash, soak and load tests. **With the owner's go-ahead**, deploy to the owner's AWS account and record real cold-start numbers.
**Done when:** a 1-hour soak shows no memory growth, and a crashed server is back within 1 second.

### M8. Release preparation

Licence files, contributor guide, security policy, secret scan of the full history, name check.

---

## 12. Test plan

| Level | What | Where |
|---|---|---|
| Golden | `.abx` in, exact `.blood` and map out. At least 60 cases | `abx_compiler` |
| Property | Random tags, quotes and nesting: no crash; literal text is preserved exactly | `blood test` with generated input |
| Compile | Every golden output passes `blood check` | CI |
| Error mapping | Broken pages report the right file, line and column | CI |
| XSS | Hostile values in text, quoted and unquoted attributes, URLs, `<script>`, `<style>`, `<title>`, `<textarea>` | Both hosts |
| Parity | One list of requests, both hosts, identical status, headers and body | CI |
| Proxy | nginx and Caddy: headers, `HEAD`, large bodies, retries off | Containers |
| Concurrency | Slow page beside fast pages; overload returns `503` with `Retry-After` | Server |
| Crash | Trigger a trap, confirm restart and that no other instance dies | Server |
| Soak | 1 hour of steady load, memory flat | Server and Lambda container |
| Real AWS | Smoke test, cold start, cookies, binary body | Owner's account, on request |

Edge cases every scanner change must keep passing: `%>` inside each kind of string; a tag at the first and last byte; Windows line endings; a byte-order mark; nested includes; an empty page; a page with only code; `<%` with no close; Chinese, Malay and emoji text; a `$` in HTML text.

### Upgrading Blood

Never upgrade during a milestone. Between milestones, on a branch: read the release notes, run `blood rewrite --to X.Y.Z`, run the whole suite, and record results in `docs/toolchain.md`. Merge only if everything passes. A compatibility file for `0.0.27` is already in Blood's repository, so expect this often.

---

## 13. Open questions and risks

### Questions for M0

| # | Question | Default if undecided |
|---|---|---|
| Q1 | How can the page's catch-all report *which* error happened? | Log page and request id only; let a page declare `fails="sql.Error"` for detail |
| Q2 | Does static arm64 build and run? | glibc build inside an Amazon Linux 2023 container |
| Q3 | Is SQLite useful on Lambda? | Read-only database shipped in the zip; writes need Postgres |
| Q4 | How long do builds take with 50 pages? | Group pages into fewer files if over 4 s |

### Risks

| Risk | Likelihood | Effect | Response |
|---|---|---|---|
| Blood changes break the project | Very high | Lost days | Pinned version, thin adapters, upgrade routine |
| Blood is abandoned | Medium | Dead end | Page model independent of Blood; Go back end possible |
| Memory-safety or TLS flaw in Blood | Medium | Data exposure | No sensitive data; local proxy for TLS |
| One bad page takes the server down | High without care | Outage | Section 8.4 |
| An official ASP-like tool appears | Medium | Less reason to exist | Watch `blood-web`; stay small |
| Name confusion with medicine | High | Hard to find by search | Lead with "Antibiotic for Blood" and `abx` |

---

## 14. After version 1

In rough order: file uploads (no multipart parser was found in Blood's `http` package, so on Lambda prefer direct-to-S3 uploads); reusable components; server-sent events; Lambda response streaming; API Gateway REST and load balancer events; editor syntax highlighting; caching; optional WebAssembly islands through `blood-web`.

---

## 15. Instructions for Claude

1. Read `CLAUDE.md`, this file, then the Blood skill that ships with the toolchain, at `~/.blood/toolchains/v0.0.26/share/skill/SKILL.md`. **Do not write Blood from memory.** Check signatures with `blood map --sig` and `blood guide`.
2. Check "Where things stand" and `docs/decisions.md` before starting anything.
3. One milestone per session or branch. Commit small and working.
4. Write the failing test first for every scanner or emitter change.
5. If this document and the compiler disagree, the compiler is right. Record it in `docs/decisions.md` and update this file.
6. Mark anything not actually run as **[unproven]**. Never report an untested target as working.
7. Do not deploy without the owner's explicit instruction.

**Next prompt to paste:**

> Read CLAUDE.md and docs/decisions.md. On this Mac, install Blood 0.0.26, run tools/build.sh, blood test, and tests/cli.py. Then use tools/musl-sysroot.sh to build examples/orders for Lambda on arm64. Fix what fails, record it in docs/decisions.md, and stop before deploying anything.

---

## Appendix A. Evidence

Run on 29 December 2026 with Blood `0.0.26` on a 2-core x86-64 Linux cloud machine. **Not tested: macOS, real AWS Lambda, real Graviton hardware, and Supabase.**

| Test | Result |
|---|---|
| Transpiled page with loop, `if/else`, declarations, comment and `%>` in a string | Correct HTML |
| Hostile text in title, body, attribute and script | Escaped correctly in each |
| `javascript:` in a link | Refused in strict mode |
| Same page code on the server and a mock Lambda API | Same content |
| 203 mock Lambda events, median | 0.4 to 0.5 ms |
| Static x64 `musl` Lambda binary | Runs, 2.0 MB |
| arm64 Lambda binary under emulation | Runs; needs glibc 2.34 |
| Default server with one slow page | Others wait 1.7 s |
| Worker pool with two slow pages | Others take 4 ms |
| Out-of-range index | Whole process exits with code 101 |
| Four processes behind default nginx, one crashing URL | All four die |
| Four processes sharing one port, one slow page | 11 of 40 fast requests stalled |
| Worker pool with shared PostgreSQL pool | 100 of 100 succeeded, about 1 ms each |

## Appendix B. Sources

- Blood repository, README, security policy and guides: https://github.com/anomalyco/blood
- Blood web framework: https://github.com/anomalyco/blood-web
- Lambda OS-only runtimes: https://docs.aws.amazon.com/lambda/latest/dg/runtimes-provided.html
- glibc 2.34 in Amazon Linux 2023: https://aws.amazon.com/blogs/compute/introducing-the-amazon-linux-2023-runtime-for-aws-lambda/
- Function URL events: https://docs.aws.amazon.com/lambda/latest/dg/urls-invocation.html
- Lambda response limits: https://docs.aws.amazon.com/lambda/latest/dg/configuration-response-streaming.html
