"""Pool-cross-fitted estimators for the S1 development branches."""
import math
from collections import defaultdict
from statistics import mean
from .contracts import PAID, Public
from .design import FOLDS, L2, TIMING, WEIGHTS, fingerprint, require_model_rows


def features(s, action):
    return [4-s.age, s.waiting, s.busy, s.tier, int(s.pending), s.budget, s.approval, s.tried,
            min(s.min_remaining), sum(v>0 for v in s.min_remaining)/s.workers,
            mean(s.past_services) if s.past_services else 1.5, int(action=="approval"),
            int(s.warning=="no_warning"), int(s.warning=="alert"), s.short/(s.published or 1)]


def fifo_probability(s, action):
    if not s.open or action not in s.actions or action in ("defer","execute"):
        return 0., True
    if action=="wait" and not s.pending:
        return 0., True
    from .policy import earliest_duration
    if action in PAID and earliest_duration(s.min_remaining,s.protected_ahead,s.min_service) > 4-s.age:
        return 0., True
    if action=="wait":
        return (.48 if s.busy else .74), False
    durations = s.past_services or (1, 2)
    # Empirical residual/service schedules. Only previously completed durations enter.
    hits = 0
    for i in range(len(durations)):
        free = list(s.min_remaining)
        for k in range(s.waiting):
            j = min(range(len(free)), key=free.__getitem__)
            free[j] += durations[(i+k)%len(durations)]
        hits += min(free)+durations[(i+s.waiting)%len(durations)] <= 4-s.age
    valid = ((.80,.84) if s.busy else (.94,.96))[action=="approval"]
    return valid*hits/len(durations), False


def logit(p):
    p = min(.999,max(.001,p))
    return math.log(p/(1-p))


def recalibrated(p, adjustment, structural=False):
    if structural or p is None:
        return p
    return 1/(1+math.exp(-max(-40,min(40,logit(p)+adjustment))))


def predict(model, x, offset=0.):
    z = model["intercept"] + offset + sum(b*(v-m)/d for b,v,m,d in
                                         zip(model["coef"], x, model["mean"], model["scale"], strict=True))
    return 1/(1+math.exp(-max(-40,min(40,z))))


def fit_logistic(x, y, weight, penalty, offsets):
    import numpy as np
    from scipy.optimize import minimize
    from scipy.special import expit
    a = np.asarray(x, dtype=float)
    w = np.asarray(weight, dtype=float)
    target = np.asarray(y, dtype=float)
    center = np.average(a, axis=0, weights=w)
    scale = np.sqrt(np.average((a-center)**2, axis=0, weights=w))
    a = (a-center)/np.where(scale>1e-8,scale,1)
    def objective(params):
        z = offsets + params[0] + a@params[1:]
        error = w*(expit(z)-target)
        return (float(w@(np.logaddexp(0,z)-target*z) + .5*penalty*(params[1:]@params[1:]) +
                      .000001*params[0]**2),
                np.r_[error.sum()+.000002*params[0], a.T@error+penalty*params[1:]])
    result = minimize(objective, np.zeros(a.shape[1]+1), jac=True, method="L-BFGS-B")
    if not result.success:
        raise ValueError(f"logistic fit failed: {result.message}")
    return dict(intercept=float(result.x[0]), coef=result.x[1:].tolist(), mean=center.tolist(),
                scale=np.where(scale>1e-8,scale,1).tolist())


def public_record(r):
    return Public(**r["state"])


def cell(s, a):
    return f"{a}/{s.layout}/{s.tier}/{s.busy}/{int(s.low)}"


def fit_head(rows, target, style, penalty):
    rows = [r for r in rows if r.get(target) is not None and r["mature"]]
    if target in ("U","W"):
        rows=[r for r in rows if r.get("timing_oof") is not None]
    if target=="timely":
        rows = [r for r in rows if not fifo_probability(public_record(r),r["action"])[1]]
    if not rows:
        return None
    srows = [(public_record(r),r["action"]) for r in rows]
    x = [features(s,a) for s,a in srows]
    if target in ("U","W"):
        x=[v+[r["timing_oof"]] for v,r in zip(x,rows)]
    if style=="clock":
        x = [v[:2] for v in x]
    offsets = [logit(fifo_probability(s,a)[0]) if style=="residual" else 0. for s,a in srows]
    import numpy as np
    result=fit_logistic(x,[r[target] for r in rows],[1/r["inclusion"] for r in rows],penalty,np.asarray(offsets))
    result["uses_timely"]=target in ("U","W")
    return result


def head_score(head, s, a, style, target, timely=None):
    p, structural = fifo_probability(s,a)
    if target=="timely" and (structural or style=="fifo"):
        return p
    if head is None:
        return None
    x = features(s,a)
    if head.get("uses_timely"):
        if timely is None:
            return None
        x.append(timely)
    return predict(head,x[:2] if style=="clock" else x,logit(p) if style=="residual" else 0.)


def split_fold(rows,held_fold):
    train,held=[],[]
    for row in rows:
        (held if row["pool"]%FOLDS==held_fold else train).append(row)
    return train,held


def timing_fold(rows,outer,action,style):
    """Build stacking inputs using only the other pools for this outer fold."""
    train,held=split_fold(rows,outer)
    best=None
    for penalty in ((1.,) if style=="fifo" else L2):
        predictions={}
        error=0.
        for inner in range(FOLDS):
            if inner==outer:
                continue
            inner_train,inner_held=split_fold(train,inner)
            head=None if style=="fifo" else fit_head(inner_train,"timely",style,penalty)
            for r in inner_held:
                p=head_score(head,public_record(r),action,style,"timely")
                predictions[id(r)]=p
                if r["mature"] and r.get("timely") is not None:
                    error+=((p-r["timely"])**2 if p is not None else 1.)/r["inclusion"]
        if best is None or error<best[0]:
            best=error,penalty,predictions
    _,penalty,predictions=best
    outer_head=None if style=="fifo" else fit_head(train,"timely",style,penalty)
    return ([dict(r,timing_oof=predictions[id(r)]) for r in train],
            [dict(r,timing_oof=head_score(outer_head,public_record(r),action,style,"timely")) for r in held])


def paired_neighbor_costs(groups):
    """One estimate per alternative pair, matched on the branched request and then by pool."""
    from scipy.stats import t
    from statistics import stdev
    by_pair=defaultdict(lambda:defaultdict(list))
    for rows in groups.values():
        for first in rows:
            for second in rows:
                if first["action"]==second["action"]:
                    continue
                key=cell(public_record(first),first["action"])+"/"+second["action"]
                by_pair[key][first["world"]].append(first["neighbor_delta"]-second["neighbor_delta"])
    estimates={}
    for key,pools in by_pair.items():
        if len(pools)<4 or sum(map(len,pools.values()))<50:
            continue
        means=[mean(costs) for costs in pools.values()]
        point=mean(means)
        lower=point-float(t.ppf(.90,len(means)-1))*stdev(means)/math.sqrt(len(means))
        estimates[key]=dict(mean=point,lower=lower)
    return estimates


def estimate(rows,timing_style):
    # Fit happens only through the explicit production fit stage.
    require_model_rows(rows,"development")
    if timing_style not in TIMING:
        raise ValueError("fit requires one registered timing family and development rows")
    by_action = defaultdict(list)
    for row in rows:
        if row["s1"]:
            by_action[row["action"]].append(dict(row))
    heads, supports, means, cv = {}, {}, {}, []
    for a, group in by_action.items():
        pool_ids = defaultdict(set)
        ids = defaultdict(set)
        neighbors = defaultdict(list)
        for r in group:
            if r["mature"]:
                key = cell(public_record(r),a)
                pool_ids[key].add(r["world"])
                ids[key].add((r["world"],r["request"]))
                neighbors[key].append((r["neighbor_delta"],1/r["inclusion"]))
        for key in ids:
            data = neighbors[key]
            supports[key] = [len(pool_ids[key]),len(ids[key]),sum(x*w for x,w in data)/sum(w for x,w in data)]
        counts=defaultdict(lambda:[0.,0.,0.])
        for r in group:
            if r["mature"]:
                acc=counts[cell(public_record(r),a)]
                w=1/r["inclusion"]
                for n,v in enumerate((1,r["B"],r["A"])):
                    acc[n]+=v*w
        means.update({k:{"B":b/n,"A":ap/n} for k,(n,b,ap) in counts.items()})
        heads[a] = {}
        folds={i:timing_fold(group,i,a,timing_style) for i in range(FOLDS)}
        oof={(r["world"],r["request"]):r["timing_oof"] for _,held in folds.values() for r in held}
        for r in group:
            r["timing_oof"]=oof[r["world"],r["request"]]
        for target in ("timely","U","W","shortage","denied","feasible","changes_next"):
            styles = (timing_style,) if target=="timely" else ("direct",)
            options = []
            for style in styles:
                for penalty in ((1.,) if style=="fifo" else L2):
                    bins = [[0,0.,0.,0.] for _ in range(10)]
                    loss = weight = 0
                    for fold in range(FOLDS):
                        train,held=folds[fold]
                        head = None if style=="fifo" else fit_head(train,target,style,penalty)
                        for r in held:
                            if not r["mature"] or r.get(target) is None:
                                continue
                            prob = head_score(head,public_record(r),a,style,target,r.get("timing_oof"))
                            if prob is None:
                                continue
                            w = 1/r["inclusion"]
                            loss += w*(r[target]-prob)**2
                            weight += w
                            b = bins[min(9,int(10*prob))]
                            b[0] += 1
                            b[1] += w*prob
                            b[2] += w*r[target]
                            b[3] += w
                    score = loss/weight if weight else None
                    cv.append(dict(action=a,target=target,style=style,l2=penalty,brier=score,
                                   weight=weight,bins=bins,immature=sum(not r["mature"] for r in group)))
                    if score is not None and sum(b[0] for b in bins)==sum(r["mature"] and r.get(target) is not None for r in group):
                        options.append((score,len(options),style,penalty))
            if options:
                _,_,style,penalty = min(options,key=lambda x:x[:2])
                heads[a][target] = dict(style=style,head=None if style=="fifo" else fit_head(group,target,style,penalty))
    # Each request contributes its truth once even when it has several legal branches.
    observed={}
    for r in rows:
        if r["mature"]:
            observed.setdefault((r["world"],r["request"]),r)
    priors={}
    for keyfn in (lambda s:str(s.tier),lambda s:f"{s.tier}/{s.busy}"):
        groups=defaultdict(list)
        for r in observed.values():
            groups[keyfn(public_record(r))].append(r)
        for key,group in groups.items():
            parent=priors.get(key.split("/")[0],{}).get("shortage",.5)
            weights=[1/r["inclusion"] for r in group]
            priors[key]=dict(n=len(group),shortage=(2*parent+sum(w*r["shortage"] for r,w in zip(group,weights)))/(2+sum(weights)),
                 approval_given_budget=(1+sum(w*r["feasible"] for r,w in zip(group,weights)))/
                                       (2+sum(w*(1-r["shortage"]) for r,w in zip(group,weights))))
    matched=defaultdict(list)
    for r in rows:
        if r["s1"] and r["mature"]:
            matched[r["world"],r["request"]].append(r)
    result = dict(timing_family=timing_style,heads=heads,support=supports,means=means,priors=priors,
                  neighbor_pairs=paired_neighbor_costs(matched),weights=[0,0],conservative=True,lower={},cv=cv)
    result["development_id"] = fingerprint(result)
    return result


class ScoreModel:
    def __init__(self, data):
        self.data = data

    def value(self,s,a,target):
        if target=="timely":
            p,structural=fifo_probability(s,a)
            if structural:
                return p
        if target in ("B","A") and cell(s,a) in self.data.get("means",{}):
            return self.data["means"][cell(s,a)][target]
        spec = self.data["heads"].get(a,{}).get(target)
        if not spec:
            return None
        timely=self.value(s,a,"timely") if target in ("U","W") else None
        p=head_score(spec["head"],s,a,spec["style"],target,timely)
        adjustment=self.data.get("calibration",{}).get(a+"/"+target,0.)
        if adjustment==0.:
            return p
        return recalibrated(p,adjustment,target=="timely" and fifo_probability(s,a)[1])

    def risk_edges(self,s,actions,base,risk_range):
        if risk_range[0] is None or "execute" not in actions or base not in actions:
            return None
        gains=self.gains(s,actions,base)
        if "execute" not in gains:
            return None
        prior=self.data.get("priors",{}).get(f"{s.tier}/{s.busy}",{})
        conditional=float(s.approval) if s.approval>=0 else prior.get("approval_given_budget")
        u,w=(self.value(s,"execute",k) for k in ("U","W"))
        if conditional is None or u is None or w is None:
            return None
        winners=[]
        lw,lu=self.data["weights"]
        for shortage in risk_range:
            score=dict(gains)
            feasible=(1-shortage)*conditional
            score["execute"]+=(6+lu)*(feasible-u)-(18+lw)*(1-feasible-w)
            winners.append(max(score,key=lambda a:(score[a],a==base)))
        return winners

    def gains(self,s,actions,base,neighbor=False):
        values = {}
        for a in dict.fromkeys([*actions,base]):
            support = self.data["support"].get(cell(s,a),(0,0,0))
            if support[0]<4 or support[1]<50:
                continue
            predicted = [self.value(s,a,k) for k in ("U","W","B","A")]
            if any(v is None for v in predicted):
                continue
            u,w,b,ap = predicted
            lw,lu = self.data["weights"]
            values[a] = (6+lu)*u-(18+lw)*w-.32*b-.48*ap-(support[2] if neighbor else 0)
        if base not in values:
            return {}
        return {a:v-values[base] for a,v in values.items() if a in actions}

    def choose(self,s,actions,base,neighbor=False):
        gains = self.gains(s,actions,base,neighbor)
        best = base
        for a in actions:
            offset = self.data["lower"].get(f"{cell(s,a)}/{base}")
            if a not in gains or self.data["conservative"] and (offset is None or gains[a]+offset<=0):
                continue
            if gains[a]>gains.get(best,0):
                best=a
        return best

    def with_neighbors(self,s,actions,base,direct):
        if direct not in PAID:
            return direct
        target=self.gains(s,actions,base)
        if direct not in target:
            return direct
        best,best_gain=direct,0.
        for a in actions:
            if a not in target or a==direct:
                continue
            paired=self.data.get("neighbor_pairs",{}).get(cell(s,direct)+"/"+a)
            delta=target[a]-target[direct]
            if paired is None or paired["lower"]<=0:
                continue
            offset=self.data["lower"].get(cell(s,a)+"/"+direct) if self.data["conservative"] else 0.
            if offset is None or delta+paired["lower"]+min(0,offset)<=0:
                continue
            gain=delta+paired["mean"]
            if gain>best_gain:
                best,best_gain=a,gain
        return best


def calibrate(data, rows):
    import numpy as np
    from scipy.optimize import brentq
    require_model_rows(rows,"calibration")
    data=dict(data,calibration={})
    raw=ScoreModel(data)
    prior_scores=defaultdict(list)
    for a in data["heads"]:
        for target in ("timely","shortage","denied","feasible","changes_next"):
            samples=[]
            for r in rows:
                if not r["s1"] or r["action"]!=a or not r["mature"] or r.get(target) is None:
                    continue
                s=public_record(r)
                p=raw.value(s,a,target)
                if target=="shortage":
                    for stratum in (str(s.tier),f"{s.tier}/{s.busy}"):
                        if stratum in data.get("priors",{}):
                            prior_scores[stratum].append((data["priors"][stratum]["shortage"]-r[target])**2)
                if p is not None and not (target=="timely" and fifo_probability(s,a)[1]):
                    samples.append((p,r[target],1/r["inclusion"],r["world"]))
            if len(samples)>=50 and len({x[3] for x in samples})>=4:
                def residual(delta):
                    return delta+sum(w*(recalibrated(p,delta)-y) for p,y,w,_ in samples)
                data["calibration"][a+"/"+target]=float(brentq(residual,-40,40))
    data["risk_prior_calibration_brier"]={k:mean(v) for k,v in prior_scores.items()}
    # Calibration observes only the action taken. Estimate action-wise errors
    # on held-out pools, then pair cell errors within pools for the lower bound.
    variants={}
    for lw,lu in WEIGHTS:
        residual=defaultdict(lambda:defaultdict(list))
        for r in rows:
            if not r["mature"] or not r["s1"] or r["followup"]!="load_router":
                continue
            s,a=public_record(r),r["action"]
            values=[raw.value(s,a,k) for k in ("U","W","B","A")]
            if any(v is None for v in values):
                continue
            observed=[r[k] for k in ("U","W","B","A")]
            diff=sum(k*(y-v) for k,y,v in zip((6+lu,-18-lw,-.32,-.48),observed,values))
            residual[cell(s,a)][r["world"]].append((diff,1/r["inclusion"]))
        lower={}
        from .design import seed
        rng=np.random.default_rng(seed("calibration",0,0,"resampling"))
        for k,by_pool in residual.items():
            action,stratum=k.split("/",1)
            for base in ("execute","defer","wait","budget","approval"):
                other=residual.get(base+"/"+stratum,{})
                pools=sorted(by_pool.keys() & other.keys())
                if len(pools)<4:
                    continue
                def avg(v):
                    return sum(x*w for x,w in v)/sum(w for _,w in v)
                differences=np.array([avg(by_pool[p])-avg(other[p]) for p in pools])
                lower[k+"/"+base]=float(np.quantile(rng.choice(differences,(512,len(pools))).mean(axis=1),.10))
        for conservative in (True,False):
            name=f"w{lw}-u{lu}-"+("lower" if conservative else "point")
            variants[name]=dict(weights=[lw,lu],lower=lower,conservative=conservative)
    data["model_id"]=fingerprint({k:v for k,v in data.items() if k!="model_id"})
    return data,variants


def variant(data,choice):
    result=dict(data,**choice)
    result["model_id"]=fingerprint({k:v for k,v in result.items() if k!="model_id"})
    return result


def restore(data):
    if data["model_id"]!=fingerprint({k:v for k,v in data.items() if k!="model_id"}):
        raise ValueError("model coefficients or calibration identity changed")
    return ScoreModel(data)
