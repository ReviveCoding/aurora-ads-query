"""Per-request oracle against original Python transitions; constructed worlds are identical."""
from collections import deque
from pathlib import Path
from random import Random
import subprocess
import sys
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'vendor'))
from experiment import (LAYOUTS, make_world, run, RUN, DEFER, WAIT, BUDGET, APPROVAL, TERMINALS,
                        action, candidates, advance, first_public_receipt, deadline_here, alarm_here, settle, COST)

def reference(w,draws,method,audit):
    cover,bit,rand,_=draws
    timely=cover<(.95 if w.bits[0] else .60)
    signal=(int(bit<(.05 if w.bits[0] else .90)) if timely else -1)
    s=w.initial;high=s.tier and s.busy;fees=0;side_at=100
    while True:
        step=action('learned_2' if high else 'first_receipt',s)
        strict=False;racing=not high and deadline_here(s)
        if step==RUN and s.approval<0 and s.budget==1 and s.time>=side_at:
            step=DEFER
        elif high and step==RUN and s.budget<0 and s.approval<0:
            step=DEFER
        elif high and alarm_here(s) and step==RUN:
            verify=signal==1
            if signal<0:
                i=len(audit)
                previous=[v for v in audit[:max(0,i-15)] if v is not None][-24:]
                q=.5 if len(previous)<10 else .75 if (1+sum(previous))/(2+len(previous))>=.25 else 1/6
                if method=='low':q=1/6
                if method=='high':q=.75
                verify=rand<q
                audit.append(None)
                if rand<1/6:
                    assert verify
                    after,_=advance(s,BUDGET,w)
                    if after.slot_open and after.budget>=0:audit[-1]=1-after.budget
            if verify:step=BUDGET;strict=True
        elif s.tier and step==RUN and s.approval==1 and s.budget<0 and BUDGET not in candidates(s) and signal==1:
            step=DEFER
        elif high and step==WAIT and s.approval==1 and s.budget<0 and s.pending and BUDGET in candidates(s):
            step=BUDGET;racing=True
        if step in TERMINALS:break
        if (high and step==BUDGET and w.initial.layout=='both_missing' and not w.initial.pending
                and s.budget<0 and s.approval<0 and s.tried==2 and not w.bits[1]):
            side_at=s.time+2
        after,events=advance(s,step,w)
        if racing:after=first_public_receipt(s,after,events)
        fees+=COST.get(step,0);s=after
        if strict:
            step=RUN if s.slot_open and s.budget==1 else DEFER
            break
    obs=settle(s,step,w)
    return obs['useful'],obs['wrong'],fees,obs['expired_miss']

def verify(executable,n=12000,table=None):
    r=Random(56845573)
    out=[];expected=[];audits=[[],[],[]]
    for i in range(n):
        layout=i%3; w=make_world(r,LAYOUTS[layout]);s=w.initial;draws=[r.random() for _ in range(4)]
        row=[i*6,layout,s.tier,s.busy,int(s.pending),w.expires_at,w.push_at,*w.bits]
        for minute in w.services:
            for ok,duration in minute:row.extend([int(ok),duration])
        out.append(' '.join(map(str,[*row,*draws])))
        parent=[]
        for a in ['rule','first_receipt','learned_2']:
            vals=run(a,w)[0];parent.append([vals[1],vals[2],vals[4],vals[6]])
        parent.extend(reference(w,draws,name,logs) for name,logs in zip(['low','high','adaptive'],audits))
        expected.append(parent)
    actual=subprocess.check_output([str(executable),str(table or root/'output/action_table.txt')],
                input=(str(n)+'\n'+'\n'.join(out)+'\n').encode())
    rows=np.fromstring(actual.decode(),sep=' ',dtype=int).reshape(6,n,6)
    np.testing.assert_array_equal(rows[:,:,2:],np.transpose(np.array(expected),(1,0,2)))
    return {'worlds':n,'policy_paths':6*n,'field_comparisons':24*n,'signed_sentinels':sum(v is not None for v in audits[2]),
            'fields':['useful','wrong','paid_fees','expired_feasible'],'mismatches':0}
if __name__=='__main__':
    import json
    print(json.dumps(verify(Path(sys.argv[1])),indent=2))
