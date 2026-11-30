import pandas as pd
from analysis import OUT,ci

def summarize(df,confirmed):
    idx=['scenario','capacity','pool','arm']
    grouped=df.groupby(idx).sum(numeric_only=True).reset_index()
    # The finite rerun for every pool and arm must exactly match the primary record.
    actual=grouped[grouped.capacity=='shared8'].set_index(['scenario','pool','arm']).sort_index()
    original=confirmed.set_index(['scenario','pool','arm']).loc[actual.index]
    for col in ['n','U','W','B','A','feasible','expired']:
        pd.testing.assert_series_equal(actual[col],original[col],check_names=False)
    rows=[]
    for (env,capacity),c in grouped.groupby(['scenario','capacity']):
        a={m:g.set_index('pool') for m,g in c.groupby('arm')}
        ad=a['adaptive'];r=a['rule'];l=a['learned_2'];f=a['first_receipt']
        n=ad.n
        for name,x in {'wrong_pp':100*(ad.W-r.W)/n,'completion_pp':10*(10*ad.U-r.U-9*l.U)/n,
                       'saved_loss_vs_first':(18*(f.W-ad.W)+6*(ad.U-f.U)+.32*(f.B-ad.B)+.48*(f.A-ad.A))/n}.items():
            rows.append(dict(scenario=env,capacity=capacity,endpoint=name,**ci(x)))
    strata=[]
    for (env,capacity,layout,tier,busy),c in df.groupby(['scenario','capacity','layout','tier','busy']):
        a={m:g.set_index('pool') for m,g in c.groupby('arm')};ad=a['adaptive'];r=a['rule'];l=a['learned_2'];f=a['first_receipt']
        marg=ad.U-(.1*r.U+.9*l.U)
        for name,x in {'completion_margin_pp':100*marg/ad.n,'contribution_pp':100*marg/24000,
                       'wrong_vs_rule_pp':100*(ad.W-r.W)/ad.n,'use_vs_first_pp':100*(ad.U-f.U)/ad.n}.items():
            strata.append(dict(scenario=env,capacity=capacity,layout=layout,tier=tier,busy=busy,endpoint=name,**ci(x)))
        if capacity=='unlimited' and tier==0:
            for col in ['U','W','expired','wait','late','B','A']:
                assert (ad[col]==f[col]).all()
    pd.DataFrame(rows).to_csv(OUT/'capacity_ablation.csv',index=False)
    pd.DataFrame(strata).to_csv(OUT/'capacity_layout_strata.csv',index=False)
