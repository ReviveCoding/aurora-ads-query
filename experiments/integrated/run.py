"""G4 integrated experiment CLI. The default operation must be explicitly selected."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from experiments.integrated.design import STAGES, plan


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parts=parser.add_subparsers(dest="command",required=True)
    parts.add_parser("preflight",help="Verify the active runtime and source provenance without creating outputs")
    planning=parts.add_parser("plan",help="Arithmetic only, with no result paths accessed")
    planning.add_argument("stage",choices=["all",*STAGES])
    compile_cmd=parts.add_parser("compile",help="Build native adapters in a temporary directory")
    launch=parts.add_parser("run",help="Execute the specified registered stage")
    launch.add_argument("stage",choices=STAGES)
    launch.add_argument("--root",type=Path,required=True)
    launch.add_argument("--f08",type=Path)
    audit=parts.add_parser("aggregate",help="Verify and recompute one persisted pool and arm")
    audit.add_argument("attempt",type=Path)
    audit.add_argument("arm")
    audit.add_argument("--reference",help="Paired arm in the same completed pool")
    ops=parts.add_parser("operations",help="Reconcile supplied operational exports as of a cutoff")
    ops.add_argument("--input",type=Path,required=True)
    ops.add_argument("--out",type=Path,required=True)
    ops.add_argument("--as-of",required=True)
    for k in ("budget","approval"):
        ops.add_argument("--"+k+"-origin",action="append",required=True)
    args=parser.parse_args(argv)
    if args.command=="run":
        from experiments.integrated.runtime import check
        check()
    if args.command=="plan":
        from experiments.integrated.isolation import guard
        with guard("plan"):
            result=[plan(k) for k in STAGES] if args.stage=="all" else plan(args.stage)
    elif args.command=="preflight":
        from experiments.integrated.storage import provenance
        result=provenance()
    elif args.command=="compile":
        import tempfile
        import subprocess
        from experiments import trace_queue
        from experiments.integrated.native import compile_native
        with tempfile.TemporaryDirectory() as tmp:
            result=dict(compiled=[p.name for p in compile_native(Path(tmp))])
            for name in ("natural","matched"):
                dest=Path(tmp)/("observer-"+name)
                dest.mkdir()
                src=trace_queue.instrument(name,dest)
                subprocess.run(["g++","-std=c++17","-fsyntax-only","-I",str(trace_queue.REFERENCE/"src"),
                                "-I",str(ROOT/"experiments"),str(src)],check=True)
                result["compiled"].append("observer-"+name)
    elif args.command=="operations":
        from experiments.integrated.operations import reconcile
        from scripts.join_ledger import validate_destination, PROTECTED
        validate_destination(args.out,protected=(*PROTECTED,"runs/queue-cancel"))
        result=reconcile(args.input,args.as_of,{"budget":set(args.budget_origin),"approval":set(args.approval_origin)})
        with args.out.open("x") as f:
            json.dump(result,f)
        result=result["counts"]
    elif args.command=="aggregate":
        from experiments.integrated.validation import aggregate
        result=aggregate(args.attempt,args.arm,args.reference)
    else:
        import os
        for name in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
            os.environ[name]="1"
        from experiments.integrated.workflow import execute
        result=execute(args.stage,args.root,args.f08)
    print(json.dumps(result,sort_keys=True,allow_nan=False))


if __name__=="__main__":
    main()

