"""Run the deterministic G4 cancellation fixture or the prespecified paired CPU pilot."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REF = ROOT / "references/G4_Shared_Queue_Confirmation"
ROUTER = ROOT / "load-routing"
TABLE = REF / "output/action_table.txt"
SPEC = json.loads((HERE / "protocol.json").read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked_inputs():
    index = json.loads((ROOT / "DATA_MANIFEST.json").read_text())
    manifests = {ROOT / item["path"]: item["sha256"] for item in index["frozen_manifests"]}
    inputs = {}
    for directory, names in ((REF, ["src/natural.cpp", "src/common.hpp", "output/action_table.txt"]),
                             (ROUTER, ["load_router.cpp", "protocol.json"])):
        manifest = directory / "MANIFEST.sha256"
        if digest(manifest) != manifests[manifest]:
            raise ValueError(f"Unexpected manifest {manifest}")
        pinned = {name: sha for sha, name in (line.split(maxsplit=1) for line in manifest.read_text().splitlines())}
        for name in names:
            path = directory / name
            if digest(path) != pinned[name]:
                raise ValueError(f"Unexpected frozen input {path}")
            inputs[str(path.relative_to(ROOT))] = pinned[name]
    return inputs


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Expected a unique source location for {before}")
    return source.replace(before, after)


def build(work):
    checked_inputs()
    source = (REF / "src/natural.cpp").read_text()
    # Use the same two routing adaptations as load-routing/reproduce.py.
    source = replace_once(source, "int arm,int env,int phase,bool unlimited){",
                          "int default_arm,int env,int phase,bool unlimited,const vector<int>* assignments=nullptr){")
    at_request = "const World& w=worlds[id];State& s=states[id];"
    source = replace_once(source, at_request,
                          "const int arm=assignments?assignments->at(id):default_arm;\n" + at_request)
    begin = source.index("bool high=w.tier")
    end = source.index("if(move==Run||move==Defer){", begin)
    original = source[begin:end]
    observed = "int observed_signal=-2, quota_twelfths=-1;\n" + original
    observed = replace_once(observed, "int signal=warning(", "int signal=observed_signal=warning(")
    observed = replace_once(observed, "&& warning(w,clock,env,phase)==1",
                            "&& (observed_signal=warning(w,clock,env,phase))==1")
    observed = replace_once(observed, "verify=w.lottery<q;", "quota_twelfths=std::lround(12*q); verify=w.lottery<q;")
    observed += """
    const Decision decision{clock, arm, move, s.budget, s.approval, s.pending, s.tried, open,
        s.strict, s.side_at >= 0 && clock >= s.side_at, observed_signal, quota_twelfths,
        audit_next >= 0, history.published, s.early, age};
"""
    (work / "choose.inc").write_text(observed)
    (work / "routed_natural.cpp").write_text(replace_once(source, original, observed + "reference_paths[id].push_back(decision);\n"))
    # Only the released generator and LoadGate are needed, not its separate CLI.
    router = (ROUTER / "load_router.cpp").read_text()
    (work / "load_router.cpp").write_text(router[:router.index("int main(int argc, char** argv)")])
    binary = work / "pilot"
    subprocess.run(["g++", "-std=c++17", "-O2", "-I", str(REF / "src"), "-I", str(work),
                    str(HERE / "pilot.cpp"), "-o", str(binary)], check=True)
    return binary


def read_rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def write_rows(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def plan(stage):
    if stage == "fixture":
        return [dict(condition="fixture", scenario=0, pool=0, seed=None, n=25)]
    return [dict(condition=condition, scenario=scenario, pool=pool,
                 seed=SPEC["development_seed_base"] + 10000 * scenario + pool, n=SPEC["requests_per_pool"])
            for scenario, condition in enumerate(SPEC["conditions"])
            for pool in range(SPEC["pools_per_condition"])]


def check_seeds(planned):
    routing = json.loads((ROUTER / "protocol.json").read_text())
    if SPEC["conditions"] != routing["scenarios"][:len(SPEC["conditions"])]:
        raise ValueError("scenario numbering differs from the frozen generator")
    offset = routing["phase_seed_offset"]
    historical = set()
    for path in [ROUTER / "results/pools.csv", *sorted((REF / "output").glob("*pools.csv"))]:
        with path.open(newline="") as src:
            for row in csv.DictReader(src):
                if row.get("seed"):
                    seed = int(row["seed"])
                    historical.add(seed)
                    if path.parent == ROUTER / "results":
                        historical.add(seed + offset)
    natural = json.loads((REF / "protocol.json").read_text())
    historical.update(natural["seeds"].values())
    seeds = [p["seed"] + shift for p in planned if p["seed"] is not None for shift in (0, offset)]
    future = [base + shift for base in SPEC["reserved_future_bases"].values() for shift in (0, offset)]
    if len(set(seeds)) != len(seeds) or historical.intersection(seeds) or any(
            base <= seed < base + 100000 for seed in seeds for base in future):
        raise ValueError("overlapping development seeds")


def run_pool(binary, stage, item, output):
    subprocess.run([str(binary), str(TABLE), stage, str(item["scenario"]), str(item["n"]),
                    str(item["seed"] or 0), str(output)], check=True, timeout=60)
    requests = read_rows(output / "requests.csv")
    jobs = read_rows(output / "jobs.csv")
    audits = {r["arm"]: r for r in read_rows(output / "audits.csv")}
    totals = []
    paired = {}
    own_cancel = {j["id"] for j in jobs if j["arm"] == "on" and int(j["canceled"]) >= 0}
    for arm in ("off", "on"):
        rows = [r for r in requests if r["arm"] == arm]
        if len(rows) != item["n"] or len({r["id"] for r in rows}) != item["n"]:
            raise ValueError("incomplete request denominator")
        paired[arm] = {r["id"]: r for r in rows}
        for phase in ("all", "first16", "later"):
            cohort = [r for r in rows if phase == "all" or (int(r["arrival"]) < 16) == (phase == "first16")]
            ids = {r["id"] for r in cohort}
            calls = [j for j in jobs if j["arm"] == arm and j["id"] in ids]
            def total(field):
                return sum(int(r[field]) for r in cohort)
            started = [j for j in calls if int(j["start"]) >= 0]
            canceled = [j for j in calls if int(j["canceled"]) >= 0]
            if len(started) + len(canceled) != len(calls) or len(calls) != total("B") + total("A"):
                raise ValueError("job conservation failed")
            fees = total("B") * 32 + total("A") * 48
            totals.append(dict(condition=item["condition"], pool=item["pool"], seed=item["seed"], arm=arm,
                               phase=phase, n=len(cohort), useful=total("U"), wrong=total("W"),
                               deferred=sum(r["action"] == "1" for r in cohort),
                               closed_at_terminal=total("closed"), expired_feasible=total("expired_feasible"),
                               feasible=total("feasible"),
                               budget=total("B"), approval=total("A"), submitted=len(calls), started=len(started),
                               finished=len(started), canceled=len(canceled), wait=total("wait"), late=total("late"),
                               worker_minutes=sum(int(j["finish"]) - int(j["start"]) for j in started),
                               fees_cents=fees, loss_cents=1800 * total("W") + 600 * (total("feasible") - total("U")) + fees,
                               rule_U=total("rule_U"), rule_W=total("rule_W"), learned_U=total("learned_U")))
    side = {}
    for kind, ids in (("all", set(paired["off"])), ("neighbor", set(paired["off"]) - own_cancel)):
        for label, field in (("useful", "U"), ("wrong", "W"), ("expired_feasible", "expired_feasible")):
            diff = [int(paired["on"][i][field]) - int(paired["off"][i][field]) for i in ids]
            side[f"{kind}_{label}_gained"] = diff.count(1)
            side[f"{kind}_{label}_lost"] = diff.count(-1)
    off, on = [r for r in totals if r["phase"] == "all"]
    n = off["n"]
    effect = dict(condition=item["condition"], pool=item["pool"], seed=item["seed"], n=n,
                  canceled=on["canceled"], saved_worker_minutes=off["worker_minutes"] - on["worker_minutes"],
                  delta_loss_per_request=(on["loss_cents"] - off["loss_cents"]) / (100*n),
                  delta_fees_cents=on["fees_cents"] - off["fees_cents"],
                  wrong_vs_rule_pp=100*(on["wrong"] - on["rule_W"])/n,
                  completion_margin_pp=(100*on["useful"] - 10*on["rule_U"] - 90*on["learned_U"])/n,
                  **side)
    for arm, audit in audits.items():
        effect[f"{arm}_assigned"] = int(audit["assigned"])
        effect[f"{arm}_signed"] = int(audit["signed"])
        effect[f"{arm}_published"] = int(audit["published"])
        effect[f"{arm}_assigned_unpublished"] = int(audit["assigned"]) - int(audit["published"])
    return totals, effect


def pilot_summary(effects):
    result = {}
    for condition in SPEC["conditions"]:
        rows = [r for r in effects if r["condition"] == condition]
        if len(rows) != 8:
            raise ValueError("eight paired development pools required")
        result[condition] = summary = {}
        summary["pools_with_cancel_and_savings"] = sum(r["canceled"] > 0 and r["saved_worker_minutes"] > 0 for r in rows)
        for field in ("saved_worker_minutes", "delta_loss_per_request", "wrong_vs_rule_pp", "completion_margin_pp"):
            values = [r[field] for r in rows]
            mean = statistics.mean(values)
            half = 2.364624251 * statistics.stdev(values) / len(rows)**.5  # t(7), two-sided 95%
            summary[field] = {"mean": mean, "lo": mean-half, "hi": mean+half}
    result["development_screen_met"] = result["congested_selective"]["pools_with_cancel_and_savings"] >= 2
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fixture", "pilot"))
    stage = parser.parse_args().stage
    items = plan(stage)
    check_seeds(items)
    inputs = checked_inputs()
    base = ROOT / "runs/queue-cancel"
    if base.resolve() != base:
        raise ValueError("run directory contains a symbolic link")
    base.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=stage+"-", dir=base))
    print(out, flush=True)
    manifest = dict(protocol=SPEC["id"], stage=stage, planned=items, completed=[], status="incomplete",
                    output=str(out), frozen_inputs=inputs, sources={p.name: digest(p) for p in
                    (Path(__file__), HERE/"scheduler.hpp", HERE/"pilot.cpp", HERE/"protocol.json")},
                    branch=subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
                    head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                    python=sys.version.split()[0], os=platform.platform(), cpu=next(
                        (s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                         if s.startswith("model name")), "unknown"),
                    compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
                    flags=["-std=c++17", "-O2"], threads=1, device="CPU", model="frozen action table")
    def save():
        tmp = out / ".run.tmp"
        tmp.write_text(json.dumps(manifest, indent=2) + "\n")
        os.replace(tmp, out / "run.json")
    save()
    totals, effects = [], []
    try:
        with tempfile.TemporaryDirectory(prefix="g4-f08-build-") as tmp:
            binary = build(Path(tmp))
            manifest["binary_sha256"] = digest(binary)
            for item in items:
                name = f"{item['condition']}-{item['pool']}"
                pool_dir = out / name
                pool_dir.mkdir()
                rows, effect = run_pool(binary, stage, item, pool_dir)
                totals.extend(rows)
                effects.append(effect)
                manifest["completed"].append(name)
                save()
        write_rows(out / "pools.csv", totals)
        write_rows(out / "paired.csv", effects)
        if stage == "pilot":
            (out / "summary.json").write_text(json.dumps(pilot_summary(effects), indent=2) + "\n")
        manifest["results_sha256"] = {str(p.relative_to(out)): digest(p) for p in sorted(out.rglob("*"))
                                      if p.is_file() and p.name != "run.json"}
        manifest["status"] = "complete"
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        manifest["error"] = str(error)
        raise
    finally:
        save()


if __name__ == "__main__":
    main()
