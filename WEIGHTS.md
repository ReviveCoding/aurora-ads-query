# AURORA reference planner probabilities

The frozen lookup and timing probabilities drive the two-step learned planner in the shared-queue study. The release includes a CPU scorer for all 40 starting states.

## Files and integrity

`learned_model.json` is the original fitted table read by `references/G4_Shared_Queue_Confirmation/vendor/experiment.py`. The scorer checks its bytes against this checkout before passing it to `planning.Policies`. The archive contains only synthetic-study probabilities and a checksum list.

Download [aurora-query-policy-weights-v1.zip](https://github.com/ReviveCoding/aurora-ads-query/releases/download/reference-weights-v1/aurora-query-policy-weights-v1.zip) and [SHA256SUMS](https://github.com/ReviveCoding/aurora-ads-query/releases/download/reference-weights-v1/SHA256SUMS) to a separate directory. From a clean checkout of this tag, run the following commands in a Linux shell. Set ASSETS to that directory and use an empty output directory.

~~~sh
ASSETS=/path/to/downloads
(cd "$ASSETS" && sha256sum -c SHA256SUMS) || exit 1
python -m zipfile -e "$ASSETS/aurora-query-policy-weights-v1.zip" weights
(cd weights && sha256sum -c CHECKSUMS.txt) || exit 1
~~~

## Inference and evaluation

Use Python 3.12 from the checkout root. The first two commands use the reference policy. Index 0 has two visible negative receipts and returns `defer`.

~~~sh
python tools/infer_reference.py --weights weights/learned_model.json --index 0
python tools/infer_reference.py --weights weights/learned_model.json
~~~

For aggregate results, install `runtime/requirements.txt` in `.venv` as described in the README. On Linux, run `scripts/g4-python -m verification.review_release_tables` and `scripts/g4-python -m unittest discover -s references/G4_Shared_Queue_Confirmation/tests`. The first audits stored totals. See [historical replay](docs/reproduction.md) for the simulator and evaluation protocol.

## Verification scope

At the 40 starting states the planner chose a budget lookup 6 times, an approval lookup 4 times, deferral 20 times, execution 5 times and waiting 5 times. These are unweighted state counts. The scorer also reports probabilities under the registered mixture. The 120,000-request comparison in the README covers a separate simulation.
