"""Reconstruct behavioral law and outcomes as separate checks before estimation."""
from collections import Counter, defaultdict
from .design import CANDIDATE_STAGES, fingerprint
from .audits import Allocation, index_fixed_schedule, sampling_record, sampling_summary
from .contracts import Public, legal, check_vector, check_public
from .engine import Arm
from .policy import frozen, marks, recommendations, intervene
from .analysis import audit_costs, pool_table, attributed_changes, verify_pair, intervention_groups, contrast_targets
from .storage import get, read_lines, validate


def legacy_law(row):
    """Only reconstructable old records can support an off-policy diagnostic."""
    import math
    state=row["state"]
    arm=row["policy_version"].split("/")[1]
    law=row.get("law_inputs")
    if row["engine"]=="natural":
        quota=.5
        if law is not None:
            if (type(law) is not list or len(law)!=2 or any(type(x) is not int for x in law)
                    or not 0<=law[1]<=law[0]<=min(24,state["published"])):
                raise ValueError("invalid adaptive publication window")
            if law[0]>=10:
                quota=.75 if (1+law[1])/(2+law[0])>=.25 else 1/6
        elif arm=="adaptive" and state["unack_quota"] is not None and state["published"]>=10:
            raise ValueError("insufficient historical publication evidence")
        s=Public(row.get("request",0),1,row["step"],row["decided_at"],state["age"],state["layout"],state["tier"],
                 state["busy"],True,bool(state["open"]),state["budget"],state["approval"],bool(state["pending_push"]),
                 state["tried"],bool(state["strict"]),bool(state["denial_visible"]),state["warning"],
                 tuple(state[k+"_paid"] for k in ("budget","approval")),0,8,(0,)*8,(),state["published"],0,())
        choice=frozen(s,arm,quota)
        if choice is None or state["unack_quota"]!=(choice.quota if choice.silent else None):
            raise ValueError("unreconstructable natural policy")
        law_probs=choice.probabilities(s.actions)
    else:
        p=.5
        experts=state["expert_left"]
        if arm=="memory48":
            p=experts[1]
        if arm=="signed_guard":
            if law is None:
                if state["published"] and row["decided_at"]>=27:
                    raise ValueError("insufficient historical guard scores")
            else:
                if (not isinstance(law,list) or len(law)!=9 or law[0] not in (4,32) or
                        any(type(v) not in (int,float) or not math.isfinite(v) for v in law)):
                    raise ValueError("invalid signed-guard evidence")
                lag=law[0]
                if row["decided_at"]-lag>=23:
                    best=0.
                    for j in range(4):
                        lower=law[1+j]-1.64*math.sqrt(max(0.,law[5+j]))
                        if 2*lag<=(12,48)[j%2] and lower>best:
                            p,best=experts[j],lower
        law_probs=(p,1-p)
    check_vector(row["candidates"],row["probabilities"],law_probs,row["chosen"],row["p_chosen"])


def expected_law(state,arm,model,extra_p,verified_only):
    s=Public(**state)
    acts=s.actions
    recent=state["history_window"]
    quota=.5 if len(recent)<10 else (.75 if (1+sum(recent))/(2+len(recent))>=.25 else 1/6)
    choice=frozen(s,arm.base,quota)
    if choice is None:
        raise ValueError("missing behavior history")
    tagged=marks(s,recommendations(s,arm.base,quota))
    cases=choice.cases(s.protected_draw_used)
    mass=dict.fromkeys(acts,0.)
    for base,protected,p in cases:
        if not p:
            continue
        if verified_only and base=="execute" and (s.budget!=1 or s.approval!=1):
            base="defer"
        action,_,_=intervene(s,base,arm.p,tagged,model,arm.q if arm.neighbor or arm.q<4 else 3,protected,arm.omit)
        extra=extra_p if choice.silent and not protected else 0.
        mass[action]+=p*(1-extra)
        if extra:
            mass["budget"]+=p*extra
    return tuple(mass.values())


def validate_row(row,arm,model=None,fixed_schedule=None):
    s=row["state"]
    check_public(s,row["schema"])
    acts=legal(s["age"],s["open"],s["tried"])
    if (tuple(row["candidates"])!=acts or row["id"]!=s["request"] or row["step"]!=s["step"] or
            row["t"]!=s["t"] or row["policy"]!=arm.key() or
            row["model"]!=(model.data.get("model_id") if model else None)):
        raise ValueError("decision key, model or candidate generator mismatch")
    extra=validate_audit_law(row,arm,fixed_schedule)
    expected=expected_law(s,arm,model,extra,s["verified_only"])
    check_vector(acts,row["probabilities"],expected,row["chosen"],row["p_chosen"])


def validate_audit_law(row,arm,fixed_schedule):
    s=row["state"]
    acts=legal(s["age"],s["open"],s["tried"])
    extra=0.
    inclusion=None
    audit=row["audit_context"]
    recent=s["history_window"]
    quota=.5 if len(recent)<10 else (.75 if (1+sum(recent))/(2+len(recent))>=.25 else 1/6)
    choice=frozen(Public(**s),arm.base,quota)
    if (choice is None or row["protected_p"]!=(1/6 if choice.silent and not s.get("protected_draw_used",False) else 0.) or
        row["protected"] and not row["protected_p"] or
        row["capture_probability"]!=1 or (audit is not None)!=bool(arm.audit and choice.silent) or
        any(type(row[k]) is not bool for k in ("protected","extra")) or
        (row["protected"] or row["extra"]) and row["chosen"]!="budget"):
        raise ValueError("F09 audit, action or capture contract")
    if audit is not None:
        from dataclasses import fields
        if (set(audit)!={"allocation","score"} or set(audit["allocation"])!={f.name for f in fields(Allocation)}
                or audit["allocation"]["mode"]!=arm.audit):
            raise ValueError("F11 audit prefix schema")
        if arm.audit.startswith("fixed"):
            planned=(fixed_schedule or {}).get((row["id"],row["step"],row["t"]))
            extra=planned["conditional"] if planned else 0.
            inclusion=planned["inclusion"] if planned else None
            if row["extra"]!=bool(planned and planned["selected"] and not row["protected"]):
                raise ValueError("realized audit disagrees with fixed allocation")
        else:
            extra=Allocation(**audit["allocation"]).quote(audit["score"])
    if row["schema"]=="integrated-v3" and row.get("audit_sampling")!=sampling_record(
            arm.audit,choice.silent and "budget" in acts,extra,inclusion):
        raise ValueError("audit conditional/marginal probability contract")
    if row["extra_p"]!=extra or (row["extra"] and extra<=0):
        raise ValueError("unregistered additional audit propensity")
    return extra


def audit_rows(rows,arm,model=None,fixed_schedule=None):
    report=dict(original=0,accepted=0,quarantined=[])
    prefix={}
    for row in rows:
        report["original"]+=1
        try:
            validate_row(row,arm,model,fixed_schedule)
            step,clock,events,done,issued,used=prefix.get(row["id"],(-1,-1,(),False,0,False))
            state=row["state"]
            current=tuple(state["evidence"])
            if (done or row["step"]!=step+1 or row["t"]<=clock or current[:len(events)]!=events
                    or state["tried"]!=issued or state.get("protected_draw_used",False)!=used
                    or any(e["available"]<clock for e in current[len(events):])):
                raise ValueError("F11 discontinuous decision or evidence prefix")
            issued|={"budget":1,"approval":2}.get(row["chosen"],0)
            used|=row["schema"] in ("integrated-v2","integrated-v3") and row["protected_p"]>0
            prefix[row["id"]]=(row["step"],row["t"],current,row["chosen"] in ("defer","execute"),issued,used)
        except (KeyError,TypeError,ValueError,IndexError) as exc:
            report["quarantined"].append(dict(id=row.get("id"),step=row.get("step"),reason=str(exc)))
        else:
            report["accepted"]+=1
    return report


def audit_dispatches(decisions,jobs):
    expected=Counter((d["id"],d["t"],d["chosen"],d["protected"],d["extra"]) for d in decisions
                     if d["chosen"] in ("budget","approval"))
    actual=Counter((j["id"],j["issued"],{0:"budget",1:"approval"}.get(j["kind"],"unknown"),
                    j["protected"],j["extra"]) for j in jobs)
    errors=[dict(id=k[0],t=k[1],kind=k[2],protected=k[3],extra=k[4],actions=expected[k],jobs=actual[k])
            for k in sorted(expected.keys()|actual.keys()) if expected[k]!=actual[k]]
    return dict(original_decisions=len(decisions),physical_jobs=len(jobs),paid_actions=expected.total(),quarantined=errors)


def trace_scope(key):
    return fingerprint([key[k] for k in ("split","scenario","pool","seed","world","policy")])


def audit_terminals(decisions,requests,jobs,planned,policy,scope=None):
    """Reconcile the final public action to the independently recorded business outcome."""
    paths=defaultdict(list)
    fees=Counter()
    results=defaultdict(list)
    errors=[]
    for name,group in (("decision",decisions),("request",requests),("job",jobs)):
        for r in group:
            i=r.get("id")
            if type(i) is not int:
                errors.append(dict(id=i,reason=f"{name} has missing or invalid request ID"))
                continue
            if scope is not None and r.get("trace_scope")!=scope:
                errors.append(dict(id=i,reason="pool or policy scope mismatch"))
            if name=="decision":
                paths[i].append(r)
            elif name=="request":
                results[i].append(r)
            elif type(r.get("fee")) is int and r["fee"]>=0:
                fees[i]+=r["fee"]
            else:
                errors.append(dict(id=i,reason="invalid physical charge"))
    for i in sorted(set(range(planned)) | paths.keys() | results.keys() | fees.keys()):
        try:
            path=paths[i]
            if i not in range(planned) or len(results[i])!=1:
                raise ValueError("missing, duplicate or unplanned request outcome")
            r=results[i][0]
            terminals=[d for d in path if d["chosen"] in ("execute","defer")]
            if len(terminals)!=1 or terminals[0] is not path[-1]:
                raise ValueError("missing or duplicate terminal, or row after termination")
            if any(d["policy"]!=policy or d["step"]!=step or d["t"]!=d["state"]["t"] or
                   d["state"]["request"]!=i or d["state"]["age"]!=d["t"]-r["arrival"] or
                   (step and d["t"]<=path[step-1]["t"]) for step,d in enumerate(path)):
                raise ValueError("policy, request, step or decision clock mismatch")
            d=terminals[0]
            opened=d["state"]["open"]
            action=d["chosen"]
            if type(opened) is not bool or not 0<=d["state"]["age"]<=4 or not opened and action=="execute":
                raise ValueError("invalid final slot or deadline")
            f=r["F"]
            if type(f) is not int or f not in (0,1) or r["mature"] is not True:
                raise ValueError("unavailable mature feasibility")
            u,w=int(action=="execute" and f),int(action=="execute" and not f)
            expected=dict(terminal=d["t"],action=action,expired=not opened,expired_feasible=int(not opened and f),
                          U=u,W=w,deferred=action=="defer",fee=fees[i],loss=1800*w+600*(f-u)+fees[i])
            differences={k:dict(expected=v,recorded=r[k]) for k,v in expected.items() if r[k]!=v}
            if differences:
                errors.append(dict(id=i,reason="terminal decision contradicts request outcome",fields=differences))
        except (KeyError,TypeError,ValueError) as exc:
            errors.append(dict(id=i,reason=str(exc)))
    return dict(original=planned,outcomes=len(requests),decisions=len(decisions),quarantined=errors)


def raw(pool,name,expected_pool=None):
    paired=get(pool/"paired.json")[name]
    arm=Arm(**paired["arm"])
    path=pool/arm.key()
    table=paired["table"]
    if expected_pool is not None:
        for field in ("split","scenario","pool","seed","n"):
            if table[field]!=expected_pool[field]:
                raise ValueError(f"arm {name} {field} differs from the pool receipt")
    key={k:table[k] for k in ("world","pool","scenario","split","seed","extra_fee","policy","model_id",
                              "mechanism","arrival_hash","potential_hash","trace_scope") if k in table}
    scope=key.get("trace_scope")
    if scope is not None and (key["policy"]!=arm.key() or scope!=trace_scope(key)):
        raise ValueError("unexpected pool or policy scope")
    decisions=list(read_lines(path/"decisions.jsonl"))
    data=list(read_lines(path/"requests.jsonl"))
    jobs=list(read_lines(path/"jobs.jsonl"))
    terminal=audit_terminals(decisions,data,jobs,table["n"],arm.key(),scope)
    if terminal["quarantined"]:
        raise ValueError(f"terminal reconciliation failed: {terminal}")
    if audit_dispatches(decisions,jobs)["quarantined"]:
        raise ValueError("actions disagree with physical dispatches")
    requests={r["id"]:r for r in data}
    metrics=pool_table(requests,jobs,table["n"],key)
    if metrics!=table:
        raise ValueError("stored and reconstructed pool differ")
    schedule={}
    current=[r for r in decisions if r.get("schema")=="integrated-v3"]
    if current and scope is None:
        raise ValueError("missing pool and policy binding")
    if arm.audit.startswith("fixed") and current:
        method=arm.audit.removeprefix("fixed_")
        schedule=index_fixed_schedule(method,get(pool/"fixed_list.json")[method])
    for row in current:
        validate_audit_law(row,arm,schedule)
    return requests,jobs,metrics,sampling_summary(decisions,arm.audit,schedule)


def arm_report(sim,arm,issues,key):
    return dict(decisions=audit_rows(sim.traces,arm,sim.model,sim.fixed_schedule),
                requests=audit_costs(sim.requests,issues,key["n"],key["extra_fee"]),
                dispatch=audit_dispatches(sim.traces,issues),
                terminals=audit_terminals(sim.traces,list(sim.requests.values()),issues,key["n"],arm.key(),key["trace_scope"]))


def aggregate(pool,name,reference=None):
    receipt=validate(pool.parent)
    if receipt["attempt"]!=pool.name:
        raise ValueError("select the completed, hash-verified pool attempt")
    return aggregate_checked_pool(pool,name,reference,receipt["key"])


def aggregate_checked_pool(pool,name,reference=None,expected_pool=None):
    if expected_pool is not None and expected_pool.get("stage") in CANDIDATE_STAGES:
        from .workflow import pool_key
        key=expected_pool
        if key!=pool_key(key,key["stage"],key["scenario"],key["pool"]):
            raise ValueError("candidate pool receipt disagrees with the registered allocation")
    requests,jobs,new,sampling=raw(pool,name,expected_pool)
    pairs=get(pool/"paired.json")
    reference=reference or (name+"/off" if name+"/off" in pairs else "load_router")
    previous,old_jobs,old,_=raw(pool,reference,expected_pool)
    verify_pair(new,old)
    a,b=(Arm(**pairs[k]["arm"]) for k in (name,reference))
    new_groups=intervention_groups(read_lines(pool/a.key()/"decisions.jsonl"),jobs)
    old_groups=intervention_groups(read_lines(pool/b.key()/"decisions.jsonl"),old_jobs)
    targets=contrast_targets(a,b,new_groups,old_groups)
    impact=attributed_changes(previous,requests,targets)
    return dict(impact,n=new["n"],sampling=sampling,reference=reference,loss_cents=new["loss"],neighbors=impact["others"],
                saved_worker_minutes=old["minutes"]-new["minutes"])

