"""Integer-clock simulation. Worlds are immutable inputs, policy calls receive Public only."""
from collections import deque, defaultdict
from copy import deepcopy
from dataclasses import dataclass, field, replace, asdict
import hashlib
import math
from .contracts import ACTIONS, PAID, Public, Evidence, accepted, evidence_value, check_public, check_vector
from .policy import frozen, needs_warning, recommendations, marks, mark_reasons, intervene, redecide, earliest_duration
from .audits import History, Allocation, bounds, sampling_record


@dataclass(frozen=True)
class World:
    arrival: int
    layout: int
    tier: int
    busy: int
    expiry: int
    push: int
    bits: tuple
    subscribed: bool
    cover: float
    label: float
    lottery: float
    archive: float
    services: tuple
    request_id: int | None = None


@dataclass(frozen=True)
class Arm:
    base: str = "load_router"
    p: str = "P0"
    r: bool = False
    q: int = 0
    cancel: bool = True
    omit: bool = True
    neighbor: bool = True
    audit: str = ""
    update: bool = True
    tuning: str = ""

    def key(self):
        from .design import fingerprint
        return fingerprint(asdict(self))[:16]


@dataclass
class Client:
    low: bool = True
    budget: int = -1
    approval: int = -1
    tried: int = 0
    pending: bool = False
    strict: bool = False
    verified_only: bool = False
    early: bool = False
    advanced_on_signature: bool = False
    protected_draw_used: bool = False
    side_at: int = -1
    waiting: int = -1
    ids: list = field(default_factory=lambda:[-1,-1])
    paid: list = field(default_factory=lambda:["not_requested","not_requested"])
    evidence: list = field(default_factory=list)
    done: bool = False
    step: int = 0


def draw(seed,*parts):
    data = "/".join(map(str,(seed,*parts))).encode()
    return (int.from_bytes(hashlib.blake2b(data,digest_size=8).digest(),"big") >> 11) / 2**53


class Queue:
    def __init__(self,env,phase,stream):
        self.env,self.phase,self.stream = env,phase,stream
        self.running = [None]*env.workers
        self.pending = deque()
        self.jobs = []
        self.past = deque(maxlen=24)

    def dispatch(self,t):
        self.now=t
        for i,j in enumerate(self.running):
            if j is not None and j["finish"] <= t:
                self.past.append(j["finish"]-j["start"])
                self.running[i] = None
        for i,j in enumerate(self.running):
            if j is not None:
                continue
            while self.pending and self.pending[0]["canceled"] is not None:
                self.pending.popleft()
            if not self.pending:
                break
            j=self.pending.popleft()
            ok,duration,survive=j["_service"]
            outage=(self.env.outage in ("common","push_common") and (t+self.phase)%120<20 or
                    self.env.outage=="independent" and draw(self.stream,"service",j["id"],j["kind"],t)<1/6)
            j.update(start=t,finish=t+duration+self.env.slow+2*int(outage),
                     success=bool(ok and (not outage or survive<.5)))
            self.running[i]=j

    def minimum(self):
        return tuple(0 if j is None else max(1,j["start"]+1+self.env.slow-self.now) for j in self.running)

    def submit(self,i,kind,t,service,protected,extra,audit_seq,ordinary):
        job=dict(job=len(self.jobs),id=i,kind=kind,issued=t,start=None,finish=None,canceled=None,
                 reason=None,success=None,fee=(32,48)[kind]+self.env.extra_fee,
                 protected=protected,extra=extra,ordinary=ordinary,audit_seq=audit_seq,_service=service)
        self.jobs.append(job)
        self.pending.append(job)
        self.dispatch(t)
        return job["job"]

    def cancel(self,j,t,reason):
        if j["protected"] or j["extra"] or j["start"] is not None or j["canceled"] is not None:
            return False
        j.update(canceled=t,reason=reason)
        return True

    def deadline(self,t,worlds):
        mandatory=0
        for j in self.pending:
            if j["canceled"] is not None:
                continue
            optimistic=t+earliest_duration(self.minimum(),mandatory,1+self.env.slow)
            if optimistic>worlds[j["id"]].arrival+4:
                self.cancel(j,t,"deadline")
            mandatory+=int(j["protected"] or j["extra"])


class Simulation:
    def __init__(self,worlds,env,phase,arm,model=None,audit_config=None,streams=(0,1),fixed_schedule=None):
        self.worlds,self.env,self.phase,self.arm,self.model = worlds,env,phase,arm,model
        self.streams=streams
        self.queue=Queue(env,phase,streams[1])
        self.clients={}
        self.history=History()
        self.allocation=Allocation(arm.audit,**(audit_config or dict(rate=0,mean_score=1,ceiling=1)))
        self.clock=-1
        self.index=0
        self.active=[]
        self.cursor=0
        self.recent=deque(maxlen=16)
        self.low=True
        self.traces=[]
        self.requests={}
        self.audit_rows=[]
        self.pair_times=[]
        self.totals=[0,0,0,0,0]
        self.fixed_opportunities=[]
        self.fixed_schedule=fixed_schedule or {}
        self.log_decisions=True

    def clone(self):
        shared=[self.worlds,self.env,self.model,self.arm]
        memo={id(x):x for x in shared}
        # Finalized prefix logs have no influence on the counterfactual suffix.
        for log in (self.traces,self.audit_rows,self.fixed_opportunities,self.pair_times):
            memo[id(log)]=[]
        memo[id(self.clients)]={i:deepcopy(self.clients[i]) for i in self.active}
        branch=deepcopy(self,memo)
        branch.log_decisions=False
        return branch

    def tick(self):
        self.clock+=1
        t=self.clock
        self.queue.dispatch(t)
        if self.arm.cancel and self.arm.q>=2:
            self.queue.deadline(t,self.worlds)
        self.active=[i for i in self.active if not self.clients[i].done]
        self.low=len(self.recent)<16 or sum(self.recent)<128
        arrivals=0
        while self.index<len(self.worlds) and self.worlds[self.index].arrival==t:
            i=self.index
            w=self.worlds[i]
            c=Client(pending=bool(w.subscribed))
            if w.layout==0:
                self.add(c,Evidence("cached","budget",w.bits[0],i,1,t,t,0),i,t,True)
            if w.layout!=2:
                self.add(c,Evidence("cached","approval",w.bits[1],i,1,t,t,len(c.evidence)),i,t,True)
            c.low=self.low
            self.clients[i]=c
            self.active.append(i)
            self.index+=1
            arrivals+=1
        self.recent.append(arrivals)
        self.allocation.arrivals+=arrivals
        self.cursor=0

    @staticmethod
    def add(c,e,i,t,opened):
        if not accepted(e,i,1,t,opened):
            return False
        c.evidence.append(e)
        setattr(c,e.field,evidence_value(c.evidence,i,1,e.field,t,True))
        return True

    def signal(self,w,t,i):
        env=self.env
        if (env.outage in ("common","push_common") and (t+self.phase)%120<20 or
                env.outage=="independent" and draw(self.streams[1],"warning",i,t)<1/6 or
                w.cover >= (env.sufficient_coverage if w.bits[0] else env.shortage_coverage)):
            return "no_warning"
        return "alert" if w.label<(env.false_alarm if w.bits[0] else env.sensitivity) else "clear"

    def frozen_draw(self,s,choice):
        if not choice.silent:
            return choice.move,False
        if s.protected_draw_used:
            residual=choice.cases(True)[0][2]
            coin=draw(self.streams[0],"remaining-quota",s.request,s.step)
            return ("budget" if coin<residual else "execute"),False
        coin=self.worlds[s.request].lottery
        return ("budget" if coin<choice.quota else "execute"),coin<1/6

    def ordinary_proposal(self,ctx):
        base=ctx["base"]
        if ctx["sentinel"]:
            # Hold the ordinary (non-protected) lottery fixed for attribution.
            # This separate named draw never issues another physical job.
            base,_=self.frozen_draw(replace(ctx["s"],protected_draw_used=True),ctx["choice"])
            s=ctx["s"]
            if s.verified_only and base=="execute" and (s.budget!=1 or s.approval!=1):
                base="defer"
        return self.proposal(ctx,base,False)[0]

    def context(self,i):
        c,w,t=self.clients[i],self.worlds[i],self.clock
        age=t-w.arrival
        opened=age<w.expiry
        for field in PAID:
            setattr(c,field,evidence_value(c.evidence,i,1,field,t,True))
        job=self.queue.jobs[c.waiting] if c.waiting>=0 else None
        delivered=job is not None and t==job["finish"]
        pushed=c.pending and w.push+self.env.publish_delay==age
        if self.env.outage=="push_common" and (t+self.phase)%120<20:
            pushed=False
        early=c.early and pushed and opened
        regular=job is None or delivered or early or age==4
        other_deliveries=[]
        if self.arm.r and opened:
            for kind,jid in enumerate(c.ids):
                if jid>=0 and jid!=c.waiting:
                    old=self.queue.jobs[jid]
                    if old["finish"]==t and old["success"]:
                        other_deliveries.append((kind,old))
        denial=self.arm.r and c.side_at==t and c.approval<0
        fresh=bool((pushed and c.budget<0) or any((c.budget,c.approval)[k]<0 for k,_ in other_deliveries) or denial)
        wake_r=redecide(regular,self.arm.r and not c.advanced_on_signature,fresh,opened,True)
        if not regular and not wake_r and not other_deliveries and not denial and not (self.arm.r and pushed):
            return None
        before=(c.budget,c.approval,c.pending,tuple(c.evidence),tuple(c.paid))
        if denial and not regular and opened:
            self.add(c,Evidence("approval_denial","approval",0,i,1,t,t,len(c.evidence)),i,t,opened)
        receipts=[*other_deliveries]
        if delivered:
            receipts.append((job["kind"],job))
        for kind,receipt in receipts:
            valid=receipt["success"] and opened
            c.paid[kind]=("clear" if w.bits[kind] else "negative") if valid else "no_usable_response"
            if valid:
                self.add(c,Evidence(PAID[kind]+"_paid",PAID[kind],w.bits[kind],i,1,receipt["issued"],t,len(c.evidence)),i,t,True)
                if receipt["protected"] or receipt["extra"]:
                    self.history.signed+=1
                    self.audit_rows.append(dict(id=i,t=t,status="signed",job=receipt["job"],seq=receipt["audit_seq"]))
                    if w.bits[0] or w.archive<self.env.keep_short:
                        self.history.pending.append((receipt["audit_seq"],t+self.env.publish_delay,1-w.bits[0]))
        push_lost=(self.env.outage=="push_common" and (w.arrival+w.push+self.env.publish_delay+self.phase)%120<20)
        if c.pending and age>=w.push+self.env.publish_delay and not push_lost:
            c.pending=False
            self.add(c,Evidence("budget_push","budget",w.bits[0],i,1,w.arrival+w.push,t,len(c.evidence)),i,t,opened)
        if not regular and not wake_r:
            return None
        s=Public(i,1,c.step,t,age,w.layout,w.tier,w.busy,c.low,opened,c.budget,c.approval,c.pending,
                 c.tried,c.strict,c.side_at>=0 and t>=c.side_at,"not_checked",tuple(c.paid),
                 sum(j["canceled"] is None for j in self.queue.pending),self.env.workers,
                 self.queue.minimum(),tuple(self.queue.past),self.history.published,self.history.short,
                 tuple(c.evidence),bool(w.subscribed),tuple(self.history.window),c.verified_only,
                 sum(j["canceled"] is None and (j["protected"] or j["extra"]) for j in self.queue.pending),
                 1+self.env.slow,c.protected_draw_used)
        base=self.arm.base
        check_public(s.record())
        if needs_warning(s,base):
            s=replace(s,warning=self.signal(w,t,i))
        quota=self.history.quota()
        choice=frozen(s,base,quota)
        if wake_r:
            # Preview without advancing any opportunity or audit history.
            preview,protected=self.frozen_draw(s,choice)
            if s.verified_only and preview=="execute" and (s.budget!=1 or s.approval!=1):
                preview="defer"
            tagged=marks(s,recommendations(s,base,quota))
            preview=intervene(s,preview,self.arm.p,tagged,self.model,
                self.arm.q if self.arm.neighbor else min(3,self.arm.q),
                protected,self.arm.omit)[0]
            if preview=="wait" or preview==PAID[job["kind"]]:
                return None
        if choice.silent:
            publications=self.history.advance(t,self.arm.update)
            self.audit_rows.extend(dict(status="published",decision_request=i,decision_step=c.step,**r)
                                   for r in publications)
            quota=self.history.quota()
            s=replace(s,published=self.history.published,short=self.history.short,history_window=tuple(self.history.window))
            choice=frozen(s,base,quota)
        rec=recommendations(s,base,quota) if self.log_decisions or self.arm.p!="P0" else {}
        marked=marks(s,rec)
        original,sentinel=self.frozen_draw(s,choice)
        if c.verified_only and original=="execute" and (s.budget!=1 or s.approval!=1):
            original="defer"
        eligible=bool(choice.silent and "budget" in s.actions)
        if eligible:
            self.pair_times.append(t)
        extra=False
        extra_p=0.
        inclusion=None
        audit_context=None
        if eligible:
            lo,hi=bounds(self.history.assigned,self.history.published,self.history.short)
            from .models import fifo_probability
            signed=fifo_probability(s,"budget")[0]
            score=(1 if lo is None else hi-lo)*signed*max(0,(len(self.recent) and sum(self.recent)/len(self.recent) or 0)*16)
            coin=draw(self.streams[0],i,c.step)
            if not sentinel:
                self.fixed_opportunities.append(dict(key=[i,c.step,t],score=score,draw=coin))
            if self.arm.audit:
                audit_context=dict(allocation=asdict(self.allocation),score=score)
                if self.arm.audit.startswith("fixed"):
                    planned=self.fixed_schedule.get((i,c.step,t))
                    if planned:
                        extra=planned["selected"] and not sentinel
                        extra_p=planned["conditional"]
                        inclusion=planned["inclusion"]
                    self.allocation.opportunities+=int(not sentinel)
                    self.allocation.spent+=int(extra)
                else:
                    extra_p=self.allocation.quote(score)
                    if not sentinel:
                        extra,extra_p,inclusion=self.allocation.offer(score,coin)
        return dict(s=s,choice=choice,rec=rec,marked=marked,base=original,sentinel=sentinel,extra=extra,
                    extra_p=extra_p,inclusion=inclusion,audit_context=audit_context,r=wake_r,before=before,
                    fresh=len(c.evidence)>len(before[3]),eligible=eligible,
                    wake_early_only=bool(early and not delivered and age!=4))

    def next(self):
        while True:
            if self.cursor>=len(self.active):
                if self.index==len(self.worlds) and all(self.clients[i].done for i in self.active):
                    return None
                self.tick()
            else:
                i=self.active[self.cursor]
                self.cursor+=1
                if not self.clients[i].done:
                    ctx=self.context(i)
                    if ctx is not None:
                        return ctx

    def proposal(self,ctx,base,protected):
        return intervene(ctx["s"],base,self.arm.p,ctx["marked"],self.model,
                         self.arm.q if self.arm.neighbor or self.arm.q<4 else 3,
                         protected,self.arm.omit)

    def apply(self,ctx,forced=None):
        s,choice=ctx["s"],ctx["choice"]
        i,t=s.request,s.t
        c,w=self.clients[i],self.worlds[i]
        if ctx["r"]:
            c.advanced_on_signature=True
        audit=ctx["sentinel"] or ctx["extra"]
        move,fixed_strict,omits=self.proposal(ctx,ctx["base"],audit)
        # Integrate the joint sentinel/action lottery, then the independent extra-audit draw.
        probabilities=defaultdict(float)
        cases=choice.cases(s.protected_draw_used)
        for base,prot,mass in cases:
            if not mass:
                continue
            if c.verified_only and base=="execute" and (s.budget!=1 or s.approval!=1):
                base="defer"
            a,_,_=self.proposal(ctx,base,prot)
            ep=0 if prot else ctx["extra_p"]
            probabilities[a]+=mass*(1-ep)
            probabilities["budget"]+=mass*ep
        if forced is not None:
            if forced not in s.actions or audit and forced!="budget":
                raise ValueError("inadmissible development branch")
            move=forced
            probabilities={move:1.}
            fixed_strict=False
        probs=tuple(probabilities.get(a,0.) for a in s.actions)
        check_vector(s.actions,probs,probs,move,probs[s.actions.index(move)])
        if self.log_decisions:
            neighbor_adjusted=False
            if self.arm.q==4 and self.arm.neighbor and self.model and not audit:
                without_neighbor=intervene(s,ctx["base"],self.arm.p,ctx["marked"],self.model,3,False,self.arm.omit)
                neighbor_adjusted=(move,fixed_strict,omits)!=without_neighbor
            self.traces.append(dict(id=i,t=t,step=c.step,state=s.record(),schema="integrated-v3",
                                candidates=s.actions,probabilities=probs,chosen=move,p_chosen=probs[s.actions.index(move)],policy=self.arm.key(),
                                recommendations=ctx["rec"],s0=ctx["marked"][0] and not audit,
                                candidate_reasons=() if audit else mark_reasons(s,ctx["rec"]),
                                s1=ctx["marked"][1] and not audit,early_r=ctx["r"],
                                protected=ctx["sentinel"],extra=ctx["extra"],protected_p=1/6 if choice.silent and not s.protected_draw_used else 0.,
                                frozen_action=ctx["base"],direct_intervention=move!=ctx["base"] or bool(omits) or ctx["r"] or fixed_strict,
                                neighbor_adjusted=neighbor_adjusted,
                                extra_p=ctx["extra_p"],audit_context=ctx["audit_context"],
                                audit_sampling=sampling_record(self.arm.audit,ctx["eligible"],ctx["extra_p"],ctx["inclusion"]),
                                capture_probability=1.,
                                omitted=omits,model=self.model.data.get("model_id") if self.model else None,
                                risk=self.model.value(s,move,"shortage") if self.model else None,
                                approval_risk=self.model.value(s,move,"denied") if self.model else None,
                                joint_feasible=self.model.value(s,move,"feasible") if self.model else None,
                                changes_next=self.model.value(s,move,"changes_next") if self.model else None,
                                risk_range=bounds(self.history.assigned,self.history.published,self.history.short),
                                risk_edge_actions=self.model.risk_edges(s,s.actions,ctx["base"],bounds(self.history.assigned,
                                     self.history.published,self.history.short)) if self.model and ctx["marked"][1] else None,
                                timely=self.model.value(s,move,"timely") if self.model else None))
        seq=self.history.opportunities
        if choice.silent:
            c.protected_draw_used=True
            self.history.opportunities+=1
        if audit:
            self.history.assigned+=1
            self.audit_rows.append(dict(id=i,t=t,status="assigned",seq=seq,protected=ctx["sentinel"],extra=ctx["extra"]))
        done=move in ("execute","defer")
        if self.arm.cancel and self.arm.q>=1:
            for kind,jid in enumerate(c.ids):
                if jid>=0 and (done or (s.budget,s.approval)[kind]>=0):
                    self.queue.cancel(self.queue.jobs[jid],t,"terminal" if done else "resolved")
        c.step+=1
        if done:
            f=int(all(w.bits))
            u=int(move=="execute" and f)
            wrong=int(move=="execute" and not f)
            self.requests[i]=dict(id=i,arrival=w.arrival,terminal=t,action=move,F=f,U=u,W=wrong,
                                  expired=not s.open,expired_feasible=int(not s.open and f),mature=True,
                                  deferred=move=="defer",tier=w.tier,busy=w.busy,layout=w.layout)
            c.done=True
            return
        c.waiting=-1
        c.strict=bool((choice.strict and move=="budget") or fixed_strict or audit)
        c.verified_only=fixed_strict
        c.early=choice.early
        if move in PAID:
            kind=PAID.index(move)
            if choice.side and move=="budget" and not w.bits[1]:
                arrival=t+self.env.denial_delay
                if not (self.env.outage in ("common","push_common") and (arrival+self.phase)%120<20):
                    c.side_at=arrival
            ordinary=self.ordinary_proposal(ctx)==move if audit else True
            c.waiting=self.queue.submit(i,kind,t,w.services[2*s.age+kind],ctx["sentinel"],ctx["extra"],seq,ordinary)
            c.ids[kind]=c.waiting
            c.paid[kind]="not_yet_arrived"
            c.tried |= 1<<kind

    def finish(self):
        while (ctx:=self.next()) is not None:
            self.apply(ctx)
        while self.queue.pending or any(self.queue.running):
            self.clock+=1
            self.queue.dispatch(self.clock)
        for r in self.requests.values():
            r.update(B=0,A=0,fee=0,wait=0,late=0)
        for j in self.queue.jobs:
            r=self.requests[j["id"]]
            r[("B","A")[j["kind"]]]+=1
            r["fee"]+=j["fee"]
            r["wait"]+=(j["start"] if j["start"] is not None else j["canceled"])-j["issued"]
            if j["finish"] is not None:
                age=j["finish"]-r["arrival"]
                r["late"]+=int(age>4 or age>=self.worlds[j["id"]].expiry)
        for r in self.requests.values():
            r["loss"]=1800*r["W"]+600*(r["F"]-r["U"])+r["fee"]
        return self

