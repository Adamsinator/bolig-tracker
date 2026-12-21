#!/usr/bin/env python3
"""Probe: find en WCS for Danmarks Højdemodel med Datafordeler-nøglen. Skriver resultat til data/vs/dhm/_probe.json."""
import json, os, urllib.request, urllib.error
K = os.environ.get("DATAFORDELER_API", "").strip()
C = [
 "https://wcs.datafordeler.dk/DHMNedboer/dhm_wcs/1.0.0/WCS?apikey={k}&service=WCS&request=GetCapabilities",
 "https://wcs.datafordeler.dk/DHMNedboer/dhm_wcs/1.0.0/WCS?apikey={k}&service=WCS&request=GetCapabilities&version=1.0.0",
 "https://services.datafordeler.dk/DHMNedboer/dhm_wcs/1.0.0/WCS?apikey={k}&service=WCS&request=GetCapabilities",
 "https://wcs.datafordeler.dk/DHM/dhm_wcs/1.0.0/WCS?apikey={k}&service=WCS&request=GetCapabilities",
 "https://wms.datafordeler.dk/DHMNedboer/dhm/1.0.0/WMS?apikey={k}&service=WMS&request=GetCapabilities",
 "https://api.datafordeler.dk/FileDownloads/GetFile?Register=DHM&apikey={k}",
 "https://api.datafordeler.dk/FileDownloads/GetFileList?Register=DHM&apikey={k}",
]
out = []
for u in C:
    try:
        with urllib.request.urlopen(urllib.request.Request(u.format(k=K), headers={"User-Agent": "bolig-tracker-villaskitse"}), timeout=60) as r:
            b = r.read(200000)
            out.append({"url": u, "status": r.status, "ctype": r.headers.get("Content-Type"), "head": b[:1500].decode("utf-8", "replace"),
                        "names": [s for s in b.decode("utf-8", "replace").split("<") if s.startswith(("Name>", "wcs:Identifier>", "CoverageId>", "name>"))][:40]})
    except urllib.error.HTTPError as e:
        out.append({"url": u, "status": e.code, "body": e.read()[:600].decode("utf-8", "replace")})
    except Exception as e:
        out.append({"url": u, "err": str(e)[:300]})
os.makedirs("data/vs/dhm", exist_ok=True)
json.dump(out, open("data/vs/dhm/_probe.json", "w"), ensure_ascii=False, indent=1)
