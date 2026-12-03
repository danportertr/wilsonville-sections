import pickle, warnings, json, re
warnings.filterwarnings('ignore')
import numpy as np
from collections import Counter, defaultdict
from scipy.spatial import cKDTree
from shapely.geometry import MultiPoint, Point, mapping
from shapely.ops import unary_union, voronoi_diagram
import shapely
from pyproj import Transformer

S = pickle.load(open('s2.pkl', 'rb'))
homes, comp = S['homes'], S['comp']
xy = np.array([[h['x'], h['y']] for h in homes], float)
TARGET = 67
CHUNK = 14

NAMES = {  # keyed by dominant street, (name, code)
    'SW BARBER ST': ('Villebois', 'VB'),
    'SW ARBOR LAKE DR': ('Charbonneau', 'CH'),
    'SW MEADOWS LOOP': ('Meadows / Canyon Creek', 'MC'),
    'SW ORCHARD DR': ('Willamette Way / Orchard', 'WW'),
    'SW MARIGOLD TER': ('Frog Pond', 'FP'),
    'SW THORNTON DR': ('Thornton / Roanoke', 'TR'),
    'SW RUTH ST': ('Ruth St / Wilson Ln', 'RW'),
    'SW VALE CT': ('Ash Meadows / Vale Ct', 'AM'),
    'SW ASH MEADOWS BLVD': ('Ash Meadows / Vale Ct', 'AM'),
    'SW WOODBURY LOOP': ('Woodbury Loop', 'WB'),
    'SW MAGNOLIA AVE': ('Old Town', 'OT'),
    'SW WAGNER ST': ('Wagner St', 'WG'),
    'SW MONTGOMERY WAY': ('Montgomery / Cedar Pointe', 'MP'),
    'SW MATZEN DR': ('Hazelwood', 'HZ'),   # only via OWN_NBHD below; step 2 groups it with Villebois
}

def numval(s):
    m = re.match(r'\d+', s); return int(m.group()) if m else 0

def make_units(idx):
    units = []
    bystreet = defaultdict(list)
    for i in idx: bystreet[homes[i]['street']].append(i)
    for st, ii in bystreet.items():
        ii = np.array(ii)
        # connected runs along street (gap 450 ft)
        kd = cKDTree(xy[ii]); par = list(range(len(ii)))
        def f(a):
            while par[a] != a: par[a] = par[par[a]]; a = par[a]
            return a
        for a, b in kd.query_pairs(450):
            par[f(a)] = f(b)
        runs = defaultdict(list)
        for k in range(len(ii)): runs[f(k)].append(ii[k])
        for run in runs.values():
            run = sorted(run, key=lambda i: numval(homes[i]['num']))
            n = len(run); nch = max(1, int(np.ceil(n / CHUNK)))
            for c in np.array_split(np.array(run), nch):
                units.append(list(c))
    return units


from scipy.sparse import coo_matrix, csgraph
from scipy.sparse.linalg import eigsh
def unit_graph(units):
    owner = np.concatenate([[k]*len(u) for k,u in enumerate(units)])
    pts = np.concatenate([u for u in units])
    kd = cKDTree(xy[pts])
    pr = kd.query_pairs(210, output_type='ndarray')
    a, b = owner[pr[:,0]], owner[pr[:,1]]
    m = a != b
    n = len(units)
    W = coo_matrix((np.ones(m.sum()), (a[m], b[m])), shape=(n, n)).tocsr()
    W = W + W.T
    return W

def split_order(units, W):
    n = len(units)
    if n <= 2: return np.arange(n)
    L = csgraph.laplacian(W.astype(float), normed=True)
    try:
        vals, vecs = eigsh(L, k=2, sigma=-1e-3, which='LM', v0=np.ones(L.shape[0]))  # fixed start -> reproducible
        f = vecs[:, np.argsort(vals)[1]]
    except Exception:
        c = np.array([xy[u].mean(0) for u in units]); c -= c.mean(0)
        f = c @ np.linalg.svd(c, full_matrices=False)[2][0]
    return np.argsort(f)

def bisect(units, k):
    if k == 1: return [units]
    w = np.array([len(u) for u in units], float)
    k1 = k // 2; tgt = w.sum() * k1 / k
    W = unit_graph(units)
    ncomp, lab = csgraph.connected_components(W, directed=False)
    if ncomp > 1:
        # order components spatially (x then y along principal axis), then cut by cumulative weight
        cc = np.array([xy[[i for j in np.where(lab==c)[0] for i in units[j]]].mean(0) for c in range(ncomp)])
        cw = np.array([w[lab==c].sum() for c in range(ncomp)])
        big = cw.argmax()
        if cw[big] > 0.85 * w.sum():
            # one dominant component: split it spectrally, attach small ones to nearest side
            idx = np.where(lab==big)[0]
            sub = [units[j] for j in idx]
            order = idx[split_order(sub, W[idx][:, idx])]
        else:
            d = cc - cc.mean(0); ax = np.linalg.svd(d, full_matrices=False)[2][0]
            corder = np.argsort(d @ ax)
            order = np.concatenate([np.where(lab==c)[0] for c in corder])
            cum = np.cumsum(w[order]); cut = int(np.argmin(np.abs(cum - tgt))) + 1
            cut = min(max(cut, 1), len(units)-1)
            A = [units[i] for i in order[:cut]]; B = [units[i] for i in order[cut:]]
            return bisect(A, k1) + bisect(B, k - k1)
        cum = np.cumsum(w[order]); cut = int(np.argmin(np.abs(cum - tgt))) + 1
        cut = min(max(cut, 1), len(order)-1)
        A = [units[i] for i in order[:cut]]; B = [units[i] for i in order[cut:]]
        rest = [j for j in range(len(units)) if lab[j] != big]
        ca = xy[[i for u in A for i in u]]; cb = xy[[i for u in B for i in u]]
        ka, kb = cKDTree(ca), cKDTree(cb)
        for j in rest:
            p = xy[units[j]]
            (A if ka.query(p)[0].min() <= kb.query(p)[0].min() else B).append(units[j])
        return bisect(A, k1) + bisect(B, k - k1)
    order = split_order(units, W)
    cum = np.cumsum(w[order]); cut = int(np.argmin(np.abs(cum - tgt))) + 1
    cut = min(max(cut, 1), len(units)-1)
    A = [units[i] for i in order[:cut]]; B = [units[i] for i in order[cut:]]
    return bisect(A, k1) + bisect(B, k - k1)




def fix_frag(parts, lo=12, hi=140, thr=260, iters=15):
    members = [list(p[0]) if len(p) == 1 else [i for u in p for i in u] for p in parts]
    allm = np.array([i for m in members for i in m])
    own = np.concatenate([[k] * len(m) for k, m in enumerate(members)])
    loc = {h: j for j, h in enumerate(allm)}
    pr = cKDTree(xy[allm]).query_pairs(thr, output_type='ndarray')
    nbrs = [[] for _ in allm]
    for a, b in pr: nbrs[a].append(b); nbrs[b].append(a)
    sizes = np.bincount(own, minlength=len(members))
    far_kd = cKDTree(xy[allm])
    for _ in range(iters):
        moved = 0
        for p in range(len(members)):
            idx = np.where(own == p)[0]
            if len(idx) == 0: continue
            sidx = set(idx.tolist()); comp = {}; cid = 0
            for s0 in idx:
                if s0 in comp: continue
                stack = [s0]; comp[s0] = cid
                while stack:
                    u = stack.pop()
                    for v in nbrs[u]:
                        if v in sidx and v not in comp: comp[v] = cid; stack.append(v)
                cid += 1
            if cid == 1: continue
            groups = defaultdict(list)
            for u, c_ in comp.items(): groups[c_].append(u)
            main = max(groups, key=lambda c_: len(groups[c_]))
            for c_, g in sorted(groups.items(), key=lambda kv: len(kv[1])):
                if c_ == main: continue
                tally = defaultdict(int)
                for u in g:
                    for v in nbrs[u]:
                        if own[v] != p: tally[own[v]] += 1
                if not tally:
                    # nothing within touching distance: look a little farther (up to 450 ft)
                    gd, gn = far_kd.query(xy[allm[g]], k=12, distance_upper_bound=450)
                    for row_d, row_n in zip(gd, gn):
                        for dd, v in zip(row_d, row_n):
                            if np.isfinite(dd) and own[v] != p: tally[own[v]] += 1
                    if tally:
                        main_d = far_kd.query(xy[allm[g]], k=1)[0]
                        mainpts = cKDTree(xy[allm[groups[main]]])
                        if mainpts.query(xy[allm[g]])[0].min() < 450: tally = {}
                for tgt in sorted(tally, key=lambda k: -tally[k]):
                    if sizes[tgt] + len(g) <= hi and sizes[p] - len(g) >= lo:
                        own[g] = tgt; sizes[tgt] += len(g); sizes[p] -= len(g); moved += 1
                        break
        if not moved: break
    out = [[] for _ in members]
    for j, h in enumerate(allm): out[own[j]].append(int(h))
    return [[m] for m in out if m]




from scipy.optimize import linear_sum_assignment
from scipy.sparse.csgraph import dijkstra
def capacitated(idx, parts, iters=12, thr=260):
    idx = np.array(idx); n = len(idx); k = len(parts)
    if k == 1: return [[list(map(int, idx))]]
    pos = {h: j for j, h in enumerate(idx)}
    P = xy[idx]
    pr = cKDTree(P).query_pairs(thr, output_type='ndarray')
    w = np.linalg.norm(P[pr[:, 0]] - P[pr[:, 1]], axis=1) + 1.0
    G = coo_matrix((w, (pr[:, 0], pr[:, 1])), shape=(n, n)).tocsr()
    G = G + G.T
    avg = n / k
    lo = int(min(52, np.floor(avg) - 6)); hi = int(max(84, np.ceil(avg) + 8))
    lab = np.zeros(n, int)
    for c, p in enumerate(parts):
        for u in p:
            for h in u: lab[pos[h]] = c
    BIG = 1e7
    prev = None
    for it in range(iters):
        meds = []
        for c in range(k):
            mem = np.where(lab == c)[0]
            if len(mem) == 0: meds.append(int(c * n // k)); continue  # deterministic fallback
            cen = P[mem].mean(0)
            meds.append(mem[np.argmin(np.linalg.norm(P[mem] - cen, axis=1))])
        Dg = dijkstra(G, indices=meds)  # k x n
        # unreachable -> large euclidean-based penalty
        for c in range(k):
            bad = ~np.isfinite(Dg[c])
            Dg[c, bad] = 5000 + 3 * np.linalg.norm(P[bad] - P[meds[c]], axis=1)
        cost = np.repeat(Dg.T, hi, axis=1)  # n x (k*hi)
        cols_bonus = np.tile(np.r_[np.full(lo, -BIG), np.zeros(hi - lo)], k)
        r, cidx = linear_sum_assignment(cost + cols_bonus[None, :])
        new = np.empty(n, int); new[r] = cidx // hi
        if prev is not None and (new == lab).all(): break
        lab = new; prev = new
    return [[list(map(int, idx[lab == c]))] for c in range(k)]


from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import lil_matrix
B = pickle.load(open('blocks.pkl', 'rb'))
BLK = B['blk']
MAXBLOCK = 50

def block_units(idx):
    units = []
    byb = defaultdict(list)
    loose = []
    for i in idx:
        if BLK[i] >= 0: byb[BLK[i]].append(i)
        else: loose.append(i)
    for b, mem in byb.items():
        if len(mem) <= MAXBLOCK: units.append(list(mem))
        else: loose.extend(mem)
    if loose: units.extend(make_units(np.array(loose)))
    return units

def assign_units(idx, parts, iters=6, thr=260):
    idx = np.array(idx); n = len(idx); k = len(parts)
    if k == 1: return [[list(map(int, idx))]]
    pos = {h: j for j, h in enumerate(idx)}
    P = xy[idx]
    pr = cKDTree(P).query_pairs(thr, output_type='ndarray')
    w = np.linalg.norm(P[pr[:, 0]] - P[pr[:, 1]], axis=1) + 1.0
    G = coo_matrix((w, (pr[:, 0], pr[:, 1])), shape=(n, n)).tocsr(); G = G + G.T
    units = block_units(idx)
    uloc = [np.array([pos[h] for h in u]) for u in units]
    wts = np.array([len(u) for u in units], float)
    avg = n / k
    lo = int(min(45, np.floor(avg) - 12)); hi = int(max(90, np.ceil(avg) + 15))
    lab_home = np.zeros(n, int)
    for c, p in enumerate(parts):
        for u in p:
            for h in u: lab_home[pos[h]] = c
    ulab = None
    for it in range(iters):
        meds = []
        for c in range(k):
            mem = np.where(lab_home == c)[0]
            cen = P[mem].mean(0)
            meds.append(mem[np.argmin(np.linalg.norm(P[mem] - cen, axis=1))])
        Dg = dijkstra(G, indices=meds)
        for c in range(k):
            bad = ~np.isfinite(Dg[c])
            Dg[c, bad] = 5000 + 3 * np.linalg.norm(P[bad] - P[meds[c]], axis=1)
        C = np.array([[(Dg[c, ul] ** 2).sum() / 1000.0 for c in range(k)] for ul in uloc])  # U x k
        U = len(units)
        cand = np.argsort(C, axis=1)[:, :min(k, 8)]
        vars_ = [(u, c) for u in range(U) for c in cand[u]]
        nv = len(vars_)
        cost = np.array([C[u, c] for u, c in vars_])
        A1 = lil_matrix((U, nv)); A2 = lil_matrix((k, nv))
        for j, (u, c) in enumerate(vars_):
            A1[u, j] = 1; A2[c, j] = wts[u]
        cons = [LinearConstraint(A1.tocsr(), 1, 1), LinearConstraint(A2.tocsr(), lo, hi)]
        res = milp(cost, constraints=cons, integrality=np.ones(nv), bounds=Bounds(0, 1),
                   options=dict(time_limit=40, mip_rel_gap=0.002, disp=False))
        if res.x is None:
            lo -= 5; hi += 5; continue
        newu = np.zeros(U, int)
        for j, (u, c) in enumerate(vars_):
            if res.x[j] > 0.5: newu[u] = c
        for u, ul in enumerate(uloc): lab_home[ul] = newu[u]
        if ulab is not None and (newu == ulab).all(): break
        ulab = newu
    out = [[list(map(int, idx[lab_home == c]))] for c in range(k)]
    return [p for p in out if p[0]]


to_ll = Transformer.from_crs(2913, 4326, always_xy=True).transform
turf_of = np.full(len(homes), -1)
turfs = []
nbhds = []
# LOCKED MODE (default): keep the section each home already has in ../sections.json, so
# routine rebuilds (typo fixes, removing a house, new styling) don't reshuffle volunteers.
# Pass --reassign to recompute every section from scratch.
import os, sys, json as _json
LOCK = '--reassign' not in sys.argv and os.path.exists('../sections.json')
prev = {}
if LOCK:
    _P = _json.load(open('../sections.json'))
    for _t in _P['turfs']:
        for _h in _t['homes']:
            prev[(_h[2], _h[3])] = _t['id']
    prev_order = {t['id']: j for j, t in enumerate(_P['turfs'])}
    print('locked mode: reusing', len(prev), 'existing home assignments (use --reassign to recompute)')
    # A section must stay in one neighborhood. If the data changed enough that step 2 now groups some
    # of a section's homes differently (e.g. removing the Ash Meadows apartments cut Ryber Rd off from
    # Vale Ct), put every home back in the neighborhood most of its section is in.
    _by = defaultdict(list)
    for _i, _h in enumerate(homes):
        _sid = prev.get((_h['num'], _h['street']))
        if _sid: _by[_sid].append(_i)
    for _sid, _m in _by.items():
        _top = Counter(comp[_m].tolist()).most_common(1)[0][0]
        if (comp[_m] != _top).any():
            print(f'  {_sid}: keeping {int((comp[_m] != _top).sum())} home(s) with the rest of their section')
            comp[_m] = _top
    # Sections the owner treats as a neighborhood of their own even though step 2 joins them to a
    # bigger one. The section keeps its ID (VB-37 stays VB-37) so links and printed pages still work.
    OWN_NBHD = ['VB-37']   # Hazelwood
    for _sid in OWN_NBHD:
        if _sid in _by: comp[_by[_sid]] = comp.max() + 1
else:
    print('reassign mode: computing all sections from scratch')

for key, n in sorted(Counter(comp.tolist()).items(), key=lambda kv: -kv[1]):
    idx = np.where(comp == key)[0]
    dom = Counter(homes[i]['street'] for i in idx).most_common(1)[0][0]
    name, code = NAMES[dom]
    nb = dict(name=name, code=code, homes=int(n), turfs=[])
    if LOCK:
        groups = defaultdict(list); orphans = []
        for i in idx:
            sid = prev.get((homes[i]['num'], homes[i]['street']))
            (groups[sid].append(int(i)) if sid else orphans.append(int(i)))
        if not groups:
            raise SystemExit(f'{name}: no homes found in sections.json; rerun with --reassign')
        if orphans:  # new homes: join the section of the nearest already-assigned home
            assigned = [i for g in groups.values() for i in g]
            lab = {i: sid for sid, g in groups.items() for i in g}
            kd_a = cKDTree(xy[assigned])
            for i in orphans:
                groups[lab[assigned[kd_a.query(xy[i])[1]]]].append(i)
            print(f'  {name}: placed {len(orphans)} new home(s) in nearest sections')
        for sid in sorted(groups, key=lambda s_: prev_order.get(s_, 1e9)):
            members = groups[sid]
            turf_of[members] = len(turfs)
            turfs.append(dict(id=sid, nbhd=name, code=code, members=members)); nb['turfs'].append(sid)
        nbhds.append(nb)
        continue
    k = max(1, int(round(n / TARGET)))
    parts = fix_frag(assign_units(idx, capacitated(idx, bisect(make_units(idx), k))), lo=40, hi=95)
    # number sections in a north->south snake
    cents = [xy[[i for u in p for i in u]].mean(0) for p in parts]
    order = sorted(range(len(parts)), key=lambda j: (-round(cents[j][1] / 1500), cents[j][0] * (1 if round(cents[j][1] / 1500) % 2 else -1)))
    for num, j in enumerate(order, 1):
        members = [i for u in parts[j] for i in u]
        tid = len(turfs)
        turf_of[members] = tid
        t = dict(id=f'{code}-{num:02d}', nbhd=name, code=code, members=members)
        turfs.append(t); nb['turfs'].append(t['id'])
    nbhds.append(nb)

sizes = [len(t['members']) for t in turfs]
print('turfs', len(turfs), 'min', min(sizes), 'max', max(sizes), 'mean', np.mean(sizes))
print(sorted(sizes))

# polygons: voronoi of homes, clipped to buffered homes per neighborhood
allpts = MultiPoint([Point(p) for p in xy])
env = allpts.envelope.buffer(2000)
vor = voronoi_diagram(allpts, envelope=env)
cells = list(vor.geoms)
ptree = shapely.STRtree([Point(p) for p in xy])
cell_home = {}
for ci, cell in enumerate(cells):
    hits = ptree.query(cell, predicate='contains')
    for h in hits: cell_home[h] = cell
nb_hull = {}
for key in set(comp.tolist()):
    idx = np.where(comp == key)[0]
    nb_hull[key] = unary_union([Point(xy[i]).buffer(170) for i in idx]).buffer(60).buffer(-60)
for t in turfs:
    m = t['members']
    key = comp[m[0]]
    poly = unary_union([cell_home[i] for i in m]).intersection(nb_hull[key])
    poly = poly.buffer(15).buffer(-15).simplify(12)
    t['poly'] = poly

def ll(geom):
    return shapely.ops.transform(to_ll, geom)

out_turfs = []
for t in turfs:
    m = t['members']
    hs = sorted(m, key=lambda i: (homes[i]['street'].replace('SW ', ''), numval(homes[i]['num'])))
    streets = Counter(homes[i]['street'] for i in m)
    pts = [to_ll(*xy[i]) for i in hs]
    out_turfs.append(dict(
        id=t['id'], nbhd=t['nbhd'], n=len(m),
        streets=[[s, c] for s, c in sorted(streets.items(), key=lambda kv: (-kv[1], kv[0]))],
        homes=[[round(p[1], 6), round(p[0], 6), homes[i]['num'], homes[i]['street']] for p, i in zip(pts, hs)],
        geom=mapping(ll(t['poly'])),
    ))
json.dump(dict(nbhds=[dict(name=n['name'], code=n['code'], homes=n['homes'], turfs=n['turfs']) for n in nbhds], turfs=out_turfs),
          open('turfs.json', 'w'))
pickle.dump(dict(turfs=turfs, nbhds=nbhds, turf_of=turf_of), open('s3.pkl', 'wb'))
for n in nbhds: print(n['name'], n['homes'], len(n['turfs']))
