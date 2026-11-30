"""Independent matched simulation. All query costs use the parent's cents scale."""
import argparse
import hashlib
import json
import sys
from functools import cache
from pathlib import Path
from random import Random

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "reference"))
from campaign import (APPROVAL, BUDGET, CFG, COST, DEFER, H, LAYOUTS, QUERIES,
                      RUN, TERMINALS, WAIT, PublicState, World, advance, candidates,
                      make_world, settle, simple_rule, terminal)
from planning import Model, Policies

SPEC = json.loads((ROOT / "protocol.json").read_text())
MODELS = Policies(Model(**json.loads((ROOT / "reference/learned_model.json").read_text())))
ARMS = SPEC["arms"]
METRICS = ("loss_cents", "useful", "wrong", "queries", "fees_cents", "terminal_minute", "expired_miss")
ALARM_ARMS = ("learned_2", "defer_on_alert", "verify_keep", "verify_forget")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_inputs():
    assert digest(ROOT / "protocol.json") == (ROOT / "protocol.sha256").read_text().split()[0]
    for name, expected in SPEC["reference_sha256"].items():
        assert digest(ROOT / "reference" / name) == expected
    assert tuple(SPEC["sample"]["layouts"]) == LAYOUTS


@cache
def prune_here(s):
    return (s.tier == 0 and s.slot_open and s.budget < 0 and s.approval < 0
            and not s.pending and s.tried & 1 and simple_rule(s) == APPROVAL)


@cache
def deadline_here(s):
    return (s.tier == 0 and s.busy == 1 and s.slot_open and s.time == H - 2
            and s.approval == 1 and s.budget < 0 and s.pending
            and BUDGET in candidates(s) and simple_rule(s) == WAIT)


@cache
def alarm_here(s):
    return (s.tier == 1 and s.busy == 1 and s.slot_open and s.approval == 1
            and s.budget < 0 and not s.pending and BUDGET in candidates(s)
            and MODELS.action("learned_2", s) == RUN)


@cache
def action(arm, s):
    if arm == "learned_2":
        return MODELS.action(arm, s)
    if arm != "rule" and prune_here(s):
        return DEFER
    if arm in ("blocking", "first_receipt") and deadline_here(s):
        return BUDGET
    return simple_rule(s)


def first_public_receipt(s, end_state, receipts):
    # Evaluate only the available prefix. A closure at the same tick takes priority.
    for t in range(s.time + 1, end_state.time):
        arrivals = [r for r in receipts if r["available_at"] == t]
        if any(r["source"] == "slot_closed" for r in arrivals):
            return end_state
        for r in arrivals:
            if r["source"] == "budget_push":
                return s._replace(time=t, pending=False, budget=r["value"], tried=s.tried | 1)
    return end_state


def outcome(s, a, world, n=0, fees=0):
    z = settle(s, a, world)
    return (fees + z["task_loss_cents"], z["useful"], z["wrong"], n, fees,
            s.time, z["expired_miss"])


def run(arm, world):
    s = world.initial
    n = fees = 0
    pruned = at_deadline = False
    while True:
        a = action(arm, s)
        pruned = pruned or bool(prune_here(s))
        at_deadline = at_deadline or deadline_here(s)
        if a in TERMINALS:
            return outcome(s, a, world, n, fees), pruned, at_deadline, s
        y, events = advance(s, a, world)
        if arm == "first_receipt" and deadline_here(s):
            y = first_public_receipt(s, y, events)
        n += int(a in QUERIES)
        fees += COST.get(a, 0)
        s = y


def alert_options(s, world):
    assert alarm_here(s)
    y, _ = advance(s, BUDGET, world)
    keep = RUN if y.slot_open and y.budget == 1 else DEFER
    fees = COST[BUDGET]
    return np.array([outcome(s, RUN, world), outcome(s, DEFER, world),
                     outcome(y, keep, world, 1, fees),
                     outcome(y, terminal(y), world, 1, fees)], dtype=np.int16)


def conditional_world(s, rng):
    # For these states the budget is unobserved and independent of the path
    # conditional on tier. The geometric hazards reset after surviving to s.time.
    def next_event(p):
        for t in range(s.time + 1, H + 1):
            if rng.random() < p:
                return t
        return H + 1

    bit = int(rng.random() < CFG["bit_positive"][s.tier][0])
    expiry = next_event(CFG["slot_expiry_hazard"][s.busy])
    push = next_event(CFG["push_arrival_hazard"][s.busy]) if s.pending else H + 1
    services = []
    for _ in range(H - 1):
        row = []
        for i in range(len(QUERIES)):
            ok = rng.random() < CFG["lookup_success"][s.busy][i]
            p = CFG["fast_given_success" if ok else "fast_given_failure"][s.busy][i]
            row.append((ok, 1 if rng.random() < p else 2))
        services.append(tuple(row))
    return World(s, (bit, 1), expiry, push, tuple(services))


def natural(dest):
    spec = SPEC["sample"]
    rng = Random(spec["seed"])
    signal_rng = Random(SPEC["alarm"]["natural_seed"])
    k = spec["per_layout"]
    size = k * len(LAYOUTS)
    records = np.empty((size, len(ARMS), len(METRICS)), dtype=np.int16)
    triggered = np.zeros((size, 2), dtype=np.bool_)
    alarm_indices, clocks, truth, options, draws = [], [], [], [], []
    for g, layout in enumerate(LAYOUTS):
        for j in range(k):
            idx = g * k + j
            world = make_world(rng, layout)
            u = (signal_rng.random(), signal_rng.random())
            for i, arm in enumerate(ARMS):
                vals, prune, gate, state = run(arm, world)
                records[idx, i] = vals
                if arm == "rule":
                    triggered[idx] = (prune, gate)
                if arm == "learned_2" and alarm_here(state):
                    alarm_indices.append(idx)
                    clocks.append(state.time)
                    truth.append(world.bits[0])
                    options.append(alert_options(state, world))
                    draws.append(u)
    np.savez_compressed(dest / "natural.npz", records=records, triggered=triggered,
                        indices=np.array(alarm_indices), times=np.array(clocks), good=np.array(truth),
                        options=np.array(options), draws=np.array(draws), arms=ARMS, metrics=METRICS)


def enriched(dest):
    ds = SPEC["deadline"]
    rng = Random(ds["seed"])
    s = PublicState("one_missing", 0, 1, True, H-2, True, -1, 1, 0)
    arms = ("rule", "blocking", "first_receipt")
    records = np.empty((ds["conditional_requests"], len(arms), len(METRICS)), dtype=np.int16)
    for i in range(len(records)):
        world = conditional_world(s, rng)
        for j, a in enumerate(arms):
            records[i, j] = run(a, world)[0]
    np.savez_compressed(dest / "deadline.npz", records=records, arms=arms, metrics=METRICS)

    alarm = SPEC["alarm"]
    rng = Random(alarm["conditional_seed"])
    # All eligible start times allow the 1/2-minute lookup, and the exposure,
    # budget prior and survival law are the same. Report relative terminal clocks.
    s = PublicState("one_missing", 1, 1, False, 0, True, -1, 1, 0)
    n = alarm["conditional_requests"]
    opts = np.empty((n, len(ALARM_ARMS), len(METRICS)), dtype=np.int16)
    good = np.empty(n, dtype=bool)
    draws = np.empty((n, 2))
    for i in range(n):
        world = conditional_world(s, rng)
        good[i] = world.bits[0]
        draws[i] = rng.random(), rng.random()
        opts[i] = alert_options(s, world)
    np.savez_compressed(dest / "alarm_conditional.npz", options=opts, good=good, draws=draws,
                        arms=ALARM_ARMS, metrics=METRICS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    check_inputs()
    args.out.mkdir(parents=True, exist_ok=False)
    natural(args.out)
    enriched(args.out)
