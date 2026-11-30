import hashlib
import numpy as np
import g4open_policy_profile as p
p.seed=lambda part: int.from_bytes(hashlib.sha256(('g4-conditional-missingness-confirm-v1/'+part).encode()).digest()[:4],'big')
o,m,d,e=p.newcohort()
for env,share in [('h80',1/6),('selective',.75)]:
    b=p.warning(o,d,env); sd=p.approval_effect(o,d,p.P2,env)
    ctrl=e.evaluate(b,sd,0,d,True); y=p.arm(o,m,d,e,b,sd,env,True,share,True,True)
    for label,arr in [('completed',y[0]-ctrl[0]),('errors',y[1]-ctrl[1])]:
        print(env,label,'paired count equivalent 95',np.round(len(o)*np.asarray(p.bootstrap(arr,78534)),1), 'gains',int((arr>0).sum()),'losses',int((arr<0).sum()),flush=True)
    if env=='h80':
        other=e.evaluate(p.warning(o,d,env,.98,.05),p.approval_effect(o,d,p.Approval('fast',delay=1),env),0,d,True)
        print('fast', int(other[0].sum()), int(other[1].sum()), 'avg',p.cost(*other[:3],e.feasible).mean()/100,'vs fast',p.perf(e,y,other,strict=True),flush=True)
