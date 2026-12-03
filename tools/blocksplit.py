import pickle, numpy as np, sys
from collections import Counter
B = pickle.load(open('blocks.pkl', 'rb'))['blk']
for f in sys.argv[1:]:
    T = pickle.load(open(f, 'rb'))
    tof = np.full(len(B), -1)
    for k, t in enumerate(T['turfs']): tof[t['members']] = k
    split = homes_in_split = 0; nb = 0
    for b in set(B[B >= 0].tolist()):
        m = np.where(B == b)[0]
        if len(m) > 50: continue
        nb += 1
        c = Counter(tof[m].tolist())
        if len(c) > 1: split += 1; homes_in_split += len(m) - max(c.values())
    print(f, f'blocks (<=50 homes) split: {split}/{nb}, homes off their block\'s main section: {homes_in_split}')
