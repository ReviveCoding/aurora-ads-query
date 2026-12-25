"""Score the synthetic campaign planner's starting states from its fitted probabilities."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

REFERENCE = (Path(__file__).resolve().parents[1] / "references" /
             "G4_Shared_Queue_Confirmation" / "vendor" / "reference")
sys.path.insert(0, str(REFERENCE))
from planning import Model, Policies, initial_distribution


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    bundled = REFERENCE / "learned_model.json"
    parser.add_argument("--weights", type=Path, default=bundled)
    parser.add_argument("--index", type=int, help="Show the decision at a single starting state")
    args = parser.parse_args()
    raw = args.weights.read_bytes()
    if hashlib.sha256(raw).digest() != hashlib.sha256(bundled.read_bytes()).digest():
        parser.error("the model differs from the frozen reference")
    policy = Policies(Model(**json.loads(raw)))
    states = list(initial_distribution())
    if args.index is not None:
        if not 0 <= args.index < len(states):
            parser.error(f"index must be between 0 and {len(states) - 1}")
        state, mass = states[args.index]
        print(json.dumps({"state": state._asdict(), "probability": mass,
                          "action": policy.action("learned_2", state)}, sort_keys=True))
        return
    counts = Counter()
    probs = Counter()
    for state, mass in states:
        action = policy.action("learned_2", state)
        counts[action] += 1
        probs[action] += mass
    if abs(sum(probs.values()) - 1) > 1e-10:
        raise ValueError("invalid initial state distribution")
    print(json.dumps({"states": len(states), "counts": counts, "probabilities": probs}, sort_keys=True))


if __name__ == "__main__":
    main()
