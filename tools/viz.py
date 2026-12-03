import pickle,warnings,sys;warnings.filterwarnings('ignore')
import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
import numpy as np
S=pickle.load(open('s2.pkl','rb'));T=pickle.load(open('s3.pkl','rb'))
xy=np.array([[h['x'],h['y']] for h in S['homes']],float)
x0,x1,y0,y1=map(float,sys.argv[1:5])
fig,ax=plt.subplots(figsize=(13,13))
for nm,t,g in S['street_geoms']:
  for gg in getattr(g,'geoms',[g]):
    x,y=gg.xy;ax.plot(x,y,color='#999',lw=.6)
rng=np.random.default_rng(3)
for t in T['turfs']:
  c=rng.random(3)*.8+.1;m=t['members']
  ax.scatter(xy[m,0],xy[m,1],s=9,color=c)
  cx,cy=xy[m].mean(0);ax.text(cx,cy,t['id'],fontsize=8,weight='bold',color=c*0.6)
ax.set_xlim(x0,x1);ax.set_ylim(y0,y1);ax.set_aspect('equal');ax.axis('off');plt.savefig(sys.argv[5],dpi=80,bbox_inches='tight')
