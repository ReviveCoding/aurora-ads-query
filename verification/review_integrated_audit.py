"""Read audit budgets, evidence flow and natural concurrent-pair counts from completed audit pools."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from experiments.integrated import analysis, workflow
from experiments.integrated.audits import audit_flow, bounds
from experiments.integrated.design import ENVIRONMENTS
from experiments.integrated.storage import get, read_lines


def audit_counts(ledger, n, arm, jobs, events):
    budget = ledger["allocations"]
    events = list(events)
    groups = audit_flow(events)
    assigned = {(e["seq"], e["id"], e["t"], e["protected"], e["extra"])
                for e in events if e["status"] == "assigned"}
    for flag, values in groups.items():
        persisted = dict(ledger["by_assignment"][flag])
        persisted["risk_bounds"] = tuple(persisted["risk_bounds"])
        if persisted != values:
            raise ValueError(f"audit evidence events disagree with {flag} assignment totals")
    measured = Counter()
    for job in jobs:
        if job["protected"] or job["extra"]:
            key = (job["audit_seq"], job["id"], job["issued"], job["protected"], job["extra"])
            if key not in assigned or job["kind"] != 0:
                raise ValueError("physical audit job has no matching budget assignment")
            assigned.remove(key)
            measured["physical_issues"] += 1
            measured["overlap_ordinary"] += int(job["ordinary"])
        if job["extra"]:
            measured["extra_spend_cents"] += job["fee"]
            if not job["ordinary"]:
                measured["incremental_extra_cents"] += job["fee"]
    if assigned or any(measured[k] != ledger[k] for k in
           ("physical_issues", "overlap_ordinary", "extra_spend_cents", "incremental_extra_cents")):
        raise ValueError("audit fees or attribution disagree with the physical job ledger")
    all_calls = groups["all"]
    extra = groups["extra"]["assigned"]
    physically_issued = groups["protected"]["assigned"] + extra - groups["overlap"]["assigned"]
    if physically_issued != all_calls["assigned"] or physically_issued != ledger["physical_issues"]:
        raise ValueError("physical audit issues disagree with their assignment flags")
    if (budget["arrivals"] != n or budget["spent"] != extra or budget["remaining"] < 0 or
            budget["spent"] + budget["remaining"] != budget["limit"]):
        raise ValueError("audit token accounting differs from original arrivals or physical assignments")
    if not 0 <= ledger["incremental_extra_cents"] <= ledger["extra_spend_cents"]:
        raise ValueError("invalid physical extra-audit fees")
    updated = all_calls["published"] if arm.update else 0
    if (not 0 <= all_calls["published"] <= all_calls["signed"] <= all_calls["assigned"] or
            all_calls["assigned"] - all_calls["published"] != all_calls["unpublished"] or
            all_calls["used_for_update"] != updated):
        raise ValueError("inconsistent audit publication and update flow")
    if (arm.audit.startswith("natural") and (ledger["sampling"]["weighted_fixed_opportunity_count"] is not None
            or ledger["sampling"]["unavailable_reason"] != "endogenous_natural_flow")):
        raise ValueError("natural-flow population inclusion is unidentified")
    return dict(original_requests=n, opportunities=budget["opportunities"], token_limit=budget["limit"],
                spent=extra, remaining=budget["remaining"], incomplete_blocks=int(budget["incomplete"] > 0),
                incomplete_block_opportunities=budget["incomplete"], overlap_ordinary=measured["overlap_ordinary"],
                protected=groups["protected"]["assigned"], extra=extra, overlap=groups["overlap"]["assigned"],
                physical_issues=physically_issued, signed=all_calls["signed"], published=all_calls["published"],
                unpublished=all_calls["unpublished"], short=all_calls["short"], used_for_update=updated,
                extra_fee_cents=ledger["extra_spend_cents"], incremental_extra_cents=ledger["incremental_extra_cents"])


def natural_summary(rows):
    rates = []
    for row in rows:
        n, pairs = row["arrivals"], row["pairs"]
        rate = pairs / n if n else None
        if n < 0 or pairs < 0 or (not n and pairs) or row["pairs_per_arrival"] != rate:
            raise ValueError("unreconciled natural-pair denominator")
        if rate is not None:
            rates.append(1000 * rate)
    arrivals = sum(r["arrivals"] for r in rows)
    pairs = sum(r["pairs"] for r in rows)
    return dict(pools=len(rows), nonempty_pools=len(rates), original_arrivals=arrivals, pairs=pairs,
                pairs_per_1000_original_arrivals=1000*pairs/arrivals if arrivals else None,
                pool_rate_interval=analysis.interval(rates) if len(rates) >= 2 else None)


def review(root):
    artifact = workflow.existing_artifact(root, "audit")
    folder = root / "audit"
    arms = workflow.candidate_arms("audit", {})
    counts = defaultdict(Counter)
    weight_status = defaultdict(Counter)
    natural = defaultdict(list)
    for name in get(folder / "receipt.json")["pools"]:
        pool = folder / name
        attempt = pool / get(pool / "receipt.json")["attempt"]
        paired = get(attempt / "paired.json")
        base = paired["load_router"]["table"]
        condition = ENVIRONMENTS[base["scenario"]].name
        frequency = get(attempt / "natural_pairs.json")
        if frequency["arrivals"] != base["n"]:
            raise ValueError(f"natural arrivals differ from original denominator in {pool}")
        natural[condition].append(frequency)
        limits = {}
        for alias, arm in arms.items():
            table = paired[alias]["table"]
            analysis.verify_pair(base, table)
            if table["policy"] != arm.key():
                raise ValueError(f"wrong audit policy for {pool}/{alias}")
            physical = attempt / arm.key()
            ledger = get(physical / "audit.json")
            values = audit_counts(ledger, base["n"], arm, read_lines(physical / "jobs.jsonl"),
                                  read_lines(physical / "audits.jsonl"))
            if arm.audit.startswith("fixed"):
                values.update(planned_on_fixed_list=ledger["planned_fixed"],
                              missed_on_list=ledger["allocations"]["missed_on_list"],
                              off_list=ledger["allocations"]["off_list"])
            design = arm.audit.partition("_")[0]
            if limits.setdefault(design, values["token_limit"]) != values["token_limit"]:
                raise ValueError(f"unequal registered extra-token limits for {pool}/{design}")
            counts[condition, alias].update(values)
            reason = ledger["sampling"]["unavailable_reason"]
            weight_status[condition, alias][reason or "identified_fixed_list"] += 1

    totals = []
    for (condition, alias), row in counts.items():
        identified = bounds(row["physical_issues"], row["published"], row["short"])
        totals.append(dict(condition=condition, arm=alias, **row, assigned_shortage_bounds=identified,
                           pools=sum(weight_status[condition, alias].values()),
                           population_weight_status_pools=dict(weight_status[condition, alias])))
    return dict(counts=totals, natural={k:natural_summary(v) for k,v in natural.items()},
                loss_contrasts=artifact["contrasts"], interval_order=["lower_95", "mean", "upper_95"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.root), allow_nan=False, ensure_ascii=False))
