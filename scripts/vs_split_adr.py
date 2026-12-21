#!/usr/bin/env python3
"""Villaskitse: del adresselisten (data/vs/adresser.json) op i små filer.

- data/vs/adr/<præfiks>.json : adresser hvis tekst starter med de to første tegn
  (til forslag og søgning). Flad liste [tekst,lat,lon]*N.
- data/vs/adrpt/<i>_<j>.json : adressepunkter i et gitter på 0,02° bredde x 0,03° længde
  (til at finde naboadresser omkring en grund og vise dem over husene). Flad liste [lat,lon,"vej nr"]*N.

Kør efter adresselisten er opdateret:  python3 scripts/vs_split_adr.py
"""
import base64
import gzip
import json
import math
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
VS = os.path.join(HERE, "..", "data", "vs")
MAP = {"æ": "ae", "ø": "oe", "å": "aa", "é": "e", "ü": "u", "ö": "oe", "ä": "ae"}


def key(t):
    t = t.lower()
    out = ""
    for c in t[:2]:
        c = MAP.get(c, c)
        out += c if all(ch.isascii() and ch.isalnum() for ch in c) else "_"
    return out or "_"


def main():
    d = json.load(open(os.path.join(VS, "adresser.json"), encoding="utf-8"))
    f = json.loads(gzip.decompress(base64.b64decode(d["data"])))
    pre, pts = {}, {}
    for i in range(0, len(f), 3):
        t, lat, lon = f[i], f[i + 1], f[i + 2]
        pre.setdefault(key(t), []).extend([t, round(lat, 6), round(lon, 6)])
        pts.setdefault(f"{math.floor(lat / 0.02)}_{math.floor(lon / 0.03)}", []).extend([round(lat, 6), round(lon, 6), t.split(",")[0]])
    for sub, dd in (("adr", pre), ("adrpt", pts)):
        out = os.path.join(VS, sub)
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        for k, v in dd.items():
            with open(os.path.join(out, k + ".json"), "w", encoding="utf-8") as fh:
                json.dump(v, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(f)//3} adresser -> {len(pre)} præfiksfiler, {len(pts)} punktfliser")


if __name__ == "__main__":
    main()
