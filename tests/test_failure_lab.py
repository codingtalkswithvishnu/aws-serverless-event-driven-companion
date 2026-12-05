import copy
import runpy
from pathlib import Path
import pytest

MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/failure_lab.py"))


def test_wrong_account_stops_before_mutating_a_resource():
    class STS:
        def get_caller_identity(self):
            return {"Account": "other"}
    with pytest.raises(ValueError, match="unexpected account"):
        MODULE["verify_account"](STS(), "expected")


def plan():
    return {"rule": "lab-rule", "runId": "a1b2c3d4", "originalTarget": {"Id": "intake", "Arn": "arn:aws:sqs:us-east-1:111122223333:real", "DeadLetterConfig": {"Arn": "arn:aws:sqs:us-east-1:111122223333:failure"}, "InputTransformer": {"InputTemplate": "pointer"}}}


def test_delivery_fault_preserves_transformer_and_failure_path_then_restores():
    original = plan()
    class Events:
        current = [copy.deepcopy(original["originalTarget"])]
        def list_targets_by_rule(self, **kwargs):
            return {"Targets": copy.deepcopy(self.current)}
        def put_targets(self, **kwargs):
            self.current = kwargs["Targets"]
            return {"FailedEntryCount": 0}
    events = Events()
    MODULE["change_target"](events, original)
    assert events.current[0]["DeadLetterConfig"] == original["originalTarget"]["DeadLetterConfig"]
    assert events.current[0]["InputTransformer"] == original["originalTarget"]["InputTransformer"]
    MODULE["change_target"](events, original, True)
    assert events.current == [original["originalTarget"]]


def test_restore_refuses_to_overwrite_another_target_change():
    class Events:
        def list_targets_by_rule(self, **kwargs):
            return {"Targets": []}
        def put_targets(self, **kwargs):
            pytest.fail("must not overwrite concurrent changes")
    with pytest.raises(ValueError, match="changed"):
        MODULE["change_target"](Events(), plan(), True)


def test_bounded_wait_stops_after_deadline_without_real_sleep():
    clock = [0]
    def sleep(seconds):
        clock[0] += seconds
    with pytest.raises(TimeoutError):
        MODULE["wait_for"](lambda: False, 7, sleep=sleep, clock=lambda: clock[0])
    assert clock[0] == 7


def test_failed_target_api_result_is_not_reported_as_success():
    with pytest.raises(RuntimeError):
        MODULE["ensure_target_result"]({"FailedEntryCount": 1})


def test_inspection_ignores_unrelated_messages_and_keeps_the_exact_pointer():
    import json
    pointer = {"bucket": "lab", "key": "incoming/a.json", "versionId": "v2"}
    class SQS:
        def receive_message(self, **kwargs):
            assert kwargs["VisibilityTimeout"] == 0
            return {"Messages": [
                {"MessageId": "old", "Body": json.dumps(dict(pointer, versionId="v1"))},
                {"MessageId": "wanted", "Body": json.dumps(pointer)}]}
    result = MODULE["matching_message"](SQS(), "queue", pointer=pointer)
    assert result["messageId"] == "wanted" and "ReceiptHandle" not in result
