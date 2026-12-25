# The cost of a lookup in a shared advertising queue

Technical report · aurora-ads-query

A campaign change requires both approval and sufficient budget. A policy has four simulated minutes and shares eight FIFO workers with other requests. A lookup can avert a bad execution while delaying an unrelated request. The experiments separate the value of a receipt from the value of freeing a worker.

## Decision costs

With $B$ budget checks, $A$ approval checks, $W$ wrong executions and $M$ missed feasible completions, the corresponding fee and error terms total $32B+48A+1800W+600M$ cents. Track worker time alongside these terms. Deferrals and expirations remain in the request population. A valid-completion rate conditioned on execution would reward policies that decline hard cases.

## Three comparisons

| Intervention | Unit and scale | Observed contrast |
| --- | --- | --- |
| Sequential receipt policy | 120,000 requests | 70 more valid completions, 1,289 fewer lookups, unchanged wrong executions |
| Cancel obsolete work | 24 paired pools of 2,400 requests | All 22 cancellations occurred in the congested selective condition |
| Assign simultaneous lookups | 176 pools, 135,168 eligible pairs | Signed guard beat uniform allocation and trailed 48-observation memory in both stationary conditions |

In the congested condition, valid completions rose from 8,093 to 8,117 and errors fell from 176 to 172. Worker use fell by just three minutes across eight pools. Mean savings were 0.375 minutes per pool (95% interval −1.232 to 1.982). Only one pool both canceled work and saved time. Advancement required two. A large request count cannot compensate for few independent queues.

## Reproduction and disposition

Compare matched arm totals within pool before averaging. Keep simultaneous eligibility separate from natural arrivals. The allocation criterion required improvement against both comparators, so the uniform comparison alone was insufficient. The integrated development record covers four of 64 planned pools. Its 96,000 requests and 68,761 legal action labels remain development evidence. The historical handbook and current pool summaries describe different experiments.

## Source record

- [Project documentation at 13d90c5c4](https://github.com/ReviveCoding/aurora-ads-query/blob/13d90c5c47f9379d090883b2a36b6a2a3caa25a8/README.md)
- [docs/results.md](https://github.com/ReviveCoding/aurora-ads-query/blob/13d90c5c47f9379d090883b2a36b6a2a3caa25a8/docs/results.md)
- [evidence/matched/summary.json](https://github.com/ReviveCoding/aurora-ads-query/blob/13d90c5c47f9379d090883b2a36b6a2a3caa25a8/evidence/matched/summary.json)
- [evidence/f08/summary.json](https://github.com/ReviveCoding/aurora-ads-query/blob/13d90c5c47f9379d090883b2a36b6a2a3caa25a8/evidence/f08/summary.json)
- [baseline/G4_Reproduction_Handbook_EN.md](https://github.com/ReviveCoding/aurora-ads-query/blob/13d90c5c47f9379d090883b2a36b6a2a3caa25a8/baseline/G4_Reproduction_Handbook_EN.md)
