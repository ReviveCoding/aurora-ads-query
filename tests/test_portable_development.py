from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments.integrated import design, native, storage, workflow
from scripts.portable_development import DevelopmentCheckpoint, host_changes


class PortableDevelopmentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.root = self.repo / "runs" / "example"
        stage = self.root / "develop"
        stage.mkdir(parents=True)
        (stage / ".lock").touch()
        self.snapshot = self.root / "campaign" / "pause" / "resume.json"
        self.snapshot.parent.mkdir(parents=True)
        self.old = {"platform": "Linux-old-x86_64", "cpu": "host A", "source": {"engine": "fixed"}}
        self.live = {**self.old, "platform": "Linux-new-x86_64", "cpu": "host B"}
        profile = self.snapshot.parent.parent / "environment.json"
        storage.put(profile, self.old)
        tasks = [(0, p) for p in range(3)]
        identity = dict(stage="develop", split="development", deps={}, f08=None, context=design.fingerprint(self.old),
                        allocation=design.plan("develop")["allocation_sha256"])
        storage.put(stage / "plan.json", {"identity": identity, "planned": [list(t) for t in tasks]})
        slot = stage / "pool-00-000"
        storage.attempt(slot, workflow.pool_key(identity, "develop", 0, 0), lambda p: (p / "value").write_text("original"))
        receipt = slot / "receipt.json"
        self.original_bytes = receipt.read_bytes()
        seal = dict(path=receipt.relative_to(self.repo).as_posix(), sha256=storage.sha(receipt))
        storage.put(self.snapshot, dict(root="runs/example", seals={slot.name: seal}, sealed_pools=1,
                    next_pool=workflow.pool_key(identity, "develop", 0, 1),
                    registered_files={str(profile.relative_to(self.repo)): storage.sha(profile)}))
        self.digest = storage.sha(self.snapshot)
        for change in (patch.object(storage, "ROOT", self.repo), patch.object(storage, "provenance", return_value=self.live),
                       patch.object(workflow, "planned_tasks", return_value=tasks)):
            change.start()
            self.addCleanup(change.stop)

    def load(self):
        return DevelopmentCheckpoint(self.repo, self.snapshot, self.digest)

    def test_status_is_read_only_and_rejects_incompatible_sources(self):
        c = self.load()
        self.assertEqual(c.status()["next_pool"], "pool-00-001")
        self.assertFalse(c.status()["original_runner_compatible"])
        self.assertFalse(c.segment.exists())
        self.assertEqual(host_changes(self.old, self.old), [])
        with self.assertRaisesRegex(ValueError, "source"):
            host_changes(self.old, {**self.live, "source": {"engine": "different"}})
        with self.assertRaisesRegex(ValueError, "digest"):
            DevelopmentCheckpoint(self.repo, self.snapshot, "0" * 64)

    def test_failed_pool_retries_without_relabeling_or_repeating_success(self):
        c = self.load()
        def work(out, stage, deps, split, scenario, pool, binary):
            (out / "value").write_text(str(pool))

        with patch.object(native, "compile_native", return_value=("binary", None)), \
             patch.object(workflow, "run_world", side_effect=RuntimeError("interrupt")):
            with self.assertRaisesRegex(RuntimeError, "interrupt"):
                c.run_next()
        self.assertEqual(c.status()["next_pool"], "pool-00-001")
        with patch.object(native, "compile_native", return_value=("binary", None)), \
             patch.object(workflow, "run_world", side_effect=work) as worker:
            self.assertEqual(c.run_next()["next_pool"], "pool-00-002")
            self.live["cpu"] = "host C"
            c = self.load()
            self.assertIsNone(c.run_next()["next_pool"])
            self.assertIsNone(c.run_next()["next_pool"])
            self.assertEqual(worker.call_count, 2)
        self.assertEqual((self.root / "develop/pool-00-000/receipt.json").read_bytes(), self.original_bytes)
        self.assertEqual(len(list(c.segment.glob("host-*/provenance.json"))), 2)
        first = next(c.segment.glob("host-*/pool-00-001/receipt.json"))
        (first.parent / storage.get(first)["attempt"] / "value").write_text("altered")
        with self.assertRaisesRegex(ValueError, "altered"):
            c.status()

    def test_altered_original_receipt_is_rejected(self):
        c = self.load()
        path = self.root / "develop/pool-00-000/receipt.json"
        path.write_bytes(self.original_bytes + b" ")
        with self.assertRaisesRegex(ValueError, "Original receipt"):
            c.status()
