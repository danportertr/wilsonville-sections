import pickle,numpy as np,sys
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix, csgraph
S=pickle.load(open('s2.pkl','rb'));T=pickle.load(open(sys.argv[1] if len(sys.argv)>1 else 's3.pkl','rb'))
xy=np.array([[h['x'],h['y']] for h in S['homes']],float)
for thr in (260,500):
  pieces=0;stray=0;multi=0
  for t in T['turfs']:
    m=np.array(t['members']);pr=cKDTree(xy[m]).query_pairs(thr,output_type='ndarray')
    n,lab=csgraph.connected_components(coo_matrix((np.ones(len(pr)),(pr[:,0],pr[:,1])),shape=(len(m),len(m))),directed=False)
    stray+=len(m)-np.bincount(lab).max(); multi+=n>1; pieces+=n
  print(f'gap>{thr}ft: turfs with >1 patch {multi}/{len(T["turfs"])}, extra patches {pieces-len(T["turfs"])}, homes outside main patch {stray}')
