# G4 Sequential Lookup Policy for Campaign Change Requests

## Decision

On the same 12,000 simulated campaign-change requests, a learned two-step policy reduced mean loss from 0.95685 to 0.75684 versus a learned one-step policy, a 20.90% reduction. The largest benefit occurred when both budget and approval were unknown. The simple rule’s loss was 0.77444. Learned two-step minus the rule was −0.01760 [−0.04537, +0.01018]. Switching from the rule to learned two-step raised useful completion from 45.99% to 47.33% and incorrect execution from 0.21% to 0.69%. The study retained the simple rule and called for an independent comparison. Production completion, revenue, and realized savings were unmeasured.

## 1. Prior evidence and choice of task

The parent project’s integrated design v5, execution specification v6, and seven branch conditions informed task selection. The design decisions were recovered from the project conversation. Standalone files for v5 and v6 were unavailable. The following historical results retain their original comparators and populations. All G4 training and evaluation requests were generated independently.

| Asset | Historical evidence and scope |
| --- | --- |
| CAUSAL-SCALE | Single randomized Criteo ad treatment, two-million-row holdout, 20% treatment capacity. E7’s AIPW policy value exceeded HIST_C3 by 0.00040376, or 6.83%, with paired 95% interval [0.00012179, 0.00070107] for the absolute difference. Calibration RMSE fell 44.26%. [Results table](https://github.com/ReviveCoding/causal-scale/blob/1297cc89a5a64ae17956ce810eff78fe33564b32/reports/tables/prospective_summary.csv) |
| Search | On 1,500 US Amazon ESCI test queries, baseline and ABC reranker NDCG@10 were 0.64977 and 0.67606. Recall@10 was 0.57268 and 0.57421. These endpoints measure search relevance. [Search results](https://github.com/ReviveCoding/reliability-aware-ads-applied-science-framework/blob/7a08e4ab8339e16d156b0f12fb6f088a8876dbde/outputs/esci_abc_reranker_v2_metrics.json) |
| Recommendation | MOSAIC-Rec’s chronological PixelRec50K split evaluated 25,367 final queries with exact ranking across the catalog. R4’s no-history NDCG@20 difference versus content was +0.0008903. Its warm-user difference versus the sequential model was −0.0013377. Both registered criteria failed and the incumbent remained. [Locked evaluation](https://github.com/ReviveCoding/MOSAIC-Rec/blob/6f165576e49f708119451b22963812cf22acb49e/evidence/p2/p2-f00-f02-locked-summary.json) |
| Ad prediction and execution | Criteo CTR test ROC-AUC was 0.72053 for logistic regression and 0.72164 for LR+DeepFM. AURORA-Ads had budget-query, conditional-execution, and concurrent-version-change code and mock traces. The original agent study had 43 valid baseline and 44 valid DPO cases. The 43 paired cases were insufficient for its confirmation criterion. [CTR metrics](https://github.com/ReviveCoding/reliability-aware-ads-applied-science-framework/blob/7a08e4ab8339e16d156b0f12fb6f088a8876dbde/outputs/criteo_click_deepctr_gpu_v2_metrics.json) · [Task code](https://github.com/ReviveCoding/AURORA-Ads/blob/e5abfc2f4c3ebdec27ded581edeaed29ae8d8697/src/aurora/agent_tasks.py) · [Execution counts](https://github.com/ReviveCoding/AURORA-Ads/blob/e5abfc2f4c3ebdec27ded581edeaed29ae8d8697/docs/results/v1/RESULTS.csv) |
| Exposure logs and off-policy evaluation | A 10,000-row, 90-column Open Bandit sample contained 42 clicks and logged action probabilities. Its original position-level analysis had cross-fitted DR reward 0.002755, ESS 342.56, and maximum weight 277.78. It missed all three promotion criteria. [Source data](https://github.com/st-tech/zr-obp/blob/8cbd5fa4558b7ad2ba4781546d6604e4cc3e07c4/obd/bts/all/all.csv) · [Corrected analysis](https://github.com/ReviveCoding/reliability-aware-ads-applied-science-framework/blob/7a08e4ab8339e16d156b0f12fb6f088a8876dbde/outputs/open_bandit_ope_metrics_corrected.json) |
| Geographic experiments and allocation | In 500 simulated AWARE-Geo experiments, the paired normalized-regret difference versus fixed DiD was −0.002104 [−0.003465, −0.001114]. Across 16 semisynthetic ADAPT-MKT region/channel pairs, BSSA minus certainty-equivalent MPC was −129.090 [−252.796, +47.029], and MPC was retained. [Geographic experiments](https://github.com/ReviveCoding/geo-causal-bench/blob/9cbf66e2600de673e139ce08f7e303f0e308bfa4/evidence/final/confirmatory_metrics.json) · [Allocation report](https://github.com/ReviveCoding/adapt-mkt/blob/2419c9feaf13dfa7e41f0f398711937bdcc851cf/FINAL_TECHNICAL_REPORT.md) |

AURORA’s 256 local teacher trajectories recorded calls, arguments, replies, snapshot versions, outcomes, and host audit entries. They lacked the candidate sets, actual action probabilities, and G4 event/availability times required for sequential policy evaluation. Open Bandit propensities apply to item exposures. G4 therefore implemented a fixed campaign-change executor with explicit lookup logging. Prior repositories were inspected read-only. The experiment ran separately on CPU.

## 2. Task, costs, and comparisons

A change is useful if budget is sufficient, approval is valid, and the opportunity remains open. Budget and approval stay fixed within a request. Another event can close the slot. Some requests have an outstanding passive budget notice. Conditional independence, service quality, latency, and losses are inputs to this simulation.

| Fixed component | Definition |
| --- | --- |
| Starting information | Both values visible, approval only, or neither. Each layout contributes 4,000 direct-test requests. The policy observes current evidence, tier, local load, and subscription status. |
| Actions | Execute, defer permanently, query budget, query approval, or wait one minute. Each type can be queried once. Decisions are possible through minute four. Starting a lookup requires at least two minutes remaining. Legal actions are common across policies. |
| Fees and time | Budget costs 0.32 and approval 0.48 even if service fails. Service takes one or two minutes. The per-minute closing hazard is 4.5% at normal load and 16% when busy. Waiting for a subscribed notice carries no direct fee. |
| Execution | A common terminal model compares expected execution and deferral losses. Execution takes effect immediately and the outcome becomes observable one minute later. Deferral ends the request. |
| Accounting | Wrong execution costs 18. Deferring while feasible or losing a feasible slot to expiry costs 6. Those two missed-opportunity categories are mutually exclusive. Total loss adds issued fees to task loss. Latency is reported separately. |
| Samples | 1,200 randomized fit requests, 12,000 direct-evaluation requests, and 18,000 independent randomized OPE requests, with distinct seeds. Direct arms share worlds, service outcomes, state changes, executors, and prices. |

No-lookup makes an immediate decision. All-lookup queries budget then approval as long as possible. The simple rule stops on negative evidence, queries missing facts, and can wait for a subscribed notice. One-step planning considers termination after one information action. Two-step planning values a second query or wait conditional on the first response, executes only the first action, and replans at the same depth when new evidence arrives. The exact planner sees probability distributions. Both planners lack individual latent bits, future replies, expiry, and random draws. The learned transition model estimates validity, values, conditional latency, and event hazards from selected observations and exposure time. Under the original executor a paid call cannot be cancelled midway. Events arriving during the call are incorporated before the next decision.

## 3. Direct results

Means and rates below use all 12,000 requests. Time to decision and time to observable outcome are reported separately.

| Policy | Total loss | Task loss | Useful rate | Wrong rate | Unnecessary deferral | Expiry miss | Paid calls | Lookup fees | Minutes to decision | Minutes to outcome |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| No lookup | 1.74950 | 1.74950 | 37.07% | 4.03% | 17.08% | 0.00% | 0.000 | 0.00000 | 0.000 | 1.000 |
| All lookups | 1.63704 | 0.90200 | 39.77% | 0.22% | 1.48% | 12.91% | 1.865 | 0.73504 | 2.695 | 3.695 |
| Simple rule | 0.77444 | 0.52700 | 45.99% | 0.21% | 1.65% | 6.51% | 0.654 | 0.24744 | 1.100 | 2.100 |
| Exact one-step | 0.95685 | 0.79500 | 42.93% | 0.68% | 7.65% | 3.58% | 0.424 | 0.16185 | 0.626 | 1.626 |
| Exact two-step | 0.75684 | 0.53400 | 47.33% | 0.69% | 1.69% | 5.13% | 0.583 | 0.22284 | 1.001 | 2.001 |
| Learned one-step | 0.95685 | 0.79500 | 42.93% | 0.68% | 7.63% | 3.59% | 0.424 | 0.16185 | 0.628 | 1.628 |
| Learned two-step | 0.75684 | 0.53400 | 47.33% | 0.69% | 1.68% | 5.15% | 0.583 | 0.22284 | 1.003 | 2.003 |

Switching from the rule to learned two-step changed task loss by +0.00700 and paid fees by −0.02460, summing to −0.01760 total loss per request. Useful completions increased from 5,519 to 5,679 and errors from 25 to 83. The loss ranking depends on the penalties of 18 and 6.

| Policy contrast | Mean test loss difference | Paired 95% interval | Exact population loss difference |
| --- | --- | --- | --- |
| Exact two-step minus exact one-step | −0.20001 | [−0.22332, −0.17783] | −0.19733 |
| Learned two-step minus learned one-step | −0.20001 | [−0.22292, −0.17630] | −0.19733 |
| Learned two-step minus rule | −0.01760 | [−0.04537, +0.01018] | −0.01574 |
| Learned two-step minus no lookup | −0.99266 | [−1.05834, −0.92412] | −0.92229 |
| Learned two-step minus all lookups | −0.88020 | [−0.91847, −0.84339] | −0.86379 |

Intervals resample paired requests within initial layout 3,000 times. Exact enumeration integrates over the initial distribution and every subsequent transition. Learned two-step and the simple rule had population losses of 0.74779 and 0.76353 under the defined generator.

### Where the second lookup matters

| Initial information | Rule loss | Exact one-step loss | Learned two-step loss | Realized learned two-step actions |
| --- | --- | --- | --- | --- |
| Both values visible | 0.00000 | 0.00000 | 0.00000 | All 4,000 decided immediately, with 2,157 executions and 1,843 deferrals. |
| Approval only | 0.72170 | 0.83788 | 0.75718 | 1,421 requests made one paid lookup and 2,579 made none. 1,162 waited for a notice at least once. The simple rule had the lowest loss in this layout. |
| Both values missing | 1.60162 | 2.03268 | 1.51334 | 1,707 requests made both paid lookups. First actions were 2,783 budget queries, 929 approval queries, and 288 waits. |

Two ordinary requests began with the same public state and both values missing. In the first, the minute-0 budget query returned positive at minute 1, prompting an approval query and execution at minute 3. In the second, budget returned negative at minute 2, ending in deferral. One-step planning would defer in that initial state. A budget lookup becomes valuable because a positive result unlocks an informative second action.

In an expiry trace, a budget call issued at minute 0 returned at minute 2 after the slot closed at minute 1. Deferral at minute 2 matured at minute 3. Loss was 6 + 0.32 = 6.32. In another request, a subscribed notice at minute 1 enabled execution with no paid fee. Six full event-time and availability-time traces are in `results/example_paths.json`.

## 4. Errors in response and timing models

Training observed 579 actual lookups. The failed-approval latency cells had only four ordinary-load and six busy-load observations. Each Bernoulli probability used one pseudo-success and one pseudo-failure. The following Brier scores use independent observations. Lower is better.

| Predicted event (Brier score) | Independent observations | Exact model | Learned model |
| --- | --- | --- | --- |
| Selected lookup returns a valid receipt | 8,303 | 0.08984 | 0.09208 |
| Selected lookup ends in one minute | 8,303 | 0.21390 | 0.21648 |
| Newly revealed bit is positive | 5,205 | 0.18325 | 0.18629 |

Exact and learned two-step agreed on all 12,000 initial actions. They disagreed at 17 of 21,111 decision points visited by learned two-step. Every request had the same total loss, although the classification of deferral versus expiry and mean delay differed slightly. Substituting only learned response probabilities preserved total loss. Substituting only learned timing, notice, and expiry parameters increased sample loss to 0.77521. Under exact population enumeration this hybrid had loss 0.74910, or 0.00131 above exact two-step’s 0.74779. Errors in the two parameter groups need not add. These comparisons use a single fitted model under a fixed distribution and scoring rule.

## 5. What the logs identify

Each decision records the candidate set and generator version, the complete action probability vector, the selected action and probability, and start and finish times. Receipts carry event and availability timestamps. The terminal record separates decision, execution, and outcome maturity, plus task loss and fees. Missing queries, issued queries with no usable response, and deferral are distinct states. Unchosen query results are absent from the log.

| Source | Supported evaluation | Applicability |
| --- | --- | --- |
| Criteo randomized treatment | Targeting value for the observed ad treatment | No sequential lookup order, receipt-availability times, or terminal campaign-change outcome. [Dataset definition](https://ailab.criteo.com/criteo-uplift-prediction-dataset/) |
| Open Bandit, 10,000 exposures | Click reward for displayed items and positions with logged propensities | Supports the original position-level analysis. It lacks the sequential campaign-change outcome. |
| 256 mock teacher trajectories | Replay of selected tools and recorded terminal results | Candidate, propensity, and timing fields are insufficient to identify the full value of alternative G4 policies. |
| 18,000 new G4 exploration requests | Sequential IPS and SNIS on selected paths in the simulator | Every legal action has positive probability. Only wholly matching trajectories receive positive importance weight. Unobserved path-specific effects remain unresolved. [Sequential OPE methodology](https://proceedings.mlr.press/v48/jiang16.html) |

Exploration mixes uniform action choice, simple rule, and immediate terminal action in proportions 50/30/20. For a match, the trajectory weight is the product of inverse selected action probabilities. IPS uses all 18,000 requests in the denominator. SNIS divides by the weight sum. IPS intervals use layout-stratified independent-request standard errors.

| Policy | Complete matches | ESS | Maximum weight | IPS loss [95% interval] | Self-normalized loss |
| --- | --- | --- | --- | --- | --- |
| No lookup | 7,679 | 6,845 | 3.33 | 1.6956 [1.5852, 1.8059] | 1.6943 |
| All lookups | 1,128 | 283 | 120.00 | 1.5618 [1.3774, 1.7461] | 1.6737 |
| Simple rule | 6,807 | 4,099 | 44.64 | 0.7956 [0.7221, 0.8691] | 0.8005 |
| Exact one-step | 6,773 | 2,827 | 44.64 | 0.9508 [0.8532, 1.0484] | 0.9435 |
| Exact two-step | 6,602 | 3,359 | 44.64 | 0.7557 [0.6635, 0.8479] | 0.7733 |
| Learned one-step | 6,774 | 2,826 | 44.64 | 0.9568 [0.8585, 1.0551] | 0.9487 |
| Learned two-step | 6,603 | 3,355 | 44.64 | 0.7617 [0.6688, 0.8547] | 0.7788 |

Across 306 step/state/target-action cells reached on matched prefixes for learned two-step, 290 contained an observed target action. The other 16 had no conditional estimate. Replay reconstructed 145,353 direct decisions and 32,066 fit/exploration decisions from available receipts. It checked all seven primary policies, mutually exclusive task losses, fees, and pairing. The verifier rejected future receipts, unchosen lookup results, inconsistent states, missing propensities, unmatured outcomes, unsupported actions, and duplicate trajectories.

## 6. Scope retained for future work and the next experiment

| Area | Implementation and evaluation scope recorded at this stage |
| --- | --- |
| Search and serving | Bi-encoder, hard negatives, ANN, cross-encoder, exact retrieval comparator, index refresh, cache, and fallback. Keep unjudged documents unjudged. Negative examples and evaluation labels require supporting judgments. |
| Recommendation | Content, historical, and sequential recommendation. Evaluate cold-start cases separately from users and items with adequate history. |
| Advertising decisions | CTR/CVR, demand, bidding, pacing, targeting, mature labels, and budget constraints. Record observation time and conversion maturity. |
| Campaign execution | Create, prepare, edit, stop, handle concurrent changes and partial success. The first experiment evaluated the terminal change or deferral of one request. |
| Effect measurement | Sequential OPE, A/B, geo-experiments, target trials, and transportability. Define population, treatment, time, supported actions, and measurable marketplace outcomes. Exposure concentration and new-item exposure need corresponding source data. |

The original next experiment was an independent, 60,000-request paired confirmation of learned two-step versus the simple rule, with 20,000 requests per layout and a frozen task, model, costs, and latency. The primary endpoint was mean total loss difference, with useful and wrong execution reported alongside it. Scaling the first study’s interval half-width of about 0.0278 predicted about 0.0124 at the new sample size. The subsequent confirmation records the observed result. The archive’s `protocol.json`, `evidence_sources.json`, `results/`, and `verify.py` supply the design, provenance, logs, and verifier. [Initial source archive](../archives/G4_Sequential_Query_Code_Logs_Results.zip) · [Completed confirmation](G4_Confirmatory_60000_EN.md)
