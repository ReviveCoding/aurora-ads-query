# G4 Shared-Queue Confirmation of Budget and Approval Lookup Policies

November 26, 2026. AURORA-Ads simulation study.

## Decision

Full-stream adoption remains on hold. The adaptive candidate made fewer incorrect executions than the simple rule, but its useful-execution rate missed the prespecified target by 0.065 percentage points (pp) at normal load and 1.504 pp in sustained congestion. Changing ordinary-request lookup order in the follow-up recovered only part of the congested deficit. In a separate conditional workload, choosing which of two simultaneous requests receives one paid budget check reduced errors by 46.15 per 1,000 pairs versus uniform assignment under stationary congestion. Only 438 and 77 pairs could form without extra wait in the normal and congested primary streams, respectively.

## 1. Design

U is execution with sufficient budget and valid approval before slot closure. W is an incorrect execution. Each request has a four-minute horizon and one of three equally represented initial layouts (both facts visible, approval only, or neither). Each pool mixes ordinary and repeat requests. Arms share the same arrivals, expiry, potential service replies, and allocation uniforms. All paid budget and approval traffic shares eight FCFS workers. Mean Poisson arrivals are 5.5 per minute at normal load and 10.5 in congestion. Same-minute ties follow request order. Paid work occupies a worker until completion even after an earlier subscribed receipt ends the request.

Uniform timely coverage is 80% for insufficient and sufficient budgets. Selective coverage is 60% and 95%, respectively, with 90% sensitivity and 5% false positives among timely checks. Common outages suppress budget warnings and side-denial notifications for 20 minutes per 120-minute cycle, add two service minutes to paid starts, and remove half their normally valid replies. Existing passive budget subscriptions retain the original law. All these rates are specified simulation inputs.

A positive shortage warning at an eligible high-risk execution requires paid confirmation. Under silence, every eligible opportunity has a 1/6 chance of assignment to a randomized audit. Use q = 1/2 until a pool accumulates ten mature valid labels. Thereafter use the last 24 labels to estimate shortage and set q = 3/4 if the smoothed risk is at least 25%, otherwise 1/6. A receipt must arrive and 16 further eligible, unacknowledged opportunities must elapse after dispatch before that observation affects subsequent choices. Missing receipts remain unknown.

Comparators are `rule`, `first_receipt`, `learned_2`, and candidate variants fixed at q = 1/6 or 3/4. Both primary environments require an upper 95% error-rate difference versus rule ≤0 and lower 95% useful-completion margin ≥0. The target equals rule plus 90% of learned two-step’s additional useful execution. Costs are 18 per wrong execution, 6 per missed feasible execution, 0.32 per paid budget, and 0.48 per paid approval. Full details are in the archive’s `protocol.json`.

The pilot used 16 independent pools per primary setting, each with 24,000 requests. Paired error discordance was 0.240% and 0.567%, with design effects of 1.66 and 0.46 relative to individual-request variance. The limiting endpoint was congested useful execution, with between-pool SD 0.158 pp. A 0.05 pp planning difference, two-sided 95%, and approximately 80% power selected 79 pools per setting. The pilot was excluded. The confirmation has 1,896,000 requests per setting and 13,272,000 unique requests across seven settings. Intervals use paired differences across independent pools. See `output/pilot_size.csv`.

## 2. Natural full-stream candidate

The first two rows are primary. Rate contrasts are in pp. Negative loss difference favors the candidate.

| Condition | Error-rate difference vs rule | Useful-rate margin vs target | Loss per request vs first-receipt |
| --- | --- | --- | --- |
| Normal, uniform | -0.063 [-0.070, -0.056] | -0.065 [-0.076, -0.053] | -0.0689 [-0.0705, -0.0673] |
| Sustained congestion, selective | -0.296 [-0.307, -0.285] | -1.504 [-1.539, -1.469] | -0.1323 [-0.1360, -0.1286] |
| Normal, selective | -0.031 [-0.038, -0.024] | -0.002 [-0.012, +0.008] | -0.0677 [-0.0693, -0.0660] |
| Sustained congestion, uniform | -0.347 [-0.358, -0.336] | -1.745 [-1.783, -1.707] | -0.1265 [-0.1300, -0.1229] |
| Congestion with common outage | -0.629 [-0.644, -0.614] | -3.701 [-3.758, -3.644] | -0.1274 [-0.1337, -0.1211] |
| Normal with switching coverage | -0.051 [-0.060, -0.043] | -0.056 [-0.067, -0.045] | -0.0674 [-0.0692, -0.0656] |
| Congestion with 25% shortage-label retention | -0.299 [-0.311, -0.287] | -1.539 [-1.579, -1.500] | -0.1300 [-0.1337, -0.1263] |

Under normal, uniform coverage, useful execution rates for adaptive, rule, and learned two-step were 45.954%, 44.974%, and 46.135%. Under congested, selective coverage they were 40.730%, 39.545%, and 42.532%. Direct mean loss difference versus learned two-step was −0.0552 at normal load, +0.0598 in sustained congestion, and +0.2011 in a common outage. Versus fixed q = 1/6, adaptive loss was 0.00154 higher in normal/uniform, 0.00172 lower in congested/selective, and 0.02253 higher in a common outage. These are differences under the frozen modeled costs. See `output/natural_arm_totals.csv` and `natural_contrasts.csv`.

## 3. Waiting, feedback, and effects on other requests

Ordinary requests use the same decision rule under adaptive and first-receipt. Differences in their results identify the effect of shared-service waiting caused by changes elsewhere.

| Condition | Paid calls changed per 1,000 total requests | Useful executions changed per 1,000 ordinary requests | Ordinary successes gained / lost | Candidate late paid calls |
| --- | --- | --- | --- | --- |
| Normal, uniform | -17.70 [-18.03, -17.36] | +0.50 [+0.44, +0.56] | 1,028 · 408 | 12.92% |
| Sustained congestion, selective | +3.75 [+3.52, +3.98] | +10.28 [+9.80, +10.77] | 15,586 · 2,917 | 30.91% |
| Congestion with common outage | +2.54 [+2.11, +2.97] | +10.71 [+9.98, +11.44] | 13,359 · 160 | 85.38% |

Congested mean wait per call fell from 1.82 minutes under first-receipt to 1.50 under the candidate, despite a modest rise in paid calls. With unlimited capacity on the same requests, the congested margin became +0.050 pp [0.041, 0.059]. In a common outage the gap narrowed from −3.701 to −0.228 pp. At normal load even unlimited capacity left −0.011 pp [−0.022, −0.001]. The initially both-missing repeat/busy and ordinary/nonbusy strata contributed −0.525 and −0.480 pp of the congested deficit, using all arrivals as denominator. Pool-level load and the individual busy flag are independently generated. See `output/capacity_ablation.csv` and `capacity_layout_strata.csv`.

| Condition | Eligible unacknowledged | Random audits assigned | Timely valid receipts | Receipts incorporated | Decisions at cold q = 1/2 |
| --- | --- | --- | --- | --- | --- |
| Normal, uniform | 17,141 | 2,817 | 1,722 | 1,583 | 53.76% |
| Sustained congestion, selective | 5,201 | 880 | 369 | 286 | 99.88% |
| Congestion with common outage | 11,630 | 1,921 | 55 | 49 | 100.00% |
| Congestion with 25% shortage-label retention | 5,153 | 838 | 368 | 171 | 100.00% |

In sustained congestion 5,195 of 5,201 eligible unacknowledged decisions used the cold probability. All 11,630 did so during common outages. Each pool resets independently. Pooling their receipts after the fact would overstate the evidence available to any one deployed policy.

## 4. Equal paid quantities and fees

For each pair of simultaneous, eligible, approved requests with unacknowledged budget, exactly one gets a paid budget lookup. The other executes. The selected request requires a timely valid positive receipt. Background budget and approval requests use the same workers. Each of 11 conditions used 192 pools × 768 target pairs. The study covered 1,622,016 pairs and 6,632,103 background requests. Every policy issued 5,603,352 budget calls and 2,650,767 approval calls, with exact equality of type counts and fees within each pool.

The candidate uses recent 12- and 48-minute signed-receipt histories, scores the forward and reverse predictors using the last 192 minutes of propensity-adjusted observations, and allocates 85/15 only when a predictor qualifies. Otherwise it keeps uniform allocation. In unequal-risk settings, the hidden risks are 10% and approximately 47.1%. The candidate sees neither the future risk identity nor its probability. Target W and U changes below are relative to uniform. System savings include background.

| Condition | Incorrect execution change per 1,000 pairs | Useful execution change per 1,000 pairs | System loss saved per 1,000 pairs |
| --- | --- | --- | --- |
| Stationary risk, normal load | -94.45 [-97.19, -91.71] | +36.71 [+34.88, +38.54] | +1,920.37 [+1,863.67, +1,977.07] |
| Stationary risk, congested | -46.15 [-50.04, -42.26] | +26.20 [+23.48, +28.92] | +978.56 [+878.65, +1,078.47] |
| Risk reversal every 128 min | -22.33 [-24.53, -20.12] | +12.91 [+10.93, +14.90] | +480.96 [+417.99, +543.92] |
| Risk reversal every 16 min | -0.75 [-1.22, -0.27] | +0.68 [+0.04, +1.33] | +20.18 [+1.77, +38.59] |
| Equal risks | -0.12 [-0.27, +0.02] | +0.22 [-0.18, +0.63] | +7.53 [-2.76, +17.82] |
| Feedback delayed 32 min | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] |
| 25% shortage-label retention | -3.24 [-4.01, -2.48] | +1.91 [+1.18, +2.64] | +83.82 [+59.37, +108.27] |
| Common outage | -2.71 [-3.40, -2.01] | +2.01 [+1.45, +2.58] | +62.17 [+46.39, +77.96] |
| Irregular reversals, mean 128 min | -26.41 [-29.33, -23.49] | +15.13 [+12.88, +17.38] | +552.65 [+481.03, +624.28] |
| Irregular reversals, mean 16 min | -1.72 [-2.65, -0.79] | +1.47 [+0.52, +2.43] | +46.92 [+15.63, +78.20] |
| Independent risk reassignment each minute | -0.13 [-0.44, +0.18] | -0.16 [-0.62, +0.30] | +4.68 [-11.42, +20.78] |

Both stationary conditions passed the prespecified error-reduction and system-savings criteria versus uniform. The simple 48-minute rule saved another 268.03 and 402.34 units per 1,000 pairs under stationary normal and congested load. With deterministic 16-minute reversals the signed guard saved 179.89 [134.60, 225.18] more than that simple rule. With a 32-minute publication delay neither window qualified and the guard matched uniform in every pool. In stationary congestion the background useful-completion difference was −0.34 [−1.88, +1.19] per 1,000 background requests. See `output/matched_contrasts.csv`.

| Natural-stream condition | All requests | Eligible unacknowledged | Candidates with a same-minute peer | Maximum disjoint pairs | Maximum pairs per million requests |
| --- | --- | --- | --- | --- | --- |
| Normal, uniform | 1,896,000 | 17,141 | 883 | 438 | 231.0 |
| Sustained congestion, selective | 1,896,000 | 5,201 | 155 | 77 | 40.6 |
| Congestion with common outage | 1,896,000 | 11,630 | 1,904 | 911 | 480.5 |

These upper bounds allow arbitrary matching of simultaneous candidates regardless of client or action scope. Real permissions and arrival times could further reduce the count. Estimating production savings would require the real distribution of pairing opportunities. See `output/same_minute_eligibility.csv`.

## 5. Structural follow-up

After the original confirmation and capacity comparison, the experimenters changed the ordinary policy to use the original learned two-step planner for information actions and stopping, and to require both facts to be confirmed positive before execution. The repeat policy stays fixed. Fresh seeds generated 1,896,000 cases per setting, or 5,688,000 in three settings. See `evidence/successor_protocol.json`.

| Condition | Wrong-rate difference vs rule, pp | Useful-rate margin vs target, pp | Useful-rate difference vs adaptive, pp | Loss per request vs adaptive |
| --- | --- | --- | --- | --- |
| Normal, uniform | -0.069 [-0.077, -0.061] | -0.108 [-0.119, -0.097] | -0.044 [-0.049, -0.038] | -0.0017 [-0.0021, -0.0014] |
| Sustained congestion, selective | -0.345 [-0.356, -0.334] | -1.172 [-1.199, -1.144] | +0.336 [+0.316, +0.356] | -0.0297 [-0.0311, -0.0282] |
| Congestion with common outage | -0.709 [-0.724, -0.694] | -2.822 [-2.868, -2.777] | +0.867 [+0.824, +0.910] | -0.0700 [-0.0733, -0.0667] |

In sustained congestion, useful execution rose 0.336 pp versus the previous candidate, and loss fell by 0.0297 per request. The common-outage gains were 0.867 pp and 0.0700. At normal load, 8.85 fewer calls per 1,000 requests accompanied a 0.0435 pp decrease in useful execution. Both primary conditions still fell short of the useful-completion criterion. See `output/successor_contrasts.csv`.

## 6. Operational records and next decisions

The historical inventory contained 1,296 mock SQLite databases, 114 published budget observations, and 110 version-matched balances agreeing with the same system’s final balance. Zero decisions linked to an independent operational ledger. No separate operating data were available. Shortage under real silence, approval-denial rates, real provider delay, and realized costs are unmeasured. See `evidence/prior_mock_inventory.json` and `output/operational/counts.json`.

The joiner retains unqueried and nonbusy decisions, checks issuer, request scope, version, decision-time validity, and publication time, and preserves conflicting, missing, and immature truth as unknown. It reports bounds when only some independent labels are available. All 11 synthetic ledger boundary tests passed. In the no-queue oracle comparison, 72,000 policy paths and their 288,000 field values matched the reference and independent policy implementation. See `output/oracle_comparison.json`.

The natural next test is a policy estimating on-time lookup completion from remaining time and publicly observable queued work, starting with initially both-missing repeat/busy requests, which contributed the largest single deficit. Fixed-quota tuning alone encountered sparse feedback. Equal-cost allocation warrants further evaluation where simultaneous eligible requests occur frequently. Real adoption requires a defined decision population linked to independent truth. [Shared-queue archive with all cited files](../archives/G4_Shared_Queue_Confirmation.zip) · [English queue and ledger instructions](G4_Shared_Queue_User_Guide_EN.md)
