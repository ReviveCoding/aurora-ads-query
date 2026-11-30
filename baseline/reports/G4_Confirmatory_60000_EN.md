# Independent Confirmation on 60,000 G4 Campaign-Change Requests

## Decision

The prespecified decision retained the simple rule. Across 60,000 fresh simulated requests, mean loss was 0.75166 for learned two-step and 0.76108 for the simple rule. The paired difference was −0.00941 [−0.02093, +0.00224]. The decision required both a negative upper confidence limit and lower exactly enumerated population loss. Only the population criterion passed. Learned two-step added 629 useful completions and 256 incorrect executions. Most additional completions and the entire net increase in errors occurred in repeat, busy requests. The result conditions on the frozen executor, costs, notice and expiry laws, and one fitted model.

## Reaudit of the initial experiment

Recomputing the original 12,000 observed paths gave a learned two-step minus one-step loss difference of −0.20001 [−0.22292, −0.17630]. Against the simple rule it was −0.01760 [−0.04537, +0.01018]. An increase of 0.00700 in task loss offset part of the 0.02460 fee reduction. Useful completions increased from 5,519 to 5,679, and errors from 25 to 83. This confirmation executed the single comparison specified in Section 6 of the initial report. It excluded the earlier requests from its estimate. [Initial report](G4_Sequential_Query_Report_EN.md) · [Initial evidence](../archives/G4_Sequential_Query_Code_Logs_Results.zip)

## Results on fresh requests

Both policies received the same budget, approval, paid replies, notice times, and slot expiry for each request. They accessed only evidence available by each decision time. Differences below are learned two-step minus the simple rule. Rates use all 60,000 requests. Fees and losses are simulated units.

| Metric | Simple rule | Learned two-step | Difference | Paired 95% interval |
| --- | --- | --- | --- | --- |
| Total loss per request | 0.76108 | 0.75166 | −0.00941 | [−0.02093, +0.00224] |
| Task loss per request | 0.51390 | 0.52780 | +0.01390 | [+0.00270, +0.02520] |
| Query fees per request | 0.24718 | 0.22386 | −0.02331 | [−0.02414, −0.02246] |
| Useful completions | 27,059 (45.098%) | 27,688 (46.147%) | +1.048 pp | [+0.960, +1.137] pp |
| Incorrect executions | 129 (0.215%) | 385 (0.642%) | +0.427 pp | [+0.373, +0.485] pp |
| Feasible opportunities lost to expiry | 3,868 | 3,204 | −664 (−1.107 pp) | [−1.198, −1.020] pp |
| Unnecessary deferrals while open | 884 | 919 | +35 (+0.058 pp) | [+0.018, +0.095] pp |
| Paid lookups | 39,263 calls | 35,281 calls | −3,982 calls (−0.0664 calls/request) | [−0.0684, −0.0643] calls/request |
| Time to terminal decision per request | 1.0981 min | 1.0078 min | −0.0903 min | [−0.0942, −0.0863] min |

Only learned two-step succeeded on 699 paired requests and only the rule succeeded on 70. The two policies introduced 278 and 22 exclusive errors, respectively. Learned two-step had lower, equal, or higher loss on 4,344, 54,462, and 1,194 requests. The 256 additional errors cost 4,608 units, and 629 fewer missed feasible executions saved 3,774. Task loss rose 834, fees fell 1,398.88, and total loss fell 564.88, yielding a 1.24% lower point estimate per request.

## Where the policies diverged

| Initial information | Confirmation requests | Initial loss difference | Confirmation loss difference [95% interval] | Useful count change | Wrong count change |
| --- | --- | --- | --- | --- | --- |
| Both values visible | 20,000 | 0.00000 | 0.00000 [0, 0] | 0 | 0 |
| Approval only | 20,000 | +0.03548 | −0.00920 [−0.03188, +0.01234] | +363 | +133 |
| Both values missing | 20,000 | −0.08828 | −0.01904 [−0.04597, +0.00813] | +266 | +123 |

With both facts missing, learned two-step had lower average loss in both studies, but the difference in the confirmation was about one fifth as large. With only approval visible, the point estimate changed direction. Both nontrivial layout-specific intervals included zero. Subgroup and secondary intervals are descriptive and unadjusted for multiple comparisons.

Tier and service load were observable at arrival. Each row’s loss difference uses its own denominator.

| Tier and local service load | Requests | Change in useful executions | Change in incorrect executions | Loss difference per request |
| --- | --- | --- | --- | --- |
| Ordinary, nonbusy | 23,258 | −31 | 0 | −0.01027 |
| Ordinary, busy | 15,766 | +26 | 0 | −0.02191 |
| Repeat, nonbusy | 12,563 | 0 | 0 | 0.00000 |
| Repeat, busy | 8,413 | +634 | +256 | +0.00230 |

All 278 errors exclusive to learned two-step were in repeat, busy requests. In 252, approval was known and budget remained unknown at execution. In 133, execution was immediate. Learned two-step also achieved 647 exclusive useful completions in this stratum. A targeted additional verification therefore needs an accounting of lost completions as well as prevented errors. The 252/278 fraction describes the composition of policy-exclusive errors.

## Uncertainty and cost sensitivity

The primary bootstrap interval had half-width 0.01159 versus approximately 0.0124 projected from the pilot. Exact population losses were 0.74779 for two-step and 0.76353 for the rule, a difference of −0.01574. The confirmation estimate was about 1.06 paired standard errors (SE 0.00594) away from that expectation. Both studies and the model expectation pointed in the same direction.

The registered penalties were 18 for incorrect execution, 6 for a missed feasible opportunity, 0.32 for a paid budget lookup, and 0.48 for approval. Varying only the error penalty while holding realized actions fixed makes the point estimates equal at approximately 20.21. Above that value, the rule has lower loss on the fixed paths. Reoptimizing the policies for new costs would change the comparison.

## Execution and verification

1. Check the SHA-256 of six original code/configuration files and freeze the trained model. Fix world seed 339174 and bootstrap seed 381128, each one greater than its pilot counterpart, before inspecting the new outcomes.
2. Generate 20,000 requests per initial layout under the original timing, cost, and service laws. Keep requests paired and resample within layout 3,000 times.
3. Reconstruct 120,000 trajectories and 214,549 decisions. Verify action admissibility, selected replies, expiry, notices, terminal outcomes and fees. Recompute 44 aggregate cells. An independent invocation with the same seeds reproduced six result files byte-for-byte.
4. A separate direct row-bootstrap implementation returned [−0.02075, +0.00210]. The paired normal-approximation interval was [−0.02105, +0.00223]. The full original audit passed on a separate copy.

`results/comparisons.csv` gives endpoints and intervals, `results/pairs.csv.gz` contains the paired requests, and `verification/initial_contexts.csv` and `wrong_execution_contexts.csv` locate the gains and errors. The hypothesis generated by this study was to obtain a valid budget lookup or subscribed notice before otherwise executing repeat, busy requests with approval known and budget unresolved. It required independent evaluation of how much of the completion gain survives. [Confirmation source archive](../archives/G4_Confirmatory_60000_Evidence.zip) · [Completed follow-up](G4_Independent_Followup_Results_EN.md)
