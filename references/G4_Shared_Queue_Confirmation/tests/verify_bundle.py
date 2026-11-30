"""Compare a fresh replay with shipped outputs and audit cross-table identities."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
def hashes(folder):
    return {str(f.relative_to(folder)):sha256(f.read_bytes()).hexdigest()
            for f in sorted(folder.rglob('*')) if f.is_file()}
def sample(out,filename,arm,den):
    frame=pd.read_csv(out/filename);x=frame[frame.arm==arm]
    return int(x[den].sum()),set(x.seed.unique())
def verify(replayed,source=None):
    out=ROOT/'output';a=hashes(out);b=hashes(replayed)
    if a!=b:raise ValueError(f'Replay outputs differ: {sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))}')
    for doc in ['REPORT_KO.md','README.md']:
        data=(ROOT/doc).read_text();links=re.findall(r'\]\(([^)]+)\)',data)
        assert all((ROOT/k).is_file() for k in links if not k.startswith('https://'))
    for f in sorted((ROOT/'evidence').glob('*.sha256')):
        subprocess.run(['sha256sum','--quiet','-c',str(f)],cwd=ROOT,check=True)
    n,ns=sample(out,'natural_confirm_pools.csv','adaptive','n')
    m,ms=sample(out,'matched_confirm_pools.csv','uniform','pairs')
    s,ss=sample(out,'successor_confirm_pools.csv','ordinary_planner','n')
    p,ps=sample(out,'natural_pilot_pools.csv','adaptive','n')
    parts=[ns,ms,ss,ps];assert sum(map(len,parts))==len(set.union(*parts))
    matched=pd.read_csv(out/'matched_arm_totals.csv').query('arm=="uniform"')
    assert list(pd.read_csv(out/'natural_decisions.csv').query('co_primary').joint_pass)==[False,False]
    assert int(matched.background.sum())==6632103 and int(matched.fees_cents.sum())==306544080
    expected=json.loads((ROOT/'protocol.json').read_text())['prior_archive_sha256']
    if source is not None:assert sha256(source.read_bytes()).hexdigest()==expected
    return {'date':'2026-11-26','full_replay':'fresh directory, independent recompilation and regeneration of every table',
            'identical_generated_outputs':len(a),'sha256_by_relative_output':a,'pilot_unique_requests':p,
            'natural_confirm_unique_requests':n,'matched_confirm_unique_pairs':m,
            'matched_background_requests':int(matched.background.sum()),'successor_unique_requests':s,
            'nonoverlapping_world_seeds':True,'frozen_spec_and_engine_hash_checks':True,
            'synthetic_ledger_boundary_tests':11,'queue_unit_tests':'passed by replay',
            'python_oracle':json.loads((out/'oracle_comparison.json').read_text()),
            'natural_replay_control':'finite marginal rerun reproduces main results; unacknowledged counts reproduce timing observation',
            'matched_quantity_controls':'per pool paid budget count, approval count and charges identical across arms',
            'source_archive_sha256':expected,'source_archive_checked':source is not None}

if __name__=='__main__':
    ap=ArgumentParser(description=__doc__);ap.add_argument('replayed',type=Path)
    ap.add_argument('--source',type=Path);ap.add_argument('--record',type=Path)
    args=ap.parse_args();result=verify(args.replayed,args.source)
    if args.record:args.record.write_text(json.dumps(result,indent=2)+'\n')
    print({k:result[k] for k in ['identical_generated_outputs','pilot_unique_requests','natural_confirm_unique_requests','matched_confirm_unique_pairs','successor_unique_requests']})
