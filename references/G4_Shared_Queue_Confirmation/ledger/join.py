"""Offline reconciliation. CSV timestamps are ISO-8601 with explicit UTC offset."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
import json
from pathlib import Path

SCOPE=('request_id','tenant','campaign','operation','version')
DECISIONS=(*SCOPE,'decided_at','busy','eligible','paid_budget_requested','decision_origin','capture_probability')
RECEIPTS=(*SCOPE,'kind','value','event_at','available_at','scope_verified','origin','record_id')
LEDGER=(*SCOPE,'kind','value','effective_from','effective_until','published_at','verification','origin','record_id')
JOINED=(*DECISIONS,'warning_status','paid_status','approval_warning_status','approval_paid_status',
        'budget_truth','budget_link','approval_truth','approval_link')
GROUP=('busy','eligible','warning_status','paid_budget_requested','paid_status')
SUMMARY=(*GROUP,'sample_rows','weighted_rows','linked_budget','linked_approval','budget_short_observed',
         'shortage_lower','shortage_upper','linked_only_shortage','linked_only_approval_denial')
KINDS=('budget_warning','budget_paid','approval_warning','approval_paid')

def utc(value):
    x=datetime.fromisoformat(value.replace('Z','+00:00'))
    if x.tzinfo is None: raise ValueError('timestamp requires a UTC offset')
    return x

def read(path,fields):
    with path.open(newline='',encoding='utf-8-sig') as f:
        rows=csv.DictReader(f)
        if not set(fields)<=set(rows.fieldnames or ()):raise ValueError(f'missing columns in {path}')
        return [dict((k,row[k]) for k in fields) for row in rows]

def write(path,fields,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        out=csv.DictWriter(f,fieldnames=fields);out.writeheader();out.writerows(rows)

def key(row):
    value=tuple(row[k] for k in SCOPE)
    if not all(value):raise ValueError('empty request/scope/version key')
    return value

def indexed(rows,valid_kinds):
    groups=defaultdict(list);unique={}
    for row in rows:
        if row['value'] not in ('0','1') or row['kind'] not in valid_kinds:
            raise ValueError('unexpected bit or evidence kind')
        if not row['record_id'] or not row['origin']:raise ValueError('missing provenance')
        identity=(row['origin'],row['record_id'])
        if identity in unique:
            if unique[identity]!=row:raise ValueError('conflicting duplicate evidence identity')
            continue
        unique[identity]=row;groups[(key(row),row['kind'])].append(row)
    return groups

def receipt_status(rows,at,cutoff):
    eligible=[];late=invalid=0
    for r in rows:
        actual,available=utc(r['event_at']),utc(r['available_at'])
        if actual>available:raise ValueError('event after publication')
        if available>cutoff:continue
        if r['scope_verified']!='1':invalid+=1
        elif available>at:late+=1
        else:eligible.append(r['value'])
    values=set(eligible)
    if len(values)>1:return 'conflicting'
    if values:return 'clear' if '1' in values else 'negative'
    if late:return 'late_only'
    if invalid:return 'unverified_only'
    return 'no_receipt'

def truth(rows,at,cutoff,origins,excluded):
    candidates=[]
    for r in rows:
        start=utc(r['effective_from']);end=utc(r['effective_until']) if r['effective_until'] else None
        if end and start>=end:raise ValueError('empty ledger validity interval')
        if (r['origin'] in origins and r['origin'] not in excluded and r['verification']=='verified'
                and utc(r['published_at'])<=cutoff and start<=at and (end is None or at<end)):
            candidates.append(r)
    if not candidates:return '', 'unlinked'
    values={r['value'] for r in candidates}
    if len(values)!=1:return '', 'conflicting'
    return values.pop(), 'linked'

def aggregate(rows):
    known=[r for r in rows if r['budget_truth']!='']
    approval=[r for r in rows if r['approval_truth']!='']
    def wt(sub):return sum(1/float(r['capture_probability']) for r in sub)
    all_w,known_w,a_w=map(wt,(rows,known,approval))
    neg=wt([r for r in known if r['budget_truth']=='0']); denied=wt([r for r in approval if r['approval_truth']=='0'])
    return dict(sample_rows=len(rows),weighted_rows=all_w,linked_budget=len(known),linked_approval=len(approval),
                budget_short_observed=sum(r['budget_truth']=='0' for r in known),
                shortage_lower=neg/all_w if all_w else '',shortage_upper=(neg+all_w-known_w)/all_w if all_w else '',
                linked_only_shortage=neg/known_w if known_w else '',linked_only_approval_denial=denied/a_w if a_w else '')

def reconcile(decisions,receipts,ledger,*,cutoff,allowed):
    rec=indexed(receipts,KINDS);labels=indexed(ledger,('budget','approval'))
    if not allowed['budget'] or not allowed['approval']:raise ValueError('declare independent authority for each ledger')
    # An origin cannot both supply decision-channel evidence and serve as an independent label.
    channels={r['origin'] for r in receipts}|{d['decision_origin'] for d in decisions}
    seen=set(); joined=[];groups=defaultdict(list)
    for d in decisions:
        k=key(d)
        if k in seen:raise ValueError('duplicate decision key; distinguish repeated decisions in request_id')
        seen.add(k);at=utc(d['decided_at'])
        if at>cutoff:raise ValueError('analysis cutoff before decision')
        if not d['decision_origin'] or any(d[c] not in ('0','1') for c in ('busy','eligible','paid_budget_requested')):
            raise ValueError('invalid decision fields')
        if not (0<float(d['capture_probability'])<=1):raise ValueError('unsupported decision capture probability')
        row=d.copy()
        for col,kind in zip(JOINED[len(DECISIONS):len(DECISIONS)+4],KINDS):
            row[col]=receipt_status(rec.get((k,kind),[]),at,cutoff)
        for kind in ('budget','approval'):
            row[kind+'_truth'],row[kind+'_link']=truth(labels.get((k,kind),[]),at,cutoff,allowed[kind],channels)
        joined.append(row);groups[tuple(row[f] for f in GROUP)].append(row)
    summary=[dict(zip(GROUP,['ALL']*len(GROUP)),**aggregate(joined))]
    summary += [dict(zip(GROUP,k),**aggregate(v)) for k,v in sorted(groups.items())]
    counts={'decisions':len(joined),'raw_receipts':len(receipts),'raw_ledger_rows':len(ledger),
            'full_truth_pairs':sum(row['budget_link']==row['approval_link']=='linked' for row in joined),
            'unmatched_receipt_scopes':sum(k[0] not in seen for k in rec),
            'unmatched_ledger_scopes':sum(k[0] not in seen for k in labels),
            'warning_status_counts':dict(Counter(r['warning_status'] for r in joined)),
            'denominator_note':'No decisions means undefined prevalence and coverage. Unknown authoritative values stay unknown.'}
    return joined,summary,counts

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--as-of',required=True);parser.add_argument('--budget-origin',action='append',required=True)
    parser.add_argument('--approval-origin',action='append',required=True)
    a=parser.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    tables=[read(a.input/(filename+'.csv'),cols) for filename,cols in
            [('decisions',DECISIONS),('receipts',RECEIPTS),('independent_ledger',LEDGER)]]
    joined,groups,counts=reconcile(*tables,cutoff=utc(a.as_of),allowed={'budget':a.budget_origin,'approval':a.approval_origin})
    write(a.out/'linked_decisions.csv',JOINED,joined);write(a.out/'by_stratum.csv',SUMMARY,groups)
    (a.out/'counts.json').write_text(json.dumps(counts,indent=2)+'\n')

if __name__=='__main__':main()
