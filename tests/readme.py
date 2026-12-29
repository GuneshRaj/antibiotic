#!/usr/bin/env python3
"""Builds the site in README.md exactly as printed there, runs it, and checks what it says.

    ABX=/path/to/abx python3 tests/readme.py
"""
import http.client, json, os, re, shutil, subprocess, sys, tempfile, time
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ABX = os.path.abspath(os.environ.get("ABX", "abx"))
WORK = tempfile.mkdtemp(prefix="abx-readme-")
PORT = 18097
README = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
HOSTILE = "javascript:alert(\"<b>\")"
failed = passed = 0


def ok(name, cond, detail=""):
    global failed, passed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL", name, "\n   ", detail)


def send(path, form=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=20)
    h = dict(headers or {})
    if form is not None:
        h["Content-Type"] = "application/x-www-form-urlencoded"
    c.request("GET" if form is None else "POST", path, body=form, headers=h)
    r = c.getresponse()
    return r.status, r.getheader("set-cookie") or r.getheader("location") or "", r.read().decode()


subprocess.run([ABX, "new", "my-site"], cwd=WORK, check=True, capture_output=True)
site = os.path.join(WORK, "my-site")
shutil.rmtree(os.path.join(site, "site"))
files = re.findall(r"`(site/[^`]+\.abx)`[^\n]*\n\n```html\n(.*?)```", README, re.S)
ok("every html block belongs to a file", len(files) == README.count("```html"), [f[0] for f in files])
for name, text in files:
    path = os.path.join(site, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
with open(os.path.join(site, "abx.toml"), "a") as f:
    f.write("\n" + re.search(r"```toml\n(.*?)```", README, re.S).group(1))

r = subprocess.run([ABX, "build"], cwd=site, capture_output=True, text=True)
ok("builds with no errors or advice", r.returncode == 0 and "advice" not in r.stderr, r.stdout + r.stderr)
if not failed:
    env = dict(os.environ, PORT=str(PORT), ABX_SECRET="readme-test-0123456789-0123456789-abc")
    p = subprocess.Popen(["./dist/my-site"], cwd=site, env=env, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                send("/_abx/health"); break
            except OSError:
                time.sleep(0.05)
        s, _, b = send("/hello?name=Ana")
        ok("hello", s == 200 and "Hello, Ana!" in b and b.count("<p>Line") == 3, b)
        ok("empty guestbook", "Be the first" in send("/")[2])
        s, _, b = send("/", "author=Aisyah&message=")
        ok("validation keeps input", s == 422 and 'value="Aisyah"' in b and "both boxes" in b, b)
        s, to, _ = send("/", "author=Aisyah&message=Selamat+datang!")
        ok("saved", s == 303 and to == "/", (s, to))
        ok("listed", '<a href="/note/1">Aisyah</a>: Selamat datang!' in send("/")[2])
        s, _, b = send("/note/1")
        ok("note", s == 200 and "<title>Note from Aisyah</title>" in b and "<blockquote>Selamat" in b, b)
        ok("missing note", send("/note/9")[0] == 404)
        printed = json.loads(re.search(r"```json\n(.*?)```", README, re.S).group(1))
        ok("json is as printed", json.loads(send("/api/notes")[2]) == printed, send("/api/notes")[2])
        _, cookie, b = send("/visits")
        ok("first visit", "here 1 time<" in b, b)
        ok("second visit", "here 2 times<" in send("/visits", headers={"Cookie": cookie.split(";")[0]})[2])
        ok("match", "on its way" in send("/order?state=paid")[2] and "pay soon" in send("/order?state=late")[2] and "have your order" in send("/order")[2])
        b = send("/safe?v=" + quote(HOSTILE))[2].strip()
        if "--print" in sys.argv:
            print(b)
        ok("escaping is as printed", b in README, b)
    finally:
        p.terminate(); p.wait(10)

page = os.path.join(site, "site/note/[id].abx")
text = open(page, encoding="utf-8").read()
with open(page, "w", encoding="utf-8") as f:
    f.write(text.replace("<%= n.message %>", "<%= n.mesage %>"))
r = subprocess.run([ABX, "check"], cwd=site, capture_output=True, text=True)
if "--print" in sys.argv:
    print(r.stderr)
ok("the error message is as printed", r.returncode == 1 and r.stderr.strip() in README, r.stderr)

print(f"{passed} passed, {failed} failed")
shutil.rmtree(WORK)
sys.exit(1 if failed else 0)
