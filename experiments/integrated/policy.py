"""Frozen table policies and public low-traffic interventions."""
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from .contracts import ACTIONS, PAID, vector
from .design import CONTROLS

ROOT = Path(__file__).resolve().parents[2]
TABLE_PATH = ROOT / "references/G4_Shared_Queue_Confirmation/output/action_table.txt"


@lru_cache(maxsize=1)
def action_table():
    return tuple(tuple(map(int, line.split())) for line in TABLE_PATH.read_text().splitlines())


def lookup(s):
    k = s.layout
    for width, value in ((2,s.tier),(2,s.busy),(2,s.pending),(5,s.age),(3,s.budget+1),
                         (3,s.approval+1),(4,s.tried)):
        k = k*width+value
    return action_table()[k]


@dataclass(frozen=True)
class Choice:
    move: str
    early: bool = False
    strict: bool = False
    quota: float = 0
    silent: bool = False
    side: bool = False

    def probabilities(self, actions, protected_draw_used=False):
        if self.silent:
            cases=self.cases(protected_draw_used)
            return tuple(sum(p for move,_,p in cases if move==a) for a in actions)
        return vector(actions, self.move)

    def cases(self,protected_draw_used):
        if not self.silent:
            return ((self.move,False,1.),)
        if protected_draw_used:
            q=(self.quota-1/6)/(1-1/6)
            return (("budget",False,q),("execute",False,1-q))
        return (("budget",True,1/6),("budget",False,self.quota-1/6),("execute",False,1-self.quota))


def effective(arm, s):
    return ("fixed_low" if s.low else "learned_2") if arm == "load_router" else arm


def needs_warning(s, arm):
    arm = effective(arm,s)
    if not s.open or s.strict or arm not in ("fixed_low","fixed_high","adaptive"):
        return False
    _, first, learned, _, alarm = lookup(s)
    high = bool(s.tier and s.busy)
    run = (learned if high else first) == 0
    if not run or (s.denial and s.budget==1 and s.approval<0) or (high and s.budget<0 and s.approval<0):
        return False
    return bool(high and alarm or s.tier and s.approval==1 and s.budget<0 and "budget" not in s.actions)


def frozen(s, arm, quota=None):
    arm = effective(arm, s)
    if not s.open:
        return Choice("defer")
    simple, first, learned, deadline, alarm = lookup(s)
    suite = arm in ("fixed_low","fixed_high","adaptive")
    high = bool(s.tier and s.busy)
    index = simple if arm=="rule" else learned if arm=="learned_2" or suite and high else first
    move = ACTIONS[index]
    early = bool((arm == "first_receipt" or suite and not high) and deadline)
    if s.strict:
        return Choice("execute" if s.budget==1 else "defer", early)
    if suite:
        if move=="execute" and ((s.denial and s.budget==1 and s.approval<0) or
                                (high and s.budget<0 and s.approval<0)):
            move = "defer"
        elif high and alarm and move=="execute":
            if s.warning=="not_checked":
                return None
            if s.warning=="alert":
                return Choice("budget", early, True)
            if s.warning=="no_warning":
                q = {"fixed_low":1/6, "fixed_high":.75, "adaptive":quota}[arm]
                if q is None:
                    return None
                return Choice("budget" if q>.5 else "execute", early, True, q, True)
        elif s.tier and move=="execute" and s.approval==1 and s.budget<0 and "budget" not in s.actions:
            if s.warning=="not_checked":
                return None
            if s.warning=="alert":
                move = "defer"
        elif high and move=="wait" and s.approval==1 and s.budget<0 and s.pending and "budget" in s.actions:
            return Choice("budget", True)
    side = suite and high and move=="budget" and s.layout==2 and not s.subscribed and s.budget<0 and s.approval<0 and s.tried==2
    return Choice(move, early, side=side)


def recommendations(s, actual, quota):
    rec = {}
    for arm in CONTROLS:
        q = quota if effective(arm,s) == effective(actual,s) else None
        choice = frozen(s,arm,q)
        rec[arm] = None if choice is None else choice.probabilities(s.actions,s.protected_draw_used)
    return rec


def mark_reasons(s, rec):
    if not s.low or not s.open or s.denial or 0 in (s.budget,s.approval) or s.strict:
        return ()
    narrow = s.approval==1 and s.budget<0 and s.warning=="no_warning"
    modes = {s.actions[max(range(len(p)),key=p.__getitem__)] for p in rec.values() if p is not None}
    return tuple(name for name,active in (("silent_approved",narrow),
                 ("disagreement",min(s.budget,s.approval)<0 and len(modes)>1),
                 ("last_paid_with_subscription",s.age==2 and s.pending and any(a in s.actions for a in PAID))) if active)


def marks(s, rec):
    reasons=mark_reasons(s,rec)
    return "silent_approved" in reasons,bool(reasons)


def lower_finish(s, kind):
    if kind not in PAID:
        raise ValueError("unknown service")
    return s.t + earliest_duration(s.min_remaining,s.protected_ahead,s.min_service)


def earliest_duration(remaining, mandatory, minimum=1):
    import heapq
    free=list(remaining)
    heapq.heapify(free)
    for _ in range(mandatory):
        heapq.heapreplace(free,free[0]+minimum)
    return free[0]+minimum


def pick(s, fallback, p, marked, model, q, protected, blocked=()):
    allowed = [a for a in s.actions if a not in blocked]
    original = fallback if fallback in allowed else ("wait" if "wait" in allowed else "defer")
    if protected:
        return "budget", False
    if not s.open or (p != "P0" and s.low and (s.denial or 0 in (s.budget,s.approval))):
        return "defer", False
    eligible = marked[0] if p in ("P1","P3") else marked[1]
    direct,strict=original,False
    if eligible and p in ("P1","P2"):
        if s.pending and s.age<2 and "budget" in allowed:
            direct="wait"
        elif s.budget < 0 and "budget" in allowed:
            direct,strict="budget",True
    elif model and p in ("P3","P4") and eligible:
        direct=model.choose(s,allowed,original)
    if model and q==4 and direct in PAID:
        adjusted=model.with_neighbors(s,allowed,original,direct)
        return adjusted,strict and adjusted==direct
    return direct,strict


def intervene(s, fallback, p, marked, model, q, protected, omit=True):
    blocked = set()
    while True:
        action, strict = pick(s, fallback, p, marked, model, q, protected, blocked)
        if (protected or not omit or q < 3 or action not in PAID or
                lower_finish(s,action) <= s.t + 4-s.age):
            return action, strict, tuple(sorted(blocked))
        blocked.add(action)


def redecide(regular_wake, enabled, fresh_signature, open_slot, possible):
    return bool(enabled and not regular_wake and fresh_signature and open_slot and possible)

