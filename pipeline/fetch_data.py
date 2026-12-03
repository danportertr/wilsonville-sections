"""Re-download the raw data from Oregon Metro RLIS (public ArcGIS REST services).

Writes data/raw/wilsonville_sfr.txt and data/raw/wilsonville_streets.json in the exact
formats step1_load.py expects, plus data/raw/wilsonville_lots.json (lot outlines, used only
for drawing property lines). Standard library only. Run from the project root:
    python pipeline/fetch_data.py              # everything
    python pipeline/fetch_data.py --lots-only  # just the lot outlines (this part HAS been run)
NOTE: written to mirror the browser queries used for the original Nov 2026 download, but not
yet run as a standalone script. Check the printed counts (about 6,000 SFR lots, ~1,500 street
segments) before rebuilding. A fresh download WILL change sections only for homes that are new
or gone; the default locked build keeps everyone else in their current section.
"""
import json, pathlib, sys, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / 'data' / 'raw'
BASE = 'https://services2.arcgis.com/McQ0OlIABe29rJJy/ArcGIS/rest/services/'
TAXLOTS = BASE + 'Taxlots_(Public)/FeatureServer/3/query'

def get(url, params, post=False):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data) if post else urllib.request.Request(url + '?' + data.decode())
    req.add_header('User-Agent', 'python-urllib')
    with urllib.request.urlopen(req, timeout=120) as r:
        j = json.load(r)
    if isinstance(j, dict) and 'error' in j:
        raise SystemExit(f'ArcGIS error: {j["error"]}')
    return j

def paged(url, params, post=False):
    out, off = [], 0
    while True:
        j = get(url, dict(params, resultOffset=off, resultRecordCount=2000), post)
        feats = j.get('features', [])
        out.extend(feats)
        more = j.get('exceededTransferLimit') or (j.get('properties') or {}).get('exceededTransferLimit')
        if len(feats) < 2000 and not more:
            return out
        off += len(feats)

# 0) lot outlines for the same lots (state plane ft, rounded to 0.1 ft): [X_COORD, Y_COORD, [ring, ...]]
#    X_COORD/Y_COORD are the same lot points as in wilsonville_sfr.txt; step 5 uses them to match lots to homes.
lots = [[f['attributes']['X_COORD'], f['attributes']['Y_COORD'],
         [[[round(x, 1), round(y, 1)] for x, y in ring] for ring in f['geometry']['rings']]]
        for f in paged(TAXLOTS, {
            'where': "JURIS_CITY='WILSONVILLE' AND LANDUSE='SFR'",
            'outFields': 'X_COORD,Y_COORD', 'returnGeometry': 'true', 'outSR': '2913',
            'orderByFields': 'FID', 'f': 'json'})
        if f.get('geometry') and f['attributes'].get('X_COORD')]
RAW.mkdir(parents=True, exist_ok=True)
(RAW / 'wilsonville_lots.json').write_text(json.dumps(lots, separators=(',', ':')))
print('lot outlines:', len(lots))
if '--lots-only' in sys.argv:
    raise SystemExit

# 1) single-family tax lots inside Wilsonville city limits (state plane ft, EPSG:2913)
rows = [f['attributes'] for f in paged(TAXLOTS, {
    'where': "JURIS_CITY='WILSONVILLE' AND LANDUSE='SFR'",
    'outFields': 'SITEADDR,X_COORD,Y_COORD,PROP_CODE', 'returnGeometry': 'false',
    'orderByFields': 'FID', 'f': 'json'})]
rows = [r for r in rows if r.get('SITEADDR') and r.get('X_COORD')]
mx = min(r['X_COORD'] for r in rows); my = min(r['Y_COORD'] for r in rows)
streets, sidx, lines = [], {}, []
for r in rows:
    parts = r['SITEADDR'].split(' ', 1)
    num, st = (parts[0], parts[1]) if len(parts) == 2 else ('', r['SITEADDR'])
    if st not in sidx:
        sidx[st] = len(streets); streets.append(st)
    lines.append(f"{r['X_COORD'] - mx},{r['Y_COORD'] - my},{num},{sidx[st]}")
RAW.mkdir(parents=True, exist_ok=True)
(RAW / 'wilsonville_sfr.txt').write_text(f'{mx},{my}\n' + '|'.join(streets) + '\n' + '\n'.join(lines))
print('single-family lots:', len(rows))

# 2) streets, city limit and river (WGS84 GeoJSON) around the homes
xs = [r['X_COORD'] for r in rows]; ys = [r['Y_COORD'] for r in rows]
env = dict(xmin=min(xs) - 1500, ymin=min(ys) - 1500, xmax=max(xs) + 1500, ymax=max(ys) + 1500,
           spatialReference=dict(wkid=2913))
def layer(svc, where, fields, use_env):
    p = dict(where=where, outFields=fields, outSR='4326', f='geojson')
    if use_env:
        p.update(geometry=json.dumps(env), geometryType='esriGeometryEnvelope', inSR='2913',
                 spatialRel='esriSpatialRelIntersects')
    return dict(type='FeatureCollection', features=paged(BASE + svc + '/FeatureServer/0/query', p, post=True))
out = dict(
    streets=layer('Streets', '1=1', 'PREFIX,STREETNAME,FTYPE,DIRECTION,TYPE,LEFTADD1,LEFTADD2,RGTADD1,RGTADD2', True),
    city=layer('City_Limits_poly', "CITYNAME='Wilsonville'", 'CITYNAME', False),
    rivers=layer('Major_Rivers_poly', '1=1', '*', True))
(RAW / 'wilsonville_streets.json').write_text(json.dumps(out))
print('street segments:', len(out['streets']['features']), '| city polygons:', len(out['city']['features']),
      '| river polygons:', len(out['rivers']['features']))
