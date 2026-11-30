import csv
import hashlib
import os
from pathlib import Path
from random import Random
import sys
import numpy as np
sys.path.insert(0,os.environ['G4_REPLAY'])
from generate import CFG,DTYPE,LAYOUTS,make_world,build_row
from g4open_policy_pathstudy import act,nxt,run_fork,categorize
from experiment import WAIT,BUDGET,TERMINALS,deadline_here,alarm_here,COST,candidates
from policies import Draws,Evaluator,warning,P2,Approval,approval_effect,cost
from g4open_policy_contrast import newflags
from compare import bootstrap,estimate

# Locked fresh-candidate before reading the combination on the primary or independence cohorts.
# H plus 1/6 strict verification of missing budgets in original alarm-eligible states, 2-min P2,
# only repeat+busy+WAIT+subscribed push+confirmed approval races from first admissible time.
# At an otherwise-execute, approved/B unresolved terminal where there is no legal unused budget
# query and no old alarm gate, a same-scope already received positive budget-shortage warning vetoes.
# Secondary stress removes callback availability after any failed regular paid budget call.
def seed(s):return int.from_bytes(hashlib.sha256(('g4-eligibility-race-v1/'+s).encode()).digest()[:4],'big')
def newcohort():
 n=900000;wr=Random(seed('world'));o=np.empty(n,dtype=DTYPE)
 dt=np.dtype([('Bextension','?'),('Btried','?'),('raceCan','?'),('raceU','i1'),('raceW','i1'),('raceFee','i2'),('raceBext','?')])
 m=np.zeros(n,dtype=dt)
 for i in range(n):
  k=i//(n//3);w=make_world(wr,LAYOUTS[k]);o[i]=build_row(w,k);s=w.initial
  if s.tier!=1 or s.layout=='both_visible':continue
  fee=0;fork=None
  while True:
   a=act(s)
   if a in TERMINALS:break
   if fork is None and s.busy and a==WAIT and s.pending and s.budget<0 and s.approval==1 and BUDGET in candidates(s):
    fork=(s,fee)
   s=nxt(s,a,w);fee+=COST.get(a,0)
  m['Bextension'][i]=categorize(s);m['Btried'][i]=bool(s.tried&1)
  if fork:
   u,ww,f,ext=run_fork(fork[0],w);m['raceCan'][i]=True;m['raceU'][i]=u;m['raceW'][i]=ww
   m['raceFee'][i]=fork[1]+f;m['raceBext'][i]=ext
 dr=Draws(n,seed('signal'));print('fresh seeds',seed('world'),seed('signal'),flush=True)
 return o,m,dr,Evaluator(o)
def loadold(kind):
 o=np.load('output/'+kind+'.npz')['tape'];m0=np.load('/tmp/g4open_policy_'+kind+'.npz')['info']
 m={k:m0[k] for k in ('Bextension','Btried')}
 for k in ('raceCan','raceU','raceW','raceFee','raceBext'):
  m[k]=m0[k][:,0]
 m['raceCan']=m['raceCan']&(o['busy']==1)
 dr=Draws(len(o),CFG['signal_seeds']['natural'] if kind=='natural' else 71044263)
 return o,m,dr,Evaluator(o)
def arm(o,m,d,e,b,sd,env,hold,q,race,extend,correlated=False):
 u,w,f=e.evaluate(b,sd,q,d,hold)[:3]
 use=m['raceCan'] if race else np.zeros(len(o),bool)
 be=m['Bextension'].copy();spent=m['Btried'].copy()
 if race:
  u[use]=m['raceU'][use];w[use]=m['raceW'][use];f[use]=m['raceFee'][use]
  be[use]=m['raceBext'][use];spent[use]=True
 veto=be & newflags(o,d,env)
 if correlated:veto&=~spent
 if extend:
  assert np.all((u+w)[veto]==1);u[veto]=0;w[veto]=0
 return u,w,f,be
def perf(e,y,c,seed=304094,strict=False):
 u,w,f=y[:3];cu,cw,cf=c[:3]
 def ci(x,seed):return np.array(bootstrap(x,seed) if strict else estimate(x))
 risk=100*ci(w-e.reference[1],seed)
 good=10*ci(10*u-e.reference[0]-9*e.learned,seed+1)
 loss=ci(cost(u,w,f,e.feasible)-cost(cu,cw,cf,e.feasible),seed+2)/100
 return {'U':int(u.sum()),'W':int(w.sum()),'dU':int((u-cu).sum()),'dW':int((w-cw).sum()),
         'loss':round(cost(u,w,f,e.feasible).mean()/100,7),'lossD95':np.round(loss,7).tolist(),
         'Wref95_pp':np.round(risk,5).tolist(),'U90_95_pp':np.round(good,5).tolist(),
         'extra_paid_cost':round((f-cf).sum()/100,2),'both':bool(risk[2]<=0 and good[1]>=0)}
def go(kind):
 if kind=='fresh':o,m,d,e=newcohort()
 else:o,m,d,e=loadold(kind)
 print(kind,'ref',int(e.reference[0].sum()),int(e.reference[1].sum()),'learned',int(e.learned.sum()),flush=True)
 for env in ('full','h80','selective'):
  degraded=env!='full';q=(1/6 if degraded else 0)
  b=warning(o,d,env);sd=approval_effect(o,d,P2,env);c=e.evaluate(b,sd,0,d,hold=degraded)
  chosen=arm(o,m,d,e,b,sd,env,degraded,q,True,True)
  for lbl,y in [('race_only',arm(o,m,d,e,b,sd,env,degraded,0,True,False)),('extension_only',arm(o,m,d,e,b,sd,env,degraded,0,False,True)),('combined_noextra',arm(o,m,d,e,b,sd,env,degraded,0,True,True)),('chosen',chosen),('shared_failure',arm(o,m,d,e,b,sd,env,degraded,q,True,True,True))]:
   result=perf(e,y,c,strict=lbl=='chosen' and kind=='fresh' and env=='h80')
   print(kind,env,lbl,result,flush=True)
  if env=='h80':
   oldfast=e.evaluate(warning(o,d,env,.98,.05),approval_effect(o,d,Approval('fast',delay=1),env),0,d,True)
   print(kind,'old upgraded',int(oldfast[0].sum()),int(oldfast[1].sum()),'chosen vs old upgraded',perf(e,chosen,oldfast),flush=True)
   print(kind,'new scope, extra verifications, race count',int(chosen[3].sum()),int((b['unknown']&(d.paid_fraction<q)).sum()),int(m['raceCan'].sum()),flush=True)
if __name__=='__main__':go(sys.argv[1])

