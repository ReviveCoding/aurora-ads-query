"""Inspect a saved development checkpoint or run its next missing pool on a new host."""
import argparse
from contextlib import contextmanager
import fcntl
import json
from pathlib import Path
import sys
import tempfile


def read(path):
    return json.loads(path.read_text())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def host_changes(original, observed):
    require(original.keys() == observed.keys(), "Provenance fields differ")
    changed = sorted(key for key in original if original[key] != observed[key])
    require(set(changed) <= {"cpu", "platform"}, "Incompatible research provenance: " + ", ".join(changed))
    for env in (original, observed):
        require("x86_64" in env["platform"] and env["platform"].startswith("Linux-"), "Expected Linux x86-64")
    return changed


@contextmanager
def lock(path, mode):
    with path.open(mode) as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class DevelopmentCheckpoint:
    def __init__(self, repo, snapshot, digest):
        from experiments.integrated import design, storage, workflow

        self.design, self.storage, self.workflow = design, storage, workflow
        require(storage.ROOT.resolve() == repo, "Run from the original research checkout")
        snapshot = snapshot.resolve(strict=True)
        require(storage.sha(snapshot) == digest, "Checkpoint digest differs")
        details = read(snapshot)
        self.root = (repo / details["root"]).resolve(strict=True)
        require(self.root.is_relative_to(repo / "runs") and self.root != repo / "runs"
                and snapshot.is_relative_to(self.root), "Invalid checkpoint root")
        record = snapshot.parent.parent / "environment.json"
        require(storage.sha(record) == details["registered_files"][str(record.relative_to(repo))], "Source environment record differs")
        self.origin = read(record)
        self.observed = storage.provenance()
        self.changes = host_changes(self.origin, self.observed)
        self.manifest = {"format_version": 1, "snapshot_sha256": digest, "origin_context": design.fingerprint(self.origin),
                         "observed": self.observed, "reader_sha256": storage.sha(Path(__file__))}
        self.segment = self.root.with_name(self.root.name + "-portable-develop")
        require(not self.segment.is_symlink(), "Invalid continuation directory")
        self.tasks = {f"pool-{s:02}-{p:03}": (s, p) for s, p in workflow.planned_tasks("develop")}
        self.identity = {"stage": "develop", "split": "development", "allocation": design.plan("develop")["allocation_sha256"],
                         "deps": {}, "f08": None, "context": self.manifest["origin_context"]}
        stage_plan = read(self.root / "develop/plan.json")
        storage.check_retry({"identity": self.identity, "planned": [list(v) for v in self.tasks.values()]}, stage_plan)
        self.seals = {}
        for name, seal in details["seals"].items():
            receipt = self.root / "develop" / name / "receipt.json"
            require(name in self.tasks and receipt.relative_to(repo).as_posix() == seal["path"]
                    and storage.sha(receipt) == seal["sha256"], "Original receipt differs: " + name)
            self.seals[name] = seal["sha256"]
        require(len(self.seals) == details["sealed_pools"], "Original pool count differs")
        original_next = next((v for name, v in self.tasks.items() if name not in self.seals), None)
        if original_next is not None:
            require(workflow.pool_key(self.identity, "develop", *original_next) == details["next_pool"], "Checkpoint next seed differs")

    def segment_identity(self, manifest):
        return {**self.identity, "context": self.design.fingerprint(manifest["observed"]),
                "transfer": self.design.fingerprint(manifest)}

    def inventory(self):
        completed = {}
        def record(folder, identity, source):
            for receipt in sorted(folder.glob("pool-*/receipt.json")):
                name = receipt.parent.name
                require(name in self.tasks and name not in completed, "Unexpected or duplicate completed pool: " + name)
                if name in self.seals and source == "original":
                    require(self.storage.sha(receipt) == self.seals[name], "Original receipt differs: " + name)
                key = self.workflow.pool_key(identity, "develop", *self.tasks[name])
                self.storage.check_retry(key, self.storage.validate(receipt.parent)["key"])
                completed[name] = source

        record(self.root / "develop", self.identity, "original")
        require(set(self.seals) <= completed.keys(), "An original pool is missing")
        for folder in sorted(self.segment.glob("host-*")):
            require(folder.is_dir() and not folder.is_symlink(), "Invalid continuation host directory")
            manifest_path = folder / "provenance.json"
            if not manifest_path.exists() and folder.is_dir() and not any(folder.iterdir()):
                continue
            manifest = read(manifest_path)
            require(folder.name == "host-" + self.design.fingerprint(manifest)
                    and all(manifest[k] == self.manifest[k] for k in ("format_version", "snapshot_sha256", "origin_context")),
                    "Continuation provenance differs")
            host_changes(self.origin, manifest["observed"])
            record(folder, self.segment_identity(manifest), folder.name)
        return completed

    def status(self):
        completed = self.inventory()
        name = next((n for n in self.tasks if n not in completed), None)
        return {"planned": len(self.tasks), "original_complete": list(n for n in self.tasks if completed.get(n) == "original"),
                "continued_complete": {n: completed[n] for n in self.tasks if n in completed and completed[n] != "original"},
                "next_pool": name, "next_seed": self.design.stage_seed("develop", *self.tasks[name]) if name else None,
                "changed_host_fields": self.changes,
                "original_runner_compatible": not self.changes and all(v == "original" for v in completed.values())}

    def run_next(self):
        from experiments.integrated import native

        with lock(self.root / "develop/.lock", "rb"):
            self.segment.mkdir(exist_ok=True)
            with lock(self.segment / ".lock", "a"):
                name = self.status()["next_pool"]
                if name is None:
                    return self.status()
                target = self.segment / ("host-" + self.design.fingerprint(self.manifest))
                target.mkdir(exist_ok=True)
                path = target / "provenance.json"
                if path.exists():
                    require(read(path) == self.manifest, "Existing host record differs")
                else:
                    self.storage.put(path, self.manifest)
                scenario, pool = self.tasks[name]
                key = self.workflow.pool_key(self.segment_identity(self.manifest), "develop", scenario, pool)
                with tempfile.TemporaryDirectory() as tmp:
                    binary, _ = native.compile_native(Path(tmp))
                    def calculate(out):
                        self.workflow.run_world(out, "develop", {}, "development", scenario, pool, binary)
                    self.storage.attempt(target / name, key, calculate)
                return self.status()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "next", "resume-original"))
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--sha256", required=True, help="Trusted resume.json digest supplied with the backup")
    args = parser.parse_args(argv)
    repo = Path.cwd().resolve()
    sys.path.insert(0, str(repo))
    checkpoint = DevelopmentCheckpoint(repo, args.snapshot, args.sha256)
    if args.action == "next":
        result = checkpoint.run_next()
    elif args.action == "resume-original":
        require(checkpoint.status()["original_runner_compatible"], "Use next to record outstanding pools under their actual host")
        result = checkpoint.workflow.execute("develop", checkpoint.root)
    else:
        result = checkpoint.status()
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
