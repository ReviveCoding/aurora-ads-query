"""Validate original G4 JSONL trajectories and optionally run the frozen sequential OPE."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "baseline/archives/G4_Sequential_Query_Code_Logs_Results.zip"


def verify_accounting(episode, protocol):
    out = episode["outcome"]
    useful, wrong, unnecessary, expired = [out[key] for key in ("useful", "wrong", "unnecessary_defer", "expired_miss")]
    if (any(type(x) not in (int, bool) or x not in (0, 1) for x in (useful, wrong, unnecessary, expired))
            or useful + wrong + unnecessary + expired > 1 or useful + wrong != (out["terminal_action"] == "execute")):
        raise ValueError("F10 inconsistent mature terminal classification")
    choices = [row["chosen"] for row in episode["steps"]]
    fees = protocol["query_cost_cents"]
    charge = sum(fees.get(action, 0) for action in choices)
    task = protocol["wrong_execution_cents"] * wrong + protocol["missed_value_cents"] * (unnecessary + expired)
    expected = dict(n_query=sum(a in fees for a in choices), waits=choices.count("wait"),
                    task_loss_cents=task, query_cost_cents=charge, loss_cents=charge+task)
    if any(out.get(k) != v for k, v in expected.items()):
        raise ValueError("F10 dispatch fees or mature loss mismatch")


def checked_episodes(path, allowed, protocol, validate, distribution, report):
    seen = set()
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            report["original_rows"] += 1
            try:
                episode = json.loads(line)
                version = episode["policy_version"]
                if version not in allowed or version != protocol["id"] + "/" + episode["policy"]:
                    raise ValueError("unapproved or inconsistent behavior policy version")
                validate(episode)
                for row in episode["steps"]:
                    expected = distribution(episode["policy"], row)
                    if len(expected) != len(row["probabilities"]) or any(
                            not math.isclose(p, q, rel_tol=0, abs_tol=1e-12)
                            for p, q in zip(expected, row["probabilities"])):
                        raise ValueError("F09 registered behavior distribution mismatch")
                verify_accounting(episode, protocol)
                outcome = episode["outcome"]
                if outcome["outcome_at"] != outcome["terminal_at"] + protocol["outcome_maturity"]:
                    raise ValueError("outcome maturity differs from protocol")
                if episode["episode"] in seen:
                    raise ValueError("duplicate trajectory")
                seen.add(episode["episode"])
            except (KeyError, ValueError, TypeError, IndexError) as error:
                report["quarantined"].append(dict(line=number, reason=str(error)))
                continue
            report["accepted"] += 1
            yield episode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--allow-policy-version", action="append", required=True)
    parser.add_argument("--target", action="append", help="Estimate this target with the reference estimator")
    parser.add_argument("--report", type=Path, help="New JSON path for row denominators and quarantine reasons")
    args = parser.parse_args()
    pinned = json.loads((ROOT / "baseline/source_hashes.json").read_text())
    with ARCHIVE.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != pinned["archives/" + ARCHIVE.name]:
            raise ValueError("reference archive digest mismatch")
        with ZipFile(source) as archive, TemporaryDirectory() as tmp:
            for name in ("protocol.json", "campaign.py", "log_contract.py", "recording.py", "planning.py"):
                (Path(tmp) / name).write_bytes(archive.read(name))
            sys.path.insert(0, tmp)
            from campaign import CFG, PublicState
            from log_contract import validate_episode
            from planning import Model, Policies
            from recording import behavior_probs
            policies = Policies(Model(**json.loads(archive.read("results/learned_model.json"))))
            def distribution(name, row):
                state = PublicState(*row["state"])
                if name == "explore":
                    return behavior_probs(state)
                action = policies.action(name, state)
                return [float(a == action) for a in row["candidates"]]
            allowed = set(args.allow_policy_version)
            registered = {CFG["id"] + "/" + arm for arm in ["explore", *CFG["primary_arms"], *CFG["model_diagnostics"]]}
            if not allowed <= registered:
                parser.error("unknown behavior policy version for this protocol")
            report = {"original_rows": 0, "accepted": 0, "quarantined": []}
            clean = Path(tmp) / "accepted.jsonl"
            with clean.open("w") as out:
                for ep in checked_episodes(args.log, allowed, CFG, validate_episode, distribution, report):
                    out.write(json.dumps(ep) + "\n")
            if args.report:
                with args.report.open("x") as out:
                    json.dump(report, out)
            if report["quarantined"]:
                raise ValueError(json.dumps(report))
            if args.target:
                if not set(args.target) <= set(CFG["primary_arms"] + CFG["model_diagnostics"]):
                    parser.error("unknown target policy")
                from recording import sequential_ope
                with clean.open() as stream:
                    result = sequential_ope(map(json.loads, stream), policies, args.target)
            else:
                result = {"episodes": report["accepted"]}
            print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
