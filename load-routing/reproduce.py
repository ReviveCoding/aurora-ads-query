"""Replay the G4 arrival-based policy comparison from the included frozen queue archive."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

import pandas as pd

from analysis import analyze

ROOT = Path(__file__).resolve().parent
SPEC = json.loads((ROOT / "protocol.json").read_text())
PREFIX = "G4_Shared_Queue_Confirmation/"
NATIVE_METRICS = [
    "n", "feasible", "U", "W", "B", "A", "fees_cents", "loss_cents", "expired", "wait_sum", "late_calls"
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_once(text, original, replacement):
    if text.count(original) != 1:
        raise ValueError(f"Expected exactly one frozen source match for {original}")
    return text.replace(original, replacement)


def prepare(work):
    native = ROOT / "reference" / "G4_Shared_Queue_Confirmation.zip"
    if sha(native) != SPEC["reference_archive_sha256"]:
        raise ValueError("Frozen reference archive hash mismatch")
    with zipfile.ZipFile(native) as archive:
        src = archive.read(PREFIX + "src/natural.cpp").decode()
        (work / "common.hpp").write_bytes(archive.read(PREFIX + "src/common.hpp"))
        (work / "action_table.txt").write_bytes(archive.read(PREFIX + "output/action_table.txt"))
        prior = {}
        for name in ("natural_confirm_pools", "natural_pilot_pools", "successor_confirm_pools",
                     "matched_confirm_pools"):
            with archive.open(PREFIX + "output/" + name + ".csv") as f:
                prior[name] = pd.read_csv(f)
    src = replace_once(src, "int arm,int env,int phase,bool unlimited){",
                       "int default_arm,int env,int phase,bool unlimited,const vector<int>* assignments=nullptr){")
    src = replace_once(src, "const World& w=worlds[id];State& s=states[id];",
                       "const int arm=assignments?assignments->at(id):default_arm;\n"
                       "            const World& w=worlds[id];State& s=states[id];")
    (work / "routed_natural.cpp").write_text(src)
    shutil.copyfile(ROOT / "load_router.cpp", work / "load_router.cpp")
    subprocess.run(["g++", "-O2", "-std=c++17", "load_router.cpp", "-o", "run_queue"], cwd=work, check=True)
    return prior


def run_setting(work, scenario, pools, seed, tag):
    path = work / f"{tag}_{scenario}.csv"
    with path.open("wb") as f:
        subprocess.run([work / "run_queue", work / "action_table.txt", str(scenario), str(pools),
                        str(SPEC["requests_per_pool"]), str(seed)], stdout=f, check=True)
    return pd.read_csv(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="A new directory for generated CSV files")
    parser.add_argument("--jobs", default=2, type=int)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    out = args.out.resolve()
    if out.exists():
        parser.error("choose a new output directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="g4_build_", dir=out.parent) as tmp:
        work = Path(tmp)
        prior = prepare(work)
        original = prior["natural_confirm_pools"].query("pool == 0")
        for scenario in range(5):
            control = run_setting(work, scenario, 1, SPEC["reference_seed"], "control")
            key = ["scenario","pool","seed","arm"]
            control = control[control.arm != "load_router"].set_index(key).sort_index()
            ref = original.set_index(key).loc[control.index]
            pd.testing.assert_frame_equal(control[NATIVE_METRICS], ref[NATIVE_METRICS])
        with ThreadPoolExecutor(max_workers=args.jobs) as executor:
            futures = [executor.submit(run_setting, work, i, SPEC["pools"], SPEC["base_seed"], "new")
                       for i in range(len(SPEC["scenarios"]))]
            data = pd.concat([f.result() for f in futures], ignore_index=True)
        generated = work / "output"
        generated.mkdir()
        data.to_csv(generated / "pools.csv", index=False)
        analyze(data, prior, SPEC, generated)
        expected = ROOT / "results"
        if expected.exists():
            disk = {p.name: sha(p) for p in sorted(expected.glob("*.csv"))}
            rerun = {p.name: sha(p) for p in sorted(generated.glob("*.csv"))}
            if not disk or disk != rerun:
                raise ValueError("Replay differs from released CSV files")
            print(f"Matched all {len(disk)} reference CSV files byte for byte.")
        generated.rename(out)
    print(f"Finished {len(data)} pool-by-policy rows.")


if __name__ == "__main__":
    main()
