"""Rebuild G4 from frozen inputs and compare fresh files with the archived evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import zipfile
from importlib.metadata import version

ROOT = Path(__file__).resolve().parent
ARCHIVES = {
    "initial": ("G4_Sequential_Query_Code_Logs_Results.zip", "."),
    "confirmation": ("G4_Confirmatory_60000_Evidence.zip", "."),
    "followup": ("G4_Independent_Followup_Evidence.zip", "g4_followup"),
    "signals": ("G4_Approval_Budget_Experiment_Evidence.zip", "G4_Approval_Budget_Experiment"),
    "queue": ("G4_Shared_Queue_Confirmation.zip", "G4_Shared_Queue_Confirmation"),
}
STAGES = ("initial", "confirmation", "followup", "signals", "exploration", "development", "queue")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, values):
    path.write_text(json.dumps(values, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def check_sources():
    expected = json.loads((ROOT / "source_hashes.json").read_text())
    for name, value in expected.items():
        if digest(ROOT / name) != value:
            raise ValueError(f"Frozen input differs: {name}")
    print(f"Verified {len(expected)} frozen inputs.", flush=True)
    return expected


def unpack(name, folder):
    filename, subdir = ARCHIVES[name]
    with zipfile.ZipFile(ROOT / "archives" / filename) as source:
        source.extractall(folder)
    return (folder / subdir).resolve()


def same_file(expected, actual, verified, label):
    value = digest(actual)
    if value != digest(expected):
        raise ValueError(f"Output differs: {label} ({actual})")
    verified[label] = value


def same_directory(expected, actual, verified, prefix=""):
    def names(root):
        return {p.relative_to(root) for p in root.rglob("*") if p.is_file()}

    if names(expected) != names(actual):
        raise ValueError(f"Result file names differ: {names(expected) ^ names(actual)}")
    for name in sorted(names(expected)):
        same_file(expected / name, actual / name, verified, prefix + str(name))


def run_command(args, cwd, log, env):
    command = [sys.executable, "-B", *map(str, args)]
    print(f"  {Path(str(args[0])).name} {' '.join(map(str, args[1:]))}", flush=True)
    with log.open("wb") as stream:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        tail = log.read_text(errors="replace").splitlines()[-12:]
        raise RuntimeError(f"{log.name} (exit {result.returncode})\n" + "\n".join(tail))


def development(stage, src, home, env, verified):
    expected = ROOT / "development" / "expected"
    scripts = home / "scripts"
    scripts.mkdir()
    # Only the three historical /tmp filenames are relocated; preserve the archived scripts.
    for path in sorted((ROOT / "development" / "original").glob("*.py")):
        content = path.read_text().replace("'/tmp/g4_mature_tape_v1.npz'", "'g4_mature_tape_v1.npz'")
        content = content.replace("'/tmp/g4open_policy_'", "'g4open_policy_'")
        (scripts / path.name).write_text(content)
    env["G4_REPLAY"] = str(src)
    output = home / "generated"
    output.mkdir()

    def go(name, args=(), log=None, compare=True):
        log = log or (name + ".log")
        run_command([scripts / (name + ".py"), *args], output, output / log, env)
        if compare:
            same_file(expected / log, output / log, verified, log)

    def data(name):
        same_file(expected / name, output / name, verified, name)

    if stage == "development":
        go("g4_maturity_cohort_v1", compare=False)
        data("g4_mature_tape_v1.npz")
        for name in ("g4_mature_router_eval_v1", "g4_capacity_routing_v1",
                     "g4_logged_guard_v1", "g4_confirm_irregular"):
            go(name)
        return
    # Input tapes of the earlier signals experiment are shipped and independently rebuilt by 'signals'.
    (output / "output").mkdir()
    for sample in ("natural", "degraded_independent"):
        shutil.copyfile(src / "output" / (sample + ".npz"), output / "output" / (sample + ".npz"))
        go("g4open_policy_pathstudy", [sample], "path_" + sample + ".log", compare=False)
        data("g4open_policy_" + sample + ".npz")
    go("g4open_policy_contrast", compare=False)
    for sample in ("natural", "degraded_independent", "fresh"):
        go("g4open_policy_profile", [sample], "g4open_profile_" + sample + ".log")
        go("g4open_policy_outage", [sample], "g4open_outage_" + sample + ".log")
    go("g4open_confirm_ratio", log="g4open_holdout_confirmation.log")
    go("g4open_confirm_differences")


def run_stage(name, out, jobs):
    started = time.monotonic()
    home = out / name
    home.mkdir(parents=True, exist_ok=False)
    parent = "signals" if name in ("exploration", "development") else name
    src = unpack(parent, home / "source")
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               PYTHONDONTWRITEBYTECODE="1", PYTHONHASHSEED="0", PYTHONIOENCODING="utf-8")
    env.pop("PYTHONOPTIMIZE", None)
    logs = home / "logs"
    logs.mkdir()
    gen = home / "generated"
    verified = {}
    def go(label, *command):
        run_command(command, src, logs / (label + ".log"), env)

    print(f"Running {name}", flush=True)
    if name == "initial":
        go("generate", "run_experiment.py", "--out", gen)
        go("verify", "verify.py", "--out", gen)
        same_directory(src / "results", gen, verified)
    elif name == "confirmation":
        repeat = home / "repeat"
        audit = home / "audit"
        go("generate", "run_confirmation.py", "--out", gen)
        go("repeat", "run_confirmation.py", "--out", repeat)
        go("audit", "audit_confirmation.py", "--run", gen, "--replay", repeat, "--out", audit)
        pilot = home / "parent_audit"
        shutil.copytree(src / "reference" / "results", pilot)
        go("pilot_audit", src / "reference" / "verify.py", "--out", pilot)
        same_directory(src / "results", gen, verified)
        for path in sorted((src / "verification").iterdir()):
            fresh = pilot / "verification.json" if path.name == "pilot_full_reaudit.json" else audit / path.name
            same_file(path, fresh, verified, "verification/" + path.name)
    elif name == "followup":
        go("generate", "experiment.py", "--out", gen)
        for script in ("analyze", "integration", "verify"):
            go(script, script + ".py", gen)
        same_directory(src / "results", gen, verified)
    elif name == "signals":
        go("reproduce", "reproduce.py", gen)
        same_directory(src / "output", gen / "output", verified)
    elif name == "queue":
        go("replay", "replay.py", "--out", gen, "--jobs", jobs)
        source = ROOT / "archives" / ARCHIVES["signals"][0]
        go("verify", "tests/verify_bundle.py", gen, "--source", source, "--record", home / "queue_audit.json")
        same_directory(src / "output", gen, verified)
    else:
        development(name, src, home, env, verified)

    result = {"stage": name, "status": "pass", "seconds": round(time.monotonic()-started, 2),
              "identical_files": len(verified), "sha256": verified}
    write_json(home / "verification.json", result)
    print(f"{name}: {len(verified)} byte-identical, {result['seconds']} s", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="check the original sources without executing the experiments")
    run = commands.add_parser("run", help="rebuild and compare against the original outputs")
    run.add_argument("--out", required=True, type=Path, help="output root; selected stage directories must be new")
    run.add_argument("--stages", nargs="+", choices=STAGES, default=STAGES)
    run.add_argument("--jobs", type=int, default=3, help="worker count for the C++ queue replay")
    args = parser.parse_args()
    check_sources()
    if args.command == "run":
        if args.jobs < 1 or len(args.stages) != len(set(args.stages)):
            parser.error("Use positive jobs and unique stage names.")
        print(platform.python_version(), {p:version(p) for p in ("numpy", "scipy", "pandas")}, flush=True)
        for stage in args.stages:
            run_stage(stage, args.out.resolve(), args.jobs)


if __name__ == "__main__":
    main()
