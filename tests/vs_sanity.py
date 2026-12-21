#!/usr/bin/env python3
"""Villaskitse – automatisk realisme-scanner.

Åbner Villaskitse på en række tilfældige adresser i Region Hovedstaden og tjekker
hele scenen med __vs.audit(): tag der rager ud, urealistiske højder, bygninger der
overlapper, bygninger på vejen, hække/træer inde i huse – og eget hus mod skel og
eksisterende bygninger (problems()).

Brug:  python3 tests/vs_sanity.py [antal] [seed] [url]
Kræver playwright + en Chrome med WebGL (fx --use-gl=swiftshader).
"""
import asyncio, json, random, sys, os, glob
from playwright.async_api import async_playwright

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
URL = sys.argv[3] if len(sys.argv) > 3 else "http://localhost:8777/villaskitse.html"
HERE = os.path.dirname(os.path.abspath(__file__))
# VS_BBOX="lat0,lat1,lon0,lon1;..." begrænser til bestemte områder
BBOX = [tuple(map(float, q.split(","))) for q in os.environ.get("VS_BBOX", "").split(";") if q]
CHROME = os.environ.get("CHROME", "/usr/bin/google-chrome")


def pick():
    rnd = random.Random(SEED)
    files = sorted(glob.glob(os.path.join(HERE, "..", "data", "vs", "adr", "*.json")))
    out = []
    while len(out) < N:
        f = json.load(open(rnd.choice(files), encoding="utf-8"))
        i = rnd.randrange(0, len(f) // 3) * 3
        t = f[i]
        if BBOX and not any(a <= f[i + 1] <= b and c <= f[i + 2] <= d for a, b, c, d in BBOX):
            continue
        if "," in t and not any(x in t for x in (" st.", " th", " tv", " mf", ". sal")):  # helst villaer
            out.append(t)
    return out


async def main():
    adrs = pick()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, args=["--use-gl=swiftshader", "--enable-webgl"])
        pg = await b.new_page(viewport={"width": 1100, "height": 760})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        await pg.goto(URL)
        await pg.wait_for_timeout(1500)
        await pg.evaluate("localStorage.clear();localStorage.setItem('vsTourOffered','1')")
        await pg.reload()
        await pg.wait_for_timeout(2000)
        tot = {}
        bad = []
        for a in adrs:
            await pg.evaluate("a=>__dbg.find(a)", a)
            await pg.wait_for_timeout(6500)
            await pg.evaluate("__dbg.mut(s=>{s.oldView='begge'})")
            await pg.wait_for_timeout(700)
            r = await pg.evaluate("({au:__vs.audit(),pr:__dbg.problems(),adr:__dbg.S().plot.adr})")
            iss = r["au"]["issues"]
            for x in iss:
                tot[x["k"]] = tot.get(x["k"], 0) + 1
            own = [q for q in r["pr"] if any(w in q for w in ("skel", "oven i", "står ikke"))]
            line = f"{a[:44]:44} bygn {r['au']['n']:3}  fund {len(iss):2}  " + "; ".join(sorted({x['k'] for x in iss}))
            if own:
                line += "  | eget hus: " + "; ".join(own)
            print(line, flush=True)
            if iss or own:
                bad.append({"adr": a, "issues": iss[:12], "own": own})
        print("\nOPSUMMERING", json.dumps(tot, ensure_ascii=False), "sidefejl:", len(errs))
        json.dump(bad, open("/tmp/vs_sanity.json", "w"), ensure_ascii=False, indent=1)
        await b.close()

asyncio.run(main())
