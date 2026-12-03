import json,pickle,warnings;warnings.filterwarnings('ignore')
T=pickle.load(open('s3.pkl','rb'))['turfs']
n=len(T);adj=[set() for _ in range(n)]
for i in range(n):
  for j in range(i+1,n):
    if T[i]['poly'].distance(T[j]['poly'])<120: adj[i].add(j);adj[j].add(i)
col=[-1]*n
for i in sorted(range(n),key=lambda i:-len(adj[i])):
  used={col[j] for j in adj[i]}; col[i]=next(c for c in range(10) if c not in used)
def r(o):
  if isinstance(o,float): return round(o,5)
  if isinstance(o,(list,tuple)): return [r(x) for x in o]
  if isinstance(o,dict): return {k:r(v) for k,v in o.items()}
  return o
D=json.load(open('turfs.json'))
for t,c in zip(D['turfs'],col): t['c']=c; t['geom']=r(t['geom'])
json.dump(D,open('../sections.json','w'),separators=(',',':'))
print('colors',max(col)+1)

# simplified street layer for the web map (../streets.json): [name, class, [lines of [lon, lat]]]
# class: 0 freeway, 1 arterial, 2 minor arterial, 3 ramps, 4 local
from shapely.ops import transform as _tf
from pyproj import Transformer as _Tr
_to_ll = _Tr.from_crs(2913, 4326, always_xy=True).transform
_S = pickle.load(open('s2.pkl', 'rb'))
rows = []
for nm, t, g in _S['street_geoms']:
    gl = _tf(_to_ll, g.simplify(8))
    cls = 0 if t == 1110 else 1 if t in (1300, 1400) else 2 if t in (1450,) else 3 if t in (1121, 1122, 1123) else 4
    rows.append([nm.replace('SW ', '').replace('NE ', ''), cls, [r([list(c) for c in x.coords]) for x in getattr(gl, 'geoms', [gl])]])
json.dump(rows, open('../streets.json', 'w'), separators=(',', ':'))
print('streets', len(rows))

# river for the web map (../water.json): list of polygons, each a list of rings of [lon, lat]
from shapely.geometry import box as _box
_h = _S['homes']
_xs = [h['x'] for h in _h]; _ys = [h['y'] for h in _h]
water = []
if _S.get('river') is not None:
    _w = _S['river'].intersection(_box(min(_xs) - 6000, min(_ys) - 6000, max(_xs) + 6000, max(_ys) + 6000)).simplify(10)
    for g in getattr(_w, 'geoms', [_w]):
        if g.geom_type == 'Polygon' and not g.is_empty:
            gl = _tf(_to_ll, g)
            water.append([r([list(c) for c in ring.coords]) for ring in [gl.exterior] + list(gl.interiors)])
json.dump(water, open('../water.json', 'w'), separators=(',', ':'))
print('water polygons', len(water))

# property lines (../lots.json for the web map, lots.pkl for the PDFs). Each home's lot outline(s),
# grouped by section. Web format: {section id: [ring, ...]}, ring = [lon0, lat0, dlon, dlat, ...] in
# millionths of a degree, each point stored as the difference from the one before (keeps the file small).
import os
LOTS = '../data/raw/wilsonville_lots.json'
if os.path.exists(LOTS):
    from shapely.geometry import Polygon
    raw = {(x, y): rings for x, y, rings in json.load(open(LOTS))}
    homes = _S['homes']
    web, pdf, miss = {}, [], 0
    for t in T:
        rows = []
        for i in t['members']:
            for key in homes[i].get('lots', []):
                if key not in raw: miss += 1; continue
                for ring in raw[key]:
                    if len(ring) < 4: continue
                    g = Polygon(ring).simplify(1.5)   # feet; drops the many tiny steps along curved lot lines
                    if g.is_empty or g.geom_type != 'Polygon': continue
                    pdf.append((t['id'], g))
                    pts = [(round(lon * 1e6), round(lat * 1e6)) for lon, lat in (_to_ll(x, y) for x, y in g.exterior.coords[:-1])]
                    flat = list(pts[0])
                    for a, b in zip(pts, pts[1:]): flat += [b[0] - a[0], b[1] - a[1]]
                    rows.append(flat)
        web[t['id']] = rows
    json.dump(web, open('../lots.json', 'w'), separators=(',', ':'))
    pickle.dump(pdf, open('lots.pkl', 'wb'))
    print('lots', len(pdf), 'homes without a lot outline', miss)
else:
    print('no', LOTS, '- skipping property lines (run pipeline/fetch_data.py --lots-only)')
