#!/usr/bin/env python3
"""Villaskitse – forslag ud fra behov, på tværs af stil, etager, soverum og kontor.

Tjekker antal soverum, at rummene dækker huset uden overlap, at døre sidder på en rumgrænse,
at vinduer ikke rammer en skillevæg, og tæller forslag, der vises med et regelforbehold på standardgrunden.
Brug: python3 tests/vs_suggest.py [url]
"""
import asyncio, os, sys
from playwright.async_api import async_playwright
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8777/villaskitse.html"
JS = """tpl=>{const bad=[],none=[];let ok=0,ms=0,rule=0;
for(const n of [1,2,3,4,5,6])for(const k of [false,true])for(const fl of ['en','flere']){const N={n,k,fl,b:0,tpl},id=[tpl,n,k?'kontor':'',fl].join(' '),t=performance.now(),R=__dbg.suggestRaw(N);ms=Math.max(ms,performance.now()-t);if(!R.length)none.push(id);
 R.forEach(o=>{ok++;const q=o.q,e=(m,...x)=>bad.push([id+' '+q.fl+'pl '+q.w+'x'+q.d,m,...x]);if(o.beds!=n)e('soverum',o.beds);if(k&&!o.office)e('mangler kontor');if(o.L.length)rule++
  q.plan.fl.forEach((f,fi)=>{let A=0;f.rooms.forEach((r,i)=>{A+=(r[3]-r[1])*(r[4]-r[2]);const w=(r[3]-r[1])*q.w,d=(r[4]-r[2])*q.d;if(/ærelse/.test(r[0])&&(w<2.35||d<2.35))e('smalt soverum',r[0],w.toFixed(2),d.toFixed(2));
    f.rooms.forEach((s,j)=>{if(j>i&&Math.min(r[3],s[3])-Math.max(r[1],s[1])>.004&&Math.min(r[4],s[4])-Math.max(r[2],s[2])>.004)e('overlap',fi,r[0],s[0])})});if(Math.abs(A-1)>.01)e('areal',fi,A.toFixed(3));
   const touch=new Set();f.doors.forEach(D=>{const v=D[0]=='v',c=D[2],l=D[1],h=D[3]/2/(v?q.d:q.w)-.002,S=f.rooms.map((r,i)=>[r,i]).filter(([r])=>v?(Math.abs(r[1]-l)<.003||Math.abs(r[3]-l)<.003)&&c-h>=r[2]-.003&&c+h<=r[4]+.003:(Math.abs(r[2]-l)<.003||Math.abs(r[4]-l)<.003)&&c-h>=r[1]-.003&&c+h<=r[3]+.003);if(S.length!=2)e('dør uden for væg',fi,D.join(','));S.forEach(x=>touch.add(x[1]))});
   f.rooms.forEach((r,i)=>{if(!touch.has(i))e('rum uden dør',fi,r[0])})});
  const fls=q.fl==2?[0,1]:[0];__dbg.opsOf(q).filter(w=>w.k=='win'&&fls.includes(w.fl)).forEach(w=>{const P=q.plan.fl[w.fl].rooms,W=q.w,D=q.d;P.forEach(r=>{let a,b;const x0=r[1]*W,x1=r[3]*W,z0=r[2]*D,z1=r[4]*D;if(w.f=='front'&&r[2]<.01)[a,b]=[W-x1,W-x0];else if(w.f=='back'&&r[4]>.99)[a,b]=[x0,x1];else if(w.f=='left'&&r[1]<.01)[a,b]=[z0,z1];else if(w.f=='right'&&r[3]>.99)[a,b]=[D-z1,D-z0];else return;if(w.s-w.w/2<a-.02&&w.s+w.w/2>a+.05&&a>.3)e('vindue på skillevæg',w.id,r[0])})})})}
return {ok,none,bad,ms:Math.round(ms),rule}}"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), args=["--use-gl=swiftshader", "--enable-webgl"])
        pg = await b.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        await pg.goto(URL); await pg.wait_for_timeout(1500); fail = 0
        for t in await pg.evaluate("__dbg.tpls()"):
            r = await pg.evaluate(JS, t); fail += len(r["bad"])
            print(f"{t:14} forslag {r['ok']:3}  uden forslag {len(r['none']):2}  langsomst {r['ms']} ms  med regelforbehold {r['rule']}  fejl {len(r['bad'])}", *r["bad"][:5], sep="\n     " if r["bad"] else " ")
            if r["none"]: print("      ingen:", "; ".join(r["none"][:6]))
        print("sidefejl", errs[:3]); await b.close(); sys.exit(1 if fail or errs else 0)

asyncio.run(main())
