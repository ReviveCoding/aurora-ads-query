import sys
from g4open_policy_profile import *
if sys.argv[1]=='fresh':o,m,d,e=newcohort()
else:o,m,d,e=loadold(sys.argv[1])
env='selective';b=warning(o,d,env);sd=approval_effect(o,d,P2,env);base=e.evaluate(b,sd,0,d,True)
print('eligible missing',b['unknown'].sum(),'bad',int((b['unknown']&(o['budget_ok']==0)).sum()),'good',int((b['unknown']&(o['budget_ok']==1)).sum()),'verified useful',int((b['unknown']&(o['verified_ok']==1)).sum()),flush=True)
for q in (1/6,.5,.75,1):
 y=arm(o,m,d,e,b,sd,env,True,q,True,True)
 z=perf(e,y,base,strict=(q==1));print(q,z,flush=True)
 if q in (.5,1):
  # Worst case of paid B checks failing whenever the budget monitor has no answer.
  never_ok=b['unknown']&(d.paid_fraction<q)&(o['verified_ok']==1)
  u=y[0].copy();u[never_ok]=0
  print('no_paid_positive_upstream',q,perf(e,(u,*y[1:]),base),flush=True)

