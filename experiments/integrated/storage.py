"""Immutable successful attempts and hash-checked resumable stage receipts."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
import platform
import subprocess
from .design import fingerprint
from . import runtime

ROOT=Path(__file__).resolve().parents[2]


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda:src.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def put(path,data):
    with tempfile.NamedTemporaryFile("w",dir=path.parent,delete=False) as f:
        json.dump(data,f,allow_nan=False,sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path)


def get(path):
    return json.loads(path.read_text())


def lines(path,rows):
    with path.open("x") as f:
        for row in rows:
            f.write(json.dumps(row,allow_nan=False,separators=(",",":"))+"\n")


def read_lines(path):
    with path.open() as f:
        yield from map(json.loads,f)


def provenance():
    environment=runtime.check()
    from experiments.cancel_queue import run as original
    files=sorted(Path(__file__).parent.glob("*.py"))+sorted(Path(__file__).parent.glob("*.cpp"))
    files.extend([original.HERE/n for n in ("protocol.json","pilot.cpp","scheduler.hpp","run.py")])
    files.extend([ROOT/"experiments/checked_ope.py",ROOT/"experiments/trace_queue.py",ROOT/"experiments/queue_trace.hpp",
                  ROOT/"scripts/join_ledger.py",ROOT/"scripts/g4-python",ROOT/"runtime/Dockerfile",
                  ROOT/"runtime/requirements.txt",original.REF/"ledger/join.py",
                  original.REF/"src/matched.cpp", original.REF/"vendor/reference/learned_model.json"])
    return dict(source={str(p.relative_to(ROOT)):sha(p) for p in files},inputs=original.checked_inputs(),
                head=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
                branch=subprocess.check_output(["git","branch","--show-current"],cwd=ROOT,text=True).strip(),
                **environment,platform=platform.platform(),
                thread_settings={k:os.environ.get(k) for k in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS")},
                cpu=next((l.split(":",1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
                          if l.startswith("model name")),platform.machine()), threads=1,
                compiler=subprocess.check_output(["g++","--version"],text=True).splitlines()[0],flags=["-std=c++17","-O2"])


def validate(path):
    receipt=get(path/"receipt.json")
    names=set(receipt["files"])
    if "attempt" in receipt:
        attempt=receipt["attempt"]
        if not attempt.startswith("attempt-") or Path(attempt).name!=attempt:
            raise ValueError("invalid pool attempt")
        inventory={str(p.relative_to(path)) for p in (path/attempt).rglob("*") if p.is_file()}
        status=get(path/attempt/"status.json")
        if (names!=inventory or attempt+"/status.json" not in names or
                status!={"status":"complete","key":receipt["key"]} or receipt["key"]!=get(path/"identity.json")):
            raise ValueError("incomplete or inconsistent pool receipt")
    else:
        check_stage_inventory(receipt)
    if receipt["status"]!="complete" or any(sha(path/n)!=h for n,h in receipt["files"].items()):
        raise ValueError(f"incomplete or altered receipt {path}")
    return receipt


def check_stage_inventory(receipt):
    pools=receipt["pools"]
    expected={"plan.json","artifact.json"}|{f"{p}/receipt.json" for p in pools}
    if (len(set(pools))!=len(pools) or len(pools)!=receipt["completed"] or len(pools)!=receipt["planned"]
            or receipt["artifact"]!="artifact.json" or set(receipt["files"])!=expected):
        raise ValueError("stage receipt missing planned pool or artifact hashes")


def check_retry(identity, previous):
    if previous is not None and previous!=identity:
        raise ValueError("retry identity differs; preserve the old attempt and seed")


def check_completed(planned, completed):
    if len(set(planned))!=len(planned) or len(set(completed))!=len(completed) or set(planned)!=set(completed):
        raise ValueError("partial or duplicate planned pool")


@contextmanager
def stage_lock(path,identity):
    path.mkdir(parents=True,exist_ok=True)
    with (path/".lock").open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (path/"receipt.json").exists():
            yield
            return
        journal=Path(tempfile.mkdtemp(prefix="stage-attempt-",dir=path))/"status.json"
        put(journal,dict(status="running",identity=identity))
        try:
            yield
        except BaseException as exc:
            put(journal,dict(status="failed",identity=identity,reason=str(exc)))
            raise
        put(journal,dict(status="complete",identity=identity,receipt=sha(path/"receipt.json")))


def attempt(parent,key,work):
    parent.mkdir(parents=True,exist_ok=True)
    prior=parent/"receipt.json"
    if prior.exists():
        r=validate(parent)
        if r["key"]!=key:
            raise ValueError("retry input hash mismatch")
        return parent/r["attempt"]
    identity=parent/"identity.json"
    check_retry(key,get(identity) if identity.exists() else None)
    put(identity,key)
    out=Path(tempfile.mkdtemp(prefix="attempt-",dir=parent))
    state=out/"status.json"
    put(state,dict(status="running",key=key))
    try:
        work(out)
    except BaseException as exc:
        put(state,dict(status="failed",key=key,reason=str(exc)))
        raise
    put(state,dict(status="complete",key=key))
    files={str(p.relative_to(parent)):sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    put(prior,dict(status="complete",attempt=out.name,key=key,files=files))
    return out

