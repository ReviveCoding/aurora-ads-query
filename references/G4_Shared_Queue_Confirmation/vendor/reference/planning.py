"""Finite public-state lookahead. The learned model consumes observed behavior steps."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cache
from itertools import product

from campaign import (APPROVAL, BUDGET, CFG, COST, DEFER, LAYOUTS, QUERIES, RUN,
                      TERMINALS, WAIT, PublicState, candidates, simple_rule, stop_loss,
                      terminal)


def bernoulli(p):
    if p <= 0:
        return ((False, 1.0),)
    if p >= 1:
        return ((True, 1.0),)
    return ((False, 1.0 - p), (True, p))


def weights_for_bit(value, p, needed=True):
    if value >= 0 or not needed:
        return ((value, 1.0),)
    return tuple((int(bit), w) for bit, w in bernoulli(p))


@dataclass
class Model:
    bit_positive: list
    lookup_success: list
    fast_given_success: list
    fast_given_failure: list
    slot_expiry_hazard: list
    push_arrival_hazard: list

    @classmethod
    def exact(cls):
        return cls(**{name: CFG[name] for name in cls.__dataclass_fields__})


def mixed(response, timing):
    return Model(response.bit_positive, response.lookup_success,
                 timing.fast_given_success, timing.fast_given_failure,
                 timing.slot_expiry_hazard, timing.push_arrival_hazard)


class FitCounts:
    def __init__(self):
        self.positive = Counter()
        self.total = Counter()

    def record(self, cell, y, n=1):
        self.positive[cell] += y
        self.total[cell] += n

    def update(self, episode):
        for row in episode["steps"]:
            s = PublicState(*row["state"])
            action = row["chosen"]
            if action in TERMINALS:
                continue
            d = row["finished_at"] - s.time
            events = {r["source"]: r for r in row["receipts"]}
            if action in QUERIES:
                i = QUERIES.index(action)
                value = events[action]["value"]
                ok = value is not None
                self.record(("lookup_success", s.busy, i), int(ok))
                fast = "fast_given_success" if ok else "fast_given_failure"
                self.record((fast, s.busy, i), int(d == 1))
                if ok and s.value(action) < 0:
                    self.record(("bit_positive", s.tier, i), value)
            for name, source, exposed in (
                ("slot_expiry_hazard", "slot_closed", s.slot_open),
                ("push_arrival_hazard", "budget_push", s.pending),
            ):
                if exposed:
                    event = events.get(source)
                    at_risk = event["available_at"] - s.time if event else d
                    self.record((name, s.busy), int(event is not None), at_risk)

    def fit(self):
        def rate(*cell):
            return (self.positive[cell] + 1) / (self.total[cell] + 2)

        estimates = {}
        for name in Model.__dataclass_fields__:
            if name.endswith("hazard"):
                estimates[name] = [rate(name, load) for load in range(2)]
            else:
                estimates[name] = [[rate(name, group, i) for i in range(2)] for group in range(2)]
        return Model(**estimates)


def service_outcomes(m, s, action):
    if action == WAIT:
        return ((False, 1, 1.0),)
    i = QUERIES.index(action)
    rows = []
    for ok, p_ok in bernoulli(m.lookup_success[s.busy][i]):
        table = m.fast_given_success if ok else m.fast_given_failure
        for fast, p_time in bernoulli(table[s.busy][i]):
            rows.append((ok, 1 if fast else 2, p_ok * p_time))
    return rows


class Planner:
    def __init__(self, model):
        self.model = model

    @cache
    def transitions(self, s, action):
        if action not in candidates(s) or action in TERMINALS:
            raise ValueError("No transition for an inadmissible information action")
        m = self.model
        tried = s.tried | (1 << QUERIES.index(action)) if action in QUERIES else s.tried
        mass = defaultdict(float)
        for ok, delay, w_service in service_outcomes(m, s, action):
            p_close = 1 - (1 - m.slot_expiry_hazard[s.busy]) ** delay
            p_push = 1 - (1 - m.push_arrival_hazard[s.busy]) ** delay if s.pending else 0.0
            for (closed, wc), (push, wp) in product(bernoulli(p_close), bernoulli(p_push)):
                see_b = push or (ok and action == BUDGET)
                see_a = ok and action == APPROVAL
                b_options = weights_for_bit(s.budget, m.bit_positive[s.tier][0], see_b)
                a_options = weights_for_bit(s.approval, m.bit_positive[s.tier][1], see_a)
                for (b, wb), (a, wa) in product(b_options, a_options):
                    nxt = PublicState(s.layout, s.tier, s.busy, s.pending and not push,
                                      s.time + delay, not closed, b, a, tried)
                    mass[nxt] += w_service * wc * wp * wb * wa
        if abs(sum(mass.values()) - 1) > 1e-10:
            raise ArithmeticError("Transition mass does not sum to one")
        return tuple(mass.items())

    @cache
    def best(self, s, depth):
        best_action, loss = terminal(s), stop_loss(s)
        if depth == 0:
            return best_action, loss
        for action in candidates(s):
            if action in TERMINALS:
                continue
            expected = COST.get(action, 0) + sum(
                w * self.best(nxt, depth - 1)[1] for nxt, w in self.transitions(s, action)
            )
            if expected < loss - 1e-9:
                best_action, loss = action, expected
        return best_action, loss


class Policies:
    def __init__(self, learned):
        exact = Model.exact()
        self.planners = {
            "exact": Planner(exact), "learned": Planner(learned),
            "response_only": Planner(mixed(learned, exact)),
            "timing_only": Planner(mixed(exact, learned)),
        }

    @cache
    def action(self, name, s):
        if name == "none":
            return terminal(s)
        if name == "all":
            return next((q for q in QUERIES if q in candidates(s)), terminal(s))
        if name == "rule":
            return simple_rule(s)
        model, depth = name.rsplit("_", 1)
        return self.planners[model].best(s, int(depth))[0]


def initial_distribution():
    """Enumerate public starting states at the declared experiment mixture."""
    cfg = CFG
    for j, layout in enumerate(LAYOUTS):
        for (tier, wt), (busy, wl), (pending, wp) in product(
            bernoulli(cfg["tier_prob_repeat"]), bernoulli(cfg["load_prob_busy"]),
            bernoulli(cfg["pending_by_layout"][j]),
        ):
            b = weights_for_bit(-1, cfg["bit_positive"][tier][0], layout == "both_visible")
            a = weights_for_bit(-1, cfg["bit_positive"][tier][1], layout != "both_missing")
            for (bv, wb), (av, wa) in product(b, a):
                s = PublicState(layout, int(tier), int(busy), pending, 0, True, bv, av, 0)
                yield s, wt * wl * wp * wb * wa / len(LAYOUTS)


def exact_population_loss(policies, name):
    exact = policies.planners["exact"]

    @cache
    def evaluate(s):
        action = policies.action(name, s)
        if action in (RUN, DEFER):
            assert action == terminal(s)
            return stop_loss(s)
        return COST.get(action, 0) + sum(w * evaluate(nxt) for nxt, w in exact.transitions(s, action))

    return sum(w * evaluate(s) for s, w in initial_distribution()) / 100
