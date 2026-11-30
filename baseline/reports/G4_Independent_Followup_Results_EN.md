# Independent G4 Follow-up | Sequential Receipts and Budget Shortage Warnings

November 25, 2026

## Decision

Adopt the rule that prunes an uninformative approval lookup and acts on the first valid budget receipt as the simulation baseline. On 120,000 new requests it lowered mean loss by 1.26% versus the simple rule and recovered 70 previously missed completions. It lost zero prior completions and introduced zero incorrect executions. For repeat, busy requests, keep the shortage warning as a research candidate. Conditional on a timely simulated warning, paid confirmation recovered 154 and 152 more valid executions than immediate deferral in two independent samples. Integrating the changes on another 120,000 requests reduced errors by 20, but the upper confidence limit for the error-rate difference exceeded zero. No real campaign warning was linked to independent budget truth.

## 1. Design and samples

| Study | New requests | Purpose |
| --- | ---: | --- |
| Primary confirmation | 120,000 | Set 40,000 per starting layout (both fields available, approval only, or neither). Compare four rules and the earlier learned policy on the same requests. |
| Deadline cohort | 20,000 | Independently sample futures for ordinary, busy requests with approval known, budget unknown, a subscribed notice, and two minutes left. |
| Warning cohort | 100,000 | Generate budget truth, paid response, expiry, and warning for repeat, busy requests with approval known, budget unknown, an admissible paid lookup, and no subscription. |
| Integration | 120,000 | Freeze the combination after the primary study and run fresh seeds. Treat this as a separate sample. |

The earlier 12,000 and 60,000 requests informed design. Costs were 18 for an incorrect execution, 6 for missing a feasible change, 0.32 for paid budget, and 0.48 for paid approval. The model assumes no cancellation refund or extra operating fee. Budget and approval are fixed within a request. The policy uses only received evidence. The primary sample size, seeds, costs, and order of comparisons were locked before generation. The four loss tests follow a fixed sequence in which the next test is interpreted only after the previous one passes. Paired two-sided 95% percentile intervals use 10,000 whole-request bootstrap resamples within layout. Conditional samples are excluded from the main denominator. [Previous confirmation](G4_Confirmatory_60000_EN.md)

## 2. Primary comparison

| Policy | Loss per request | Useful completions | Incorrect executions | Paid lookups |
| --- | --- | --- | --- | --- |
| Simple rule | 0.76300 | 54,303 | 231 | 78,362 |
| Prune uninformative approval | 0.75500 | 54,303 | 231 | 76,363 |
| Prune, issue paid budget at deadline, wait for return | 0.75484 | 54,344 | 231 | 77,073 |
| Prune and act on first valid budget receipt | 0.75339 | 54,373 | 231 | 77,073 |
| Learned two-step reference | 0.74385 | 55,552 | 674 | 70,505 |

| Prespecified test order | Difference in mean loss | Paired 95% interval |
| --- | --- | --- |
| First-receipt minus rule | −0.009603 | [−0.010473, −0.008769] |
| First-receipt minus prune | −0.001607 | [−0.002417, −0.000835] |
| First-receipt minus blocking | −0.001450 | [−0.002000, −0.000950] |
| Prune minus rule | −0.007996 | [−0.008332, −0.007652] |

For 1,999 ordinary requests, the only budget query had already failed, and there was neither a retry nor a subscribed notice. An approval lookup could no longer enable execution. Pruning it saved 959.52 loss units. At 710 deadline opportunities, paid budget checks cost 227.20 and recovered 70 useful completions worth 420 in avoided task loss. Total savings were 1,152.32 and paid queries fell by 1,289. Waiting until the paid service returned recovered those 70 but lost 29 former completions. Acting on the first valid earlier receipt retained all 29. The blocking variant versus pruning alone changed mean loss by −0.000157 [−0.001130, +0.000803].

The original learned two-step policy had 0.01914 lower loss than the rule, with 1,249 additional completions and 443 additional errors. The study selected first-receipt under the objective of avoiding new errors.

## 3. Independent deadline cohort

| Same 20,000 eligible requests | Useful completions | Completion rate | Loss per eligible request |
| --- | --- | --- | --- |
| Wait for subscribed notice | 7,304 | 36.520% | 1.5795 |
| Issue paid budget, wait until service ends | 8,931 | 44.655% | 1.4114 |
| Act on first valid notice during paid lookup | 9,439 | 47.195% | 1.2590 |

First-receipt exceeded subscription-only waiting by 10.675 percentage points in useful completion [10.245, 11.100]. The threshold to justify a paid lookup at 0.32 was 5.333 points. Against waiting for the same paid call to finish, it recovered 508 additional completions and saved 0.1524 per eligible request [0.1395, 0.1656]. That saving gives a break-even estimate for any additional cost of handling the earlier receipt.

Weighting by the model’s eligibility prevalence of 0.5833% gives a population gain of 0.0623 pp, with fixed-prevalence conditional interval [0.0598, 0.0647] pp. The independent natural cohort gave 0.0583 pp [0.0450, 0.0725]. Exact model losses were 0.763527 for the rule and 0.753866 for first-receipt.

## 4. Shortage warnings in repeat, busy requests

The policy sees the warning, never the latent budget used to generate it. A late or missing warning falls back immediately to learned two-step. At most one paid confirmation can be issued, with a fee even on failure. The proposed criteria require no increase in error rate versus the rule and preservation of at least 90% of learned two-step’s useful gain over that rule. The natural sample contained 5,524 eligible requests. Under complete timely coverage, 90% sensitivity, and 5% false-positive rate, 734 warnings were issued.

| Response to the same warning | Loss per request | Total useful completions | Total incorrect executions | 90% gain-retention and error criteria |
| --- | --- | --- | --- | --- |
| Defer immediately on warning | 0.68395 | 55,301 | 191 | Completion retention failed |
| Verify and require positive proof, defer on failure | 0.67821 | 55,455 | 191 | Passed both interval criteria |
| Verify then revert to original terminal rule on failure | 0.68586 | 55,494 | 255 | Error criterion failed |

When the warning remained binding after failed verification, the policy recovered 154 more completions than deferring immediately, with the same error count. The paired loss difference was −0.005743 [−0.006907, −0.004617]. Relative to the rule, the error-rate difference was −0.0333 pp [−0.0567, −0.0100]. The candidate retained 92.23% of incremental completions, exceeding the 90% target by +0.0233 pp [+0.0065, +0.0395].

| Warning setting | Timely coverage | Useful completions | Incorrect executions | Verification requiring positive proof |
| --- | --- | --- | --- | --- |
| 90% sensitivity, 5% false positives | 100% | 55,455 | 191 | Passed both |
| Same accuracy | 90% | 55,460 | 233 | Error criterion failed |
| Same accuracy | 80% | 55,473 | 280 | Error criterion failed |
| 90% sensitivity, 10% false positives | 100% | 55,346 | 191 | Completion retention failed |
| 90% sensitivity, 0.5% false positives | 100% | 55,541 | 191 | Passed both |
| Perfect warning | 100% | 55,552 | 146 | Passed both |
| No warning | 0% | 55,552 | 674 | Error criterion failed |

Sensitivity and false-positive rate apply conditional on timely availability. These seven descriptions use common requests and random draws and report individual, marginal intervals. At 0.5% false positives, paid confirmation cost 0.000702 more per request than immediate deferral. An accurate shortage warning leaves fewer truly sufficient budgets to recover with a paid check.

In the independent 100,000 eligible requests, 9,913 had insufficient budget and 90,087 had sufficient budget. The base signal detected 8,906 shortages on time and produced 4,492 false warnings. Among sufficient budgets, 1,830 were missed after a warning because positive proof did not return in time, equivalent to 2.031% [1.940, 2.126] of all sufficient requests under this signal model.

## 5. Independent integrated policy

Freeze the combination after primary analysis. Use learned two-step with the warning intervention only on eligible repeat, busy requests. Other requests use pruning and first-receipt. Fix sensitivity at 90%, false-positive rate at 5%, and timely availability at 100%.

| Integrated trial policy | Loss per request | Useful completions | Incorrect executions |
| --- | --- | --- | --- |
| Simple rule | 0.76646 | 54,049 | 253 |
| Learned two-step | 0.74942 | 55,370 | 735 |
| First-receipt only | 0.75669 | 54,125 | 253 |
| Learned on repeat/busy, no warning | 0.75057 | 55,435 | 735 |
| Integrated, defer on warning | 0.68807 | 55,179 | 233 |
| Integrated, verify and defer on failure | 0.68249 | 55,331 | 233 |

On the same 758 warnings, integrated paid verification recovered 152 more completions than immediate deferral with the same number of errors. Compared with the simple rule, it completed 1,282 more requests and exceeded the 90% gain target by +0.0776 pp [+0.0524, +0.1023]. Errors fell from 253 to 233: 121 former errors prevented and 101 new errors. The error-rate contrast was −0.0167 pp [−0.0408, +0.0075]. Nonincrease was unresolved. No post-hoc expansion or pooling changed that decision.

## 6. Operational signal and ledger evidence

The accessible AURORA-Ads source and local runs contained 256 teacher trajectories with 375 responses, all marked `S1_MOCK`. Snapshot versions and local transaction/reservation consistency could be checked. No request paired warning arrival with independent budget truth at decision time. Available Criteo and Open Bandit data did not supply that combination either. Zero operational pairs qualified. Warning precision, coverage, and operational loss remain unmeasured. [AURORA ledger reconciliation code](https://github.com/ReviveCoding/AURORA-Ads/blob/e5abfc2f4c3ebdec27ded581edeaed29ae8d8697/src/aurora/agent_ledger_admission.py)

A qualifying observation needs request, campaign, version, eligibility, decision time, actual receipt time or explicit nonreceipt, and independent budget truth effective at decision. Direct comparison also needs paid-return and expiry times plus support for the actions under comparison. Retain late and missing warnings in the denominator to estimate timely detection among true shortages.

## 7. Verification

Reconstruction covered all 120,000 common worlds and their reference policies, the three modified rules’ loss, completions, errors, lookup counts and fees, all 5,524 natural warning opportunities, and individual outcomes of the 20,000 deadline and 100,000 warning cases. Checks enumerated 224 pruning, 144 deadline, and 72 warning future combinations over reachable states. Expiry wins a same-minute tie. A reply after early termination cannot execute twice or refund its issued fee. A clean run reproduced nine arrays and result files byte-for-byte. The archive includes the locked designs, executor, model, scripts, request arrays, layout tables, intervals, and aggregate source audit. [Follow-up source archive](../archives/G4_Independent_Followup_Evidence.zip)
