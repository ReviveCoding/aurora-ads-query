"""Read a completed F08 pilot and reconcile its published ledgers. No simulation is launched."""
import argparse
import csv
import heapq
import json
from collections import Counter, defaultdict, deque
from math import sqrt
from pathlib import Path
from statistics import mean, stdev

from scipy.stats import t as student_t

from experiments.cancel_queue.run import SPEC
from experiments.integrated.workflow import f08_result


def require(test, message):
    if not test:
        raise ValueError(message)


def rows(path, text_fields):
    with path.open(newline="") as stream:
        return [{k: v if k in text_fields else int(v) for k, v in row.items()}
                for row in csv.DictReader(stream)]


def group(items, key):
    result = defaultdict(list)
    for row in items:
        result[row[key]].append(row)
    return result


def verify_fifo(arm, decisions, jobs):
    """Assign recorded jobs to free workers in FIFO order at each public minute."""
    jobs_by_request = group(jobs, "id")
    by_issue = {(j["id"], j["issued"], j["kind"]): j for j in jobs}
    require(len(by_issue) == len(jobs), "duplicate physical issue")
    at_time = group(decisions, "t")
    pending = set()
    queue = deque()
    free_at = [0] * 8
    issued = 0
    canceled = set()

    def dispatch(now):
        while queue and free_at[0] <= now:
            j = queue.popleft()
            if j["job_id"] not in pending:
                continue
            pending.remove(j["job_id"])
            require(j["start"] == now and j["finish"] > now and j["canceled"] == -1
                    and j["service_success"] in (0, 1) and not j["reason"], "FIFO start or finish mismatch")
            heapq.heapreplace(free_at, j["finish"])

    last = max([*at_time, *(j["finish"] for j in jobs)])
    for now in range(last + 1):
        dispatch(now)
        for d in sorted(at_time[now], key=lambda row: row["id"]):
            for j in jobs_by_request[d["id"]]:
                jid = j["job_id"]
                if arm == "off" or jid not in pending or j["audit"]:
                    continue
                done = d["action"] in (0, 1)
                known = d[("budget", "approval")[j["kind"]]] >= 0
                if done or known:
                    require(j["canceled"] == now > j["issued"] and j["start"] == j["finish"] == -1
                            and j["service_success"] == -1 and j["reason"] == ("terminal" if done else "resolved"),
                            f"illegal or missing cancellation of job {jid} at {now}")
                    pending.remove(jid)
                    canceled.add(jid)
            if d["action"] in (3, 4):
                j = by_issue[d["id"], now, d["action"] - 3]
                require(j["job_id"] == issued and j["audit"] == d["audit_assigned"]
                        and d["open"] and 0 <= d["age"] <= 2
                        and j["fee_cents"] == (32, 48)[j["kind"]], "issue order, protection or charge mismatch")
                issued += 1
                pending.add(j["job_id"])
                queue.append(j)
                dispatch(now)
    require(issued == len(jobs) and not pending and canceled == {j["job_id"] for j in jobs if j["canceled"] >= 0},
            "orphan, missing or unmatched cancellation")


def verify_arm(arm, requests, decisions, jobs, n):
    paths = group(decisions, "id")
    calls = group(jobs, "id")
    ids = set(range(n))
    require(len(requests) == n and {r["id"] for r in requests} == set(paths) == ids
            and set(calls) <= ids, "original request IDs are not complete")
    verify_fifo(arm, decisions, jobs)
    totals = {phase: Counter() for phase in ("all", "first16", "later")}
    for r in requests:
        rid = r["id"]
        path = paths[rid]
        clock = r["arrival"] - 1
        for step, d in enumerate(path):
            require(d["step"] == step and clock < d["t"] and 0 <= d["age"] == d["t"] - r["arrival"] <= 4
                    and (d["action"] in (0, 1)) == (step == len(path) - 1), f"invalid decision sequence {rid}")
            clock = d["t"]
        last = path[-1]
        executed = last["action"] == 0
        f = r["feasible"]
        u, w = int(executed and f), int(executed and not f)
        require(f in (0, 1) and path[0]["age"] == 0 and (not executed or last["open"])
                and (last["action"], clock, 1-last["open"], u, w) ==
                (r["action"], r["terminal"], r["closed"], r["U"], r["W"])
                and r["expired_feasible"] == f * r["closed"], f"terminal outcome mismatch {rid}")
        batch = calls[rid]
        kinds = Counter(j["kind"] for j in batch)
        require((kinds[0], kinds[1]) == (r["B"], r["A"]) and max(kinds.values(), default=0) <= 1,
                f"duplicate or inconsistent lookup {rid}")
        fee = sum(j["fee_cents"] for j in batch)
        starts = [j for j in batch if j["start"] >= 0]
        wait = sum(max(j["start"], j["canceled"]) - j["issued"] for j in batch)
        require(wait == r["wait"], f"request wait mismatch {rid}")
        counts = dict(n=1, useful=u, wrong=w, deferred=int(not executed), feasible=f,
                      closed_at_terminal=r["closed"], expired_feasible=r["expired_feasible"],
                      budget=kinds[0], approval=kinds[1], submitted=len(batch), started=len(starts),
                      finished=len(starts), canceled=len(batch)-len(starts), wait=wait, late=r["late"],
                      worker_minutes=sum(j["finish"]-j["start"] for j in starts), fees_cents=fee,
                      loss_cents=1800*w+600*(f-u)+fee, rule_U=r["rule_U"], rule_W=r["rule_W"], learned_U=r["learned_U"])
        totals["all"].update(counts)
        totals["first16" if r["arrival"] < 16 else "later"].update(counts)
    return totals


def review(path):
    checked = f08_result(path)
    receipt = json.loads((path/"run.json").read_text())
    require(receipt["protocol"] == SPEC["id"] and
            {str(p.relative_to(path)) for p in path.rglob("*") if p.is_file()} ==
            set(receipt["results_sha256"]) | {"run.json"}, "unexpected run inventory")
    pool_rows = rows(path/"pools.csv", {"condition", "arm", "phase"})
    stored = {(r["seed"], r["arm"], r["phase"]): r for r in pool_rows}
    require(len(stored) == len(pool_rows) == 24*2*3, "missing or duplicate pool rows")
    conditions = defaultdict(list)
    counters = Counter()
    for item in receipt["planned"]:
        folder = path / f"{item['condition']}-{item['pool']}"
        req = group(rows(folder/"requests.csv", {"arm"}), "arm")
        dec = group(rows(folder/"decisions.csv", {"arm", "candidates", "probabilities_twelfths"}), "arm")
        job = group(rows(folder/"jobs.csv", {"arm", "reason"}), "arm")
        audits = group(rows(folder/"audits.csv", {"arm"}), "arm")
        require(set(req) == set(dec) == set(job) == set(audits) == {"off", "on"}, f"arm mismatch in {folder}")
        common = ("id", "arrival", "feasible", "rule_U", "rule_W", "learned_U")
        require(sorted(tuple(r[k] for k in common) for r in req["off"]) ==
                sorted(tuple(r[k] for k in common) for r in req["on"]), "unpaired request inputs")
        for arm in ("off", "on"):
            try:
                totals = verify_arm(arm, req[arm], dec[arm], job[arm], item["n"])
            except (KeyError, ValueError) as error:
                raise ValueError(f"{folder.name}/{arm}: {error}") from error
            for phase, counts in totals.items():
                actual = stored[item["seed"], arm, phase]
                require(actual["condition"] == item["condition"] and actual["pool"] == item["pool"]
                        and all(actual[k] == v for k, v in counts.items()), f"pool totals mismatch {folder}/{arm}/{phase}")
            audit, = audits[arm]
            require(audit["assigned"] == sum(j["audit"] for j in job[arm])
                    and 0 <= audit["published_short"] <= audit["published"] <= audit["signed"] <= audit["assigned"],
                    f"inconsistent protected audits {folder}/{arm}")
            counters.update({arm+"_decisions": len(dec[arm]), arm+"_jobs": len(job[arm]),
                             arm+"_canceled": totals["all"]["canceled"]})
        off, on = (stored[item["seed"], a, "all"] for a in ("off", "on"))
        canceled = on["canceled"]
        saved = off["worker_minutes"] - on["worker_minutes"]
        conditions[item["condition"]].append(dict(pool=item["pool"], seed=item["seed"], canceled=canceled,
            useful=on["useful"]-off["useful"], wrong=on["wrong"]-off["wrong"],
            loss=(on["loss_cents"]-off["loss_cents"])/(100*item["n"]), saved=saved))
        counters["unique_requests"] += item["n"]
    estimates = {}
    for condition, pools in conditions.items():
        estimates[condition] = {}
        for field in ("useful", "wrong", "loss", "saved"):
            values = [p[field] for p in pools]
            point = mean(values)
            half = student_t.ppf(.975, len(values)-1)*stdev(values)/sqrt(len(values))
            estimates[condition][field] = [point, point-half, point+half]
    qualifying = [p["pool"] for p in conditions["congested_selective"] if p["canceled"] > 0 and p["saved"] > 0]
    require(checked["screen"] == (len(qualifying) >= 2), "pilot screen disagrees with job ledger")
    return dict(receipt=checked["receipt"], results_hashed=len(receipt["results_sha256"]), counters=dict(counters),
                qualifying_congested_pools=qualifying, advance_q1=checked["screen"], estimates=estimates, pools=conditions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    try:
        report = review(parser.parse_args().run)
    except (OSError, ValueError, KeyError, IndexError) as error:
        parser.exit(1, f"판정 불가 · {error}\n")
    print(json.dumps(report, indent=2, allow_nan=False))
