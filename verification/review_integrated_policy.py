"""Read completed policy and response pools. Strata are fixed by the P0 decisions in the same world."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from experiments.integrated.analysis import interval, verify_pair
from experiments.integrated.contracts import ACTIONS
from experiments.integrated.design import ENVIRONMENTS
from experiments.integrated.engine import Arm
from experiments.integrated.storage import get, read_lines
from experiments.integrated.workflow import existing_artifact


def missing_warning_cohorts(decisions, ids):
    silent, narrow = set(), set()
    for d in decisions:
        if d["state"]["low"] and d["state"]["warning"] == "no_warning":
            silent.add(d["id"])
            if d["s0"]:
                narrow.add(d["id"])
    if not narrow <= silent <= ids:
        raise ValueError("unpaired baseline decision")
    return {"all": ids, "baseline_low_no_warning": silent, "baseline_s0": narrow}


def paired_changes(before, after, ids, n):
    if len(before) != n or before.keys() != after.keys() or not ids <= before.keys():
        raise ValueError("incomplete paired request denominator")
    counts = Counter()
    for i in ids:
        a, b = before[i], after[i]
        for field in ("U", "W"):
            delta = b[field] - a[field]
            counts[field+"_gained"] += int(delta > 0)
            counts[field+"_lost"] += int(delta < 0)
        counts["loss_cents"] += b["loss"] - a["loss"]
        counts["fee_cents"] += b["fee"] - a["fee"]
    return dict(n=n, eligible=len(ids), useful_pp=100*(counts["U_gained"]-counts["U_lost"])/n,
                wrong_pp=100*(counts["W_gained"]-counts["W_lost"])/n,
                loss_per_request=counts["loss_cents"]/(100*n), fee_per_request=counts["fee_cents"]/(100*n),
                useful_gained=counts["U_gained"], useful_lost=counts["U_lost"],
                wrong_gained=counts["W_gained"], wrong_lost=counts["W_lost"])


def first_advanced(decisions, n):
    first = {}
    for d in decisions:
        if not d["early_r"]:
            continue
        if d["id"] in first or not 0 <= d["id"] < n:
            raise ValueError("repeated or out-of-scope first signed redecision")
        first[d["id"]] = d["chosen"]
    return first


def review_stage(root, stage):
    existing_artifact(root, stage)
    directory = root/stage
    pairs = ([(a, "P0") for a in ("P1", "P2", "P3", "P4")] if stage == "policy"
             else [("01","00"), ("11","10")])
    groups = defaultdict(list)
    for name in get(directory/"receipt.json")["pools"]:
        pool = directory/name
        attempt = pool/get(pool/"receipt.json")["attempt"]
        arms = get(attempt/"paired.json")

        def file(alias, table):
            return attempt/Arm(**arms[alias]["arm"]).key()/(table+".jsonl")

        baseline = "P0" if stage == "policy" else "00"
        table = arms[baseline]["table"]
        n = table["n"]
        ids = set(range(n))
        cohorts = missing_warning_cohorts(read_lines(file(baseline, "decisions")), ids)
        cache = {}
        for alias, reference in pairs:
            for a in (alias, reference):
                verify_pair(table, arms[a]["table"])
                if a not in cache:
                    records = list(read_lines(file(a, "requests")))
                    cache[a] = {r["id"]:r for r in records}
                    if len(records) != n or cache[a].keys() != ids:
                        raise ValueError(f"unpaired requests in {pool}/{a}")
            early = first_advanced(read_lines(file(alias, "decisions")), n) if stage == "response" else {}
            for cohort, selected in cohorts.items():
                row = paired_changes(cache[reference], cache[alias], selected, n)
                row["pool"] = table["pool"]
                if stage == "response":
                    actions = Counter(early[i] for i in early.keys() & selected)
                    row.update({"first_"+a: actions[a] for a in ACTIONS})
                    row["first_advanced"] = sum(actions.values())
                groups[table["scenario"], alias, reference, cohort].append(row)

    summaries = []
    for (scenario, alias, reference, cohort), pool_rows in groups.items():
        if len(pool_rows) != 16 or len({r["pool"] for r in pool_rows}) != 16:
            raise ValueError("expected sixteen independent candidate-comparison pools")
        counts = {k:sum(r[k] for r in pool_rows) for k in pool_rows[0]
                  if k not in ("pool","useful_pp","wrong_pp","loss_per_request","fee_per_request")}
        summaries.append(dict(condition=ENVIRONMENTS[scenario].name, arm=alias, reference=reference,
            cohort=cohort, counts=counts, intervals={k:interval([r[k] for r in pool_rows]) for k in
                        ("useful_pp","wrong_pp","loss_per_request","fee_per_request")}, pools=pool_rows))
    return summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("stage", choices=("policy", "response"))
    args = parser.parse_args()
    print(json.dumps(review_stage(args.root, args.stage), allow_nan=False))
