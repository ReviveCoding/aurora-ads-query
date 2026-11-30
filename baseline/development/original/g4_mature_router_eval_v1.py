from collections import deque
from pathlib import Path
import math
import numpy as np
from scipy.stats import t
import g4open_policy_profile as p
from g4_maturity_cohort_v1 import stable

# Frozen before evaluating the new tape. Twelve independently reset deployments.
GROUPS=12
COLD=.5; LOW=1/6; HIGH=.75; ROLLING=24; START=10; THRESHOLD=.25; LAG=16
def choose_from_receipts(ids, draw, payload, archive, lag=LAG, keep_negative=1.):
    probs=np.empty(len(ids))
    hist=deque(maxlen=ROLLING)
    for j,i in enumerate(ids):
        if j>=lag:
            k=ids[j-lag]
            if draw[k]<LOW: # An already purchased, randomized audit in every policy branch
                signed=payload[k]
                if signed>=0 and (signed==0 or archive[k]<keep_negative):
                    hist.append(signed)
        if len(hist)<START:
            probs[j]=COLD
        elif (1+sum(hist))/(2+len(hist))>=THRESHOLD:
            probs[j]=HIGH
        else: probs[j]=LOW
    return probs
def summary_interval(x, episodes):
    a=np.array([x[idx].mean() for idx in episodes])
    h=t.ppf(.975,len(a)-1)*a.std(ddof=1)/np.sqrt(len(a))
    return np.round([a.mean(),a.mean()-h,a.mean()+h],6).tolist()
def main():
    pack=np.load('/tmp/g4_mature_tape_v1.npz')
    o,m,payload=[pack[k] for k in ['o','m','signed']]
    n=len(o);d=p.Draws(n,stable('signal'));e=p.Evaluator(o)
    print('ref',int(e.reference[0].sum()),int(e.reference[1].sum()),'learn',int(e.learned.sum()),'target',.1*e.reference[0].sum()+.9*e.learned.sum(),flush=True)
    layout=n//3; sub=layout//GROUPS
    gen=np.random.default_rng(stable('independent arrival order'))
    episodes=[gen.permutation(np.concatenate([np.arange(k*layout+j*sub,k*layout+(j+1)*sub) for k in range(3)])) for j in range(GROUPS)]
    archive=np.random.default_rng(stable('archival-payload-selection')).random(n)
    env_names=['h80','h915','selective'];world={}
    for name in env_names:
        b=p.warning(o,d,name);sd=p.approval_effect(o,d,p.P2,name)
        two=[p.arm(o,m,d,e,b,sd,name,True,q,True,True)[:3] for q in [0,1]]
        world[name]=(b['unknown'],two)
        u0,w0,_=two[0];u1,w1,_=two[1]
        qmin=max(0,(w0.sum()-e.reference[1].sum())/(w0.sum()-w1.sum()))
        target=.9*e.learned.sum()+.1*e.reference[0].sum()
        qmax=min(1,(u0.sum()-target)/(u0.sum()-u1.sum()))
        print('static mean feasible interval',name,round(qmin,4),round(qmax,4),int(b['unknown'].sum()),int((b['unknown']&(o['budget_ok']==0)).sum()),flush=True)
    for case in ('h80','h915','selective','switch37500','switch5000'):
        regime=np.zeros(n,dtype='i1')
        for j,idx in enumerate(episodes):
            if case in env_names: regime[idx]=env_names.index(case)
            else:
                span=int(case[6:]);regime[idx]=1+((np.arange(len(idx))//span+j)%2)
        unknown=np.choose(regime,[world[k][0] for k in env_names]).astype(bool)
        all0=[np.choose(regime,[world[k][1][0][a] for k in env_names]) for a in range(3)]
        all1=[np.choose(regime,[world[k][1][1][a] for k in env_names]) for a in range(3)]
        d0=d.paid_fraction; conditional=unknown & (regime==2)
        known=np.where(regime==2,HIGH,LOW)
        names=['low','high','given_regime','receipt_only']+(['negative_receipt_25pct'] if case in ('h80','selective','switch37500') else [])
        for arm in names:
            q=np.zeros(n,dtype=float)
            if arm in ('low','high','given_regime'): q.fill(LOW if arm=='low' else HIGH);q=known.copy() if arm=='given_regime' else q
            else:
                for series in episodes:
                    idx=series[unknown[series]]
                    q[idx]=choose_from_receipts(idx,d0,payload,archive,keep_negative=.25 if arm=='negative_receipt_25pct' else 1.)
            paid=unknown & (d0<q)
            u,w,f=[np.where(paid,a,b) for a,b in zip(all1,all0)]
            target=10.*(10*u-9*e.learned-e.reference[0])
            dw=100.*(w-e.reference[1])
            expect=np.count_nonzero(known[unknown]==q[unknown])
            costs=p.cost(u,w,f,e.feasible).mean()/100
            print(case,arm,'U/W/n_queried',int(u.sum()),int(w.sum()),int(paid.sum()),
                  'W-U gates pp 95',summary_interval(dw,episodes),summary_interval(target,episodes),
                  'avg loss',round(costs,6),'frac matches given',round(expect/max(1,unknown.sum()),4),flush=True)
if __name__=='__main__':main()
