#!/usr/bin/env python3
"""Villaskitse: målte tagformer pr. bygning fra Danmarks Højdemodel (DHM/Overflade).

For hver OSM-bygning i data/vs/osm/<flise>.json findes rygningsretning, taghældning, rygningshøjde,
valme og fløje ud fra overflademodellen (1 m gitter) minus terrænet (data/vs/dhm).
Output data/vs/roof/<tx>_<ty>.json:
  {"o":[x0,y0],"n":<antal bygninger i osm-flisen>,"h":<kontrolsum af første punkter>,
   "c":"<base64 gzip uint8: antal tagstykker pr. bygning>","d":"<base64 gzip int16 LE, 9 tal pr. tagstykke>"}
  9 tal: cx, cy (dm fra o), retning af rygning (0,1 grad), længde, bredde (dm), rygningshøjde (cm over terræn),
         hældning (tan*1000, 0 = fladt), rygningens forskydning fra midten (dm), valm (bit 1 = start, 2 = slut)
Kilde: Datafordelerens WCS (dhm_overflade), Klimadatastyrelsen – frie data.
"""
import base64, ctypes, gzip, io, json, math, os, subprocess, sys, time, urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
VS = os.path.join(HERE, "..", "data", "vs")
OUT = os.path.join(VS, "roof")
K = os.environ.get("DATAFORDELER_API", "").strip()
URL = ("https://wcs.datafordeler.dk/DHMNedboer/dhm_wcs/1.0.0/WCS?apikey={k}&service=WCS&version=1.0.0&request=GetCoverage"
       "&coverage=dhm_overflade&crs=EPSG:25832&bbox={x0},{y0},{x1},{y1}&width={n}&height={n}&format=GTiff")
T, N = 2000, 2000
SO = "/tmp/vs_roof.so"
LIB = None


def lib():
    global LIB
    if LIB is None:
        LIB = ctypes.CDLL(SO)
    return LIB


def build():
    subprocess.check_call(["gcc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", SO, os.path.join(HERE, "vs_roof.c"), "-lm"])


def fetch(tx, ty):
    d = os.environ.get("VS_DSM_DIR")
    if d:
        return np.load(os.path.join(d, f"{tx}_{ty}_overflade.npz"))["h"].astype(np.float32) / 100
    import tifffile
    x0, y0 = tx * T, ty * T
    u = URL.format(k=K, x0=x0, y0=y0, x1=x0 + T, y1=y0 + T, n=N)
    err = ""
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "bolig-tracker-villaskitse"}), timeout=300) as r:
                b = r.read()
            if b[:2] not in (b"II", b"MM"):
                raise RuntimeError("ikke TIFF: " + b[:200].decode("utf-8", "replace"))
            a = np.asarray(tifffile.imread(io.BytesIO(b)), dtype=np.float32)
            return a[..., 0] if a.ndim == 3 else a
        except Exception as e:
            err = str(e).replace(K, "***")[:300] if K else str(e)[:300]
            time.sleep(4 * (i + 1))
    raise RuntimeError(err)


def terrain(k):
    d = json.load(open(os.path.join(VS, "dhm", k + ".json")))
    n, m = d["n"], d["m"]
    D = np.frombuffer(gzip.decompress(base64.b64decode(d["d"])), "<i2").reshape(m, n).astype(np.int64).copy()
    D[:, 0] = np.cumsum(D[:, 0]) + d["b"]
    return np.cumsum(D, axis=1).astype(np.float32) / 10, d["s"]


def bil(H, c, r):
    m, n = H.shape
    c = np.clip(c, 0, n - 1.001); r = np.clip(r, 0, m - 1.001)
    c0 = c.astype(int); r0 = r.astype(int); fx = c - c0; fy = r - r0
    return H[r0, c0] * (1 - fx) * (1 - fy) + H[r0, c0 + 1] * fx * (1 - fy) + H[r0 + 1, c0] * (1 - fx) * fy + H[r0 + 1, c0 + 1] * fx * fy


def inside(px, py, P):
    x1, y1 = P[:, 0], P[:, 1]; x2, y2 = np.roll(x1, -1), np.roll(y1, -1)
    px = px[:, None]; py = py[:, None]
    dy = np.where(y2 == y1, 1e-9, y2 - y1)
    c = ((y1 > py) != (y2 > py)) & (px < (x2 - x1) * (py - y1) / dy + x1)
    return (c.sum(1) & 1).astype(bool)


def edge_dist(px, py, P):
    A = P; B = np.roll(P, -1, 0); V = B - A; L = np.maximum((V ** 2).sum(1), 1e-9)
    dx = px[:, None] - A[:, 0]; dy = py[:, None] - A[:, 1]
    t = np.clip((dx * V[:, 0] + dy * V[:, 1]) / L, 0, 1)
    return np.hypot(dx - t * V[:, 0], dy - t * V[:, 1]).min(1)


def domdir(P):
    V = np.roll(P, -1, 0) - P; L = np.hypot(V[:, 0], V[:, 1])
    a = np.degrees(np.arctan2(V[:, 1], V[:, 0])) % 90
    k = np.arange(0, 90, .5)
    d = np.abs((a[:, None] - k + 45) % 90 - 45)
    s = (L[:, None] * np.maximum(0, 1 - d / 4)).sum(0)
    return math.radians(k[int(s.argmax())])


def cuts(v):
    o = []
    for x in np.sort(v):
        if not o or x - o[-1] > .7:
            o.append(float(x))
    return o


def rects(Q, swap):
    """del et retvinklet omrids i rektangler (rækker langs a, ens rækker slås sammen)"""
    if swap:
        Q = Q[:, ::-1]
    A, B = cuts(Q[:, 0]), cuts(Q[:, 1])
    if not (2 <= len(A) <= 24 and 2 <= len(B) <= 24):
        return None
    mx = (np.array(A[:-1]) + np.array(A[1:])) / 2
    out, prev = [], {}
    for j in range(len(B) - 1):
        ins = inside(mx, np.full(len(mx), (B[j] + B[j + 1]) / 2), Q); cur = {}; i = 0
        while i < len(mx):
            if ins[i]:
                s = i
                while i < len(mx) and ins[i]:
                    i += 1
                r = prev.get((s, i))
                if r is not None:
                    r[3] = B[j + 1]
                else:
                    r = [A[s], A[i], B[j], B[j + 1]]; out.append(r)
                cur[(s, i)] = r
            else:
                i += 1
        prev = cur
    # smalle strimler lægges til en nabo med samme udstrækning eller droppes
    out = [r for r in out if min(r[1] - r[0], r[3] - r[2]) >= 2.4]
    out = sorted(out, key=lambda r: -(r[1] - r[0]) * (r[3] - r[2]))[:8]
    if not out:
        return None
    return [[r[2], r[3], r[0], r[1]] for r in out] if swap else out


def one(P, dsm, ter, ts):
    x, y = P[:, 0], P[:, 1]
    ar = abs(float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum()) / 2)
    if ar < 12 or ar > 20000 or x.min() < -30 or y.min() < -30 or x.max() > T + 30 or y.max() > T + 30:
        return []
    c0, c1 = max(0, int(x.min())), min(N - 1, int(x.max()) + 1); r0, r1 = max(0, int(T - y.max())), min(N - 1, int(T - y.min()) + 1)
    if c1 - c0 < 2 or r1 - r0 < 2:
        return []
    step = 1 if ar < 2500 else 2 if ar < 9000 else 3
    cc, rr = np.meshgrid(np.arange(c0, c1 + 1, step), np.arange(r0, r1 + 1, step)); cc = cc.ravel(); rr = rr.ravel()
    px = cc + .5; py = T - rr - .5
    m = inside(px, py, P); px, py, cc, rr = px[m], py[m], cc[m], rr[m]
    if len(px) < 6:
        return []
    if ar > 40:
        k = edge_dist(px, py, P) > .55
        if k.sum() >= 12:
            px, py, cc, rr = px[k], py[k], cc[k], rr[k]
    g = float(np.mean(bil(ter, x / ts - .5, (T - y) / ts - .5)))
    h = dsm[rr, cc] - g
    if np.median(h) < 1.7:      # findes ikke (endnu) i højdemodellen
        return []
    k = h > max(1.2, float(np.median(h)) * .35)
    if k.mean() < .6:
        return []
    px, py, h = px[k], py[k], h[k]
    th = domdir(P); u = np.array([math.cos(th), math.sin(th)]); v = np.array([-u[1], u[0]]); Q = np.stack([P @ u, P @ v], 1)
    a = (px * u[0] + py * u[1]).astype(np.float32); b = (px * v[0] + py * v[1]).astype(np.float32); h = h.astype(np.float32)
    a0, a1, b0, b1 = Q[:, 0].min(), Q[:, 0].max(), Q[:, 1].min(), Q[:, 1].max(); fill = ar / max(1, (a1 - a0) * (b1 - b0))
    cand = []
    if fill > .82:
        cand.append([[a0, a1, b0, b1]])
    if len(P) > 4 or fill <= .82:
        for sw in (0, 1):
            r = rects(Q, sw)
            if r and r not in cand:
                cov = sum((q[1] - q[0]) * (q[3] - q[2]) for q in r)
                if .6 * ar < cov < 1.15 * ar:
                    cand.append(r)
    if not cand:
        if fill > .6:
            cand = [[[a0, a1, b0, b1]]]
        else:
            return []
    n = len(a); pen = 5 + .045 * n; L = lib(); best = None; F = ctypes.POINTER(ctypes.c_float)
    out = (ctypes.c_float * 240)(); cst = ctypes.c_float()
    for r in cand:
        ri = np.asarray(r, np.float32).ravel(); ri[1::4] += .01; ri[3::4] += .01
        nr = L.roof_fit(n, a.ctypes.data_as(F), b.ctypes.data_as(F), h.ctypes.data_as(F), len(r), ri.ctypes.data_as(F), ctypes.c_float(pen), max(len(r), 5 if ar > 90 else 2), out, ctypes.byref(cst))
        cov = sum(int(((a >= q[0]) & (a < q[1] + .02) & (b >= q[2]) & (b < q[3] + .02)).sum()) for q in r)
        c = cst.value + max(0, n - cov)
        if best is None or c < best[0]:
            best = (c, np.array(out[:nr * 10]).reshape(nr, 10))
    c, R = best
    if c / n > .95:              # træer eller rod – så hellere gættet i browseren
        return []
    res = []
    for q in R:
        A0, A1, B0, B1, ax, cr, rg, s, hip, _ = q
        ca, cb = (A0 + A1) / 2, (B0 + B1) / 2; cx, cy = u * ca + v * cb
        if ax:
            ang = th + math.pi / 2; Ln, W, off = B1 - B0, A1 - A0, -(cr - ca)
        else:
            ang = th; Ln, W, off = A1 - A0, B1 - B0, cr - cb
        if s == 0:
            off = 0; ang, Ln, W = th, A1 - A0, B1 - B0
        if rg < 1.8 or rg > 90:
            continue
        # tagfoden må ikke ende under 1,9 m
        far = W / 2 + abs(off)
        s = min(s, max(0, (rg - 1.9) / far))
        res.append([cx * 10, cy * 10, (math.degrees(ang) % 360) * 10, Ln * 10, W * 10, rg * 100, s * 1000, off * 10, hip])
    return res


def tile(k):
    tx, ty = map(int, k.split("_"))
    O = json.load(open(os.path.join(VS, "osm", k + ".json")))["b"]
    if not O:
        return k, 0, 0
    dsm = fetch(tx, ty); ter, ts = terrain(k)
    dsm = np.where(np.isfinite(dsm) & (dsm > -50) & (dsm < 400), dsm, -50)
    cnt, dat = [], []
    for r in O:
        P = np.array(r[3:], np.float64).reshape(-1, 2) / 10
        if len(P) > 3 and np.allclose(P[0], P[-1]):
            P = P[:-1]
        try:
            q = one(P, dsm, ter, ts) if len(P) >= 3 else []
        except Exception as e:
            print(k, "bygning:", repr(e)[:150], flush=True); q = []
        cnt.append(len(q)); dat += q
    d = np.clip(np.round(np.array(dat, np.float64).reshape(-1, 9)), -32768, 32767).astype("<i2")
    z = lambda b: base64.b64encode(gzip.compress(b, 9)).decode()
    # kolonnevis lagring pakker bedre
    json.dump({"o": [tx * T, ty * T], "n": len(O), "h": int(sum(r[3] + r[4] for r in O) % 1000003), "k": len(d), "c": z(np.array(cnt, np.uint8).tobytes()), "d": z(d.T.tobytes())},
              open(os.path.join(OUT, k + ".json"), "w"), separators=(",", ":"))
    return k, len(O), sum(1 for c in cnt if c)


def main():
    os.makedirs(OUT, exist_ok=True); build()
    ks = sorted(f[:-5] for f in os.listdir(os.path.join(VS, "osm")) if f[0].isdigit() and f.endswith(".json") and os.path.exists(os.path.join(VS, "dhm", f)))
    only = os.environ.get("VS_ONLY")
    if only:
        ks = only.split(",")
    elif not os.environ.get("VS_FORCE"):
        ks = [k for k in ks if not os.path.exists(os.path.join(OUT, k + ".json"))]
    st = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tiles": len(ks), "ok": 0, "bygninger": 0, "maalt": 0, "errors": []}
    t0 = time.time(); lim = float(os.environ.get("VS_MAXMIN", "330")) * 60
    with ProcessPoolExecutor(int(os.environ.get("VS_PROC", "8"))) as ex:
        fs = {ex.submit(tile, k): k for k in ks}
        for i, f in enumerate(as_completed(fs)):
            try:
                k, n, m = f.result(); st["ok"] += 1; st["bygninger"] += n; st["maalt"] += m
            except Exception as e:
                st["errors"].append([fs[f], str(e)[:200]])
            if i % 20 == 0:
                print(i + 1, len(ks), st["ok"], st["maalt"], round(time.time() - t0), "s", flush=True)
            if time.time() - t0 > lim:
                st["afbrudt"] = True; [g.cancel() for g in fs]; break
    st["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    json.dump(st, open(os.path.join(OUT, "_status.json"), "w"), indent=1); print(st)


if __name__ == "__main__":
    main()
