from pathlib import Path
import json
import math
import numpy as np
import pandas as pd
from scipy.stats import t

ROOT=Path(__file__).resolve().parents[1]
SPEC=json.loads((ROOT/'protocol.json').read_text())
OUT=ROOT/'output'
PRIMARY=SPEC['primary']
TARGETS={'wrong_pp':.035,'completion_pp':.05,'loss_vs_first':.006}

def ci(series):
    val=np.asarray(series,dtype=float)
    half=t.ppf(.975,len(val)-1)*val.std(ddof=1)/np.sqrt(len(val))
    return {'mean':val.mean(),'lo':val.mean()-half,'hi':val.mean()+half}

def arms(frame):
    return {name: rows.set_index('pool').sort_index() for name,rows in frame.groupby('arm')}

def contrasts(a):
    c,r,l,f=a['adaptive'],a['rule'],a['learned_2'],a['first_receipt']
    n=c.n
    return {'wrong_pp':100*(c.W-r.W)/n,'completion_pp':10*(10*c.U-r.U-9*l.U)/n,
            'loss_vs_first':(c.loss_cents-f.loss_cents)/(100*n),
            'loss_vs_rule':(c.loss_cents-r.loss_cents)/(100*n),
            'loss_vs_learned':(c.loss_cents-l.loss_cents)/(100*n),
            'loss_vs_low':(c.loss_cents-a['fixed_low'].loss_cents)/(100*n),
            'loss_vs_high':(c.loss_cents-a['fixed_high'].loss_cents)/(100*n),
            'gain_vs_first_per_1000':1000*(c.U-f.U)/n,
            'wrong_vs_first_per_1000':1000*(c.W-f.W)/n,
            'paid_vs_first_per_1000':1000*((c.B+c.A)-(f.B+f.A))/n,
            'fees_vs_first':(c.fees_cents-f.fees_cents)/(100*n),
            'ordinary_gain_per_1000':1000*(c.ordinary_U-f.ordinary_U)/c.ordinary_n,
            'ordinary_expired_per_1000':1000*(c.ordinary_expired-f.ordinary_expired)/c.ordinary_n,
            'ordinary_wait_per_req':(c.ordinary_wait-f.ordinary_wait)/c.ordinary_n,
            'ordinary_late_per_1000':1000*(c.ordinary_late-f.ordinary_late)/c.ordinary_n,
            'ordinary_wrong_per_1000':1000*(c.ordinary_W-f.ordinary_W)/c.ordinary_n}

def check_natural(data):
    assert not data.duplicated(['scenario','pool','arm']).any()
    for _,g in data.groupby('scenario'):
        a=arms(g); assert len(a)==6
        for name,c in a.items():
            r,l,f=a['rule'],a['learned_2'],a['first_receipt']
            for col in ['n','seed','feasible','ordinary_n']:
                assert (c[col]==f[col]).all()
            assert (c.fees_cents==32*c.B+48*c.A).all()
            assert (c.loss_cents==1800*c.W+600*(c.feasible-c.U)+c.fees_cents).all()
            assert (c.U+c.W<=c.n).all() and (c.U<=c.feasible).all()
            assert (c.W-r.W==c.wrong_new_rule-c.wrong_saved_rule).all()
            assert (c.U-l.U==c.use_gain_learned-c.use_loss_learned).all()
            assert (c.ordinary_U-f.ordinary_U==c.ordinary_use_gains-c.ordinary_use_losses).all()
            assert (c.ordinary_expired-f.ordinary_expired==c.ordinary_expired_new-c.ordinary_expired_saved).all()
            assert (c.published<=c.signed).all() and (c.signed<=c.audits).all()
            assert (c.paid_unack>=c.audits).all()
            assert (c.q_low+c.q_high+c.q_cold==c.unack).all()

def size_pilot(data):
    check_natural(data)
    planning=[]
    for env in PRIMARY:
        a=arms(data[data.scenario==env]);c=a['adaptive'];r=a['rule']
        discord=(c.wrong_new_rule+c.wrong_saved_rule).sum()/c.n.sum()
        delta=(c.W-r.W).sum()/c.n.sum()
        for endpoint,x in contrasts(a).items():
            if endpoint not in TARGETS:continue
            sd=x.std(ddof=1);effect=TARGETS[endpoint]
            planning.append({'scenario':env,'endpoint':endpoint,'pool_sd':sd,'planning_difference':effect,
                             'unbounded_pools':math.ceil(((1.96+.842)*sd/effect)**2),
                             'wrong_discordance':discord if endpoint=='wrong_pp' else None,
                             'wrong_design_effect':c.n.iloc[0]*(sd/100)**2/(discord-delta**2) if endpoint=='wrong_pp' else None})
    table=pd.DataFrame(planning);table.to_csv(OUT/'pilot_size.csv',index=False)
    needed=int(table.unbounded_pools.max())
    pools=min(SPEC['max_pools'],max(SPEC['min_pools'],needed))
    (OUT/'locked_size.json').write_text(json.dumps({'pools_per_scenario':pools,'unbounded_max':needed,
            'pilot_excluded':True,'bounded_above':needed>SPEC['max_pools'],'criteria':TARGETS},indent=2)+'\n')
    return pools

def summarize_natural(df):
    check_natural(df); contrasts_rows=[]; raw=[]; decisions=[]
    for env,part in df.groupby('scenario',sort=False):
        a=arms(part);d=contrasts(a)
        for name,values in d.items(): contrasts_rows.append({'scenario':env,'endpoint':name,**ci(values)})
        gate_w=ci(d['wrong_pp'])['hi']<=0;gate_u=ci(d['completion_pp'])['lo']>=0
        decisions.append({'scenario':env,'co_primary':env in PRIMARY,'wrong_pass':gate_w,'completion_pass':gate_u,
                          'joint_pass':gate_w and gate_u,'lower_loss_than_first':ci(d['loss_vs_first'])['hi']<0,
                          'lower_loss_than_fixed_low':ci(d['loss_vs_low'])['hi']<0})
        for name,c in a.items():
            sums=c.drop(columns=['seed']).select_dtypes('number').sum().to_dict()
            calls=sums['A']+sums['B'];n=sums['n']
            sums.update(scenario=env,arm=name,pools=len(c),calls=calls,mean_loss=sums['loss_cents']/(100*n),
                        mean_wait=sums['wait_sum']/calls,late_pct=100*sums['late_calls']/calls,
                        pool_p95_mean=c.wait_p95.mean(),U_pct=100*sums['U']/n,W_pct=100*sums['W']/n,
                        avg_paid=calls/n)
            sums.pop('wait_p95')
            raw.append(sums)
    pd.DataFrame(contrasts_rows).to_csv(OUT/'natural_contrasts.csv',index=False)
    pd.DataFrame(raw).to_csv(OUT/'natural_arm_totals.csv',index=False)
    pd.DataFrame(decisions).to_csv(OUT/'natural_decisions.csv',index=False)
