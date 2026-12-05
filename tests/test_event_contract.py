import copy
import runpy
from pathlib import Path
import pytest
from careflow.domain import ContractError
from careflow.event_contract import validate_event
from test_task_consumer import event


def test_additive_fields_and_transport_metadata_preserve_version_one_compatibility():
    old = event()
    new = copy.deepcopy(old)
    new["detail"]["reviewPriority"] = "ordinary"
    new.update(id="synthetic-envelope-id", time="2026-01-05T10:00:00Z")
    assert validate_event(old) == old
    assert validate_event(new) == new


@pytest.mark.parametrize("field,value", [("schemaVersion", 2), ("schemaVersion", True), ("revision", "1"), ("revision", True), ("outcome", "REJECTED")])
def test_incompatible_or_ambiguous_changes_are_refused(field, value):
    sample = event()
    sample["detail"][field] = value
    with pytest.raises(ContractError):
        validate_event(sample)


def test_contract_fixtures_exercise_both_acceptance_and_refusal():
    path = Path(__file__).resolve().parents[1] / "tools/check_contracts.py"
    results = runpy.run_path(str(path))["check"]()
    assert any(x["accepted"] for x in results) and any(not x["accepted"] for x in results)
