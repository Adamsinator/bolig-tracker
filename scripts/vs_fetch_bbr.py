#!/usr/bin/env python3
"""Villaskitse: bygningsdata fra BBR (offentlige data via Datafordeleren).

Henter alle bygninger i Region Hovedstaden (de samme 28 kommuner som resten
af Villaskitse) med koordinat, etager, udnyttet tagetage, materialer, år og
anvendelse, og lægger dem i 2x2 km fliser i EPSG:25832, så Villaskitse kan
vise det nuværende hus og naboerne med rigtige etager og materialer.

Uafhængig af boligtrackers egne BBR-filer (data/bbr*.json).
Output: data/vs/bbr/<tx>_<ty>.json  {"o":[x0,y0],"f":[...felter],"b":[flad liste]}
Koordinater i decimeter relativt til flisens hjørne.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API_KEY = os.environ["DATAFORDELER_API"]
UA = {"User-Agent": "bolig-tracker-villaskitse/1.0 (+https://github.com/Adamsinator/bolig-tracker)"}
BBR = "https://graphql.datafordeler.dk/BBR/v3"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "vs", "bbr")
TILE = 2000
PAGE = 1000
KOMMUNER = [
    "0101", "0147", "0157", "0173", "0230", "0159", "0190", "0201", "0219", "0223",
    "0151", "0163", "0240", "0210", "0165", "0153", "0155", "0250", "0161", "0270",
    "0260", "0217", "0167", "0169", "0183", "0175", "0185", "0187",
]
# ønskede felter i rækkefølge; felter som Datafordeleren afviser fjernes automatisk
WANT = [
    "byg054AntalEtager", "byg044ArealAfUdnyttetDelAfTagetage", "byg041BebyggetAreal",
    "byg038SamletBygningsareal", "byg032YdervaeggensMateriale", "byg033Tagdaekningsmateriale",
    "byg026Opfoerelsesaar", "byg021BygningensAnvendelse", "status",
]
STATUS = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "log": []}


def log(m):
    print(m, flush=True)
    STATUS["log"].append(m)


def save_status():
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "_status.json"), "w", encoding="utf-8") as fh:
        json.dump(STATUS, fh, ensure_ascii=False, indent=1)


def post(query, tries=5):
    body = json.dumps({"query": query}).encode()
    for i in range(tries):
        try:
            req = urllib.request.Request(f"{BBR}?apiKey={API_KEY}", data=body,
                                         headers={**UA, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            if "errors" in data:
                return None, json.dumps(data["errors"], ensure_ascii=False)[:800]
            return data, None
        except urllib.error.HTTPError as ex:
            detail = ""
            try:
                detail = ex.read().decode("utf-8", "replace")[:500]
            except Exception:
                pass
            if i == tries - 1:
                return None, f"HTTP {ex.code} {detail}"
        except Exception as ex:
            if i == tries - 1:
                return None, str(ex)
        time.sleep(2 * (i + 1))
    return None, "ukendt"


def q(code, fields, cursor, first=PAGE):
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    after = f'after: "{cursor}"' if cursor else ""
    return (f'query {{ BBR_Bygning(first: {first} {after} registreringstid: "{now}" virkningstid: "{now}" '
            f'where: {{ kommunekode: {{ eq: "{code}" }} }}) {{ pageInfo {{ hasNextPage endCursor }} '
            f'nodes {{ byg404Koordinat {{ {KSUB} }} {" ".join(fields)} }} }} }}')


NUM = re.compile(r"-?\d+(?:\.\d+)?")


def coord(v):
    if v is None:
        return None
    s = v if isinstance(v, str) else json.dumps(v)
    n = [float(x) for x in NUM.findall(s)]
    # første talpar der ligner UTM32 (x 400k-900k, y 6.0M-6.5M)
    for i in range(len(n) - 1):
        if 300000 < n[i] < 950000 and 6000000 < n[i + 1] < 6500000:
            return n[i], n[i + 1]
    return None


def ival(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


KSUB = "wkt"


def main():
    global KSUB
    fields = list(WANT)
    data, err = post('query { __type(name: "SpatialPointEpsg25832Type") { fields { name type { name kind ofType { name kind } } } } }')
    log(f"koordinattype: {json.dumps(data, ensure_ascii=False)[:600] if data else err}")
    try:
        fl = data["data"]["__type"]["fields"]
        sc = [f["name"] for f in fl if (f["type"].get("kind") == "SCALAR" or (f["type"].get("ofType") or {}).get("kind") == "SCALAR")]
        KSUB = " ".join(sc) or "wkt"
    except Exception as ex:
        log(f"introspektion fejlede: {ex}")
    log(f"koordinat-subfelter: {KSUB}")
    # probe: fjern felter der giver fejl
    for _ in range(len(WANT) + 1):
        data, err = post(q("0219", fields, None, 3))
        if data:
            break
        bad = [f for f in fields if f in (err or "")]
        log(f"probe fejl: {err[:300]}")
        if not bad:
            save_status()
            sys.exit(1)
        for f in bad:
            fields.remove(f)
        log(f"fjerner felter: {bad}")
    nodes = data["data"]["BBR_Bygning"]["nodes"]
    log(f"felter: {fields}; eksempel: {json.dumps(nodes[:2], ensure_ascii=False)[:600]}")
    STATUS["fields"] = fields
    buckets = {}
    stat_count = {}
    total = 0
    for code in KOMMUNER:
        cursor, n = None, 0
        t0 = time.time()
        while True:
            data, err = post(q(code, fields, cursor))
            if not data:
                log(f"{code}: fejl {err}")
                break
            blk = data["data"]["BBR_Bygning"]
            for nd in blk["nodes"]:
                c = coord(nd.get("byg404Koordinat"))
                if not c:
                    continue
                st = str(nd.get("status"))
                stat_count[st] = stat_count.get(st, 0) + 1
                x, y = c
                tx, ty = int(x // TILE), int(y // TILE)
                b = buckets.setdefault((tx, ty), [])
                b += [round((x - tx * TILE) * 10), round((y - ty * TILE) * 10)] + [ival(nd.get(f)) for f in fields]
                n += 1
            if not blk["pageInfo"]["hasNextPage"]:
                break
            cursor = blk["pageInfo"]["endCursor"]
        total += n
        log(f"{code}: {n} bygninger ({time.time() - t0:.0f}s)")
        save_status()
    os.makedirs(OUT, exist_ok=True)
    for (tx, ty), b in buckets.items():
        with open(os.path.join(OUT, f"{tx}_{ty}.json"), "w", encoding="utf-8") as fh:
            json.dump({"o": [tx * TILE, ty * TILE], "f": ["x", "y"] + fields, "b": b}, fh, separators=(",", ":"))
    STATUS["status_codes"] = stat_count
    STATUS["tiles"] = len(buckets)
    STATUS["total"] = total
    log(f"færdig: {total} bygninger i {len(buckets)} fliser")
    save_status()


if __name__ == "__main__":
    main()
