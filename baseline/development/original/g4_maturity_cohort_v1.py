"""Freeze a new test tape. The added field distinguishes an explicit returned budget from an unanswered lookup."""
import hashlib
from random import Random
import numpy as np
import g4open_policy_profile as p
from generate import check_design, CFG
from experiment import BUDGET, WAIT, TERMINALS, candidates, COST

def stable(part):
    return int.from_bytes(hashlib.sha256(('g4-visible-audit-allocation-v1/'+part).encode()).digest()[:4],'big')
def build():
    check_design()
    n=900_000
    rng=Random(stable('world'))
    o=np.empty(n,dtype=p.DTYPE)
    m=np.zeros(n,dtype=[('Bextension','?'),('Btried','?'),('raceCan','?'),('raceU','i1'),('raceW','i1'),('raceFee','i2'),('raceBext','?')])
    signed=np.full(n,-1,dtype=np.int8)
    for row in range(n):
        layout=row//(n//3)
        world=p.make_world(rng,p.LAYOUTS[layout]); o[row]=p.build_row(world,layout)
        alarm=int(o['alarm_t'][row]); s=world.initial
        if alarm>=0:
            good,delay=world.services[alarm][0]
            if good and alarm+delay<world.expires_at:
                signed[row]=1-world.bits[0]
            assert (signed[row]==0)==bool(o['verified_ok'][row])
        if s.tier!=1 or s.layout=='both_visible': continue
        fee=0; fork=None
        while True:
            a=p.act(s)
            if a in TERMINALS: break
            if fork is None and s.busy and a==WAIT and s.pending and s.budget<0 and s.approval==1 and BUDGET in candidates(s):
                fork=(s,fee)
            s=p.nxt(s,a,world);fee+=COST.get(a,0)
        m['Bextension'][row]=p.categorize(s);m['Btried'][row]=bool(s.tried&1)
        if fork is not None:
            u,w,c,be=p.run_fork(fork[0],world)
            m[row]['raceCan']=True;m[row]['raceU']=u;m[row]['raceW']=w
            m[row]['raceFee']=fork[1]+c;m[row]['raceBext']=be
    np.savez_compressed('/tmp/g4_mature_tape_v1.npz',o=o,m=m,signed=signed)
    print(n,stable('world'),stable('signal'),len(signed[signed>=0]),flush=True)
if __name__=='__main__': build()
