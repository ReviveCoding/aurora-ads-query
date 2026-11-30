# G4 Project Summary | Sequential Evidence for Campaign Changes

November 26, 2026

G4 studies how much budget and approval evidence to collect before executing a time-limited advertising campaign change. The most reliable improvement was to act on a valid budget receipt as soon as it arrived. On 120,000 independent simulated requests, this reduced loss by 1.26% versus the simple rule and recovered 70 valid executions. No formerly useful execution was lost and no new incorrect execution occurred. Full-stream adoption of the adaptive policy remains on hold. During sustained queue congestion it retained 39.67% of learned two-step’s useful-completion gain against a 90% target. In a separate workload with exactly one lookup per concurrent pair, stable congested routing prevented 46.15 incorrect runs and added 26.20 useful runs per 1,000 pairs relative to uniform allocation. There were zero decisions with operational records linked to independent budget and approval truth. [Receipt trial](G4_Independent_Followup_Results_EN.md) · [Shared queue](G4_Shared_Queue_Report_EN.md)

## 1. Task and decision criteria

A useful execution requires an open slot, sufficient budget, and valid approval. When both facts are missing, a positive budget check may make a second approval query worthwhile, while a negative budget check can end the request immediately. This complementarity explains why a two-step planner can assign value to a first lookup even if that lookup alone cannot justify execution.

| Item | Fixed specification |
| --- | --- |
| Initial information | Both fields known, approval known and budget missing, or both missing. Record ordinary/repeat tier, local busy indicator, and budget subscription. |
| Actions | Execute, defer permanently, query budget, query approval, or wait a minute. Each paid type can be used once. |
| Time | Four-minute horizon. A new paid query needs two minutes remaining. Base service duration is one or two minutes. Only evidence available at decision time may enter the policy. |
| Environment | Budget and approval truth stay fixed within a request. Its slot can expire first. Main studies balance the three starting layouts. |
| Costs | Wrong execution 18, missed feasible run 6, paid budget 0.32, paid approval 0.48. Failed and late calls are charged. |
| Rates | Useful and incorrect execution rates use all requests as denominator. |

For feasible requests F, useful runs U, wrong runs W, and paid budget/approval counts B and A, total loss is `18W + 6(F−U) + 0.32B + 0.48A`. For the later full policy, the upper two-sided 95% bound on the W-rate difference versus `rule` must be ≤0. The lower bound for candidate useful rate minus `rule + 0.9(learned two-step − rule)` must be ≥0. Economic improvement is evaluated separately. [Initial contract](G4_Sequential_Query_Report_EN.md) · [Final criteria](G4_Shared_Queue_Report_EN.md)

## 2. Policies and evaluation

| Policy or tool | Implementation |
| --- | --- |
| Sequential planner | Compare immediate decisions, all lookups, the simple rule, and one- or two-step planning using exact or fitted transitions. Execute the first action and replan when evidence arrives. |
| First receipt | Prune an uninformative follow-up approval lookup. At the deadline, act on the first valid subscribed or paid budget receipt. The issued paid call retains its fee. |
| Warning and parallel approval | On a shortage warning, execute only after paid verification returns sufficient budget. Following a failed first approval call, a valid parallel denial arriving by the positive budget decision can veto execution. |
| Adaptive verification under silence | Use learned two-step on repeat/busy requests and first-receipt elsewhere. Hold a high-risk execution with both fields missing. Randomize paid verification when an eligible request gets no warning acknowledgement. |
| Equal-budget allocation | Allocate one budget check between two eligible requests. Compare uniform allocation, 48-slot history, and a candidate that scores 12- and 48-slot predictors against later signed receipts. |
| Replay and ledger join | Record event and availability time and action propensity. Replay common requests and service pools. Join real evidence, when available, by request scope, version, and effective time. |

Reserve a 1/6 random audit in eligible silent cases. Before ten mature signed audit labels are available, use q = 1/2. Thereafter use q = 3/4 if the smoothed shortage fraction in the last 24 labels is at least 25%, otherwise 1/6. An audit needs its actual reply and 16 subsequent eligible silent opportunities before publication. Congestion can therefore slow adaptation even when the rule is active.

Fit, direct comparison, and logged evaluation used 1,200, 12,000, and 18,000 separate requests. The old ad-exposure log did not contain campaign lookup order and decision clocks. The new behavior log records probabilities and receipt times. For learned two-step, 6,603 full paths matched and ESS was 3,355. The all-lookup comparator had ESS 283. Sixteen learned-policy target-prefix cells had no observed target action and unresolved conditional effects. [Initial study](G4_Sequential_Query_Report_EN.md)

## 3. Improvements on individual requests

| Experiment | Paired result | Interpretation |
| --- | --- | --- |
| First 12,000 requests | Mean loss 0.75684 for learned two-step versus 0.95685 for one-step, down 20.90%. The simple rule scored 0.77444. Two-step minus rule was −0.01760 [−0.04537, +0.01018]. | Planning depth helped versus one-step. The rule comparison was inconclusive. |
| Independent 60,000 | Two-step versus rule added 629 useful and 256 incorrect runs. Loss difference −0.00941 [−0.02093, +0.00224]. Repeat/busy accounted for +634 useful and all +256 net errors. | This localized the next verification test. |
| First-receipt, 120,000 | Loss 0.76300 to 0.75339, U 54,303 to 54,373, W 231 in both, paid lookups 78,362 to 77,073. Zero lost prior successes or new errors. | Adopted as the improved simulation baseline. |
| Separate 20,000 deadline cases | Completion was 36.520% waiting on the subscription, 44.655% waiting for a paid lookup to finish, and 47.195% acting on the first valid receipt. | Timely access to either channel mattered. |
| Separate 120,000 integration cases | Combining both changes reduced errors by 20 versus rule, but the upper 95% limit on the error difference was above zero. | The combination did not pass both policy criteria. |
| Parallel denial, 900,000 | U stayed at 416,679 and W fell from 1,724 to 1,541 versus the integrated policy. Retained gain versus rule was 97.94%. | The incremental effect held under the primary timely-provider assumptions. |

The natural cohorts, enriched eligibility cohorts, and replays have separate denominators. [Initial trial](G4_Sequential_Query_Report_EN.md) · [60,000 confirmation](G4_Confirmatory_60000_EN.md) · [Receipt study](G4_Independent_Followup_Results_EN.md) · [Signal study](G4_Approval_Budget_Experiment_Report_EN.md)

### Warning accuracy and timing

At about 91.5% overall availability, availability among actual shortages was 91.80% under uniform missingness and 59.65% under shortage-selective missingness. Two-minute denial made 1,847 versus 3,052 errors. Overall uptime therefore needs shortage-specific coverage measured against independent truth. In an independent 1.2-million-request cohort at 80% availability, the comparison fixed false positives at 5% and side fees, false denials, and extra decision delay at zero. The reference rule made 2,502 errors.

| Shortage sensitivity | Approval-denial delay | Useful executions | Incorrect executions | Both criteria |
| --- | --- | --- | --- | --- |
| 90% | 2 min | 554,465 | 2,896 | Failed |
| 90% | 1 min | 554,465 | 2,736 | Failed |
| 98% | 2 min | 554,465 | 2,526 | Failed |
| 98% | 1 min | 554,465 | 2,366 | Passed |

Only the tested 98% sensitivity and one-minute denial combination passed both criteria. Achievable provider quality remains unmeasured. Serially waiting an additional minute prevented 308 errors while losing 988 useful executions, increasing modeled loss. [Approval and budget study](G4_Approval_Budget_Experiment_Report_EN.md)

## 4. Independent confirmation on a shared queue

Before shared-service contention, the receipt-only developmental policy had U/W of 415,598/1,558 under uniform 80% warnings and 415,713/1,506 under selective warnings on a 900,000-request tape. Both passed the earlier interval criteria. The shared queue then charged each policy for the congestion its lookup pattern created in the form of changed waiting, completions, and expiry.

The frozen candidate entered a pilot of 16 pools × 24,000 requests per primary condition, 768,000 total. The congested completion margin set the required main size at 79 independent pools × 24,000 per condition. Budget and approval use eight FCFS workers with mean arrival rates 5.5 and 10.5 per minute. Policy contrasts pair common requests, expiry, and service draws within each independent pool. The seven settings contain 13,272,000 unique main-study requests. Uniform coverage is 80% in both truth classes, selective coverage 60% in shortages and 95% in sufficient budgets. Common outages affect warnings, side denials, and paid service for 20 out of 120 minutes. The first two rows are primary.

| Condition | Wrong-rate difference vs rule, pp | Useful-rate margin vs target, pp [95% interval] | Loss per request vs first-receipt |
| --- | --- | --- | --- |
| Normal, uniform | −0.063 | −0.065 [−0.076, −0.053] | −0.0689 |
| Sustained congestion, selective | −0.296 | −1.504 [−1.539, −1.469] | −0.1323 |
| Normal, selective | −0.031 | −0.002 [−0.012, +0.008] | −0.0677 |
| Sustained congestion, uniform | −0.347 | −1.745 [−1.783, −1.707] | −0.1265 |
| Congestion with common outage | −0.629 | −3.701 [−3.758, −3.644] | −0.1274 |
| Normal with switching coverage | −0.051 | −0.056 [−0.067, −0.045] | −0.0674 |
| Congestion with 25% shortage-label retention | −0.299 | −1.539 [−1.579, −1.500] | −0.1300 |

Under normal load, adaptive, rule, and learned two-step achieved 45.954%, 44.974%, and 46.135% useful execution, giving 84.43% gain retention. Sustained congestion gave 40.730%, 39.545%, and 42.532%, or 39.67% retention. Even 22,475 additional useful executions over the rule left a deficit of about 28,508 against a 42.234% target. The candidate prevented 8,004 rule errors and introduced 2,389, a net reduction of 5,615. All seven settings had fewer errors than rule and lower loss than first-receipt. Against learned two-step, the candidate’s loss was 0.0552 lower at normal load and 0.0598 higher under sustained congestion. Normal/selective coverage had a completion interval spanning zero. [Shared-queue study](G4_Shared_Queue_Report_EN.md)

### Sources of the completion deficit

| Explanation tested | Observation | Interpretation |
| --- | --- | --- |
| Shared service capacity | In congestion, identical requests changed from −1.504 pp below target to +0.050 pp with unlimited capacity. Paired change +1.554 pp [1.518, 1.590]. Common outages changed from −3.701 to −0.228 pp. | Capacity explained most of the congested deficit. Missing warnings and failed responses persisted in the common outage. |
| Both facts initially missing | Under congestion, repeat/busy requests contributed 0.525 pp and ordinary/nonbusy 0.480 pp of the 1.504 pp deficit. | Together these two strata explained about 67%. Pool arrival load and request-level busy status are distinct. |
| Sparse mature feedback | Of 5,201 eligible silent cases, 880 were audited, 369 timely signed results returned, and 286 entered history. Just six decisions in one of 79 pools departed from q = 1/2. All 11,630 common-outage decisions stayed cold. | Learning from past replies had little opportunity to act under congestion. |
| Effects on other requests | Relative to first-receipt the candidate issued 3.75 more calls per 1,000 requests, but mean wait fell from 1.82 to 1.50 minutes. Among ordinary cases it gained 15,586 successes and lost 2,917. | Lookup type and timing changed the service received by requests whose own policy stayed fixed. |

At normal load, even unlimited capacity left a −0.011 pp margin [−0.022, −0.001]. [Capacity and stratum analyses](G4_Shared_Queue_Report_EN.md)

## 5. Which request should receive one paid check?

Choose one of two concurrent eligible requests. The unselected request executes. The selected request requires a timely positive budget receipt. Background work shares the workers. In unequal-risk settings, the two true shortage probabilities are 10% and about 47.1%. The router observes neither the risk regime nor the next switch time. It uses signed replies returned in the previous 12 or 48 minutes and propensity-adjusted candidate scores over 192 minutes. With sufficient historical evidence, favor one side 85/15, otherwise allocate uniformly. Compare against uniform and a 48-minute history rule.

Each of 11 settings contains 192 pools × 768 pairs, together 1,622,016 target pairs and 6,632,103 background arrivals. Each policy issues exactly 5,603,352 budget and 2,650,767 approval queries, with fees matched per pool. The following contrasts are per 1,000 target pairs. Positive system savings favor the candidate and include background requests.

| Condition | W change vs uniform | U change vs uniform | Loss saved vs uniform | Loss saved vs 48-minute rule |
| --- | --- | --- | --- | --- |
| Stationary risk, normal load | −94.45 | +36.71 | +1,920.37 | −268.03 |
| Stationary risk, congested | −46.15 | +26.20 | +978.56 | −402.34 |
| Risk reversal every 128 min | −22.33 | +12.91 | +480.96 | −379.56 |
| Risk reversal every 16 min | −0.75 | +0.68 | +20.18 | +179.89 |
| Irregular reversals, mean 128 min | −26.41 | +15.13 | +552.65 | −391.64 |
| Irregular reversals, mean 16 min | −1.72 | +1.47 | +46.92 | −103.31 |
| Common outage | −2.71 | +2.01 | +62.17 | −87.73 |
| 25% shortage-label retention | −3.24 | +1.91 | +83.82 | −272.62 |
| Equal risks | −0.12 | +0.22 | +7.53 | −6.96 |
| Independent risk reassignment each minute | −0.13 | −0.16 | +4.68 | +8.42 |
| Feedback delayed 32 min | 0.00 | 0.00 | 0.00 | −315.88 |

The candidate reduced errors and total loss against uniform in both stable-risk primary environments. Under stationary congestion it prevented 46.15 errors per 1,000 pairs, 95% interval 42.26–50.04, a 16.18% relative reduction. The background useful-execution difference was −0.34 [−1.88, +1.19] per 1,000 background requests. The simple 48-minute rule saved 402.34 units more per 1,000 pairs in this setting. The guard clearly beat that rule under deterministic 16-minute reversals and reverted to uniform at 32-minute label delay.

Within 1,896,000 naturally arriving requests per setting, at most 438 normal, 77 congested, and 911 common-outage pairs could be formed in the same minute without added wait. Even gaining one direct completion per congested pair would cover at most 0.27% of the roughly 28,508-request shortfall. Indirect effects on other requests are outside this bound. [Paired and natural-stream analyses](G4_Shared_Queue_Report_EN.md)

## 6. Changing ordinary-tier lookup order

Use the existing learned two-step planner for ordinary-tier lookups and stopping. Require positive proof of budget and approval for ordinary-tier execution. Keep the repeat-tier policy fixed. A new seed family generated 5,688,000 requests in three settings. The counts below compare with the original adaptive policy on the same follow-up requests.

| Condition | Useful execution change | Incorrect execution change | New policy margin, pp [95% interval] | Loss change per request |
| --- | --- | --- | --- | --- |
| Normal, uniform | −825 | −10 | −0.108 [−0.119, −0.097] | −0.0017 |
| Sustained congestion, selective | +6,371 | −877 | −1.172 [−1.199, −1.144] | −0.0297 |
| Congestion with common outage | +16,434 | −1,788 | −2.822 [−2.868, −2.777] | −0.0700 |

Under sustained congestion U rose +0.336 pp [0.316, 0.356]. Of 6,371 additional useful executions, 4,155 were ordinary and 2,216 repeat requests. The change recovered 22.3% of the congested deficit and 23.5% of the common-outage deficit. U fell at normal load. Neither primary environment met the useful-execution target. [Follow-up specification and results](G4_Shared_Queue_Report_EN.md)

## 7. Operational validation and open questions

The mock inventory had 1,296 SQLite databases, 114 published budget observations, and 110 matching same-version final balances. These are same-system checks. No operating decisions were linked to an independent, authoritative budget and approval ledger, and no separate production export was available. Shortage among silent requests, actual service delay, and financial savings are unmeasured.

The offline joiner matches request, tenant, campaign, operation, version, effective interval, and availability time. It keeps unqueried and unacknowledged cases, distinguishes conflict, missingness, and lateness, and reports bounds for partly labeled populations. Rates are undefined for the empty input. Eleven boundary tests passed. A full shared-queue replay matched 22 output files. The no-queue oracle matched 288,000 fields in 72,000 policy paths. [Source audit](G4_Approval_Budget_Experiment_Report_EN.md) · [Ledger reference](G4_Shared_Queue_User_Guide_EN.md)

| Open question | Proposed comparison |
| --- | --- |
| Which lookup can complete before the deadline? | Estimate on-time completion using remaining time, evidence already received, and queue depth visible at decision. Start with requests missing both budget and approval. |
| Which policy should apply at each load? | A post-hoc calculation found that fixed q = 1/6 at normal, uniform coverage exceeded the useful target by +0.0085 pp, individual 95% interval [+0.00019, +0.01684]. Under sustained congestion learned two-step also had 0.027 pp fewer errors than the rule. A switching policy based on observable data needs fresh confirmation. |
| How large are real outages and cross-request effects? | Link the decision population, issue and arrival times, expiry, and independent labels, including silent and nonbusy cases. Evaluate pair routing where simultaneous eligibility occurs naturally. |

## Evidence and reproduction

| Study | Report and evidence |
| --- | --- |
| Initial task, response/latency fit, direct comparison, and logged evaluation | [Report](G4_Sequential_Query_Report_EN.md) · [Code and logs](../archives/G4_Sequential_Query_Code_Logs_Results.zip) |
| Independent 60,000-request comparison and error strata | [Report](G4_Confirmatory_60000_EN.md) · [Paired observations](../archives/G4_Confirmatory_60000_Evidence.zip) |
| First receipt, paid warning verification, and independent integration | [Report](G4_Independent_Followup_Results_EN.md) · [Evidence](../archives/G4_Independent_Followup_Evidence.zip) |
| 900,000 natural, 240,000 enriched, and 1,200,000 independent quality requests | [Report](G4_Approval_Budget_Experiment_Report_EN.md) · [Evidence and audit](../archives/G4_Approval_Budget_Experiment_Evidence.zip) |
| Shared queue, matched allocation, capacity, and ordinary-tier follow-up | [Report](G4_Shared_Queue_Report_EN.md) · [Protocols, pool tables, and ledger join](../archives/G4_Shared_Queue_Confirmation.zip) |

The shared-queue archive contains `output/natural_confirm_pools.csv`, `matched_confirm_pools.csv`, `successor_confirm_pools.csv`, `capacity_ablation.csv`, and `same_minute_eligibility.csv`. The pre-queue figures in Section 4 are the `receipt_only` results in `development/expected/g4_mature_router_eval_v1.log` in the outer kit and do not contribute to the shared-queue confirmation sample.
