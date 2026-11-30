"""Reconcile with the frozen ledger implementation into a new, guarded destination."""
import argparse
from collections import defaultdict
import csv
import ctypes
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PROTECTED = (
    "data", "results", "runs", "archive", "archives",
    "models", "release", "kit", "evidence", "baseline", "load-routing", "references",
    "verification", "runtime",
)
spec = importlib.util.spec_from_file_location(
    "g4_frozen_ledger", ROOT / "references/G4_Shared_Queue_Confirmation/ledger/join.py")
ledger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ledger)


def validate_destination(destination, *, protected=PROTECTED):
    destination = destination.absolute()
    if any(path.is_symlink() for path in (destination, *destination.parents)):
        raise ValueError("Output paths must not contain symlinks")
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"Choose a new destination: {destination}")
    if destination.is_relative_to(ROOT) and destination.relative_to(ROOT).parts[0].startswith("."):
        raise ValueError(f"Protected output path: {destination}")
    for name in protected:
        if destination.is_relative_to((ROOT / name).resolve()):
            raise ValueError(f"Protected output path: {destination}")
    for parent in destination.parents:
        if parent != ROOT and parent.is_relative_to(ROOT) and (parent / ".git").exists():
            raise ValueError("Output must not be inside another Git repository")
    if not destination.parent.is_dir():
        raise ValueError("Output parent must already exist")
    return destination


def publish_directory(source, destination):
    """Atomically rename a complete directory, never replacing an existing entry."""
    if sys.platform != "linux":
        raise OSError("Guarded publication requires Linux renameat2; use the project container")
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    if rename is None:
        raise OSError("renameat2 is unavailable; refusing non-atomic publication")
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    # AT_FDCWD = -100, RENAME_NOREPLACE = 1; staging is on the destination filesystem.
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))


def reconcile_inputs(inputs, as_of, allowed, *, decision_clocks=False, evidence_tables=None):
    # The legacy dispatch flag can describe the action selected at decided_at.
    # A dated flag snapshot is optional and permits using it in a policy prefix.
    dispatch_clock = "paid_budget_request_observed_at"
    with (inputs / "decisions.csv").open(newline="", encoding="utf-8-sig") as stream:
        header = next(csv.reader(stream), ())
    decision_fields = (*ledger.DECISIONS, dispatch_clock) if dispatch_clock in header else ledger.DECISIONS
    if evidence_tables is None:
        evidence_tables=(ledger.read(inputs/"receipts.csv",ledger.RECEIPTS),
                         ledger.read(inputs/"independent_ledger.csv",ledger.LEDGER))
    tables=[ledger.read(inputs/"decisions.csv",decision_fields),*evidence_tables]
    def decision_key(d):
        return (*ledger.key(d),ledger.utc(d["decided_at"]))
    flag_times = {decision_key(d): d.pop(dispatch_clock, "") for d in tables[0]}
    cutoff = ledger.utc(as_of)
    if decision_clocks and len({ledger.key(d) for d in tables[0]})<len(tables[0]):
        if len(flag_times)!=len(tables[0]):
            raise ValueError("duplicate decision scope and clock")
        receipts,labels=tables[1:]
        scopes={ledger.key(d) for d in tables[0]}
        channels={d["decision_origin"] for d in tables[0]}|{r["origin"] for r in receipts}
        independent=[dict(r,verification="non_independent") if r["origin"] in channels else r for r in labels]
        times=defaultdict(list)
        for d in tables[0]:
            times[ledger.key(d)].append(d)
        joined=[]
        for batch in range(max(map(len,times.values()))):
            batch_rows=[ds[batch] for ds in times.values() if batch<len(ds)]
            rows,_,counts=ledger.reconcile(batch_rows,receipts,independent,cutoff=cutoff,allowed=allowed)
            joined.extend(rows)
        from collections import Counter
        counts.update(decisions=len(joined),full_truth_pairs=sum(r["budget_link"]==r["approval_link"]=="linked" for r in joined),
                      unmatched_receipt_scopes=len({(ledger.key(r),r["kind"]) for r in receipts if ledger.key(r) not in scopes}),
                      unmatched_ledger_scopes=len({(ledger.key(r),r["kind"]) for r in labels if ledger.key(r) not in scopes}),
                      warning_status_counts=dict(Counter(r["warning_status"] for r in joined)))
        strata=defaultdict(list)
        for row in joined:
            strata[tuple(row[k] for k in ledger.GROUP)].append(row)
        groups=[dict(zip(ledger.GROUP,["ALL"]*len(ledger.GROUP)),**ledger.aggregate(joined))]
        groups.extend(dict(zip(ledger.GROUP,k),**ledger.aggregate(v)) for k,v in sorted(strata.items()))
    else:
        joined, groups, counts = ledger.reconcile(*tables, cutoff=cutoff, allowed=allowed)
    receipts = ledger.indexed(tables[1], ledger.KINDS)
    public_fields = (*ledger.SCOPE, "decided_at", "busy", "eligible", "paid_budget_requested")
    observations = []
    contradictions = 0
    for row in joined:
        key = ledger.key(row)
        at = ledger.utc(row["decided_at"])
        obs = {field: row[field] for field in public_fields}
        flag_time = flag_times[decision_key(row)]
        flag_known = bool(flag_time) and ledger.utc(flag_time) < at
        if not flag_known:
            obs["paid_budget_requested"] = ""
        for kind in ledger.KINDS:
            evidence = receipts.get((key, kind), ())
            status = ledger.receipt_status(evidence, at, at)
            if kind == "budget_paid" and row["paid_budget_requested"] == "0":
                status = "not_requested" if flag_known else "dispatch_unknown"
                unexpected = sum(ledger.utc(r["available_at"]) <= cutoff for r in evidence)
                if unexpected:
                    row["paid_status"] = "unrequested_receipt"
                    contradictions += unexpected
            elif kind == "budget_paid" and not flag_known:
                status = "dispatch_unknown"
            elif status == "no_receipt":
                if kind == "budget_paid":
                    status = "not_yet_arrived"
                elif kind.endswith("_warning"):
                    status = "no_warning"
                # The source has no approval dispatch flag. Keep no_receipt.
            obs[kind] = status
        observations.append(obs)
    if contradictions:
        counts["unrequested_budget_paid_receipts"] = contradictions
        strata = defaultdict(list)
        for row in joined:
            strata[tuple(row[field] for field in ledger.GROUP)].append(row)
        groups = [groups[0]]
        for key, rows in sorted(strata.items()):
            groups.append(dict(zip(ledger.GROUP, key), **ledger.aggregate(rows)))
    return joined, groups, counts, observations, public_fields


def run(inputs, destination, as_of, allowed):
    destination = validate_destination(destination)
    joined, groups, counts, observations, public_fields = reconcile_inputs(inputs, as_of, allowed)
    with tempfile.TemporaryDirectory(prefix=".g4-ledger-", dir=destination.parent) as tmp:
        staged = Path(tmp) / "complete"
        staged.mkdir()
        ledger.write(staged / "linked_decisions.csv", ledger.JOINED, joined)
        ledger.write(staged / "by_stratum.csv", ledger.SUMMARY, groups)
        ledger.write(staged / "policy_observations.csv", (*public_fields, *ledger.KINDS), observations)
        (staged / "counts.json").write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
        validate_destination(destination)
        publish_directory(staged, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--budget-origin", action="append", required=True)
    parser.add_argument("--approval-origin", action="append", required=True)
    args = parser.parse_args()
    run(args.input, args.out, args.as_of,
        {"budget": args.budget_origin, "approval": args.approval_origin})


if __name__ == "__main__":
    main()
