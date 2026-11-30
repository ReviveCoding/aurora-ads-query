from analysis import OUT, arms, ci, pd

def summarize(df):
    assert not df.duplicated(['scenario','pool','arm']).any()
    all_stats=[]; comparisons=[]; decisions=[]
    for env,group in df.groupby('scenario',sort=False):
        a=arms(group);assert set(a)=={'uniform','memory48','signed_guard'}
        base=a['uniform']
        for name,c in a.items():
            assert all((c[k]==base[k]).all() for k in ['pairs','background','feasible_target','feasible_bg','B','A','fees_cents','seed'])
            assert (c.B+c.A==c.pairs+c.background).all()
            assert (c.fees_cents==32*c.B+48*c.A).all()
            assert (c.loss_cents==1800*c.W_target+600*(c.feasible_target+c.feasible_bg-c.U_target-c.U_bg)+c.fees_cents).all()
            assert (c.U_bg-base.U_bg==c.bg_gains-c.bg_losses).all()
            if name=='signed_guard' and env=='lag32':
                assert (c.focused==0).all() and (c.loss_cents==base.loss_cents).all()
            s=c.drop(columns=['seed','wait_p95']).select_dtypes('number').sum().to_dict()
            s.update(scenario=env,arm=name,pools=len(c),pool_p95_mean=c.wait_p95.mean())
            all_stats.append(s)
            for ref in (['uniform','memory48'] if name=='signed_guard' else ['uniform'] if name=='memory48' else []):
                r=a[ref];p=c.pairs
                metrics={'target_useful_1000':1000*(c.U_target-r.U_target)/p,
                         'target_wrong_1000':1000*(c.W_target-r.W_target)/p,
                         'system_saved_1000':10*(r.loss_cents-c.loss_cents)/p,
                         'target_saved_1000':1000*(18*(r.W_target-c.W_target)+6*(c.U_target-r.U_target))/p,
                         'background_gain_1000_bg':1000*(c.U_bg-r.U_bg)/c.background,
                         'background_late_1000_bg':1000*(c.late_bg-r.late_bg)/c.background,
                         'background_wait_per_bg':(c.wait_bg-r.wait_bg)/c.background,
                         'fees_diff':c.fees_cents-r.fees_cents}
                for k,v in metrics.items():comparisons.append(dict(scenario=env,arm=name,ref=ref,endpoint=k,**ci(v)))
                if ref=='uniform' and name=='signed_guard':
                    decisions.append({'scenario':env,'stationary_primary':env.startswith('stationary_'),
                                      'wrong_reduced':ci(metrics['target_wrong_1000'])['hi']<0,
                                      'all_loss_reduced':ci(metrics['system_saved_1000'])['lo']>0})
    pd.DataFrame(all_stats).to_csv(OUT/'matched_arm_totals.csv',index=False)
    pd.DataFrame(comparisons).to_csv(OUT/'matched_contrasts.csv',index=False)
    pd.DataFrame(decisions).to_csv(OUT/'matched_decisions.csv',index=False)
