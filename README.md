# Antibiotic

ASP-style web pages that compile through [Blood](https://github.com/anomalyco/blood) into one native program, for a normal server or AWS Lambda.

```html
<% let name = Request.query("name") ?? "world" %>
<h1>Hello, <%= name %>!</h1>
```

> **Experimental.** Blood is pre-alpha, and its authors say not to use it in production. The same goes for Antibiotic.

## Start

Needs Blood 0.0.26 and Clang 16 or newer.

```sh
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.26
export PATH="$HOME/.blood/bin:$PATH"

sh tools/build.sh                 # makes bin/abx
export PATH="$PWD/bin:$PATH"

abx new my-site && cd my-site
abx dev                          # http://localhost:8080
```

The first build fetches Blood's packages and takes a minute or more. After that, an edit is live in about 2 seconds.

## Read next

- [docs/pages.md](docs/pages.md): how to write pages
- [docs/deploy.md](docs/deploy.md): servers and Lambda
- [examples/orders](examples/orders): database, sign-in, forms, JSON and CSV
- [docs/decisions.md](docs/decisions.md): why things are the way they are
- [PRD.md](PRD.md): the plan

## What is here

| Folder | Holds |
|---|---|
| `pkg/abx_compiler` | The transpiler: `.abx` text in, Blood text and a line map out |
| `pkg/abx` | What pages run on, and the server and Lambda hosts |
| `apps/abx` | The `abx` command. It carries a copy of `pkg/abx`, so run `tools/build.sh` after changing that |
| `tests` | `cli.py` for messages and dev mode, `e2e.py` for both hosts |

## Tests

```sh
blood test
ABX=$PWD/bin/abx python3 tests/cli.py
ABX=$PWD/bin/abx python3 tests/e2e.py    # Linux; add --glibc without musl-dev
```

## Licence

[MIT](LICENSE). Blood is also MIT, copyright Anomaly.
