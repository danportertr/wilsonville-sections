import json, pickle, re
import numpy as np
from pyproj import Transformer
from shapely.geometry import shape, Point, LineString, MultiLineString, box
from shapely.ops import unary_union, polygonize, transform

UP = '../data/raw/'
to_sp = Transformer.from_crs(4326, 2913, always_xy=True).transform

# --- homes
lines = open(UP + 'wilsonville_sfr.txt').read().split('\n')
mx, my = map(int, lines[0].split(','))
streets = lines[1].split('|')
homes = []
for ln in lines[2:]:
    if not ln.strip():
        continue
    dx, dy, num, si = ln.split(',')
    st = streets[int(si)]
    if 'SITUS' in st or not re.match(r'\d', num):
        continue
    m = re.search(r' (UNIT|APT|SPC|STE|#)\s*(\S*)$', st)
    if m:
        if m.group(2): continue  # numbered units (Ash Meadows Blvd, Maxine Ln, Roger Blvd) are apartments: owner asked to drop them
        st = st[:m.start()]
    st = st.replace('PALMERMO', 'PALERMO')
    st = {'SW ORCHARDS DR': 'SW ORCHARD DR', 'TRILLIUM CT': 'SW TRILLIUM CT',
          'SW VILLEOBOIS DR N': 'SW VILLEBOIS DR N', 'SW WEHLERS WAY': 'SW WEHLER WAY'}.get(st, st)
    homes.append(dict(x=mx + int(dx), y=my + int(dy), num=num, street=st))
EXCLUDE = {('28455', 'SW BOONES FERRY RD'),
           # not single-family homes (owner, Dec 2026)
           ('29995', 'SW BROWN RD'), ('10665', 'SW WILSONVILLE RD'), ('10725', 'SW WILSONVILLE RD')}
_g = {}
for h in homes:
    k = (h['num'], h['street'])
    if k in EXCLUDE: continue
    _g.setdefault(k, []).append(h)
# 'lots' keeps the raw lot points behind each home, so step 5 can find the home's lot outline(s)
homes = [dict(x=int(np.mean([q['x'] for q in v])), y=int(np.mean([q['y'] for q in v])), num=k[0], street=k[1],
              lots=[(q['x'], q['y']) for q in v]) for k, v in _g.items()]
print('after dedupe/exclude', len(homes))
from scipy.spatial import cKDTree as _KD
_xy = np.array([[h['x'], h['y']] for h in homes], float)
_d, _ = _KD(_xy).query(_xy, k=2)
removed = [h for h, dd in zip(homes, _d[:, 1]) if dd > 250]
homes = [h for h, dd in zip(homes, _d[:, 1]) if dd <= 250]
print('removed isolated', len(removed))
print('homes', len(homes))

d = json.load(open(UP + 'wilsonville_streets.json'))
city = transform(to_sp, shape(d['city']['features'][0]['geometry']))
river = transform(to_sp, shape(d['rivers']['features'][0]['geometry'])) if d['rivers']['features'] else None

def sname(p):
    return ' '.join(x for x in [p['PREFIX'], p['STREETNAME'], p['FTYPE'], p['DIRECTION']] if x)

INTERNAL = re.compile(r'VILLEBOIS DR|COSTA CIR')
street_geoms = []
barriers = []
for f in d['streets']['features']:
    g = transform(to_sp, shape(f['geometry']))
    p = f['properties']
    nm = sname(p)
    street_geoms.append((nm, p['TYPE'], g))
    if p['TYPE'] in (1110, 1300) or (p['TYPE'] == 1400 and not INTERNAL.search(nm)):
        barriers.append(g)

hx = np.array([h['x'] for h in homes]); hy = np.array([h['y'] for h in homes])
frame = box(hx.min() - 3000, hy.min() - 3000, hx.max() + 3000, hy.max() + 3000)
edges = [frame.exterior] + barriers
if river is not None:
    edges.append(river.intersection(frame).boundary)
noded = unary_union(edges)
polys = list(polygonize(noded))
if river is not None:
    polys = [p for p in polys if p.representative_point().within(river) is False]
print('superblocks', len(polys))

from shapely.strtree import STRtree
tree = STRtree(polys)
blk = np.full(len(homes), -1)
for i, h in enumerate(homes):
    pt = Point(h['x'], h['y'])
    for j in tree.query(pt):
        if polys[j].contains(pt):
            blk[i] = j; break
    if blk[i] < 0:
        j = tree.nearest(pt); blk[i] = j
from collections import Counter
c = Counter(blk.tolist())
print(sorted(c.values(), reverse=True))
pickle.dump(dict(homes=homes, polys=polys, blk=blk, city=city, river=river, street_geoms=street_geoms), open('s1.pkl', 'wb'))
