#!/usr/bin/env python3
"""Builds examples/orders for both hosts and sends each the same requests.

    ABX=/path/to/abx python3 tests/e2e.py [--skip-build] [--glibc] [--emulate]

The Lambda program runs against a stand-in for Lambda's Runtime API on this machine. This is not a
test of AWS itself. --emulate runs an arm64 zip that is already in dist/ through QEMU.
"""
import base64, http.client, http.server, json, os, queue, re, shutil, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "examples", "orders")
ABX = os.environ.get("ABX", "abx")
WORK = tempfile.mkdtemp(prefix="abx-e2e-")
SECRET = "e2e-secret-0123456789-0123456789-abcdef"
failed = passed = 0


def ok(name, cond, detail=""):
    global failed, passed
    if cond:
        passed += 1
    else:
        failed += 1
        print("FAIL", name, detail)


class Server:
    name, port = "server", 18080

    def __init__(self):
        env = dict(os.environ, PORT=str(self.port), ORDERS_DB=os.path.join(WORK, "server.db"), ABX_SECRET=SECRET, SHOP_NAME="Kedai <Satu>")
        self.log = open(os.path.join(WORK, "server.log"), "w+")
        self.p = subprocess.Popen([os.path.join(APP, "dist", "orders")], env=env, stderr=self.log)
        for _ in range(100):
            try:
                if self.send("GET", "/_abx/health")[0] == 200:
                    return
            except OSError:
                time.sleep(0.05)
        raise SystemExit("the server did not start")

    def send(self, verb, path, headers=None, body=b""):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request(verb, path, body=body or None, headers={"Host": "shop.test", "X-Forwarded-Proto": "https", **(headers or {})})
        r = c.getresponse()
        data = r.read()
        hs = [(k.lower(), v) for k, v in r.getheaders()]
        c.close()
        return r.status, hs, data

    def stop(self):
        self.p.terminate()
        return self.p.wait(10)


class Lambda:
    name = "lambda"

    def __init__(self):
        self.events, self.replies = queue.Queue(), queue.Queue()
        outer = self

        class Api(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                ev = outer.events.get()
                if ev is None:
                    self.close_connection = True
                    return
                b = json.dumps(ev).encode()
                self.send_response(200)
                self.send_header("Lambda-Runtime-Aws-Request-Id", "req-1")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_POST(self):
                d = json.loads(self.rfile.read(int(self.headers["content-length"])))
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                outer.replies.put((self.path, d))

        self.api = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
        self.api.daemon_threads = True
        threading.Thread(target=self.api.serve_forever, daemon=True).start()
        task = os.path.join(WORK, "task")
        shutil.unpack_archive(os.path.join(APP, "dist", "lambda.zip"), task)
        os.chmod(os.path.join(task, "bootstrap"), 0o755)
        env = dict(os.environ, AWS_LAMBDA_RUNTIME_API=f"127.0.0.1:{self.api.server_port}", ORDERS_DB=os.path.join(WORK, "lambda.db"), ABX_SECRET=SECRET, SHOP_NAME="Kedai <Satu>")
        self.log = open(os.path.join(WORK, "lambda.log"), "w+")
        self.p = subprocess.Popen((["qemu-aarch64-static"] if "--emulate" in sys.argv else []) + ["./bootstrap"], cwd=task, env=env, stderr=self.log)

    def raw(self, ev):
        self.events.put(ev)
        return self.replies.get(timeout=20)

    def send(self, verb, path, headers=None, body=b""):
        path, _, q = path.partition("?")
        hs = {"host": "shop.test", "x-forwarded-proto": "https", **{k.lower(): v for k, v in (headers or {}).items()}}
        cookies = [c.strip() for c in hs.pop("cookie", "").split(";") if c.strip()]
        ev = {"version": "2.0", "rawPath": path, "rawQueryString": q, "headers": hs, "requestContext": {"http": {"method": verb, "sourceIp": "10.0.0.9"}}, "isBase64Encoded": bool(body)}
        if cookies:
            ev["cookies"] = cookies
        if body:
            ev["body"] = base64.b64encode(body).decode()
        _, r = self.raw(ev)
        data = base64.b64decode(r["body"]) if r["isBase64Encoded"] else r["body"].encode()
        return r["statusCode"], list(r["headers"].items()) + [("set-cookie", c) for c in r["cookies"]], data

    def stop(self):
        self.p.kill()
        self.p.wait()
        return 0


def header(hs, name):
    return next((v for k, v in hs if k == name), None)


FORM = {"Content-Type": "application/x-www-form-urlencoded"}
SAME = {"Origin": "https://shop.test"}
EVIL = "%3C%2Fscript%3E%3Cscript%3Ealert(1)%3C%2Fscript%3E%22%27%26"


def scenario(h):
    """Runs the story and returns every answer, for comparing hosts."""
    seen = []

    def go(label, verb, path, headers=None, body=b""):
        r = h.send(verb, path, headers, body)
        seen.append((label, r))
        return r

    s, hs, b = go("empty list", "GET", "/")
    t = b.decode()
    ok("empty list", s == 200 and "No orders yet." in t, (s, t[:300]))
    ok("environment value escaped", "Orders - Kedai &lt;Satu&gt;" in t)
    ok("content type", header(hs, "content-type") == "text/html; charset=utf-8", hs)
    ok("nosniff", header(hs, "x-content-type-options") == "nosniff")

    s, hs, _ = go("new needs sign-in", "GET", "/new")
    ok("redirect to login", s == 303 and header(hs, "location") == "/login", (s, hs))

    s, hs, _ = go("sign in", "POST", "/login", FORM, b"name=" + EVIL.encode() + b"&next=%2F%2Fevil.test")
    cookie = (header(hs, "set-cookie") or "").split(";")[0]
    ok("session cookie", s == 303 and cookie.startswith("abx_session="), hs)
    ok("no open redirect", header(hs, "location") == "/", hs)
    ok("cookie flags", all(x in (header(hs, "set-cookie") or "") for x in ("HttpOnly", "Secure", "SameSite=Lax")))
    me = {"Cookie": cookie}

    _, _, b = go("signed in", "GET", "/", me)
    ok("name shown escaped", b"Signed in as &lt;/script&gt;" in b, b[:600])
    _, _, b = go("forged cookie", "GET", "/", {"Cookie": cookie[:-1] + ("0" if cookie[-1] != "0" else "1")})
    ok("forged cookie ignored", b"Sign in" in b and b"Signed in" not in b)

    s, _, _ = go("cross-site post", "POST", "/new", {**me, **FORM, "Origin": "https://evil.test"}, b"customer=x&total=1")
    ok("cross-site post refused", s == 403, s)
    s, _, b = go("invalid form", "POST", "/new", {**me, **FORM, **SAME}, b"customer=&total=5")
    ok("form error keeps input", s == 422 and b'role="alert"' in b and b'value="5"' in b, (s, b))
    s, hs, _ = go("add hostile", "POST", "/new", {**me, **FORM, **SAME}, b"customer=" + EVIL.encode() + b"&total=180")
    ok("saved", s == 303 and header(hs, "location") == "/", (s, hs))
    go("add second", "POST", "/new", {**me, **FORM, **SAME}, "customer=Kedai+Kopi+你好&total=45".encode())
    go("sql in a value", "POST", "/new", {**me, **FORM, **SAME}, b"customer=x%27%29%3B+DROP+TABLE+orders%3B--&total=9")

    s, _, b = go("list", "GET", "/")
    t = b.decode()
    ok("three orders", s == 200 and t.count("<tr class=") == 3, t)
    ok("no script injection", "<script>alert" not in t and t.count("<script>") == 1, t)
    ok("json inside script is valid", len(json.loads(re.search(r"const orders = (.*);</script>", t).group(1))) == 3)
    ok("dollar sign", "<td>$180</td>" in t, t)
    ok("match arms", t.count("Waiting for payment") == 3)
    ok("class expression", 'class="big"' in t and 'class="small"' in t)
    _, _, b = go("filter", "GET", "/?min=100")
    ok("filter", b.count(b"<tr class=") == 1)
    s, _, b = go("order page", "GET", "/order/2")
    ok("dynamic title", s == 200 and "<title>Order 2 - ".encode() in b and "Kedai Kopi 你好".encode() in b, b)
    ok("unknown order", go("unknown order", "GET", "/order/99")[0] == 404)
    ok("bad order id", go("bad order", "GET", "/order/abc")[0] == 404)

    s, hs, b = go("json", "GET", "/api/orders")
    ok("json", s == 200 and header(hs, "content-type").startswith("application/json") and json.loads(b)[1]["customer"] == "Kedai Kopi 你好")
    s, hs, b = go("csv", "GET", "/export")
    ok("csv", header(hs, "content-type") == "text/csv; charset=utf-8" and b.decode().splitlines()[0] == "customer,total" and len(b.decode().splitlines()) == 4, b)
    s, hs, _ = go("wrong method", "PUT", "/api/orders")
    ok("405 with allow", s == 405 and header(hs, "allow") == "GET, HEAD", (s, hs))
    ok("404", go("missing", "GET", "/nope")[0] == 404)
    ok("source not served", go("source", "GET", "/_layout.abx")[0] == 404 and go("source 2", "GET", "/index.abx")[0] == 404)
    ok("traversal", go("traversal", "GET", "/..%2f..%2fetc/passwd")[0] == 400)
    s, hs, b = go("static", "GET", "/style.css")
    ok("static file", s == 200 and header(hs, "content-type") == "text/css; charset=utf-8" and b"font" in b, (s, hs))
    s, hs, _ = go("sign out", "POST", "/logout", {**me, **SAME})
    ok("sign out", s == 303 and "Max-Age=0" in (header(hs, "set-cookie") or ""), hs)
    return seen


def comparable(r):
    s, hs, b = r
    keep = sorted((k, re.sub(r"abx_session=[0-9a-f.]+", "abx_session=*", v)) for k, v in hs if k in ("content-type", "location", "allow", "set-cookie", "cache-control", "x-content-type-options"))
    return s, keep, re.sub(rb"Reference: [^<]*", b"", b)


def main():
    if "--skip-build" not in sys.argv:
        for args in (["build"], ["build", "--target", "lambda", "--arch", "arm64" if os.uname().machine in ("arm64", "aarch64") else "x64"] + (["--glibc"] if "--glibc" in sys.argv else [])):
            t = time.time()
            subprocess.run([ABX, *args], cwd=APP, check=True)
            print(f"abx {' '.join(args)}: {time.time() - t:.1f} s")
    srv, lam = Server(), Lambda()
    try:
        a, b = scenario(srv), scenario(lam)
        for (label, x), (_, y) in zip(a, b):
            if label == "traversal":
                continue  # Blood's own parser refuses this one, with a plainer page
            ok(f"both hosts agree: {label}", comparable(x) == comparable(y), (comparable(x), comparable(y)))

        s, hs, b = srv.send("HEAD", "/")
        ok("HEAD has no body", s == 200 and b == b"" and int(header(hs, "content-length")) > 100, hs)
        etag = header(srv.send("GET", "/style.css")[1], "etag")
        ok("304", srv.send("GET", "/style.css", {"If-None-Match": etag})[0] == 304)
        ok("large body refused", srv.send("POST", "/login", FORM, b"name=" + b"x" * 2_000_000)[0] == 413)
        with ThreadPoolExecutor(50) as ex:
            codes = list(ex.map(lambda _: srv.send("GET", "/")[0], range(400)))
        ok("400 requests, 50 at once", codes.count(200) == 400, {c: codes.count(c) for c in set(codes)})

        path, d = lam.raw({"version": "1.0"})
        ok("unknown event reported", path.endswith("/req-1/error") and "2.0" in d["errorMessage"], (path, d))
        ok("still answering after a bad event", lam.send("GET", "/")[0] == 200)

        srv.log.flush(); srv.log.seek(0)
        lines = [json.loads(l) for l in srv.log if l.startswith("{")]
        ok("one log line per request", len(lines) > 400 and all(l["id"] and l["status"] for l in lines), len(lines))
        ok("clean stop", srv.stop() == 0)
    finally:
        srv.p.kill(); lam.stop()
    print(f"{passed} passed, {failed} failed")
    if not failed:
        shutil.rmtree(WORK)
    else:
        print("logs in", WORK)
    sys.exit(1 if failed else 0)


main()
