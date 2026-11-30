"""A held-out conditional capacity experiment. Two concurrent eligible unresolved requests per slot;
one feasible ordinary lookup, with no artificial wait or queueing. Every arm pays once."""
import hashlib
import numpy as np
def seed(part):
    return int.from_bytes(hashlib.sha256(('g4-paired-paid-allocation-v1/'+part).encode()).digest()[:4],'big')
J=256; T=512; LOOKBACK=48; LAG=4
LOW=.10; HIGH=.1*(1-.6)/(.1*(1-.6)+.9*(1-.95))
rng=np.random.default_rng(seed('world'))
init=rng.integers(0,2,(J,1))
u_bad=rng.random((J,T,2))
service=rng.random((J,T,2))<.8
fast=rng.random((J,T,2))<.34
survive1=rng.random((J,T,2))>=.16
survive2=rng.random((J,T,2))>=.16
delivered=service & survive1 & (fast | survive2)
u_ack=rng.random((J,T,2))
actions=np.random.default_rng(seed('randomized policy')).random((J,T))
idx=np.arange(J)
def observed_router(short,valid,method,lag):
    cnt=np.zeros((J,2),'i4'); number_bad=np.zeros_like(cnt)
    signed=np.full((J,T,2),-1,dtype='i1')
    chosen=np.zeros((J,T),dtype='i1')
    for tick in range(T):
        # Keep only signed, paid receipts through the last mature slot.
        for old,sign in ((tick-lag,1),(tick-lag-LOOKBACK,-1)):
            if old>=0:
                cnt+=sign*(signed[:,old,:]>=0);number_bad+=sign*(signed[:,old,:]==1)
        mean=(number_bad+1)/(cnt+4)
        variance=mean*(1-mean)/(cnt+5)
        enough=np.abs(mean[:,0]-mean[:,1])>np.sqrt(variance.sum(axis=1))
        p0=np.where(enough,np.where(mean[:,0]>mean[:,1],.85,.15),.5) if method=='audit' else .5
        choice=(actions[:,tick]>=p0).astype('i1')
        chosen[:,tick]=choice
        have=valid[idx,tick,choice]
        signed[idx[have],tick,choice[have]]=short[idx[have],tick,choice[have]]
    return chosen
def evaluate(c,short):
    chosen=np.eye(2,dtype=bool)[c]
    assert np.all(chosen.sum(axis=2)==1)
    U=((~short) & (~chosen | delivered)).sum(axis=(1,2))
    W=(short & ~chosen).sum(axis=(1,2))
    return U,W
def ci(d):
    boot=np.random.default_rng(seed('paired whole streams')).integers(0,J,(6000,J))
    a=1000*d/T
    return np.round([a.mean(),*np.quantile(a[boot].mean(1),[.025,.975])],3).tolist()
for label,span,lag,retained,priors in [
        ('stationary',10**6,4,1.,(LOW,HIGH)),
        ('switch128',128,4,1.,(LOW,HIGH)),
        ('switch16',16,4,1.,(LOW,HIGH)),
        ('equal_risk',128,4,1.,(LOW,LOW)),
        ('longlag32',128,32,1.,(LOW,HIGH)),
        ('archive25',128,4,.25,(LOW,HIGH))]:
    high_left=((init+np.arange(T)[None,:]//span)%2)==0
    probs=np.where(np.stack((high_left,~high_left),axis=2),priors[1],priors[0])
    short=u_bad<probs
    valid=delivered & (~short | (u_ack<retained))
    def run(m):return observed_router(short,valid,m,lag)
    random=run('random'); adaptive=run('audit')
    ru,rw=evaluate(random,short);au,aw=evaluate(adaptive,short)
    ac_high=(adaptive==(~high_left).astype(int)).mean()
    print(label,'pairs',J*T,'randomU,W',ru.sum(),rw.sum(),'observedU,W',au.sum(),aw.sum(),
          'dU/1000pairs',ci(au-ru),'dW/1000pairs',ci(aw-rw),
          'savedLoss/1000pairs',ci(18*(rw-aw)+6*(au-ru)),
          'fraction allocated higher-risk queue',round(ac_high,4),flush=True)
