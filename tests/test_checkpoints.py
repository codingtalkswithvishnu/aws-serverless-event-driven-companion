import importlib.util
from pathlib import Path
import pytest
from careflow.checkpoint_worker import inspect_batch


def module(path):
    spec = importlib.util.spec_from_file_location("checkpoint_module", Path(__file__).resolve().parents[1] / path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


@pytest.mark.parametrize("stage", ["contract", "queue", "storage", "commit", "relay"])
def test_independent_checkpoints_have_observable_results(stage):
    result = module("tools/checkpoints.py").run(stage)
    if stage == "contract":
        assert result["decision"] == "ACCEPTED" and result["committed"] is False
    elif stage == "commit":
        assert (result["referrals"], result["receipts"], result["outboxEvents"]) == (1, 1, 1)
    elif stage == "relay":
        assert result["publications"] == 1 and not result["batchItemFailures"]
    else:
        assert result["outcomes"] == ["INSPECTED" if stage == "queue" else "VALIDATED"]
        assert not result["batchItemFailures"]


def test_checkpoint_rejects_unknown_marker_without_hiding_other_success():
    result, outcomes = inspect_batch({"Records": [
        {"messageId": "bad", "body": "{}"},
        {"messageId": "good", "body": '{"kind":"SyntheticCheckpoint","id":"C1"}'}]})
    assert result == {"batchItemFailures": [{"itemIdentifier": "bad"}]}
    assert outcomes == ["INSPECTED"]


def test_checkpoint_stacks_do_not_claim_business_acceptance_or_share_baseline_resources():
    infra = module("infra/checkpoints.py")
    queue, storage = infra.template("queue"), infra.template("storage")
    assert "Bucket" not in queue["Resources"] and "Bucket" in storage["Resources"]
    assert not any(r["Type"] == "AWS::DynamoDB::Table" for r in storage["Resources"].values())
    assert storage["Resources"]["Bucket"]["DeletionPolicy"] == "Retain"
    assert storage["Resources"]["Mapping"]["Properties"]["FunctionResponseTypes"] == ["ReportBatchItemFailures"]
