#!/usr/bin/env python3
"""Villaskitse: terræn fra Danmarks Højdemodel (DHM/Terræn) som fliser.

Kilde: Datafordelerens WCS (dhm_terraen), Klimadatastyrelsen – frie data.
For hver matrikelflise (2x2 km) hentes et 400x400 gitter (5 m) via WCS 1.0.0
med server-side resampling. Output data/vs/dhm/<tx>_<ty>.json:
  {"o":[x0,y0],"n":400,"s":5,"b":<min i dm>,"d":"<base64 gzip af int16 LE deltaer>"}
Rækkefølge: række 0 = nord (y1), kolonne 0 = vest (x0). Deltaer: første værdi i hver
række er forskel til forrige rækkes første værdi (første række mod b), resten forskel til
venstre nabo. Højder i decimeter. Hav/ingen data = b.
"""
import base64, gzip, io, json, os, sys, time, urllib.request, urllib.error
import numpy as np
import tifffile

K = os.environ.get("DATAFORDELER_API", "").strip()
URL = ("https://wcs.datafordeler.dk/DHMNedboer/dhm_wcs/1.0.0/WCS?apikey={k}&service=WCS&version=1.0.0&request=GetCoverage"
       "&coverage=dhm_terraen&crs=EPSG:25832&bbox={x0},{y0},{x1},{y1}&width={n}&height={n}&format=GTiff")
HERE = os.path.dirname(os.path.abspath(__file__))
MAT = os.path.join(HERE, "..", "data", "vs", "mat")
OUT = os.path.join(HERE, "..", "data", "vs", "dhm")
T, N = 2000, 400
st = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "errors": [], "ok": 0}


def save():
    json.dump(st, open(os.path.join(OUT, "_status.json"), "w"), indent=1)


def get(tx, ty):
    x0, y0 = tx * T, ty * T
    u = URL.format(k=K, x0=x0, y0=y0, x1=x0 + T, y1=y0 + T, n=N)
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "bolig-tracker-villaskitse"}), timeout=120) as r:
                b = r.read()
            if b[:2] not in (b"II", b"MM"):
                raise RuntimeError("ikke TIFF: " + b[:300].decode("utf-8", "replace"))
            return tifffile.imread(io.BytesIO(b))
        except Exception as e:
            err = str(e)[:400]
            time.sleep(2 * (i + 1))
    raise RuntimeError(err)


def main():
    os.makedirs(OUT, exist_ok=True)
    tiles = sorted(f[:-5] for f in os.listdir(MAT) if f[0].isdigit() and f.endswith(".json"))
    only = os.environ.get("VS_ONLY")
    if only:
        tiles = only.split(",")
    st["tiles"] = len(tiles)
    fails = 0
    for i, k in enumerate(tiles):
        tx, ty = map(int, k.split("_"))
        try:
            a = np.asarray(get(tx, ty), dtype=np.float64)
            if a.ndim == 3:
                a = a[..., 0]
            a = np.where(np.isfinite(a) & (a > -100) & (a < 400), a, np.nan)
            if np.all(np.isnan(a)):
                continue
            dm = np.round(np.nan_to_num(a, nan=np.nanmin(a)) * 10).astype(np.int32)
            b = int(dm.min())
            d = np.empty_like(dm)
            d[:, 1:] = dm[:, 1:] - dm[:, :-1]
            d[0, 0] = dm[0, 0] - b
            d[1:, 0] = dm[1:, 0] - dm[:-1, 0]
            d = np.clip(d, -32768, 32767).astype("<i2")
            blob = base64.b64encode(gzip.compress(d.tobytes(), 9)).decode()
            json.dump({"o": [tx * T, ty * T], "n": int(dm.shape[1]), "m": int(dm.shape[0]), "s": T / dm.shape[1], "b": b, "d": blob},
                      open(os.path.join(OUT, k + ".json"), "w"), separators=(",", ":"))
            st["ok"] += 1
            if i == 0:
                st["first"] = {"tile": k, "shape": list(a.shape), "min": float(np.nanmin(a)), "max": float(np.nanmax(a))}
        except Exception as e:
            fails += 1
            st["errors"].append([k, str(e)[:300]])
            if fails >= 3 and st["ok"] == 0:
                break
        if i % 25 == 0:
            st["progress"] = [i + 1, len(tiles)]
            save()
            print(st["progress"], st["ok"], flush=True)
    st["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    st["source"] = "Danmarks Højdemodel – DHM/Terræn via Datafordeleren (Klimadatastyrelsen)"
    save()


if __name__ == "__main__":
    main()
