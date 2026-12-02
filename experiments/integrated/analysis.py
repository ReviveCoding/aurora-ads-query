"""Matched pool estimands, finite candidate selection and preconfirmation freeze rules."""
from collections import defaultdict
from math import ceil, sqrt
from statistics import mean, stdev, NormalDist
from .contracts import loss_cents
from .design import fingerprint


def verify_pair(a,b):
    for k in ("world","seed","scenario","pool","split","n"):
        if a[k]!=b[k]:
            raise ValueError(f"broken pair: {k}")
    if not a["n"] or not a["complete"] or not b["complete"]:
        raise ValueError("incomplete original denominator")


STRESS_UNITS={"U":("percentage_points",100),"W":("percentage_points",100),
              "loss":("model_units_per_request",.01),"fee":("model_units_per_request",.01),
              "minutes":("worker_minutes_per_1000_requests",1000)}


def arrival_contrast(changed,reference):
    for k in ("potential_hash","policy","model_id","mechanism","split","seed","pool","scenario","n"):
        if changed[k]!=reference[k]:
            raise ValueError("unpaired arrival intervention: "+k)
    for r in (changed,reference):
        if not r["complete"] or r["n"]<=0 or r["world"]!=fingerprint([r["potential_hash"],r["arrival_hash"]]):
            raise ValueError("incomplete or inconsistent arrival identity")
    delta={k:changed[k]-reference[k] for k in STRESS_UNITS}
    if changed["arrival_hash"]==reference["arrival_hash"] and any(delta.values()):
        raise ValueError("identical arrival schedules disagree on paired outcomes")
    n=changed["n"]
    return dict(n=n,potential_hash=changed["potential_hash"],policy=changed["policy"],model_id=changed["model_id"],
                mechanism=changed["mechanism"],changed_schedule=changed["arrival_hash"],reference_schedule=reference["arrival_hash"],
                delta=delta,normalized={k:delta[k]*scale/n for k,(_,scale) in STRESS_UNITS.items()},
                units={k:unit for k,(unit,_) in STRESS_UNITS.items()})


def pool_table(requests,jobs,planned,key):
    if set(requests)!=set(range(planned)):
        raise ValueError("missing or duplicate original request")
    if len({j["job"] for j in jobs})!=len(jobs):
        raise ValueError("duplicate physical issue")
    waits, started_waits=[],[]
    by_id=defaultdict(list)
    for j in jobs:
        by_id[j["id"]].append(j)
        if (j["id"] not in requests or j["kind"] not in (0,1) or
                j["fee"]!=(32,48)[j["kind"]]+key.get("extra_fee",0) or
                ((j["start"] is None)==(j["canceled"] is None))):
            raise ValueError("invalid job accounting")
        if j["start"] is not None:
            if j["finish"] is None or j["finish"]<=j["start"] or j["start"]<j["issued"]:
                raise ValueError("unfinished service")
            started_waits.append(j["start"]-j["issued"])
            waits.append(started_waits[-1])
        else:
            if j["finish"] is not None or j["success"] is not None or j["protected"] or j.get("extra") or j["canceled"]<j["issued"]:
                raise ValueError("canceled job disclosed unavailable outcome")
            waits.append(j["canceled"]-j["issued"])
    for i,r in requests.items():
        check_request(r,by_id[i],key.get("extra_fee",0))
    def p95(values):
        return sorted(values)[ceil(.95*len(values))-1] if values else None
    tot={k:sum(r[k] for r in requests.values()) for k in ("U","W","F","B","A","fee","loss","deferred","expired")}
    if tot["U"]+tot["W"]+tot["deferred"]!=planned:
        raise ValueError("unclassified terminal")
    by_kind={}
    for k,name in enumerate(("budget","approval")):
        subset=[j for j in jobs if j["kind"]==k]
        by_kind[name]=dict(issued=len(subset),started=sum(j["start"] is not None for j in subset),
            canceled=sum(j["canceled"] is not None for j in subset),fee=sum(j["fee"] for j in subset),
            reasons={why:sum(j.get("reason")==why for j in subset) for why in ("resolved","terminal","deadline")})
    return dict(key,n=planned,complete=True,**tot,minutes=sum(j["finish"]-j["start"] for j in jobs if j["start"] is not None),
                submitted=len(jobs),started=len(started_waits),canceled=len(jobs)-len(started_waits),
                wait_p95=p95(waits),start_wait_p95=p95(started_waits),wait_n=len(waits),start_wait_n=len(started_waits),
                by_kind=by_kind,maturity_missing=sum(not r["mature"] for r in requests.values()))


def check_request(r,calls,extra_fee):
    kinds=[j["kind"] for j in calls]
    if (not r["mature"] or any(r[k] not in (0,1) for k in ("U","W","F","deferred")) or
        r["U"]>r["F"] or r["W"]>1-r["F"] or r["U"]+r["W"]+r["deferred"]!=1 or
        len(kinds)!=len(set(kinds)) or any(k not in (0,1) for k in kinds) or
        kinds.count(0)!=r["B"] or kinds.count(1)!=r["A"] or
        any(j["fee"]!=(32,48)[j["kind"]]+extra_fee for j in calls) or
        sum(j["fee"] for j in calls)!=r["fee"] or 1800*r["W"]+600*(r["F"]-r["U"])+r["fee"]!=r["loss"]):
        raise ValueError("F10 immature or inconsistent original outcome/physical charge")


def audit_costs(requests,jobs,planned,extra_fee=0):
    issues=defaultdict(list)
    errors=[]
    seen=set()
    for j in jobs:
        if j["id"] not in requests or j["job"] in seen:
            errors.append(dict(id=j["id"],job=j["job"],reason="orphan or duplicate physical job"))
        seen.add(j["job"])
        issues[j["id"]].append(j)
    for i in sorted(set(range(planned))|requests.keys()):
        try:
            if i not in range(planned) or i not in requests:
                raise ValueError("missing or unplanned request")
            check_request(requests[i],issues[i],extra_fee)
        except (KeyError,ValueError,TypeError) as e:
            errors.append(dict(id=i,reason=str(e)))
    return dict(original=planned,received=len(requests),quarantined=errors)


def decomposition(before,after,target):
    if set(before)!=set(after) or target not in before:
        raise ValueError("unpaired branch outcomes")
    direct=after[target]["loss"]-before[target]["loss"]
    whole=sum(after[k]["loss"]-before[k]["loss"] for k in before)
    return direct,whole-direct,whole


def gross(before,after,exclude=()):
    if set(before)!=set(after):
        raise ValueError("unpaired request keys")
    result={}
    keys=set(before)-set(exclude)
    for field in ("U","W","expired"):
        delta=[int(after[i][field])-int(before[i][field]) for i in keys]
        result[field+"_gain"]=delta.count(1)
        result[field+"_loss"]=delta.count(-1)
        if sum(delta)!=result[field+"_gain"]-result[field+"_loss"]:
            raise ValueError("gross discordance mismatch")
    return result


def endpoints(c,rule,learned,off):
    for other in (rule,learned,off):
        verify_pair(c,other)
    n=c["n"]
    return dict(condition=c["scenario"],pool=c["pool"],world=c["world"],
                wrong=100*(c["W"]-rule["W"])/n,
                useful=(100*c["U"]-10*rule["U"]-90*learned["U"])/n,
                cost=(c["loss"]-off["loss"])/(100*n),
                worker=1000*(off["minutes"]-c["minutes"])/n,
                loss=c["loss"]/(100*n),calls=(c["A"]+c["B"])/n)


def attributed_changes(previous,current,targets):
    if not targets<=current.keys():
        raise ValueError("unknown intervention target")
    all_changes=gross(previous,current)
    neighbors=gross(previous,current,targets)
    total=sum(current[i]["loss"]-previous[i]["loss"] for i in current)
    direct=sum(current[i]["loss"]-previous[i]["loss"] for i in targets)
    return dict(all=all_changes,others=neighbors,target_requests=len(targets),
                target_changes={k:v-neighbors[k] for k,v in all_changes.items()},
                total_delta_cents=total,target_delta_cents=direct,neighbor_delta_cents=total-direct)


def intervention_groups(decisions,jobs):
    out={k:set() for k in ("direct","response","omit","neighbor","cancel","deadline","extra")}
    for d in decisions:
        for key,flag in (("direct","direct_intervention"),("response","early_r"),("omit","omitted"),("neighbor","neighbor_adjusted")):
            if d.get(flag):
                out[key].add(d["id"])
    for j in jobs:
        if j["canceled"] is not None:
            out["cancel"].add(j["id"])
            if j["reason"]=="deadline":
                out["deadline"].add(j["id"])
        if j["extra"]:
            out["extra"].add(j["id"])
    return out


def contrast_targets(a,b,left,right):
    from dataclasses import replace
    if a==b:
        return set()
    if replace(a,q=b.q)==b:
        stages=("cancel","deadline","omit","neighbor")
        groups=stages[min(a.q,b.q):max(a.q,b.q)]
    else:
        only=next((group for field,group in (("cancel","cancel"),("r","response"),("omit","omit"),("neighbor","neighbor"),
                                              ("audit","extra")) if replace(a,**{field:getattr(b,field)})==b),None)
        groups=(only,) if only else ("direct","cancel","extra")
    return set().union(*(g[name] for g in (left,right) for name in groups))


def request_strata(requests,decisions):
    paths=defaultdict(list)
    for d in decisions:
        paths[d["id"]].append(d["state"])
    if paths.keys()!=requests.keys():
        raise ValueError("decision and request strata denominators differ")
    result={}
    for i,r in requests.items():
        history=paths[i]
        first,last=history[0],history[-1]
        tags=("first16" if r["arrival"]<16 else "later",f"tier{r['tier']}/busy{r['busy']}/layout{r['layout']}",
              f"initial/budget{first['budget']}/approval{first['approval']}/{first['warning']}",
              "subscription/pending" if any(s["pending"] for s in history) else "subscription/no_pending",
              "warning/ever_missing" if any(s["warning"]=="no_warning" for s in history) else "warning/none_missing",
              "paid/ever_waiting" if any("not_yet_arrived" in s["paid"] for s in history) else "paid/never_waiting",
              ("deadline/open" if last["open"] else "deadline/closed") if last["age"]==4 else "deadline/earlier")
        for tag in tags:
            g=result.setdefault(tag,dict(n=0,U=0,W=0,fee=0,loss=0,expired=0))
            g["n"]+=1
            for k in ("U","W","fee","loss","expired"):
                g[k]+=r[k]
    return result


def component_contrasts(tables,pairs):
    """Matched, per-original-request differences on the same independent pools."""
    groups=defaultdict(list)
    seen=set()
    for table in tables:
        for new,old in pairs:
            a,b=(table[k]["table"] for k in (new,old))
            verify_pair(a,b)
            key=(a["scenario"],new,old)
            if (*key,a["pool"]) in seen:
                raise ValueError("duplicate contrast pool")
            seen.add((*key,a["pool"]))
            groups[key].append({k:(a[k]-b[k])*scale/a["n"] for k,scale in
                                (("U",100),("W",100),("loss",.01),("fee",.01),("minutes",1000))})
    return [dict(condition=s,arm=a,reference=b,pools=len(rows),
                 intervals={k:interval([r[k] for r in rows]) for k in rows[0]})
            for (s,a,b),rows in groups.items()]


def interaction(y00,y10,y01,y11):
    for x in (y10,y01,y11):
        verify_pair(y00,x)
    return {k:y11[k]-y10[k]-y01[k]+y00[k] for k in ("U","W","loss","fee","minutes")}


def interval(values):
    from scipy.stats import t
    if len(values)<2:
        raise ValueError("at least two independent pools required")
    m=mean(values)
    h=float(t.ppf(.975,len(values)-1))*stdev(values)/sqrt(len(values))
    return m-h,m,m+h


def resample(values,seed):
    import numpy as np
    rng = np.random.default_rng(seed)
    means = np.empty(2000, dtype=np.float64)
    batch = max(1, min(len(means), 131072 // max(1, len(values))))
    for start in range(0, len(means), batch):
        stop = min(start + batch, len(means))
        means[start:stop] = rng.choice(values, (stop - start, len(values))).mean(axis=1)
    return np.quantile(means, [.025, .975]).tolist()


def criteria(cancel):
    gates=[(0,"wrong",-1),(1,"wrong",-1),(2,"wrong",-1),(0,"useful",1),(1,"useful",1)]
    return gates+([(0,"cost",-1),(1,"cost",-1),(1,"worker",1)] if cancel else [])


def judge(rows,cancel,confirmation):
    grouped=defaultdict(list)
    for r in rows:
        grouped[r["condition"]].append(r)
    if any(len({r["pool"] for r in rs})!=len(rs) for rs in grouped.values()):
        raise ValueError("duplicate paired pool")
    result={}
    for env,field,sign in criteria(cancel):
        lo,m,hi=interval([r[field] for r in grouped[env]])
        edge=(lo if sign==1 else hi) if confirmation else m
        good=edge*sign>0 if field=="worker" else edge*sign>=0
        bad=(hi<0 if sign==1 else lo>0)
        result[f"{env}/{field}"]=dict(lo=lo,mean=m,hi=hi,passes=good,
                                       status="passes" if good else "worse" if bad else "inconclusive",
                                       violation=max(0,-edge*sign))
    return result


def select(candidates):
    ranked=[]
    detail={}
    for name,options,rows in candidates:
        checks=judge(rows,options["q"]>=1 and options["cancel"],False)
        detail[name]=checks
        missing=sum(not r["passes"] for r in checks.values())
        worst=max(mean(r["loss"] for r in rows if r["condition"]==s) for s in (0,1))
        elements=int(options["p"]!="P0")+int(options["r"])+options["q"]
        ranked.append((missing,sum(v["violation"] for v in checks.values()),worst,
                       mean(r["calls"] for r in rows),elements,name))
    if not ranked:
        raise ValueError("no evaluated candidates")
    best=min(ranked)
    return dict(selected=best[-1] if best[0]==0 else None,closest=best[-1],criteria=detail)


def size_for(rows,cancel,dev_sd):
    from scipy.stats import t
    gates=criteria(cancel)
    z=NormalDist().inv_cdf(1-.2/len(gates))
    targets=dict(wrong=.035,useful=.05,cost=.006,worker=1.)
    details={}
    for env,field,_ in gates:
        sd=stdev(r[field] for r in rows if r["condition"]==env)
        key=f"{env}/{field}"
        if sd==0:
            sd=max(sd,dev_sd.get(key,0))
            if sd==0:
                details[key]=dict(required=None,zero_variance=True,sd=sd,sensitivity_001=None,detectable_at_cap=None)
                continue
        def needed(delta):
            low=max(2,ceil(((1.96+z)*sd/delta)**2))
            def recheck(n):
                return ceil(((float(t.ppf(.975,n-1))+z)*sd/delta)**2)
            high=max(low,recheck(low))
            while low<high:
                n=(low+high)//2
                if n>=recheck(n):
                    high=n
                else:
                    low=n+1
            return low
        required=needed(targets[field])
        details[key]=dict(required=required,sd=sd,sensitivity_001=needed(.01) if field in ("wrong","useful") else None,
                          detectable_at_cap=(float(t.ppf(.975,191))+z)*sd/sqrt(192))
    required=max((r["required"] or 193 for r in details.values()),default=79)
    return dict(pools=min(192,max(79,required)),power_limited=required>192,endpoints=details)

