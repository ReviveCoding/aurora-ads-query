# Reproduce the G4 arrival-based policy study

This archive reproduces the new load-routing experiment from frozen G4 inputs on a CPU. Start with `G4_Policy_Improvement_Analysis_EN.md` for the research decision and seven-scenario results. The companion ZIP contains the complete files used by the report’s relative links.

## Run

The reference environment uses Linux x86_64, CPython 3.12.14, GNU g++ 14.2.0, libstdc++ and C++17. Python packages are pinned in `requirements.txt`. The simulator uses the C++ standard library shuffle. A compiler or standard-library change can change the exact stream. The executable and temporary build files are created in a temporary directory alongside the requested output. A fresh output directory is required. After package installation, the study performs no downloads.

~~~bash
unzip -q G4_Load_Routing_Evidence.zip -d g4-load-routing
cd g4-load-routing
sha256sum --quiet -c MANIFEST.sha256
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -B reproduce.py --out ../g4-fresh --jobs 2
~~~

A successful run prints both `Matched all 7 reference CSV files byte for byte.` and `Finished 3318 pool-by-policy rows.` The job count changes the number of concurrent scenarios. Each pool is independent and the output row order is fixed.

## Protocol and implementation

| File | Contents |
| --- | --- |
| `protocol.json` | Fixed policy, scenarios, seeds, pool sizes, controls and primary criteria |
| `reference/G4_Shared_Queue_Confirmation.zip` | Frozen reference simulator, fitted action table, original protocols and historical pool results |
| `reference/fresh_baseline_replay.json` | SHA-256 checks for the complete published project's 96 registered results, across seven stages |
| `reproduce.py` | Validates the reference hash, builds the CPU runner, checks controls, runs the seven cohorts and verifies every new output file |
| `load_router.cpp` | Builds matched streams, fixes policy assignment at arrival, checks the 16-minute rule and records outcomes |
| `analysis.py` | Loss accounting, paired confidence intervals, phase diagnostics and historical bounds |

The Python runner inserts an optional per-request assignment into a temporary copy of the archived `src/natural.cpp`. All existing policy actions, service accounting and scheduling rules use the original simulator. The five stationary generators are matched against the first original pool using the archived seed. Constant assignments are also checked against both component policies at the individual-request level in the first pool of each setting. Fresh outcome seeds do not overlap the archived natural pilot, natural confirmation, matched confirmation or successor confirmation.

For each new setting, pool indices run from 0 through 78 and contain 24,000 requests each. Paired arms share the arrivals, state, service and other random draws for each request. Each arm runs its own queue. The true phase is recorded for diagnostics. The policy chooses its branch from previous complete minutes of observed arrivals. Locked constants are listed in `protocol.json` and implemented in `load_router.cpp`.

## Output tables

| CSV under `results/` | Rows or contents |
| --- | --- |
| `pools.csv` | 3,318 rows, one per scenario, pool and policy |
| `contrasts.csv` | Per-arm paired margins, absolute modeled loss, loss differences, calls and mean wait |
| `gates.csv` | Primary designation and the two pass/fail decisions for the arrival switch in each of seven settings |
| `phase_diagnostics.csv` | Within-pool error and completion differences by low/high phase for the two alternating workloads |
| `routing.csv` | Exposures and learned-branch counts in each true arrival-rate phase |
| `historical_margins.csv` | Per-arm margins reconstructed from the archived natural confirmation pools |
| `historical_mixture_bounds.csv` | Necessary learned-policy shares for a fixed mixture chosen at the whole-pool level, calculated from historical point means |

In `pools.csv`, `n` is the request count, `feasible` counts requests with sufficient budget and valid approval, `U` counts valid executions while the slot is open, and `W` counts incorrect executions. `B` and `A` are paid submissions for budget and approval. Fees and loss are integer hundredths of a modeled unit. `expired` counts feasible requests terminating after slot closure. `wait_sum` sums minutes from paid submission to service start. `late_calls` counts finishes after the four-minute deadline or at or after expiry. `low_n`, `low_U` and `low_W` refer to requests that arrived under the low-rate generator. The two `router_learned_in_` columns contain the count of planned learned assignments in each rate phase and repeat across policy rows for the same pool. Count distinct requests using a single arm.

The full historical reproduction kit can be used separately to regenerate all seven original stages. Its release digest is recorded in `reference/fresh_baseline_replay.json`. [Full English G4 reproduction kit](https://github.com/ReviveCoding/aurora-ads-query/blob/v0.1.0/archives/G4_Reproduction_Kit_EN.zip)
