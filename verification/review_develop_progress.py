"""Audit one sealed development pool, including inclusion weights and every legal branch."""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
from experiments.integrated import branches, storage, workflow


def need(test, reason):
    if not test:
        raise ValueError(reason)


def review(folder):
    receipt = storage.validate(folder)
    key = receipt["key"]
    manifest = storage.get(folder.parent/"plan.json")
    need(key == workflow.pool_key(manifest["identity"],"develop",key["scenario"],key["pool"]),
         "pool differs from the registered plan")
    need([key["scenario"],key["pool"]] in manifest["planned"], "unplanned development pool")
    out = folder/receipt["attempt"]
    router = out/workflow.BASE.key()
    totals = storage.get(router/"pool.json")
    ids = set(range(key["n"]))
    for arm in workflow.CONTROLS_BY_ARM.values():
        arm_dir = out/arm.key()
        table = storage.get(arm_dir/"pool.json")
        requests = list(storage.read_lines(arm_dir/"requests.jsonl"))
        need(table["world"]==totals["world"] and len(requests)==len(ids)
             and {r["id"] for r in requests}==ids,"frozen arm request or world mismatch")
        for field in ("U","W","F","B","A","fee","loss"):
            need(sum(r[field] for r in requests)==table[field],f"{arm.base}: {field} differs")
        need(table["loss"]==1800*table["W"]+600*(table["F"]-table["U"])+table["fee"]
             and table["fee"]==(32+table["extra_fee"])*table["B"]+(48+table["extra_fee"])*table["A"],
             "frozen arm economic identity differs")
    base = {r["id"]:r for r in storage.read_lines(router/"requests.jsonl")}
    decisions_file = router/"decisions.jsonl"
    targets = branches.targets(storage.read_lines(decisions_file),key["reserved_streams"]["sample"])
    states = {r["id"]:r for r in storage.read_lines(decisions_file)
              if r["id"] in targets and r["step"]==targets[r["id"]][0]}
    expected = {(i,r["step"],a) for i,r in states.items() for a in r["candidates"]}
    seen = set()
    recovered = set()
    directions = Counter()
    extra = totals["extra_fee"]
    def loss_change(counts):
        return 1800*counts["W"]-600*counts["U"]+(32+extra)*counts["B"]+(48+extra)*counts["A"]
    for row in storage.read_lines(out/"labels.jsonl"):
        i = row["request"]
        ident = (i,row["state"]["step"],row["action"])
        need(ident in expected and ident not in seen, f"unexpected or duplicate label {ident}")
        seen.add(ident)
        d = states[i]
        need(all(row[k]==totals[k] for k in ("world","potential_hash","arrival_hash","split","scenario","pool","seed","n"))
             and row["state"]==d["state"] and row["base"]==d["chosen"]
             and row["inclusion"]==targets[i][1] and row["feasible"]==base[i]["F"],
             f"world, decision prefix or sample probability differs at {ident}")
        need(row["target_counts"]=={k:row[k]-base[i][k] for k in ("U","W","B","A")},
             f"target outcome differs at {ident}")
        direct, neighbor = (loss_change(row[g]) for g in ("target_counts","neighbor_counts"))
        cents = [Decimal(str(row[k]))*100 for k in ("direct_delta","neighbor_delta","whole_delta")]
        need(cents==[direct,neighbor,direct+neighbor],f"target/neighbor cost identity differs at {ident}")
        if row["action"]==row["base"]:
            need(all(v==0 for k in ("target_counts","neighbor_counts") for v in row[k].values()),
                 f"frozen branch changed an outcome at {ident}")
        directions["increased" if neighbor>0 else "decreased" if neighbor<0 else "equal"] += 1
        if base[i]["W"] and not row["W"]:
            recovered.add(i)
    need(seen==expected,"missing legal branch")
    sample = {}
    for probability in sorted({p for _,p in targets.values()}):
        group = {i for i,(_,p) in targets.items() if p==probability}
        n, errors = len(group), len(group & recovered)
        sample[str(probability)] = dict(observed=n,weighted=n/probability,
                                        recoverable_observed=errors,recoverable_weighted=errors/probability)
    return dict(pool=folder.name,attempt=receipt["attempt"],seed=key["seed"],n=key["n"],
                context=key["context"],world=totals["world"],arms=len(workflow.CONTROLS_BY_ARM),
                sample_requests=len(targets), action_labels=len(seen), sample=sample,
                neighbor_loss=dict(directions), frozen_wrong=totals["W"], receipt_sha256=storage.sha(folder/"receipt.json"),
                labels_sha256=receipt["files"][receipt["attempt"]+"/labels.jsonl"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pool",type=Path)
    print(json.dumps(review(parser.parse_args().pool),ensure_ascii=False,allow_nan=False,sort_keys=True))
