"""Independent validation of a fixed prospective guard; all algorithm inputs are past
returned signed values, their chosen-queue probabilities and current eligibility."""
from hashlib import sha256
import numpy as np
J=320;T=512;IDX=np.arange(J);WINDOWS=(12,48);REVIEW=192
def seed(x):
    return int.from_bytes(sha256(('g4-irregular-switch-independent-v1/'+x).encode()).digest()[:4],'big')
rng=np.random.default_rng(seed('world')); init=rng.integers(0,2,(J,1))
truth_rnd=rng.random((J,T,2))
success=rng.random((J,T,2))<.8;fast=rng.random((J,T,2))<.34
survive1=rng.random((J,T,2))>=.16;survive2=rng.random((J,T,2))>=.16
returned=success & survive1 & (fast | survive2)
archive=rng.random((J,T,2));acts=np.random.default_rng(seed('actions')).random((J,T))
boot=np.random.default_rng(seed('uncertainty')).integers(0,J,(6000,J))
def totals(short,chosen):
    select=np.eye(2,dtype=bool)[chosen];assert np.all(select.sum(2)==1)
    return ((~short)&(~select|returned)).sum((1,2)),(short&~select).sum((1,2))
def policies(short,observable,mode,lag):
    labels=np.full((J,T,2),-1,dtype='i1')
    history_n=np.zeros((2,J,2),dtype='i4');history_bad=np.zeros_like(history_n)
    contributions=np.zeros((J,T,4))
    sums=np.zeros((J,4));squared=np.zeros((J,4))
    choices=np.zeros((J,T),dtype='i1');focused=0
    for tick in range(T):
        stamp=tick-lag
        for old,sign in ((stamp,1),(stamp-REVIEW,-1)):
            if old>=0:
                sums+=sign*contributions[:,old,:]
                squared+=sign*contributions[:,old,:]**2
        preds=np.full((J,2),.5)
        for j,lookback in enumerate(WINDOWS):
            for old,sign in ((stamp,1),(stamp-lookback,-1)):
                if old>=0:
                    history_n[j]+=sign*(labels[:,old,:]>=0)
                    history_bad[j]+=sign*(labels[:,old,:]==1)
            n=history_n[j];m=(1+history_bad[j])/(4+n)
            trusted=np.abs(m[:,0]-m[:,1])>np.sqrt((m*(1-m)/(5+n)).sum(1))
            preds[:,j]=np.where(trusted,np.where(m[:,0]>m[:,1],.85,.15),.5)
        predictors=np.column_stack((preds,1-preds))
        if mode=='uniform': p0=np.full(J,.5)
        elif mode=='memory48': p0=preds[:,1]
        else:
            threshold=1.28 if mode=='positive' else 1.64
            lcb=sums-threshold*np.sqrt(np.maximum(squared,0.))
            if mode=='positive': lcb[:,2:]=-np.inf
            else:
                for k,time_window in enumerate(WINDOWS*2):
                    if lag>time_window/2: lcb[:,k]=-np.inf
            j=lcb.argmax(1); active=(stamp>=23)&(lcb[IDX,j]>0)
            p0=np.where(active,predictors[IDX,j],.5)
        focused+=int((p0!=.5).sum())
        choice=(acts[:,tick]>=p0).astype(int);choices[:,tick]=choice
        prob=np.where(choice==0,p0,1-p0)
        valid=observable[IDX,tick,choice]
        selected_short=short[IDX,tick,choice]
        labels[IDX[valid],tick,choice[valid]]=selected_short[valid]
        expert_choice=np.where(choice[:,None]==0,predictors,1-predictors)
        # This estimate is stored at receipt generation and used only after lag.
        # Unanswered reads have zero observable score, separate from an explicit clear.
        z=valid*(selected_short.astype(float)-.25)
        contributions[:,tick,:]=(expert_choice-.5)*(z/prob)[:,None]
    return totals(short,choices),focused/(J*T)
def interval(delta):
    v=1000*delta/T
    return np.round([v.mean(),*np.quantile(v[boot].mean(1),[.025,.975])],3).tolist()

pattern_rng=np.random.default_rng(seed('hidden changes'))
flip_draw=pattern_rng.random((J,T))
for name,span,lag in [('constant',10**6,4),('period128',128,4),('period16',16,4),
                      ('random128',128,4),('random16',16,4),('independent',2,4),
                      ('period_lag32',128,32),('random_lag32',128,32)]:
    if name.startswith('random') or name=='independent':
        # Geometric dwell lengths or (in the final control) independent fair reassignments.
        flips=flip_draw < 1/span
        high_left=((init+np.cumsum(flips,axis=1))%2)==0
    else:
        high_left=(init+np.arange(T)[None,:]//span)%2==0
    high_mask=np.stack((high_left,~high_left),axis=2)
    short=truth_rnd<np.where(high_mask,8/17,.1)
    (u0,w0),_=policies(short,returned,'uniform',lag)
    for method in ('memory48','positive','signed_guard'):
        (u,w),focused=policies(short,returned,method,lag)
        print(name,method,'u/w',int(u.sum()),int(w.sum()),'du',interval(u-u0),'dw',interval(w-w0),
              'benefit',interval(6*(u-u0)-18*(w-w0)),'fraction targeted',round(focused,3),flush=True)
