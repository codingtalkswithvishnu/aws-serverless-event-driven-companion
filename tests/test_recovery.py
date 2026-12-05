import copy
import pytest
from boto3.dynamodb.types import TypeSerializer
from careflow.domain import digest, decide, make_outbox
from careflow.recovery import create_plan, publish_plan
from test_domain import first

ACCOUNT, REGION = "111122223333", "us-east-1"
ARN = f"arn:aws:events:{REGION}:{ACCOUNT}:event-bus/lab"


def item(index):
    return make_outbox(digest(index), decide(first(), None), first(), {"bucket": "test", "key": "incoming/a", "versionId": str(index)})


class Database:
    def __init__(self):
        self.items = {x["pk"]: x for x in [item(1), item(2), item(3)]}
    def raw(self, item):
        return {k: TypeSerializer().serialize(v) for k, v in item.items()}
    def scan(self, **kwargs):
        return {"Items": [self.raw(x) for x in self.items.values()]}
    def get_item(self, **kwargs):
        item = self.items.get(kwargs["Key"]["pk"]["S"])
        return {"Item": self.raw(item)} if item else {}


class Events:
    def __init__(self):
        self.calls = []
    def describe_event_bus(self, **kwargs):
        return {"Arn": ARN}
    def put_events(self, **kwargs):
        self.calls.append(kwargs)
        return {"FailedEntryCount": 0, "Entries": [{"EventId": "transport"}]}


def plan(ddb, events, ids=()):
    return create_plan(ddb, events, table="state", bus="lab", account=ACCOUNT, region=REGION, limit=3, event_ids=ids)


def test_reviewed_selection_publishes_only_chosen_identity_without_rescan():
    ddb, events = Database(), Events()
    selected = item(2)["detail"]["eventId"]
    value = plan(ddb, events, [selected])
    ddb.scan = lambda **kw: pytest.fail("publication must not rescan")
    results = publish_plan(ddb, events, value, account=ACCOUNT, region=REGION)
    assert [x["eventId"] for x in results] == [selected]
    assert len(events.calls) == 1


@pytest.mark.parametrize("defect", ["plan", "retained", "account"])
def test_mismatch_stops_before_any_publication(defect):
    ddb, events = Database(), Events()
    value = plan(ddb, events)
    account = ACCOUNT
    if defect == "plan":
        value["events"][0]["detail"]["revision"] = 8
    elif defect == "retained":
        ddb.items.pop(value["events"][-1]["pk"])
    else:
        account = "other"
    with pytest.raises(ValueError):
        publish_plan(ddb, events, value, account=account, region=REGION)
    assert events.calls == []


def test_rate_limit_and_durable_per_event_reporting():
    ddb, events = Database(), Events()
    value = plan(ddb, events)
    clock, starts, records = [0.0], [], []
    real = events.put_events
    def publish(**kwargs):
        starts.append(clock[0])
        return real(**kwargs)
    events.put_events = publish
    def sleep(seconds):
        clock[0] += seconds
    result = publish_plan(ddb, events, value, account=ACCOUNT, region=REGION, rate=2, sleep=sleep, clock=lambda: clock[0], report=records.append)
    assert starts == [0, 0.5, 1.0] and records == result


def test_requested_event_missing_from_bounded_selection_is_not_silently_ignored():
    with pytest.raises(ValueError, match="not found"):
        plan(Database(), Events(), ["f" * 64])


def test_runtime_error_during_publication_is_recorded_as_unconfirmed():
    # The call might have succeeded remotely before the caller lost its response.
    from careflow.recovery import publish_plan
    from careflow.domain import decide, digest, make_outbox
    from test_domain import first
    from boto3.dynamodb.types import TypeSerializer
    from careflow.recovery import seal
    item = make_outbox(digest("recovery-runtime"), decide(first(), None), first(), {"bucket": "test", "key": "incoming/a", "versionId": "v1"})
    class DDB:
        def get_item(self, **kwargs):
            return {"Item": {k: TypeSerializer().serialize(v) for k, v in item.items()}}
    class Events:
        def describe_event_bus(self, **kwargs):
            return {"Arn": "arn:aws:events:us-east-1:123456789012:event-bus/test"}
        def put_events(self, **kwargs):
            raise RuntimeError("response lost")
    plan = {"version": 1, "target": {"table": "state", "bus": "test", "busArn": Events().describe_event_bus()["Arn"], "account": "123456789012", "region": "us-east-1"}, "events": [item]}
    plan["planHash"] = seal(plan)
    results = []
    import pytest
    with pytest.raises(RuntimeError):
        publish_plan(DDB(), Events(), plan, account="123456789012", region="us-east-1", report=results.append)
    assert results == [{"eventId": item["detail"]["eventId"], "outcome": "UNCONFIRMED", "errorClass": "RuntimeError"}]
