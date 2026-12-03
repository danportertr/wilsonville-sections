import pickle, warnings, numpy as np
warnings.filterwarnings('ignore')
from shapely.ops import unary_union, polygonize
from shapely.geometry import Point
from shapely.strtree import STRtree
from collections import Counter
S = pickle.load(open('s2.pkl', 'rb'))
homes = S['homes']
xy = np.array([[h['x'], h['y']] for h in homes], float)
lines = [g for nm, t, g in S['street_geoms']]
polys = [p for p in polygonize(unary_union(lines)) if p.area > 2000]
tree = STRtree(polys)
blk = np.full(len(homes), -1)
pts = [Point(p) for p in xy]
hit = tree.query(pts, predicate='within')
for hi_, pi in zip(*hit):
    if blk[hi_] < 0 or polys[pi].area < polys[blk[hi_]].area: blk[hi_] = pi
c = Counter(blk[blk >= 0].tolist())
sz = np.array(sorted(c.values()))
print('blocks', len(polys), 'blocks w/ homes', len(c), 'homes not in a block', (blk < 0).sum())
print('block sizes pct 50/75/90/99/max', np.percentile(sz, [50, 75, 90, 99]).astype(int), sz.max())
print('homes in blocks >60:', sz[sz > 60].sum(), 'n', (sz > 60).sum())
pickle.dump(dict(polys=polys, blk=blk), open('blocks.pkl', 'wb'))
