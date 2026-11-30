# Reproducing the release

## Offline checkout

Download the release files into the same directory and run the commands below on a Linux x86-64 machine with Git installed. The bundle includes the branch and release tags, so provenance checks can identify the source without a network connection.

```sh
sha256sum -c SHA256SUMS.txt
git clone aurora-ads-query-v0.1.1.bundle aurora-ads-query
cd aurora-ads-query
git rev-parse HEAD
git rev-parse 'v0.1.1^{commit}'
```

The last two commands should print the same commit. Install the numerical environment as described in the [README](../README.md). For a paused campaign, follow the [checkpoint transfer instructions](checkpoint-transfer.md).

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

Use the saved original environment to continue an existing campaign. Start new studies in a separate output directory. The checkpoint reader records cross-host development results with their actual host identity.
