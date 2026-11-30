from analysis import OUT,pd,ci,arms

def summarize(df):
    report=[]
    for env,d in df.groupby('scenario',sort=False):
        a=arms(d);c=a['ordinary_planner'];n=c.n
        assert set(a)=={'ordinary_planner','adaptive','rule','first_receipt','learned_2'}
        for other in a.values():
            assert (other.n==n).all() and (other.feasible==c.feasible).all()
            assert (other.loss_cents==1800*other.W+600*(other.feasible-other.U)+32*other.B+48*other.A).all()
        assert c.ordinary_W.sum()==0
        metrics={'wrong_pp':100*(c.W-a['rule'].W)/n,
                 'completion_pp':10*(10*c.U-a['rule'].U-9*a['learned_2'].U)/n,
                 'full_use_vs_adaptive_pp':100*(c.U-a['adaptive'].U)/n,
                 'paid_vs_adaptive_per_1000':1000*((c.B+c.A)-(a['adaptive'].B+a['adaptive'].A))/n,
                 'ordinary_use_vs_adaptive_pp':100*(c.ordinary_U-a['adaptive'].ordinary_U)/c.ordinary_n,
                 'wait_vs_adaptive_per_request':(c.wait_sum-a['adaptive'].wait_sum)/n}
        for other in ['first_receipt','learned_2','adaptive']:
            metrics['loss_vs_'+other]=(c.loss_cents-a[other].loss_cents)/(100*n)
        for k,v in metrics.items():report.append(dict(scenario=env,endpoint=k,**ci(v)))
    pd.DataFrame(report).to_csv(OUT/'successor_contrasts.csv',index=False)
