"""Only explicit public states, accounting rows, and the previously saved 25-request receipt."""
import csv
import io
import json
from contextlib import ExitStack, redirect_stdout
from dataclasses import asdict, replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from experiments import checked_ope, trace_queue
from experiments.integrated import analysis, audits, branches, contracts, design, engine, models, policy, storage
from experiments.integrated import isolation, operations, runtime, validation, workflow
from experiments.integrated.run import main

ROOT=Path(__file__).resolve().parents[1]


def public(**kw):
    s=contracts.Public(0,1,0,0,0,1,1,1,True,True,-1,1,False,0,False,False,
                       "no_warning",("not_requested","not_requested"),0,2,(0,0),(),0,0,())
    return replace(s,**kw)


def request(**kw):
    w=engine.World(0,1,0,1,5,5,(1,1),False,.9,.1,.4,.3,((True,1,.5),)*6)
    return replace(w,**kw)


def row(i,**kw):
    r=dict(id=i,U=1,W=0,F=1,B=1,A=0,fee=32,loss=32,deferred=0,expired=0,mature=True)
    return dict(r,**kw)


def pool(**kw):
    default=dict(scenario=0,world="hand",pool=0,split="hand",seed=17,n=10,complete=True,U=5,W=1,
                 A=1,B=1,fee=80,minutes=4,loss=1000)
    return dict(default,**kw)


class FixedTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(isolation.guard("test"))

    def test_runtime_check_and_pre_output_rejection(self):
        registered=dict(line.split("==") for line in (ROOT/"runtime/requirements.txt").read_text().splitlines())
        checked=runtime.check()
        self.assertEqual(checked["packages"],registered)
        self.assertEqual(checked["interpreter"],runtime.sys.executable)
        with patch.object(runtime.sys,"prefix","/hand/other-environment"):
            with self.assertRaisesRegex(RuntimeError,"unexpected Python prefix"):
                runtime.check()
        version=runtime.metadata.version
        for fault in ("missing","wrong","unimportable"):
            def read_version(name):
                if name=="scipy" and fault=="missing":
                    raise runtime.metadata.PackageNotFoundError(name)
                return "0.1" if name=="scipy" and fault=="wrong" else version(name)
            loader=runtime.import_module
            def load(name):
                if name=="scipy" and fault=="unimportable":
                    raise ImportError("hand ABI error")
                return loader(name)
            with tempfile.TemporaryDirectory() as tmp, patch.object(runtime.metadata,"version",read_version), patch.object(runtime,"import_module",load):
                dest=Path(tmp)/"runs"
                with self.assertRaisesRegex(RuntimeError,"scipy.*uv pip install"):
                    main(["run","develop","--root",str(dest)])
                self.assertFalse(dest.exists())

    def test_terminal_outcome_join_and_quarantine(self):
        arm=engine.Arm()
        sim=engine.Simulation((request(layout=0),),design.ENVIRONMENTS[0],0,arm)
        sim.apply(sim.next())
        d=sim.traces[0]
        d["trace_scope"]="hand"
        r=dict(sim.requests[0],B=0,A=0,fee=0,loss=0,trace_scope="hand")
        sim.requests[0]=r
        key=dict(n=1,extra_fee=0,trace_scope="hand")
        self.assertTrue(all(not v["quarantined"] for v in validation.arm_report(sim,arm,[],key).values()))
        deferred=dict(r,action="defer",U=0,W=0,deferred=True,loss=600)
        wrong=dict(r,F=0,U=0,W=1,loss=1800)
        def report(path,outcomes,jobs=()):
            return validation.audit_terminals(path,outcomes,jobs,1,arm.key(),"hand")
        self.assertFalse(report([dict(d,chosen="defer")],[deferred])["quarantined"])
        self.assertFalse(report([d],[wrong])["quarantined"])
        self.assertFalse(report([dict(d,chosen="defer")],[dict(deferred,fee=48,loss=648)],
                                [dict(id=0,fee=48,trace_scope="hand")])["quarantined"])
        sim.requests[0]=deferred
        broken=validation.arm_report(sim,arm,[],key)
        self.assertTrue(all(not broken[k]["quarantined"] for k in ("decisions","requests","dispatch")))
        self.assertEqual(broken["terminals"]["quarantined"][0]["fields"]["loss"],dict(expected=0,recorded=600))
        for path,rows in (([],[r]),([d,d],[r]),([d,dict(d,chosen="wait")],[r]),([d],[]),([d],[r,r]),
                          ([d],[dict(r,terminal=1)]),([d],[dict(r,expired=True)]),([d],[dict(r,trace_scope="elsewhere")]),
                          ([d],[dict(r,mature="false")]),([d],[dict(r,id=False)]),([dict(d,id=None)],[r])):
            result=report(path,rows)
            self.assertEqual(result["original"],1)
            self.assertTrue(result["quarantined"])

    def test_readonly_reaggregation_checks_terminal_before_accepting_totals(self):
        arm=engine.Arm()
        sim=engine.Simulation((request(layout=0),),design.ENVIRONMENTS[0],0,arm)
        sim.apply(sim.next())
        k=dict(world="hand",pool=0,scenario=1,seed=2,split="hand",extra_fee=0,policy=arm.key())
        k["trace_scope"]=validation.trace_scope(k)
        d=dict(sim.traces[0],trace_scope=k["trace_scope"])
        r=dict(sim.requests[0],B=0,A=0,fee=0,loss=0,trace_scope=k["trace_scope"])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            directory=p/arm.key()
            directory.mkdir()
            (directory/"jobs.jsonl").write_text("")
            (directory/"decisions.jsonl").write_text(json.dumps(d)+"\n")
            for correct in (True,False):
                result=r if correct else dict(r,action="defer",U=0,deferred=True,loss=600)
                (directory/"requests.jsonl").write_text(json.dumps(result)+"\n")
                table=analysis.pool_table({0:result},[],1,k)
                (p/"paired.json").write_text(json.dumps({"load_router":dict(arm=asdict(arm),table=table)}))
                if correct:
                    receipt_key=dict(k,n=1)
                    self.assertEqual(validation.aggregate_checked_pool(p,"load_router",expected_pool=receipt_key)["loss_cents"],0)
                    for field,value in (("n",2),("pool",1),("seed",3),("split","candidate"),("scenario",0)):
                        with self.assertRaisesRegex(ValueError,field+" differs from the pool receipt"):
                            validation.aggregate_checked_pool(p,"load_router",expected_pool=dict(receipt_key,**{field:value}))
                    # Give the CLI a hand-written receipt identity at the guarded result-store boundary.
                    receipt=dict(attempt=p.name,key=dict(receipt_key,n=2))
                    with patch.object(validation,"validate",return_value=receipt):
                        with self.assertRaisesRegex(ValueError,"n differs from the pool receipt"):
                            main(["aggregate",str(p),"load_router"])
                else:
                    with self.assertRaisesRegex(ValueError,"terminal reconciliation.*600"):
                        validation.aggregate_checked_pool(p,"load_router")

    def test_record_arm_retains_terminal_failure_before_pool_totals(self):
        arm=engine.Arm()
        sim=engine.Simulation((request(layout=0),),design.ENVIRONMENTS[0],0,arm)
        sim.apply(sim.next())
        sim.requests[0].update(action="defer",U=0,W=0,deferred=True,B=0,A=0,fee=0,loss=600)
        key=dict(split="hand",scenario=0,pool=0,seed=1,world="hand",n=1,extra_fee=0)
        # Capture the production writer's outputs in memory. The result store stays under the test guard.
        with tempfile.TemporaryDirectory() as tmp, patch.object(workflow,"put") as written, patch.object(workflow,"lines") as logged:
            with self.assertRaisesRegex(ValueError,"row contract failed"):
                workflow.record_arm(Path(tmp),arm,sim,key)
            written.assert_called_once()
            path,report=written.call_args.args
            self.assertEqual((path.name,report["terminals"]["original"]),("validation.json",1))
            self.assertEqual(report["terminals"]["quarantined"][0]["fields"]["loss"],{"expected":0,"recorded":600})
            self.assertEqual({call.args[0].name for call in logged.call_args_list},
                             {"decisions.jsonl","requests.jsonl","jobs.jsonl","audits.jsonl"})

    def test_arrival_only_paired_fifo(self):
        worlds=tuple(request(request_id=i,services=((True,2,.8),)*6) for i in (0,1))
        env=replace(design.ENVIRONMENTS[0],workers=1)
        def fixed(schedule,env=env,phase=0):
            tape=workflow.native.with_arrivals(worlds,schedule)
            identity=workflow.native.tape_keys(tape,phase)
            q=engine.Queue(env,phase,1)
            for w in tape:
                q.submit(w.request_id,0,w.arrival,w.services[0],False,False,0,True)
            for t in range(max(schedule)+2,max(schedule)+8):
                q.dispatch(t)
            wait=q.jobs[1]["start"]-q.jobs[1]["issued"]
            table=pool(**identity,n=2,policy="hand",model_id=None,mechanism="same")
            return wait,table
        early,a=fixed((0,3))
        late,b=fixed((0,0))
        self.assertEqual((early,late),(0,2))
        self.assertEqual(a["potential_hash"],b["potential_hash"])
        self.assertNotEqual(a["arrival_hash"],b["arrival_hash"])
        self.assertEqual(analysis.arrival_contrast(a,a)["normalized"]["loss"],0)
        delta=analysis.arrival_contrast(dict(b,loss=b["loss"]+32),a)
        self.assertEqual((delta["n"],delta["normalized"]["loss"]),(2,.16))
        with self.assertRaises(ValueError): analysis.verify_pair(a,b)
        with self.assertRaisesRegex(ValueError,"request ID"):
            workflow.native.tape_keys(tuple(reversed(worlds)),0)
        for bad in (dict(policy="other"),dict(mechanism="changed warning"),dict(potential_hash="other"),dict(n=3)):
            with self.assertRaises(ValueError): analysis.arrival_contrast(dict(b,**bad),a)
        self.assertEqual(design.ARRIVAL_REFERENCES,{"rate_7":5.5,"rate_8":5.5,"rate_9":5.5,"short_bursts":5.5,
                         "alternating_load_uniform":8.,"alternating_load_selective":8.})
        for env in design.ENVIRONMENTS:
            if env.name not in design.ARRIVAL_REFERENCES:
                continue
            arm=engine.Arm(p="P1",q=2)
            changed=engine.Simulation(worlds,env,7,arm,streams=(21,22))
            ref=workflow.prepare_arrival_reference(worlds,(0,3),env,7,arm,None,None,(21,22))
            self.assertIsNot(changed.queue,ref.queue)
            self.assertIs(ref.worlds[1].services,worlds[1].services)
            self.assertEqual((ref.arm,ref.phase,ref.streams),(changed.arm,changed.phase,changed.streams))
            self.assertEqual(ref.env,replace(env,arrival="steady",rate=design.ARRIVAL_REFERENCES[env.name]))

    def test_fixed_and_natural_audit_marginals(self):
        config=dict(rate=1.,mean_score=1.,ceiling=2.)
        for coin,p in ((0.,0.),(.99,1/23)):
            alloc=audits.Allocation("uniform",**config)
            alloc.offer(1,coin)
            self.assertEqual(alloc.offer(1,.5)[1:],(p,1/24))
            fixed=audits.fixed_list([dict(key=[i,0,0],score=1.,draw=coin) for i in range(25)],config)
            for v in fixed.values():
                self.assertAlmostEqual(sum(r["inclusion"] for r in v["rows"][:24]),1)
                self.assertEqual(v["incomplete"],1)
                self.assertEqual(v["spent"]+v["remaining"],2)
        arm=engine.Arm(base="fixed_low",audit="natural_uniform")
        sim=engine.Simulation((request(tier=1,lottery=.9),),design.ENVIRONMENTS[0],0,arm,audit_config=config)
        sim.apply(sim.next())
        d,=sim.traces
        s=audits.read_sampling(d)
        self.assertEqual((d["protected_p"],s["conditional"],s["inclusion"]),(1/6,1/24,None))
        self.assertIn("prior_interventions",s["reason"])
        validation.validate_row(d,arm)
        with self.assertRaises(ValueError): validation.validate_row(dict(d,audit_sampling=dict(s,inclusion=1/24)),arm)
        with self.assertRaises(ValueError): audits.population_weight(s)
        self.assertIsNone(audits.sampling_summary([d],arm.audit,{})["weighted_fixed_opportunity_count"])
        legacy=audits.read_sampling(dict(schema="integrated-v2",extra_p=1/23,conditional_inclusion=1/23))
        self.assertEqual((legacy["inclusion"],legacy["reason"]),(None,"legacy_unknown"))
        fixed_arm=replace(arm,audit="fixed_uniform")
        registered={(0,0,0):dict(selected=False,conditional=0.,inclusion=1/24)}
        sim=engine.Simulation((request(tier=1,lottery=.9),),design.ENVIRONMENTS[0],0,fixed_arm,
                              audit_config=config,fixed_schedule=registered)
        sim.apply(sim.next())
        d,=sim.traces
        validation.validate_row(d,fixed_arm,fixed_schedule=registered)
        self.assertEqual((d["extra_p"],audits.population_weight(d["audit_sampling"])),(0.,24.))
        with self.assertRaises(ValueError):
            validation.validate_row(dict(d,audit_sampling=dict(d["audit_sampling"],inclusion=0.)),fixed_arm,fixed_schedule=registered)

    def test_candidate_reservation_model_boundary_and_retries(self):
        compare={design.seed("candidate",s,p,k) for s in range(4) for p in range(16) for k in design.STREAMS}
        for split,limit in (("development",16),("calibration",12),("selection",24),("confirmation",192)):
            # Read only reservation integers, even for the confirmation split.
            other={design.seed(split,s,p,k) for s in range(len(design.ENVIRONMENTS)) for p in range(limit) for k in design.STREAMS}
            self.assertFalse(compare & other)
        for base in design.F08:
            for phase in (0,240000000):
                self.assertFalse(any(base+phase<=x<=base+phase+99999 for x in compare))
        sets=[]
        for stage in design.CANDIDATE_STAGES:
            registered=design.plan(stage)
            tasks=workflow.planned_tasks(stage)
            self.assertEqual((registered["split"],len(tasks),registered["pools"]),("candidate",64,[64,64]))
            self.assertEqual(registered["paired_exploratory_stages"],list(design.CANDIDATE_STAGES))
            sets.append({workflow.pool_key({},stage,s,p)["seed"] for s,p in tasks})
            key=workflow.pool_key({},stage,0,0)
            self.assertEqual(key["reserved_streams"],{k:design.seed("candidate",0,0,k) for k in design.STREAMS})
            storage.check_retry(key,workflow.pool_key({},stage,0,0))
            with self.assertRaises(ValueError): storage.check_retry(key,dict(key,split="development",seed=1100000000))
            for split in ("development","calibration"):
                with self.assertRaises(ValueError): design.require_model_rows([key],split)
                with self.assertRaises(ValueError): design.require_model_rows([dict(key,split=split)],split)
        self.assertTrue(sets[0]==sets[1]==sets[2])

    def test_runtime_rejects_unregistered_executable_in_valid_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            other=Path(tmp)/"python"
            other.symlink_to(runtime.sys.executable)
            with patch.object(runtime.sys,"executable",str(other)):
                with self.assertRaisesRegex(RuntimeError,"unexpected Python executable.*scripts/g4-python"):
                    main(["run","policy","--root",str(Path(tmp)/"runs")])
            self.assertFalse((Path(tmp)/"runs").exists())

    def test_identical_arrival_schedule_requires_identical_endpoints(self):
        key=workflow.native.tape_keys((request(request_id=0),),0)
        table=pool(**key,policy="hand",mechanism="hand",model_id=None)
        self.assertTrue(all(v==0 for v in analysis.arrival_contrast(table,table)["delta"].values()))
        for field in analysis.STRESS_UNITS:
            with self.assertRaisesRegex(ValueError,"identical arrival schedules"):
                analysis.arrival_contrast(dict(table,**{field:table[field]+1}),table)
        different=dict(table,arrival_hash="alternate",world=design.fingerprint([key["potential_hash"],"alternate"]))
        self.assertEqual(analysis.arrival_contrast(different,table)["delta"]["U"],0)

    def test_fixed_audit_reconciles_registered_list_and_duplicate_observations(self):
        config=dict(rate=1.,mean_score=1.,ceiling=2.)
        entries=[dict(key=[i,0,i],score=1.+i%2,draw=0.) for i in range(24)]
        with self.assertRaisesRegex(ValueError,"duplicate fixed audit opportunity"):
            audits.fixed_list(entries+entries[:1],config)
        groups=audits.fixed_list(iter(entries),config)
        key=(1,0,1)
        for method,group in groups.items():
            schedule=audits.index_fixed_schedule(method,group)
            self.assertEqual(len(schedule),24)
            self.assertEqual(schedule[key]["conditional"],0.)
            self.assertAlmostEqual(sum(r["inclusion"] for r in schedule.values()),1.)
            with self.assertRaisesRegex(ValueError,"registered inputs"):
                rows=[dict(r,inclusion=0) if i==1 else r for i,r in enumerate(group["rows"])]
                audits.index_fixed_schedule(method,dict(group,rows=rows))
            old={k:v for k,v in group.items() if k!="calibration"}
            old["rows"]=[{k:v for k,v in r.items() if k not in ("score","draw")} for r in group["rows"]]
            legacy=audits.index_fixed_schedule(method,old)
            observations=[]
            for k,r in schedule.items():
                sample=audits.sampling_record("fixed_"+method,True,r["conditional"],r["inclusion"])
                observations.append(dict(schema="integrated-v3",id=k[0],step=k[1],t=k[2],
                                         protected=False,extra=r["selected"],audit_sampling=sample))
            self.assertIsNone(audits.read_sampling(observations[1])["inclusion"])
            if method=="weighted":
                sample=audits.read_sampling(observations[1],legacy)
                self.assertEqual((sample["inclusion"],sample["reason"]),(None,"legacy_unknown"))
            with self.assertRaisesRegex(ValueError,"duplicate realized"):
                audits.sampling_summary(observations+observations[:1],"fixed_"+method,schedule)
            result=audits.sampling_summary(observations,"fixed_"+method,legacy)
            if method=="uniform":
                self.assertEqual(result["weighted_fixed_opportunity_count"],24)
            else:
                self.assertIsNone(result["weighted_fixed_opportunity_count"])
                self.assertEqual(result["inclusion_reasons"]["legacy_unknown"],24)

    def test_candidate_pool_keys_reject_unregistered_tasks_and_old_receipts(self):
        for name in design.CANDIDATE_STAGES:
            key=workflow.pool_key(dict(stage=name),name,3,15)
            for scenario,pool_number in ((3,16),(4,0),(3,-1)):
                with self.assertRaisesRegex(ValueError,"unregistered"):
                    workflow.pool_key({},name,scenario,pool_number)
            old=dict(key,split="development",seed=design.seed("development",3,15))
            for wrong in (old,dict(key,reserved_streams=dict(key["reserved_streams"],audit=0))):
                with self.assertRaisesRegex(ValueError,"registered allocation"):
                    validation.aggregate_checked_pool(Path("/unused"),"P0",expected_pool=wrong)

    def test_public_prefix_and_nested_clocks(self):
        e=contracts.Evidence("budget_push","budget",1,0,1,0,1,0)
        for change in (dict(request=4),dict(version=2),dict(available=2),dict(valid=False),
                       dict(effective_until=1),dict(effective_from=2),dict(source="approval_paid")):
            self.assertFalse(contracts.accepted(replace(e,**change),0,1,1,True))
        self.assertFalse(contracts.accepted(e,0,1,1,False))
        self.assertTrue(contracts.accepted(e,0,1,4,True))
        self.assertEqual(contracts.evidence_value([e,replace(e,value=0)],0,1,"budget",1,True),-1)
        s=public(evidence=(e,),t=1,age=1,budget=1,approval=-1)
        contracts.check_public(s.record())
        for bad in (dict(available=2),dict(eventual_budget=1),dict(request=3)):
            rec=s.record()
            rec["evidence"]=[dict(rec["evidence"][0],**bad)]
            with self.assertRaises(ValueError): contracts.check_public(rec)
        self.assertEqual(len(set(contracts.WARNINGS)),4)
        self.assertEqual(len(set(contracts.PAID_STATES)),6)

    def test_f09_full_vector_and_f10_loss(self):
        acts=("execute","defer","budget")
        with self.assertRaises(ValueError):
            contracts.check_vector(acts,(.5,.4,.1),(.5,.2,.3),"execute",.5)
        cfg=dict(query_cost_cents={"budget":32,"approval":48},wrong_execution_cents=1800,missed_value_cents=600)
        o=dict(terminal_action="defer",useful=0,wrong=0,unnecessary_defer=1,expired_miss=0,
               n_query=1,waits=0,task_loss_cents=600,query_cost_cents=32,loss_cents=632)
        ep=dict(steps=[dict(chosen=a) for a in ("budget","defer")],outcome=o)
        checked_ope.verify_accounting(ep,cfg)
        for updates in (dict(query_cost_cents=64,loss_cents=664),dict(loss_cents=633)):
            with self.assertRaisesRegex(ValueError,"F10"):
                checked_ope.verify_accounting(dict(ep,outcome=dict(o,**updates)),cfg)

    def test_only_public_inputs_and_no_duplicate_execution(self):
        arm=engine.Arm()
        logs=[]
        for future in (request(),request(bits=(0,1),expiry=2,services=((False,2,.99),)*6)):
            sim=engine.Simulation((future,),design.ENVIRONMENTS[0],0,arm)
            ctx=sim.next()
            sim.apply(ctx)
            self.assertEqual(len(sim.traces),1)
            validation.validate_row(sim.traces[0],arm)
            logs.append(sim.traces[0])
        self.assertEqual(logs[0],logs[1])
        dirty=dict(logs[0],state=dict(logs[0]["state"],future_job=3))
        rpt=validation.audit_rows([dirty,logs[1]],arm)
        self.assertEqual((rpt["original"],rpt["accepted"],len(rpt["quarantined"])),(2,1,1))

    def test_s0_subset_and_fixed_policy(self):
        s=public()
        rec=policy.recommendations(s,"load_router",.5)
        self.assertEqual(policy.marks(s,rec),(True,True))
        self.assertEqual(policy.intervene(s,"execute","P1",(True,True),None,0,False)[:2],("budget",True))
        self.assertEqual(policy.intervene(replace(s,pending=True),"execute","P2",(True,True),None,0,False)[0],"wait")
        self.assertEqual(policy.marks(replace(s,low=False),rec),(False,False))
        restricted=replace(s,warning="not_checked",pending=True,age=2)
        self.assertTrue(policy.marks(restricted,policy.recommendations(restricted,"load_router",.5))[1])
        self.assertIsNone(policy.recommendations(s,"rule",.5)["adaptive"] if policy.needs_warning(s,"adaptive") else None)
        self.assertEqual(policy.intervene(s,"execute","P2",(True,True),None,3,True)[0],"budget")

    def test_r_new_signature_and_empty_opportunities(self):
        self.assertFalse(policy.redecide(True,True,True,True,True))
        self.assertFalse(policy.redecide(False,True,True,False,True))
        self.assertTrue(policy.redecide(False,True,True,True,True))
        self.assertFalse(policy.redecide(False,True,False,True,True))
        q=branches.opportunities([dict(id=0,step=0,s1=False,recommendations={"adaptive":None},
                                     candidates=["execute","defer"],probabilities=[1,0],chosen="execute")],{0:row(0,W=1)},[])
        self.assertEqual((q["first_marked_requests"],q["unmarked_errors"],q["missing_recommendations"]),(0,1,1))
        self.assertEqual(q["action_support"]["defer"]["positive_probability"],0)

    def test_worker_start_cancel_deadline_and_fees(self):
        env=design.E("hand",workers=1)
        q=engine.Queue(env,0,5)
        q.submit(0,0,0,(True,2,.1),False,False,0,True)
        i=q.submit(1,0,0,(True,1,.1),False,False,0,True)
        j=q.submit(2,1,0,(True,1,.1),True,False,0,True)
        self.assertFalse(q.cancel(q.jobs[j],1,"resolved"))
        self.assertTrue(q.cancel(q.jobs[i],1,"terminal"))
        self.assertFalse(q.cancel(q.jobs[i],1,"terminal"))
        q.dispatch(2)
        self.assertFalse(q.cancel(q.jobs[j],2,"terminal"))
        self.assertEqual((q.jobs[i]["fee"],q.jobs[j]["start"],q.jobs[j]["fee"]),(32,2,48))
        s=public(age=2,t=2,min_remaining=(1,1))
        self.assertEqual(policy.lower_finish(s,"budget"),4)
        self.assertEqual(policy.intervene(s,"budget","P0",(False,False),None,3,False)[0],"budget")
        # Hand a public higher lower bound to exercise the otherwise rare pre-issue proof.
        s=replace(s,min_remaining=(2,2))
        a,_,blocked=policy.intervene(s,"budget","P0",(False,False),None,3,False)
        self.assertNotIn(a,blocked)
        self.assertEqual(blocked,("budget",))
        self.assertEqual(policy.intervene(s,"budget","P0",(False,False),None,3,True)[0],"budget")

    def test_q2_equal_vs_strict_and_actual_incident(self):
        q=engine.Queue(design.E("hand",workers=1,outage="common"),117,3)
        q.submit(0,0,0,(True,5,1.),False,False,0,True)
        i=q.submit(1,1,0,(True,2,1.),False,False,0,True)
        q.dispatch(2)
        q.deadline(2,(request(),request()))
        self.assertIsNone(q.jobs[i]["canceled"])
        q.dispatch(3)
        q.deadline(3,(request(),request()))
        self.assertEqual(q.jobs[i]["reason"],"deadline")
        q=engine.Queue(design.E("hand",workers=1,outage="common"),117,3)
        j=q.submit(2,0,4,(True,1,.9),False,False,0,True)
        self.assertEqual((q.jobs[j]["finish"],q.jobs[j]["success"]),(7,False))

    def test_first_signed_receipt_at_deadline_and_closure(self):
        for expiry,accepted_at_four in ((5,True),(4,False)):
            w=request(expiry=expiry)
            sim=engine.Simulation((w,),design.ENVIRONMENTS[0],0,engine.Arm())
            c=engine.Client(waiting=0,ids=[0,-1],tried=1)
            sim.clients[0]=c
            sim.queue.submit(0,0,0,(True,4,.1),False,False,0,True)
            sim.clock=4
            sim.queue.dispatch(4)
            ctx=sim.context(0)
            self.assertEqual(ctx["s"].budget==1,accepted_at_four)
            self.assertNotIn("budget",ctx["s"].actions)
            self.assertEqual(ctx["s"].open,accepted_at_four)

    def test_models_from_hand_coefficients_and_risk(self):
        s=public()
        m=dict(mean=[0]*15,scale=[1]*15,coef=[0]*15,intercept=0)
        self.assertEqual(models.head_score(m,s,"budget","direct","timely"),.5)
        p,_=models.fifo_probability(s,"budget")
        self.assertAlmostEqual(models.head_score(m,s,"budget","residual","timely"),p)
        self.assertEqual(models.head_score(m,replace(s,open=False),"budget","residual","timely"),0)
        self.assertEqual(audits.bounds(0,0,0),(None,None))
        self.assertEqual(audits.bounds(4,2,1),(.25,.75))
        data=dict(support={},heads={},weights=[0,0],lower={},conservative=True,model_id="hand")
        model=models.ScoreModel(data)
        for p_arm in ("P3","P4"):
            self.assertEqual(policy.intervene(s,"execute",p_arm,(True,True),model,0,False)[0],"execute")
        self.assertEqual(model.data["model_id"],"hand")
        self.assertEqual(models.recalibrated(1,-3,True),1)
        self.assertEqual(models.recalibrated(0,3,True),0)
        frozen=models.variant(dict(data,heads={"budget":{"timely":{"style":"residual","head":m}}}),
                              dict(weights=[6,3],lower={},conservative=True))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"hand.json"
            path.write_text(json.dumps(frozen))
            loaded=models.restore(json.loads(path.read_text()))
            self.assertAlmostEqual(loaded.value(s,"budget","timely"),p)
            self.assertEqual(loaded.data["model_id"],frozen["model_id"])
            with self.assertRaises(ValueError): models.restore(dict(frozen,weights=[0,0]))

    def test_audit_allocation_and_physical_issue(self):
        config=dict(rate=1/24,mean_score=1.,ceiling=2.)
        fixed=audits.fixed_list([dict(key=i,score=1,draw=.999) for i in range(25)],config)
        for b in fixed.values():
            self.assertEqual((b["spent"],b["remaining"],b["incomplete"]),(1,1,1))
        first=audits.fixed_list([dict(key=i,score=1,draw=0) for i in range(24)],config)["uniform"]["rows"]
        self.assertEqual(first[1]["conditional"],0)
        for record in first:
            self.assertAlmostEqual(record["inclusion"],1/24)
        b=audits.Allocation("natural_weighted",**config)
        self.assertEqual(b.offer(2,0)[1],0)
        b.arrivals=24
        self.assertTrue(b.offer(2,0)[0])
        self.assertEqual(b.balance()["remaining"],0)
        h=audits.History()
        h.assigned=1
        h.pending=[(0,2,1)]
        h.opportunities=16
        h.advance(1)
        self.assertEqual(h.published,0)
        h.advance(2,False)
        self.assertEqual((h.published,len(h.window)),(1,0))
        sim=engine.Simulation((request(),),design.ENVIRONMENTS[0],0,engine.Arm())
        ctx=sim.next()
        ctx.update(extra=True,base="budget")
        # Use an explicit protected lookup, all attributions point to the same job.
        ctx["sentinel"]=True
        sim.apply(ctx,forced="budget")
        self.assertEqual((len(sim.queue.jobs),sim.queue.jobs[0]["fee"]),(1,32))
        self.assertIsNone(audits.natural_pairs([],0)["pairs_per_arrival"])

    def test_original_fixture_saved_evidence(self):
        directory=isolation.FIXED
        receipt=json.loads((directory/"run.json").read_text())
        for name,h in receipt["results_sha256"].items():
            self.assertEqual(storage.sha(directory/name),h)
        with (directory/"pools.csv").open() as f:
            both=[r for r in csv.DictReader(f) if r["phase"]=="all"]
        self.assertEqual([(r["n"],r["useful"],r["worker_minutes"],r["fees_cents"]) for r in both],
                         [("25","24","41","800"),("25","25","40","800")])
        with (directory/"fixture-0/jobs.csv").open() as f:
            target=[r for r in csv.DictReader(f) if r["id"]=="16"]
        self.assertEqual([(r["issued"],r["start"],r["canceled"]) for r in target],[("2","4","-1"),("2","-1","3")])
        # Evaluate saved public snapshots one at a time. No simulator or generator is invoked.
        with (directory/"fixture-0/decisions.csv").open() as f:
            for d in csv.DictReader(f):
                s=public(t=int(d["t"]),age=int(d["age"]),step=int(d["step"]),tier=0,
                         strict=bool(int(d["strict"])),budget=int(d["budget"]),approval=int(d["approval"]),
                         open=bool(int(d["open"])),pending=bool(int(d["pending"])),tried=int(d["tried"]))
                choice=policy.frozen(s,"first_receipt")
                self.assertEqual(contracts.ACTIONS.index(choice.move),int(d["action"]))
                self.assertEqual(list(s.actions),d["candidates"].split("|"))
                self.assertEqual([round(12*x) for x in choice.probabilities(s.actions)],
                                 list(map(int,d["probabilities_twelfths"].split("|"))))

    def test_pair_identity_loss_and_interaction(self):
        a=pool()
        with self.assertRaises(ValueError): analysis.verify_pair(a,dict(a,seed=99))
        with self.assertRaises(ValueError): analysis.verify_pair(a,dict(a,complete=False))
        endpoints=analysis.endpoints(a,a,a,a)
        self.assertEqual((endpoints["wrong"],endpoints["useful"],endpoints["worker"]),(0,0,0))
        self.assertEqual(analysis.interaction(a,dict(a,U=6),dict(a,U=7),dict(a,U=7))["U"],-1)
        before={0:row(0),1:row(1,U=0,loss=632),2:row(2)}
        after={0:row(0,loss=80),1:row(1),2:row(2,U=0,loss=632)}
        self.assertEqual(analysis.decomposition(before,after,0),(48,0,48))
        self.assertEqual((analysis.gross(before,after)["U_gain"],analysis.gross(before,after)["U_loss"]),(1,1))
        self.assertEqual(contracts.loss_cents(0,0,1,1,0),632)

    def test_gate_equality_power_cap_and_ties(self):
        rows=[dict(condition=e,pool=i,wrong=0.,useful=0.,worker=1.,cost=0.,loss=.5,calls=.3)
              for e in range(3) for i in range(3)]
        self.assertTrue(all(r["passes"] for r in analysis.judge(rows,True,True).values()))
        for r in rows: r["worker"]=0.
        self.assertFalse(analysis.judge(rows,True,True)["1/worker"]["passes"])
        rows[0]["wrong"]=100
        s=analysis.size_for(rows,False,{})
        self.assertEqual((s["pools"],s["power_limited"]),(192,True))
        opts=asdict(engine.Arm())
        picked=analysis.select([("a",opts,rows)])
        self.assertIsNone(picked["selected"])
        rows[0]["wrong"]=0.
        self.assertEqual(analysis.select([("b",dict(opts,p="P1"),rows),("a",opts,rows)])["selected"],"a")

    def test_zero_operational_denominator(self):
        empty=ROOT/"references/G4_Shared_Queue_Confirmation/ledger/empty_inputs"
        result=operations.reconcile(empty,"2026-11-26T00:00:00+00:00",
                                    {"budget":{"budget_ledger"},"approval":{"approval_ledger"}})
        self.assertEqual(result["counts"]["decisions"],0)
        self.assertIsNone(result["counts"]["linkage_rate"])

    def test_operational_scope_cutoff_and_physical_billing(self):
        ledger=operations.ledger
        t="2026-11-26T12:00:00Z"
        later="2026-11-26T12:01:00Z"
        scope=dict(request_id="hand",tenant="tenant",campaign="c",operation="change",version="1")
        d=dict(scope,decided_at=t,busy="0",eligible="1",paid_budget_requested="1",decision_origin="workflow",
               capture_probability="1",budget_warning_checked_at="")
        labels=[dict(scope,kind="budget",value="0",effective_from=t,effective_until="",published_at=later,
                     verification="verified",origin="b",record_id="1")]
        j=dict(scope,job_id="physical1",kind="budget",issued_at=t,started_at=t,finished_at=later,
               canceled_at="",charged_cents="32")
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            before="2026-11-26T11:59:00Z"
            for file,cols,rows in (("decisions",(*ledger.DECISIONS,"budget_warning_checked_at"),[d,dict(d,decided_at=before)]),
                    ("independent_ledger",ledger.LEDGER,labels),("receipts",ledger.RECEIPTS,[]),
                    ("jobs",operations.JOB_FIELDS,[j,j.copy()])):
                ledger.write(p/(file+".csv"),cols,rows)
            out=operations.reconcile(p,t,{"budget":{"b"},"approval":{"a"}})
        r=out["rows"][0]
        self.assertEqual((out["counts"]["decisions"],out["counts"]["original_requests"],out["counts"]["physical_jobs"]),(2,1,1))
        self.assertEqual((r["actual_charged_cents"],r["issued_jobs_at_decision"],r["budget_link"],
                          r["budget_warning_asof"],r["approval_warning_asof"]),(32,0,"immature","not_checked","inspection_unknown"))
        self.assertIsNone(r["jobs"][0]["finished_at"])

    def test_r_only_other_valid_paid_receipt(self):
        for enabled in (False,True):
            w=request(bits=(0,1))
            sim=engine.Simulation((w,),design.ENVIRONMENTS[0],0,engine.Arm(r=enabled))
            sim.queue.submit(0,0,0,(True,2,.5),False,False,0,True)
            sim.queue.submit(0,1,1,(True,2,.5),False,False,0,True)
            sim.clients[0]=engine.Client(waiting=1,ids=[0,1],tried=3,step=2,
                                         paid=["not_yet_arrived","not_yet_arrived"])
            sim.clock=2
            sim.queue.dispatch(2)
            ctx=sim.context(0)
            if enabled:
                self.assertEqual((ctx["r"],ctx["s"].budget,ctx["base"]),(True,0,"defer"))
            else:
                self.assertIsNone(ctx)

    def test_charge_quarantine_retains_planned_ids(self):
        j=dict(job=0,id=0,kind=0,fee=32)
        r=analysis.audit_costs({0:row(0),1:row(1,loss=96)},[j,dict(j,job=1,id=1)],3)
        self.assertEqual((r["original"],r["received"],[v["id"] for v in r["quarantined"]]),(3,2,[1,2]))

    def test_retry_and_pool_accounting_without_store(self):
        key=dict(world="worldA",pool=0,scenario=1,split="development",seed=11)
        storage.check_retry(key,key)
        with self.assertRaises(ValueError): storage.check_retry(key,dict(key,seed=12))
        for invalid in (["a"],["a","b","b"]):
            with self.assertRaises(ValueError): storage.check_completed(["a","b"],invalid)
        storage.check_completed(["a","b"],["b","a"])
        j=dict(id=0,job=0,kind=0,fee=32,issued=0,start=1,finish=2,canceled=None,success=True,protected=False)
        table=analysis.pool_table({0:row(0)},[j],1,key)
        self.assertEqual((table["start_wait_p95"],table["loss"],table["minutes"]),(1,32,1))
        with self.assertRaises(ValueError): analysis.pool_table({0:row(0)},[j,j],1,key)
        with self.assertRaises(ValueError): analysis.pool_table({0:row(0,fee=64,loss=64)},[dict(j,fee=64)],1,key)
        with self.assertRaises(ValueError): analysis.pool_table({0:row(0)},[j],2,key)

    def test_f11_shared_nested_before_callback(self):
        s=dict(open=0,age=2,layout=1,tier=0,busy=1,budget=-1,approval=1,pending_push=0,
               tried=1,strict=0,denial_visible=0,budget_paid="not_yet_arrived",approval_paid="not_requested",
               warning="not_checked",published=0,unack_quota=None)
        d=dict(state=s,step=1,state_version=1,decided_at=4,engine="natural",candidate_generator="natural-v1",
               policy_version="shared-v1/rule",candidates=["defer"],chosen="defer",probabilities=[1.],p_chosen=1.)
        self.assertEqual(list(trace_queue.prefix_weights([d],lambda public:"defer")),[1.])
        d["state"]=dict(s,hidden_receipt={"value":1})
        with self.assertRaisesRegex(ValueError,"F11"):
            list(trace_queue.prefix_weights([d],lambda _:self.fail("callback saw the forbidden field")))

    def test_f09_nonchosen_candidate_from_registered_policy(self):
        # Three positive candidate masses, with the selected propensity held fixed.
        s=public()
        probs=(.5,.3,.1,.05,.05)
        with self.assertRaises(ValueError): contracts.check_vector(s.actions,(.5,.1,.3,.05,.05),probs,"execute",.5)
        sim=engine.Simulation((request(tier=1,lottery=.9),),design.ENVIRONMENTS[0],0,engine.Arm())
        ctx=sim.next()
        sim.apply(ctx)
        d,=sim.traces
        self.assertEqual((d["chosen"],len(d["recommendations"])),("execute",6))
        altered=list(d["probabilities"])
        i,j=(d["candidates"].index(k) for k in ("budget","defer"))
        altered[i],altered[j]=altered[j],altered[i]
        report=validation.audit_rows([d,dict(d,probabilities=altered)],engine.Arm())
        self.assertEqual(report["accepted"],1)
        self.assertIn("F09",report["quarantined"][0]["reason"])

    def test_pool_folds_streams_and_independent_workers(self):
        for split in design.BASE:
            self.assertEqual(len({design.seed(split,1,3,k) for k in design.STREAMS}),len(design.STREAMS))
        ids={fold:{p for p in range(16) if p%design.FOLDS==fold} for fold in range(4)}
        self.assertFalse(ids[0]&ids[1])
        tape=(request(),)
        a,b=(engine.Simulation(tape,design.ENVIRONMENTS[0],0,engine.Arm()) for _ in (0,1))
        self.assertIs(a.worlds,b.worlds)
        a.queue.submit(0,0,0,(True,1,.4),False,False,0,True)
        self.assertFalse(b.queue.jobs)
        self.assertEqual(policy.earliest_duration((1,1),2),3)

    def test_registered_components_and_freeze_dependencies(self):
        learned=asdict(engine.Arm(p="P4"))
        p=workflow.candidate_arms("response",{"policy":{"component":learned}})
        self.assertEqual([(a.p,a.r,a.q) for a in p.values()],
                         [("P0",False,0),("P4",False,0),("P0",True,0),("P4",True,0)])
        combined=workflow.candidate_arms("combine",{"response":{"component":learned},"queue":{"component":{"q":4}}})
        support=workflow.ablations(combined)
        self.assertFalse(support["11/off"].cancel)
        self.assertFalse(support["11/no_omit"].omit)
        self.assertFalse(support["11/no_neighbor"].neighbor)
        self.assertEqual(support["11/previous"].q,3)
        self.assertIn("freeze",design.plan("confirm")["dependencies"])
        self.assertTrue(design.plan("queue")["external"])
        with self.assertRaises(ValueError):
            workflow.candidate_arms("confirm",{"freeze":{"selected":None}})

    def test_evidence_mask_preserves_other_receipts_and_wake(self):
        w=request()
        sim=engine.Simulation((w,),design.ENVIRONMENTS[0],0,engine.Arm(base="rule"))
        a=contracts.Evidence("cached","approval",1,0,1,0,0,0)
        b=contracts.Evidence("budget_paid","budget",1,0,1,0,1,1)
        s=public(evidence=(a,b),budget=1,approval=1,age=1,t=1,tried=1,paid=("clear","not_requested"))
        ctx=dict(s=s,before=(-1,1,False,(a,),("not_yet_arrived","not_requested")),r=False,wake_early_only=False)
        seen,action=branches.mask_choice(sim,ctx,"budget")
        masked=replace(s,budget=-1,evidence=(a,),paid=("no_usable_response","not_requested"))
        self.assertEqual((seen,action),(True,policy.frozen(masked,"rule").move))
        self.assertEqual(branches.mask_choice(sim,ctx,"approval"),(False,None))
        self.assertEqual(branches.mask_choice(sim,dict(ctx,r=True),"budget"),(True,"wait"))

    def test_q4_signed_neighbor_cost_once(self):
        s=public()
        class Values(models.ScoreModel):
            def value(self,s,a,k):
                return dict(U=.5 if a=="budget" else .4,W=0,B=int(a=="budget"),A=0)[k]
        base="execute"
        costs={policy_action:[4,50,(.7 if policy_action=="budget" else 0)] for policy_action in ("execute","budget")}
        data=dict(support={models.cell(s,a):v for a,v in costs.items()},weights=(0,0),conservative=False,lower={})
        m=Values(data)
        self.assertAlmostEqual(m.gains(s,costs,base)["budget"],.28)
        self.assertAlmostEqual(m.gains(s,costs,base,True)["budget"],-.42)
        self.assertEqual(m.with_neighbors(s,costs,base,"budget"),"budget")
        pair=models.cell(s,"budget")+"/execute"
        data["neighbor_pairs"]={pair:dict(mean=.7,lower=.2)}
        self.assertEqual(m.with_neighbors(s,costs,base,"budget"),"budget")
        data["neighbor_pairs"][pair]["lower"]=.6
        self.assertEqual(m.with_neighbors(s,costs,base,"budget"),"execute")
        self.assertEqual(policy.intervene(s,"execute","P1",(True,True),m,4,False)[:2],("execute",False))
        self.assertEqual(policy.intervene(s,"execute","P1",(True,True),m,3,False)[:2],("budget",True))
        self.assertEqual(models.paired_neighbor_costs({(1,0):[
            dict(action=a,state=s.record(),world="hand",neighbor_delta=v) for a,v in (("budget",.7),("execute",0))]}),{})

    def test_expired_signatures_and_schema_versions(self):
        old=contracts.Evidence("budget_push","budget",1,0,1,0,0,0,effective_until=2)
        new=contracts.Evidence("budget_paid","budget",0,0,1,1,1,1)
        s=public(approval=-1,t=2,age=2,evidence=(old,new),budget=0,tried=1,paid=("negative","not_requested"))
        contracts.check_public(s.record())
        self.assertEqual(contracts.evidence_value(s.evidence,0,1,"budget",1,True),-1)
        with self.assertRaises(ValueError): contracts.check_public(replace(s,budget=-1).record())
        v1=s.record()
        del v1["protected_draw_used"]
        contracts.check_public(v1,"integrated-v1")
        with self.assertRaises(ValueError): contracts.check_public(v1,"integrated-v2")
        with self.assertRaises(ValueError): contracts.check_public(s.record(),"integrated-v1")

    def test_repeat_protected_lottery_and_dispatch_clock(self):
        arm=engine.Arm()
        sim=engine.Simulation((request(tier=1,lottery=.9),),design.ENVIRONMENTS[0],0,arm)
        first=sim.next()
        self.assertTrue(first["choice"].silent)
        sim.apply(first,forced="wait")
        ctx=sim.next()
        self.assertTrue(ctx["s"].protected_draw_used)
        self.assertTrue(ctx["choice"].silent)
        sim.apply(ctx)
        d=sim.traces[-1]
        validation.validate_row(d,arm)
        self.assertEqual((d["protected_p"],d["probabilities"][d["candidates"].index("budget")]),(0,0))
        for action,p,target in (("execute",1-1/6,1),("budget",.5,.4)):
            self.assertAlmostEqual(branches.calibration_propensity(dict(chosen=action,p_chosen=p,protected_p=1/6)),target)
        initial=dict(id=7,t=1,chosen="budget",protected=False,extra=True)
        job=dict(id=7,issued=1,kind=0,protected=False,extra=True)
        self.assertEqual(validation.audit_dispatches([initial],[job])["quarantined"],[])
        for changed in ([dict(job,issued=2)],[dict(job,extra=False)],[],[job,job]):
            r=validation.audit_dispatches([initial],changed)
            self.assertEqual(r["original_decisions"],1)
            self.assertTrue(r["quarantined"])

    def test_r_keeps_signed_evidence_after_early_decision(self):
        sim=engine.Simulation((request(bits=(0,1)),),design.ENVIRONMENTS[0],0,engine.Arm(r=True))
        sim.queue.submit(0,0,0,(True,2,.5),True,False,0,True)
        sim.queue.submit(0,1,1,(True,2,.5),False,False,0,True)
        c=engine.Client(waiting=1,ids=[0,1],tried=3,step=2,advanced_on_signature=True,
                        paid=["not_yet_arrived","not_yet_arrived"])
        sim.clients[0]=c
        sim.clock=2
        sim.queue.dispatch(2)
        self.assertIsNone(sim.context(0))
        self.assertEqual((c.budget,c.paid[0],sim.history.signed),(0,"negative",1))
        sim.clock=3
        sim.queue.dispatch(3)
        context=sim.context(0)
        self.assertEqual((context["r"],context["s"].budget,context["s"].approval),(False,0,1))

    def test_discontinuous_policy_prefix_and_ope(self):
        arm=engine.Arm()
        sim=engine.Simulation((request(),),design.ENVIRONMENTS[0],0,arm)
        sim.apply(sim.next())
        d=sim.traces[0]
        report=validation.audit_rows([d,d],arm)
        self.assertEqual((report["original"],report["accepted"]),(2,1))
        self.assertIn("prefix",report["quarantined"][0]["reason"])
        state=dict(open=0,age=2,layout=1,tier=0,busy=1,budget=-1,approval=1,pending_push=0,
                   tried=1,strict=0,denial_visible=0,budget_paid="not_yet_arrived",approval_paid="not_requested",
                   warning="not_checked",published=0,unack_quota=None)
        a=dict(state=state,engine="natural",scenario=1,pool=0,seed=2,request=7,step=0,state_version=0,
               decided_at=3,candidate_generator="natural-v1",policy_version="shared-v1/rule",
               candidates=["defer"],chosen="defer",probabilities=[1.],p_chosen=1.)
        b=dict(a,request=8,step=1,state_version=1,decided_at=4)
        with self.assertRaisesRegex(ValueError,"one ordered"):
            list(trace_queue.prefix_weights([a,b],lambda _:"defer"))

    def test_timing_families_outer_folds_and_nomination(self):
        arms=workflow.candidate_arms("timing",{})
        self.assertEqual(tuple(arms),design.TIMING)
        self.assertEqual({(a.p,a.q) for a in arms.values()},{("P4",0)})
        self.assertEqual(len({a.key() for a in arms.values()}),4)
        self.assertEqual(design.STAGES["tune"].deps,("timing",))
        self.assertEqual([design.STAGES[k].split for k in ("policy","response","queue","combine")],
                         ["candidate"]*3+["selection"])
        rows=[dict(pool=i,request=j) for i,j in ((0,2),(0,3),(1,2),(2,2),(3,3),(4,2))]
        train,held=models.split_fold(rows,0)
        inner,validation_rows=models.split_fold(train,1)
        self.assertEqual(({r["pool"] for r in held},{r["pool"] for r in inner},{r["pool"] for r in validation_rows}),
                         ({0,4},{2,3},{1}))
        miss=dict(selected=None,closest="P2")
        choices=workflow.candidate_arms("policy",{})
        self.assertEqual(workflow.nomination("policy",choices,miss)["component"]["p"],"P2")
        self.assertIsNone(workflow.nomination("combine",choices,miss)["component"])
        with self.assertRaises(ValueError): workflow.candidate_arms("stress",{"combine":miss})

    def test_native_inventory_and_confirmation_range(self):
        one="0 1 0 1 5 5 1 1 0 .9 .1 .4 .3"+" 1 1 .5"*6
        self.assertEqual(workflow.native.read_export(iter(["3",one]),1),([request(request_id=0)],3))
        with self.assertRaises(ValueError): workflow.native.read_export(iter(["3",one]),2)
        with self.assertRaises(ValueError): workflow.native.read_export(iter(["3","2"+one[1:],one]),2)
        oracle=[f"{arm} 0 1 0 0 0 0 0 0 0 0" for arm in (0,1,2,3,5,6,7,8)]
        self.assertEqual(len(workflow.native.read_oracle(oracle,1)),8)
        for bad in (oracle[:-1],oracle+[oracle[0]],[oracle[0][:-1]+"3",*oracle[1:]]):
            with self.assertRaises(ValueError): workflow.native.read_oracle(bad,1)
        for n in (78,193,79.0,None):
            with self.assertRaises(ValueError): workflow.planned_tasks("confirm",n)
        self.assertEqual(len(workflow.planned_tasks("confirm",79)),237)
        broken=dict(pools=["pool-00-000"],completed=1,planned=1,artifact="artifact.json",files={"artifact.json":"x"})
        with self.assertRaises(ValueError): storage.check_stage_inventory(broken)
        matched=dict(seed=77,scenario="lag32",pairs=2,B=2,A=1,background=1,feasible_target=3,
                     feasible_bg=1,U_target=2,U_bg=1,W_target=0,fees_cents=112,loss_cents=712)
        records=[dict(matched,arm=arm) for arm in ("uniform","memory48","signed_guard")]
        workflow.check_matched_rows(records,"lag32",77,2)
        for corrupt in (dict(pairs=1),dict(loss_cents=711),dict(fees_cents=110),dict(scenario="equal_risk")):
            with self.assertRaises(ValueError): workflow.check_matched_rows([dict(records[0],**corrupt),*records[1:]],"lag32",77,2)

    def test_f08_rebuild_pair_from_saved_arms(self):
        with (isolation.FIXED/"paired.csv").open() as f:
            pairs=list(csv.DictReader(f))
        with (isolation.FIXED/"pools.csv").open() as f:
            pools=list(csv.DictReader(f))
        workflow.verify_f08_pairs(pairs,pools)
        for field in ("saved_worker_minutes","wrong_vs_rule_pp","delta_loss_per_request","canceled"):
            with self.assertRaises(ValueError): workflow.verify_f08_pairs([dict(pairs[0],**{field:"27"})],pools)
        with self.assertRaises(ValueError): workflow.verify_f08_pairs(pairs,pools[1:])

    def test_fixed_audit_unrealized_opportunity(self):
        alloc=audits.Allocation("fixed_uniform",0,1,1,spent=0)
        schedule={(7,1,2):dict(selected=True)}
        result=audits.realized_allocation(alloc,schedule,[dict(key=[7,1,3])])
        self.assertEqual([result[k] for k in ("opportunities","remaining","observed_on_list","off_list","missed_on_list")],
                         [1,1,0,1,1])
        events=[dict(status="assigned",seq=0,protected=True,extra=False),
                dict(status="assigned",seq=1,protected=False,extra=True),dict(status="signed",seq=1),
                dict(status="published",seq=1,short=1,used_for_update=False)]
        flow=audits.audit_flow(events)
        self.assertEqual((flow["protected"]["risk_bounds"],flow["extra"]["risk_bounds"]),((0,1),(1,1)))
        self.assertEqual(flow["all"]["used_for_update"],0)
        with self.assertRaises(ValueError): audits.audit_flow(events+[events[2]])
        for p,ordinary in (("P0",False),("P1",True)):
            sim=engine.Simulation((request(tier=1,lottery=.1),),design.ENVIRONMENTS[0],0,engine.Arm(p=p))
            sim.apply(sim.next())
            j,=sim.queue.jobs
            self.assertEqual((j["ordinary"],j["protected"],j["fee"]),(ordinary,True,32))

    def test_gross_attribution_and_paired_strata(self):
        before={0:row(0),1:row(1,U=0,loss=632),2:row(2)}
        after={0:row(0,loss=80),1:row(1),2:row(2,U=0,loss=632)}
        effect=analysis.attributed_changes(before,after,{0,1})
        self.assertEqual((effect["target_changes"]["U_gain"],effect["others"]["U_loss"]),(1,1))
        self.assertEqual([effect[k] for k in ("target_delta_cents","neighbor_delta_cents","total_delta_cents")],[-552,600,48])
        groups=analysis.intervention_groups([dict(id=1,direct_intervention=True),dict(id=0,omitted=("budget",))],
                                            [dict(id=2,canceled=2,reason="terminal",extra=False)])
        self.assertEqual(analysis.contrast_targets(engine.Arm(q=3),engine.Arm(q=2),groups,groups),{0})
        self.assertEqual(analysis.contrast_targets(engine.Arm(q=1),engine.Arm(),groups,groups),{2})
        tiny=[{"new":{"table":pool(pool=i,U=6)},"old":{"table":pool(pool=i)}} for i in (0,1)]
        contrast,=analysis.component_contrasts(tiny,[("new","old")])
        self.assertEqual(contrast["intervals"]["U"],(10.,10.,10.))
        with self.assertRaises(ValueError): analysis.component_contrasts(tiny[:1]*2,[("new","old")])
        d=dict(id=0,state=public(t=4,age=4,pending=True).record())
        r=dict(row(0),arrival=0,tier=1,busy=1,layout=1)
        strata=analysis.request_strata({0:r},[d])
        self.assertEqual([strata[tag]["n"] for tag in ("deadline/open","subscription/pending","warning/ever_missing")],[1]*3)

    def test_operational_later_issue_and_slow_response(self):
        ledger=operations.ledger
        clocks=[f"2026-11-26T12:0{i}:00Z" for i in range(4)]
        scope=dict(request_id="hand",tenant="t",campaign="c",operation="o",version="1")
        d=dict(scope,busy="0",eligible="1",decision_origin="flow",capture_probability="1")
        ds=[dict(d,decided_at=clocks[i],paid_budget_requested="1" if i else "0") for i in (0,2,3)]
        j=dict(scope,job_id="once",kind="budget",issued_at=clocks[1],started_at=clocks[2],finished_at=clocks[3],
               canceled_at="",charged_cents="32")
        receipt=dict(scope,kind="budget_paid",event_at=clocks[3],available_at=clocks[3],scope_verified="1",
                     value="1",origin="lookup",record_id="sig")
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            for name,fields,rows in (("decisions",ledger.DECISIONS,ds),("receipts",ledger.RECEIPTS,[receipt]),
                    ("independent_ledger",ledger.LEDGER,[]),("jobs",operations.JOB_FIELDS,[j,j])):
                ledger.write(p/(name+".csv"),fields,rows)
            out=operations.reconcile(p,clocks[-1],{"budget":{"b"},"approval":{"a"}})
        self.assertEqual([r["budget_paid_asof"] for r in out["rows"]],["not_requested","not_yet_arrived","clear"])
        self.assertEqual(out["rows"][0]["paid_status"],"late_only")
        self.assertEqual((out["counts"]["actual_charged_cents"],out["counts"]["unrequested_budget_paid_receipts"]),(32,0))

    def test_conflicting_source_identity_retains_earlier_prefix(self):
        ledger=operations.ledger
        times=[f"2026-11-26T12:0{i}:00Z" for i in range(4)]
        scope=dict(request_id="r",tenant="t",campaign="c",operation="o",version="1")
        d=dict(scope,busy="0",eligible="1",decision_origin="flow",capture_probability="1",paid_budget_requested="1")
        receipt=dict(scope,kind="budget_warning",event_at=times[0],available_at=times[1],scope_verified="1",
                     value="1",origin="alerts",record_id="duplicate")
        label=dict(scope,kind="budget",value="1",effective_from=times[0],effective_until="",published_at=times[0],
                   verification="verified",origin="b",record_id="ledger-id")
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            for name,fields,rows in (("decisions",ledger.DECISIONS,[dict(d,decided_at=t) for t in times[2:]]),
                    ("receipts",ledger.RECEIPTS,[receipt,dict(receipt,value="0",available_at=times[3])]),
                    ("independent_ledger",ledger.LEDGER,[label,dict(label,value="0",published_at=times[3]),
                         dict(label,kind="approval",origin="a")])):
                ledger.write(p/(name+".csv"),fields,rows)
            out=operations.reconcile(p,times[3],{"budget":{"b"},"approval":{"a"}})
        self.assertEqual([r["budget_warning_asof"] for r in out["rows"]],["clear","conflicting"])
        self.assertEqual([r["budget_link"] for r in out["rows"]],["conflicting","conflicting"])
        self.assertEqual((out["counts"]["decisions"],out["counts"]["full_truth_pairs"],
                          out["counts"]["disputed_evidence_identities"]),(2,0,2))

    def test_plan_is_pure_and_seed_collisions(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            forbidden=[stack.enter_context(patch.object(module,symbol,side_effect=AssertionError(symbol)))
                       for module,symbol in ((workflow,"execute"),(workflow.native,"generate"),(models,"estimate"),
                                             (models,"fit_logistic"),(engine.Simulation,"finish"),(storage,"attempt"),
                                             (storage,"get"),(storage,"put"))]
            before=list(Path(d).iterdir())
            buffers=[]
            for _ in range(2):
                f=io.StringIO()
                with redirect_stdout(f): main(["plan","all"])
                buffers.append(f.getvalue())
            self.assertEqual(buffers[0],buffers[1])
            self.assertEqual(before,list(Path(d).iterdir()))
            for call in forbidden:
                call.assert_not_called()
        self.assertEqual(design.plan("confirm")["pools"],[237,576])
        with patch.dict(design.BASE,{"development":design.F08[0]}):
            with self.assertRaises(ValueError): design.check_ranges()
        with self.assertRaises(RuntimeError):
            with isolation.guard("plan"): (ROOT/"runs/nonexistent.json").read_text()

