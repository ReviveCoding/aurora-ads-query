# Continuing a development checkpoint

A saved pool receipt binds a pool and its seed to the source, inputs and runtime that produced it. The original runner checks the CPU and platform as well as code and package versions. A different PC can therefore restore all the files and still produce a different runtime identity.

Use the private working checkpoint for ongoing research. The release Git bundle provides an offline checkout of the published software and evidence. The source ZIP supports table review and archive verification. Commands that read Git provenance require a checkout with Git history.

## Inspect the checkpoint

The portable restoration package installs a status command in the restored Linux account. Running it with no arguments verifies the original pool receipts and prints the next registered pool and seed. The working snapshot for this release contains four completed development pools. Its next pool is `pool-00-004`, seed `1100000004`.

```sh
~/.local/bin/g4-checkpoint status
```

## Continue work

When status reports `original_runner_compatible: true`, the original development runner can validate and reuse its completed pools, starting at the first incomplete one.

```sh
~/.local/bin/g4-checkpoint resume-original
```

When the new PC changes only the CPU or Linux platform identity, the following command runs one outstanding development pool with the original simulator and seed allocation. Run it again for the next pool.

```sh
~/.local/bin/g4-checkpoint next
```

The new pool receipt records the actual host, the checkpoint identity and the continuation software identity. The files are written to a sibling run directory whose name ends in `-portable-develop`. Status validates receipts across the original and continuation directories and rejects duplicate pools. A failed attempt retains its record and leaves its seed available for retry. Changes to inputs, source, dependencies, thread settings or compiler settings require a new registered run.

Results collected across host identities remain identifiable by host. The continuation records per-pool development evidence. The original single-environment runner retains its own stage-completion and confirmation requirements.

For an existing checkpoint with a separately supplied trusted digest, run the standalone [continuation reader](../scripts/portable_development.py) through the original checkout's `scripts/g4-python`. The reader accepts `status`, `next` and `resume-original`, plus `--snapshot <resume.json>` and `--sha256 <digest>`. Install the reader outside the measured simulator modules to preserve their source identity.
