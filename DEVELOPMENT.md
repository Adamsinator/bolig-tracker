# Development notes

Everything needed to pick this project up on another machine. The repo is
self-contained: no build step, no package manager, no secrets.

```bash
git clone https://github.com/Adamsinator/bolig-tracker.git
cd bolig-tracker
python3 -m http.server 8777        # then open http://localhost:8777
```

> ⚠️ Opening `index.html` directly (`file://`) does **not** work — the page
> `fetch()`es `data/*.json` and browsers block that on the file protocol. Serve
> it over http.

To refresh the data locally:

```bash
pip install openpyxl        # only needed for the BVC spreadsheet
python3 scripts/build_data.py
```

## Layout

| Path | What |
|---|---|
| `index.html` / `styles.css` / `app.js` | the whole front-end, no framework |
| `model.js` | hedonic fair-value model — shared by `index.html` and `model.html`, exports `window.BT` |
| `model.html` / `modelpage.js` | model accuracy dashboard + the address-lookup valuation page |
| `villaskitse.html` | interactive villa sketch tool: 10 templates, materials/roof/windows, command box «Skriv en ændring» (rule-based Danish: typo correction, politeness stripping, context carry, clarifying questions, Q&A on price/rules/sun/rooms), editable floor plan (drag walls, rename/split/merge rooms), garage/carport/udestue/anneks/pool/terrace, trapezoid plot + terrain fall, solar panels with yield estimate, rough price estimate, saved sketches + compare (localStorage `vsSaved`), print/PDF sheet, 3D exterior/dollhouse/walk with zoom buttons, pinch/pan, double-click focus, camera presets, fullscreen and keyboard shortcuts (+ − 0 1-4 F arrows, Ctrl+Z/Y), plan 2D zoom/pan, basement types (closed, light wells, walkout with lowered garden and balcony; BR18 area/storey rules), address search on local DAR data with lot area from Matriklen (grundareal.json), kommune via geo.json and villa prices from sold.json, regional build-cost factor, multiple houses with autosave to the active house (`vsActive`), long multi-instruction chat descriptions, plan handles for stair walls/outer walls/doors, move mode (drag house/carport/pool/anneks/udestue, rotate house/plot, north arrow), always-visible key metrics bar, walk-mode minimap with field of view, 15-step guided tour on a demo house (restores the user's sketch) and a help dialog with controls and FAQ, sun simulation, address lookup (Nominatim + Plandata WFS); opened from villa cards via `?adr&lat&lon&lot`; state in `vsState` and `#s=` share link; uses `vendor/three/` |
| `vendor/three/` | Three.js r128 (MIT), vendored for `villaskitse.html` |
| `vendor/leaflet/` | Leaflet 1.9.4, vendored on purpose (no JS CDN) |
| `scripts/build_data.py` | the entire data pipeline |
| `scripts/stations.py` | rail station coords + line ordering |
| `.github/workflows/build.yml` | daily cron that runs the pipeline and commits `data/` |
| `data/*.json` | generated — committed so the site works with zero backend |

## Model

`model.js`'s `fairValue()` is a ridge-regularised hedonic regression on
log(kr/m²) — the exact feature list, the ridge/CV/robust-refit math, and why
R² and the reported "typisk afvigelse" are different numbers, is documented
in full at the bottom of `model.html` ("Modellen i detaljer"), not
duplicated here to avoid the two drifting apart. `fairValue(listings, sold)`
also exposes `.predict(spec)` — call it with a hand-built `{t, a, r, y, ...}`
object (no `m2p` needed) to price something that isn't a listing at all;
that's what the address-lookup page uses.

## Data sources

| File | Source | Notes |
|---|---|---|
| `listings.json` | `api.boligsiden.dk/search/cases` | public, no key, CORS-open |
| `geo.json` | Dataforsyningen `/kommuner/{kode}?format=geojson` | kommune boundaries |
| `priceindex.json` | Danmarks Statistik table **EJ56** (JSONSTAT) | quarterly index from 1992 |
| `bvc.json` | Boligøkonomisk Videncenter `.xlsx` | real (inflation-adj.) index from 1938 |
| `history.json` | our own daily snapshots | aggregate per (kommune,type): medians, quartiles, S-tog premium; ~10y; not back-fillable |
| `tracker.json` | our own per-listing change log | each home's price trajectory + first/last seen + sold/withdrawn date; removed kept ~1y then pruned |

Address autocomplete (home/work feature) calls Dataforsyningen DAWA directly
from the browser — it sends `access-control-allow-origin: *`.

## Gotchas worth knowing

**Cache-busting.** `index.html` loads `styles.css?v=N` and `app.js?v=N`.
**Bump `N` whenever you change either file** — otherwise Pages + browser caching
happily serves the previous build and it looks like your deploy failed.

**boligsiden payload.** Each case embeds the realtor's full ratings — roughly
30 KB per listing. Fetching ~3,700 listings raw would be ~65 MB, which is why
the pipeline trims each record to ~20 fields up front. Don't try to fetch this
live from the browser. Also: `municipalities` must be **repeated** params
(`&municipalities=a&municipalities=b`); comma-separated silently returns 0 hits.
Only `perAreaPrice` and `timeOnMarket` are valid `sortBy` values.

**Station coordinates** come from OpenStreetMap via Overpass, matched by name.
The original hand-curated ones were off by a median of 582 m (max 2.7 km), which
is glaring on a tile basemap. `overpass-api.de` frequently returns 504/406 —
`overpass.kumi.systems` is the reliable mirror. Note the Frederikssund line
ordering: **Malmparken sits east of Ballerup**, so listing them the "obvious"
way makes the polyline zig-zag. Changing stations changes every listing's
`sst`/`near` values, so always re-run the build afterwards.

**Boundary simplification.** `_rdp_ring()` exists because plain Ramer–Douglas–
Peucker collapses a *closed* ring to 2 points: the first and last vertex are the
same, so the baseline has zero length and every perpendicular distance is ~0.
The fix is to split the ring at the vertex farthest from the start and simplify
each half.

**Price history is not directly available.** boligsiden exposes no public price
history or realised-sale feed (only `/cases/stats/market-index/latest-published-date`
and a current-only `/case/stats/municipality-average`). Hence DST EJ56. Because
a raw index ("2021 = 100") is hard to read, the chart **anchors** it: it scales
the index so the latest quarter equals today's actual median kr/m² for that
landsdel, giving an axis in kroner. That means the *trend* is DST's and the
*level* is our asking-price median — it's an estimate, and the caption says so.
`DST_LANDSDEL_MUNIS` maps landsdele 01/02/03 to our municipalities; 084 and 000
are excluded because they can't be anchored to our data.

**BVC spreadsheet.** Its 1992-onward sheets just duplicate DST. The unique value
is sheets `(C) Enfam.huse fra 1938 (realt)` and `(E) Ejerlejl. fra 1973 (realt)`
— inflation-adjusted, for København+Frederiksberg. Parsed with openpyxl and
resampled to one value per year. Sanity anchors: 2006 peak ≈ 191, 2012 trough
≈ 148, 2025 ≈ 314 (rebased to 2000 = 100).

**Two lessons paid for in bugs:**

1. *Wire every control.* The "Kun nær S-tog" checkbox lost its event listener in
   a refactor — `S.nearS` was declared and read by `filtered()` but nothing ever
   set it, so the filter silently did nothing for two releases. After touching
   `initUI()`, check every `id` in `index.html` has a listener. (`addrA`/`addrB`
   are bound dynamically via `$('#addr'+which)`, and `dstArea`/`indexMode`/
   `themeToggle` through local variables — those look unbound to a naive grep.)
2. *Never state a conclusion you haven't computed.* The size-vs-kr/m² chart once
   claimed a "stordriftsrabat". The data says the opposite: within each housing
   type kr/m² **rises** with size (condo r ≈ +0.23, villa r ≈ +0.20). The mixed
   cloud only looks flat because large homes are mostly villas, which sit at a
   lower kr/m² — a composition (Simpson) effect. The caption is now generated
   from the filtered data's actual correlation so it can't drift out of sync.

## Deploying

Push to `main`; GitHub Pages builds from `main` / root. Check status with:

```bash
gh api repos/Adamsinator/bolig-tracker/pages/builds/latest --jq .status
```

The daily Action commits to `main` too, so `git pull --rebase` before pushing if
you've been away.

## Per-machine setup (not in the repo)

- `gh auth login` — needed to push / inspect Pages builds
- Python 3 (+ `openpyxl` only if running the pipeline locally)
- `window.__MAP` is exposed in the browser console for poking at the Leaflet map,
  e.g. `__MAP.map.setView([55.8077,12.4685], 15)`


### Villaskitse 3D: flimmer (z-fighting)

No logarithmic depth buffer (it disables polygonOffset). Near plane adapts to orbit distance (0.3–1.5 m, walk 0.08 m). Never let two faces share a plane: lift/inset by ≥5 mm (rugs +2.6 cm, window frames inset 5 mm, glass sits inside the frame, plinth top 2 cm under the floor, gables 12 cm under the roof). Check with `scripts/zfight/zrun.py` (needs the `__vs.scene/camera/renderer` and `__dbg.tpl/mut` debug hooks); aim for a TOTAL near zero at margin 1.

### Villaskitse: vinkelhuse og plan

`S.shape` ('I','L','U','H'), `S.wing{w,l}`, `S.wside`. `wingBlocks(st)` gives the 1-storey wings (house-local rects, dir 1 = garden, -1 = road); they add to etageareal, rules (`wingExt`), plan 2D and walk segments. `genOpen` removes main-facade openings behind a wing and adds a `pass` opening. `buildWings` builds back wings and rotates front wings 180°. Plan 2D draws dimension chains (`data-dim` groups are stripped from the minimap), window symbols and door swings that follow the 3D leaf choice (`DOORSW`).

### Etager, loftshøjde, Dannebrog, fritlagt retning (dec 2026)
- `S.fl` kan være 1, 1½, 2 eller 2½. Brug altid `setFloors(s,v)` (remapper `cnt`). `NFL(st)`, `isAttic(st,fl)`, `flLabel` giver etagelogik; 2½ = to fulde etager + tagetage (`PLANS.P25`, `upper2Group`, `STAIRS[1]` vender modsat).
- `S.ch` = loftshøjde (default 2,5 m); `FY` genberegnes i `dims()`.
- `walkSegs` har én liste per etage (`[[],[],[]]`).
- `WSTY.dannebrog`: 2 rammer + tværpost (`tr`).
- `S.kdir` ('have'/'vej') styrer hvilken side en fritlagt kælder vender mod; mod vejen bygges trappe + dæk foran.
- UI: "Længde" = `s.w` (langs vejen), "Bredde" = `s.d`.

### Villaskitse: kun offentlige data, rigtig grund og gåtur på gaden (dec 2026)
- Villaskitse må **ikke** bruge data fra boligportaler (`listings.json`, `sold.json`, `meta.json`). Den bruger kun:
  - `data/vs/adresser.json` – DAR (kopi i Villaskitses eget format), `data/vs/kommuner.json` – DAGI.
  - `data/vs/mat/<tx>_<ty>.json` – jordstykker fra Matriklen (MAT v2 `Lodflade`) i 2×2 km fliser, EPSG:25832, dm relativt til flisens hjørne. Bygges af `scripts/vs_fetch_mat.py` via workflowet `vs-mat-fetch.yml` (kører ved push af scriptet). `_status.json` viser probe og fremdrift.
  - `data/vs/osm/<tx>_<ty>.json` – bygninger og veje fra OpenStreetMap (ODbL, se `data/vs/osm/README.md`), samme fliser. Bygges af `scripts/vs_build_osm.py` via `vs-osm-build.yml` (Geofabrik-udtræk + osmium, kører ved push eller manuelt – ikke automatisk, da hver kørsel tilføjer ~80 MB til git-historikken; log i `_build.log`). Overpass bruges kun som reserve, hvis en flise mangler.
  - Plandata.dk (live). Fejler OSM, tegnes grunden uden naboer.
  - Række-/dobbelthuse: er bygningen større end grunden, klippes den med grundens konvekse hylster; resten af længen bliver nabohuse.
- `loadSite(lat,lon)` finder jordstykket, vælger vejsiden (kanten nærmest en OSM-vej), og omregner alt til grundens ramme: `u` på tværs, `v` fra vejskel ind i haven. `S.plot.poly`, `S.plot.roadDeg`, `S.plot.ctx = {exist, own, nb, rd, nbp, road}` gemmes med skitsen, så den virker uden net bagefter. Trapez-felterne (w, d, bw) sættes som tilnærmelse til regler/kamera.
- `commit()` fjerner `poly` hvis brugeren selv ændrer grundens mål, og `ctx` hvis vejretningen ændres.
- Scenarie: `S.scn` = `nyt` (nedrivning i prisen) eller `behold` (renovering `S.reno` af gammelt areal + tilbygning). `S.buy` = købspris, `S.exist` = tal fra salgsopstillingen (pdf.js 4.x i `vendor/pdfjs`, læses lokalt, `isEvalSupported:false`).
- Gåtur: udenfor huset følger øjenhøjden terrænet, kollision mod hæk, naboer og carport/anneks/pool (`outSegs`). `R3.walkOut()` stiller dig på vejen. Zoom i gåtur = kameraets FOV (22–80°).
- Nabohuse er én samlet geometri med vertex-farver og en vindues-tekstur (`massing`). `mergeGroup` bevarer nu `color`-attributten.
- Kvarteret bygges i `ctxG` (uden for `site`) og caches på en nøgle (ctx, grundens placering, terrænfald, visning), så det ikke genbygges ved hver ændring. `town()` laver nabohuse som 5 samlede geometrier (mur med tegl-tekstur, tag med tagsten, sokkel/stern/skorsten/trappe, vinduer, døre); dør placeres mod nærmeste vej. `nbHedges()` sætter hæk langs nabogrunde, `nbTrees()` træer i haverne.
- `S.oldView` = `nyt` | `split` (før/efter) | `gammel` (kun nuværende hus, det nye skjules sammen med carport, terrasse m.m.). Knapperne ligger i 3D-visningen (`#oldBar`). Gamle skitser med `begge` åbnes som `nyt` (`oldV()`).
- `polyC`/`polyArea` regner relativt til første punkt – ellers giver UTM-koordinater flere meters afrundingsfejl (en bygning midt på grunden blev klassificeret som nabo).
- Terræn: `data/vs/dhm/<tx>_<ty>.json` – DHM/Terræn som 400×400 gitter (5 m) pr. matrikelflise, decimeter som gzip'ede int16-deltaer. Hentes via Datafordelerens WCS (`dhm_terraen`, WCS 1.0.0 med server-side resampling) af `scripts/vs_fetch_dhm.py` / `vs-dhm-fetch.yml`. `loadSite` lægger et plan gennem punkter på grunden (mindste kvadrater): faldet vej→have bruges som `plot.fall` (maks ±3 m), sidefald og kote vises som tekst (`plot.terr`).
- Måleværktøj (`meas`, knap 📏 / tast L), før/efter-split (`oldView='split'`, to renders med scissor; det nuværende hus ligger i `oldG`), havens ting (`S.garden`, katalog `GARDEN`, flyttes via `S.pos['g'+id]`), højdegrænseplan pr. skel (`hgpCheck`, `S.showHgp` tegner planerne), skygge på naboen (`shadowOnNeighbours`), arkitekt-PDF (`archSheet` + `sitePlanSVG` + `R3.views()`), grafikniveau (`LOD` 0–2, `localStorage.vsQ`, Auto skruer ned ved >42 ms pr. frame over 45 frames).

## Villaskitse – runde 21/12 (2)
- **Tagetage**: `atticFinish()` bygger hvidt skråloft (gitter under tagfladerne fra `roofPlanes()`, 0,45 m under tagfladen, hanebåndsloft ved 2,4 m), skunkvægge hvor højden < 1 m (med kollision) og indervægge der følger taget (ExtrudeGeometry). Indervægge på tagetagen bygges udskudt via `ATT`.
- **Kviste**: hovedtaget får huller ved kvistene (`quadsGeoH` med `ShapeUtils.triangulateShape`), kvisten har hvide indersider.
- **Skorsten** starter ved tagfladen (`roofYLocal`).
- **Døre**: `extraDoors()` – bryggersdør ud for bryggerset og terrassedør (`gdoor`) fra stue/alrum mod haven, når der ikke er glasparti. `noXdoor` slår dem fra. Indvendige dørblade åbner ind i rummet, ikke ud i gang/entré.
- **Køkken**: ø og spisebord placeres så de aldrig overlapper (ø+barstole og bord+stole).
- **Pulttag**: hældning højst `PULTMAX`=20°.
- **Solceller**: kviste blokerer kun deres egen højde; både stående og liggende paneler prøves.
- **Grund**: `plot.mode` fiktiv/adresse; 6b vises kun med rigtig adresse. Standard afstand til vej 5 m; regel ≥ 2,5 m til vejskel (BR18 § 177).
- **Grundramme**: forkant vælges så hele matriklen ligger bag den; v forskydes i stedet for at klemmes (flaglod/pibestilk).
- **Delte bygninger**: en bygning med flere DAR-adgangspunkter skæres til den del, der er nærmest vores adresse.
- **Nabotage**: `footRects()` deler omrids i rektangler, så hver fløj får sit eget tag; rejsning begrænset.
- **BBR**: `scripts/vs_fetch_bbr.py` → `data/vs/bbr/<tx>_<ty>.json` (etager, udnyttet tagetage, materialer, år, anvendelse). Koblet på OSM-bygningen via punkt-i-polygon; bruges til etager, farver, fladt tag og «Tegn det nuværende hus».
- BBR-felter der findes i BBR/v3: byg054 etager, byg041 bebygget, byg038 samlet areal, byg032 væg, byg033 tag, byg026 år, byg021 anvendelse, status (6 = opført; andre filtreres fra). `byg044ArealAfUdnyttetDelAfTagetage` findes ikke – udnyttet tagetage gættes af samlet/bebygget ≥ 1,25. Introspektion er slået fra; koordinaten hentes som `byg404Koordinat { wkt }`.
- Ældre huse (før 1950) med tegl/betontagsten/strå får stejlt tag (47°) og gavlvinduer; 60'er–80'er med eternit/tagpap 22°.
- Flere BBR-punkter i samme OSM-omrids → omridset skæres (Voronoi) i hus, nabohus og garage/carport.

## Villaskitse – oprydningsrunde 21/12 (3)
- Ydelse: `roofYFn()` cacher husets matrix (tag-trin 24 → 6 ms pr. opbygning). Ingen hukommelseslæk (heap stabil over 90 ændringer efter GC). Forsøg på at springe sammenfletning over under slider-træk gav 789 draw calls – rullet tilbage.
- Adresser: `data/vs/adresser.json` (5,75 MB) er delt op med `scripts/vs_split_adr.py` i `data/vs/adr/<2 bogstaver>.json` (søgning) og `data/vs/adrpt/<i>_<j>.json` (punkter, 0,02°×0,03°). Kør scriptet igen, hvis adresselisten opdateres.
- UI: Plan 2D skjuler gå-minikort/hjælpetekst; Gå rundt-bjælken er kompakt (⚙ for musevending, ? viser hjælp igen, hjælpeteksten forsvinder efter 7 s); mobil: kompas over værktøjslinjen, lille 💬-knap når panelet rulles, etageknapper under nøgletal i Plan 2D, kort planhjælp i højre hjørne.
- Nabotage: `obbDom()` finder hovedretning ud fra væglængder (mod 90°). `footRects()` returnerer ét tag ved næsten rektangulære omrids (>86 %), fladt tag (`null`) ved takkede omrids, der ikke kan deles pænt, og fladt tag på strimler < 1,6 m. Undgår kæmpetage over hele omridsets boks.
- Hække: stykker på 3 m springes over, hvis de rammer eller går tættere end 0,7 m på en bygning.
- Visningsknapper: vælges Dukkehus/Gå rundt/Plan 2D, mens «Nuværende» eller «Før/efter» er valgt, skiftes til «Nyt hus» med en besked.

## Realisme-værn og scanner (21/12)
- **Værn i tegningen** (`town()`): tagstykker skal ligge ≥ 80 % inden for omridset, og tagflade ≤ 125 % af grundplan – ellers prøves fløj-opdeling, og til sidst fladt tag. Indvendige fløjender får valm (ingen fritstående gavle). Flade tage tegnes dobbeltsidet.
- **Veje** smalles ind, så de ikke går ind over bygninger (0,8 m luft) eller vores egen grund.
- **Skel**: hæk/træhegn/mur/stakit/intet pr. skel (hash af midtpunkt, stabilt), lavere mod vejen, delte skel tegnes én gang, aldrig gennem eller tæt på bygninger.
- **Eget hus**: `fitHouse()` placerer huset inden for skel med 2,5 m og uden om andre bygninger (gør det op til 30 % mindre uden eksisterende hus; ved eksisterende hus flyttes det kun). `problems()` melder hjørner uden for skel, hus oven i nabobygning/udhus og ombygning hvor huset ikke står på det gamle.
- **Scanner**: `R3.audit()` (tag-værn, højde, overlap, bygning på vej, hæk/træ i hus) og `tests/vs_sanity.py [antal] [seed]` kører tilfældige adresser og skriver `/tmp/vs_sanity.json`. Kør den efter ændringer i grund/nabo-tegning.
- **Sidefald**: `plotGeo().y(z,x)` – fald vej→have (`plot.fall`) + side→side (`plot.side`, fra Højdemodellen eller slider «Sidefald»), plateau om huset (±2 m), flader ud 25 m uden for grunden. Alle kald giver x med; plænen underdeles (trekanter ≤ 2,5 m), og `strip()` underdeles på tværs, når der er sidefald. Nabohuses sokkel går 1,6 m ned, så de ikke svæver på skrånende terræn.
- **Gitter-tag** (`rasterRects`): når fløj-opdeling og værn fejler, lægges omridset på 0,5 m-gitter, og de største rektangler (≥ 2,4 m) tages ét ad gangen (højst 6, ≥ 70 % dækning). Rester får et fladt låg under taget.

### Villaskitse: adresser, åbninger i skel og app-layout (dec. 2026)
- `data/vs/adrpt/` gemmer `[lat,lon,"vej nr"]` (bygges af `scripts/vs_split_adr.py`). `adrOf(P)` knytter DAR-adresser inden for 4 m af en bygnings omrids; `adrLabels()` tegner HTML-bobler i `#adrLbls` (toggle 🏷 / `setAdrLbl`, localStorage `vsAdr`, tegneren: «vis/skjul adresser»).
- Flade tage tegnes dobbeltsidede og registreres i `AUD`, ellers forsvinder taget på store blokke set fra langt væk.
- Skel: eget hegn har låge ved stien og hul ved indkørslen (`gapAt`); naboernes vejside får en indkørsel (`gC`).
- App-tilstand: `body.appm` ved bredde ≤ 1023 px. Panelet bliver en skuffe (☰, `openDrawer`/`closeDrawer`), header-knapper kaldes via `data-px`, visningsknapper ligger nederst. Rundvisningen åbner/lukker skuffen selv. iPad på tværs (≥ 1024 px) bruger desktop-layoutet.

### Villaskitse: målte tage (dec. 2026)
- `data/vs/roof/<tx>_<ty>.json` har tagform pr. OSM-bygning (samme rækkefølge som `osm`-flisen; `n` og `h` kontrollerer, at de hører sammen). Bygges af `scripts/vs_fetch_roof.py` + `scripts/vs_roof.c` i workflowet "Villaskitse — målte tage" ud fra DHM/Overflade (1 m) minus terræn. **Skal køres igen med force, når osm-fliserne bygges om** – ellers bruger siden gættet tag.
- Tilpasning: omridset deles i rektangler, og hvert får h = r − s·|b−c| (evt. valm) med robust mindste kvadrater; rektangler deles kun, når det forbedrer pasningen mere end en straf pr. del. Bygninger, der mangler i modellen eller er skjult af træer, får ingen måling.
- I browseren: `rfLoc`/`rfClip` flytter tagene til grundens koordinater, `town()` tegner dem (`RF`), og ydermurene følger tagfladen (`rfH`), så gavle vender rigtigt. Uden måling bruges det gamle gæt.
- Delte links indeholder ikke naboerne; `freshCtx()` henter dem igen (også for ældre gemte skitser, `ctx.v`).

### Villaskitse: enkeltvinduer (dec. 2026)
- `S.op['front:0']=[{p,y,w,h,t}]` er en facades egne vinduer (`p` = andel af længden, `y` = brystning over gulv; `y/w/h/t` kun når de afviger fra husets type). Uden liste fordeles vinduerne ud fra `S.cnt`. Fløje: nøgle `w<nr>:<out|in|end>`. Døre og kviste: `S.dpos[id]`, slettede ekstradøre: `S.dhide`.
- `allOpen()` giver alle åbninger med vægramme, `placeOpen()` nærmeste lovlige plads (hjørner, loft, tag, andre åbninger, fløje), `setOpen()` skriver. `genOpen()` retter altid til sidst, så en liste, der ikke passer længere, aldrig giver overlap. Test: `tests/vs_windows.py [antal] [seed]`.
- Geometri: `winParts()` (karm, rammer, sprosser, hængsler, sålbænk, stik/brædder/pudsbånd, lysning) er cachet pr. type og mål. Nye typer tilføjes i `WSTY` (`sh:'bue'|'rund'` for form).
- Under træk i 3D bygges huset én gang uden vinduet, og kun en kopi foran muren flyttes – ingen genopbygning pr. billede.
- `mergeGroup` vender trekanterne for spejlede vægrammer (determinant < 0). Uden det blev facader og karme belyst fra den forkerte side.

### Villaskitse: start, forslag og overblik (dec. 2026)

- **Start** (`#dlgStart`): trin 1 er adressen, trin 2 behovet (`NEED`). Åbner kun af sig selv uden gemt skitse, delelink eller `?adr`.
- **Forslag**: `suggestHouses(N)` giver ét hus pr. etagetype. `needsPlan()` laver brede huse, `deepPlan()` smalle med gavlen mod vejen, `roomWindows()` sætter vinduer midt i rummene.
- **Plads på grunden**: `plotGrid()` er et 0,5 m gitter, der finder den bedste plads med 2,5 m til alle skel. Kan intet lovligt hus stå vinkelret på vejen, prøver `plotAngles()` + `rotPlot()` grundens egne retninger. Drejningen gemmes i `S.plot.rot`, og hele konteksten drejes med; `freshCtx()` skal bruge samme drejning.
- **Faner**: `#pTabs` (grund, hus, rum, pris) styrer `data-tab` på sektionerne. Brug `openSec(id)` for at åbne en sektion, så fanen følger med.
- **Overblik** (`#dlgSum`): `sumHTML()` bruges også som side 1 i PDF'en (`archSheet()`). `truthRows()` siger, hvad der er målt, registreret, skønnet eller gættet; hold den ajour, når datakilder ændres.
- **Kommandofelt**: `agentPre()` svarer først. Det, siden ikke kan tegne, står i `CANT` og skal siges ærligt.
- **Kamera**: `clearTh()` vælger den vinkel, hvor nabohusene dækker mindst.
- **Tests**: `tests/vs_suggest.py` (alle stilarter × 1-6 soverum), `tests/vs_windows.py`, `tests/vs_sanity.py`.
