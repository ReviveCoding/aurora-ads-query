from pathlib import Path
import sys,os
import numpy as np
from random import Random
from functools import cache
from collections import Counter
sys.path.insert(0,os.environ['G4_REPLAY'])
from generate import CFG
from experiment import LAYOUTS,TERMINALS,BUDGET,APPROVAL,DEFER,WAIT,RUN,COST,action,advance,first_public_receipt,deadline_here,alarm_here,make_world,settle,candidates
from policies import Draws,Evaluator,P2,approval_effect,warning,cost
from compare import bootstrap,estimate
@cache
def act(s):
 return action('learned_2' if s.tier and s.busy else 'first_receipt',s)
def nxt(s,a,w,special=False):
 y,rs=advance(s,a,w)
 return first_public_receipt(s,y,rs) if special or (not (s.tier and s.busy) and deadline_here(s)) else y

def categorize(s):
 return (s.approval==1 and s.budget<0 and act(s)==RUN and not alarm_here(s)
         and BUDGET not in candidates(s))
def run_fork(st,w):
 s=nxt(st,BUDGET,w,True);f=COST[BUDGET]
 while True:
  a=act(s)
  if a in TERMINALS:break
  f+=COST.get(a,0);s=nxt(s,a,w)
 assert not alarm_here(s)
 result=settle(s,a,w)
 return result['useful'],result['wrong'],f,categorize(s)

# Fixed before calculating outcome contrasts. A duplicate denial read is observational only:
# launch alongside A when B is already confirmed or after 1 minute with A pending and slot open.
def generate(kind,seed):
 o=np.load('output/'+kind+'.npz')['tape'];n=len(o);R=Random(seed);size=n//3
 info=np.zeros(n,dtype=[('term_B','?'),('term_A','?'),('term_BA','?'),('Bextension','?'),('Btried','?'),('hedgeall','?'),('hedge_slow','?'),('veto2','?'),('veto1','?'),('what_if1false','?'),('what_if2false','?'),('raceCan','?',(3,)),('raceU','i1',(3,)),('raceW','i1',(3,)),('raceFee','i2',(3,)),('raceBext','?',(3,))])
 for i in range(n):
  w=make_world(R,LAYOUTS[i//size]);s=w.initial
  if s.layout=='both_visible' or not s.tier:continue
  f=0;started_known_B=-1;A_end=-1;hedge_slow=False; forks={}
  while True:
   a=act(s)
   if a in TERMINALS:break
   if a==APPROVAL and s.budget==1:
    started_known_B=s.time
    info['hedgeall'][i]=True
   if a==WAIT and s.tier and s.pending and s.budget<0 and s.approval==1 and BUDGET in candidates(s):
    for k in range(s.time+1):
     if k not in forks:forks[k]=(s,f)
   before=s;s=nxt(s,a,w);f+=COST.get(a,0)
   if a==APPROVAL and before.budget==1:
    A_end=s.time
    hedge_slow=(s.time>before.time+1 and before.time+1<w.expires_at)
    info['hedge_slow'][i]=hedge_slow
  assert f==(o['l_fee'][i] if w.initial.busy else o['s_fee'][i])
  if a==RUN:
   info['term_B'][i]=s.approval==1 and s.budget<0
   info['term_A'][i]=s.budget==1 and s.approval<0
   info['term_BA'][i]=s.budget<0 and s.approval<0
  info['Bextension'][i]=categorize(s)
  info['Btried'][i]=bool(s.tried&1)
  if started_known_B>=0 and a==RUN and s.approval<0 and s.budget==1:
   assert A_end==s.time and not alarm_here(s) and o['side_start'][i]<0
   info['veto1'][i]=not w.bits[1]
   info['veto2'][i]=not w.bits[1] and s.time-started_known_B>=2
   info['what_if1false'][i]=bool(w.bits[1])
   info['what_if2false'][i]=bool(w.bits[1] and s.time-started_known_B>=2)
   if s.time-started_known_B>=2:assert hedge_slow
  for k,(at,fee) in forks.items():
   assert o['side_start'][i]<0 and o['alarm_t'][i]<0 and not o['both_unknown'][i]
   u,z,added_fee,bext=run_fork(at,w)
   info['raceCan'][i,k]=1;info['raceU'][i,k]=u;info['raceW'][i,k]=z;info['raceFee'][i,k]=fee+added_fee;info['raceBext'][i,k]=bext
 np.savez_compressed('/tmp/g4open_policy_'+kind+'.npz',info=info)
 print(kind,n, 'finished',flush=True)
if __name__=='__main__':
 kind=sys.argv[1];generate(kind,CFG['world_seeds']['natural'] if kind=='natural' else 61044263)

