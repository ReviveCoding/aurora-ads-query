import hashlib
from statistics import NormalDist
import numpy as np
import g4open_policy_profile as p

# Fix both fractions before generating the new, independently seeded requests.
policies = {'h80': 1/6, 'selective': 3/4}
def confirm_seed(part):
    label = 'g4-conditional-missingness-confirm-v1/' + part
    return int.from_bytes(hashlib.sha256(label.encode()).digest()[:4], 'big')
p.seed = confirm_seed
o, m, d, e = p.newcohort()
print('reference', e.reference[0].sum(), e.reference[1].sum(), 'learned', e.learned.sum(), flush=True)
for env, quota in policies.items():
    b = p.warning(o, d, env)
    sd = p.approval_effect(o, d, p.P2, env)
    original = e.evaluate(b, sd, 0, d, True)
    y = p.arm(o, m, d, e, b, sd, env, True, quota, True, True)
    paired = lambda x: np.round(100*np.asarray(p.bootstrap(x, 651739)), 7).tolist()
    print('primary', env, quota, 'base', int(original[0].sum()), int(original[1].sum()), p.perf(e, y, original, seed=651744, strict=True), flush=True)
    unknown = b['unknown']
    print('conditional', env, int(unknown.sum()), int((unknown & (o['budget_ok']==0)).sum()), 'applied quota', int((unknown & (d.paid_fraction < quota)).sum()), 'race', int(m['raceCan'].sum()),'extended reads',int(y[3].sum()), flush=True)
    print('reference margins simultaneous conservative', env, flush=True)
    for field,v in [('wrong',100*(y[1]-e.reference[1]).astype(float)),('useful',10*(10*y[0]-9*e.learned-e.reference[0]).astype(float))]:
        dmean=v.mean(); h=NormalDist().inv_cdf(.9875)*v.std(ddof=1)/len(v)**.5
        print(field, np.round([dmean,dmean-h,dmean+h],6).tolist(),flush=True)
    # Non-primary robustness scenarios: co-failure after the ordinary lookup, then
    # total loss of paid positives in the missing-monitor verification branch.
    shared = p.arm(o, m, d, e, b, sd, env, True, quota, True, True, True)
    u = y[0].copy()
    u[unknown & (d.paid_fraction < quota) & (o['verified_ok']==1)] = 0
    print('terminal shared', env, p.perf(e, shared, original), flush=True)
    print('paid shared', env, p.perf(e,(u,*y[1:]),original), flush=True)
