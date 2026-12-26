# AURORA-Ads-Query

[![CI](https://github.com/ReviveCoding/aurora-ads-query/actions/workflows/ci.yml/badge.svg)](https://github.com/ReviveCoding/aurora-ads-query/actions/workflows/ci.yml)

An advertising campaign change needs both a sufficient budget and approval. A policy has four simulated minutes to decide whether to pay for a lookup, act on the evidence already available or defer. Eight workers serve a shared FIFO queue, so a lookup for one request can delay the next. The simulator records what each policy could observe at decision time and accounts for errors, missed feasible requests, fees and worker time.

## Results

| Comparison | Population | Finding |
| --- | --- | --- |
| Sequential receipt policy versus the reference policy | 120,000 synthetic requests | 70 more valid completions and 1,289 fewer paid lookups at the same number of wrong executions |
| Cancel waiting work after a terminal decision | 57,600 requests across 24 paired development pools | In the congested selective condition, cancellation added 24 valid completions and reduced wrong executions by four. One of eight pools met the worker-time screen. Two were required for advancement. |
| Allocate simultaneous lookup opportunities | 135,168 eligible pairs across 176 pools | The signed guard improved on uniform allocation and lost to the 48-observation memory policy on wrong executions and total loss in both stationary conditions. |
| Integrated policy development | Four complete pools of 64 planned | The four completed pools contain 96,000 requests and 68,761 legal action labels. Independent confirmation remains pending. |

See the [result definitions and evidence](docs/results.md) and the [historical reproduction handbook](baseline/G4_Reproduction_Handbook_EN.md).

## Run the checks

Use Linux x86-64, CPython 3.12.14, Git and a C++17 compiler. Start from a Git checkout. For offline use, clone the full-history bundle from the release. For the historical v0.1.1 bundle, compare `git rev-parse HEAD` with `git rev-parse 'v0.1.1^{commit}'` before replay. A newer checkout can contain changes since that tag.

### Check the archives

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r runtime/requirements.txt
scripts/g4-python scripts/verify_release.py check
```

This checks the two distribution archives, extracted manifests and historical input list. The [English reproduction handbook](baseline/G4_Reproduction_Handbook_EN.md) covers the earlier experiments.

### Inspect the plan and review the tables

```sh
scripts/g4-python experiments/integrated/run.py preflight
scripts/g4-python experiments/integrated/run.py plan all
scripts/g4-python -m unittest discover -s tests
scripts/g4-python -m unittest discover -s references/G4_Shared_Queue_Confirmation/tests
scripts/g4-python -m verification.review_release_tables
```

The plan prints stage allocations without starting a campaign. The table review checks the recorded evidence behind the [reported comparisons](docs/results.md). The Linux tests compile the native queue adapters. The Windows launcher prepares the registered Docker image and runs the integrity check by default. Run `Start-G4.cmd --check` with Docker Desktop available, or use `g4-env.cmd` to pass a command to the prepared image.

## Repository guide

| Directory | Contents |
| --- | --- |
| `baseline/`, `load-routing/`, `references/` | Historical replay code, comparison policies, registered protocols, synthetic inputs and expected outputs |
| `experiments/cancel_queue/` | Cancellation policy, paired pilot and registered advancement screen |
| `experiments/integrated/` | Shared-service simulation, decision-time evidence, audit sampling, off-policy analysis and stage allocation |
| `evidence/` | Measured pilot totals, matched-pair results and completed development-pool records |
| `verification/` | Independent readers for raw ledgers and published tables |
| `variants/` | Development-only changes to yield between pools, checkpoint branch labels and accumulate losses incrementally |

The [release assets](https://github.com/ReviveCoding/aurora-ads-query/releases/latest) include an offline Git bundle, source ZIP, full synthetic cancellation ledgers and SHA-256 checksums. The [reproduction notes](docs/reproduction.md) describe the historical archives, optional variants and checkpoint boundaries.

To move an existing research campaign, see [continuing a development checkpoint](docs/checkpoint-transfer.md). It explains how to verify saved results and select the next registered pool on another host.

## Technical report

[PDF, 8 pages](TECHNICAL_REPORT.pdf) · [LaTeX source](TECHNICAL_REPORT.tex) · [Short report](TECHNICAL_REPORT.md)

## Pretrained weights and inference

The frozen lookup and timing probabilities drive the two-step learned planner in the shared-queue study. The release includes a CPU scorer for all 40 starting states.

[Download the weights](https://github.com/ReviveCoding/aurora-ads-query/releases/tag/reference-weights-v1) · [Run inference and reproduce the checks](WEIGHTS.md) · [Inference code](tools/infer_reference.py)
