"""Rebuild all numerical results from frozen inputs, in a directory selected by the caller."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import warnings
import pandas as pd

ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
import analysis
import diagnostic_analysis
import matched_analysis
import successor_analysis
import opportunity_trace
from make_table import make_table
from test_oracle import verify

def run_replay(out,jobs):
    out.mkdir(parents=True,exist_ok=True)
    for module in [analysis,matched_analysis,diagnostic_analysis,successor_analysis]:module.OUT=out
    spec=analysis.SPEC
    make_table(out/'action_table.txt')
    with TemporaryDirectory() as where:
        work=Path(where)
        for name,source in [('natural','src/natural.cpp'),('matched','src/matched.cpp'),('diagnostic','src/diagnose.cpp'),
                            ('successor','src/successor.cpp'),('oracle','tests/oracle_driver.cpp'),
                            ('queue_checks','tests/queue_checks.cpp')]:
            subprocess.run(['g++','-std=c++17','-O3','-Wall','-Wextra',str(ROOT/source),'-o',str(work/name)],check=True)

        def collect(name,command,input_list):
            def one(p):
                path=work/(name+'_'+'_'.join(map(str,p))+'.csv')
                with path.open('w') as sink:
                    subprocess.run(command(*p),stdout=sink,check=True)
                return pd.read_csv(path)
            with ThreadPoolExecutor(jobs) as t:
                frames=list(t.map(one,input_list))
            return pd.concat(frames,ignore_index=True)

        table=str(out/'action_table.txt');n=spec['natural_n_per_pool']
        def natural_program(program,i,pools,seed,unlimited=0):
            return [str(work/program),table,str(i),str(pools),str(n),str(seed),str(unlimited)]
        pilot=collect('pilot',lambda i:natural_program('natural',i,spec['pilot_pools'],spec['seeds']['natural_pilot']),[(0,),(1,)])
        pilot.to_csv(out/'natural_pilot_pools.csv',index=False)
        pools=analysis.size_pilot(pilot)
        natural=collect('natural',lambda i:natural_program('natural',i,pools,spec['seeds']['natural_confirm']),
                        [(i,) for i in range(len(spec['scenarios']))])
        natural.to_csv(out/'natural_confirm_pools.csv',index=False);analysis.summarize_natural(natural)
        matched=collect('matched',lambda i:[str(work/'matched'),str(i),str(spec['matched']['pools']),
                    str(spec['matched']['slots']),str(spec['seeds']['matched_confirm'])],[(i,) for i in range(11)])
        matched.to_csv(out/'matched_confirm_pools.csv',index=False);matched_analysis.summarize(matched)
        diag=collect('diag',lambda i,k:natural_program('diagnostic',i,pools,spec['seeds']['natural_confirm'],k),
                     [(i,k) for i in (0,1,4) for k in (0,1)])
        diag.to_csv(out/'diagnostic_pools.csv',index=False);diagnostic_analysis.summarize(diag,natural)
        extra=json.loads((ROOT/'evidence/successor_protocol.json').read_text())
        succ=collect('succ',lambda i:[str(work/'successor'),table,str(i),str(extra['pools']),str(extra['size']),
                                     str(extra['seed_base'])],[(i,) for i in extra['scenarios']])
        succ.to_csv(out/'successor_confirm_pools.csv',index=False);successor_analysis.summarize(succ)
        instrumented=opportunity_trace.build(work)
        def observed(i):
            path=work/f'overlap_{i}.csv'
            opportunity_trace.run(instrumented,table,i,pools,n,spec['seeds']['natural_confirm'],path)
            return pd.read_csv(path)
        with ThreadPoolExecutor(jobs) as t: overlap=pd.concat(t.map(observed,[0,1,4]),ignore_index=True)
        check_overlap(overlap,natural);overlap.to_csv(out/'same_minute_eligibility.csv',index=False)
        audit=verify(work/'oracle',table=table)
        (out/'oracle_comparison.json').write_text(json.dumps(audit,indent=2)+'\n')
        subprocess.run([str(work/'queue_checks')],check=True)
    subprocess.run([sys.executable,'-m','unittest','discover','-s',str(ROOT/'tests'),'-p','test_ledger.py'],check=True)
    subprocess.run([sys.executable,str(ROOT/'ledger/join.py'),'--input',str(ROOT/'ledger/empty_inputs'),
                    '--out',str(out/'operational'),'--as-of','2026-11-26T00:00:00-05:00',
                    '--budget-origin','independent_budget_ledger','--approval-origin','independent_approval_ledger'],check=True)

def check_overlap(overlap,natural):
    a=natural[natural.arm=='adaptive']
    check=overlap.merge(a[['scenario','pool','unack','n']],on=['scenario','pool'],validate='one_to_one',suffixes=('','_primary'))
    assert len(check)==len(overlap)
    assert (check.unack==check.unack_primary).all() and (check.n==check.n_primary).all()
    assert (check.unack==check.singleton_events+check.events_with_peer).all()
    assert (check.disjoint_pairs*2<=check.events_with_peer).all()

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',required=True,type=Path)
    ap.add_argument('--jobs',default=3,type=int)
    args=ap.parse_args()
    if args.out.resolve()==(ROOT/'output').resolve() or (args.out.exists() and any(args.out.iterdir())):
        ap.error('choose an empty or new output directory to preserve existing results')
    if args.jobs<1:ap.error('jobs must be positive')
    run_replay(args.out.resolve(),args.jobs)
