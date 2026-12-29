# Decisions and discoveries

Blood 0.0.26, 29 December 2026, on x86-64 Linux unless it says otherwise.

## Answers to the PRD's questions

- **Q1, naming the failure in a page:** solved. Blood lets a catch-all print an error only when one type is left. So abx gives common errors (`std.Malformed`, `std.Overflow`, `std.NotFound`, `std.json.Bad`, `std.sys.IoError`) their own arms, asks the compiler which are possible, and keeps those. The database error is then the one left, and is printed. Answers are remembered in `.abx-build/catch.txt`.
- **Q2, static arm64:** works, using a C library made by Zig (`tools/musl-sysroot.sh`). The host suite passed on those programs on real arm64 hardware, in Linux on the owner's Mac Studio. Not yet tried on AWS, and the build itself has not been tried from macOS.
- **Q3, SQLite on Lambda:** runs, but only makes sense for read-only data.
- **Q4, many pages:** 54 pages on a 2-core machine: first check 17 s, later checks 0.3 s, release rebuild after an edit 2.3 s. No need to group pages into fewer files.

## Measured

- `examples/orders` served 150,914 requests in 80 seconds from 8 connections with SQLite, none wrong, and memory stayed at 10.6 MB.
- A Postgres page answered 2,000 of 2,000 requests, 64 at a time, in 0.8 seconds, with the database on the same machine.
- An edit was live in `abx dev` after 1.4 to 1.9 seconds.
- A crashed server was answering again after 0.1 seconds.

## How it works

- **Own page service.** Blood's `http.App` and `sql.Db` cannot be shared between threads. `abx.Site` can, and generated code opens the database inside each request, from a pool that is passed in.
- **Own router.** Both hosts use `abx.match_route`, so they cannot disagree. Blood's router only sends everything to the workers.
- **`$$`, not `\$`.** A dollar sign in a Blood string is doubled.
- **Every route registration needs its own id,** even for another method on the same path.
- **An empty body is `http.Body.Empty`.** Empty bytes would add a content type.
- **Development is strict, production is forgiving.** In development an unsafe link is an error page. In production it becomes `about:invalid`. An empty result is a 500 in both, because Blood gives empty HTML for a cut-off page.
- **Generated pages end with `()`.** Without it, a page whose last line has a value, such as `...exec()?`, did not compile.
- **`abx dev` alternates two program files,** because a running program's file cannot be replaced.

## Left out of version 0.1

`abx test`, `extensions = true`, route overrides in `abx.toml`, build errors shown in the browser, editor support, file uploads, and a warning for a database on another machine.
