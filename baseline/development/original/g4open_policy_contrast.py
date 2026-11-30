from pathlib import Path
import sys,os
import numpy as np
sys.path.insert(0,os.environ['G4_REPLAY'])
from generate import CFG
from policies import Draws,Evaluator,P2,approval_effect,warning,cost
from compare import estimate,bootstrap
def loadcohort(kind):
 o=np.load('output/'+kind+'.npz')['tape']; meta=np.load('/tmp/g4open_policy_'+kind+'.npz')['info']
 dr=Draws(len(o),CFG['signal_seeds']['natural'] if kind=='natural' else 71044263)
 return o,meta,dr,Evaluator(o)
def newflags(o,dr,env,sens=.9,fpr=.05,hpair=None):
 bad=o['budget_ok']==0
 if env=='cluster90':
  cov=dr.block_health<.9
 else:
  hb,hg=CFG['coverage'][env] if hpair is None else hpair
  cov=dr.coverage <np.where(bad,hb,hg)
 signal=dr.budget_label < np.where(bad,sens,fpr)
 return cov & signal
def response(o,meta,dr,e,b,sd,env,hold=False,race=None,B=False,A=None,q=0,new_sens=.9,new_fpr=.05,new_h=None):
 base=e.evaluate(b,sd,q,dr,hold)
 u,w,fee=[j.copy() for j in base[:3]]
 be=meta['Bextension'].copy()
 if race is not None:
  m=meta['raceCan'][:,race]
  u[m]=meta['raceU'][m,race];w[m]=meta['raceW'][m,race];fee[m]=meta['raceFee'][m,race]
  be[m]=meta['raceBext'][m,race]
 if B:
  vv=be&newflags(o,dr,env,new_sens,new_fpr,new_h)
  assert np.all((u[vv]+w[vv])==1)
  u[vv]=0;w[vv]=0
 if A:
  vv=meta['veto'+str(A)]
  w[vv]=0
 return u,w,fee
def summary(e,y,control,cluster=False):
 u,w,f=y;pu,pw,pf=control[:3];r=e.reference
 lo=estimate(w-r[1],cluster=cluster);up=estimate(10*u-9*e.learned-r[0],cluster=cluster)
 return [int(u.sum()),int(w.sum()),int((u-pu).sum()),int((w-pw).sum()),round((f-pf).sum()/100,2),round((cost(u,w,f,e.feasible)-cost(pu,pw,pf,e.feasible)).sum()/100,2),round(lo[2]*100,5),round(up[1]*10,5)]
if __name__=='__main__':
 for kind in ('natural','degraded_independent'):
  o,meta,d,e=loadcohort(kind)
  print(kind,'extension N',int(meta['Bextension'].sum()),'paid failed vs pending',[(int(x.sum()),int((x&(o['budget_ok']==0)).sum())) for x in (meta['Bextension']&meta['Btried'],meta['Bextension']&~meta['Btried'])],
        'a calls full,hedge/TP1/TP2/eligible false1/2',[int(meta[f].sum()) for f in ('hedgeall','hedge_slow','veto1','veto2','what_if1false','what_if2false')])
  print('race N',meta['raceCan'].sum(axis=0).tolist())
  for env,hold in [('full',False),('h90',True),('h80',True),('selective',True)]:
   b=warning(o,d,env);sd=approval_effect(o,d,P2,env);base=e.evaluate(b,sd,0,d,hold)
   print(env,'base',int(base[0].sum()),int(base[1].sum()))
   arms=[('B',dict(B=True)),('r2',dict(race=2)),('r1',dict(race=1)),('r0',dict(race=0)),('r2B',dict(B=True,race=2)),('r1B',dict(B=True,race=1)),('hedge2',dict(A=2))]
   if env=='h80':
    arms += [('r'+str(k)+'q'+str(round(q,3)),dict(race=k,q=q)) for k in (2,1,0) for q in (1/6,1/3,.5)]
   if env!='full' and env!='h80':
    arms=arms[:1]+arms[4:5]
   for lbl,pars in arms:
    y=response(o,meta,d,e,b,sd,env,hold,**pars)
    print(lbl,summary(e,y,base))

