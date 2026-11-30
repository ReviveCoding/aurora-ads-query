"""Public task contract and fixed reference executor. Time is in simulated minutes."""

from dataclasses import dataclass
from functools import cache
import json
from pathlib import Path
from random import Random
from typing import NamedTuple


CFG = json.loads(Path(__file__).with_name("protocol.json").read_text())
BUDGET, APPROVAL = "budget", "approval"
QUERIES = (BUDGET, APPROVAL)
RUN, DEFER, WAIT = "execute", "defer", "wait"
TERMINALS = (RUN, DEFER)
H = CFG["horizon"]
COST = CFG["query_cost_cents"]
MISS = CFG["missed_value_cents"]
WRONG = CFG["wrong_execution_cents"]
LAYOUTS = tuple(CFG["layouts"])


class PublicState(NamedTuple):
    layout: str
    tier: int
    busy: int
    pending: bool
    time: int
    slot_open: bool
    budget: int
    approval: int
    tried: int

    def value(self, q):
        return self.budget if q == BUDGET else self.approval


@cache
def candidates(s):
    if not s.slot_open:
        return (DEFER,)
    items = [RUN, DEFER]
    if s.time <= H - 2:
        items.extend(q for i, q in enumerate(QUERIES) if not (s.tried & (1 << i)))
    if s.time < H:
        items.append(WAIT)
    return tuple(items)


@cache
def readiness(s):
    priors = CFG["bit_positive"][s.tier]
    b = priors[0] if s.budget < 0 else s.budget
    a = priors[1] if s.approval < 0 else s.approval
    return b * a


@cache
def terminal(s):
    p = readiness(s)
    if s.slot_open and (1 - p) * WRONG < p * MISS:
        return RUN
    return DEFER


@cache
def stop_loss(s):
    p = readiness(s)
    return (1 - p) * WRONG if terminal(s) == RUN else p * MISS


@cache
def simple_rule(s):
    """Check missing receipts, stop on negative evidence, use a subscribed push."""
    actions = candidates(s)
    if not s.slot_open or 0 in (s.budget, s.approval):
        return terminal(s)
    for q in QUERIES:
        if s.value(q) < 0 and q in actions and not (q == BUDGET and s.pending):
            return q
    if s.budget < 0 and s.pending and WAIT in actions:
        return WAIT
    return terminal(s)


@dataclass(frozen=True)
class World:
    """Private exogenous tape. No policy method accepts this type or a world id."""
    initial: PublicState
    bits: tuple
    expires_at: int
    push_at: int
    services: tuple


def hazard_time(rng, probability):
    for t in range(1, H + 1):
        if rng.random() < probability:
            return t
    return H + 1


def make_world(rng: Random, layout):
    tier = int(rng.random() < CFG["tier_prob_repeat"])
    busy = int(rng.random() < CFG["load_prob_busy"])
    bits = tuple(int(rng.random() < p) for p in CFG["bit_positive"][tier])
    pending = rng.random() < CFG["pending_by_layout"][LAYOUTS.index(layout)]
    expires_at = hazard_time(rng, CFG["slot_expiry_hazard"][busy])
    push_at = hazard_time(rng, CFG["push_arrival_hazard"][busy]) if pending else H + 1
    services = []
    for t in range(H - 1):
        row = []
        for i in range(2):
            success = rng.random() < CFG["lookup_success"][busy][i]
            key = "fast_given_success" if success else "fast_given_failure"
            duration = 1 if rng.random() < CFG[key][busy][i] else 2
            row.append((success, duration))
        services.append(tuple(row))
    initial = PublicState(layout, tier, busy, pending, 0, True,
                          bits[0] if layout == "both_visible" else -1,
                          bits[1] if layout != "both_missing" else -1, 0)
    return World(initial, bits, expires_at, push_at, tuple(services))


def receipt(kind, value, event_at, available_at):
    return {"source": kind, "value": value, "event_at": event_at, "available_at": available_at}


def initial_receipts(s):
    result = [receipt("request_context", [s.layout, s.tier, s.busy, s.pending], 0, 0),
              receipt("slot_open", 1, 0, 0)]
    for q in QUERIES:
        if s.value(q) >= 0:
            result.append(receipt("cached_" + q, s.value(q), -1, 0))
    return result


def advance(s, action, world):
    if action not in candidates(s) or action in TERMINALS:
        raise ValueError("Illegal information action")
    values = [s.budget, s.approval]
    events = []
    duration = 1
    tried = s.tried
    if action in QUERIES:
        i = QUERIES.index(action)
        tried |= 1 << i
        success, duration = world.services[s.time][i]
        value = world.bits[i] if success else None
        events.append(receipt(action, value, s.time, s.time + duration))
        if success:
            values[i] = value
    end = s.time + duration
    got_push = s.pending and s.time < world.push_at <= end
    if got_push:
        events.append(receipt("budget_push", world.bits[0], 0, world.push_at))
        values[0] = world.bits[0]
    if s.time < world.expires_at <= end:
        events.append(receipt("slot_closed", 1, world.expires_at, world.expires_at))
    events.sort(key=lambda e: (e["available_at"], e["source"]))
    return PublicState(s.layout, s.tier, s.busy, s.pending and not got_push, end,
                       end < world.expires_at, *values, tried), events


def settle(s, action, world):
    if action not in TERMINALS or action not in candidates(s):
        raise ValueError("Illegal terminal decision")
    feasible = all(world.bits)
    success = action == RUN and feasible and s.slot_open
    wrong = action == RUN and not success
    unnecessary = action == DEFER and feasible and s.slot_open
    expired_miss = action == DEFER and feasible and not s.slot_open
    task_loss = WRONG * int(wrong) + MISS * int(unnecessary or expired_miss)
    return {"terminal_action": action, "useful": int(success), "wrong": int(wrong),
            "unnecessary_defer": int(unnecessary), "expired_miss": int(expired_miss),
            "task_loss_cents": task_loss, "terminal_at": s.time,
            "executed_at": s.time if action == RUN else None,
            "outcome_at": s.time + CFG["outcome_maturity"]}
