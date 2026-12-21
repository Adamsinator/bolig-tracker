#!/usr/bin/env python3
"""Villaskitse: matrikelgrænser (jordstykker) for Region Hovedstaden som fliser.

Kilde: Matriklen (MAT v2, entiteten Lodflade) via Datafordelerens GraphQL —
frie grunddata fra Klimadatastyrelsen. Ingen data fra boligportaler.

Output: data/vs/mat/<tx>_<ty>.json, én fil pr. 2x2 km flise i EPSG:25832.
Hvert jordstykke ligger i den flise, hvor dets tyngdepunkt er, så klienten
henter flisen under adressen plus de 8 naboer.

Format pr. flise:
  {"o":[x0,y0], "p":[[x1,y1,x2,y2,...], ...]}
  koordinater i decimeter relativt til flisens hjørne (heltal).

Introspection er slået fra på API'et, så scriptet starter med en probe og
skriver resultatet til data/vs/mat/_status.json — også ved fejl — så det kan
ses i repoet uden adgang til Actions-loggen.
"""
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request

API_KEY = os.environ.get("DATAFORDELER_API", "").strip()
UA = {"User-Agent": "bolig-tracker-villaskitse/1.0 (+https://github.com/Adamsinator/bolig-tracker)"}
MAT = "https://graphql.datafordeler.dk/MAT/v2"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
OUT = os.path.join(ROOT, "data", "vs", "mat")
STATUS = os.path.join(OUT, "_status.json")
TILE = 2000
PAGE = 500
status = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "log": []}


def log(msg):
    print(msg, flush=True)
    status["log"].append(msg)
    status["log"] = status["log"][-60:]


def save_status():
    os.makedirs(OUT, exist_ok=True)
    with open(STATUS, "w", encoding="utf-8") as fh:
        json.dump(status, fh, ensure_ascii=False, indent=1)


def wgs84_to_utm32(lat, lon):
    a, f, k0 = 6378137.0, 1 / 298.257222101, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi, lam, lam0 = math.radians(lat), math.radians(lon), math.radians(9)
    N = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    T = math.tan(phi) ** 2
    C = ep2 * math.cos(phi) ** 2
    A = math.cos(phi) * (lam - lam0)
    M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * phi))
    x = k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T ** 2 + 72 * C - 58 * ep2) * A ** 5 / 120) + 500000
    y = k0 * (M + N * math.tan(phi) * (A ** 2 / 2 + (5 - T + 9 * C + 4 * C ** 2) * A ** 4 / 24
                                       + (61 - 58 * T + T ** 2 + 600 * C - 330 * ep2) * A ** 6 / 720))
    return x, y


def post(query, tries=5):
    body = json.dumps({"query": query}).encode("utf-8")
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(f"{MAT}?apiKey={API_KEY}", data=body,
                                         headers={**UA, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.loads(r.read())
            if "errors" in data:
                return None, json.dumps(data["errors"], ensure_ascii=False)[:800]
            return data, None
        except urllib.error.HTTPError as ex:
            try:
                last = f"HTTP {ex.code}: " + ex.read().decode("utf-8", "replace")[:500]
            except Exception:
                last = f"HTTP {ex.code}"
        except Exception as ex:
            last = str(ex)[:300]
        time.sleep(2 * (i + 1))
    return None, last


NOW = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
TEMPORAL = [f'registreringstid: "{NOW}" virkningstid: "{NOW}"', ""]


def query(tile_wkt, cursor, temporal):
    after = f'after: "{cursor}"' if cursor else ""
    return (f'query {{ MAT_Lodflade(first: {PAGE} {after} {temporal} '
            f'where: {{ status: {{ eq: "Gældende" }} geometri: {{ intersects: {{ crs: 25832 wkt: "{tile_wkt}" }} }} }}) '
            f'{{ pageInfo {{ hasNextPage endCursor }} nodes {{ jordstykkeLokalId geometri {{ wkt }} }} }} }}')


def tile_wkt(tx, ty):
    x0, y0 = tx * TILE, ty * TILE
    x1, y1 = x0 + TILE, y0 + TILE
    return f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))"


NUM = re.compile(r"[-0-9.]+")


def parse_outer_ring(wkt):
    """POLYGON ((x y, ...), (hole)) -> outer ring as list of (x, y)."""
    if not wkt:
        return None
    s = wkt[wkt.find("(") + 1:]
    s = s.lstrip(" (")
    end = s.find(")")
    ring = s[:end] if end >= 0 else s
    pts = []
    for pair in ring.split(","):
        v = NUM.findall(pair)
        if len(v) >= 2:
            pts.append((float(v[0]), float(v[1])))
    return pts if len(pts) >= 4 else None


def simplify(pts, tol=0.15):
    """Douglas-Peucker på en lukket ring."""
    if len(pts) < 5:
        return pts

    def dp(a):
        if len(a) < 3:
            return a
        (x1, y1), (x2, y2) = a[0], a[-1]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1e-9
        best, bi = -1, 0
        for i in range(1, len(a) - 1):
            d = abs(dy * a[i][0] - dx * a[i][1] + x2 * y1 - y2 * x1) / L
            if d > best:
                best, bi = d, i
        if best > tol:
            return dp(a[:bi + 1])[:-1] + dp(a[bi:])
        return [a[0], a[-1]]

    ring = pts[:-1] if pts[0] == pts[-1] else pts[:]
    # split at the point farthest from the first to keep the ring stable
    far = max(range(len(ring)), key=lambda i: (ring[i][0] - ring[0][0]) ** 2 + (ring[i][1] - ring[0][1]) ** 2)
    out = dp(ring[:far + 1])[:-1] + dp(ring[far:] + [ring[0]])[:-1]
    return out if len(out) >= 3 else ring


def centroid(r):
    a = cx = cy = 0.0
    for i in range(len(r)):
        x1, y1 = r[i]
        x2, y2 = r[(i + 1) % len(r)]
        c = x1 * y2 - x2 * y1
        a += c
        cx += (x1 + x2) * c
        cy += (y1 + y2) * c
    if abs(a) < 1e-6:
        return sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r)
    return cx / (3 * a), cy / (3 * a)


def region_tiles():
    with open(os.path.join(ROOT, "data", "geo.json"), encoding="utf-8") as fh:
        geo = json.load(fh)
    tiles = set()
    for k in geo.values():
        for ring in k.get("rings") or []:
            us = [wgs84_to_utm32(lat, lon) for lon, lat in ring]
            xs, ys = [u[0] for u in us], [u[1] for u in us]
            for tx in range(int(min(xs) // TILE) - 1, int(max(xs) // TILE) + 2):
                for ty in range(int(min(ys) // TILE) - 1, int(max(ys) // TILE) + 2):
                    cx, cy = (tx + .5) * TILE, (ty + .5) * TILE
                    # tile kept if its centre is inside the ring or a ring vertex is in the tile
                    inside = False
                    j = len(us) - 1
                    for i in range(len(us)):
                        xi, yi = us[i]
                        xj, yj = us[j]
                        if (yi > cy) != (yj > cy) and cx < (xj - xi) * (cy - yi) / (yj - yi) + xi:
                            inside = not inside
                        j = i
                    if inside or any(tx * TILE <= x < (tx + 1) * TILE and ty * TILE <= y < (ty + 1) * TILE for x, y in us):
                        tiles.add((tx, ty))
    return sorted(tiles)


def main():
    os.makedirs(OUT, exist_ok=True)
    if not API_KEY:
        log("DATAFORDELER_API mangler")
        status["ok"] = False
        save_status()
        sys.exit(1)
    # probe: Jagtvej 13A, Hillerød-ish
    px, py = wgs84_to_utm32(55.93, 12.30)
    ptx, pty = int(px // TILE), int(py // TILE)
    temporal = None
    for t in TEMPORAL:
        data, err = post(query(tile_wkt(ptx, pty), None, t))
        if data:
            temporal = t
            n = len(data["data"]["MAT_Lodflade"]["nodes"])
            sample = data["data"]["MAT_Lodflade"]["nodes"][:1]
            log(f"probe ok (temporal={'ja' if t else 'nej'}): {n} lodflader i første side; eksempel {json.dumps(sample)[:300]}")
            break
        log(f"probe fejl (temporal={'ja' if t else 'nej'}): {err}")
    if temporal is None:
        status["ok"] = False
        save_status()
        sys.exit(1)

    only = os.environ.get("VS_ONLY_TILES")  # "tx_ty,tx_ty" til test
    tiles = [tuple(map(int, s.split("_"))) for s in only.split(",")] if only else region_tiles()
    log(f"{len(tiles)} fliser")
    buckets, seen, total = {}, set(), 0
    for n, (tx, ty) in enumerate(tiles):
        cursor, got = None, 0
        while True:
            data, err = post(query(tile_wkt(tx, ty), cursor, temporal))
            if not data:
                log(f"flise {tx}_{ty}: fejl {err}")
                break
            blk = data["data"]["MAT_Lodflade"]
            for nd in blk["nodes"]:
                jid = nd.get("jordstykkeLokalId")
                if not jid or jid in seen:
                    continue
                ring = parse_outer_ring((nd.get("geometri") or {}).get("wkt"))
                if not ring:
                    continue
                seen.add(jid)
                ring = simplify(ring)
                cx, cy = centroid(ring)
                key = (int(cx // TILE), int(cy // TILE))
                buckets.setdefault(key, []).append(ring)
                got += 1
            if not blk["pageInfo"]["hasNextPage"]:
                break
            cursor = blk["pageInfo"]["endCursor"]
        total += got
        if n % 50 == 0:
            log(f"{n + 1}/{len(tiles)} fliser, {total} jordstykker")
            status["progress"] = [n + 1, len(tiles), total]
            save_status()

    for (tx, ty), rings in buckets.items():
        x0, y0 = tx * TILE, ty * TILE
        p = []
        for r in rings:
            flat = []
            for x, y in r:
                flat += [round((x - x0) * 10), round((y - y0) * 10)]
            p.append(flat)
        with open(os.path.join(OUT, f"{tx}_{ty}.json"), "w", encoding="utf-8") as fh:
            json.dump({"o": [x0, y0], "p": p}, fh, separators=(",", ":"))
    status.update(ok=True, tiles=len(buckets), parcels=total, tile=TILE,
                  source="Matriklen (MAT v2 Lodflade) via Datafordeleren — Klimadatastyrelsen",
                  finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    log(f"færdig: {total} jordstykker i {len(buckets)} fliser")
    save_status()


if __name__ == "__main__":
    main()
