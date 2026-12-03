import pickle, warnings
warnings.filterwarnings('ignore')
import numpy as np
from collections import Counter, defaultdict
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree
import re

S = pickle.load(open('s1.pkl', 'rb'))
homes = S['homes']
INTERNAL = re.compile(r'VILLEBOIS DR|COSTA CIR')
bar = [g for nm, t, g in S['street_geoms'] if t in (1110, 1121, 1122, 1300) or (t == 1400 and not INTERNAL.search(nm))]
if S['river'] is not None:
    bar.append(S['river'].boundary)
btree = STRtree(bar)
xy = np.array([[h['x'], h['y']] for h in homes], float)
kd = cKDTree(xy)
pairs = kd.query_pairs(260, output_type='ndarray')
segs = [LineString([xy[a], xy[b]]) for a, b in pairs]
hit = btree.query(segs, predicate='intersects')
crossing = set(hit[0].tolist())
par = list(range(len(homes)))
def find(a):
    while par[a] != a:
        par[a] = par[par[a]]; a = par[a]
    return a
for k, (a, b) in enumerate(pairs):
    if k in crossing: continue
    ra, rb = find(a), find(b)
    if ra != rb: par[ra] = rb
comp = np.array([find(i) for i in range(len(homes))])
c = Counter(comp.tolist())
sizes = sorted(c.values(), reverse=True)
print(len(c), sizes[:40], 'singletons/small:', sum(1 for s in sizes if s < 15), sum(s for s in sizes if s < 15))

# merge small components (<20) into nearest big component (not across barrier if possible)
big = {k for k, v in c.items() if v >= 20}
bigidx = np.array([i for i in range(len(homes)) if comp[i] in big])
bkd = cKDTree(xy[bigidx])
for k, v in c.items():
    if k in big: continue
    idx = np.where(comp == k)[0]
    dists, nn = bkd.query(xy[idx], k=8)
    best = None
    for row_i, i in enumerate(idx):
        for dist, j in zip(dists[row_i], nn[row_i]):
            seg = LineString([xy[i], xy[bigidx[j]]])
            crosses = len(btree.query(seg, predicate='intersects')) > 0
            cand = (crosses, dist, comp[bigidx[j]])
            if best is None or cand < best: best = cand
    comp[idx] = best[2]
c = Counter(comp.tolist())
print('after merge', len(c), sorted(c.values(), reverse=True))
S['comp'] = comp
pickle.dump(S, open('s2.pkl', 'wb'))

# top streets per comp
for k, v in sorted(c.items(), key=lambda kv: -kv[1]):
    idx = np.where(comp == k)[0]
    st = Counter(homes[i]['street'] for i in idx).most_common(5)
    cx, cy = xy[idx].mean(0)
    print(v, int(cx), int(cy), st)
