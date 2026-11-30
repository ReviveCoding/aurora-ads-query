"""Count registered pools once and retain the failure history of their attempts."""
import argparse
import json
from collections import Counter
from pathlib import Path

from experiments.integrated import storage, workflow
from experiments.integrated.design import STAGES, plan


def pool_status(path, key, stage_verified=False):
    if not path.exists():
        return "unstarted", []
    receipt = path / "receipt.json"
    complete = receipt.exists()
    if complete:
        record = storage.get(receipt) if stage_verified else storage.validate(path)
        storage.check_retry(key, record["key"])
    identity = path / "identity.json"
    if identity.exists() and storage.get(identity) != key:
        raise ValueError(f"pool identity differs from the registered seed or source: {path}")

    failed = []
    attempts = sorted(path.glob("attempt-*"))
    for attempt in attempts:
        journal = attempt / "status.json"
        if not journal.exists():
            continue
        entry = storage.get(journal)
        if not identity.exists() or entry["key"] != key:
            raise ValueError(f"unexpected attempt identity: {attempt}")
        if entry["status"] == "failed":
            failed.append(dict(pool=path.name, attempt=attempt.name, reason=entry["reason"]))
        elif entry["status"] not in ("running", "complete"):
            raise ValueError(f"unknown attempt status: {journal}")
    if complete:
        return "completed", failed
    if attempts and len(failed) == len(attempts):
        return "failed", failed
    return "unfinished", failed


def review(root, stage):
    directory = root / stage
    combined = root / "combine"
    if stage in ("stress", "freeze", "confirm") and (combined / "receipt.json").is_file():
        receipt = storage.validate(combined)
        workflow.check_lineage(root, "combine", receipt, set())
        registered = [f"pool-{s:02}-{p:03}" for s, p in workflow.planned_tasks("combine")]
        storage.check_completed(registered, receipt["pools"])
        if storage.get(combined / receipt["artifact"])["selected"] is None:
            if directory.exists():
                raise ValueError(f"{stage} exists after selection rejected every candidate")
            return dict(stage=stage, planned=0, reserved=plan(stage)["pools"], completed=0,
                        failed=0, unfinished=0, unstarted=0, missing_receipts=0,
                        failed_attempts=0, failures=[], stage_receipt=False, status="no_selected_candidate")
    locked = None
    if stage == "confirm":
        if not (root / "freeze" / "receipt.json").is_file():
            if directory.exists():
                raise ValueError("confirmation directory exists before freeze")
            return dict(stage=stage, planned=None, reserved=plan(stage)["pools"], completed=0,
                        failed=0, unfinished=0, unstarted=None, missing_receipts=None,
                        failed_attempts=0, failures=[], stage_receipt=False, status="awaiting_freeze")
        locked = workflow.existing_artifact(root, "freeze")["size"]["pools"]

    tasks = workflow.planned_tasks(stage, locked)
    expected = {f"pool-{s:02}-{p:03}": (s, p) for s, p in tasks}
    unexpected = {p.name for p in directory.glob("pool-*")} - expected.keys()
    if unexpected:
        raise ValueError(f"unregistered pools in {directory}: {sorted(unexpected)}")
    sealed = (directory / "receipt.json").exists()
    if sealed:
        workflow.existing_artifact(root, stage)
    manifest = directory / "plan.json"
    identity = None
    if manifest.exists():
        registered = storage.get(manifest)
        identity = registered["identity"]
        workflow.check_lineage(root, stage, dict(identity=identity, context=storage.provenance()), set())
        if registered["planned"] != [list(task) for task in tasks]:
            raise ValueError(f"stage plan differs from registered pool order: {directory}")

    counts = Counter(completed=0, failed=0, unfinished=0, unstarted=0)
    failures = []
    for name, (s, p) in expected.items():
        pool = directory / name
        if pool.exists() and identity is None:
            raise ValueError(f"pool without stage plan: {pool}")
        key = workflow.pool_key(identity, stage, s, p) if identity is not None else None
        status, failed = pool_status(pool, key, sealed)
        counts[status] += 1
        failures.extend(failed)
    if len(tasks) != sum(counts.values()) or (sealed and counts["completed"] != len(tasks)):
        raise ValueError(f"incomplete registered inventory: {directory}")
    return dict(stage=stage, stage_receipt=sealed, planned=len(tasks), **counts,
                missing_receipts=len(tasks) - counts["completed"],
                failed_attempts=len(failures), failures=failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("stages", nargs="+", choices=STAGES)
    args = parser.parse_args()
    print(json.dumps([review(args.root, stage) for stage in args.stages], indent=2, ensure_ascii=False))
