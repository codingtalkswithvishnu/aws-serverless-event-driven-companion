from pathlib import Path
import copy
import pytest
from careflow.domain import ContractError, strict_json, validate
from careflow.service import process_document
from careflow.store import SQLiteStore

FIXTURES=Path(__file__).resolve().parents[1]/"fixtures/documents"


def first():
    return strict_json((FIXTURES/"01-first.json").read_text())


def pointer(number):
    return {"bucket":"test","key":"incoming/"+str(number)+".json","versionId":str(number)}


def test_complete_six_arrival_story():
    store=SQLiteStore()
    outcomes=[process_document(store,pointer(i),strict_json(p.read_text())) for i,p in enumerate(sorted(FIXTURES.glob("*.json")))]
    assert outcomes==["ACCEPTED","ACCEPTED","DUPLICATE","REJECTED","UPDATED","STALE"]
    states=store.list_prefix("REF#")
    assert len(states)==2
    assert next(s for s in states if s["referralId"]=="R1001")["revision"]==2
    assert len(store.list_prefix("RECEIPT#"))==6
    assert len(store.list_prefix("OUTBOX#"))==4


def test_redelivery_after_commit_does_not_duplicate_outbox():
    store=SQLiteStore()
    assert process_document(store,pointer(1),first())=="ACCEPTED"
    assert process_document(store,pointer(1),first())=="REDELIVERY"
    assert len(store.list_prefix("OUTBOX#"))==1


def test_conflicting_revision_preserves_accepted_state():
    store=SQLiteStore()
    process_document(store,pointer(1),first())
    changed=dict(first(),service="cardiology")
    assert process_document(store,pointer(2),changed)=="CONFLICT"
    assert store.get("REF#T01#R1001")["service"]=="physiotherapy"
    assert len(store.list_prefix("OUTBOX#"))==2


def test_tenants_cannot_overwrite_each_other():
    store=SQLiteStore()
    process_document(store,pointer(1),first())
    process_document(store,pointer(2),dict(first(),tenantId="T02"))
    assert len(store.list_prefix("REF#"))==2


def test_later_ingress_time_does_not_make_same_source_content_conflict():
    store=SQLiteStore()
    process_document(store,pointer(1),first())
    later=dict(first(),receivedAt="2026-01-05T11:00:00Z")
    assert process_document(store,pointer(2),later)=="DUPLICATE"


def test_transaction_rolls_back_receipt_when_outbox_insert_fails():
    store=SQLiteStore()
    store.db.execute("CREATE TRIGGER reject_outbox BEFORE INSERT ON items WHEN NEW.pk LIKE 'OUTBOX#%' BEGIN SELECT RAISE(ABORT,'simulated failure'); END")
    with pytest.raises(Exception,match="simulated failure"):
        process_document(store,pointer(1),first())
    assert store.list_prefix("RECEIPT#")==[]
    assert store.list_prefix("REF#")==[]


@pytest.mark.parametrize("raw",['{"x":1,"x":2}','{"n":NaN}','{bad'])
def test_ambiguous_json_is_rejected(raw):
    with pytest.raises(ContractError): strict_json(raw)


@pytest.mark.parametrize("revision",[True,0,-1,1.5,"1"])
def test_revision_requires_positive_integer(revision):
    with pytest.raises(ContractError):validate(dict(first(),revision=revision))
