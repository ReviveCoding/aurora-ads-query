import json
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "baseline/archives/G4_Sequential_Query_Code_Logs_Results.zip"


class CheckedOPETests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("numpy"), "the reference estimator uses NumPy")
    def test_reference_estimator_receives_only_checked_episodes(self):
        version = "G4-campaign-change-1.0/none"
        rows = []
        for layout in ("both_visible", "one_missing", "both_missing"):
            execute = layout == "both_visible"
            chosen = "execute" if execute else "defer"
            initial = [dict(source="request_context", value=[layout, 0, 0, False], event_at=0, available_at=0),
                       dict(source="slot_open", value=1, event_at=0, available_at=0)]
            for field in (["budget", "approval"] if execute else ["approval"] if layout == "one_missing" else []):
                initial.append(dict(source="cached_" + field, value=1, event_at=-1, available_at=0))
            state = [layout, 0, 0, False, 0, True, 1 if execute else -1,
                     -1 if layout == "both_missing" else 1, 0]
            candidates = ["execute", "defer", "budget", "approval", "wait"]
            step = dict(state=state, decided_at=0, candidates=candidates, candidate_generator="campaign-admission-v1",
                        probabilities=[float(c == chosen) for c in candidates], chosen=chosen,
                        p_chosen=1, finished_at=0, receipts=[])
            outcome = dict(terminal_action=chosen, terminal_at=0, executed_at=0 if execute else None,
                           event_at=0, outcome_at=1, available_at=1, loss_cents=0 if execute else 600,
                           task_loss_cents=0 if execute else 600, query_cost_cents=0, n_query=0, waits=0,
                           useful=int(execute), wrong=0, unnecessary_defer=int(not execute), expired_miss=0)
            for i in range(2):
                rows.append(dict(episode=f"{layout}-{i}", policy="none", policy_version=version,
                                 initial_receipts=initial, steps=[step], outcome=outcome))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tiny.jsonl"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            result = subprocess.check_output([sys.executable, "-B", str(ROOT / "experiments/checked_ope.py"),
                                              str(path), "--allow-policy-version", version, "--target", "none"])
            estimate, = json.loads(result)
            self.assertEqual((estimate["episodes"], estimate["matched"], estimate["ips_loss"]), (6, 6, 4.0))

    def test_public_ope_entry_validates_maturity_and_behavior_identity(self):
        with ZipFile(ARCHIVE) as archive:
            ep = json.loads(archive.read("results/example_paths.json"))["expired_during_lookup"]
        version = ep["policy_version"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.jsonl"
            for name, behavior, tick, versions, valid in (
                ("original", version, 3, [version], True),
                ("immediate", version, 2, [version], False),
                ("late", version, 4, [version], False),
                ("missing", None, 3, [version], False),
                ("unregistered", "unknown", 3, [version], False),
                ("wrong arm", version.replace("learned_2", "rule"), 3, [version], False),
                ("permitted mixture", version, 3, [version, version.replace("learned_2","explore")], True),
            ):
                with self.subTest(name=name):
                    row = dict(ep, outcome=dict(ep["outcome"], outcome_at=tick, available_at=tick))
                    if behavior is None:
                        del row["policy_version"]
                    else:
                        row["policy_version"] = behavior
                    path.write_text(json.dumps(row) + "\n")
                    command = [sys.executable, "-B", str(ROOT / "experiments/checked_ope.py"), str(path)]
                    for v in versions:
                        command.extend(["--allow-policy-version", v])
                    run = subprocess.run(command, capture_output=True, text=True, timeout=8)
                    self.assertEqual(run.returncode == 0, valid, run.stderr)
                    if valid:
                        self.assertEqual(json.loads(run.stdout)["episodes"], 1)
