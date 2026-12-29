import http.server,json,base64,queue,threading,time,subprocess,os,sys
evs=[dict(rawPath="/orders",rawQueryString="name=%3Cb%3E%22x&item=a%26b",requestContext={"http":{"method":"GET"}}),
 dict(rawPath="/orders",rawQueryString="",body=base64.b64encode(b"name=Gunesh&item=one").decode(),isBase64Encoded=True,requestContext={"http":{"method":"POST"}}),
 dict(rawPath="/nope",rawQueryString="",requestContext={"http":{"method":"GET"}})]
evs+= [evs[0]]*200
t=[];res=[];done=threading.Event();i=[0]
class H(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(s,*a):pass
    def do_GET(s):
        if not t: print("cold ms",round((time.time()-t0)*1000,1))
        n=i[0]; i[0]+=1
        if n>=len(evs): done.set(); time.sleep(5); return
        b=json.dumps(evs[n]).encode(); t.append(time.time())
        s.send_response(200); s.send_header("Lambda-Runtime-Aws-Request-Id",str(n)); s.send_header("Content-Length",str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_POST(s):
        d=s.rfile.read(int(s.headers["content-length"])); res.append((time.time()-t[-1],json.loads(d)))
        s.send_response(202); s.send_header("Content-Length","0"); s.end_headers()
sv=http.server.ThreadingHTTPServer(("127.0.0.1",9001),H); threading.Thread(target=sv.serve_forever,daemon=True).start()
t0=time.time(); p=subprocess.Popen([sys.argv[1]],env=dict(os.environ,AWS_LAMBDA_RUNTIME_API="127.0.0.1:9001")); done.wait(20)
for d,r in res[:3]: print(r["statusCode"],r["headers"],base64.b64decode(r["body"]).decode()[:900],"\n--")
print(len(res),"done; median ms",round(sorted(d for d,_ in res)[len(res)//2]*1000,2)); print(open(f"/proc/{p.pid}/status").read().split("VmHWM:")[1].split("\n")[0]); p.kill()
