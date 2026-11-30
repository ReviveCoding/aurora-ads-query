"""Record decisions from one synthetic natural or matched pool using frozen G4 transitions."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "references/G4_Shared_Queue_Confirmation"
sys.path.insert(0, str(ROOT))
from scripts.join_ledger import PROTECTED, publish_directory, validate_destination


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def instrument(engine, work):
    manifest = REFERENCE / "MANIFEST.sha256"
    index = json.loads((ROOT / "DATA_MANIFEST.json").read_text())
    pinned = next(row["sha256"] for row in index["frozen_manifests"]
                  if ROOT / row["path"] == manifest)
    if digest(manifest) != pinned:
        raise ValueError("reference manifest digest mismatch")
    hashes = {name: checksum for checksum, name in
              (line.split(maxsplit=1) for line in manifest.read_text().splitlines())}
    native = f"src/{engine}.cpp"
    for name in (native, "src/common.hpp", "output/action_table.txt"):
        if digest(REFERENCE / name) != hashes[name]:
            raise ValueError(f"reference digest mismatch: {name}")
    source = (REFERENCE / native).read_text()
    edits = [('#include "common.hpp"', '#include "common.hpp"\n#include "queue_trace.hpp"')]
    if engine == "natural":
        edits += [
            ("int published=0,negatives=0;", """int published=0,negatives=0;
    int window_size() const { return history.size(); }
    int window_short() const { return std::accumulate(history.begin(),history.end(),0); }"""),
            ("AuditHistory history; int terminals", """vector<int> steps(worlds.size());
    vector<array<const char*,2>> paid_trace(worlds.size(), {"not_requested", "not_requested"});
    AuditHistory history; int terminals"""),
            ("if(s.pending && w.push<=age){", """if (paid && clock == s.finish) {
                int value = s.waiting == Budget ? s.budget : s.approval;
                paid_trace[id][s.waiting-Budget] = !s.success ? "no_usable_response" :
                    (value == 1 ? "clear" : "negative");
            }
            if(s.pending && w.push<=age){"""),
            ("s.tried|=1<<type;", 'paid_trace[id][type] = "not_yet_arrived"; s.tried|=1<<type;'),
            ("int audit_next=-1;", "int audit_next=-1; double trace_q=-1; int signal=-2;"),
            ("int signal=warning(", "signal=warning("),
            ("verify=w.lottery<q;", "trace_q=q; verify=w.lottery<q;"),
            ("&& warning(w,clock,env,phase)==1", "&& (signal=warning(w,clock,env,phase))==1"),
            ("if(move==Run||move==Defer){", """observer::natural(arms[arm], id, steps[id]++, clock, age,
                w.layout, w.tier, w.busy, open, s.budget, s.approval, s.pending, s.tried, s.strict,
                s.side_at >= 0 && clock >= s.side_at, signal, paid_trace[id], move, trace_q,
                history.published, audit_next >= 0, history.window_size(), history.window_short());
            if(move==Run||move==Defer){"""),
            ("Random rng(seed);", "observer::begin_pool(env, rep, seed); Random rng(seed);"),
        ]
    else:
        edits += [
            ("int published=0;", """int published=0;
    int observation_lag() const { return lag; }
    const auto& scores() const { return score; }
    const auto& square_scores() const { return squared; }"""),
            ("router.record(t,choice,chosen);", """observer::matched(methods[method], t, router.published,
                choice.experts, choice.left, chosen, router.observation_lag(), router.scores(), router.square_scores());
            router.record(t,choice,chosen);"""),
            ("Random r(seed);", "observer::begin_pool(env, i, seed); Random r(seed);"),
        ]
    for before, after in edits:
        if source.count(before) != 1:
            raise ValueError(f"observer insertion point changed in {native}: {before}")
        source = source.replace(before, after)
    generated = work / f"{engine}.cpp"
    generated.write_text(source)
    return generated


def arguments(engine, ref, scenario, size, seed):
    args = [str(scenario), "1", str(size), str(seed)]
    if engine == "natural":
        return [str(ref / "output/action_table.txt"), *args, "0"]
    return args


def validate_decision(row):
    from experiments.integrated.contracts import historical_shared
    historical_shared(row)
    state = row["state"]
    engine = row["engine"]
    if row["candidate_generator"] != engine + "-v1" or row["state_version"] != row["step"]:
        raise ValueError("invalid generator or state version")
    if engine == "natural":
        expected = ["defer"]
        if state["open"]:
            expected = ["execute", "defer"]
            if state["age"] <= 2:
                expected.extend(name for bit, name in enumerate(("budget", "approval"))
                                if not state["tried"] & (1 << bit))
            if state["age"] < 4:
                expected.append("wait")
    elif engine == "matched":
        expected = ["left", "right"]
    else:
        raise ValueError("unknown engine")
    probs = row["probabilities"]
    if (row["candidates"] != expected or len(probs) != len(expected)
            or not all(type(p) in (int, float) and math.isfinite(p) and 0 <= p <= 1 for p in probs)
            or not math.isclose(sum(probs), 1, rel_tol=0, abs_tol=1e-12)):
        raise ValueError("illegal candidate set or invalid probabilities")
    if require_support(row, row["chosen"]) != row["p_chosen"]:
        raise ValueError("inconsistent selected propensity")
    from experiments.integrated.validation import legacy_law
    legacy_law(row)


def require_support(row, target):
    if target not in row["candidates"]:
        raise ValueError("unsupported target action")
    p = row["probabilities"][row["candidates"].index(target)]
    if p <= 0:
        raise ValueError("unsupported target action")
    return p


def prefix_weights(rows, target):
    """Diagnostic for one decision unit on its observed path, not a system value estimate."""
    weight = 1.
    identity=None
    previous_clock=None
    previous_step=None
    terminal=False
    for row in rows:
        validate_decision(row)
        key=tuple(row.get(k) for k in ("engine","scenario","pool","seed","policy_version","request"))
        if identity is None:
            identity=key
        elif (terminal or key!=identity or None in key or row["step"]!=previous_step+1 or
              row["decided_at"]<=previous_clock):
            raise ValueError("sequential OPE requires one ordered decision unit")
        previous_clock,previous_step=row["decided_at"],row["step"]
        terminal=row["engine"]=="matched" or row["chosen"] in ("defer","execute")
        if weight:
            public = {k: row[k] for k in ("state", "step", "state_version", "decided_at",
                                          "candidates", "candidate_generator")}
            action = target(public)
            probability = require_support(row, action)
            weight = weight / probability if action == row["chosen"] else 0.
        yield weight


def check_run(directory):
    meta = json.loads((directory / "run.json").read_text())
    engine = meta["engine"]
    expected = {}
    with (directory / "pools.csv").open(newline="") as stream:
        for pool in csv.DictReader(stream):
            key = (int(pool["pool"]), int(pool["seed"]), "shared-v1/" + pool["arm"])
            if key in expected:
                raise ValueError("duplicate pool and arm")
            expected[key] = int(pool["n" if engine == "natural" else "pairs"])
    arms = (("rule", "first_receipt", "learned_2", "fixed_low", "fixed_high", "adaptive")
            if engine == "natural" else ("uniform", "memory48", "signed_guard"))
    declared = {(0, meta["world_seed"], "shared-v1/" + arm): meta["size"] for arm in arms}
    if expected != declared:
        raise ValueError("missing pool arm or incorrect denominator")
    paths = {}
    with (directory / "decisions.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            validate_decision(row)
            key = (row["pool"], row["seed"], row["policy_version"])
            request = row["request"]
            if (row["engine"] != engine or row["scenario"] != meta["scenario"]
                    or key not in expected or not 0 <= request < expected[key]):
                raise ValueError("decision outside declared pool")
            step, clock, closed = paths.get((key, request), (0, -1, False))
            if closed or row["step"] != step or row["decided_at"] <= clock:
                raise ValueError("invalid decision prefix")
            terminal = engine == "matched" or row["chosen"] in ("execute", "defer")
            paths[key, request] = (step+1, row["decided_at"], terminal)
    if (not expected or len(paths) != sum(expected.values())
            or not all(closed for _, _, closed in paths.values())):
        raise ValueError("incomplete decision denominator")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=("natural", "matched"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--size", type=int, required=True, help="requests or opportunity pairs per pool")
    parser.add_argument("--scenario", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True, help="base seed before the scenario offset")
    args = parser.parse_args()
    if (not 0 <= args.scenario < (7 if args.engine == "natural" else 11)
            or args.size <= 0 or (args.engine == "natural" and args.size % 3)
            or not 0 <= args.seed + 10000*args.scenario < 2**64 or args.seed < 0):
        parser.error("invalid scenario, size or seed")
    destination = validate_destination(args.out, protected=tuple(name for name in PROTECTED if name != "runs"))
    with tempfile.TemporaryDirectory(prefix=".g4-trace-", dir=destination.parent) as tmp:
        work = Path(tmp)
        generated = instrument(args.engine, work)
        binary = work / "simulate"
        flags = ["-std=c++17", "-O0"]
        subprocess.run(["g++", *flags, "-I", str(REFERENCE / "src"), "-I", str(Path(__file__).parent),
                        str(generated), "-o", str(binary)], check=True)
        stage = work / "output"
        stage.mkdir()
        with (stage / "pools.csv").open("wb") as stream:
            subprocess.run([binary, *arguments(args.engine, REFERENCE, args.scenario, args.size, args.seed)],
                           env={**os.environ, "G4_TRACE_PATH": str(stage / "decisions.jsonl")},
                           stdout=stream, check=True)
        meta = dict(engine=args.engine, scenario=args.scenario, base_seed=args.seed, size=args.size,
                    world_seed=args.seed + 10000*args.scenario, workers=8, flags=flags,
                    machine=platform.machine(), python=platform.python_version(),
                    compiler=subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
                    generated_sha256=digest(generated), table_sha256=digest(REFERENCE / "output/action_table.txt"),
                    observer_sha256=digest(Path(__file__).with_name("queue_trace.hpp")),
                    reference_manifest_sha256=digest(REFERENCE / "MANIFEST.sha256"))
        (stage / "run.json").write_text(json.dumps(meta, indent=2) + "\n")
        check_run(stage)
        publish_directory(stage, destination)


if __name__ == "__main__":
    main()
