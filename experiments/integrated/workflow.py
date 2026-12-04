"""Explicit execution modes. Nothing here runs at import."""
from dataclasses import asdict, replace
import csv
import io
from pathlib import Path
from statistics import mean, stdev
import subprocess
import tempfile

from . import analysis, branches, native, storage
from .audits import audit_flow, bounds, fixed_list, index_fixed_schedule, natural_pairs, realized_allocation, sampling_summary
from .contracts import ACTIONS
from .design import (ARRIVAL_REFERENCES, CANDIDATE_STAGES, CONTROLS, ENVIRONMENTS, MATCHED, N,
                     POLICIES, STAGES, STREAMS, TIMING, fingerprint, plan, seed, stage_seed)
from .engine import Arm, Simulation
from .models import calibrate, estimate, variant, restore
from .storage import get, put, lines, read_lines, sha

BASE=Arm()
CONTROLS_BY_ARM={a:Arm(base=a) for a in CONTROLS}


def planned_tasks(stage,count=None):
    spec=STAGES[stage]
    if stage=="confirm" and (type(count) is not int or not 79<=count<=192):
        raise ValueError("invalid locked confirmation size")
    return [(s,p) for s in spec.scenarios for p in range(count if stage=="confirm" else spec.pools)]


def pool_key(identity,stage,s,p):
    split=STAGES[stage].split
    return dict(identity,split=split,scenario=s,pool=p,seed=stage_seed(stage,s,p),
                reserved_streams={k:seed(split,s,p,k) for k in STREAMS},
                n=768 if stage=="matched" else N)


def check_lineage(root,stage,receipt,seen):
    if stage in seen:
        return
    seen.add(stage)
    identity=receipt["identity"]
    if (identity["stage"]!=stage or identity.get("split")!=STAGES[stage].split or
            identity["allocation"]!=plan(stage)["allocation_sha256"] or identity["context"]!=fingerprint(receipt["context"]) or
            set(identity["deps"])!=set(STAGES[stage].deps)):
        raise ValueError("incorrect dependency identity for "+stage)
    for dep,h in identity["deps"].items():
        path=root/dep/"receipt.json"
        if sha(path)!=h:
            raise ValueError("predecessor hash changed for "+dep)
        check_lineage(root,dep,get(path),seen)


def existing_artifact(root,stage):
    receipt=storage.validate(root/stage)
    check_lineage(root,stage,receipt,set())
    locked=get(root/"freeze/artifact.json")["size"]["pools"] if stage=="confirm" else None
    planned=planned_tasks(stage,locked)
    identity=receipt["identity"]
    storage.check_retry(dict(identity=identity,planned=[list(t) for t in planned]),get(root/stage/"plan.json"))
    names=[f"pool-{s:02}-{p:03}" for s,p in planned]
    storage.check_completed(names,receipt["pools"])
    for (s,p),name in zip(planned,names):
        child=storage.validate(root/stage/name)
        storage.check_retry(pool_key(identity,stage,s,p),child["key"])
    return get(root/stage/receipt["artifact"])


def f08_result(path):
    from experiments.cancel_queue import run as original
    r=get(path/"run.json")
    if r["stage"]!="pilot" or r["status"]!="complete" or r["planned"]!=original.plan("pilot"):
        raise ValueError("F08 requires the registered 24-pool pilot receipt")
    expected={f"{x['condition']}-{x['pool']}" for x in r["planned"]}
    if set(r["completed"])!=expected or len(r["completed"])!=24:
        raise ValueError("F08 incomplete or duplicated pool")
    required={"paired.csv","pools.csv","summary.json"}|{f"{pool}/{file}.csv" for pool in expected
                 for file in ("requests","decisions","jobs","audits")}
    if set(r["results_sha256"])!=required:
        raise ValueError("incomplete F08 evidence inventory")
    for name,h in r["results_sha256"].items():
        if sha(path/name)!=h:
            raise ValueError("altered F08 evidence")
    if (r["frozen_inputs"]!=original.checked_inputs() or
        any(r["sources"].get(n)!=sha(original.HERE/n) for n in ("protocol.json","run.py","pilot.cpp","scheduler.hpp"))):
        raise ValueError("incompatible F08 release")
    with (path/"paired.csv").open() as f:
        rows=list(csv.DictReader(f))
    keys={(x["condition"],int(x["pool"]),int(x["seed"]),int(x["n"])) for x in rows}
    if keys!={(x["condition"],x["pool"],x["seed"],x["n"]) for x in r["planned"]} or len(rows)!=24:
        raise ValueError("invalid F08 pair identity")
    with (path/"pools.csv").open() as f:
        verify_f08_pairs(rows,csv.DictReader(f))
    recomputed=original.pilot_summary([{**r,**{k:float(r[k]) for k in
                      ("canceled","saved_worker_minutes","delta_loss_per_request","wrong_vs_rule_pp","completion_margin_pp")}}
                      for r in rows])
    if recomputed != get(path/"summary.json"):
        raise ValueError("F08 screen differs from paired rows")
    deviations={}
    for i,cond in enumerate(original.SPEC["conditions"][:2]):
        poolrows=[r for r in rows if r["condition"]==cond]
        deviations[f"{i}/cost"]=stdev(float(r["delta_loss_per_request"]) for r in poolrows)
        deviations[f"{i}/worker"]=stdev(1000*float(r["saved_worker_minutes"])/int(r["n"]) for r in poolrows)
    return dict(receipt=sha(path/"run.json"),screen=recomputed["development_screen_met"],development_sd=deviations)


def verify_f08_pairs(pairs,pools):
    """Independently reconstruct the screening quantities from each on/off pool."""
    def key(row):
        return (row["condition"],row["pool"],row["seed"],row["n"])
    by_arm={}
    for row in pools:
        if row["phase"]!="all":
            continue
        identity=(*key(row),row["arm"])
        if identity in by_arm:
            raise ValueError("duplicate F08 arm")
        v={k:int(row[k]) for k in ("n","useful","wrong","deferred","feasible","budget","approval","submitted",
                                   "started","finished","canceled","worker_minutes","fees_cents","loss_cents","rule_U","rule_W","learned_U")}
        if (min(v.values())<0 or v["n"]<=0 or v["useful"]+v["wrong"]+v["deferred"]!=v["n"] or
                v["submitted"]!=v["budget"]+v["approval"] or v["submitted"]!=v["started"]+v["canceled"] or
                v["finished"]!=v["started"] or v["fees_cents"]!=32*v["budget"]+48*v["approval"] or
                v["loss_cents"]!=1800*v["wrong"]+600*(v["feasible"]-v["useful"])+v["fees_cents"]):
            raise ValueError("inconsistent F08 arm totals")
        by_arm[identity]=v
    if len({key(r) for r in pairs})!=len(pairs) or set(by_arm)!={(*key(r),arm) for r in pairs for arm in ("off","on")}:
        raise ValueError("unpaired F08 arm or denominator")
    for r in pairs:
        off,on=(by_arm[(*key(r),arm)] for arm in ("off","on"))
        n=on["n"]
        if off["canceled"] or any(off[k]!=on[k] for k in ("feasible","rule_U","rule_W","learned_U")):
            raise ValueError("inconsistent F08 frozen reference")
        expected=dict(canceled=on["canceled"],saved_worker_minutes=off["worker_minutes"]-on["worker_minutes"],
                      delta_loss_per_request=(on["loss_cents"]-off["loss_cents"])/(100*n),
                      delta_fees_cents=on["fees_cents"]-off["fees_cents"],wrong_vs_rule_pp=100*(on["wrong"]-on["rule_W"])/n,
                      completion_margin_pp=(100*on["useful"]-10*on["rule_U"]-90*on["learned_U"])/n)
        if any(float(r[k])!=v for k,v in expected.items()):
            raise ValueError("F08 pair differs from its original arm totals")


def candidate_arms(stage,deps):
    if stage=="timing":
        return {style:Arm(p="P4",tuning=style) for style in TIMING}
    if stage=="tune":
        return {n:Arm(p="P4",tuning=n) for n in deps["timing"]["variants"]}
    if stage=="policy":
        return {p:Arm(p=p) for p in POLICIES}
    if stage=="queue":
        return {f"Q{q}":Arm(q=q) for q in range(5)}
    if stage=="response":
        p=Arm(**deps["policy"]["component"])
        return {"00":BASE,"10":p,"01":replace(BASE,r=True),"11":replace(p,r=True)}
    if stage=="combine":
        p=Arm(**deps["response"]["component"])
        q=deps["queue"]["component"]["q"]
        return {"00":BASE,"10":p,"01":replace(BASE,q=q),"11":replace(p,q=q)}
    if stage in ("stress","confirm"):
        source=deps["freeze"] if stage=="confirm" else deps["combine"]
        if source.get("selected") is None:
            raise ValueError("no eligible frozen candidate")
        return {"candidate":Arm(**source["component"])}
    if stage=="audit":
        return {f"{a}-{u}":replace(BASE,audit=a,update=u,base="adaptive") for u in (False,True)
                for a in ("","fixed_uniform","fixed_weighted","natural_uniform","natural_weighted")}
    return {}


def ablations(candidates):
    output={}
    for name,arm in candidates.items():
        if arm.q:
            output[name+"/off"]=replace(arm,cancel=False)
            output[name+"/previous"]=replace(arm,q=arm.q-1)
        if arm.q>=3:
            output[name+"/no_omit"]=replace(arm,omit=False)
        if arm.q==4:
            output[name+"/no_neighbor"]=replace(arm,neighbor=False)
    return output


def check_oracle(sim,oracle,arm):
    if oracle is None:
        return
    index={"rule":0,"first_receipt":1,"learned_2":2,"fixed_low":3,"adaptive":5,"load_router":6,
           "f08_off":7,"f08_on":8}[arm]
    paths={}
    for row in sim.traces:
        paths.setdefault(row["id"],[]).extend((row["t"],ACTIONS.index(row["chosen"])))
    for i,r in sim.requests.items():
        observed=[r[k] for k in ("U","W","B","A","expired_feasible","wait","late")]+paths[i]
        if observed!=oracle[index,i]:
            raise ValueError(f"Q0 frozen decision/outcome mismatch {arm}/{i} {observed} != {oracle[index,i]}")


def record_arm(out,arm,sim,key):
    mechanism={k:v for k,v in asdict(sim.env).items() if k not in ("name","arrival","rate")}
    key=dict(key,policy=arm.key(),model_id=sim.model.data["model_id"] if sim.model else None,
             mechanism=fingerprint(dict(environment=mechanism,streams=sim.streams)))
    path=out/arm.key()
    path.mkdir()
    issues=[{k:v for k,v in j.items() if not k.startswith("_")} for j in sim.queue.jobs]
    from .validation import arm_report, trace_scope
    key["trace_scope"]=trace_scope(key)
    # Bind the three tables at the simulator boundary before persisting a pool.
    for group in (sim.traces,sim.requests.values(),issues):
        for row in group:
            row.setdefault("trace_scope",key["trace_scope"])
    report=arm_report(sim,arm,issues,key)
    put(path/"validation.json",report)
    lines(path/"decisions.jsonl",sim.traces)
    lines(path/"jobs.jsonl",issues)
    lines(path/"requests.jsonl",sim.requests.values())
    lines(path/"audits.jsonl",sim.audit_rows)
    if any(r["quarantined"] for r in report.values()):
        raise ValueError("row contract failed; see retained validation.json")
    totals=analysis.pool_table(sim.requests,issues,key["n"],key)
    h=sim.history
    audit=dict(assigned=h.assigned,signed=h.signed,published=h.published,short=h.short,
               unpublished=h.assigned-h.published,risk_bounds=bounds(h.assigned,h.published,h.short),
               by_assignment=audit_flow(sim.audit_rows),
               sampling=sampling_summary(sim.traces,arm.audit,sim.fixed_schedule),
                 allocations=realized_allocation(sim.allocation,sim.fixed_schedule,sim.fixed_opportunities),
                 planned_fixed=sum(r["selected"] for r in sim.fixed_schedule.values()),
                 physical_issues=sum(j["protected"] or j["extra"] for j in issues),
                 overlap_ordinary=sum(j["ordinary"] and (j["protected"] or j["extra"]) for j in issues),
                 incremental_extra_cents=sum(j["fee"] for j in issues if j["extra"] and not j["ordinary"]),
                 extra_spend_cents=sum(j["fee"] for j in issues if j["extra"]))
    put(path/"audit.json",audit)
    put(path/"strata.json",analysis.request_strata(sim.requests,sim.traces))
    put(path/"decision_counts.json",dict(total=len(sim.traces),first_signed_advanced=sum(r["early_r"] for r in sim.traces),
        recommendations_missing=sum(v is None for r in sim.traces for v in r["recommendations"].values()),
        omitted_at_issue=sum(len(r["omitted"]) for r in sim.traces),
        audit_rate_unidentified=h.assigned==0,by_warning={state:sum(r["state"]["warning"]==state for r in sim.traces)
                            for state in ("not_checked","no_warning","clear","alert")}))
    put(path/"pool.json",totals)
    return totals


def prepare_arrival_reference(worlds,arrivals,env,phase,arm,model,audit,streams):
    stationary=replace(env,rate=ARRIVAL_REFERENCES[env.name],arrival="steady")
    return Simulation(native.with_arrivals(worlds,arrivals),stationary,phase,arm,model,audit,streams)


def run_world(out,stage,dep,split,scenario,pool,binary):
    if split!=STAGES[stage].split:
        raise ValueError("stage split differs from the registered allocation")
    registered_seed=stage_seed(stage,scenario,pool)
    env=ENVIRONMENTS[scenario]
    candidates=candidate_arms(stage,dep)
    worlds,phase,oracle=native.generate(binary,split,scenario,pool,N)
    key=dict(split=split,scenario=scenario,pool=pool,seed=registered_seed,n=N,
             extra_fee=env.extra_fee,**native.tape_keys(worlds,phase))
    world_id=key["world"]
    streams=(seed(split,scenario,pool,"audit"),seed(split,scenario,pool,"stress"))
    data=dep.get("tune",dep.get("timing",dep.get("calibrate",{})))
    model=restore(data["model"]) if "model" in data else None
    comparisons={**CONTROLS_BY_ARM,**candidates,**ablations(candidates)}
    totals={}
    paths={}
    interventions={}
    baseline=None
    fixed={}
    calibration_rows=[]
    for arm in dict.fromkeys(comparisons.values()):
        if arm.tuning and stage=="timing":
            bundle=data["families"][arm.tuning]
            arm_model=restore(variant(bundle["model"],bundle["variants"]["w0-u0-point"]))
        elif arm.tuning:
            arm_model=restore(variant(data["model"],data["variants"][arm.tuning]))
        else:
            arm_model=model
        schedule={}
        if arm.audit.startswith("fixed_"):
            method=arm.audit.removeprefix("fixed_")
            schedule=index_fixed_schedule(method,fixed[method])
        sim=Simulation(worlds,env,phase,arm,arm_model,data.get("audit"),streams,
                       schedule).finish()
        totals[arm]=record_arm(out,arm,sim,key)
        interventions[arm]=analysis.intervention_groups(sim.traces,sim.queue.jobs)
        if arm in CONTROLS_BY_ARM.values():
            check_oracle(sim,oracle,arm.base)
        if arm==BASE or arm==Arm(q=1):
            check_oracle(sim,oracle,"f08_off" if arm==BASE else "f08_on")
        paths[arm]=out/arm.key()
        if arm==BASE:
            baseline=sim
        if arm==Arm(base="adaptive"):
            if stage=="audit":
                fixed=fixed_list(sim.fixed_opportunities,data["audit"])
            if stage in ("develop","calibrate"):
                put(out/"audit_opportunities.json",dict(entries=sim.fixed_opportunities,n=N,reference=arm.base))
        if stage=="calibrate":
            calibration_rows.extend(branches.observed_calibration(sim,key))
    if stage=="develop":
        labels=list(branches.label_branches(worlds,env,phase,baseline,key,streams,seed(split,scenario,pool,"sample")))
        lines(out/"labels.jsonl",labels)
        put(out/"opportunities.json",branches.opportunities(baseline.traces,baseline.requests,labels))
    if stage=="calibrate":
        lines(out/"labels.jsonl",calibration_rows)
    if stage=="audit":
        put(out/"fixed_list.json",fixed)
    if stage=="stress":
        arm=candidates["candidate"]
        normal=ENVIRONMENTS[1 if env.rate>=10 else 0]
        reference=Simulation(worlds,normal,phase,arm,model,data.get("audit"),streams).finish()
        paired_dir=out/"stress_reference"
        paired_dir.mkdir()
        restored=record_arm(paired_dir,arm,reference,dict(key,extra_fee=normal.extra_fee))
        base=totals[arm]
        analysis.verify_pair(base,restored)
        put(out/"stress_pair.json",dict(world=world_id,condition=env.name,reference=normal.name,
            delta={k:base[k]-restored[k] for k in ("U","W","fee","minutes","loss")},
            estimand="same arrivals, reference service and evidence conditions"))
        if env.name in ARRIVAL_REFERENCES:
            rate=ARRIVAL_REFERENCES[env.name]
            schedule=native.arrival_schedule(N,rate,seed(split,scenario,pool,"arrival_reference"))
            ref=prepare_arrival_reference(worlds,schedule,env,phase,arm,model,data.get("audit"),streams).finish()
            directory=out/"arrival_reference"
            directory.mkdir()
            comparison=record_arm(directory,arm,ref,key | native.tape_keys(ref.worlds,phase))
            put(out/"arrival_pair.json",dict(analysis.arrival_contrast(base,comparison),condition=env.name,
                reference_rate=rate,reference_pattern="steady",shortage_coverage=env.shortage_coverage,
                sufficient_coverage=env.sufficient_coverage,changed_pattern=env.arrival,
                changed_rates=[5.5,10.5] if env.arrival=="alternating" else
                              [env.rate*.2,env.rate*1.8] if env.arrival=="burst" else [env.rate]))
    natural=natural_pairs(baseline.pair_times,N)
    put(out/"natural_pairs.json",natural)
    def references(name, arm):
        refarms={c:CONTROLS_BY_ARM[c] for c in CONTROLS}
        refarms.update({k.rsplit("/",1)[-1]:v for k,v in comparisons.items() if k.startswith(name+"/")})
        if stage=="audit":
            refarms["protected_only"]=replace(arm,audit="")
            if "weighted" in arm.audit:
                refarms["uniform_allocation"]=replace(arm,audit=arm.audit.replace("weighted","uniform"))
            if arm.update:
                refarms["same_allocation_update_off"]=replace(arm,update=False)
        return refarms

    references_by_name = {name: references(name, arm) for name, arm in comparisons.items()
                          if name in candidates}
    uses = {}
    for name, refs in references_by_name.items():
        for arm in (comparisons[name], *refs.values()):
            uses[arm] = uses.get(arm, 0) + 1
    cached = {}
    def requests(arm):
        uses[arm] -= 1
        if arm in cached:
            return cached.pop(arm) if not uses[arm] else cached[arm]
        rows = {r["id"]: {field: r[field] for field in ("U", "W", "expired", "loss")}
                for r in read_lines(paths[arm]/"requests.jsonl")}
        if uses[arm]:
            cached[arm] = rows
        return rows
    comparisons_out={}
    for name,arm in comparisons.items():
        off=comparisons.get(name+"/off",arm)
        endpoint=analysis.endpoints(totals[arm],totals[Arm(base="rule")],totals[Arm(base="learned_2")],totals[off])
        table={}
        if name in candidates:
            refarms = references_by_name[name]
            result=requests(arm)
            for ref,a in refarms.items():
                previous=requests(a)
                targets=analysis.contrast_targets(arm,a,interventions[arm],interventions[a])
                impact=analysis.attributed_changes(previous,result,targets)
                table[ref]=dict(impact,delta_loss=impact["total_delta_cents"]/(100*N),
                                delta_minutes=totals[arm]["minutes"]-totals[a]["minutes"])
                if stage=="audit" and ref in ("protected_only","uniform_allocation","same_allocation_update_off"):
                    targeted=interventions[arm]["extra"] | interventions[a]["extra"]
                    direct=sum(result[i]["loss"]-previous[i]["loss"] for i in targeted)/(100*N)
                    table[ref].update(extra_target_count=len(targeted),target_loss=direct,
                                      other_loss=table[ref]["delta_loss"]-direct)
        comparisons_out[name]=dict(arm=asdict(arm),endpoint=endpoint,comparators=table,table=totals[arm])
    if stage in ("combine","response"):
        interaction=analysis.interaction(*(totals[candidates[n]] for n in ("00","10","01","11")))
        put(out/"interaction.json",interaction)
    elif stage=="policy":
        put(out/"interaction.json",analysis.interaction(*(totals[candidates[n]] for n in ("P1","P2","P3","P4"))))
    put(out/"paired.json",comparisons_out)


def run_matched(out,binary,scenario,pool):
    # The released CLI adds 10000*env internally.
    absolute=seed("development",scenario,pool,"matched")
    data=subprocess.check_output([binary,str(scenario),"1","768",str(absolute-10000*scenario)],text=True)
    rows=list(csv.DictReader(io.StringIO(data)))
    check_matched_rows(rows,MATCHED[scenario],absolute,768)
    for r in rows:
        r["pool"]=pool
        bg_cost=600*(int(r["feasible_bg"])-int(r["U_bg"]))+int(r["fees_cents"])-32*int(r["pairs"])
        r["background_loss_per_1000_pairs"]=10*bg_cost/int(r["pairs"])
        r["wrong_per_1000_pairs"]=1000*int(r["W_target"])/int(r["pairs"])
        r["loss_per_1000_pairs"]=10*int(r["loss_cents"])/int(r["pairs"])
    put(out/"matched.json",rows)


def check_matched_rows(rows,scenario,absolute,pairs):
    if ([r["arm"] for r in rows]!=["uniform","memory48","signed_guard"] or
            len({tuple(r[k] for k in ("A","B","fees_cents","background","feasible_bg","feasible_target")) for r in rows})!=1 or
            any(int(r["seed"])!=absolute or r["scenario"]!=scenario or int(r["pairs"])!=pairs for r in rows)):
        raise ValueError("unpaired matched costs or identity")
    for r in rows:
        fee=32*int(r["B"])+48*int(r["A"])
        missed=int(r["feasible_bg"])-int(r["U_bg"])+int(r["feasible_target"])-int(r["U_target"])
        if fee!=int(r["fees_cents"]) or int(r["loss_cents"])!=1800*int(r["W_target"])+600*missed+fee:
            raise ValueError("inconsistent matched request costs")


def summarize(stage,deps,outputs,f08=None):
    if stage=="fit":
        rows=[r for o in outputs for r in read_lines(o/"labels.jsonl")]
        return dict(families={s:estimate(rows,s) for s in TIMING})
    if stage=="calibrate":
        labels=[r for o in outputs for r in read_lines(o/"labels.jsonl")]
        families={}
        for s in TIMING:
            model,variants=calibrate(deps["fit"]["families"][s],labels)
            families[s]=dict(model=model,variants=variants)
        op=[get(o/"audit_opportunities.json") for o in outputs]
        scores=sorted(e["score"] for g in op for e in g["entries"] if e["score"]>0)
        cap=scores[int(.95*(len(scores)-1))] if scores else 1
        budget=dict(rate=sum(len(g["entries"]) for g in op)/sum(g["n"] for g in op)/24,
                    ceiling=cap,mean_score=mean(min(v,cap) for v in scores) if scores else 1)
        return dict(families=families,audit=budget)
    if stage=="matched":
        rows=[r for o in outputs for r in get(o/"matched.json")]
        diffs=[]
        for day in MATCHED:
            for ref in ("uniform","memory48"):
                for field in ("wrong_per_1000_pairs","loss_per_1000_pairs","background_loss_per_1000_pairs","bg_gains","bg_losses"):
                    def values(arm):
                        return {r["pool"]:float(r[field]) for r in rows if r["scenario"]==day and r["arm"]==arm}
                    a,b=values("signed_guard"),values(ref)
                    if a.keys()!=b.keys():
                        raise ValueError("unpaired matched arms")
                    diffs.append(dict(condition=day,reference=ref,field=field,interval=analysis.interval([a[k]-b[k] for k in a])))
        stationary={day:all(r["interval"][2]<0 for r in diffs if r["condition"]==day and
                         r["field"] in ("wrong_per_1000_pairs","loss_per_1000_pairs")) for day in MATCHED[:2]}
        return dict(pools=len(outputs),contrasts=diffs,passes_stationary=stationary,
                    scope="conditional concurrent pairs, including naturally arriving background")
    tables=[get(o/"paired.json") for o in outputs]
    endpoints={name:[t[name]["endpoint"] for t in tables] for name in tables[0]}
    if stage=="develop":
        return dict(pools=len(outputs),natural_pairs=[get(o/"natural_pairs.json") for o in outputs],
                    variance={k:stdev(r[field] for r in endpoints["load_router"] if r["condition"]==env)
                              for env,field,_ in analysis.criteria(True) for k in [f"{env}/{field}"]})
    arms=candidate_arms(stage,deps)
    if stage=="audit":
        contrasts=[]
        for env in STAGES[stage].scenarios:
            for name in arms:
                for ref in ("protected_only","uniform_allocation","same_allocation_update_off"):
                    pairs=[t[name]["comparators"][ref] for t in tables if t[name]["endpoint"]["condition"]==env
                           and ref in t[name]["comparators"]]
                    if pairs:
                        contrasts.append(dict(condition=env,arm=name,reference=ref,pools=len(pairs),
                            intervals={k:analysis.interval([r[k] for r in pairs])
                                       for k in ("delta_loss","target_loss","other_loss")}))
        return dict(contrasts=contrasts,endpoints=endpoints,scope="secondary paired audit allocation")
    if stage in ("timing","tune"):
        # One environment-blind rule, compared on independently queued full calibration pools.
        ranking=[]
        prior=deps["calibrate" if stage=="timing" else "timing"]
        for n in arms:
            rows=endpoints[n]
            flags=analysis.judge(rows,False,False)
            ranking.append((sum(not v["passes"] for v in flags.values()),
                            max(mean(r["loss"] for r in rows if r["condition"]==e) for e in (0,1)),
                            TIMING.index(n) if stage=="timing" else not prior["variants"][n]["conservative"],n))
        name=min(ranking)[-1]
        if stage=="timing":
            return dict(prior["families"][name],audit=prior["audit"],family=name,calibration_table=ranking)
        return dict(model=variant(prior["model"],prior["variants"][name]),
                    audit=prior["audit"],family=prior["family"],chosen=name,calibration_table=ranking)
    if stage in ("policy","queue","response","combine"):
        ranking=[(n,asdict(a),endpoints[n]) for n,a in arms.items() if
                 not (stage=="queue" and a.q==1 and not f08["screen"])]
        chosen=analysis.select(ranking)
        if stage=="policy":
            pairs=[("P2","P1"),("P3","P1"),("P4","P2"),("P4","P3")]
        elif stage=="queue":
            pairs=[(f"Q{i}",f"Q{i-1}") for i in range(1,5)]+[("Q4","Q4/no_neighbor")]
        else:
            pairs=[("10","00"),("01","00"),("11","10"),("11","01")]
        return dict(chosen,**nomination(stage,arms,chosen),
                    endpoints=endpoints,f08=f08,
                    stage_contrasts=analysis.component_contrasts(tables,pairs),
                    interaction=[get(o/"interaction.json") for o in outputs if (o/"interaction.json").exists()])
    if stage=="confirm":
        arm=arms["candidate"]
        rows=endpoints["candidate"]
        checks=analysis.judge(rows,arm.q>0,True)
        sensitivity={f"{env}/{field}":analysis.resample([r[field] for r in rows if r["condition"]==env],
                         seed("confirmation",env,0,"resampling")) for env,field,_ in analysis.criteria(arm.q>0)}
        economic={}
        for env in (0,1,2):
            for control in CONTROLS:
                values=[t["candidate"]["comparators"][control]["delta_loss"] for t in tables
                        if t["candidate"]["endpoint"]["condition"]==env]
                ci=analysis.interval(values)
                economic[f"{env}/{control}"]=dict(interval=ci,upper_below_zero=ci[2]<0)
        normal_selective_u=analysis.interval([r["useful"] for r in rows if r["condition"]==2])
        return dict(criteria=checks,sensitivity=sensitivity,economic=economic,normal_selective_u=normal_selective_u,
                    adopt=all(c["passes"] for c in checks.values()),
                    population="registered synthetic environments",endpoints=endpoints)
    if stage=="stress":
        contrasts=analysis.component_contrasts(tables,[("candidate",c) for c in CONTROLS])
        changes={}
        arrivals={}
        for o,table in zip(outputs,tables,strict=True):
            pair=get(o/"stress_pair.json")
            pool=table["candidate"]["table"]
            if pair["world"]!=pool["world"]:
                raise ValueError("unpaired stress reference")
            changes.setdefault(pool["scenario"],[]).append({k:v/pool["n"] for k,v in pair["delta"].items()})
            if ENVIRONMENTS[pool["scenario"]].name in ARRIVAL_REFERENCES:
                arm=arms["candidate"]
                other=get(o/"arrival_reference"/arm.key()/"pool.json")
                contrast=analysis.arrival_contrast(pool,other)
                saved=get(o/"arrival_pair.json")
                if any(saved[k]!=v for k,v in contrast.items()):
                    raise ValueError("arrival pair differs from original arm totals")
                arrivals.setdefault(pool["scenario"],[]).append(contrast["normalized"])
        reference={s:{k:analysis.interval([r[k]*scale for r in rs]) for k,scale in
                         (("U",100),("W",100),("loss",.01),("fee",.01),("minutes",1000))}
                   for s,rs in changes.items()}
        arrival_intervals={s:{k:analysis.interval([r[k] for r in rs]) for k in analysis.STRESS_UNITS}
                           for s,rs in arrivals.items()}
        return dict(endpoints=endpoints,comparators=contrasts,same_arrival_reference=reference,
                    changed_arrival_reference=arrival_intervals,units={k:v[0] for k,v in analysis.STRESS_UNITS.items()},
                    scope="descriptive stress")
    return dict(endpoints=endpoints,scope="secondary descriptive",pools=len(outputs))


def nomination(stage,arms,chosen):
    selection=stage=="combine"
    nominee=chosen["selected"] if selection else chosen["selected"] or chosen["closest"]
    return dict(nomination="selection" if selection else "paired_candidate_exploration",nominee=nominee,
                paired_exploratory_stages=list(CANDIDATE_STAGES) if not selection else [],
                component=asdict(arms[nominee]) if nominee is not None else None)


def execute(stage,root,f08_path=None):
    spec=STAGES[stage]
    if any(p.is_symlink() for p in (root.absolute(),*root.absolute().parents)):
        raise ValueError("symlink in run destination")
    root=root.resolve()
    if not root.is_relative_to((storage.ROOT/"runs").resolve()) or root==(storage.ROOT/"runs").resolve():
        raise ValueError("choose a separate destination below runs/")
    if root.is_relative_to(storage.ROOT/"runs/queue-cancel"):
        raise ValueError("protected F08 run directory")
    context=storage.provenance()
    deps={n:existing_artifact(root,n) for n in spec.deps}
    if stage=="confirm" and deps["freeze"]["calibrated"]!=sha(root/"tune/receipt.json"):
        raise ValueError("calibrated model differs from confirmation lock")
    if stage in ("stress","confirm"):
        candidate_arms(stage,deps)
    for n in deps:
        if get(root/n/"receipt.json")["context"]!=context:
            raise ValueError(f"source or runtime differs from predecessor {n}")
    f08=None
    if stage=="queue":
        if f08_path is None:
            raise ValueError("queue requires --f08 pointing to a completed original pilot")
        f08=f08_result(f08_path)
    identity=dict(stage=stage,split=spec.split,context=fingerprint(context),allocation=plan(stage)["allocation_sha256"],
                  deps={n:sha(root/n/"receipt.json") for n in spec.deps},f08=f08)
    path=root/stage
    with storage.stage_lock(path,identity):
        receipt=path/"receipt.json"
        if receipt.exists():
            r=storage.validate(path)
            if r["identity"]!=identity:
                raise ValueError("completed stage belongs to different inputs")
            existing_artifact(root,stage)
            return r
        outputs=[]
        counts=deps["freeze"]["size"]["pools"] if stage=="confirm" else spec.pools
        tasks=planned_tasks(stage,counts)
        planned=dict(identity=identity,planned=[list(t) for t in tasks])
        storage.check_retry(planned,get(path/"plan.json") if (path/"plan.json").exists() else None)
        put(path/"plan.json",planned)
        names=[]
        if spec.split:
            with tempfile.TemporaryDirectory() as tmp:
                binary,matched=native.compile_native(Path(tmp))
                for scenario,pool in tasks:
                    name=f"pool-{scenario:02}-{pool:03}"
                    key=pool_key(identity,stage,scenario,pool)
                    def work(out):
                        if stage=="matched":
                            run_matched(out,matched,scenario,pool)
                        else:
                            run_world(out,stage,deps,spec.split,scenario,pool,binary)
                    outputs.append(storage.attempt(path/name,key,work))
                    names.append(name)
        if stage=="fit":
            r=get(root/"develop/receipt.json")
            outputs=[root/"develop"/n/get(root/"develop"/n/"receipt.json")["attempt"] for n in r["pools"]]
        if stage=="freeze":
            selected=deps["combine"]
            if selected["selected"] is None:
                raise ValueError("no candidate passed selection; no confirmation may be generated")
            a=selected["component"]
            variances=dict(deps["develop"]["variance"])
            if a["q"]>0:
                for k,v in existing_artifact(root,"queue")["f08"]["development_sd"].items():
                    variances[k]=max(v,variances.get(k,0))
            size=analysis.size_for(selected["endpoints"][selected["selected"]],a["q"]>0,variances)
            artifact=dict(selected=selected["selected"],component=a,size=size,comparators=CONTROLS,
                          criteria=analysis.criteria(a["q"]>0),dependencies=identity["deps"],source=identity["context"],
                          calibrated=sha(root/"tune/receipt.json"))
        else:
            artifact=summarize(stage,deps,outputs,f08)
        put(path/"artifact.json",artifact)
        files={n+"/receipt.json":sha(path/n/"receipt.json") for n in names}
        files.update({n:sha(path/n) for n in ("artifact.json","plan.json")})
        result=dict(status="complete",identity=identity,context=context,pools=names,planned=len(tasks),
                    completed=len(names),artifact="artifact.json",files=files)
        put(receipt,result)
        return result

