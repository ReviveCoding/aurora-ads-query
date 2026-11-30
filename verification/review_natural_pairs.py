"""Count simultaneous eligible requests directly from the frozen router's decision ledger."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from experiments.integrated import contracts, policy, storage, workflow
from experiments.integrated.design import ENVIRONMENTS
from verification.review_integrated_audit import natural_summary


def count_pairs(decisions, n):
    minutes = Counter()
    seen = set()
    for row in decisions:
        state = contracts.Public(**row["state"])
        if not (0 <= row["id"] < n and (row["id"], row["t"]) == (state.request, state.t)):
            raise ValueError("natural decision does not match its request and minute")
        # The registered P0 router uses fixed_low or learned_2; neither needs an adaptive quota.
        choice = policy.frozen(state, workflow.BASE.base)
        if choice is None:
            raise ValueError("the frozen router's decision cannot be reconstructed")
        if choice.silent and "budget" in state.actions:
            key = (state.t, state.request)
            if key in seen:
                raise ValueError("repeated eligible request within the same minute")
            minutes[state.t] += 1
            seen.add(key)
    return len(seen), sum(count // 2 for count in minutes.values())


def review(root, stage):
    folder = root / stage
    plan = storage.get(folder / "plan.json")
    tasks = workflow.planned_tasks(stage)
    if plan["planned"] != [list(task) for task in tasks]:
        raise ValueError("natural-pair pool allocation differs from the registered plan")
    conditions = defaultdict(list)
    pools = []
    for scenario, index in tasks:
        pool = folder / f"pool-{scenario:02}-{index:03}"
        receipt_path = pool / "receipt.json"
        if not receipt_path.is_file():
            continue
        receipt = storage.validate(pool)
        key = workflow.pool_key(plan["identity"], stage, scenario, index)
        storage.check_retry(key, receipt["key"])
        attempt = pool / receipt["attempt"]
        router = attempt / workflow.BASE.key()
        totals = storage.get(router / "pool.json")
        n = key["n"]
        if (totals["policy"], totals["seed"], totals["n"]) != (workflow.BASE.key(), key["seed"], n):
            raise ValueError(f"frozen-router population differs in {pool}")
        eligible, pairs = count_pairs(storage.read_lines(router / "decisions.jsonl"), n)
        recorded = storage.get(attempt / "natural_pairs.json")
        if recorded != dict(arrivals=n, pairs=pairs, pairs_per_arrival=pairs/n if n else None):
            raise ValueError(f"natural-pair receipt differs in {pool}")
        condition = ENVIRONMENTS[scenario].name
        conditions[condition].append(recorded)
        pools.append(dict(pool=pool.name, seed=key["seed"], condition=condition, arrivals=n,
                          eligible_request_minutes=eligible, pairs=pairs,
                          receipt_sha256=storage.sha(receipt_path)))
    return dict(stage=stage, planned=len(tasks), sealed=len(pools), pools=pools,
                by_condition={name: natural_summary(rows) for name, rows in conditions.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("stage", choices=("develop", "audit"))
    args = parser.parse_args()
    print(json.dumps(review(args.root, args.stage), sort_keys=True, allow_nan=False))
