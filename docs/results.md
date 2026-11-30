# Results and decision criteria

All requests and outcomes in these experiments are simulated. A valid completion is an execution with sufficient budget and approval. The counted denominator includes requests that defer or expire. A budget lookup costs 32 cents and an approval lookup costs 48 cents. A wrong execution costs 1,800 cents and a missed feasible completion costs 600 cents in the simulation.

## Sequential lookup

Across 120,000 simulated requests, the sequential receipt policy completed 70 additional valid requests and issued 1,289 fewer paid lookups, with the same wrong-execution count as its reference. The historical [handbook](../baseline/G4_Reproduction_Handbook_EN.md) identifies the cohorts, action rules and comparison policies.

## Canceling queued work

The pilot paired cancellation on and off using the same exogenous requests. Each of three conditions used eight independent pools with 2,400 requests each. In both normal-load conditions the policy made zero cancellations. In the congested, selective-warning condition, five of eight pools canceled 22 calls in total. Valid completions rose from 8,093 to 8,117, wrong executions fell from 176 to 172, and worker use fell from 14,191 to 14,188 minutes.

The mean paired saving was 0.375 worker-minutes per pool (95% t interval −1.232 to 1.982). Pool 2 canceled seven calls and saved five worker-minutes. The registered screen required both actual cancellations and positive net savings in at least two congested pools. Only one qualified, so the Q1 evaluation remains on hold.

[Paired pool results](../evidence/f08/paired.csv) · [Arm totals](../evidence/f08/pools.csv) · [Registered pilot protocol](../experiments/cancel_queue/protocol.json)

## Simultaneous eligibility

The allocation study compared uniform assignment, a 48-observation memory policy and a signed guard that adjusts assignments to evidence about the higher-risk side. Eleven scenarios used 16 pools of 768 eligible pairs each. The 135,168 pairs describe simultaneous eligibility under the matched design. Natural arrivals use a separate denominator.

In both stationary conditions, the guard reduced wrong executions and total model loss relative to uniform allocation. Both outcomes were worse than the memory policy in both conditions. The registered adoption rule required improvement against both comparators. The release includes all 528 arm-by-pool rows and all 110 interval estimates.

[Arm-by-pool measurements](../evidence/matched/pool-results.csv) · [Contrasts and stationary decisions](../evidence/matched/summary.json)

## Integrated development

Four of the 64 registered development pools completed. Each used 24,000 original requests, with 68,761 legal action labels across the four pools. Pool `00-004`, seed `1100000004`, was interrupted before its success receipt. The original campaign resumes that pool from its beginning. The completed pools do not establish a performance estimate for all four planned development conditions. Independent confirmation has not run.

[Completed-pool counts and original digests](../evidence/development/completed-pools.json) · [Registered split and seed allocation](../experiments/integrated/design.py)
