"""Check all versioned event fixtures locally; no registry or AWS calls."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from careflow.domain import ContractError
from careflow.event_contract import validate_event


def check():
    root = Path(__file__).resolve().parents[1] / "fixtures/events"
    checked = []
    for path in sorted(root.glob("*.json")):
        expected = not path.stem.startswith("invalid-")
        try:
            validate_event(json.loads(path.read_text()))
            valid = True
        except ContractError:
            valid = False
        if valid != expected:
            raise AssertionError("fixture contract changed: " + path.name)
        checked.append({"fixture": path.name, "accepted": valid})
    if not checked:
        raise AssertionError("no contract fixtures found")
    return checked


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
