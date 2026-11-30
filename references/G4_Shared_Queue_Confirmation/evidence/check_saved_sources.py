"""Read-only aggregate SQLite and saved-trace checks. Supply the AURORA runtime directory."""
import argparse
import collections
import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument('runtime', type=Path)
runtime=parser.parse_args().runtime

dbs=sorted((runtime/'state'/'agent_cases').rglob('*host_authorization_revocation*.sqlite'))
def snapshot_read(db):
 context=tempfile.TemporaryDirectory(); parent=Path(context.name); target=parent/db.name
 paths=[db,Path(str(db)+'-wal')]; sig=lambda p:(p.stat().st_size,p.stat().st_mtime_ns) if p.exists() else None
 before=[sig(p) for p in paths]
 for p in paths:
  if p.is_file():shutil.copyfile(p,parent/p.name)
 assert before==[sig(p) for p in paths]
 return context,sqlite3.connect(str(target))
def examine():
 print('revocation databases',len(dbs))
 if dbs:
  ctx,db=snapshot_read(dbs[0])
  tbl=[r[0] for r in db.execute("select name from sqlite_master where type='table'")]
  for t in tbl:
   cols=[r[1] for r in db.execute('pragma table_info("'+t+'")')]
   print('table',t,cols,'rows',db.execute('select count(*) from "'+t+'"').fetchone()[0])
   if t in ('events','audit_events','audit_log'):
    for col in ('event_type','kind','event_kind','type'):
     if col in cols:print('event types',list(db.execute('select "'+col+'",count(*) from "'+t+'" group by "'+col+'"')))
  db.close();ctx.cleanup()
 for f in sorted((runtime/'runs').glob('e10_executable_agent_corpus_*/teacher_traces.json')):
  a=json.loads(f.read_bytes());dom=Counter(v for k,v in walk_local(a) if k=='evidence_domain' and isinstance(v,str));print('teacher',len(a),hashlib.sha256(f.read_bytes()).hexdigest(),dict(dom))
def walk_local(j):
 if isinstance(j,dict):
  for k,v in j.items():
   yield k,v
   yield from walk_local(v)
 elif isinstance(j,list):
  for e in j:yield from walk_local(e)
examine()
def audit_revocations():
 totals=Counter(); event_names=Counter(); fieldnames=Counter();distinct_schemas=Counter();with_obs=0;with_approval=0;documents=[]
 for dbpath in dbs:
  ctx,db=snapshot_read(dbpath)
  try:
   names={r[0] for r in db.execute("select name from sqlite_master where type='table'")}
   distinct_schemas[tuple(sorted(names))]+=1
   for tab in sorted(names&{'campaign','prepared','approval','committed','audit','public_observation'}):
    count=db.execute('select count(*) from "'+tab+'"').fetchone()[0];totals[tab]+=count
    if tab=='approval':with_approval+=int(count>0)
    if tab=='public_observation':with_obs+=int(count>0)
   if 'audit' in names:
    for row in db.execute('select event from audit'):
     try:ev=json.loads(row[0])
     except (ValueError,TypeError):continue
     if isinstance(ev,dict):
      fieldnames.update(ev.keys());tk=next((k for k in ('kind','type','event','event_type','action') if k in ev and isinstance(ev[k],str)),None)
      if tk:event_names[ev[tk]]+=1
   if 'public_observation' in names:
    for row in db.execute('select payload from public_observation'):
     try:j=json.loads(row[0])
     except (ValueError,TypeError):continue
     if isinstance(j,dict): documents.append(sorted(j.keys()))
  finally:db.close();ctx.cleanup()
 print('REVOCATION_AUDIT',json.dumps({'databases':len(dbs),'table_totals':totals,'with_approval':with_approval,'with_observations':with_obs,'schema_variants':len(distinct_schemas),'audit_event_kinds':event_names,'audit_field_counts':fieldnames,'public_observation_schema_counts':dict(Counter('|'.join(x) for x in documents))}))
audit_revocations()
def audit_state_inventory():
 files=sorted((runtime/'state').rglob('*.sqlite'))
 total=Counter();schemes=Counter();events=Counter();with_rows=Counter();pfields=Counter(); denial_events=0;warnings=0;failures=0;ex_approval=Counter()
 for fn in files:
  ctx=None;db=None
  try:
   wal=Path(str(fn)+'-wal')
   if wal.exists() and wal.stat().st_size>0:ctx,db=snapshot_read(fn)
   else:db=sqlite3.connect(fn.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
   names={r[0] for r in db.execute("select name from sqlite_master where type='table'")}
   schemes[tuple(sorted(names))]+=1
   if 'campaign' not in names:continue
   total['campaign_dbs']+=1
   for table in ['approval','public_observation','audit','prepared','committed']:
    if table not in names:continue
    n=db.execute('select count(*) from "'+table+'"').fetchone()[0];total[table]+=n;with_rows[table]+=int(n>0)
   if 'audit' in names:
    for (s,) in db.execute('select event from audit'):
     try: ev=json.loads(s); key=ev.get('event','') if isinstance(ev,dict) else ''
     except (TypeError,ValueError):continue
     events[key]+=1
     if re.search('deny|denied|revo|reject',key,re.I):denial_events+=1;ex_approval.update(ev.keys())
     if re.search('warning|alert',key,re.I):warnings+=1
   if 'public_observation' in names:
    for (v,) in db.execute('select payload from public_observation'):
     try:rec=json.loads(v)
     except (ValueError,TypeError):continue
     if isinstance(rec,dict):pfields.update(rec.keys())
  except (OSError,sqlite3.Error,AssertionError):failures+=1
  finally:
   if db:db.close()
   if ctx:ctx.cleanup()
 print('ALL_STATE',json.dumps({'sqlite_files':len(files),'failed_reads':failures,'schema_variants':len(schemes),'counts':total,'databases_with_rows':with_rows,'audit_events':events,'denial_like_events':denial_events,'warning_like_events':warnings,'public_payload_fields':pfields,'denial_event_fields':ex_approval}))
audit_state_inventory()
def compare_saved_snapshots():
 counts=Counter()
 for fn in (runtime/'state').rglob('*.sqlite'):
  ctx=None;db=None
  try:
   wal=Path(str(fn)+'-wal')
   if wal.exists() and wal.stat().st_size>0:ctx,db=snapshot_read(fn)
   else:db=sqlite3.connect(fn.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
   rows=db.execute('select p.version,p.available_at,p.expires_at,p.payload,c.version,c.budget,c.spent,c.reserved from public_observation p left join campaign c on c.tenant=p.tenant and c.id=p.campaign')
   for ver,available,expires,payload,cver,budget,spent,reserved in rows:
    counts['published_observations']+=1
    counts['availability_before_expiry']+=int(available is not None and expires is not None and available<expires)
    counts['matching_tenant_campaign']+=int(cver is not None)
    if ver==cver:
     counts['matching_final_version']+=1
     record=json.loads(payload);counts['same_number_as_final_remaining']+=int(record.get('available_budget_units')==budget-spent-reserved)
  finally:
   if db:db.close()
   if ctx:ctx.cleanup()
 print('SNAPSHOT_COMPARISON',json.dumps(counts))
compare_saved_snapshots()

