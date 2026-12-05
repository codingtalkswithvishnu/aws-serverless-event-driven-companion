import io
import json
import pytest
from careflow.budget import BudgetedClient, BudgetExhausted
from careflow.handlers import process_batch
from careflow.store import SQLiteStore
from test_domain import first


def test_slow_first_record_leaves_unstarted_records_for_retry_without_repeating_success():
    remaining, reads, store = [30000], [], SQLiteStore()
    class Objects:
        def get_object(self, **kwargs):
            reads.append(kwargs)
            remaining[0] = 6000
            return {"Body": io.BytesIO(json.dumps(first()).encode())}
    records = [{"messageId": str(i), "body": json.dumps({"bucket": "allowed", "key": f"incoming/{i}.json", "versionId": "v1"})} for i in range(3)]
    result = process_batch({"Records": records}, Objects(), store, "allowed", remaining_ms=lambda: remaining[0])
    assert result == {"batchItemFailures": [{"itemIdentifier": "1"}, {"itemIdentifier": "2"}]}
    assert len(reads) == len(store.list_prefix("REF#")) == len(store.list_prefix("OUTBOX#")) == 1


def test_budget_is_rechecked_between_individual_dependency_calls():
    remaining, commits = [30000], []
    class Client:
        def get_item(self, **kwargs):
            remaining[0] = 1000
            return {}
        def transact_write_items(self, **kwargs):
            commits.append(kwargs)
    bounded = BudgetedClient(Client(), lambda: remaining[0])
    bounded.get_item(TableName="state")
    with pytest.raises(BudgetExhausted):
        bounded.transact_write_items(TransactItems=[])
    assert commits == []


def test_a_new_invocation_does_not_inherit_the_previous_budget():
    class Client:
        def put_events(self, **kwargs):
            return "sent"
    with pytest.raises(BudgetExhausted):
        BudgetedClient(Client(), lambda: 1).put_events()
    assert BudgetedClient(Client(), lambda: 30000).put_events() == "sent"


def test_local_probe_accounts_for_every_synthetic_input_without_cloud_claims():
    import runpy
    from pathlib import Path
    value = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/load_probe.py"))["probe"](3, 0)
    assert value["records"] == value["referrals"] == value["outboxEvents"] == 3
    assert value["p99Milliseconds"] >= value["p95Milliseconds"] >= 0
    assert "not AWS" in value["scope"]
