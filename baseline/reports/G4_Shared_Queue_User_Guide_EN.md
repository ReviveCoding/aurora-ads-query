# Shared Queue and Ledger | English User Guide

Use this guide with the original shared-queue archive. Its `vendor/` directory contains the parent decision engine, transitions, fitted parameters, and frozen hashes. The prior evidence archive is `G4_Approval_Budget_Experiment_Evidence.zip`. [Study report](G4_Shared_Queue_Report_EN.md) · [Shared-queue source archive](../archives/G4_Shared_Queue_Confirmation.zip)

## Replay the original stage

On Linux, use GNU C++ 14.2.0, CPython 3.12.14, NumPy 2.3.5, pandas 2.2.3, and SciPy 1.17.0. A CPU is sufficient. With the environment installed, reproduction is offline. `std::shuffle` can generate a different request order with a different C++ standard library. Extract the archive, change into `G4_Shared_Queue_Confirmation/`, and choose a new or empty output directory.

~~~bash
sha256sum -c MANIFEST.sha256
python replay.py --out replay_output --jobs 3
python tests/verify_bundle.py replay_output
~~~

The runner builds the policy table, uses the separate pilot to set the number of pools, runs natural and equal-budget confirmation, evaluates capacity and the structural follow-up, and runs boundary tests. The verifier compares the new CSV, JSON, and other output files with `output/`. One loss unit equals 100 raw integer cost units. Real revenue and spend remain unmeasured.

| Archive location | Contents |
| --- | --- |
| `protocol.json`, `evidence/*.sha256` | Candidate, decision thresholds, simulation laws, prespecified hashes |
| `output/natural_pilot_pools.csv`, `pilot_size.csv`, `locked_size.json` | Pilot pools, sizing calculation, final number of pools |
| `output/natural_confirm_pools.csv`, `natural_contrasts.csv`, `natural_decisions.csv` | Per-pool outcomes, paired intervals, and acceptance decisions |
| `output/matched_confirm_pools.csv`, `matched_contrasts.csv` | Target pairs and background outcomes with equal query counts and fees |
| `output/diagnostic_pools.csv`, `capacity_ablation.csv`, `capacity_layout_strata.csv` | Capacity changes on the same requests and seeds, with contributions by starting state |
| `output/same_minute_eligibility.csv` | Same-minute overlap among eligible, unacknowledged candidates |
| `evidence/successor_protocol.json`, `output/successor_confirm_pools.csv`, `successor_contrasts.csv` | Fresh-seed follow-up for one frozen policy change |
| `ledger/join.py`, `ledger/empty_inputs/`, `output/operational/` | Read-only join, input schema, available operational denominators |
| `evidence/prior_mock_inventory.json`, `evidence/check_saved_sources.py` | Historical aggregate mock inventory and original read-only source audit |
| `tests/`, `output/oracle_comparison.json`, `evidence/verification.json` | Per-request comparison with the parent, queue and ledger tests, reproduction records |

## Join an independent ledger

`decisions.csv` must preserve unqueried, unacknowledged, and nonbusy requests. A decision key comprises `request_id, tenant, campaign, operation, version`. A repeat decision requires a distinct request ID. `capture_probability` is the inclusion probability in the exported decision sample (1 for a census). Population completeness must be established by the exporter.

`receipts.csv` uses `budget_warning`, `budget_paid`, `approval_warning`, and `approval_paid`. Value 1 denotes sufficient budget or valid approval, and 0 shortage or denial. The join checks scope, event time, and availability. Late-only, conflicting, and absent returns remain distinct.

`independent_ledger.csv` holds authoritative records of kind `budget` or `approval`. A row applies from `effective_from` inclusive to `effective_until` exclusive. An empty end means open-ended validity. A label published after the decision is eligible if it was effective at the decision and available by the analysis cutoff. Conflicting values leave truth unresolved. `verification=verified` designates an attested record. The join checks allowed origins and record keys. Signature authentication and organizational independence belong to the export process.

~~~bash
python ledger/join.py --input ledger/empty_inputs --out joined_example \
  --as-of 2026-11-26T00:00:00-05:00 \
  --budget-origin independent_budget_ledger --approval-origin independent_approval_ledger
~~~

For a real export supply its directory, cutoff, and independent origins. Empty inputs produce undefined rates. On a populated sample the weighted confirmed-shortage share is a lower bound. Add the weighted unresolved share for an upper bound. These are identification bounds on the captured decision population. Sampling uncertainty is a separate quantity.

## Read the output

U counts useful executions, W wrong executions, B and A paid budget and approval calls. `ordinary` denotes tier zero. `busy` is a request-level indicator drawn independently of the pool arrival rate. A late lookup completes after the deadline or at/after actual slot closure, including some requests already completed by another channel. The natural-stream late-call denominator is all paid calls.

In `natural_contrasts.csv`, `wrong_pp` compares the candidate with the simple rule, `completion_pp` is the margin against the registered mixed useful target, and `loss_vs_*` is candidate loss minus comparator loss per request. In `matched_contrasts.csv`, `system_saved_1000` is comparator minus candidate total loss including background, per 1,000 target pairs. Background-only measures use background requests as denominator. Columns `lo` and `hi` give two-sided 95% t intervals over independent pools.
