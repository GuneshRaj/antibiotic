# throwaway proof: .abx -> .blood with a line map
import re,sys,json
src=open(sys.argv[1]).read(); i=0; line=1; toks=[]
def end_of(s,i):
    q=None
    while i<len(s):
        c=s[i]
        if q:
            if c=='\\': i+=1
            elif c==q: q=None
        elif c=='"': q=c
        elif s.startswith('//',i):
            j=s.find('\n',i); k=s.find('%>',i)
            if k!=-1 and (j==-1 or k<j): return k
            i=j if j!=-1 else len(s)
        elif s.startswith('%>',i): return i
        i+=1
    raise SystemExit('unterminated tag')
while i<len(src):
    j=src.find('<%',i)
    if j<0: j=len(src)
    if j>i: toks.append(('html',src[i:j],src.count('\n',0,i)+1))
    if j==len(src): break
    ln=src.count('\n',0,j)+1
    if src.startswith('<%--',j): i=src.index('--%>',j)+4; continue
    kind={'=':'expr','@':'dir','!':'decl'}.get(src[j+2],'code'); a=j+2+(kind!='code')
    e=end_of(src,a); toks.append((kind,src[a:e],ln)); i=e+2
out=[];mp=[]
def put(t,ln): 
    for k,l in enumerate(t.split('\n')): out.append(l); mp.append(ln+k if ln else 0)
put('namespace mini',0)
for k,t,l in toks:
    if k=='decl': put(t,l)
put('pub fn page_orders(mut out: html.Interpolator, Request: Req, Page: PageInfo) needs { sql.Db } fails { sql.Error } {',0)
lead=True
for k,t,l in toks:
    if k=='html':
        if lead and not t.strip(): continue
        lead=False; out.append('    out.lit(%s)'%json.dumps(t,ensure_ascii=False).replace('$','$$')); mp.append(l)
    elif k=='expr': put('    out.val(%s)'%t.strip(),l)
    elif k=='code': put(t,l)
put('}',0)
open(sys.argv[2],'w').write('\n'.join(out)+'\n'); json.dump(mp,open(sys.argv[2]+'.map','w'))
