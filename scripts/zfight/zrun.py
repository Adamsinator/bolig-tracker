# Z-fighting detector for villaskitse.html. Serve the repo (python3 -m http.server 8777) and run:
#   python3 scripts/zfight/zrun.py 1   (exact ties)   |   python3 scripts/zfight/zrun.py 4   (4x depth-precision margin)
# Renders every mesh with a unique ID colour twice (draw order reversed, near plane / weak) and counts pixels whose winner changes.
import asyncio,json,sys,math
from playwright.async_api import async_playwright
ZF=open('scripts/zfight/zf.js').read()
weak=float(sys.argv[1]) if len(sys.argv)>1 else 40
def orbit(r,ph,n,ty=2):
    return [{'p':[r*math.sin(ph)*math.sin(2*math.pi*i/n),ty+r*math.cos(ph),r*math.sin(ph)*math.cos(2*math.pi*i/n)],'t':[0,ty,0]} for i in range(n)]
EXT=orbit(30,1.0,8)+orbit(16,1.2,6)+orbit(60,0.8,4)
DOLL=orbit(18,0.8,6)
WALK=[{'p':[x,1.62,z],'t':[x+math.sin(a)*3,1.4,z+math.cos(a)*3],'near':.05} for x,z in [(-2,-1),(2,1),(0,2)] for a in [0,1.6,3.2,4.8]]
RUNS=[('murermester',"s=>{}"),('bedre',"s=>{}"),('landhus',"s=>{}"),('patricier',"s=>{}"),('funkis',"s=>{}"),('kubisk',"s=>{}"),('langhus',"s=>{}"),('svensk',"s=>{}"),('nordisk',"s=>{}"),('typehus',"s=>{}"),
 ('murermester',"s=>{s.pool=1;s.garage=1;s.carp=1;s.anneks=1;s.udestue=1;s.pv=1;s.ter='træ';s.kaelder='lys'}"),
 ('funkis',"s=>{s.pool=1;s.garage=1;s.carp=1;s.anneks=1;s.pv=1;s.kaelder='fritlagt';s.plot.fall=2}"),
 ('murermester',"s=>{s.roof='valm'}"),('murermester',"s=>{s.roof='mansard'}"),('murermester',"s=>{s.roof='halvvalm'}"),('murermester',"s=>{s.roof='pult'}")]
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--use-gl=swiftshader','--enable-webgl'])
        d=await b.new_page(viewport={'width':1000,'height':700});errs=[];d.on('pageerror',lambda e:errs.append(str(e)))
        await d.goto('http://localhost:8777/villaskitse.html');await d.wait_for_timeout(2500)
        await d.evaluate("localStorage.clear()");await d.reload();await d.wait_for_timeout(2500)
        agg={};tot=0
        for t,f in RUNS:
            await d.evaluate(f"__dbg.tpl('{t}')");await d.evaluate("__dbg.mut(s=>{s.pool=0;s.garage=0;s.carp=0;s.anneks=0;s.udestue=0;s.pv=0;s.kaelder='ingen';s.plot.fall=0})");await d.evaluate(f"__dbg.mut({f})");await d.wait_for_timeout(200)
            for v,views in [('ext',EXT),('doll',DOLL),('walk',WALK)]:
                await d.evaluate(f"[...document.querySelectorAll('#vbar button')].find(b=>b.dataset.v=='{v}').click()");await d.wait_for_timeout(200)
                r=await d.evaluate(ZF,{'views':views,'weak':weak})
                tot+=r['total']
                for h in r['pairs']:
                    k=' <> '.join(sorted([h['a'].split(' @')[0],h['b'].split(' @')[0]]))
                    e=agg.setdefault(k,{'n':0,'ex':f"{t}/{f[:30]}/{v} {h['a']} | {h['b']}"});e['n']+=h['n']
            print(t,f[:25],tot,flush=True)
        L=sorted(agg.items(),key=lambda x:-x[1]['n'])
        json.dump(L,open('/tmp/zfight.json','w'),indent=0)
        print('TOTAL',tot,'ERR',errs[:3])
        for k,e in L[:45]:print(e['n'],'|',k,'||',e['ex'])
        await b.close()
asyncio.run(main())
