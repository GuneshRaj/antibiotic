#!/usr/bin/env python3
"""Tests the abx command: messages about broken pages, and dev mode.

    ABX=/path/to/abx python3 tests/cli.py
"""
import http.client, os, re, shutil, signal, subprocess, sys, tempfile, threading, time

ABX = os.path.abspath(os.environ.get("ABX", "abx"))
WORK = tempfile.mkdtemp(prefix="abx-cli-")
failed = passed = 0


def ok(name, cond, detail=""):
    global failed, passed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL", name, "\n   ", detail)


def abx(*args, cwd):
    r = subprocess.run([ABX, *args], cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


# page, then text the output must hold
BROKEN = [
    ("unknown name", "<p>\n<%= nmae %>\n</p>", "site/t.abx:2:5: error[unbound_name]"),
    ("unknown field", "<%! struct A { total: i64 } %>\n<% let a = A { total: 1 } %>\n<b><%= a.totl %></b>", "site/t.abx:3:"),
    ("wrong type", "<%\nlet a: u64 = 1\nlet b: u64 = \"x\"\n%><%= a %>", "site/t.abx:3:"),
    ("syntax", "ok\n<% let = 3 %>", "site/t.abx:2:"),
    ("inside a declaration", "<%!\nfn f() -> u64 {\n    \"no\"\n}\n%><%= f() %>", "site/t.abx:3:"),
    ("moved value", "<%\nlet a: str = \"some longer text than fits inline\"\nlet b: Vec<str> = []\nb.push(a)\n%>\n<%= a %>", "site/t.abx:"),
    ("raw needs markup", "<% let s = \"<b>\" %>\n<%- s %>", "site/t.abx:2:"),
    ("unclosed block", "<% if true { %>\n<p>", "site/t.abx:1:12: error[ABX106]"),
    ("unclosed tag", "<p>\n<%= \"x %>", "site/t.abx:2:1: error[ABX101]"),
    ("session is off", "<% Session.clear() %>x", "error[ABX108]"),
    ("no database", "<%= sql\"SELECT 1\" %>", "error[ABX113]"),
    ("include", "a\n<%@ include file=\"none.abx\" %>", "site/t.abx:2:1: error[ABX103]"),
]

GOOD = [
    ("no failures", "<p>x</p>"),
    ("one failure type", "<%= std.num.parse_f64(\"1\")? %>"),
    ("several failure types", "<% let n = std.num.parse_i64(\"1\")?\nlet v: Vec<i64> = [n]\nlet w = v.get(0)? %><%= w %>"),
    ("early return", "<% if Request.is_post() { return } %><p>x</p>"),
    ("while and nested blocks", "<% let i: u64 = 0\nwhile i < 3 { %><% if i == 1 { %><b><%= i %></b><% } %><% i += 1\n} %>"),
    ("helper with closure", "<%! fn twice(v: Vec<u64>) -> Vec<u64> { v.map { x => x * 2 } } %><p><% for x in twice([1, 2]) { %><%= x %><% } %></p>"),
    ("multi-line string", "<% let s = \"\"\"\n  a %> b\n  \"\"\" %><p><%= s %></p>"),
    ("attribute and style", "<% let c = html.Css.Value.px(3.0) %><p style=\"margin:<%= c %>\" data-x='<%= 5u64 %>'>x</p>"),
    ("ends in a value", "<p>x</p><% let n: Vec<u64> = [1]\nn.len()\nn.get(0)? %>"),
    ("ends in a return", "<p>x</p><% if Request.is_post() { Response.redirect(\"/\") }\nreturn %>"),
    ("ends in a loop", "<% for i in 0..3 { %><%= i %><% } %>"),
    ("dollars", "<p>$5 $name ${x} $$</p>"),
]


def pages():
    code, out = abx("new", "t1", cwd=WORK)
    ok("new", code == 0, out)
    d = os.path.join(WORK, "t1")
    code, out = abx("check", cwd=d)
    ok("a new project has no errors", code == 0, out)
    ok("a new project explains itself", "Writing Antibiotic pages" in open(os.path.join(d, "CLAUDE.md")).read())
    page = os.path.join(d, "site", "t.abx")
    for name, text, want in BROKEN:
        write(page, text)
        code, out = abx("check", cwd=d)
        ok(f"broken: {name}", code == 1 and want in out and "bug in Antibiotic" not in out, out)
    for name, text in GOOD:
        write(page, text)
        code, out = abx("check", cwd=d)
        ok(f"good: {name}", code == 0, out)
    guide = open(os.path.join(d, "CLAUDE.md")).read()
    toml = open(os.path.join(d, "abx.toml")).read()
    write(os.path.join(d, "abx.toml"), toml + "\n[db]\nkind = \"sqlite\"\n[session]\nenabled = true\n")
    for i, text in enumerate(re.findall(r"```html\n(.*?)```", guide, re.S)):
        write(page, text.replace("let rows", "let min: i64 = 1\nlet who = \"x\"\nlet rows"))
        code, out = abx("check", cwd=d)
        ok(f"example {i + 1} in the guide", code == 0 and "advice" not in out, out)
    write(os.path.join(d, "abx.toml"), toml)
    write(page, "<% let v: Vec<u64> = [1] %><%= v[0] %>")
    code, out = abx("check", cwd=d)
    ok("advice does not stop the build", code == 0 and "advice[ABX201]" in out, out)
    os.remove(page)
    ok("deleted pages are forgotten", abx("check", cwd=d)[0] == 0 and "/t " not in abx("routes", cwd=d)[1])
    write(os.path.join(d, "abx.toml"), "[server]\nprot = 1\n")
    code, out = abx("check", cwd=d)
    ok("unknown setting", code == 2 and "`prot`" in out, out)
    ok("outside a project", abx("check", cwd=WORK)[0] == 2)
    ok("no overwriting", abx("new", "t1", cwd=WORK)[0] == 2 and abx("new", "../x", cwd=WORK)[0] == 2)


def get(path, port=18090):
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.read().decode()
    except OSError:
        return 0, ""


def until(want, path, seconds=150):
    end = time.time() + seconds
    while time.time() < end:
        r = get(path)
        if want in r[1]:
            return True
        time.sleep(0.1)
    return False


def dev():
    abx("new", "t2", cwd=WORK)
    d = os.path.join(WORK, "t2")
    page = os.path.join(d, "site", "live.abx")
    write(page, "<p>one</p>")
    write(os.path.join(d, "site", "slow.abx"), "<% std.sys.Clock.sleep(std.time.millis(1500)) %><p>slow</p>")
    write(os.path.join(d, "site", "bad.abx"), "<% let n = std.num.parse_i64(Request.query(\"n\") ?? \"\")? %><p><%= n %></p>")
    write(os.path.join(d, "site", "link.abx"), "<a href=\"<%= Request.query(\"u\") ?? \"/\" %>\">x</a>")
    log = open(os.path.join(WORK, "dev.log"), "w+")
    p = subprocess.Popen([ABX, "dev"], cwd=d, env=dict(os.environ, PORT="18090"), stdout=log, stderr=log)
    try:
        ok("dev serves", until("one", "/live"))
        t = time.time()
        write(page, "<p>two</p>")
        ok("dev picks up an edit", until("two", "/live"))
        print(f"dev: an edit was live after {time.time() - t:.1f} s")
        write(page, "<p><%= nope %></p>")
        time.sleep(3)
        ok("a mistake keeps the last good version", "two" in get("/live")[1])
        log.flush(); log.seek(0)
        ok("and is reported", "site/live.abx:1:8: error[unbound_name]" in log.read())
        write(page, "<p>three</p>")
        ok("a fix goes live", until("three", "/live"))
        threads = [threading.Thread(target=get, args=("/slow",)) for _ in range(2)]
        for x in threads: x.start()
        time.sleep(0.2)
        t = time.time(); get("/live"); took = time.time() - t
        for x in threads: x.join()
        ok("slow pages do not hold up others", took < 0.3, took)
        s, b = get("/bad?n=zz")
        ok("dev shows why a page failed", s == 500 and "site/bad.abx" in b and "std.Malformed" in b, b)
        s, b = get("/link?u=javascript:alert(1)")
        ok("dev explains an unsafe link", s == 500 and "not a safe link" in b, b)
    finally:
        p.send_signal(signal.SIGTERM)
        ok("dev stops", p.wait(15) == 0)
    time.sleep(0.3)
    ok("and stops the site with it", get("/live")[0] == 0)


pages()
dev()
print(f"{passed} passed, {failed} failed")
if failed:
    print("files in", WORK)
else:
    shutil.rmtree(WORK)
sys.exit(1 if failed else 0)
