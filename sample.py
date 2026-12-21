import os,io,urllib.request,numpy as np,tifffile,re,time
K=os.environ["DATAFORDELER_API"].strip();B="https://wcs.datafordeler.dk/DHMNedboer/dhm_wcs/1.0.0/WCS?apikey="+K+"&service=WCS&version=1.0.0&"
log=[]
def get(q):
    try:
        with urllib.request.urlopen(urllib.request.Request(B+q,headers={"User-Agent":"bolig-tracker-villaskitse"}),timeout=180) as r:return r.read()
    except urllib.error.HTTPError as e:return b"ERR %d "%e.code+e.read()[:500]
    except Exception as e:return b"ERR "+str(e).replace(K,"***").encode()
c=get("request=GetCapabilities").decode("utf8","replace").replace(K,"***");log.append(str(re.findall(r"<(?:wcs:)?name>(.*?)</",c)[:40])+c[:300])
os.makedirs("out",exist_ok=True)
for t in ["354_3100","353_3102","352_3100","361_3088","361_3091","353_3101"]:
    x,y=[int(v)*2000 for v in t.split("_")]
    for cov in ["dhm_overflade","dhm_terraen"]:
        t0=time.time();b=get(f"request=GetCoverage&coverage={cov}&crs=EPSG:25832&bbox={x},{y},{x+2000},{y+2000}&width=2000&height=2000&format=GTiff")
        if b[:2] not in (b"II",b"MM"):log.append(f"{t} {cov} {b[:300]!r}");continue
        a=tifffile.imread(io.BytesIO(b));a=a[...,0] if a.ndim==3 else a
        log.append(f"{t} {cov} {a.shape} {a.dtype} {float(a.min())} {float(a.max())} {time.time()-t0:.1f}s {len(b)}")
        np.savez_compressed(f"out/{t}_{cov[4:]}.npz",h=np.round(np.clip(np.nan_to_num(a),-50,300)*100).astype("int16"))
open("out/log.txt","w").write("\n".join(log).replace(K,"***"))
