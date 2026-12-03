import pickle,numpy as np,sys
from scipy.spatial import cKDTree
S=pickle.load(open('s2.pkl','rb'))
xy=np.array([[h['x'],h['y']] for h in S['homes']],float)
kd=cKDTree(xy)
for f in sys.argv[1:]:
  T=pickle.load(open(f,'rb'));tof=np.full(len(xy),-1)
  for k,t in enumerate(T['turfs']): tof[t['members']]=k
  if (tof<0).any(): print(f,'mismatch');continue
  d,nn=kd.query(xy,k=7);same=(tof[nn[:,1:]]==tof[:,None]).mean(1)
  per=[(same[t['members']].mean(),t['id']) for t in T['turfs']]
  per.sort()
  print(f,'overall %.3f'%same.mean(),'worst',[(i,round(p,2)) for p,i in per[:8]])
