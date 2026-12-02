"""Recalculate the release tables from the recorded synthetic pool results."""
from collections import defaultdict
import csv
import json
from pathlib import Path

from experiments.cancel_queue.run import pilot_summary, plan
from experiments.integrated.analysis import interval
from experiments.integrated.design import MATCHED, seed
from experiments.integrated.storage import sha
from experiments.integrated.workflow import check_matched_rows, verify_f08_pairs


EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
FIELDS = ("wrong_per_1000_pairs", "loss_per_1000_pairs", "background_loss_per_1000_pairs", "bg_gains", "bg_losses")


def read_rows(path):
    with path.open(newline="") as stream:
        yield from csv.DictReader(stream)


def require(test, message):
    if not test:
        raise ValueError(message)


def verify_pilot():
    root = EVIDENCE / "f08"
    receipt = json.loads((root / "run.json").read_text())
    pairs = list(read_rows(root / "paired.csv"))
    expected = {(r["condition"], r["pool"], r["seed"], r["n"]) for r in plan("pilot")}
    actual = {(r["condition"], int(r["pool"]), int(r["seed"]), int(r["n"])) for r in pairs}
    require(actual == expected and len(pairs) == len(expected) == 24, "pilot pool identities")
    for name in ("summary.json", "paired.csv", "pools.csv"):
        require(sha(root / name) == receipt["results_sha256"][name], name)
    verify_f08_pairs(pairs, list(read_rows(root / "pools.csv")))
    numeric = ("canceled", "saved_worker_minutes", "delta_loss_per_request", "wrong_vs_rule_pp", "completion_margin_pp")
    inputs = [{**r, **{key: float(r[key]) for key in numeric}} for r in pairs]
    require(pilot_summary(inputs) == json.loads((root / "summary.json").read_text()), "pilot screen or intervals")


def verify_allocation():
    root = EVIDENCE / "matched"
    table = defaultdict(dict)
    for r in read_rows(root / "pool-results.csv"):
        arms = table[r["scenario"], int(r["pool"])]
        require(r["arm"] not in arms, "duplicate matched arm")
        arms[r["arm"]] = r

    require(set(table) == {(day, p) for day in MATCHED for p in range(16)}, "matched pool identities")
    summary = json.loads((root / "summary.json").read_text())
    require(summary["pools"] == len(table), "matched pool count")
    contrasts = []
    passed = {}
    for day_id, day in enumerate(MATCHED):
        pools = [table[day, p] for p in range(16)]
        for p, arms in enumerate(pools):
            require(set(arms) == {"uniform", "memory48", "signed_guard"}, "matched arm inventory")
            rows = [arms[name] for name in ("uniform", "memory48", "signed_guard")]
            check_matched_rows(rows, day, seed("development", day_id, p, "matched"), 768)
            for r in rows:
                bg_cost = 600 * (int(r["feasible_bg"]) - int(r["U_bg"])) + int(r["fees_cents"]) - 32 * 768
                require(float(r["background_loss_per_1000_pairs"]) == 10 * bg_cost / 768, "background loss")
                require(float(r["wrong_per_1000_pairs"]) == 1000 * int(r["W_target"]) / 768, "wrong rate")
                require(float(r["loss_per_1000_pairs"]) == 10 * int(r["loss_cents"]) / 768, "loss rate")
        for reference in ("uniform", "memory48"):
            for field in FIELDS:
                diffs = [float(arms["signed_guard"][field]) - float(arms[reference][field]) for arms in pools]
                contrasts.append(dict(condition=day, reference=reference, field=field, interval=list(interval(diffs))))
        if day in MATCHED[:2]:
            passed[day] = all(c["interval"][2] < 0 for c in contrasts if c["condition"] == day and c["field"] in FIELDS[:2])
    require(contrasts == summary["contrasts"], "matched intervals")
    require(passed == summary["passes_stationary"], "stationary adoption gates")


def main():
    verify_pilot()
    verify_allocation()
    pools = json.loads((EVIDENCE / "development/completed-pools.json").read_text())
    require([r["pool"] for r in pools] == [f"pool-00-{i:03}" for i in range(4)], "completed development pools")
    require(all(r["n"] == 24000 and r["seed"] == seed("development", 0, i, "world") for i, r in enumerate(pools)), "development identities")
    require(sum(r["action_labels"] for r in pools) == 68761, "development labels")
    print("Verified 24 cancellation pools, 176 matched pools, 110 contrasts and four completed development pools.")


if __name__ == "__main__":
    main()
