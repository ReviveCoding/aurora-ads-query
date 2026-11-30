import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from experiments import trace_queue as trace


class QueueTraceTests(unittest.TestCase):
    def test_paid_result_is_private_and_obsolete_work_delays_another_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            trace.instrument("natural", work)
            binary = work / "boundaries"
            subprocess.run(["g++", "-std=c++17", "-I", str(work), "-I", str(Path(trace.__file__).parent),
                            "-I", str(trace.REFERENCE / "src"),
                            str(Path(__file__).with_name("queue_trace_boundaries.cpp")), "-o", str(binary)],
                           check=True, timeout=20)
            log = work / "decisions.jsonl"
            subprocess.run([binary, trace.REFERENCE / "output/action_table.txt"],
                           env={**os.environ, "G4_TRACE_PATH": str(log)}, check=True, timeout=10)
            rows = [json.loads(line) for line in log.read_text().splitlines()]
            for r in rows:
                trace.validate_decision(r)
            early = [r for r in rows if r["pool"] == 0 and r["request"] == 16]
            self.assertEqual([(r["decided_at"], r["chosen"]) for r in early],
                             [(0, "wait"), (1, "wait"), (2, "budget"), (3, "execute")])
            self.assertEqual((early[3]["state"]["budget"], early[3]["state"]["budget_paid"]),
                             (1, "not_yet_arrived"))
            alarm = [r for r in rows if r["pool"] >= 2 and r["step"] == 0]
            before, after, clear, alert, low, high = alarm
            self.assertEqual(before | {"pool": after["pool"]}, after)
            self.assertEqual((before["state"]["warning"], before["chosen"], before["p_chosen"]),
                             ("no_warning", "budget", .5))
            self.assertEqual((clear["state"]["warning"], clear["chosen"], clear["p_chosen"]),
                             ("clear", "execute", 1))
            delivered = [r["state"]["budget_paid"] for r in rows if r["pool"] in (2, 3) and r["step"] == 1]
            self.assertEqual(delivered, ["negative", "clear"])
            self.assertEqual((alert["state"]["warning"], alert["chosen"]), ("alert", "budget"))
            self.assertEqual((low["chosen"], low["p_chosen"]), ("execute", 1-1/6))
            self.assertEqual((high["chosen"], high["p_chosen"]), ("budget", .75))
            choices = iter(("wait", "wait", "budget", "execute"))
            def replay(public):
                for private in ("chosen", "p_chosen", "sentinel_assigned", "seed", "scenario", "request"):
                    self.assertNotIn(private, public)
                return next(choices)
            self.assertEqual(list(trace.prefix_weights(early, replay)), [1] * 4)
            path = [r for r in rows if r["pool"] == 2]
            self.assertEqual(list(trace.prefix_weights(path, lambda r: "execute")), [0, 0])
            with self.assertRaisesRegex(ValueError, "unsupported"):
                list(trace.prefix_weights(path, lambda r: "approval"))

    def test_real_decision_paths_and_unchanged_pool_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for engine, size, scenario in (("natural", 24, 1), ("matched", 48, 0)):
                dest = root / engine
                subprocess.run([sys.executable, "-B", trace.__file__, engine, "--out", str(dest),
                                "--size", str(size), "--scenario", str(scenario), "--seed", "310100001"],
                               check=True, timeout=30)
                with (dest / "decisions.jsonl").open() as stream:
                    rows = [json.loads(line) for line in stream]
                with (dest / "pools.csv").open() as f:
                    counts = list(csv.DictReader(f))
                self.assertEqual(len(counts), 6 if engine == "natural" else 3)
                self.assertEqual(rows[0]["step"], 0)
                trace.check_run(dest)
                row = rows[0]
                for update in ({"chosen":"absent"}, {"probabilities":[2]}, {"p_chosen":0}):
                    with self.assertRaises(ValueError):
                        trace.validate_decision(dict(row, **update))
                if engine == "natural":
                    unsupported = next(r for r in rows if 0 in r["probabilities"])
                    target = unsupported["candidates"][unsupported["probabilities"].index(0)]
                    with self.assertRaisesRegex(ValueError, "unsupported"):
                        trace.require_support(unsupported, target)
                    for r in rows:
                        self.assertNotIn("finish", r["state"])
                        self.assertNotIn("success", r["state"])
                else:
                    self.assertEqual(row["probabilities"], [.5, .5])
                    memory = [r for r in rows if r["policy_version"] == "shared-v1/memory48"]
                    self.assertTrue(any(r["probabilities"][0] != .5 for r in memory))
                    for r in memory:
                        left = r["state"]["expert_left"][1]
                        self.assertEqual(r["probabilities"], [left, 1-left])
                # Small paired control using the exact unmodified entry point.
                ref = trace.REFERENCE
                binary = root / (engine + "-control")
                subprocess.run(["g++", "-std=c++17", str(ref / "src" / (engine+".cpp")),
                                "-o", str(binary)], check=True, timeout=20)
                native = trace.arguments(engine, ref, scenario, size, 310100001)
                control = subprocess.check_output([binary, *native], timeout=10)
                self.assertEqual(control, (dest / "pools.csv").read_bytes())
