import csv
from pathlib import Path
import tempfile
import unittest

from experiments.cancel_queue import run


class CancellationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.work = Path(cls.tmp.name)
        cls.binary = run.build(cls.work)

    def test_same_submission_and_neighbor_completion(self):
        item, = run.plan("fixture")
        output = self.work / "fixed"
        output.mkdir()
        totals, effect = run.run_pool(self.binary, "fixture", item, output)
        off, on = [r for r in totals if r["phase"] == "all"]
        self.assertEqual((off["n"], on["n"], off["fees_cents"], on["fees_cents"]), (25, 25, 800, 800))
        self.assertEqual((effect["saved_worker_minutes"], effect["neighbor_useful_gained"],
                          effect["all_useful_lost"], effect["delta_loss_per_request"]), (1, 1, 0, -.24))
        jobs = [r for r in run.read_rows(output / "jobs.csv") if r["id"] == "16"]
        self.assertEqual([(r["issued"], r["start"], r["finish"], r["canceled"], r["fee_cents"]) for r in jobs],
                         [("2", "4", "5", "-1", "32"), ("2", "-1", "-1", "3", "32")])
        target = [r for r in run.read_rows(output / "decisions.csv") if r["id"] == "16" and r["arm"] == "on"]
        self.assertEqual([r["action"] for r in target], ["2", "2", "3", "0"])
        self.assertEqual((target[-1]["t"], target[-1]["budget"]), ("3", "1"))
        self.assertEqual([r["p_chosen_twelfths"] for r in target], ["12"] * 4)

    def test_disabled_matches_native_on_routed_and_outage_paths(self):
        # Distinct regression seeds. No pilot or future allocation is consumed.
        for scenario in (0, 1, 2, 4):
            with self.subTest(scenario=scenario):
                item = dict(condition="regression", scenario=scenario, pool=0,
                            seed=310400001 + 10000*scenario, n=384)
                output = self.work / f"regression-{scenario}"
                output.mkdir()
                totals, effect = run.run_pool(self.binary, "regression", item, output)
                for arm in ("off", "on"):
                    all_rows, cold, later = [r for r in totals if r["arm"] == arm]
                    self.assertGreater(later["n"], 0)
                    for col in ("n", "started", "finished", "canceled", "worker_minutes", "loss_cents"):
                        self.assertEqual(all_rows[col], cold[col]+later[col])
                    self.assertEqual(all_rows["useful"] + all_rows["wrong"] + all_rows["deferred"], item["n"])
                self.assertEqual(effect["off_assigned_unpublished"], effect["off_assigned"]-effect["off_published"])
                with (output / "jobs.csv").open() as f:
                    for job in csv.DictReader(f):
                        if int(job["canceled"]) >= 0:
                            self.assertEqual((job["arm"], job["audit"], job["start"], job["finish"]),
                                             ("on", "0", "-1", "-1"))

    def test_development_allocations_and_screen(self):
        items = run.plan("pilot")
        run.check_seeds(items)
        self.assertEqual((len(items), sum(x["n"] for x in items)), (24, 57600))
        effects = [dict(condition=x["condition"], canceled=1, saved_worker_minutes=0,
                        delta_loss_per_request=0, wrong_vs_rule_pp=0, completion_margin_pp=0) for x in items]
        self.assertFalse(run.pilot_summary(effects)["development_screen_met"])
        for row in [r for r in effects if r["condition"] == "congested_selective"][:2]:
            row["saved_worker_minutes"] = 1
        self.assertTrue(run.pilot_summary(effects)["development_screen_met"])
        with self.assertRaises(ValueError):
            run.pilot_summary(effects[:-1])
