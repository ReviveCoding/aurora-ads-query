"""Fail-closed entry guard for planning and the explicit fixed-input test suite only."""
from contextlib import contextmanager
from contextvars import ContextVar
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
FIXED=ROOT/"tests/fixtures/f08"
REFERENCE=ROOT/"references/G4_Shared_Queue_Confirmation"
MODE=ContextVar("g4_preexperiment",default=None)
INSTALLED=False
BLOCKED={
    "native.py":{"generate","compile_native","arrival_schedule"}, "engine.py":{"finish"},
    "workflow.py":{"execute","run_world","run_matched","summarize"},
    "models.py":{"estimate","fit_logistic","fit_head","timing_fold","calibrate"},
    "branches.py":{"label_branches"}, "storage.py":{"attempt","stage_lock","provenance","put","lines","validate"},
    "campaign.py":{"make_world"}, "planning.py":{"fit"},
    "recording.py":{"simulate"}, "run.py":{"run_pool","pilot_summary","build"},
    "reproduce.py":{"main","run_setting"}, "trace_queue.py":{"main"},
}


def audit(event,args):
    mode=MODE.get()
    if mode is None:
        return
    if event in ("socket.connect","subprocess.Popen","os.system","os.posix_spawn"):
        raise RuntimeError("forbidden process/network in "+mode)
    if event=="open" and isinstance(args[0],(str,bytes,os.PathLike)):
        path=Path(os.fsdecode(args[0])).absolute()
        writing=isinstance(args[2],int) and args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC)
        if (path.is_relative_to(ROOT/"load-routing/results") or
                path.is_relative_to(REFERENCE/"output") and path!=REFERENCE/"output/action_table.txt"):
            raise RuntimeError("forbidden experimental evidence in "+mode)
        if (mode=="plan" and writing or path.is_relative_to(ROOT/"runs") or path.is_relative_to(ROOT/"evidence") or
                path.is_relative_to(FIXED) and (mode=="plan" or writing)):
            raise RuntimeError("forbidden result access in "+mode)
    if mode=="plan" and event in ("os.mkdir","os.remove","os.rename","os.rmdir","os.link","os.symlink"):
        raise RuntimeError("forbidden file mutation in plan")


@contextmanager
def guard(mode):
    global INSTALLED
    if mode not in ("plan","test"):
        raise ValueError(mode)
    if not INSTALLED:
        sys.addaudithook(audit)
        INSTALLED=True
    token=MODE.set(mode)
    previous=sys.getprofile()
    def check(frame,event,arg):
        if event=="call":
            file=frame.f_code.co_filename
            name=frame.f_code.co_name
            if ("/experiments/" in file or file.endswith(("/campaign.py","/planning.py","/recording.py"))) and name in BLOCKED.get(file.rsplit("/",1)[-1],()):
                raise RuntimeError(f"forbidden {mode} call to {file}/{name}")
        if previous:
            previous(frame,event,arg)
    sys.setprofile(check)
    try:
        yield
    finally:
        sys.setprofile(previous)
        MODE.reset(token)

