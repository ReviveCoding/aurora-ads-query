# Reproducing the release

## Historical evidence

Run `scripts/g4-python scripts/verify_release.py check` from a Git checkout. It verifies the two distribution archives, the manifests of the extracted baseline, routing and shared-queue trees, and the frozen historical input list. To reproduce the numerical outputs in the reference environment, use the image defined in [runtime/Dockerfile](../runtime/Dockerfile) and run `python scripts/verify_release.py replay` in the mounted checkout. The numerical replay has seven stages and seven routing tables.

The distribution archives use repository links in the historical reports. Their SHA-256 digests identify this edition. Historical replay records retain the archive identities from the original runs. Scientific inputs, simulator sources, historical measurements and expected numerical outputs in the three frozen trees retain their original byte content. The historical image receipt records the previously used image. Docker assigns a new image ID to a local rebuild.

## Cancellation evidence

Extract `f08-pilot-evidence.zip` from the release, then run the following command with the path to the extracted `f08` directory.

```sh
scripts/g4-python -m verification.review_f08_pilot /path/to/f08
```

The archive contains a portable pilot receipt and all 99 scientific files named by it. The receipt omits the original machine path and working-branch label. The numerical files and their digests are unchanged. The reader checks the raw request, decision and job ledgers, reconstructs the FIFO and recomputes the screen. The repository also includes the three summary tables for direct inspection.

## Development variants

The release default implements the simulator used to collect the reported measurements. For an independent engineering comparison, apply the three files in `variants/` in numeric order to a separate clean checkout, one at a time with `git apply`. The first permits yielding after a completed pool. The second checkpoints replayed branch labels. The third adds incremental loss accounting and a fixed-input profiler. The CI job checks that the patches apply and runs their fixed-input tests. These variants have no full-pool speedup or policy-performance claim.

The original campaign checks source and environment identity before reusing successful receipts. Continue that campaign from its saved original environment. Use a new output directory for experiments from this published checkout.
