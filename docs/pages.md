# Writing Antibiotic pages

Pages are `.abx` files in `site/`. Text is HTML; tags hold Blood code, version 0.0.26. Run `abx check` after every change: it reports mistakes by page line.

## Tags

| Tag | Use |
|---|---|
| `<% code %>` | Statements. Blocks may open in one tag and close in another |
| `<%= value %>` | Write a value, escaped for where it stands |
| `<%- markup %>` | Write markup. Only accepts `html.Html` |
| `<%! code %>` | Structs, functions and constants for this page |
| `<%@ page title="" methods="GET,POST" type="html" layout="/_layout.abx" csrf="on" %>` | Page options, all optional. `type` is `html`, `json` or `text` |
| `<%@ include file="_part.abx" %>` | Insert a file. It shares the page's variables |
| `<%-- note --%>` | A comment that never leaves the server |
| `<%%` | A literal `<%` |

`-%>` also removes the line break after the tag.

- Write `<% } else { %>` as one tag.
- In a `match`, put page text inside an arm's braces: `<% "paid" => { %>Paid<% } %>`.
- Inside `<script>`, put text between quotes, or write data with `<%= html.json(value) %>`.

## Files and URLs

| File | URL |
|---|---|
| `site/index.abx` | `/` |
| `site/shop/cart.abx` | `/shop/cart` |
| `site/user/[id].abx` | `/user/7`, with `Request.param("id")` |
| `site/_part.abx` | None: names starting with `_` are for includes and layouts |
| `public/style.css` | `/style.css` |

A layout writes the page with `<%- Page.body %>`.

## Objects

These are variables of the page. Functions in `<%! %>` do not see them, so pass what they need.

- **`Request`**: `query(name)`, `form(name)`, `param(name)`, `header(name)` and `cookie(name)` give an `Option<str>`. Also `query_all`, `form_all`, `method()`, `is_post()`, `path()`, `body()`, `bytes()`, `json<T>()`, `client_ip()`, `is_https()`, `id()`.
- **`Response`**: `status(code)`, `header(name, value)`, `cookie(name, value, abx.CookieOptions {})`, `clear_cookie(name)`, `redirect(path)`, `redirect_external(url)`, `json(value)`, `text(value)`, `bytes(type, data)`, `not_found()`. After a redirect or `not_found()`, write `return`.
- **`Session`**: `get(key)`, `set(key, value)`, `remove(key)`, `clear()`. Turn it on in `abx.toml`. It is a signed cookie: visitors can read it but not change it. Keep it under about 1,800 characters.
- **`Page`**: `title`, which a page may change, and `body` in a layout.
- **`App`**: `env(name)` for names listed under `[app] env`, and `is_dev()`.

## Blood in five minutes

```html
<%
let name = Request.query("name") ?? "you"            // a default for a missing value
let n = std.num.parse_i64(Request.query("n") ?? "0") ?? 0
if n > 10 { Response.redirect("/too-many"); return }
let items: Vec<str> = ["a", "b"]
%>
<% for item in items { %><li><%= item %></li><% } %>
<% if Session.get("user") is .Some(user) { %>Hello <%= user %><% } %>
<p><%= "$name has ${items.len()} items" %></p>
```

- `f()?` passes a failure on; the visitor gets a 500 page, and the log says why. `f() ?? x` uses `x` instead.
- `v[i]` out of range **stops the whole server**. Use `v.get_view(i)`, which gives an `Option`. Adding numbers a visitor sent can overflow and do the same: use `a.checked_add(b)?`.
- Bare numbers need a type: `let i: u64 = 0`.
- A value that is stored elsewhere needs `.clone()`.
- `$$` is a dollar sign in a Blood string. In page text, `$` is just `$`.

## Database

Set `[db] kind` to `sqlite` or `postgres`. Values written as `$name` inside `sql"..."` are sent as parameters, never pasted into the SQL.

```html
<%!
@derive(sql.Row)
struct Order { id: i64, customer: str }
%>
<%
let rows = sql"SELECT id, customer FROM orders WHERE total > $min".query_as<Order>()?
sql"INSERT INTO orders(customer) VALUES($who)".exec()?
%>
```

Name the columns in the same order as the struct's fields.
