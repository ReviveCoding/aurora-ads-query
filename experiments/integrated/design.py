"""Registered design. Planning is integer arithmetic and has no data/execution dependencies."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

CONTROLS = ("rule", "first_receipt", "learned_2", "fixed_low", "adaptive", "load_router")
POLICIES = tuple(f"P{i}" for i in range(5))
STREAMS = {"world": 0, "phase": 240000000, "audit": 410000000, "sample": 460000000,
           "stress": 510000000, "resampling": 560000000, "matched": 610000000,
           "arrival_reference": 690000000}
BASE = {"development": 1100000000, "calibration": 1110000000,
        "selection": 1120000000, "confirmation": 1130000000, "candidate": 1140000000}
F08 = (730000000, 740000000, 750000000, 760000000)
N = 24000
FOLDS = 4
L2 = (.1, 1., 10.)
WEIGHTS = tuple((w, u) for w in (0, 6, 18) for u in (0, 3))
TIMING = ("clock", "fifo", "direct", "residual")
MATCHED = ("stationary_normal", "stationary_congested", "switch128", "switch16", "equal_risk",
           "lag32", "archive25", "common_outage", "geometric128", "geometric16", "independent")


@dataclass(frozen=True)
class Environment:
    name: str
    rate: float = 5.5
    shortage_coverage: float = .80
    sufficient_coverage: float = .80
    workers: int = 8
    arrival: str = "steady"
    outage: str = "none"
    slow: int = 0
    publish_delay: int = 0
    keep_short: float = 1
    denial_delay: int = 2
    sensitivity: float = .90
    false_alarm: float = .05
    extra_fee: int = 0


E = Environment
ENVIRONMENTS = (
    E("normal_uniform"), E("congested_selective", 10.5, .60, .95),
    E("normal_selective", 5.5, .60, .95), E("congested_uniform", 10.5),
    E("common_outage", 10.5, .60, .95, outage="common"),
    E("alternating_load_uniform", arrival="alternating"),
    E("alternating_load_selective", 5.5, .60, .95, arrival="alternating"),
    *(E(f"rate_{r}", r) for r in (7, 8, 9)), E("short_bursts", arrival="burst"),
    E("slow_service", slow=1), E("independent_outage", 10.5, .60, .95, outage="independent"),
    E("push_common_outage", 10.5, .60, .95, outage="push_common"),
    # make_world uses 35% high tier, with shortage probabilities .10 and .38.
    E("matched_coverage_selective", 5.5, .60, (.80-.282*.60)/(1-.282)),
    *(E(f"workers_{w}", 10.5, .60, .95, workers=w) for w in (6, 8, 10, 12)),
    E("publication_lag", publish_delay=2), E("short_label_loss", keep_short=.25),
    E("denial_delay_1", denial_delay=1), E("denial_delay_2", denial_delay=2),
    E("sensitivity_98", sensitivity=.98), E("false_alarm_10", false_alarm=.10),
    E("extra_fee", extra_fee=16),
)


@dataclass(frozen=True)
class Stage:
    split: str = ""
    pools: int = 0
    scenarios: tuple = ()
    deps: tuple = ()


CORE = tuple(range(4))
CANDIDATE_STAGES = ("policy","response","queue")
# A stationary Poisson reference. The two alternating schedules switch
# between 5.5 and 10.5 every 120 minutes and have long-run mean 8.
ARRIVAL_REFERENCES = {"rate_7":5.5,"rate_8":5.5,"rate_9":5.5,"short_bursts":5.5,
                      "alternating_load_uniform":8.0,"alternating_load_selective":8.0}
STAGES = {
    "develop": Stage("development", 16, CORE),
    "fit": Stage(deps=("develop",)),
    "calibrate": Stage("calibration", 12, CORE, ("fit",)),
    "timing": Stage("calibration",12,CORE,("calibrate",)),
    "tune": Stage("calibration",12,CORE,("timing",)),
    "policy": Stage("candidate", 16, CORE, ("tune",)),
    "response": Stage("candidate", 16, CORE, ("policy","tune")),
    "queue": Stage("candidate", 16, CORE, ("tune",)),
    "combine": Stage("selection", 24, CORE, ("response", "queue","tune")),
    "stress": Stage("selection", 24, tuple(range(4, len(ENVIRONMENTS))), ("combine","tune")),
    "audit": Stage("selection", 24, CORE, ("tune",)),
    "matched": Stage("development", 16, tuple(range(len(MATCHED)))),
    "freeze": Stage(deps=("combine","develop","queue","tune")),
    "confirm": Stage("confirmation", 0, (0, 1, 2), ("freeze","tune")),
}


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def seed(split, scenario, pool, stream="world"):
    if (type(scenario) is not int or type(pool) is not int or
            not 0 <= scenario < max(len(ENVIRONMENTS), len(MATCHED)) or not 0 <= pool < 192):
        raise ValueError("outside registered allocation")
    return BASE[split] + 10000*scenario + pool + STREAMS[stream]


def stage_seed(stage, scenario, pool):
    spec = STAGES[stage]
    limit = 192 if stage == "confirm" else spec.pools
    if scenario not in spec.scenarios or type(pool) is not int or not 0 <= pool < limit:
        raise ValueError(f"unregistered {stage} pool: {scenario}/{pool}")
    return seed(spec.split, scenario, pool, "matched" if stage == "matched" else "world")


def check_ranges():
    # Old reference protocols, reserved F08 ranges, and all named streams.
    old = [56840000, 75160000, 88410000, 94750000, 117750000, 219700000, 459700000,
           310100001, 310400001, *F08, *(b+240000000 for b in F08)]
    root=Path(__file__).resolve().parents[2]
    ref=root/"references/G4_Shared_Queue_Confirmation"
    def registered(value, key=""):
        if isinstance(value,dict):
            for k,v in value.items():
                yield from registered(v,key+"/"+k)
        elif isinstance(value,list):
            for item in value:
                yield from registered(item,key)
        elif type(value) is int and "seed" in key and "offset" not in key:
            yield value
    for f in (root/"load-routing/protocol.json",ref/"protocol.json",ref/"vendor/protocol.json",
              ref/"vendor/reference/protocol.json",ref/"evidence/successor_protocol.json",
              root/"experiments/cancel_queue/protocol.json"):
        old.extend(registered(json.loads(f.read_text())))
    ranges = [(b, b+99999) for b in sorted(set(old))]
    for split in BASE:
        for name in STREAMS:
            a = seed(split, 0, 0, name)
            b = seed(split, len(ENVIRONMENTS)-1, 191, name)
            if any(a <= y and x <= b for x, y in ranges):
                raise ValueError(f"seed collision in {split}/{name}")
            ranges.append((a, b))
    return fingerprint(ranges)


def require_model_rows(rows,split):
    stage={"development":"develop","calibration":"calibrate"}[split]
    spec=STAGES[stage]
    for r in rows:
        if (r["split"]!=split or r["scenario"] not in spec.scenarios or r["pool"] not in range(spec.pools)
                or r["seed"]!=seed(split,r["scenario"],r["pool"])):
            raise ValueError("model rows outside registered "+split+" pools")


def plan(stage):
    s = STAGES[stage]
    counts = (79, 192) if stage == "confirm" else (s.pools, s.pools)
    size = 768 if stage == "matched" else N
    totals = [p * len(s.scenarios) for p in counts]
    return dict(stage=stage, split=s.split or None, dependencies=list(s.deps),
                seed_base=BASE.get(s.split),stream_offsets=STREAMS if s.split else {},
                paired_exploratory_stages=list(CANDIDATE_STAGES) if stage in CANDIDATE_STAGES else [],
                arrival_reference_per_minute=ARRIVAL_REFERENCES if stage=="stress" else {},
                external=["completed original F08 pilot/run.json"] if stage=="queue" else [],
                conditions=[(MATCHED[i] if stage == "matched" else ENVIRONMENTS[i].name) for i in s.scenarios],
                pools=totals, unique_inputs=[v*size for v in totals],
                unit="simultaneous pairs" if stage == "matched" else "original requests",
                output=f"{stage}/receipt.json", allocation_sha256=check_ranges())

