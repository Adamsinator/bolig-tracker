#!/usr/bin/env python3
"""Villaskitse: bygninger og veje fra OpenStreetMap som fliser (Region Hovedstaden).

Kører i GitHub Actions efter at workflowet har hentet Geofabriks Danmarks-udtræk
og filtreret det med osmium til en GeoJSON-sekvens (én feature pr. linje).

Output: data/vs/osm/<tx>_<ty>.json i samme 2x2 km fliser (EPSG:25832) som
matrikelfliserne. Format:
  {"o":[x0,y0],
   "b":[[etager*10|0, højde*10|0, type, x1,y1,x2,y2,...], ...],   # bygninger (yderring)
   "r":[[type, bredde*10, navn, x1,y1,...], ...]}                         # veje (polylinjer)
  koordinater i decimeter relativt til flisens hjørne.

Data © OpenStreetMap-bidragydere, ODbL 1.0 — se data/vs/osm/README.md.
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from vs_fetch_mat import wgs84_to_utm32, simplify, centroid, region_tiles  # noqa: E402

ROOT = os.path.join(HERE, "..")
OUT = os.path.join(ROOT, "data", "vs", "osm")
TILE = 2000
BTYPES = ["house", "detached", "residential", "semidetached_house", "terrace", "apartments", "garage", "garages",
          "shed", "carport", "roof", "commercial", "retail", "industrial", "school", "church", "farm", "barn", "yes"]
ROADW = {"motorway": 12, "trunk": 10, "primary": 9, "secondary": 8, "tertiary": 7, "unclassified": 6, "residential": 6,
         "living_street": 5, "service": 3.5, "pedestrian": 4, "footway": 1.6, "path": 1.4, "cycleway": 2, "track": 3,
         "motorway_link": 7, "trunk_link": 7, "primary_link": 7, "secondary_link": 6, "tertiary_link": 6}
RTYPES = list(ROADW)


def num(v):
    try:
        return float(str(v).replace(",", ".").split(";")[0])
    except Exception:
        return None


def main(src):
    os.makedirs(OUT, exist_ok=True)
    tiles = {}
    nb = nr = 0
    with open(src, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            try:
                f = json.loads(line)
            except Exception:
                continue
            g, p = f.get("geometry") or {}, f.get("properties") or {}
            t = g.get("type")
            if p.get("building") and t in ("Polygon", "MultiPolygon"):
                ring = g["coordinates"][0] if t == "Polygon" else g["coordinates"][0][0]
                pts = [wgs84_to_utm32(lat, lon) for lon, lat in ring]
                if len(pts) < 4:
                    continue
                pts = simplify(pts, 0.1)
                cx, cy = centroid(pts)
                key = (int(cx // TILE), int(cy // TILE))
                bt = p.get("building")
                lv, h = num(p.get("building:levels")), num(p.get("height"))
                tcode = BTYPES.index(bt) if bt in BTYPES else BTYPES.index("yes")
                x0, y0 = key[0] * TILE, key[1] * TILE
                rec = [round((lv or 0) * 10), round((h or 0) * 10), tcode]
                for x, y in pts:
                    rec += [round((x - x0) * 10), round((y - y0) * 10)]
                tiles.setdefault(key, {"b": [], "r": []})["b"].append(rec)
                nb += 1
            elif p.get("highway") in ROADW and t in ("LineString", "MultiLineString"):
                lines = [g["coordinates"]] if t == "LineString" else g["coordinates"]
                hw = p["highway"]
                for ln in lines:
                    pts = [wgs84_to_utm32(lat, lon) for lon, lat in ln]
                    if len(pts) < 2:
                        continue
                    # split long ways into chunks per tile they touch (clients load neighbours anyway)
                    keys = {(int(x // TILE), int(y // TILE)) for x, y in pts}
                    for key in keys:
                        x0, y0 = key[0] * TILE, key[1] * TILE
                        rec = [RTYPES.index(hw), round(ROADW[hw] * 10), (p.get("name") or "")[:40]]
                        for x, y in pts:
                            rec += [round((x - x0) * 10), round((y - y0) * 10)]
                        tiles.setdefault(key, {"b": [], "r": []})["r"].append(rec)
                    nr += 1
    keep = {(a + i, b + j) for a, b in region_tiles() for i in (-1, 0, 1) for j in (-1, 0, 1)}
    tiles = {k: v for k, v in tiles.items() if k in keep}
    for (tx, ty), d in tiles.items():
        with open(os.path.join(OUT, f"{tx}_{ty}.json"), "w", encoding="utf-8") as fh:
            json.dump({"o": [tx * TILE, ty * TILE], "b": d["b"], "r": d["r"]}, fh, separators=(",", ":"))
    meta = {"source": "OpenStreetMap via Geofabrik (denmark-latest)", "license": "ODbL 1.0 — © OpenStreetMap-bidragydere",
            "tile": TILE, "tiles": len(tiles), "buildings": nb, "roads": nr, "btypes": BTYPES, "rtypes": RTYPES}
    with open(os.path.join(OUT, "_meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)
    print(meta)


if __name__ == "__main__":
    main(sys.argv[1])
