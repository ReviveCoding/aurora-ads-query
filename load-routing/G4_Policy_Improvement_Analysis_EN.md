# G4 | Improving sequential lookup decisions for campaign changes

Research decision and simulation evidence, November 27, 2026

The next G4 experiment should change how a low-traffic request is handled when its budget is unknown and the warning channel is silent. Keep the learned two-step planner as the congestion benchmark. Test cancellation of obsolete queued lookups as a separate change to the shared service.

A new simulation tested a simpler idea first. Switching between two existing policies using only recent arrivals worked under sustained congestion. It missed the original completion target under normal traffic and increased incorrect executions when warnings were selectively missing at the same traffic rate. This localizes the next decision to improve. The evidence comes from synthetic campaign changes. The operational ledger supplied with G4 contains zero linked decisions.

## What the policy must achieve

G4 decides whether to execute a campaign change, defer it, wait for a subscribed notice, or pay for evidence about budget or approval. A valid completion requires sufficient budget, valid approval and an open execution slot. Each request has four minutes. Eight workers serve paid lookups in first-in, first-out order. One request can delay another.

Let U count valid completions, W count incorrect executions, F count requests with both underlying prerequisites, and B and A count paid budget and approval lookups. The original two primary settings are normal load with uniform warning coverage and sustained congestion with selective coverage. For each setting the project requires both of the following across the entire request stream.

| Measure | Per-pool calculation, in percentage points | Passing boundary |
| --- | --- | --- |
| Incorrect-execution difference | 100 × (W candidate − W rule) / N | Upper limit of the paired 95% interval ≤ 0 |
| Valid-completion margin | 100 × (U candidate − 0.1 U rule − 0.9 U learned) / N | Lower limit ≥ 0 |

The second measure requires retaining 90% of the learned two-step planner’s improvement over the simple rule. A margin of zero therefore represents a performance target, even when the candidate substantially improves on the rule. Modeled loss per request is `[18W + 6(F − U) + 0.32B + 0.48A] / N`. Fees accrue at dispatch. Results below refer to modeled units and the stated error penalty.

## Why try switching policies?

In the archived normal, uniform setting, the policy that verified one sixth of eligible silent warnings (`fixed_low`) passed both bounds. Its lower completion limit was just +0.00019 percentage points. The same policy missed the completion target by 1.42053 points under sustained congestion. The learned two-step planner showed the opposite pattern. Its incorrect-execution rate exceeded the rule by 0.37284 points under normal, uniform conditions, then fell 0.02716 points below the rule under congestion with selective warnings. Its positive completion margin partly follows from the target using its own completion count.

The six archived policies also put a limit on fixed policy mixtures. Suppose each pool runs one policy, selected with the same probabilities in both environments. On the archived point estimates, normal-load errors allow at most 20.74% of pools to run the learned planner, even granting the other policies their best error margin. Congested completions require at least 82.62%, even granting the other policies their best completion margin. The bounds do not overlap. These are necessary conditions for that whole-pool mixing design. A request-level policy can use observable conditions and can change the queue experienced by its neighbours. [Archived margins](results/historical_margins.csv) · [Mixture calculation](results/historical_mixture_bounds.csv)

## Fresh test of arrival-based switching

Each request chose its policy once at arrival. If the previous 16 complete minutes contained at least 128 arrivals, it used the frozen learned two-step planner. Otherwise it used `fixed_low`, including during the first 16 minutes. The one-sixth probability applies only to eligible requests with an unacknowledged warning. Both branches used the same eight workers within a run. The switch saw only past arrivals. Its window, threshold, branches, seeds and tests were specified before generating the new cohort. The earlier study informed the choice of branches.

Each setting had 79 independent pools of 24,000 requests. Six policies faced the same requests and underlying service draws in separate queues. Seven settings yielded 13,272,000 distinct simulated requests and 3,318 pool-by-policy records. Uncertainty uses paired differences across pools, with a two-sided Student t interval and 78 degrees of freedom. The five additional settings and the phase breakdown are descriptive.

| Traffic and warning coverage | Incorrect-execution difference, pp [95% interval] | Valid-completion margin, pp [95% interval] | Result |
| --- | ---: | ---: | --- |
| Normal, uniform (primary) | −0.03834 [−0.04579, −0.03090] | −0.00201 [−0.01160, +0.00757] | Completion unresolved |
| Congested, selective (primary) | −0.04705 [−0.06118, −0.03291] | +0.29167 [+0.28663, +0.29671] | Both pass |
| Normal, selective | +0.03376 [+0.02641, +0.04110] | +0.03219 [+0.02280, +0.04158] | Excess incorrect executions |
| Congested, uniform | −0.05190 [−0.06639, −0.03741] | +0.29111 [+0.28611, +0.29611] | Both pass |
| Congested, common outage | −0.37342 [−0.39029, −0.35655] | +0.38669 [+0.37972, +0.39366] | Both pass |
| Alternating load, uniform | −0.02806 [−0.03812, −0.01800] | +0.13570 [+0.12791, +0.14348] | Both pass |
| Alternating load, selective | −0.01145 [−0.02457, +0.00168] | +0.14539 [+0.13754, +0.15323] | Error ceiling unresolved |

Normal and congested arrivals average 5.5 and 10.5 per minute. Alternating conditions switch every 120 minutes with an independently randomized starting offset per pool. Uniform coverage delivers a warning-channel response with probability 0.80 for either budget state. Selective coverage delivers one with probability 0.60 for an insufficient budget and 0.95 for a sufficient budget. A common outage also disrupts paid service. [Frozen protocol](protocol.json) · [Paired comparisons](results/contrasts.csv) · [Decision table](results/gates.csv)

### What the failures reveal

1. Normal, uniform performance has little room for sampling variation. The switch produced exactly the same aggregate U and W as `fixed_low` and chose the learned branch for just 41 of 1,896,000 requests. It still gained 20,066 valid completions and avoided 727 incorrect executions against the rule. Its point margin fell approximately 38 completions short of the 90% target. The earlier narrow pass did not repeat. Changing the branch decision changes little at this load unless the actions taken by the low-load policy also change.
2. At the same normal arrival rate, selective coverage reverses the error result. The switch made 640 more incorrect executions than the rule. In alternating, selective traffic the low-load phase was also worse by +0.03745 points [+0.02323, +0.05167], while the high-load phase improved by −0.03666 [−0.05476, −0.01857]. The aggregate interval crossed zero. Under uniform coverage the corresponding low-load difference was −0.02284 [−0.03811, −0.00758]. Grouping requests by load alone loses information about the meaning of a missing warning. [Phase comparisons](results/phase_diagnostics.csv) · [Branch counts](results/routing.csv)
3. The congested improvement depends on the comparator. The switch completed 57,037 more valid requests and made 892 fewer incorrect executions than the simple rule. Against the original adaptive policy, it completed 34,325 more valid changes and made 4,959 more incorrect executions. The respective absolute error rates were 0.9409% for the rule, 0.8939% for the switch and 0.6323% for the adaptive policy. Modeled loss fell by 0.06167 units per request against the adaptive policy. The frozen learned planner alone completed 193 more valid changes than the switch, with 31 more incorrect executions. This makes the planner a necessary congestion comparator for future structural changes. [Pool counts and fees](results/pools.csv)

The assumed error price matters. Holding observed actions and outcomes fixed, the congested switch and adaptive policy have equal modeled loss when the penalty per incorrect execution is 41.58 units. In normal, selective traffic that break-even penalty is only 3.74. At the project’s penalty of 18 the switch therefore helps in the first comparison and hurts in the second. These point estimates use `(6 × change in U − change in fees) / change in W`. Replanning at a different penalty would be a new experiment. [Pool counts and fees](results/pools.csv)

## Next experiments, in priority order

### 1. Change the decision under silence and test it at normal load

The same observation can have markedly different risk. Consider a repeat-request subgroup with 10% underlying budget shortage before conditioning on the channel. Under uniform 80% coverage, 10% of silent requests are short. Under selective coverage the implied fraction is `(0.10 × 0.40) / (0.10 × 0.40 + 0.90 × 0.05) = 47.06%`. This calculation holds the subgroup prior fixed. Eligibility and earlier actions can alter that prior in the actual stream.

At the decision point, distinguish a signed warning, an explicit clear, an outstanding subscribed receipt and silence as of the current minute. For a silent, unresolved request, compare executing, paying for verification, waiting and deferring. Score each action using its expected change in incorrect executions, timely valid completions and fees. Estimate the cost of delay imposed on other requests by paired queue simulations on development seeds. Supply observed remaining time, previously attempted lookups, current backlog and completed service times. Keep hidden budget, eventual expiry, future service time and simulator regime out of the policy inputs.

Use mature, independently sampled audit outcomes to estimate shortage after silence. Track the eligible, selected, returned, signed and published counts and their delays by tier and evidence state. In the archived congested cohort, 5,201 eligible silent decisions produced 880 audit assignments, 369 timely signed replies and 286 published labels. Only six decisions departed from the cold-start verification probability of one half. Fit a pooled estimate with a conservative fallback when information is insufficient. If missing audits can depend on the true shortage, also report a range obtained by assigning unresolved cases both possible outcomes. A randomized audit invitation alone does not reveal the missing outcome.

The first comparison should cross the two arrival rates with both coverage mechanisms. On identical pools compare the frozen arrival switch, a change confined to silent requests, earlier action on an already sufficient signed receipt in additional eligible states, and both changes together. There is a precedent for the timing comparison. In 120,000 isolated requests, acting on the first valid budget receipt completed 29 more changes than waiting for the paid response, at identical fees and error counts. The wider first-receipt policy gained 70 completions and avoided 1,289 paid lookups against the simple rule. The duration and shared-queue effects of the proposed extension need a fresh test.

Include fixed-low, learned two-step, the simple rule, first-receipt and adaptive controls. Aim for a positive lower completion bound under normal, uniform traffic and a nonpositive upper error bound under normal, selective traffic while retaining both original primary gates. Count valid completions gained and lost separately, including effects on requests whose own actions stayed the same.

### 2. Free workers when a queued lookup can no longer help

In the archived adaptive policy, moving from eight workers to unlimited capacity on identical congested requests improved the completion margin by 1.554 percentage points [1.518, 1.590]. Under normal, uniform traffic even unlimited capacity left a −0.011 point margin. Resource contention explains a large part of the congested deficit. It has limited reach for the normal-load failure. About 67% of the archived congested deficit occurred in two groups with both facts initially missing, repeat/busy and ordinary/nonbusy.

The current simulator reserves a worker’s future time at dispatch. Implement an explicit queue and first verify that disabling cancellation reproduces its outcomes and tie order. Then test cancellation before service starts when the request has already terminated, a signed event has resolved the lookup, or the earliest possible finish falls after the deadline. Use only information available at that instant. Respect the original rule that expiry wins a same-minute tie, keep dispatch fees, and let work already in service finish. Verify that releasing a queued lookup preserves FIFO order for surviving work.

At eight workers, cross cancellation on and off with the learned planner and the best development-stage low-load policy. Report submissions, starts, reason for cancellation, worker-minutes freed, 95th-percentile wait, newly completed and newly harmed requests, W and modeled loss. Protect the independent audit sample or flag each canceled audit for delayed reconciliation so the scheduler cannot silently change the risk estimate. Vary capacity to six, ten and twelve workers as a sensitivity check. An archived late response is a candidate for inspection. Only a subset can be recognized in time and safely canceled.

### 3. Confirm robustness before moving to operational measurement

Freeze one candidate on development pools. Size a new confirmation cohort from the paired pool variance and a declared minimum meaningful effect. Preserve the original two primary endpoints and report normal/selective safety as an additional prespecified requirement for the revised policy. Include traffic at 7, 8 and 9 requests per minute, short bursts with the same mean arrival rate, slower workers at fixed traffic volume, and independent changes in warning coverage. These tests distinguish arrival rate, queue pressure and evidence quality. Report phase and evidence-state results alongside stream-wide numbers. A larger sample can narrow uncertainty around the low-load margin. It cannot correct the observed normal/selective excess in incorrect executions.

Record timestamped inputs visible at decision time, request and queue identifiers, cancellations, charges, and delayed independent reconciliation of budget and approval if an operational data source becomes available. The existing ledger has no such matched records. Until then the appropriate claim is a simulation result with a reproduced baseline. Equal-cost allocation between matched request pairs can continue as a separate experiment. In the archived congested stream only 77 same-minute pairs formed among 1,896,000 requests, limiting direct recovery to 0.27% of the adaptive policy’s historical completion shortfall even at one extra completion per pair.

## Reproduction and source evidence

The published English kit was freshly executed through all seven stages. All 96 registered output files matched the published SHA-256 hashes. For the new experiment, five native policies matched eleven archived metrics in the first pool of all five corresponding original settings. Fixing all assignments to either component policy reproduced that policy’s request outcomes in the checked pools. The released runner checks distinct seeds, pool membership, fee and loss identities and replays all seven result tables. To follow the relative links in the standalone report, extract `G4_Load_Routing_Evidence.zip` and open the report at its root. [Replay receipts](reference/fresh_baseline_replay.json) · [Reproduction instructions](README.md)

The original sources for the audit counts, capacity comparison and pair frequency are `output/natural_confirm_pools.csv`, `output/capacity_ablation.csv`, `output/capacity_layout_strata.csv` and `output/same_minute_eligibility.csv` in the bundled queue archive. The full historical project and its English guide are available separately. [Original English reproduction kit](https://github.com/ReviveCoding/aurora-ads-query/blob/v0.1.0/archives/G4_Reproduction_Kit_EN.zip) · [Reviewed G4 project record](https://github.com/ReviveCoding/aurora-ads-query/blob/v0.1.0/README.md)
