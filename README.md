# Antibiotic

[![Written in Blood](https://img.shields.io/badge/written_in-Blood-cf1020)](https://github.com/anomalyco/blood) [![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)

ASP-style web pages that compile through [Blood](https://github.com/anomalyco/blood) into one native program, for a normal server or AWS Lambda.

Write HTML with code in `<% %>`, as in classic ASP or PHP. Nothing is interpreted at run time: `abx` turns each page into Blood, and Blood compiles it. You deploy one small program, and mistakes show up when you build instead of when someone visits.

> **Experimental.** Blood is pre-alpha, and its authors say not to use it in production. The same goes for Antibiotic.

- [Start](#start)
- [Examples](#examples): [a first page](#a-first-page), [a guestbook](#a-guestbook-with-a-database), [URLs](#a-page-for-each-note), [JSON](#a-json-api), [sessions](#remembering-a-visitor), [match](#choosing-with-match)
- [Escaping](#escaping-is-automatic) and [error messages](#mistakes-point-at-your-page)
- [Putting it online](#putting-it-online)
- [Coming from ASP or PHP](#coming-from-asp-or-php)

## Start

Needs Blood 0.0.26 and Clang 16 or newer. Tested on Linux; macOS has not been tried yet.

```sh
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.26
export PATH="$HOME/.blood/bin:$PATH"

git clone https://github.com/GuneshRaj/antibiotic && cd antibiotic
sh tools/build.sh                # makes bin/abx
export PATH="$PWD/bin:$PATH"

abx new my-site && cd my-site
abx dev                          # http://localhost:8080
```

The first build fetches Blood's packages and takes a minute or more. After that, an edit is live in about 2 seconds.

## Examples

These files make one small site. To follow along, delete what `abx new` put in `site/` and add them.

### A first page

`site/hello.abx` answers `/hello`:

```html
<% let name = Request.query("name") ?? "world" %>
<h1>Hello, <%= name %>!</h1>

<% for i in 1..=3 { %>
  <p>Line <%= i %></p>
<% } %>
```

`<% %>` runs code, and `<%= %>` writes a value. A block can open in one tag and close in another.

### A shared layout

`site/_layout.abx` has no URL, because its name starts with `_`:

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title><%= Page.title %></title>
</head>
<body>
  <nav><a href="/">Guestbook</a> <a href="/visits">Visits</a></nav>
  <%- Page.body %>
</body>
</html>
```

### A guestbook with a database

Turn on a database and sessions in `abx.toml`:

```toml
[db]
kind = "sqlite"
path = "guestbook.db"

[session]
enabled = true
```

`site/_notes.abx` holds what several pages share. `<%! %>` is for structs and functions:

```html
<%!
@derive(sql.Row, std.Json)
struct Note { id: i64, author: str, message: str }

fn prepare() needs { sql.Db, std.sys.Clock } fails { sql.Error } {
    sql.exec_script("CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, author TEXT NOT NULL, message TEXT NOT NULL)")?
}
%>
```

`site/index.abx` shows the notes, and saves a new one when the form is posted:

```html
<%@ page title="Guestbook" methods="GET,POST" layout="/_layout.abx" %>
<%@ include file="_notes.abx" %>
<%
prepare()?
let author = (Request.form("author") ?? "").trim()
let message = (Request.form("message") ?? "").trim()
let problem = ""

if Request.is_post() {
    if author.len() == 0 || message.len() == 0 {
        problem = "Please fill in both boxes."
        Response.status(422)
    } else {
        sql"INSERT INTO notes(author, message) VALUES($author, $message)".exec()?
        Response.redirect("/")
        return
    }
}

let notes = sql"SELECT id, author, message FROM notes ORDER BY id DESC LIMIT 20".query_as<Note>()?
%>
<h1><%= Page.title %></h1>

<% if problem.len() > 0 { %>
  <p role="alert"><%= problem %></p>
<% } %>

<form method="post">
  <p><label>Name <input name="author" value="<%= author %>"></label></p>
  <p><label>Message <textarea name="message"><%= message %></textarea></label></p>
  <button>Sign the guestbook</button>
</form>

<% if notes.len() == 0 { %>
  <p>No notes yet. Be the first.</p>
<% } else { %>
  <ul>
  <% for n in notes { %>
    <li><a href="/note/<%= n.id %>"><%= n.author %></a>: <%= n.message %></li>
  <% } %>
  </ul>
<% } %>
```

`$author` inside `sql"..."` is sent as a parameter, never pasted into the SQL. `?` passes a failure on, so a database problem becomes an error page and a log line.

### A page for each note

`site/note/[id].abx` answers `/note/1`, `/note/2` and so on:

```html
<%@ page layout="/_layout.abx" %>
<%@ include file="../_notes.abx" %>
<%
prepare()?
let id = std.num.parse_i64(Request.param("id") ?? "") ?? 0
let found = sql"SELECT id, author, message FROM notes WHERE id = $id".query_as<Note>()?
if found.len() == 0 { Response.not_found(); return }
%>
<% for n in found { %>
  <% Page.title = "Note from ${n.author}" %>
  <h1><%= n.author %> wrote</h1>
  <blockquote><%= n.message %></blockquote>
<% } %>
```

### A JSON API

`site/api/notes.abx` answers `/api/notes`:

```html
<%@ page type="json" %>
<%@ include file="../_notes.abx" %>
<%
prepare()?
Response.json(sql"SELECT id, author, message FROM notes ORDER BY id".query_as<Note>()?)
%>
```

```json
[{"id":1,"author":"Aisyah","message":"Selamat datang!"}]
```

### Remembering a visitor

`site/visits.abx` counts visits in a session, which is a signed cookie:

```html
<%@ page title="Visits" layout="/_layout.abx" %>
<%
let before = std.num.parse_u64(Session.get("visits") ?? "0") ?? 0
let visits = before.checked_add(1) ?? 1
Session.set("visits", "$visits")
%>
<h1>You have been here <%= visits %> <%= if visits == 1 { "time" } else { "times" } %></h1>
```

### Choosing with match

`site/order.abx` picks what to show. Page text goes inside each arm's braces:

```html
<% let state = Request.query("state") ?? "new" %>
<% match state { %>
  <% "paid" => { %><p>Thank you, it is on its way.</p><% } %>
  <% "late" => { %><p><strong>Please pay soon.</strong></p><% } %>
  <% _ => { %><p>We have your order.</p><% } %>
<% } %>
```

## Escaping is automatic

`<%= %>` looks at where a value lands and escapes it for that place. `site/safe.abx`:

```html
<% let v = Request.query("v") ?? "" %>
<p title="<%= v %>"><%= v %></p>
<a href="<%= v %>">link</a>
<script>const v = <%= html.json(v) %>;</script>
```

Opening `/safe?v=javascript:alert("<b>")` gives this. The text is harmless, the dangerous link is gone, and the script gets a valid string:

```text
<p title="javascript:alert(&quot;&lt;b&gt;&quot;)">javascript:alert(&quot;&lt;b&gt;&quot;)</p>
<a href="about:invalid">link</a>
<script>const v = "javascript:alert(\"\u003cb\u003e\")";</script>
```

In `abx dev`, an unsafe link shows an error page instead, so you notice it.

## Mistakes point at your page

`abx check` finds mistakes without running anything. Misspell a field, and it says where:

```text
site/note/[id].abx:12:19: error[unknown_field]: no `mesage` field on site.p_note_2f_5bid_5d.Note: did you mean `message`? it has `message`, `id`, `author`
  12 |   <blockquote><%= n.mesage %></blockquote>
                         ^
```

## Putting it online

```sh
abx build                                  # dist/my-site, for a server behind nginx or Caddy
abx build --target lambda --arch arm64     # dist/lambda.zip, for AWS Lambda
```

The same pages run on both. Sessions need a secret when the site runs for real:

```sh
ABX_SECRET=$(openssl rand -hex 32) ./dist/my-site
```

Keep that value: a new one signs everybody out. [docs/deploy.md](docs/deploy.md) has the nginx, Caddy, systemd and Lambda details. Read it before going live, because one crashing page stops the whole program and it has to be restarted automatically. Lambda has been tested against a stand-in for its API, not on AWS yet.

## Coming from ASP or PHP

| Classic ASP | PHP | Antibiotic |
|---|---|---|
| `<%= x %>` | `<?= htmlspecialchars($x) ?>` | `<%= x %>`, escaped for you |
| `Request.QueryString("q")` | `$_GET['q'] ?? ''` | `Request.query("q") ?? ""` |
| `Request.Form("q")` | `$_POST['q'] ?? ''` | `Request.form("q") ?? ""` |
| `Response.Redirect "/"` | `header('Location: /'); exit;` | `Response.redirect("/")` then `return` |
| `Session("user") = name` | `$_SESSION['user'] = $name;` | `Session.set("user", name)` |
| `<!-- #include file="a.asp" -->` | `include 'a.php';` | `<%@ include file="a.abx" %>` |
| Edit the live file | Edit the live file | Edit, build, deploy |

## Read next

- [docs/pages.md](docs/pages.md): every tag, object and option
- [docs/deploy.md](docs/deploy.md): servers and Lambda
- [examples/orders](examples/orders): a larger site with sign-in, filters, JSON and CSV
- [docs/decisions.md](docs/decisions.md): why things are the way they are
- [PRD.md](PRD.md): the plan

## Working on Antibiotic

| Folder | Holds |
|---|---|
| `pkg/abx_compiler` | The transpiler: `.abx` text in, Blood text and a line map out |
| `pkg/abx` | What pages run on, and the server and Lambda hosts |
| `apps/abx` | The `abx` command. It carries a copy of `pkg/abx`, so run `tools/build.sh` after changing that |
| `tests` | `readme.py` for the examples above, `cli.py` for messages and dev mode, `e2e.py` for both hosts |

```sh
blood test
ABX=$PWD/bin/abx python3 tests/readme.py
ABX=$PWD/bin/abx python3 tests/cli.py
ABX=$PWD/bin/abx python3 tests/e2e.py    # Linux; add --glibc without musl-dev
```

## Author

Created by [Gunesh Raj](https://github.com/GuneshRaj), built with [Claude](https://claude.com/claude-code).

## Licence

[MIT](LICENSE), copyright Gunesh Raj. Blood is also MIT, copyright Anomaly.
