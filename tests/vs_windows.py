#!/usr/bin/env python3
"""Villaskitse – tilfældige flytninger af vinduer og døre.

Tjekker, at en åbning ender præcis dér, hvor placeOpen() siger, at den holder sig inden for
facaden, og at to åbninger aldrig overlapper. Brug: python3 tests/vs_windows.py [antal] [seed] [url]
"""
import asyncio, os, sys
from playwright.async_api import async_playwright
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
URL = sys.argv[3] if len(sys.argv) > 3 else "http://localhost:8777/villaskitse.html"
JS = """([N,seed,m])=>{let q=seed;const R=()=>(q=(q*16807)%2147483647)/2147483647,bad=[];let ok=0,no=0;__dbg.mut(new Function('s',m));
for(let i=0;i<N;i++){const L=__dbg.ops(),o=L[Math.floor(R()*L.length)];if(o.id=='d:front:door')continue;const rs=o.k=='win'&&R()<.4,r=__dbg.place(o.id,R()*o.len,R()*7,rs?.4+R()*2:undefined,rs?.4+R()*1.6:undefined);if(!r){no++;continue}ok++;
 const M=__dbg.ops(),n=M.find(x=>x.id==o.id);if(!n){bad.push(['væk',o.id]);continue}
 if(Math.abs(n.s-r.s)>.02||o.k=='win'&&Math.abs(n.y-r.y)>.02)bad.push(['flyttet efter placering',o.id,r.s,n.s,r.y,n.y]);
 M.forEach(a=>{if(a.s-a.w/2<.2||a.s+a.w/2>a.len-.2)bad.push(['uden for facaden',a.id,a.s,a.w,a.len]);M.forEach(b=>{if(a.id<b.id&&a.fk==b.fk&&(a.k=='dormer')==(b.k=='dormer')&&Math.abs(a.s-b.s)<(a.w+b.w)/2+.05)bad.push(['overlap',a.id,b.id])})});if(bad.length>3)break}
return {ok,no,bad}}"""
CASES = ["", "s.fl=2;s.pano=1", "s.shape='L'", "s.shape='U';s.fl=1", "s.rd='z';s.fl=1.5", "s.roof='flad';s.fl=2", "s.roof='pult';s.fl=1.5", "s.w=7;s.d=7", "s.fl=2.5;s.roof='halvvalm'", "s.roof='mansard';s.fl=1.5"]


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"), args=["--use-gl=swiftshader", "--enable-webgl"])
        pg = await b.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        await pg.goto(URL); await pg.wait_for_timeout(1500); fail = 0
        for i, c in enumerate(CASES):
            await pg.evaluate("__dbg.tpl('murermester');__dbg.mut(s=>{s.shape='I';s.rd='x';s.pano=0})")
            r = await pg.evaluate(JS, [N, SEED + i, c]); fail += len(r["bad"])
            print(f"{c or 'standard':28} ok {r['ok']:3}  ingen plads {r['no']:3}  fejl {r['bad'][:3]}")
        print("sidefejl", errs[:3]); await b.close(); sys.exit(1 if fail or errs else 0)

asyncio.run(main())
