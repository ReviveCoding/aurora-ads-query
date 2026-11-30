"""Development counterfactuals. The caller supplies the frozen base trajectory and world."""
from collections import Counter, defaultdict
from dataclasses import replace
from .engine import Simulation, Arm, draw
from .policy import frozen
from .analysis import decomposition


def targets(traces, sample_seed, rate=.02):
    first,marked={},{}
    for row in traces:
        if row["protected"] or row["extra"] or len(row["candidates"])<2:
            continue
        key=row["id"]
        first.setdefault(key,row["step"])
        if row["s1"]:
            marked.setdefault(key,row["step"])
    return {i:(marked[i],1.) if i in marked else (step,rate) for i,step in first.items()
            if i in marked or draw(sample_seed,"unmarked",i)<rate}


def mask_choice(sim,ctx,action):
    s=ctx["s"]
    _,_,pending,old_events,old_paid=ctx["before"]
    new=s.evidence[len(old_events):]
    matching=[e for e in new if (e.source==action+"_paid" or action=="wait" and e.source=="budget_push")]
    if not matching:
        return False,None
    e=matching[0]
    surviving=[e2 for e2 in s.evidence if e2!=e]
    from .contracts import evidence_value
    value=evidence_value(surviving,s.request,s.version,e.field,s.t,True)
    paid=list(s.paid)
    if action!="wait":
        idx=("budget","approval").index(action)
        paid[idx]=old_paid[idx]
    masked=replace(s,**{e.field:value},paid=tuple(paid),evidence=tuple(surviving),
                   pending=pending if e.source=="budget_push" else s.pending)
    if (ctx["r"] and len(new)==1 or
            ctx["wake_early_only"] and e.source=="budget_push"):
        return True,"wait"
    choice=frozen(masked,sim.arm.base,sim.history.quota())
    if choice is None:
        return True,None
    return True,sim.frozen_draw(masked,choice)[0]


def label_branches(worlds,env,phase,baseline,key,streams,sample_seed):
    keys=targets(baseline.traces,sample_seed)
    sim=Simulation(worlds,env,phase,Arm(),streams=streams)
    while (ctx:=sim.next()) is not None:
        s=ctx["s"]
        if keys.get(s.request,(None,None))[0]==s.step:
            inclusion=keys[s.request][1]
            for action in s.actions:
                alt=sim.clone()
                alt.apply(ctx,forced=action)
                issued=alt.clients[s.request].waiting if action in ("budget","approval") else None
                timely=changed=False
                pending_label=True
                while (next_ctx:=alt.next()) is not None:
                    nxt=next_ctx["s"]
                    if nxt.request==s.request and pending_label:
                        seen,masked=mask_choice(alt,next_ctx,action)
                        if seen:
                            timely=True
                            changed=None if masked is None else masked!=next_ctx["base"]
                        pending_label=not seen and action in ("budget","approval")
                    alt.apply(next_ctx)
                alt.finish()
                if issued is not None:
                    job=alt.queue.jobs[issued]
                    w=worlds[s.request]
                    timely=(job["finish"] is not None and job["success"] and
                            job["finish"]<=w.arrival+4 and job["finish"]<w.arrival+w.expiry)
                req=alt.requests[s.request]
                direct,neighbor,whole=decomposition(baseline.requests,alt.requests,s.request)
                target_delta={k:req[k]-baseline.requests[s.request][k] for k in ("U","W","B","A")}
                neighbor_delta={k:sum(alt.requests[i][k]-row[k] for i,row in baseline.requests.items()
                                      if i!=s.request) for k in target_delta}
                yield dict(key,request=s.request,state=s.record(),s0=ctx["marked"][0],s1=ctx["marked"][1],
                           action=action,base=ctx["base"],inclusion=inclusion,mature=req["mature"],
                           timely=int(timely),changes_next=None if changed is None else int(changed),shortage=1-worlds[s.request].bits[0],
                           denied=1-worlds[s.request].bits[1],feasible=req["F"],U=req["U"],W=req["W"],B=req["B"],A=req["A"],
                           target_counts=target_delta,neighbor_counts=neighbor_delta,
                           direct_delta=direct/100,neighbor_delta=neighbor/100,whole_delta=whole/100)
        sim.apply(ctx)


def opportunities(traces,requests,labels):
    stages=Counter(decisions=0,marked_decisions=0,missing_recommendations=0)
    first={}
    supports=defaultdict(Counter)
    missing=Counter()
    for r in traces:
        stages["decisions"]+=1
        stages["missing_recommendations"]+=sum(v is None for v in r["recommendations"].values())
        missing.update(name for name,value in r["recommendations"].items() if value is None)
        for a,p in zip(r["candidates"],r["probabilities"],strict=True):
            entry=supports[a]
            entry["legal"]+=1
            entry["positive_probability"]+=int(p>0)
            entry["chosen"]+=int(a==r["chosen"])
            entry["marked_legal"]+=int(r["s1"])
        if r["s1"]:
            stages["marked_decisions"]+=1
            first.setdefault(r["id"],r["step"])
    stages["requests"]=len(requests)
    stages["first_marked_requests"]=len(first)
    stages["unmarked_errors"]=sum(r["W"] for i,r in requests.items() if i not in first)
    groups=defaultdict(list)
    for r in labels:
        groups[r["request"]].append(r)
    recoverable=captured=helpful=optimistic_u=optimistic_w=0.
    for i,group in groups.items():
        w=1/group[0]["inclusion"]
        base=requests[i]
        if base["W"] and any(not r["W"] for r in group):
            recoverable+=w
            captured+=w*(i in first)
        if i in first and min(r["direct_delta"] for r in group)<0:
            helpful+=w
        best=min(group,key=lambda r:(r["direct_delta"],r["action"]!=r["base"]))
        optimistic_u+=w*(best["U"]-base["U"])
        optimistic_w+=w*(best["W"]-base["W"])
    return dict(stages,first=list(first.items()),action_support=dict(supports),missing_by_control=dict(missing),
                recoverable_weighted=recoverable,
                direct_error_capture=captured/recoverable if recoverable else None,
                beneficial_fraction=helpful/len(first) if first else None,
                optimistic_direct_U=optimistic_u,optimistic_direct_W=optimistic_w)


def calibration_propensity(row):
    # Eligibility excludes the protected draw. Its probability mass belongs to
    # the same physical budget action and must be removed before conditioning.
    protected=row["protected_p"]
    p=(row["p_chosen"]-protected*(row["chosen"]=="budget"))/(1-protected)
    if not 0<p<=1:
        raise ValueError("unsupported realized calibration action")
    return p


def observed_calibration(sim,key):
    """Realized decisions only. No forced action or cloned calibration world."""
    seen=set()
    jobs={(j["id"],j["issued"],j["kind"]):j for j in sim.queue.jobs}
    for row in sim.traces:
        i=row["id"]
        if i in seen or not row["s1"] or row["protected"]:
            continue
        seen.add(i)
        s=row["state"]
        a=row["chosen"]
        w=sim.worlds[i]
        timely=None
        if a in ("budget","approval"):
            j=jobs[i,row["t"],int(a=="approval")]
            timely=int(j["finish"] is not None and j["success"] and j["finish"]<=w.arrival+4 and j["finish"]<w.arrival+w.expiry)
        elif a=="wait":
            available=w.push+sim.env.publish_delay
            suppressed=(sim.env.outage=="push_common" and (w.arrival+available+sim.phase)%120<20)
            timely=int(s["pending"] and not suppressed and available==s["age"]+1 and available<w.expiry)
        else:
            timely=0
        r=sim.requests[i]
        yield dict(key,request=i,state=s,s1=True,action=a,mature=r["mature"],followup=sim.arm.base,
                   behavior_probability=row["p_chosen"],protected_probability=row["protected_p"],
                   inclusion=calibration_propensity(row),
                   timely=timely,changes_next=None,shortage=1-w.bits[0],denied=1-w.bits[1],
                   feasible=r["F"],U=r["U"],W=r["W"],B=r["B"],A=r["A"])

