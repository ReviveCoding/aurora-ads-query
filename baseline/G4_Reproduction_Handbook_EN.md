# G4 Reproduction Handbook | Sequential Lookup and Execution Decisions for Advertising Campaign Changes

November 26, 2026. The original report calls the project “G4 Sequential Lookup Policy for Campaign Change Requests.” Initial protocol ID `G4-campaign-change-1.0`.

A campaign change can proceed when the budget is sufficient and approval is valid. If either fact is unknown, the decision system can purchase a lookup or wait for a subscribed notification. The opportunity to execute can expire while the system waits. A paid lookup can also delay other requests that share the service. G4 studies which evidence to obtain, when to act on it, and when to defer.

The clearest improvement was to act on the first valid budget receipt. On 120,000 independently simulated requests, this rule completed 70 additional valid changes and issued 1,289 fewer paid lookups than the simple rule. Both made 231 incorrect executions. A later adaptive policy faced a different constraint. With eight shared workers under sustained congestion, it retained 39.67% of the learned policy’s gain in valid completions over the simple rule. The prespecified target was 90%. A separate result about allocating one lookup between two concurrent requests applies to that conditional workload. All performance figures in this handbook come from simulation.

## 1. Reproduce the project

The ZIP contains the handbook, runner, source code, protocols, fitted model, synthetic request data, expected outputs, study reports, and verification records. Extract it into an empty directory. The handbook and `reproduce.py` are at its root. After installing the dependencies, the experiments run on a CPU without additional data downloads, a service account, or API credentials.

The reference environment used Linux x86_64, CPython 3.12.14, GNU g++ 14.2.0 with libstdc++ and C++17, NumPy 2.3.5, SciPy 1.17.0, and pandas 2.2.3. Make `g++` and `sha256sum` available on PATH. On Windows, the same commands can be used inside WSL with the Linux toolchain. For byte-for-byte agreement, match the Python and C++ library versions. The initial run records the Python version. A different C++ standard library can shuffle requests in a different order with the same seed.

~~~bash
unzip G4_Reproduction_Kit_EN.zip -d g4-reproduction
cd g4-reproduction
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
sha256sum --quiet -c MANIFEST.sha256
python reproduce.py check
python reproduce.py run --out ../g4-run --jobs 3
~~~

`check` verifies the SHA-256 hashes of 37 frozen source files. `run` extracts the selected stage into its own directory, generates the data, and compares fresh outputs with their archived counterparts. Each comparison requires exact bytes. The terminal prints the number of matching files, and `../g4-run/<stage>/verification.json` records their hashes and elapsed time. For another run, choose a new output path or select stages that have not yet run in that directory.

| Task | Command |
| --- | --- |
| Generate data, fit the model, and run the initial comparison | `python reproduce.py run --out ../g4-first --stages initial` |
| Run the 60,000-request confirmation, the receipt follow-up, and the budget/approval experiments | `python reproduce.py run --out ../g4-confirm --stages confirmation followup signals` |
| Reproduce pre-queue exploration, independent checks, and the policy that learns from mature receipts | `python reproduce.py run --out ../g4-dev --stages exploration development` |
| Run the shared queue, equal-budget allocation, capacity comparison, ordinary-request follow-up, and ledger tests | `python reproduce.py run --out ../g4-queue --stages queue --jobs 3` |

Each stage includes the frozen inputs it needs from earlier stages. `--jobs` controls parallel scenario workers for the C++ queue replay. The `initial` stage refits the model. Later stages use the frozen fit. The experiments do not estimate variation across refitting seeds. English reports are under `reports/`. The relative links in this handbook resolve inside the extracted English kit. The original source-language evidence is retained for hash verification. [Initial study](reports/G4_Sequential_Query_Report_EN.md) · [Shared-queue study](reports/G4_Shared_Queue_Report_EN.md)

## 2. Data sources, samples, and units

The inputs are synthetic campaign-change requests. One `world` contains a request’s initial state, latent budget and approval, expiry and subscribed-notice times, and service outcome and duration by issue time and lookup type. Policies being compared receive the same world. A policy reads only the public state and receipts available at its decision time. The simulator and verifier can inspect unobserved potential outcomes to identify requests on which a new policy gained a valid completion, lost one, or introduced an error.

The original `evidence_sources.json` documents the Open Bandit Dataset BTS exposure/click sample reviewed during task selection (10,000 rows, 90 columns, 42 clicks) and the AURORA-Ads mock histories. An exposure propensity does not specify which lookup action was available or selected at each campaign-change decision. G4 generated its own randomized action logs. Section 9 describes the available operational evidence.

| Stage | Unique or conditional sample | Allocation and seeds |
| --- | --- | --- |
| initial | 1,200 fit requests, 12,000 direct-evaluation requests, 18,000 independent behavior-log requests | The three sample sizes per initial layout are 400 / 4,000 / 6,000. World seeds 271031 / 339173 / 801127. Fit and evaluation behavior-action seeds 278917 / 814763. Bootstrap base 381127. |
| confirmation | 60,000 independent requests | 20,000 per layout. World 339174, bootstrap 381128. Replaying `rule` and `learned_2` produces 120,000 observed trajectories. |
| followup | 120,000 natural requests, 20,000 deadline-eligible requests, 100,000 warning-eligible requests, 120,000 independent integration requests | Natural world 339175, natural warning 471509, deadline 471503, conditional warning 471511, bootstrap base 381129. Integration world 339176, signal 471517, inference 381130. |
| signals | Replay of 120,000 integration requests, 900,000 new natural requests, 240,000 enriched high-risk requests, independent 1,200,000-request signal-quality study | Natural/enriched worlds 61044261 / 61044262 and signals 71044261 / 71044262, bootstrap base 81044261. Quality study world / signal / bootstrap 61044263 / 71044263 / 81044267. |
| exploration and development | Reuse of earlier natural and quality cohorts, new 900,000-request development and 900,000-request fixed-fraction confirmation cohorts, then a separate 900,000-request mature-receipt cohort | Multiple analyses of the same world seed count as one cohort. Pre-queue paired-allocation studies used 256 × 512, 256 × 512, and 320 × 512 pairs. Section 6 gives the seed derivation. |
| queue, pilot and confirmation | 768,000 pilot requests and 13,272,000 independent main-study requests | The pilot used 2 settings × 16 pools × 24,000 and the main study used 7 settings × 79 pools × 24,000. Seed bases 88410000 / 94750000. |
| queue, equal-budget allocation | 11 settings × 192 pools × 768 pairs = 1,622,016 target pairs, plus 6,632,103 background requests | Seed base 75160000. Each pair contains two target requests. Comparisons pair the same requests across allocation policies. |
| queue, ordinary-request follow-up | 3 settings × 79 pools × 24,000 = 5,688,000 requests | Seed base 117750000. The capacity comparison reuses the main-study seeds. The follow-up policy uses fresh seeds. |

The initial generator consumes Python `random.Random` draws in sequence. Within a layout it draws request tier, local busy indicator, budget and approval, subscription, expiry, subscribed receipt time, then both service types at each admissible issue time. Reordering draws changes the individual requests even when the distributions match. Later protocols freeze separate signal and bootstrap streams. The queue simulator uses a C++ generator and shuffle.

### Base environment

Time is discrete, with a four-minute horizon. The three initial layouts have equal counts. `both_visible` reveals budget and approval, `one_missing` reveals approval only, and `both_missing` reveals neither. Repeat tier has probability 0.35, and the independently drawn local busy indicator has probability 0.40. Budget sufficiency and valid approval are conditionally independent given tier and remain fixed throughout a request. The probabilities of an outstanding budget subscription in those three layouts are 0, 0.40, and 0.18.

| Bernoulli probability | Ordinary tier or nonbusy service | Repeat tier or busy service | Condition |
| --- | --- | --- | --- |
| Sufficient budget, valid approval | 0.62, 0.64 | 0.90, 0.87 | By request tier |
| Valid paid response, budget then approval | 0.94, 0.96 | 0.80, 0.84 | By local busy status |
| One-minute return on success, budget then approval | 0.80, 0.52 | 0.34, 0.61 | Otherwise two minutes |
| One-minute end on failure, budget then approval | 0.32, 0.28 | 0.16, 0.26 | Failure yields no usable receipt |
| Expiry per minute while the slot is open | 0.045 | 0.16 | Discrete hazard at minutes 1 through 4 |
| Budget notice per minute while subscribed | 0.74 | 0.48 | Until the notice arrives |

The base generator uses time 5 for an event absent through minute 4. A request can issue each paid lookup type once, at time 0, 1, or 2. The `all` comparator issues an available lookup even when the cache already contains the value. At minute 3 an open request can wait or terminate. At minute 4 it can only terminate. If service completion coincides with slot expiry, the slot is already closed. A subscription can deliver a receipt during a paid call. The initial executor normally waits for the paid call to end. In a specified state, `first_receipt` responds earlier to the subscribed notice. The outcome occurs at termination and becomes observable one minute later. See `make_world`, `advance`, and `settle` in the initial archive’s `campaign.py`.

### State, actions, and loss

The public-state tuple is `(layout, tier, busy, pending, time, slot_open, budget, approval, tried)`. Budget and approval are coded −1 for unknown, 0 for insufficient or denied, and 1 for sufficient or approved. The two low-order bits of `tried` mark the budget and approval lookups already issued. A paid receipt with `value: null` means no valid reply. Actions are `execute`, `defer`, `budget`, `approval`, and `wait`. Deferral ends a request. Waiting advances the clock to a new decision.

Let F count requests with sufficient budget and valid approval, U count those successfully executed while the slot was open, and W count incorrect executions. B and A count paid budget and approval lookups issued. Total modeled loss is `18 W + 6 (F − U) + 0.32 B + 0.48 A`. Divide by the number of requests N for mean loss. The raw files store integer hundredths, so the four coefficients there are 1800, 600, 32, and 48. An issued lookup incurs its charge even if it fails, becomes unnecessary, or finishes after the deadline. Waiting can cost a feasible completion through expiry.

For a terminal decision, plug the observed bits or their fixed tier-specific priors into the product p for feasibility. Execute an open slot when `18 (1−p) < 6 p`, equivalent to p > 0.75. Ties defer. For a repeat request with both facts unknown, p = 0.90 × 0.87 = 0.783. The immediate terminal policy executes. A planner can instead choose a lookup after accounting for its price and the risk of expiry. A feasible request that expires still contributes to F−U.

## 3. Models and decision policies

| Policy ID | Decision rule |
| --- | --- |
| `none` | Apply the terminal decision to the current information. |
| `all` | Issue an admissible paid budget lookup, then approval if still admissible, then terminate. A cached value does not suppress an otherwise eligible lookup in this comparator. |
| `rule` | Terminate on a closed slot or negative evidence. For missing fields, try budget then approval, skipping a paid budget lookup while a subscribed notice is pending. If budget is unresolved and a subscription is pending, wait one minute when possible. |
| `exact_1`, `exact_2` | Use the generator’s transition probabilities to evaluate at most one or two information actions, respectively, before a terminal choice. |
| `learned_1`, `learned_2` | Use the same search with transition parameters estimated from behavior logs. All planners use the common terminal decision and terminal loss. |
| `response_only_2`, `timing_only_2` | Use learned response and success probabilities with exact timing, or exact response with learned timing. These hybrids isolate the two groups of transition parameters. |

At depth 0 the planner returns the terminal action and its expected loss. At depth d it compares this value with `cost(a) + Σ P(s′ | s,a) V(d−1,s′)` for each admissible information action a. Both a lookup and a wait consume one information action. The planner enumerates lookup response and duration, expiry, a possible subscribed notice, and newly revealed bits. It sums probability mass for identical successor states. With constant per-minute hazard h, the probability of at least one event over Δ minutes is `1−(1−h)^Δ`. The implementation replaces its current best action only if `expected < loss − 1e−9`. It executes the first action, observes the new state, and plans again at the configured depth. Exact population loss is evaluated separately by enumerating initial states and transitions under the true model for a fixed policy. See `planning.py`.

At each logged decision the exploration policy mixes uniform random choice among legal actions (50%), the simple rule (30%), and immediate termination (20%). When components suggest the same action, their probabilities add to the recorded `p_chosen`. The 1,200 training trajectories supply selected-action observations. Successful lookups of missing fields estimate the positive-bit rate by tier and type. All attempted lookups estimate success by busy status and type. Return duration is fitted separately for successes and failures. Expiry and subscribed-notice hazards use event counts and actual exposure minutes. Every Bernoulli cell uses Beta(1,1) smoothing, `(events+1)/(exposure+2)`. The table rounds the estimates. Full precision and the underlying counts are in `initial/generated/learned_model.json` and `fit_cell_counts.csv`.

| Estimated probability | Ordinary tier or nonbusy | Repeat tier or busy |
| --- | --- | --- |
| Positive bit by tier, budget and approval | 0.576389, 0.708861 | 0.857143, 0.825000 |
| Lookup success by load, budget and approval | 0.913043, 0.967320 | 0.727273, 0.916667 |
| One-minute response given success | 0.805263, 0.442953 | 0.333333, 0.641026 |
| One-minute end given failure | 0.421053, 0.333333 | 0.125000, 0.375000 |
| Expiry per minute | 0.037936 | 0.146512 |
| Subscribed notice per minute | 0.776699 | 0.432836 |

The exact and learned two-step planners achieved the same mean loss in the direct sample. Their probability estimates were evaluated independently with Brier score and log loss in `response_latency_scores.csv`. These results condition on the stated costs, the simulated distribution, and one fitted model.

### Trace a request

In `initial/generated/example_paths.json`, `pair_positive_then_other_lookup` is request `direct_evaluation/both_missing/00024`. It issues a budget lookup at minute 0, receives positive evidence at minute 1, issues an approval lookup, and executes at minute 3. The two charges total 0.80, so `loss_cents` is 80. In `expired_during_lookup`, a budget lookup at minute 0 ends in deferral at minute 2. The missed feasible execution costs 6 and the lookup costs 0.32, for a total of 6.32. Four further traces cover immediate execution, a single lookup, a subscribed notice, and stopping after a negative receipt.

## 4. Direct policy evaluation and independent confirmation

The following policies faced the same 12,000 requests. Loss and fees are per request. U and W are counts. Population loss comes from exact enumeration under the generator.

| Policy | Mean loss | Population loss | U | W | Mean paid fee |
| --- | --- | --- | --- | --- | --- |
| none | 1.74950 | 1.67008 | 4,448 | 483 | 0.00000 |
| all | 1.63704 | 1.61158 | 4,772 | 26 | 0.73504 |
| rule | 0.77444 | 0.76353 | 5,519 | 25 | 0.24744 |
| exact_1 | 0.95685 | 0.94512 | 5,151 | 81 | 0.16185 |
| exact_2 | 0.75684 | 0.74779 | 5,679 | 83 | 0.22284 |
| learned_1 | 0.95685 | 0.94512 | 5,151 | 81 | 0.16185 |
| learned_2 | 0.75684 | 0.74779 | 5,679 | 83 | 0.22284 |
| response_only_2 | 0.75684 | 0.74779 | 5,679 | 83 | 0.22284 |
| timing_only_2 | 0.77521 | 0.74910 | 5,590 | 62 | 0.22821 |

Learned two-step reduced mean loss by 0.20001 compared with learned one-step, a 20.90% reduction with a paired 95% interval of [−0.22292, −0.17630] for the difference. Against the simple rule, the difference was −0.01760 [−0.04537, +0.01018]. The independent confirmation would select learned two-step only if its exact population loss was lower and the upper confidence limit for its direct loss difference was below zero.

| Common 60,000 requests | Simple rule | Learned two-step | Learned minus rule |
| --- | --- | --- | --- |
| Mean total loss | 0.761076 | 0.751661 | −0.009415 |
| Useful executions | 27,059 | 27,688 | +629 |
| Incorrect executions | 129 | 385 | +256 |
| Expired feasible requests | 3,868 | 3,204 | −664 |
| Paid lookups | 39,263 | 35,281 | −3,982 |

In 60,000 new requests the exact population losses were 0.747790 for learned two-step and 0.763527 for the rule. The direct loss difference was −0.009415 [−0.020929, +0.002242], so the registered decision retained `rule`. Learned two-step added 629 useful completions and 256 incorrect executions. Repeat, busy requests accounted for +634 useful completions and +256 incorrect executions. Holding the realized paths fixed, the break-even penalty for an incorrect execution was 20.2065625. Changing the penalty and replanning would require a separate evaluation. [60,000-request confirmation](reports/G4_Confirmatory_60000_EN.md)

### Off-policy evaluation from the behavior log

For each of the 18,000 independent logged trajectories, a deterministic target receives weight `w = 1/∏ p_chosen` if its actions match all observed decisions, and zero after any mismatch. Trajectory inverse propensity scoring (IPS) is `Σ(wL)/N`, self-normalized IS (SNIS) is `Σ(wL)/Σw`, and effective sample size (ESS) is `(Σw)²/Σ(w²)`. Weights are unclipped. IPS uses a normal-approximation interval with layout-specific variances. The direct comparisons use 3,000 paired bootstrap resamples of whole requests within initial layout.

| Policy | Fully matching paths | ESS | Maximum weight | IPS [95% interval] | SNIS |
| --- | --- | --- | --- | --- | --- |
| none | 7,679 | 6844.8 | 3.33 | 1.69556 [1.58519, 1.80592] | 1.69430 |
| all | 1,128 | 283.5 | 120.00 | 1.56176 [1.37744, 1.74608] | 1.67372 |
| rule | 6,807 | 4098.7 | 44.64 | 0.79559 [0.72213, 0.86906] | 0.80053 |
| exact_1 | 6,773 | 2827.4 | 44.64 | 0.95081 [0.85318, 1.04844] | 0.94350 |
| exact_2 | 6,602 | 3358.5 | 44.64 | 0.75573 [0.66352, 0.84793] | 0.77331 |
| learned_1 | 6,774 | 2825.8 | 44.64 | 0.95681 [0.85849, 1.05513] | 0.94867 |
| learned_2 | 6,603 | 3354.9 | 44.64 | 0.76173 [0.66879, 0.85467] | 0.77879 |

Of 306 observed target-prefix state/action cells for `learned_2`, 290 included at least one observation of the target’s action. Conditional effects in the remaining 16 cells are unresolved in this sample. For `all`, the maximum trajectory weight was 120 and ESS was 283.5, illustrating the limited precision for long action sequences.

## 5. Individual receipts and signals from two providers

### Act on the first valid receipt

`prune` skips a follow-up approval lookup when an ordinary-tier request has already tried budget unsuccessfully, both values are still unknown, and there is no subscribed budget notice. `blocking` adds a paid budget lookup when an ordinary, busy request has two minutes left, confirmed approval, unknown budget, a pending budget notice, and an admissible paid budget lookup. It waits for the paid result. `first_receipt` issues the same call but acts immediately if the subscribed notice arrives first while the slot is open. Both policies pay for the issued call.

| Policy on 120,000 requests | U | W | Paid calls | Loss per request |
| --- | --- | --- | --- | --- |
| rule | 54,303 | 231 | 78,362 | 0.762996 |
| prune | 54,303 | 231 | 76,363 | 0.755000 |
| blocking | 54,344 | 231 | 77,073 | 0.754843 |
| first_receipt | 54,373 | 231 | 77,073 | 0.753393 |
| learned_2 | 55,552 | 674 | 70,505 | 0.743853 |

The natural cohort contained 1,999 opportunities to prune an approval lookup and 710 opportunities to race the two budget channels at the deadline. Mean loss for `first_receipt − rule` was −0.009603 [−0.010473, −0.008769]. Request-level comparisons found zero new errors and zero formerly useful executions lost. In the independent cohort of 20,000 deadline-eligible requests, useful completion rates were 36.520% for waiting on the subscription, 44.655% for waiting for the paid service to finish, and 47.195% for using the first valid receipt. The natural cohort measures how often the case occurs. The conditional cohort measures the effect when it does occur. The `followup` protocol defines the fixed testing sequence and the 10,000-replicate paired bootstrap.

### Budget warnings and parallel approval denial

A warning is actionable when learned two-step would execute an open repeat, busy request with confirmed approval, unknown budget, no subscribed notice, and a paid budget lookup still available. In `verify_keep`, a shortage warning triggers a paid lookup. Execution then requires a timely, valid, positive budget receipt. `verify_forget` returns to the common terminal rule after that lookup and can execute following a missing reply. Warning quality and timing were varied in 5,524 naturally eligible requests and 100,000 independent conditional requests.

The integrated policy uses `first_receipt` outside the repeat-and-busy stratum and learned two-step with the designated warning check inside it. In an independent 120,000-request sample, `composed_alert_verify_keep` recorded U = 55,331, W = 233, and mean loss 0.682493. The simple rule recorded U = 54,049, W = 253, and loss 0.766457. The 20-error reduction corresponded to a 95% interval of [−0.04083, +0.00752] percentage points for the error-rate difference. Its upper limit exceeded zero. [Receipt and integration study](reports/G4_Independent_Followup_Results_EN.md)

The next study uses C for the integrated policy, H for deferring a high-risk execution when both facts remain unknown, P2 for a two-minute parallel approval-denial channel, and P2H for the combined changes. P2 applies when a repeat, busy request starts with both facts missing and no subscription, receives no usable response on its first approval lookup, then issues a budget lookup. It requests denial evidence in parallel. A valid denial for the same request, scope, and version vetoes execution if it has arrived by the time a positive budget receipt would permit execution. The primary setting assumed correct denial evidence, zero extra fee or wait, 100% timely availability of the budget channel, 90% sensitivity conditional on availability, and a 5% false-positive rate.

C and P2 each made 416,679 useful executions in 900,000 requests. P2 reduced incorrect executions from 1,724 to 1,541, a reduction of 183. Compared with the simple rule’s 1,914 errors, the rate difference was −0.04144 percentage points [−0.04978, −0.03300]. The useful execution rate exceeded its target by +0.08337 points [+0.07467, +0.09256], retaining 97.94% of the learned policy’s gain. The 4,071 side-channel dispatches saved 3,294 modeled loss units before any additional fee. Break-even per dispatch was 0.8091 [0.6950, 0.9226]. A serial variant that waited one extra minute prevented 308 errors but lost 988 useful executions.

The enriched study rejection-sampled 120,000 repeat, busy requests in each of `one_missing` and `both_missing`. Each stratum’s population weight is 0.35 × 0.40 / 3. Investigators checked that omitted strata had zero W difference before applying the weights. A common-outage variant applied outages to blocks of 100 requests. The primary comparison used 6,000 layout-stratified paired bootstrap replicates. Other settings used stratified normal or block-level intervals as specified. The files `policy_matrix.csv` and `signal_noise.csv` contain the 124 policy/environment combinations and separate sensitivity/false-warning comparisons.

Two settings had approximately 91.5% overall timely availability. Timely coverage among actual shortages was 91.80% under uniform missingness and 59.65% under shortage-selective missingness. P2 made 1,847 and 3,052 incorrect executions, respectively. In the independent study of 1.2 million requests at 80% timely availability, all four arms deferred when both facts remained unknown. The simple rule made 2,502 errors.

| Shortage warning sensitivity | Denial delay | U | W | 95% interval for W-rate difference, pp | Both criteria |
| --- | --- | --- | --- | --- | --- |
| 90% | 2 min | 554,465 | 2,896 | [0.02467, 0.04109] | Failed |
| 90% | 1 min | 554,465 | 2,736 | [0.01158, 0.02759] | Failed |
| 98% | 2 min | 554,465 | 2,526 | [−0.00583, 0.00992] | Failed |
| 98% | 1 min | 554,465 | 2,366 | [−0.01925, −0.00350] | Passed |

The 98% sensitivity, one-minute combination was fixed before generating the independent sample. It was the only tested combination to pass both criteria. The minimum necessary sensitivity and achievable provider service levels remain unmeasured. [Approval and budget study](reports/G4_Approval_Budget_Experiment_Report_EN.md)

## 6. Policy development before the shared queue

When no warning arrives, verifying more requests can avert incorrect executions. It can also cause otherwise feasible requests to expire waiting for proof. The first experiments varied the fraction of eligible, unacknowledged requests selected for a paid lookup. The budget channel distinguished a shortage warning, an explicit clear, and silence. A late response did not count as an on-time clear.

| Development experiment | What the scripts reproduce |
| --- | --- |
| Reconstruct paths and change lookup timing | `g4open_policy_pathstudy.py` reconstructs eligible times for early verification and unresolved budget at termination in the earlier 900,000- and 1,200,000-request tapes. `g4open_policy_contrast.py` compares issue time, warning scope, parallel denial, and the paid fraction under silence. |
| Test combinations on a fresh sample | `g4open_policy_profile.py` tests a fixed 1/6 fraction, starting paid budget early so it can race a subscribed notice, and extending the terminal warning check. `g4open_policy_outage.py` tests 1/6, 1/2, 3/4, and full verification under selective missingness and correlated failure of the paid channel. |
| Confirm prespecified environment-specific fractions | `g4open_confirm_ratio.py` and `g4open_confirm_differences.py` use the same new 900,000 requests. With the 1/6 fraction in the uniform-80% environment, U/W were 415,652/1,649. With the 3/4 fraction under selective missingness, they were 415,491/1,381. The fraction was chosen for the known simulated environment. |
| Set the fraction using only returned receipts | `g4_maturity_cohort_v1.py` generates a separate 900,000 requests. `g4_mature_router_eval_v1.py` evaluates fixed low and high fractions, a policy given the regime, and a candidate using only published, mature receipts. Twelve independently reset streams receive balanced layouts in shuffled order. The receipt-based candidate produced U/W of 415,598/1,558 in uniform 80% coverage and 415,713/1,506 under selective missingness. Both met the two interval criteria in that service model. |
| Allocate one paid check between two requests | `g4_capacity_routing_v1.py`, `g4_logged_guard_v1.py`, and `g4_confirm_irregular.py` compare 48-slot history, propensity-weighted past evidence, and sign-reversed predictions under stationary, switching, and irregular regimes. Their 6, 14, and 24 result lines are checked against the original logs. The later shared-queue trial also models background traffic. |

These scripts derive a seed by reading the first four bytes of `SHA256(prefix + "/" + component)` as an unsigned big-endian integer. The fresh exploratory world/signal seeds are 1771878645/1532014953. The locked-fraction confirmation uses 354296165/885984828. The mature-receipt prefix is `g4-visible-audit-allocation-v1`. The paired-allocation studies use `g4-paired-paid-allocation-v1`, `g4-visible-audit-prospective-guard-v1`, and `g4-irregular-switch-independent-v1`, respectively. The original scripts specify the strings for ordering, archival selection, random allocation, and uncertainty. These development comparisons do not include waiting caused by other requests sharing workers.

The `development/` directory contains 11 original scripts, 12 archived numerical logs, and three archived arrays. The runner relocates the historical paths for intermediate arrays into the current working directory. `path_*.log`, the complete `g4open_policy_contrast.log`, and the mature-cohort generation message are diagnostic outputs. There are archived byte-level comparators for 15 numerical files.

## 7. Independent full-stream confirmation with a shared service

Each independent pool receives 24,000 requests, balanced across the three initial layouts and shuffled. Arrivals per minute are Poisson(5.5) or Poisson(10.5). The local busy indicator is drawn separately. Budget and approval calls share eight identical first-come, first-served workers. A fixed request ID order breaks ties. Pools start empty. A late or superseded call occupies its booked worker until service finishes. Each policy receives the same exogenous requests and service draws but experiences the queue generated by its own calls. This captures effects on other requests.

The C++ generator uses `std::mt19937_64`, the high 53 bits for uniform variates, and a uniform-product Poisson sampler. Each pool seed is `stage base + 10000 × scenario index + pool index`. The pilot and confirmatory bases are distinct. The 12,000-world oracle comparison uses the separate Python seed 56845573 in `tests/test_oracle.py`. The script `src/make_table.py` creates the public-state action table from the Python policies. `src/natural.cpp` advances service events, `diagnose.cpp` changes capacity on identical requests, `matched.cpp` evaluates equal-budget allocation, and `successor.cpp` implements the ordinary-request follow-up.

### Fixed policy specification

1. Start with learned two-step for repeat, busy requests and first-receipt elsewhere. In priority order, resolve a previous strict budget check, veto on a delivered parallel denial, defer high-risk runs with both facts unknown, process warning-eligible runs, apply the extended warning veto, and consider an early paid budget lookup. The extended veto applies when a repeat request would execute with confirmed approval, unresolved budget, no admissible paid budget lookup, and a current shortage warning. The early lookup applies when a high-risk request would wait with confirmed approval, unresolved budget, a subscribed notice, and an admissible paid budget lookup.
2. At the original warning-eligible state, a shortage warning triggers strict paid verification, and an explicit clear permits execution. Under silence, buy verification with probability q. The lowest 1/6 of the same uniform draw is always a randomized audit. Only usable, timely budget results from those audits can enter history. Missing and expired replies contribute no shortage label.
3. Each pool starts at q = 1/2. An audit can update the policy only after the result has actually arrived and at least 16 subsequent eligible, unacknowledged opportunities have elapsed since dispatch. Once at least 10 labels have been published, use the most recent 24. For S shortages in n available labels, set q = 3/4 if `(1+S)/(2+n) ≥ 0.25`, otherwise q = 1/6. Fixed-low and fixed-high use exactly those two fixed fractions.
4. The natural-stream arms are `rule`, `first_receipt`, `learned_2`, `fixed_low`, `fixed_high`, and `adaptive`. Ordinary-tier decisions follow the same rule under `first_receipt` and `adaptive`. Their paired outcome differences reveal how changes in other requests affect service.

Uniform warning coverage is 0.80 for both insufficient and sufficient budgets. Selective coverage is 0.60 and 0.95, respectively. Among timely signals, sensitivity is 0.90 and the false-positive rate is 0.05. In a common outage, a random phase places 20 impaired minutes in each 120-minute cycle. During an incident the warning and side-denial channels are suppressed, paid calls starting service take two additional minutes, and half the normally valid paid replies are lost. Existing subscribed budget notices retain their own arrival process. The switching scenario alternates uniform and selective coverage every 140 minutes under normal load. Under selective archival, the congested, selective environment retains only 25% of timely shortage audit labels for policy history.

### Adoption criteria and results

Let N be the number of requests. The error difference in percentage points (pp) is `100 (W_candidate − W_rule) / N`. The useful-completion margin is `100 (U_candidate − 0.1 U_rule − 0.9 U_learned) / N`. The upper two-sided 95% confidence limit for the former must be at most zero and the lower limit for the latter at least zero. Both criteria must hold in both prespecified primary environments for full-stream adoption. An upper limit below zero for `loss_candidate − loss_first_receipt` is a separate economic endpoint. Retained gain is `(U_candidate − U_rule)/(U_learned − U_rule)`.

For each pilot endpoint and primary environment, s is the between-pool standard deviation of the paired difference. Planning differences δ were 0.035 pp for W, 0.05 pp for U, and 0.006 units of loss per request. The design used `ceil(max[((1.96+0.842)s/δ)²])`, bounded to 48 to 192 pools, and selected 79. The planning differences affect the sample size only. The intervals use pool-level paired differences and `t(0.975, n−1) × SD/√n`, where n counts independent pools. Pilot requests are excluded from confirmation.

| Environment | W-rate difference, pp [95% interval] | U-target margin, pp [95% interval] | Loss difference vs first-receipt |
| --- | --- | --- | --- |
| Normal, uniform (primary) | −0.063 [−0.070, −0.056] | −0.065 [−0.076, −0.053] | −0.06893 |
| Sustained congestion, selective (primary) | −0.296 [−0.307, −0.285] | −1.504 [−1.539, −1.469] | −0.13228 |
| Normal, selective | −0.031 [−0.038, −0.024] | −0.002 [−0.012, +0.008] | −0.06767 |
| Sustained congestion, uniform | −0.347 [−0.358, −0.336] | −1.745 [−1.783, −1.707] | −0.12646 |
| Congestion with common outage | −0.629 [−0.644, −0.614] | −3.701 [−3.758, −3.644] | −0.12740 |
| Normal with switching coverage | −0.051 [−0.060, −0.043] | −0.056 [−0.067, −0.045] | −0.06738 |
| Congestion with 25% shortage-label retention | −0.299 [−0.311, −0.287] | −1.539 [−1.579, −1.500] | −0.12997 |

The candidate retained 84.43% of learned two-step’s useful-completion gain under normal load and 39.67% under sustained congestion. In the congested primary case it made 22,475 more useful executions than the rule, still about 28,508 short of the target. It prevented 8,004 of the rule’s errors and introduced 2,389, a net reduction of 5,615. Compared directly with learned two-step, candidate loss per request was 0.0552 lower under normal load and 0.0598 higher in sustained congestion.

On exactly the same congested requests, changing the capacity to unlimited moved the useful-completion margin from −1.504 to +0.050 pp, a paired change of +1.554 pp [1.518, 1.590]. The common-outage margin moved from −3.701 to −0.228 pp. Under normal, uniform coverage even unlimited capacity left a −0.011 pp margin. About 67% of the congested deficit came from repeat/busy and ordinary/nonbusy requests that initially lacked both facts.

Only 880 of 5,201 unacknowledged eligible requests in sustained congestion were selected for audit. Of 369 timely signed replies, 286 were incorporated into history. Only six decisions departed from q = 1/2, all in one of the 79 pools. Even though the candidate issued 3.75 more paid calls per 1,000 requests than `first_receipt`, mean wait per paid lookup fell from 1.82 to 1.50 minutes. Among ordinary requests, whose decision rule stayed the same, 15,586 additional requests succeeded and 2,917 prior successes were lost. These figures distinguish call volume, call timing, capacity, and feedback availability. [Shared-queue study](reports/G4_Shared_Queue_Report_EN.md)

## 8. Equal-cost routing and the structural follow-up

### Choose which of two simultaneous requests receives one lookup

Each simulated minute supplies one repeat request from each of two groups. Both have confirmed approval, unknown budget, and no acknowledged budget warning. Exactly one receives a paid budget lookup. The unselected request executes. The selected one executes only on a valid positive budget response delivered before closure and by its deadline. A return in the same minute as expiry is too late. Conditional shortage probabilities are 0.10 in the low-risk group and `0.10 × (1−0.60) / [0.10 × (1−0.60) + 0.90 × (1−0.95)] = 8/17` in the high-risk group. The router cannot see the risk regime. Background paid requests arrive at Poisson rates of 2.0 or 4.3 per minute, with 60% budget and 40% approval calls. Targets and background calls share the eight workers.

`uniform` assigns the paid lookup with equal probability. `memory48` counts only published signed paid replies from the preceding 48 slots after the default four-slot publication lag. For S shortages in n replies, the Beta(1,3) posterior mean is `m=(1+S)/(4+n)`. If the difference between the two groups’ means exceeds `√[m₁(1−m₁)/(5+n₁) + m₂(1−m₂)/(5+n₂)]` in magnitude, it assigns probability 0.85 to the estimated riskier side. Otherwise it uses 0.5.

`signed_guard` evaluates the 12- and 48-slot predictors and their inverses, four candidates in total. For an earlier selected action with actual selection probability b, candidate probability e for that action, and mature shortage label y, it records `z=(e−0.5)(y−0.25)/b`. Among candidates with positive `Σz − 1.64 √Σ(z²)` over the last 192 slots, it selects the greatest bound. It skips a candidate whose history window is shorter than twice the publication lag. It uses uniform allocation if the mature slot index is below 23 or no candidate qualifies. The implementation uses the sum of squared scores and the actual recorded propensity b.

Results are per 1,000 eligible pairs. Target U and W are candidate minus comparator. System loss saved is comparator minus candidate and includes background requests. All policies issued 5,603,352 paid budget and 2,650,767 paid approval lookups. Counts and charges agreed within every pool. The total charge for each policy was 306,544,080 in integer hundredths of a modeled loss unit.

| Condition | Target W change vs uniform | Target U change vs uniform | System loss saved vs uniform | System loss saved vs 48-slot rule |
| --- | --- | --- | --- | --- |
| Stationary risk, normal load (primary) | −94.45 | +36.71 | +1920.37 | −268.03 |
| Stationary risk, congested (primary) | −46.15 | +26.20 | +978.56 | −402.34 |
| Risk reversal every 128 min | −22.33 | +12.91 | +480.96 | −379.56 |
| Risk reversal every 16 min | −0.75 | +0.68 | +20.18 | +179.89 |
| Irregular reversals, mean 128 min | −26.41 | +15.13 | +552.65 | −391.64 |
| Irregular reversals, mean 16 min | −1.72 | +1.47 | +46.92 | −103.31 |
| Common outage | −2.71 | +2.01 | +62.17 | −87.73 |
| 25% shortage-label retention | −3.24 | +1.91 | +83.82 | −272.62 |
| Equal risks | −0.12 | +0.22 | +7.53 | −6.96 |
| Independent risk reassignment each minute | −0.13 | −0.16 | +4.68 | +8.42 |
| Feedback delayed 32 min | +0.00 | +0.00 | +0.00 | −315.88 |

Under stationary congestion the candidate prevented 46.15 target errors per 1,000 pairs versus uniform, with a 95% interval of 42.26 to 50.04 fewer errors. The background useful-completion difference was −0.34 [−1.88, +1.19] per 1,000 background requests. In the same environment, the simpler 48-slot rule saved 402.34 more loss units per 1,000 target pairs than the guard. At a 32-minute publication lag both candidate window lengths failed the screening condition, and the guard reproduced uniform allocation.

This experiment forces two eligible arrivals in each minute. In the natural-stream study with 1,896,000 requests per condition, the maximum numbers of pairs that could be formed in the same minute without adding wait were 438 under normal load, 77 in sustained congestion, and 911 during common outages. Even one extra direct completion per pair would recover at most 77 of the approximately 28,508 missing congested completions, or 0.27%. That calculation excludes indirect effects on background work.

### Change ordinary-tier information actions on fresh requests

`ordinary_planner` changes only the ordinary tier. It follows the frozen learned two-step planner for lookup order and stopping and executes only if both budget and approval are confirmed positive. Repeat-tier logic remains the same as the adaptive policy. The investigators fixed this single change after the capacity diagnosis, then generated three independent cohorts. The U, W, and loss changes below are relative to the original adaptive policy in the same follow-up sample. The completion target still uses the 10/90 mixture of simple-rule and learned two-step completions.

| Condition | Change in U | Change in W | U-target margin, pp [95% interval] | Loss change per request |
| --- | --- | --- | --- | --- |
| Normal, uniform | −825 | −10 | −0.108 [−0.119, −0.097] | −0.00174 |
| Sustained congestion, selective | +6,371 | −877 | −1.172 [−1.199, −1.144] | −0.02967 |
| Congestion with common outage | +16,434 | −1,788 | −2.822 [−2.868, −2.777] | −0.07000 |

Of the 6,371 new net useful executions in sustained congestion, 4,155 were ordinary requests and 2,216 were repeat requests whose rule did not change. The revision recovered 22.3% of the earlier completion deficit in sustained congestion and 23.5% under common outages. In normal load it lost 825 useful executions. Both primary environments still missed the adoption criterion. The evidence supports the first-receipt rule in the single-request study and better-than-uniform allocation in the stationary paired study. Full-stream adoption remains on hold. [Project results and remaining questions](reports/G4_Project_Summary_EN.md)

## 9. Inspect the raw output and verify an estimate

| Stage | New files and how to read them |
| --- | --- |
| initial | `generated/training_behavior.jsonl.gz`, `randomized_behavior.jsonl.gz`, and `direct_primary.jsonl.gz` contain request trajectories. `paired_losses.csv.gz` holds integer losses for each policy on each common world. `policy_metrics.csv` summarizes policy and layout. `sequential_ope.csv` reports behavior-log evaluation. |
| confirmation | `generated/trajectories.jsonl.gz` contains rule then learned two-step for each request. `pairs.csv.gz` has paired integer outcomes. In `audit/`, `initial_contexts.csv` and `wrong_execution_contexts.csv` show where errors arose by stratum, time, and number of lookups. |
| followup | In `generated/natural.npz`, `records` has shape (120000, 5, 7), with axes request, policy, metric. `deadline.npz` has (20000, 3, 7), `alarm_conditional.npz` has `options` with (100000, 4, 7), and `integration.npz` has (120000, 6, 7). Read the saved `arms` and `metrics` labels. Natural-cohort warning cases also have `indices`, `times`, `good`, `options`, and `draws`. |
| signals | Each of `generated/output/{archived,natural,enriched,degraded_independent}.npz` holds a structured array `tape` with one row per request. Inspect `dtype.names` for tier, busy status, truth, policy U/W/fees, warning and denial timestamps, and approval evidence. Start with `primary.json`, `degraded_independent.csv`, and `dispatch_break_even.json`. |
| exploration and development | The `generated/` directory holds the scenario outputs using their archival names. Relocated runnable script copies are under `scripts/`. The kit preserves the original scripts and reference outputs under `development/original/` and `development/expected/`. |
| queue | `generated/natural_confirm_pools.csv`, `matched_confirm_pools.csv`, and `successor_confirm_pools.csv` have one row per condition, pool, and arm. `*_contrasts.csv` holds paired estimates and intervals. `natural_decisions.csv` reports adoption results. `capacity_ablation.csv` compares capacity, and `same_minute_eligibility.csv` measures pairing opportunities. This stage regenerates requests from seeds and saves pool-level tables. |

Each JSONL observation includes an `episode` ID that joins paired requests. `initial_receipts` precedes the decision `steps`. Each step records `state, decided_at, candidates, probabilities, chosen, p_chosen` at decision time. Its `finished_at, receipts` fields describe the result of that action. A receipt’s `event_at` records when the event occurred, and `available_at` when the policy could observe it. The final `outcome` records terminal action, useful or wrong execution, missed opportunity, paid fee, and outcome maturity. The outcome, private service tape, and world identifier are unavailable to the policy.

After the full run in Section 1, the following example recomputes the congested primary result from pool-level counts. Pool sizes are equal, so the pooled point estimate equals the average paired pool difference. Compute differences within pools before taking the interval.

~~~python
from pathlib import Path
import pandas as pd
from scipy.stats import t

folder = Path("../g4-run/queue/generated")
table = pd.read_csv(folder / "natural_confirm_pools.csv")
pools = table[table.scenario == "congested_selective"].pivot(
    index="pool", columns="arm", values=["n", "U", "W", "feasible", "B", "A", "loss_cents"]
)
n = pools["n"]["adaptive"]
wrong = 100 * (pools["W"]["adaptive"] - pools["W"]["rule"]) / n
margin = 100 * (pools["U"]["adaptive"] - 0.1 * pools["U"]["rule"]
                - 0.9 * pools["U"]["learned_2"]) / n
for label, values in (("wrong_pp", wrong), ("completion_pp", margin)):
    half = t.ppf(0.975, len(values) - 1) * values.sem()
    print(label, values.mean(), values.mean() - half, values.mean() + half)
a = pools.xs("adaptive", axis=1, level="arm")
loss = 1800*a.W + 600*(a.feasible-a.U) + 32*a.B + 48*a.A
assert (loss == a.loss_cents).all()
print("mean_loss", loss.sum() / (100 * n.sum()))
~~~

To examine the previous evidence directly, extract an original ZIP. For example, run `python -m zipfile -e archives/G4_Shared_Queue_Confirmation.zip ../g4-original`. The extracted tables are in `../g4-original/G4_Shared_Queue_Confirmation/output/`. The commands below are the native entry points. Run them from the directory containing the respective archive’s README.

| Stage | Original ZIP under archives/ | Working directory after extraction | Native commands, left to right |
| --- | --- | --- | --- |
| initial | G4_Sequential_Query_Code_Logs_Results.zip | Archive root | `python run_experiment.py --out out` → `python verify.py --out out` |
| confirmation | G4_Confirmatory_60000_Evidence.zip | Archive root | `python run_confirmation.py --out a` → `python run_confirmation.py --out b` → `python audit_confirmation.py --run a --replay b --out audit_new` |
| followup | G4_Independent_Followup_Evidence.zip | g4_followup | `python experiment.py --out out` → `python analyze.py out` → `python integration.py out` → `python verify.py out` |
| signals | G4_Approval_Budget_Experiment_Evidence.zip | G4_Approval_Budget_Experiment | `python reproduce.py ../signal_new` |
| queue | G4_Shared_Queue_Confirmation.zip | G4_Shared_Queue_Confirmation | `python replay.py --out out --jobs 3` → `python tests/verify_bundle.py out` |

### Operational evidence and ledger join

The historical inventory examined 1,296 AURORA-Ads mock SQLite databases. It found 114 published budget observations, of which 110 matched the final version and balance in the same system. There were 294 mock authorizations and 286 mock commits. No operational request was linked to independent authoritative budget and approval truth at decision time, and no separate operational export was available. Thus live shortage prevalence, execution-error reductions, advertising revenue, and realized financial savings are unmeasured. The archive includes the historical aggregate inventory. The original host databases are not part of this reproduction.

To reuse the joiner, follow the three CSV headers under `queue/source/G4_Shared_Queue_Confirmation/ledger/empty_inputs/`. `decisions.csv` includes decisions with no paid lookup. Its key is request, tenant, campaign, operation, and version. `capture_probability` is the inclusion probability for a decision, equal to 1 for a census. `receipts.csv` gives the receipt type, value, issue and availability times, scope, and source. `independent_ledger.csv` gives value, effective start/end, publication time, source, and verification. An effective interval includes its start and excludes its end. A truth label published after the decision can be used for evaluation if it applied at decision time and was published by the analysis cutoff. The policy itself can use only evidence available by the decision. Conflicts and unresolved scope or timing remain unknown. Run the following command from the extracted shared-queue source directory.

~~~bash
python ledger/join.py --input ledger/empty_inputs --out ../g4-ledger-example \
  --as-of 2026-11-26T00:00:00-05:00 \
  --budget-origin independent_budget_ledger --approval-origin independent_approval_ledger
~~~

Empty inputs give a denominator of zero and undefined rates. With decision data, the weighted confirmed-shortage share is a lower bound, and that share plus the weighted unknown share is the upper bound. These describe the range of values consistent with partial labels. Eleven unit tests cover empty data, late records, timing, provenance, conflicts, and other boundary cases. The archive includes a separate English [queue and ledger reference](reports/G4_Shared_Queue_User_Guide_EN.md).

## 10. Reproduction record

| Stage | Byte-identical files | Reference runtime, seconds |
| --- | --- | --- |
| initial | 17 | 29.38 |
| confirmation | 11 | 35.21 |
| followup | 9 | 33.88 |
| signals | 22 | 95.9 |
| exploration | 10 | 138.85 |
| development | 5 | 61.56 |
| queue | 22 | 68.05 |

Times are the measurements recorded in the reference replay on the stated Linux environment. Some stages ran concurrently. That queue replay used two workers. The English release was also extracted into a new directory and rerun. The 96 compared files include the refitted model, compressed trajectories, NPZ arrays, comparisons, audit outputs, and archived development logs. Replaying the same requests contributes no additional sample size. The shared-queue oracle compared 12,000 worlds × six policy paths × four fields (useful execution, wrong execution, paid fees, and expired feasible request). All 288,000 field comparisons agreed. [Reference hashes, versions, and timings](validation/replay_receipt.json) · [Frozen input manifest](source_hashes.json)

If a stage stops, inspect its `logs/` directory or, for development stages, `generated/*.log`. For an input-hash mismatch, re-extract the distributed ZIP. For an output-hash mismatch, check the first differing file and the versions of Python, NumPy, SciPy, pandas, and the GNU toolchain. A numerically similar result can have a different byte representation.
