"""Read direct Q0 contrasts from the registered candidate-comparison pools."""
import argparse
import json
from pathlib import Path

from experiments.integrated import analysis
from experiments.integrated.design import ENVIRONMENTS
from experiments.integrated.storage import get, sha
from experiments.integrated.workflow import existing_artifact


def direct_contrasts(tables):
    pairs = [(f"Q{q}", "Q0") for q in range(1, 5)]
    contrasts = analysis.component_contrasts(tables, pairs)
    for row in contrasts:
        condition, arm = row["condition"], row["arm"]
        counts = dict(original_requests=0, neighbor_completions_gained=0, neighbor_completions_lost=0)
        for table in tables:
            base = table["Q0"]["table"]
            if base["scenario"] != condition:
                continue
            if table["load_router"]["arm"] != table["Q0"]["arm"] or table["load_router"]["table"] != base:
                raise ValueError("load_router and Q0 do not identify the same reference")
            current = table[arm]["table"]
            impact = table[arm]["comparators"]["load_router"]
            if (impact["total_delta_cents"] != current["loss"] - base["loss"] or
                    impact["target_delta_cents"] + impact["neighbor_delta_cents"] != impact["total_delta_cents"]):
                raise ValueError("queue cost decomposition disagrees with paired arm totals")
            for field in ("U", "W"):
                gain, loss = field + "_gain", field + "_loss"
                if (impact["all"][gain] - impact["all"][loss] != current[field] - base[field] or
                        any(impact["all"][k] != impact["others"][k] + impact["target_changes"][k]
                            for k in (gain, loss))):
                    raise ValueError("queue request gains and losses disagree with paired arm totals")
            counts["original_requests"] += base["n"]
            counts["neighbor_completions_gained"] += impact["others"]["U_gain"]
            counts["neighbor_completions_lost"] += impact["others"]["U_loss"]
        row.update(condition_name=ENVIRONMENTS[condition].name, **counts)
    return contrasts


def review(root, f08):
    artifact = existing_artifact(root, "queue")
    if artifact["f08"]["receipt"] != sha(f08 / "run.json"):
        raise ValueError("queue used a different F08 receipt")
    directory = root / "queue"
    tables = []
    for pool in get(directory / "receipt.json")["pools"]:
        path = directory / pool
        attempt = get(path / "receipt.json")["attempt"]
        tables.append(get(path / attempt / "paired.json"))
    return dict(direct=direct_contrasts(tables), incremental=artifact["stage_contrasts"],
                units={k: v[0] for k, v in analysis.STRESS_UNITS.items()},
                sign="arm minus reference, including worker minutes",
                interval_order=["lower_95", "mean", "upper_95"], f08=artifact["f08"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("f08", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.root, args.f08), allow_nan=False))
