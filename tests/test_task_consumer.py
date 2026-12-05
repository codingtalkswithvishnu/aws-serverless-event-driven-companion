import copy
import pytest
from careflow.domain import ContractError, make_outbox, decide, digest
from careflow.store import SQLiteStore
from careflow.task_consumer import consume, process_batch
from test_domain import first


def event(revision=1, arrival="a"):
    document = dict(first(), revision=revision)
    item = make_outbox(digest(arrival), decide(document, None), document, {"bucket": "test", "key": "incoming/a", "versionId": arrival})
    return {"source": "careflow.intake", "detail-type": item["eventType"], "detail": item["detail"]}


def test_redelivery_after_lost_response_creates_only_one_task():
    store = SQLiteStore()
    original = store.commit
    def crash_after_commit(*args):
        original(*args)
        raise RuntimeError("lost acknowledgement after durable commit")
    store.commit = crash_after_commit
    with pytest.raises(RuntimeError):
        consume(store, event())
    store.commit = original
    assert consume(store, event()) == "REDELIVERY"
    assert len(store.list_prefix("TASK#")) == len(store.list_prefix("INBOX#")) == 1


def test_old_or_identical_events_cannot_reverse_a_task_revision():
    store = SQLiteStore()
    assert consume(store, event(2, "new")) == "CREATED"
    assert consume(store, event(1, "old")) == "UNCHANGED"
    assert consume(store, event(2, "same-content-new-event")) == "UNCHANGED"
    assert store.list_prefix("TASK#")[0]["revision"] == 2
    assert len(store.list_prefix("INBOX#")) == 3


def test_task_and_inbox_roll_back_together():
    store = SQLiteStore()
    store.db.execute("CREATE TRIGGER fail_task BEFORE INSERT ON items WHEN NEW.pk LIKE 'TASK#%' BEGIN SELECT RAISE(ABORT,'task unavailable'); END")
    with pytest.raises(Exception, match="task unavailable"):
        consume(store, event())
    assert store.list_prefix("INBOX#") == []


@pytest.mark.parametrize("change", [{"schemaVersion": 2}, {"revision": True}, {"eventId": "bad"}, {"tenantId": "other#key"}])
def test_task_contract_refuses_unsupported_data(change):
    value = copy.deepcopy(event())
    value["detail"].update(change)
    with pytest.raises(ContractError):
        consume(SQLiteStore(), value)
