"""Decision-time evidence and validation for the registered public schemas."""
from dataclasses import asdict, dataclass, fields
from math import isfinite

ACTIONS = ("execute", "defer", "wait", "budget", "approval")
PAID = ("budget", "approval")
WARNINGS = ("not_checked", "no_warning", "clear", "alert")
PAID_STATES = ("not_requested", "dispatch_unknown", "not_yet_arrived", "no_usable_response", "clear", "negative")


def legal(age, opened, tried):
    if not opened:
        return ("defer",)
    result = ["execute", "defer"]
    if age <= 2:
        result.extend(a for i, a in enumerate(PAID) if not tried & (1 << i))
    if age < 4:
        result.append("wait")
    return tuple(result)


def vector(actions, choice):
    if choice not in actions:
        raise ValueError(f"inadmissible action {choice}")
    return tuple(float(a == choice) for a in actions)


def check_vector(actions, actual, expected, chosen, propensity):
    if (len(actions) != len(actual) or len(actual) != len(expected) or chosen not in actions or
            any(type(v) not in (float, int) or not isfinite(v) or v < 0 or v > 1 or abs(v-e)>1e-12
                for v, e in zip(actual, expected)) or abs(sum(actual)-1)>1e-12 or
            actual[actions.index(chosen)] != propensity or propensity <= 0):
        raise ValueError("F09 incompatible action probabilities")


@dataclass(frozen=True)
class Evidence:
    source: str
    field: str
    value: int
    request: int
    version: int
    event: int
    available: int
    sequence: int
    valid: bool = True
    effective_from: int | None = None
    effective_until: int | None = None


def accepted(e, request, version, t, opened):
    return (opened and e.valid and e.request == request and e.version == version and
            e.field in PAID and e.value in (0, 1) and e.event <= e.available <= t and
            (e.source=="cached" or e.source in ("budget_push","budget_paid","approval_paid","approval_denial")
             and e.source.startswith(e.field+"_")) and (e.source!="approval_denial" or e.value==0) and
            (e.effective_from is None or type(e.effective_from) is int and e.effective_from<=t) and
            (e.effective_until is None or type(e.effective_until) is int and t<e.effective_until))


def evidence_value(events, request, version, field, t, opened):
    values = {e.value for e in events if e.field == field and accepted(e, request, version, t, opened)}
    return next(iter(values)) if len(values) == 1 else -1


@dataclass(frozen=True)
class Public:
    request: int
    version: int
    step: int
    t: int
    age: int
    layout: int
    tier: int
    busy: int
    low: bool
    open: bool
    budget: int
    approval: int
    pending: bool
    tried: int
    strict: bool
    denial: bool
    warning: str
    paid: tuple
    waiting: int
    workers: int
    min_remaining: tuple
    past_services: tuple
    published: int
    short: int
    evidence: tuple
    subscribed: bool = False
    history_window: tuple = ()
    verified_only: bool = False
    protected_ahead: int = 0
    min_service: int = 1
    protected_draw_used: bool = False

    @property
    def actions(self):
        return legal(self.age, self.open, self.tried)

    def record(self):
        return asdict(self)


def check_public(record, version="integrated-v2"):
    if version=="integrated-v1" and "protected_draw_used" not in record:
        record=dict(record,protected_draw_used=False)
    elif version not in ("integrated-v2","integrated-v3"):
        raise ValueError("F11 unknown public schema")
    if set(record) != {f.name for f in fields(Public)}:
        raise ValueError("F11 unknown public schema")
    for name in ("low", "open", "pending", "strict", "denial", "subscribed","verified_only","protected_draw_used"):
        if type(record[name]) is not bool:
            raise ValueError("F11 nonboolean public flag")
    for name in ("request","version","step","t","age","layout","tier","busy","budget","approval","tried",
                 "waiting","workers","published","short","protected_ahead","min_service"):
        if type(record[name]) is not int:
            raise ValueError("F11 noninteger public field")
    if (any(type(record[k]) not in (list,tuple) for k in ("paid","min_remaining","past_services","history_window","evidence")) or
            record["version"]!=1 or record["request"]<0 or record["min_service"]<1 or not 0<=record["protected_ahead"]<=record["waiting"] or
            not 0<=record["short"]<=record["published"] or
            not 0 <= record["age"] <= 4 or record["step"] < 0 or record["step"] > record["age"] or
            record["t"] < record["age"] or record["warning"] not in WARNINGS or
            record["tier"] not in (0,1) or record["busy"] not in (0,1) or record["layout"] not in (0,1,2) or
            record["budget"] not in (-1,0,1) or record["approval"] not in (-1,0,1) or
            record["tried"] not in range(4) or len(record["paid"]) != 2 or
            any(s not in PAID_STATES for s in record["paid"]) or record["workers"] < 1 or
            len(record["min_remaining"]) != record["workers"] or
            any(type(v) is not int or v < 0 for v in record["min_remaining"]) or
            any(type(v) is not int or v < 1 for v in record["past_services"]) or
            len(record["history_window"])>24 or any(type(v) is not int or v not in (0,1) for v in record["history_window"])):
        raise ValueError("F11 invalid public state")
    seq = -1
    available = None
    facts = {"budget":set(),"approval":set()}
    for row in record["evidence"]:
        if set(row) != {f.name for f in fields(Evidence)}:
            raise ValueError("F11 nested evidence field")
        e = Evidence(**row)
        if (e.source not in ("cached", "budget_push", "budget_paid", "approval_paid","approval_denial") or
                e.source!="cached" and not e.source.startswith(e.field+"_") or
                any(type(getattr(e,k)) is not int for k in ("request","version","event","available","sequence","value"))
                or type(e.valid) is not bool or e.available>record["t"]
                or not accepted(e,record["request"],record["version"],e.available,True)
                or e.sequence <= seq or available is not None and e.available < available):
            raise ValueError("F11 observation scope/order/time")
        seq = e.sequence
        available = e.available
        if accepted(e,record["request"],record["version"],record["t"],True):
            facts[e.field].add(e.value)
    for field,values in facts.items():
        observed=next(iter(values)) if len(values)==1 else -1
        if record[field]!=observed:
            raise ValueError("F11 public fact cannot be reconstructed from released evidence")


def historical_shared(row):
    s = row["state"]
    engine = row["engine"]
    natural = ("age layout tier busy open budget approval pending_push tried strict denial_visible "
               "budget_paid approval_paid warning published unack_quota").split()
    if (row["step"] != row["state_version"] or type(row["step"]) is not int or
            type(row["decided_at"]) is not int or row["decided_at"] < row["step"] or row["step"] < 0):
        raise ValueError("F11 invalid decision clock")
    if engine == "natural":
        if set(s) != set(natural) or row["policy_version"] not in {
                "shared-v1/"+a for a in ("rule","first_receipt","learned_2","fixed_low","fixed_high","adaptive")}:
            raise ValueError("F11 natural state schema")
        if (any(type(s[k]) is not int for k in natural[:11]+["published"]) or s["age"] not in range(5) or
                s["layout"] not in range(3) or s["tried"] not in range(4) or
                any(s[k] not in (0,1) for k in ("tier","busy","open","pending_push","strict","denial_visible")) or
                any(s[k] not in (-1,0,1) for k in PAID) or s["published"] < 0 or
                s["warning"] not in WARNINGS or any(s[k+"_paid"] not in PAID_STATES for k in PAID) or
                s["unack_quota"] not in (None, 1/6, .5, .75) or not row["step"] <= s["age"] <= row["decided_at"]):
            raise ValueError("F11 natural state type or time")
    elif engine == "matched":
        if (set(s) != {"published","expert_left"} or type(s["published"]) is not int or s["published"] < 0 or
                type(s["expert_left"]) is not list or len(s["expert_left"]) != 4 or
                any(type(p) not in (int,float) or not 0 <= p <= 1 for p in s["expert_left"]) or
                row["policy_version"] not in {"shared-v1/"+a for a in ("uniform","memory48","signed_guard")}):
            raise ValueError("F11 matched state schema")
    else:
        raise ValueError("F11 unknown engine")


def loss_cents(useful, wrong, feasible, budget, approval, extra=0):
    return 1800*wrong + 600*(feasible-useful) + 32*budget + 48*approval + extra

