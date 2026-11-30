"""Paired pool-level inference and historical design checks."""
import numpy as np
import pandas as pd
from scipy.stats import t


def interval(values):
    values = np.asarray(values, dtype=float)
    n = len(values)
    mean = values.mean()
    half = t.ppf(0.975, n - 1) * values.std(ddof=1) / np.sqrt(n)
    return dict(mean=mean, lo=mean-half, hi=mean+half, pools=n)


def by_arm(data):
    return {name: rows.set_index("pool").sort_index() for name, rows in data.groupby("arm")}


def margins(c, rule, learned):
    return {
        "error_pp": 100*(c.W - rule.W)/rule.n,
        "completion_margin_pp": 10*(10*c.U - rule.U - 9*learned.U)/rule.n,
    }


def add_metrics(rows, scenario, arm, values):
    for endpoint, sample in values.items():
        rows.append(dict(scenario=scenario, arm=arm, endpoint=endpoint, **interval(sample)))


def analyze(data, prior, spec, out):
    seed_rows = data[["scenario","pool","seed"]].drop_duplicates()
    if len(seed_rows) != spec["pools"]*len(spec["scenarios"]) or not seed_rows.seed.is_unique:
        raise ValueError("Unexpected fresh seed allocation")
    old = set.union(*(set(frame.seed) for frame in prior.values()))
    if set(seed_rows.seed) & old:
        raise ValueError("Previous queue study seed reused")
    if data.duplicated(["scenario","pool","arm"]).any():
        raise ValueError("Duplicate policy output")
    assert (data.fees_cents == 32*data.B + 48*data.A).all()
    assert (data.loss_cents == 1800*data.W + 600*(data.feasible-data.U) + data.fees_cents).all()
    assert ((data.U <= data.feasible) & ((data.U+data.W) <= data.n)).all()
    contrasts, phase_rows, routing, verdicts = [], [], [], []
    for scenario, rows in data.groupby("scenario", sort=False):
        arms = by_arm(rows)
        assert set(arms) == set(spec["arms"])
        r, l, a, f, gate = (arms[k] for k in ("rule","learned_2","adaptive","first_receipt","load_router"))
        for arm, c in arms.items():
            assert len(c) == spec["pools"] and (c.n == spec["requests_per_pool"]).all()
            for name in ("n","seed","feasible","low_n","router_learned_in_low","router_learned_in_high"):
                assert (c[name] == r[name]).all()
            e = margins(c, r, l)
            e.update({
                "use_vs_adaptive_pp": 100*(c.U-a.U)/c.n,
                "wrong_vs_adaptive_pp": 100*(c.W-a.W)/c.n,
                "loss_vs_adaptive": (c.loss_cents-a.loss_cents)/(100*c.n),
                "loss_vs_first_receipt": (c.loss_cents-f.loss_cents)/(100*c.n),
                "loss_vs_learned": (c.loss_cents-l.loss_cents)/(100*c.n),
                "loss_per_request": c.loss_cents/(100*c.n),
                "calls_per_request": (c.A+c.B)/c.n,
                "wait_per_call_pool_mean": c.wait_sum/(c.A+c.B),
            })
            add_metrics(contrasts, scenario, arm, e)
            if arm == "load_router":
                w, u = interval(e["error_pp"]), interval(e["completion_margin_pp"])
                verdicts.append(dict(scenario=scenario, primary=scenario in spec["primary"],
                                     wrong_pass=w["hi"]<=0, completion_pass=u["lo"]>=0,
                                     joint_pass=w["hi"]<=0 and u["lo"]>=0))
        low_n, high_n = int(gate.low_n.sum()), int((gate.n-gate.low_n).sum())
        low_r = int(gate.router_learned_in_low.sum())
        high_r = int(gate.router_learned_in_high.sum())
        assert 0 <= low_r <= low_n and 0 <= high_r <= high_n
        routing.append(dict(scenario=scenario, low_load_n=low_n, high_load_n=high_n,
                            learned_in_low=low_r, learned_in_high=high_r,
                            learned_share=(low_r+high_r)/(low_n+high_n)))
        if scenario.startswith("alternating_load"):
            for phase in ("low","high"):
                n = gate.low_n if phase=="low" else gate.n-gate.low_n
                assert (n > 0).all()
                def phase_count(frame, field):
                    low = frame["low_"+field]
                    return low if phase=="low" else frame[field]-low
                cw = phase_count(gate,"W") - phase_count(r,"W")
                cu = 10*phase_count(gate,"U")-phase_count(r,"U")-9*phase_count(l,"U")
                for endpoint, sample in {"error_pp":100*cw/n, "completion_margin_pp":10*cu/n}.items():
                    phase_rows.append(dict(scenario=scenario, phase=phase, endpoint=endpoint, **interval(sample)))
    pd.DataFrame(contrasts).to_csv(out / "contrasts.csv", index=False)
    pd.DataFrame(routing).to_csv(out / "routing.csv", index=False)
    pd.DataFrame(phase_rows).to_csv(out / "phase_diagnostics.csv", index=False)
    pd.DataFrame(verdicts).to_csv(out / "gates.csv", index=False)

    historical = []
    for scenario, rows in prior["natural_confirm_pools"].groupby("scenario", sort=False):
        arms = by_arm(rows)
        for arm, c in arms.items():
            add_metrics(historical, scenario, arm, margins(c, arms["rule"], arms["learned_2"]))
    original = pd.DataFrame(historical)
    original.to_csv(out / "historical_margins.csv", index=False)
    normal = original.query("scenario == 'normal_uniform' and endpoint == 'error_pp'").set_index("arm")["mean"]
    congested = original.query("scenario == 'congested_selective' and endpoint == 'completion_margin_pp'").set_index("arm")["mean"]
    best_w = normal.drop("learned_2").min()
    best_u = congested.drop("learned_2").max()
    bounds = [
        ("maximum learned share from normal wrong margin", -best_w/(normal["learned_2"]-best_w)),
        ("minimum learned share from congested completion margin", -best_u/(congested["learned_2"]-best_u)),
    ]
    pd.DataFrame(bounds, columns=["constraint","learned_pool_share"]).to_csv(out/"historical_mixture_bounds.csv", index=False)
