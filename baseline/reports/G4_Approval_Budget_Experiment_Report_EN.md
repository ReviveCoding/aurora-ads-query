# G4 Approval and Budget Evidence Experiment

November 26, 2026. Independent simulations and an aggregate audit of saved AURORA-Ads campaign records.

## Findings and scope

When the first approval lookup yields no usable response and the policy then checks budget, the candidate also reads a denial source scoped to that request. A denial can stop execution only if it is valid and available by the positive budget decision. In 900,000 primary requests, it retained all 416,679 useful executions of the integrated reference and reduced incorrect executions from 1,724 to 1,541. Against the simple rule, the parallel policy introduced 575 errors the rule had avoided and prevented 948 errors the rule had made.

| Warning setting | Result |
| --- | --- |
| 100% timely coverage, 90% sensitivity, 5% false positives | Two-minute parallel denial retained 97.94% of learned two-step’s useful gain over the simple rule. |
| 90% timely coverage | Parallel denial plus a hold when both facts remained unknown passed both criteria on the natural cohort. For parallel denial alone the upper error-rate limit crossed zero. The enriched sample pointed in the same direction. |
| 80% timely coverage | Base two-minute denial, 90% sensitivity, holds and supplemental lookups did not jointly satisfy the criteria. In the independent quality trial, one-minute denial plus 98% sensitivity, 5% false positives, and a both-unknown hold passed both. |
| Operational records | Zero requests linked the operational receipt time of a warning or denial, the decision time, and independent truth. |

## Design

The rule checks missing facts. The integrated policy uses the previous receipt rule outside the repeat-and-busy stratum and the frozen learned policy within it. Before certain executions with approval known and budget unknown, an on-time shortage warning triggers paid budget verification. Execution then requires a positive receipt while the slot remains open. Policies are paired on the same requests, service successes and times, and expiry. [Earlier confirmation](G4_Independent_Followup_Results_EN.md)

| Cohort | Size | Purpose |
| --- | ---: | --- |
| New natural primary sample | 900,000 | 300,000 per layout. Preserve the original probabilities within each layout. |
| Independent enrichment | 240,000 | 120,000 per repeat/busy stratum with only budget missing or both facts missing. Each stratum receives its original population weight of 0.0466667. |
| Independent 80%-coverage trial | 1,200,000 | Fix the combination and its component alternatives before sampling with new seeds after the primary study. |
| Historical integration replay | 120,000 | Reconstruct the rule, learned, first-receipt, and integrated arms before/after the warning. Excluded from new-sample counts. |

A useful execution has sufficient budget, valid approval, and an open opportunity. An incorrect execution costs 18. Missing a feasible request costs 6, paid budget 0.32, and standard approval 0.48. The parallel channel has a zero base fee varied separately. Time is in simulated minutes. The paired upper 95% limit for candidate minus simple-rule error rate must be ≤0, and the lower limit for useful completion above the rule plus 90% of learned incremental gain must be ≥0. The primary and independent rescue candidates used 6,000 paired bootstrap replicates within layout. Sensitivity analyses used paired stratified intervals, or 100-request blocks for shared outages. Secondary intervals are individually nominal 95% intervals. Production weights and service levels are unknown.

## 1. Approval evidence

| Policy on the primary cohort | Useful completions | Incorrect executions | Mean loss per request |
| --- | --- | --- | --- |
| Simple rule | 407,421 | 1,914 | 0.76178 |
| Integrated policy | 416,679 | 1,724 | 0.67949 |
| Integrated plus both-unknown hold | 416,175 | 1,573 | 0.67983 |
| Integrated plus two-minute parallel denial | 416,679 | 1,541 | 0.67583 |
| Integrated plus parallel denial and both-unknown hold | 416,175 | 1,390 | 0.67617 |

P2 reduced errors by 10.61% relative to the prior integrated policy. Its mean loss difference was −0.00366 [−0.00418, −0.00312]. Versus the rule, its error-rate difference was −0.04144 pp [−0.04978, −0.03300], and its completion margin was +0.08337 pp [+0.07467, +0.09256]. The original integrated policy also passed both criteria under complete timely availability. The 183 avoided errors quantify the incremental value of P2. Adding a both-unknown hold to P2 prevented another 151 errors but lost 504 useful completions. The 3,024 units of missed completion cost exceeded the 2,718 saved from errors by 306.

### Latency and quality of the approval source

All rows compare with the integrated policy at full budget-channel availability. Of 4,071 parallel dispatches, 2,232 had a positive budget response before closure. In 308 of those, approval was truly denied. A missing, wrong-scope, or late denial provided no affirmative approval evidence.

| Approval-source setting | Errors prevented | Useful completions lost | Total loss saved before additional fees |
| --- | --- | --- | --- |
| Parallel, one minute | 308 | 0 | 5,544 |
| Parallel, two minutes | 183 | 0 | 3,294 |
| Parallel, three minutes or no reply | 0 | 0 | 0 |
| Two minutes, 80% arrival | 160 | 0 | 2,880 |
| Two minutes, 15% scope/version mismatch | 159 | 0 | 2,862 |
| Two minutes, ledger captures 70% of real denials | 115 | 0 | 2,070 |
| Two minutes, false denial of valid approval at 1% / 5% / 20% | 183 / 183 / 183 | 11 / 56 / 242 | 3,228 / 2,958 / 1,842 |
| Side call delays 10% of relevant decisions by one minute | 194 | 91 | 2,946 |
| Serial one-minute wait after positive budget receipt | 308 | 988 | −384 |

Serial waiting began only on the 2,232 timely positive budget responses. The base two-minute channel’s break-even fee was 0.809 per dispatch, with paired ratio-bootstrap interval [0.695, 0.923]. Charging 0.65 per dispatch gave a mean loss difference of −0.00072 [−0.00124, −0.00020] versus the prior integrated policy. A fee of 1.00 gave +0.00086 [+0.00034, +0.00138]. Further delay or false denial lowers the affordable fee.

## 2. Missing budget evidence and additional verification

The provider can report a shortage, explicitly acknowledge a check with no shortage warning, or leave coverage unknown at decision time. Half the noncovered responses arrive late and half are permanently missing. Of 41,748 eligible requests, 4,146 actually had insufficient budget.

| Budget channel | Overall timely coverage | Timely coverage among true shortages | Timely detection among true shortages | Two-minute parallel errors | Two-minute parallel plus hold errors |
| --- | --- | --- | --- | --- | --- |
| Full availability | 100.00% | 100.00% | 90.06% | 1,541 | 1,390 |
| Uniform 90% | 90.04% | 90.47% | 81.50% | 1,896 | 1,745 |
| Uniform 80% | 79.76% | 79.69% | 71.49% | 2,311 | 2,160 |
| Uniform 91.5% | 91.53% | 91.80% | 82.68% | 1,847 | 1,696 |
| Missingness concentrated among shortages | 91.51% | 59.65% | 53.62% | 3,052 | 2,901 |
| Both channels down in 100-request blocks | 90.47% | 90.98% | 81.93% | 1,888 | 1,737 |
| No budget warnings | 0% | 0% | 0% | 5,275 | 5,124 |

Uniform 91.5% coverage and shortage-selective missingness differed by only 0.02 pp in overall availability, yet P2’s error count differed by 1,205. Overall availability, timely coverage among actual shortages, and sensitivity among timely covered shortages require separate denominators.

At 90% uniform coverage, verifying fractions 0, 1/6, 1/2, and 1 of unacknowledged cases changed P2 errors from 1,896 to 1,838, 1,711, and 1,501. Useful completions were 416,762, 416,521, 416,003, and 415,247. At 1/6 the upper error limit was +0.00062 pp, and at 1/2 the lower completion margin was −0.00204 pp. No fraction passed both. P2 plus a both-unknown hold with no additional random verification passed at 1,745 errors and 416,258 useful completions. At 80%, none of the four basic policies crossed with the four registered fractions passed both criteria.

When outage status was assumed known at admission, routing unavailable requests to first-receipt and using P2 plus the hold for the other requests at 80% coverage yielded 1,531 errors and 414,555 completions. The completion criterion failed. A service that observes failure only near execution would face a different information set. Even at full coverage, reducing sensitivity from 90% to 75% gave P2 416,679 completions and 2,175 errors, failing the error criterion. Holding sensitivity at 90% but increasing false positives from 5% to 10% left errors at 1,541 and reduced useful completions to 415,924, failing retention.

## 3. Independent confirmation at 80% timely coverage

All four policies use a both-unknown hold, 5% false positives, and zero added wait, fee, or false denial from the side call. The simple rule made 542,512 useful and 2,502 incorrect executions on these 1.2 million requests.

| Shortage sensitivity | Parallel denial time | Useful completions | Incorrect executions | Wrong-rate difference vs rule [paired 95% interval] | Both criteria |
| --- | --- | --- | --- | --- | --- |
| 90% | 2 min | 554,465 | 2,896 | +0.03283 pp [+0.02467, +0.04109] | Failed |
| 90% | 1 min | 554,465 | 2,736 | +0.01950 pp [+0.01158, +0.02759] | Failed |
| 98% | 2 min | 554,465 | 2,526 | +0.00200 pp [−0.00583, +0.00992] | Failed |
| 98% | 1 min | 554,465 | 2,366 | −0.01133 pp [−0.01925, −0.00350] | Passed |

Compared with the two-minute, 90%-sensitivity arm, faster denial prevented 160 errors, higher sensitivity prevented 370, and both changes prevented 530. The combined arm’s useful margin was +0.03841 pp [+0.02989, +0.04691]. U was identical across all four arms because the false-positive rate on sufficient budgets and false-denial rate on valid approvals were fixed. Only shortage detection changed. The trial supports the one tested combination. The minimum sensitivity and a real provider’s ability to meet the joint assumptions remain unknown.

## 4. Independent enrichment and exact calculations

All primary error discordances occurred in two initially identifiable repeat/busy strata. Among 42,018 with only budget missing, 193 errors were new and 273 prevented. Among 41,801 with both facts missing, 382 were new and 675 prevented. The other 816,181 requests had zero paired error differences. These predecision strata defined the independent enrichment.

| Condition | Wrong-rate difference, natural cohort | Wrong-rate difference, 240,000 enriched requests reweighted |
| --- | --- | --- |
| Full, two-minute parallel | −0.0414 pp [−0.0498, −0.0330] | −0.0448 pp [−0.0497, −0.0398] |
| 90%, two-minute parallel | −0.0020 pp [−0.0112, +0.0072] | −0.0017 pp [−0.0071, +0.0037] |
| 90%, two-minute parallel plus hold | −0.0188 pp [−0.0277, −0.0098] | −0.0179 pp [−0.0232, −0.0127] |
| 80%, two-minute parallel plus hold | +0.0273 pp [+0.0177, +0.0370] | +0.0238 pp [+0.0181, +0.0295] |

Exact enumeration of the original model at 90% sensitivity and 5% false positives gave the shortage-specific coverage needed for mean error to remain at or below the rule. The boundaries were 94.95% without parallel denial, 90.22% with two-minute denial, and 86.54% when adding the both-unknown hold. These are boundaries for model expectations. A finite-sample confidence criterion or a production service-level guarantee is a different quantity.

## 5. Audit of saved project records

The read-only AURORA-Ads inventory covered 1,296 campaign-state databases and 3,964 audit events. It contained 294 mock authorizations and 286 mock commits, with no recorded approval-denial or budget-shortage warning events. A subset of 23 databases named for revocation contained 46 campaign creations and 17 preparations, with no records establishing approval or denial. An empty approval table was treated as missing evidence. [Mock authorization and budget code](https://github.com/ReviveCoding/AURORA-Ads/blob/e5abfc2f4c3ebdec27ded581edeaed29ae8d8697/src/aurora/tools.py#L91-L110)

All 114 saved budget snapshots became available before expiry. All 110 matching tenant/campaign/final-version records agreed on the remaining balance. Four snapshots had a different version. This verifies consistency within the mock system. Two 256-trajectory teacher files contained 309 and 375 responses, all `S1_MOCK`. Possible overlap precluded adding their request counts. Zero pairs qualified for measuring live ledger delay, false denials, missing warnings conditional on shortage, or financial impact. [Stored ledger reconciliation](https://github.com/ReviveCoding/AURORA-Ads/blob/e5abfc2f4c3ebdec27ded581edeaed29ae8d8697/src/aurora/agent_ledger_admission.py)

An operational observation requires request, tenant, campaign, action, effective version, decision time, receipt validity and arrival, coverage acknowledgement, and independent budget truth. Keep absent and late warnings in the denominator. The read-only evaluator accepts only properly scoped, timely, attributable evidence. Authenticating real signatures and connecting independent ledgers remain external dependencies. There was no live campaign execution or ad spend.

## 6. Reproduction

`output/policy_matrix.csv` contains policy/environment counts, contrasts, extra calls, fees, and both criteria. Use `approval_stress.csv` for side-channel delay and false denial, `side_fee.csv` for fees, `signal_noise.csv` for classification, `degraded_independent.csv` for the 80% factorial, and `enriched_risk.csv` for weighted enrichment. Five archived policies were reconstructed request by request on 120,000 prior requests. On the new simulated evidence, 166,992 warning decisions and 47,013 approval dispatches were checked against scalar receipt calculations. All 28 provenance, scope, version, and time-boundary checks passed. Two clean directories reproduced all 22 outputs by SHA-256. Replays and enriched samples did not change the confirmatory denominators. [Approval and budget archive](../archives/G4_Approval_Budget_Experiment_Evidence.zip) · [Previous 120,000-request archive](../archives/G4_Independent_Followup_Evidence.zip)
