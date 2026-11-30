"""Verify the G4 inputs, reproduce the two published releases, and retain a local receipt."""
import argparse
from datetime import UTC, datetime
import hashlib
from importlib.metadata import distribution, version
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
import zlib


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "baseline"
ROUTING = ROOT / "load-routing"
ARCHIVES = {
    "G4_Reproduction_Kit_EN.zip": "5ca6cb79c27d80188186b0dee2cb1204e3c26ebdb52ad10957d04bc8d43aa1e6",
    "G4_Load_Routing_Evidence.zip": "9214bd5655c6118e96f269bfcf55e0b70e4073c05887e556432056a7294e2a7b",
}
STAGES = ("initial", "confirmation", "followup", "signals", "exploration", "development", "queue")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def extract_once(archive, destination):
    if destination.is_dir():
        return
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".g4-unpack-") as tmp:
        tree = Path(tmp) / "tree"
        with zipfile.ZipFile(archive) as source:
            source.extractall(tree)
        tree.rename(destination)


def check_inputs():
    for name, expected in ARCHIVES.items():
        if sha256(ROOT / "archives" / name) != expected:
            raise ValueError(f"Archive digest differs: {name}")
    extract_once(ROOT / "archives" / "G4_Reproduction_Kit_EN.zip", BASELINE)
    extract_once(ROOT / "archives" / "G4_Load_Routing_Evidence.zip", ROUTING)
    for folder in (BASELINE, ROUTING):
        subprocess.run(["sha256sum", "--quiet", "-c", "MANIFEST.sha256"], cwd=folder, check=True)
    extract_once(ROUTING / "reference/G4_Shared_Queue_Confirmation.zip", ROOT / "references")
    src = ROOT / "references/G4_Shared_Queue_Confirmation"
    subprocess.run(["sha256sum", "--quiet", "-c", "MANIFEST.sha256"], cwd=src, check=True)
    subprocess.run([sys.executable, "-B", "reproduce.py", "check"], cwd=BASELINE, check=True)
    print("Both release archives and the three extracted manifests match.", flush=True)


def run_logged(command, cwd, log, env=None):
    print(f"Writing {log.relative_to(ROOT)}", flush=True)
    with log.open("x", encoding="utf-8") as f:
        child = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, bufsize=1)
        for line in child.stdout:
            print(line, end="", flush=True)
            f.write(line)
            f.flush()
        result = child.wait()
    if result:
        raise subprocess.CalledProcessError(result, command)


def dot_fingerprints():
    import numpy as np
    fingerprints = {}
    for n in (2, 3, 7, 40):
        rng = np.random.default_rng(923 + n)
        weights = np.full(n, 0.35 * 0.4 / 3 if n == 2 else 1 / n)
        values = rng.normal(size=(1200, n))
        dots = np.array([weights @ v for v in values])
        fingerprints[str(n)] = hashlib.sha256(dots.tobytes()).hexdigest()
    return fingerprints


def reference_environment():
    expected = {"2": "202e7229494d6dc6", "3": "c6e68c62352728fe"}
    probe = [sys.executable, "-B", str(Path(__file__).resolve()), "probe"]
    native = json.loads(subprocess.check_output(probe, text=True))
    def matches(values):
        return all(values[k].startswith(v) for k, v in expected.items())
    if matches(native):
        return None, {"method": "native CBLAS", "native": native, "selected": native}
    shim = Path("/opt/g4-reference-dot.so")
    provider, = distribution("numpy").locate_file("numpy.libs").glob("*openblas*.so")
    if not shim.is_file():
        raise RuntimeError("Use the supplied G4 Docker image for reference rounding on this CPU.")
    env = os.environ.copy()
    env["G4_NUMPY_BLAS"] = str(provider)
    env["LD_PRELOAD"] = ":".join(filter(None, (str(shim), env.get("LD_PRELOAD"))))
    selected = json.loads(subprocess.check_output(probe, text=True, env=env))
    if not matches(selected) or any(selected[k] != native[k] for k in ("7", "40")):
        raise ValueError("The short-dot reference fingerprints or the native controls differ.")
    return env, {"method": "fused multiply-add for unit-stride lengths 2 and 3",
                 "native": native, "selected": selected, "provider_sha256": sha256(provider),
                 "reference_dot_source_sha256": sha256(ROOT / "runtime/reference_dot.c")}


def product(stage_folder, stage, key):
    if stage == "confirmation" and key.startswith("verification/"):
        name = Path(key).name
        if name == "pilot_full_reaudit.json":
            return stage_folder / "parent_audit/verification.json"
        return stage_folder / "audit" / name
    products = "generated/output" if stage == "signals" else "generated"
    return stage_folder / products / key


def stage_receipt(out, stage, expected):
    folder = out / "baseline" / stage
    receipt = json.loads((folder / "verification.json").read_text())
    if receipt["status"] != "pass" or receipt["sha256"] != expected or receipt["identical_files"] != len(expected):
        raise ValueError(f"Replay receipt differs for {stage}")
    for key, value in expected.items():
        if sha256(product(folder, stage, key)) != value:
            raise ValueError(f"On-disk output differs: {stage}/{key}")
    return {"matched": len(expected), "sha256": expected}


def preserve_attempt(out, stage, target):
    attempts = out / "attempts"
    attempts.mkdir(exist_ok=True)
    slot = Path(tempfile.mkdtemp(prefix=stage + "-", dir=attempts))
    if target.exists():
        target.rename(slot / stage)
    log = out / (stage + ".log")
    if log.exists():
        log.rename(slot / log.name)


def run_stage(out, stage, jobs, env=None):
    routing = stage == "routing"
    destination = out / "routing" if routing else out / "baseline" / stage
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or (out / (stage + ".log")).exists():
        preserve_attempt(out, stage, destination)
    with tempfile.TemporaryDirectory(prefix="g4-local-") as tmp:
        native = Path(tmp) / "out"
        source = native if routing else native / stage
        folder = ROUTING if routing else BASELINE
        args = [sys.executable, "-B", "reproduce.py"]
        if not routing:
            args += ["run", "--stages", stage]
        args += ["--out", str(native), "--jobs", str(jobs)]
        print(f"Replaying {stage}", flush=True)
        try:
            run_logged(args, folder, out / (stage + ".log"), env)
        finally:
            if source.is_dir():
                shutil.copytree(source, destination)


def csv_hashes(folder):
    return {p.name: sha256(p) for p in sorted(folder.glob("*.csv"))}


def validate_completed_receipt(path, out, stages, routing):
    """Validate the wrapper's existing receipt schema without changing evidence."""
    def require(condition, field):
        if not condition:
            raise ValueError(f"Invalid completed receipt {path}: {field}")

    def keys(value, expected):
        return isinstance(value, dict) and set(value) == set(expected)

    def digest(value):
        return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)

    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, f"duplicate field {key}")
            obj[key] = value
        return obj

    require(path.is_file() and not path.is_symlink(), "expected a regular receipt file")
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"Invalid completed receipt {path}: {exc}") from exc
    require(keys(receipt, (
        "status", "completed_utc", "device", "run_directory", "environment",
        "weighted_sum_backend", "release_archives", "baseline_stages",
        "baseline_files_matched", "routing_tables_matched", "routing_sha256",
    )), "receipt schema")
    require(receipt["status"] == "pass", "status")
    try:
        completed = datetime.fromisoformat(receipt["completed_utc"])
        require(completed.utcoffset() is not None and completed.utcoffset().total_seconds() == 0,
                "completed_utc must be UTC")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid completed receipt {path}: completed_utc") from exc
    require(isinstance(receipt["device"], str) and bool(receipt["device"].strip()), "device")
    require(receipt["run_directory"] == out.relative_to(ROOT).as_posix(), "run_directory identity")
    require(receipt["release_archives"] == ARCHIVES, "release_archives identity")
    environment = receipt["environment"]
    require(keys(environment, ("python", "compiler", "machine", "zlib", "numpy", "scipy", "pandas")),
            "environment schema")
    require(all(isinstance(v, str) and v.strip() for v in environment.values()), "environment values")
    backend = receipt["weighted_sum_backend"]
    require(isinstance(backend, dict), "weighted_sum_backend schema")
    backend_keys = {"method", "native", "selected", "applicable_stages"}
    method = backend.get("method")
    require(method in ("native CBLAS", "fused multiply-add for unit-stride lengths 2 and 3"),
            "weighted_sum_backend method")
    if method != "native CBLAS":
        backend_keys.update(("provider_sha256", "reference_dot_source_sha256"))
    require(keys(backend, backend_keys), "weighted_sum_backend schema")
    require(backend["applicable_stages"] == ["signals", "exploration"], "applicable_stages")
    for field in ("native", "selected"):
        require(keys(backend[field], ("2", "3", "7", "40")), f"{field} fingerprints schema")
        require(all(digest(v) for v in backend[field].values()), f"{field} fingerprints")
    for field in backend_keys - {"method", "native", "selected", "applicable_stages"}:
        require(digest(backend[field]), field)
    require(keys(receipt["baseline_stages"], stages), "baseline_stages schema")
    for stage, expected in stages.items():
        entry = receipt["baseline_stages"][stage]
        require(keys(entry, ("matched", "sha256")), f"{stage} schema")
        require(type(entry["matched"]) is int and entry == expected, f"{stage} hashes/count")
    require(type(receipt["baseline_files_matched"]) is int and
            receipt["baseline_files_matched"] == sum(s["matched"] for s in stages.values()) == 96,
            "baseline_files_matched")
    require(type(receipt["routing_tables_matched"]) is int and
            receipt["routing_tables_matched"] == len(routing) == 7, "routing_tables_matched")
    require(receipt["routing_sha256"] == routing, "routing_sha256")


def publish_receipt(path, receipt):
    """Link a closed, flushed sibling into place atomically, without replacement."""
    serialized = json.dumps(receipt, indent=2, allow_nan=False) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".verified-", suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
        # Keep the sibling on any failure, including an interrupted/partial write.
        stream.write(serialized)
        stream.flush()
        os.fsync(stream.fileno())
    # Hard-link creation is atomic and fails if *any* destination entry exists.
    # Unsupported filesystems fail closed, retaining the diagnostic sibling.
    os.link(temporary, path)
    temporary.unlink()


def replay(jobs, resume):
    check_inputs()
    reference_env, numeric = reference_environment()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)
    if resume:
        out = resume.resolve()
        if out.parent != runs.resolve() or not out.is_dir():
            raise ValueError("Choose an existing run directly under the project runs directory.")
    else:
        out = Path(tempfile.mkdtemp(prefix=f"replay-{stamp}-", dir=runs))
    # The replay runs inside the Linux project container. A directory lock also
    # covers a fresh run that a second process discovers and tries to resume.
    import fcntl
    directory_fd = os.open(out, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        replay_in_directory(out, jobs, reference_env, numeric)
    finally:
        os.close(directory_fd)


def replay_in_directory(out, jobs, reference_env, numeric):
    archive_receipt = out / "verified.json"
    completed = os.path.lexists(archive_receipt)
    historical = json.loads((ROUTING / "reference/fresh_baseline_replay.json").read_text())
    if completed:
        expected_stages = {
            stage: {"matched": len(historical["stage_verifications"][stage]["sha256"]),
                    "sha256": historical["stage_verifications"][stage]["sha256"]}
            for stage in STAGES
        }
        validate_completed_receipt(archive_receipt, out, expected_stages, csv_hashes(ROUTING / "results"))
    stages = {}
    for stage in STAGES:
        expected = historical["stage_verifications"][stage]["sha256"]
        try:
            stages[stage] = stage_receipt(out, stage, expected)
        except FileNotFoundError as error:
            if completed:
                raise ValueError(f"Completed run is missing its stage receipt or product: {stage}") from error
            run_stage(out, stage, jobs, reference_env if stage in ("signals", "exploration") else None)
            stages[stage] = stage_receipt(out, stage, expected)
        print(f"{stage}: {len(expected)} generated files verified on disk", flush=True)
    expected = csv_hashes(ROUTING / "results")
    if csv_hashes(out / "routing") != expected:
        if completed:
            raise ValueError("Completed run routing tables differ")
        run_stage(out, "routing", jobs)
    actual = csv_hashes(out / "routing")
    count = sum(v["matched"] for v in stages.values())
    if count != 96 or actual != expected or len(actual) != 7:
        raise ValueError("Published release totals or routing tables differ")
    if completed:
        print(f"Verified existing run; retained {archive_receipt.relative_to(ROOT)}", flush=True)
        return
    receipt = {
        "status": "pass", "completed_utc": datetime.now(UTC).isoformat(),
        "device": os.environ.get("G4_DEVICE", "local"),
        "run_directory": out.relative_to(ROOT).as_posix(),
        "environment": {"python": platform.python_version(),
                        "compiler": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
                        "machine": platform.machine(), "zlib": zlib.ZLIB_RUNTIME_VERSION,
                        **{p: version(p) for p in ("numpy", "scipy", "pandas")}},
        "weighted_sum_backend": {**numeric, "applicable_stages": ["signals", "exploration"]},
        "release_archives": ARCHIVES, "baseline_stages": stages, "baseline_files_matched": count,
        "routing_tables_matched": len(actual), "routing_sha256": actual,
    }
    publish_receipt(archive_receipt, receipt)
    print(f"Verified {count} baseline files in seven stages and {len(actual)} routing tables.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "probe", "replay"))
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if args.action == "check":
        check_inputs()
    elif args.action == "probe":
        print(json.dumps(dot_fingerprints()))
    else:
        replay(args.jobs, args.resume)
