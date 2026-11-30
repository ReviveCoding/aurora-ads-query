"""Read registered four-arm comparisons on paired pools, using the original request denominator."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from experiments.integrated import analysis, workflow
from experiments.integrated.design import ENVIRONMENTS
from experiments.integrated.storage import get


def factorial_rows(tables, recorded):
    """Return 11−00 and (11−01)−(10−00) for one pool, in registered reporting units."""
    base, first, second, both = tables
    raw = analysis.interaction(base, first, second, both)
    if raw != recorded:
        raise ValueError("recorded interaction differs from the four paired arm totals")
    n = base["n"]
    joint = {k: (both[k] - base[k]) * scale / n for k, (_, scale) in analysis.STRESS_UNITS.items()}
    interaction = {k: raw[k] * scale / n for k, (_, scale) in analysis.STRESS_UNITS.items()}
    return dict(joint=joint, interaction=interaction)


def review(root, stage):
    artifact = workflow.existing_artifact(root, stage)
    arms = ("P1", "P2", "P3", "P4") if stage == "policy" else ("00", "10", "01", "11")
    directory = root / stage
    groups = defaultdict(list)
    for pool, saved in zip(get(directory / "receipt.json")["pools"], artifact["interaction"], strict=True):
        path = directory / pool
        receipt = get(path / "receipt.json")
        attempt = path / receipt["attempt"]
        paired = get(attempt / "paired.json")
        tables = [paired[a]["table"] for a in arms]
        base = tables[0]
        if any(base[k] != receipt["key"][k] for k in ("split", "pool", "seed", "scenario", "n")):
            raise ValueError(f"arm totals do not match the registered pool {pool}")
        if saved != get(attempt / "interaction.json"):
            raise ValueError(f"stage and pool interaction rows disagree for {pool}")
        values = factorial_rows(tables, saved)
        groups[base["scenario"]].append(dict(pool=base["pool"], seed=base["seed"], n=base["n"], **values))

    summaries = []
    for scenario, rows in groups.items():
        if len({row["pool"] for row in rows}) != len(rows):
            raise ValueError("duplicate factorial comparison pool")
        intervals = {estimate: {k: analysis.interval([row[estimate][k] for row in rows])
                                for k in analysis.STRESS_UNITS} for estimate in ("joint", "interaction")}
        summaries.append(dict(condition=ENVIRONMENTS[scenario].name, pools=len(rows),
                              original_requests=sum(r["n"] for r in rows), intervals=intervals))
    return dict(stage=stage, arms_00_10_01_11=arms, joint="11 - 00", interaction="11 - 10 - 01 + 00",
                units={k:v[0] for k,v in analysis.STRESS_UNITS.items()}, worker_minutes="positive means more used",
                interval_order=["lower_95", "mean", "upper_95"], conditions=summaries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("stage", choices=("policy", "response", "combine"))
    args = parser.parse_args()
    print(json.dumps(review(args.root, args.stage), allow_nan=False))
