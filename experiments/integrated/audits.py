from collections import deque
from dataclasses import dataclass, replace
import math


def bounds(n, m, k):
    if not 0 <= k <= m <= n:
        raise ValueError("invalid publication denominator")
    return (k/n, (k+n-m)/n) if n else (None,None)


class History:
    def __init__(self):
        self.opportunities = self.assigned = self.signed = self.published = self.short = 0
        self.pending = []
        self.window = deque(maxlen=24)

    def advance(self, t, update=True):
        released = []
        self.pending, pending = [], self.pending
        for seq, available, label in pending:
            if self.opportunities-seq >= 16 and available <= t:
                self.published += 1
                self.short += label
                if update:
                    self.window.append(label)
                released.append(dict(seq=seq,t=t,available_at=available,short=label,
                                     used_for_update=update,opportunity=self.opportunities))
            else:
                self.pending.append((seq,available,label))
        return released

    def quota(self):
        if len(self.window)<10:
            return .5
        return .75 if (1+sum(self.window))/(2+len(self.window))>=.25 else 1/6


@dataclass
class Allocation:
    mode: str
    rate: float
    mean_score: float
    ceiling: float
    arrivals: int = 0
    opportunities: int = 0
    spent: int = 0
    block_spent: bool = False
    survival: float = 1.

    def quote(self, score):
        pos = self.opportunities % 24
        r = 24-pos
        natural = self.mode.startswith("natural")
        available = self.spent < math.floor(self.arrivals*self.rate) if natural else True
        p = 1/r
        if self.mode.endswith("weighted") and self.mean_score>0 and score is not None and r>1:
            w = max(0,min(self.ceiling,score))/self.mean_score
            p = .5/r+.5*min(1,w/r)
        if not available or (pos and self.block_spent):
            p = 0.
        return p

    def offer(self, score, draw):
        if self.opportunities%24 == 0:
            self.block_spent = False
            self.survival = 1.
        p = self.quote(score)
        inclusion = None
        if not self.mode.startswith("natural"):
            hazard = replace(self,block_spent=False).quote(score)
            inclusion = self.survival*hazard if self.mode.endswith("weighted") else 1/24
            self.survival *= 1-hazard
        self.opportunities += 1
        selected = draw < p
        if selected:
            self.block_spent = True
            self.spent += 1
        return selected,p,inclusion

    def balance(self):
        limit = (math.floor(self.arrivals*self.rate) if self.mode.startswith("natural")
                 else (self.opportunities+23)//24)
        return dict(opportunities=self.opportunities,arrivals=self.arrivals,limit=limit,spent=self.spent,
                    remaining=limit-self.spent,incomplete=self.opportunities%24)


def fixed_list(opportunities, calibration):
    opportunities = tuple(opportunities)
    result = {}
    for method in ("uniform","weighted"):
        budget = Allocation(method, **calibration)
        rows = []
        for entry in opportunities:
            chosen,p,inc = budget.offer(entry["score"],entry["draw"])
            rows.append(dict(key=entry["key"], score=entry["score"], draw=entry["draw"],
                             selected=chosen, conditional=p, inclusion=inc))
        group = dict(rows=rows, calibration=dict(calibration), **budget.balance())
        index_fixed_schedule(method, group)
        result[method] = group
    return result


def index_fixed_schedule(method, group):
    """Reconcile a registered block with its ordered, exogenous inputs before indexing by decision."""
    if method not in ("uniform", "weighted"):
        raise ValueError("unregistered fixed audit method")
    calibration = group.get("calibration")
    budget = Allocation(method, **(calibration or dict(rate=0, mean_score=1, ceiling=1)))
    schedule = {}
    for row in group["rows"]:
        raw = row["key"]
        key = tuple(raw) if isinstance(raw, (tuple, list)) else raw
        if key in schedule:
            raise ValueError(f"duplicate fixed audit opportunity {key}")
        if type(row["selected"]) is not bool:
            raise ValueError("invalid fixed audit selection")
        allocation = {k: row[k] for k in ("selected", "conditional", "inclusion")}
        if calibration is not None:
            score, draw = row["score"], row["draw"]
            if not 0 <= draw < 1 or score is not None and not math.isfinite(score):
                raise ValueError("invalid registered audit score or draw")
        elif method == "uniform":
            # Old uniform lists identify the hazards from position and the observed token use.
            score, draw = None, 0. if row["selected"] else math.nextafter(1., 0.)
        else:
            # Historical weighted lists omitted scores for the counterfactual unspent token.
            schedule[key] = dict(allocation, marginal_unverified=True)
            continue
        expected = budget.offer(score, draw)
        if (row["selected"], row["conditional"], row["inclusion"]) != expected:
            raise ValueError(f"fixed audit lottery disagrees with registered inputs at {key}")
        schedule[key] = allocation
    if calibration is not None or method == "uniform":
        if any(group[k] != v for k,v in budget.balance().items()):
            raise ValueError("fixed audit block counts or remaining budget disagree")
    return schedule


def sampling_record(mode,eligible,conditional,inclusion):
    if not mode or not eligible:
        population,reason="none","no_additional_opportunity"
    elif mode.startswith("natural"):
        population,reason="natural_flow","eligibility_and_budget_depend_on_prior_interventions"
    else:
        population="fixed_eligible_list"
        reason=None if inclusion is not None else "outside_registered_fixed_list"
    return dict(population=population,condition="realized_prefix_given_nonprotected",
                conditional=conditional,inclusion=None if reason else inclusion,reason=reason)


def read_sampling(row, schedule=None):
    if row.get("schema")!="integrated-v3":
        return dict(population="unknown",conditional=row.get("extra_p"),inclusion=None,reason="legacy_unknown")
    sample=row["audit_sampling"]
    if sample["population"]=="fixed_eligible_list" and sample["reason"] is None:
        key=(row["id"],row["step"],row["t"])
        entry=schedule.get(key) if schedule is not None else None
        if entry is None or entry.get("marginal_unverified"):
            return dict(sample,inclusion=None,reason="legacy_unknown" if entry else "unverified_fixed_list")
        if sample["inclusion"]!=entry["inclusion"] or sample["conditional"]!=entry["conditional"]:
            raise ValueError(f"audit probabilities differ from the registered list at {key}")
    return sample


def population_weight(sample):
    p=sample["inclusion"]
    if (sample["population"]!="fixed_eligible_list" or sample["reason"] is not None or
            type(p) not in (int,float) or not 0<p<=1):
        raise ValueError("audit population inclusion is unidentified or unsupported")
    return 1/p


def sampling_summary(rows,mode,schedule):
    """Estimate the fixed opportunity count from selected opportunities, only with full list coverage."""
    selected=[]
    observed=set()
    reasons={}
    for row in rows:
        sample=read_sampling(row,schedule)
        key=(row["id"],row["step"],row["t"])
        if sample["reason"]:
            why=sample["reason"]
            reasons[why]=reasons.get(why,0)+1
        elif not row["protected"]:
            if key in observed:
                raise ValueError(f"duplicate realized audit opportunity {key}")
            observed.add(key)
        if row["extra"]:
            selected.append(sample)
    reason=None
    if not mode.startswith("fixed"):
        reason="endogenous_natural_flow" if mode.startswith("natural") else "no_additional_design"
    elif "legacy_unknown" in reasons or "unverified_fixed_list" in reasons or observed!=set(schedule):
        reason="fixed_list_coverage_unverified"
    return dict(weighted_fixed_opportunity_count=None if reason else sum(population_weight(s) for s in selected),
                unavailable_reason=reason,inclusion_reasons=reasons)


def natural_pairs(times, n):
    from collections import Counter
    count = sum(v//2 for v in Counter(times).values())
    return dict(arrivals=n,pairs=count,pairs_per_arrival=count/n if n else None)


def realized_allocation(allocation,schedule,opportunities):
    report=allocation.balance()
    if not allocation.mode.startswith("fixed"):
        return report
    fixed=set(schedule)
    realized={tuple(r["key"]) for r in opportunities}
    limit=(len(fixed)+23)//24
    return dict(report,opportunities=len(fixed),incomplete=len(fixed)%24,limit=limit,
                remaining=limit-allocation.spent,observed_on_list=len(fixed & realized),
                missed_on_list=len(fixed-realized),off_list=len(realized-fixed))


def audit_flow(events):
    assignments={}
    signed,published=set(),{}
    for e in events:
        seq=e["seq"]
        if e["status"]=="assigned":
            if seq in assignments or not (e["protected"] or e["extra"]):
                raise ValueError("duplicate or unattributed audit")
            assignments[seq]=e
        elif e["status"]=="signed" and seq in assignments and seq not in signed:
            signed.add(seq)
        elif e["status"]=="published" and seq in signed and seq not in published:
            published[seq]=e
        else:
            raise ValueError("audit flow missing predecessor or duplicate event")
    out={}
    for flag in ("all","protected","extra","overlap"):
        group={i for i,v in assignments.items() if flag=="all" or
               (v["protected"] and v["extra"] if flag=="overlap" else v[flag])}
        released=group & published.keys()
        k=sum(published[i]["short"] for i in released)
        out[flag]=dict(assigned=len(group),signed=len(group & signed),published=len(released),
                       unpublished=len(group)-len(released),short=k,risk_bounds=bounds(len(group),len(released),k),
                       used_for_update=sum(published[i]["used_for_update"] for i in released))
    return out

