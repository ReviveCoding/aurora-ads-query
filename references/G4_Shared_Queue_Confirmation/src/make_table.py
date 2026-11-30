"""Compile frozen public-state action tables without consulting hidden outcomes."""
import itertools
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "vendor"))
from experiment import (LAYOUTS, PublicState, action, alarm_here, check_inputs, deadline_here)

def make_table(path):
    check_inputs()
    names = ("execute", "defer", "wait", "budget", "approval")
    with path.open("w") as output:
        for layout, tier, busy, pending, minute, budget, approval, tried in itertools.product(
                LAYOUTS, range(2), range(2), range(2), range(5), range(-1, 2), range(-1, 2), range(4)):
            state = PublicState(layout, tier, busy, bool(pending), minute, True, budget, approval, tried)
            moves = [names.index(action(arm, state)) for arm in ("rule", "first_receipt", "learned_2")]
            print(*moves, int(deadline_here(state)), int(alarm_here(state)), file=output)

if __name__ == "__main__":
    make_table(Path(sys.argv[1]))
