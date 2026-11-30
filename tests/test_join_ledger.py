import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import join_ledger as guarded


class GuardedLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.out = self.root / "joined"
        self.allowed = {"budget": ["budget-ledger"], "approval": ["approval-ledger"]}

    def inputs_for(self, decisions=(), receipts=(), labels=(), decision_fields=None):
        for name, fields, rows in (
            ("decisions", decision_fields or guarded.ledger.DECISIONS, decisions),
            ("receipts", guarded.ledger.RECEIPTS, receipts),
            ("independent_ledger", guarded.ledger.LEDGER, labels),
        ):
            guarded.ledger.write(self.inputs / (name + ".csv"), fields, rows)

    def run_join(self, out=None):
        guarded.run(self.inputs, out or self.out, "2026-11-26T13:00:00Z", self.allowed)

    def test_existing_protected_and_symlink_destinations_rejected_before_writes(self):
        protected = self.root / "references"
        protected.mkdir()
        alias = self.root / "alias"
        alias.symlink_to(protected, target_is_directory=True)
        dangling = self.root / "dangling"
        dangling.symlink_to(self.root / "absent")
        self.out.mkdir()
        (self.out / "previous").write_text("keep")
        nested = self.root / "experiments/vendor"
        (nested / ".git").mkdir(parents=True)
        empty = self.root / "empty"
        empty.mkdir()
        with patch.object(guarded, "ROOT", self.root), \
                patch.object(guarded.ledger, "read") as reader, \
                patch.object(guarded.tempfile, "TemporaryDirectory") as staging:
            destinations = [self.out, self.out / "previous", empty, self.root / ".settings" / "new", alias / "new", dangling, nested / "new"]
            destinations += [self.root / name / "new" for name in guarded.PROTECTED]
            for dest in destinations:
                with self.subTest(dest=dest), self.assertRaises((ValueError, FileExistsError)):
                    self.run_join(dest)
            reader.assert_not_called()
            staging.assert_not_called()
        self.assertEqual((self.out / "previous").read_text(), "keep")

    def test_cli_empty_inputs_match_historical_zero_denominator(self):
        reference = guarded.ROOT / "references/G4_Shared_Queue_Confirmation"
        subprocess.run([
            sys.executable, "-B", str(guarded.ROOT / "scripts/join_ledger.py"),
            "--input", str(reference / "ledger/empty_inputs"), "--out", str(self.out),
            "--as-of", "2026-11-26T00:00:00-05:00",
            "--budget-origin", "independent_budget_ledger",
            "--approval-origin", "independent_approval_ledger",
        ], check=True, timeout=10)
        for name in ("linked_decisions.csv", "by_stratum.csv", "counts.json"):
            self.assertEqual((self.out / name).read_bytes(), (reference / "output/operational" / name).read_bytes())

    def test_empty_and_synthetic_outputs_match_frozen_reconciliation(self):
        decision = dict(request_id="synthetic", tenant="test", campaign="test", operation="change",
                        version="1", decided_at="2026-11-26T12:00:00Z", busy="0", eligible="1",
                        paid_budget_requested="0", decision_origin="workflow", capture_probability=".5")
        scope = {key: decision[key] for key in guarded.ledger.SCOPE}
        receipt = dict(scope, kind="budget_warning", value="1", event_at=decision["decided_at"],
                       available_at=decision["decided_at"], scope_verified="1", origin="provider", record_id="r1")
        labels = [dict(scope, kind=kind, value="0", effective_from=decision["decided_at"],
                       effective_until="", published_at="2026-11-26T12:01:00Z", verification="verified",
                       origin=kind + "-ledger", record_id="l-" + kind) for kind in ("budget", "approval")]
        for i, (decisions, receipts, ledger_rows) in enumerate((([], [], []), ([decision], [], []),
                                                             ([decision], [receipt], labels))):
            with self.subTest(fixture=i):
                self.inputs_for(decisions, receipts, ledger_rows)
                out = self.root / f"joined-{i}"
                self.run_join(out)
                joined, groups, counts = guarded.ledger.reconcile(
                    decisions, receipts, ledger_rows,
                    cutoff=guarded.ledger.utc("2026-11-26T13:00:00Z"), allowed=self.allowed)
                for name, expected in (("linked_decisions.csv", joined), ("by_stratum.csv", groups)):
                    with (out / name).open(newline="") as stream:
                        actual = list(csv.DictReader(stream))
                    self.assertEqual(actual, [{key: str(value) for key, value in row.items()} for row in expected])
                self.assertEqual(json.loads((out / "counts.json").read_text()), counts)
                self.assertTrue((out / "policy_observations.csv").is_file())

    def test_public_observations_and_quarantine(self):
        at = "2026-11-26T12:00:00Z"
        late = "2026-11-26T12:01:00Z"
        d = dict(request_id="test", tenant="tenant", campaign="test", operation="change",
                 version="1", decided_at=at, busy="0", eligible="1", paid_budget_requested="1",
                 decision_origin="workflow", capture_probability="1")
        r = {k: d[k] for k in guarded.ledger.SCOPE}
        r.update(kind="budget_paid", value="1", event_at=at, available_at=late,
                 scope_verified="1", origin="provider", record_id="paid")
        for i, (requested, arrival, value, version, cutoff, public, diagnostic) in enumerate((
            ("1", late, "1", "1", at,   "not_yet_arrived", "no_receipt"),
            ("1", late, "1", "1", late, "not_yet_arrived", "late_only"),
            ("1", late, "0", "1", late, "not_yet_arrived", "late_only"),
            ("1", at,   "1", "1", late, "clear", "clear"),
            ("1", at,   "0", "1", late, "negative", "negative"),
            ("1", at,   "1", "2", late, "not_yet_arrived", "no_receipt"),
            ("0", at,   "1", "1", late, "not_requested", "unrequested_receipt"),
            ("0", late, "1", "1", late, "not_requested", "unrequested_receipt"),
            ("0", late, "1", "1", at,   "not_requested", "no_receipt"),
        )):
            with self.subTest(i=i):
                decision = dict(d, paid_budget_requested=requested, paid_budget_request_observed_at="2026-11-26T11:59:00Z")
                receipt = dict(r, available_at=arrival, value=value, version=version)
                warning = dict(r, kind="budget_warning", record_id="warning", available_at=arrival)
                self.inputs_for([decision], [receipt, receipt.copy(), warning],
                                decision_fields=(*guarded.ledger.DECISIONS, "paid_budget_request_observed_at"))
                dest = self.root / str(i)
                guarded.run(self.inputs, dest, cutoff, self.allowed)
                def rows(name):
                    with (dest / name).open(newline="") as f:
                        return list(csv.DictReader(f))
                obs, = rows("policy_observations.csv")
                self.assertEqual(obs["budget_paid"], public)
                self.assertEqual(obs["budget_warning"], "clear" if arrival == at else "no_warning")
                self.assertNotIn("budget_truth", obs)
                self.assertNotIn("capture_probability", obs)
                self.assertEqual(rows("linked_decisions.csv")[0]["paid_status"], diagnostic)
                summary = rows("by_stratum.csv")
                self.assertEqual((summary[0]["sample_rows"], summary[1]["paid_status"]), ("1", diagnostic))
                counts = json.loads((dest / "counts.json").read_text())
                self.assertEqual(counts["decisions"], 1)
                self.assertEqual(counts.get("unrequested_budget_paid_receipts", 0),
                                 int(diagnostic == "unrequested_receipt"))
        for i, flag_time in enumerate((None, at, late)):
            prefixes = []
            for chosen in ("0", "1"):
                decision = dict(d, paid_budget_requested=chosen)
                if flag_time:
                    decision["paid_budget_request_observed_at"] = flag_time
                self.inputs_for([decision], [dict(r, available_at=at)], decision_fields=tuple(decision))
                dest = self.root / f"unobserved-{i}-{chosen}"
                guarded.run(self.inputs, dest, late, self.allowed)
                with (dest / "policy_observations.csv").open() as f:
                    prefixes.append(next(csv.DictReader(f)))
            self.assertEqual(prefixes[0], prefixes[1])
            self.assertEqual((prefixes[0]["paid_budget_requested"], prefixes[0]["budget_paid"]),
                             ("", "dispatch_unknown"))

    def test_reconciliation_and_write_failures_do_not_publish(self):
        self.inputs_for()
        previous = self.root / "previous.json"
        previous.write_text("keep")
        for symbol in ("reconcile", "write"):
            with self.subTest(symbol=symbol), patch.object(guarded.ledger, symbol, side_effect=ValueError("injected")):
                with self.assertRaisesRegex(ValueError, "injected"):
                    self.run_join()
            self.assertFalse(self.out.exists())
            self.assertFalse(list(self.root.glob(".g4-ledger-*")))
            self.assertEqual(previous.read_text(), "keep")

    def test_publication_failure_does_not_publish(self):
        self.inputs_for()
        with patch.object(guarded, "publish_directory", side_effect=OSError("injected")):
            with self.assertRaisesRegex(OSError, "injected"):
                self.run_join()
        self.assertFalse(self.out.exists())
        self.assertFalse(list(self.root.glob(".g4-ledger-*")))

    def test_second_file_failure_does_not_publish_partial_results(self):
        self.inputs_for()
        write = guarded.ledger.write

        def fail_second(path, fields, rows):
            if path.name == "by_stratum.csv":
                raise OSError("second write failed")
            write(path, fields, rows)

        with patch.object(guarded.ledger, "write", side_effect=fail_second):
            with self.assertRaisesRegex(OSError, "second write failed"):
                self.run_join()
        self.assertFalse(self.out.exists())
        self.assertFalse(list(self.root.glob(".g4-ledger-*")))

    def test_concurrently_created_destination_is_never_replaced(self):
        self.inputs_for()
        publish = guarded.publish_directory
        for populated in (False, True):
            dest = self.root / f"race-{populated}"

            def race(source, target):
                target.mkdir()
                if populated:
                    (target / "previous").write_text("keep")
                publish(source, target)

            with self.subTest(populated=populated), patch.object(guarded, "publish_directory", side_effect=race):
                with self.assertRaises(FileExistsError):
                    self.run_join(dest)
            self.assertEqual(sorted(p.name for p in dest.iterdir()), ["previous"] if populated else [])
            if populated:
                self.assertEqual((dest / "previous").read_text(), "keep")
        self.assertFalse(list(self.root.glob(".g4-ledger-*")))


if __name__ == "__main__":
    unittest.main()
