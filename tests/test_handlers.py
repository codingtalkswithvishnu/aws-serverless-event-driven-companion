import io,json
import pytest
from boto3.dynamodb.types import TypeSerializer
from careflow.handlers import parse_pointer, process_batch, relay_batch
from careflow.domain import ContractError
from careflow.store import SQLiteStore, DynamoStore
from test_domain import first


class S3:
    def __init__(self):self.requests=[]
    def get_object(self,**kwargs):
        self.requests.append(kwargs)
        if kwargs["Key"]=="incoming/fail.json":raise RuntimeError("temporary S3 failure")
        return {"Body":io.BytesIO(json.dumps(first()).encode())}


def test_partial_batch_retries_only_failed_message_and_reads_exact_version():
    s3=S3();store=SQLiteStore()
    event={"Records":[{"messageId":str(i),"body":json.dumps({"bucket":"allowed","key":key,"versionId":"v1"})}
                      for i,key in enumerate(["incoming/ok.json","incoming/fail.json"])]}
    assert process_batch(event,s3,store,"allowed")=={"batchItemFailures":[{"itemIdentifier":"1"}]}
    assert s3.requests[0]["VersionId"]=="v1"
    assert len(store.list_prefix("REF#"))==1


def test_readable_invalid_json_is_rejected_without_retrying_the_message():
    class InvalidS3:
        def get_object(self, **kwargs):
            return {"Body": io.BytesIO(b'{"revision":1,"revision":2}')}
    store = SQLiteStore()
    event = {"Records": [{"messageId": "invalid", "body": json.dumps({
        "bucket": "allowed", "key": "incoming/invalid.json", "versionId": "v1"})}]}
    assert process_batch(event, InvalidS3(), store, "allowed") == {"batchItemFailures": []}
    assert store.list_prefix("REF#") == []
    assert store.list_prefix("RECEIPT#")[0]["outcome"] == "REJECTED"
    assert store.list_prefix("OUTBOX#")[0]["eventType"] == "ReferralRejected"


def test_failed_read_can_recover_then_redeliver_without_another_business_effect():
    class RecoveringS3:
        def __init__(self):
            self.calls = 0
        def get_object(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary object read failure")
            return {"Body": io.BytesIO(json.dumps(first()).encode())}
    store, s3 = SQLiteStore(), RecoveringS3()
    event = {"Records": [{"messageId": "retry-me", "body": json.dumps({
        "bucket": "allowed", "key": "incoming/ok.json", "versionId": "v1"})}]}
    assert process_batch(event, s3, store, "allowed") == {
        "batchItemFailures": [{"itemIdentifier": "retry-me"}]}
    assert store.list_prefix("RECEIPT#") == []
    assert process_batch(event, s3, store, "allowed") == {"batchItemFailures": []}
    assert process_batch(event, s3, store, "allowed") == {"batchItemFailures": []}
    assert len(store.list_prefix("REF#")) == 1
    assert len(store.list_prefix("RECEIPT#")) == 1
    assert len(store.list_prefix("OUTBOX#")) == 1


def test_logs_connect_to_outbox_without_copying_document(caplog):
    store=SQLiteStore();s3=S3()
    event={"Records":[{"messageId":"delivery-1","body":json.dumps({"bucket":"allowed","key":"incoming/ok.json","versionId":"v1"})}]}
    process_batch(event,s3,store,"allowed",request_id="invoke-1")
    records=[json.loads(r.message) for r in caplog.records if r.name=="careflow.handlers"]
    assert records[0]["correlationId"]==store.list_prefix("OUTBOX#")[0]["detail"]["correlationId"]
    assert records[0]["requestId"]=="invoke-1"
    assert first()["documentText"] not in caplog.text


@pytest.mark.parametrize("pointer",[
    {"bucket":"other","key":"incoming/a","versionId":"1"},
    {"bucket":"allowed","key":"output/a","versionId":"1"},
    {"bucket":"allowed","key":"incoming/a","versionId":"null"},
    {"bucket":"allowed","key":"incoming/a"}])
def test_pointer_boundary(pointer):
    with pytest.raises(ContractError):parse_pointer(json.dumps(pointer),"allowed")


def stream_record(sequence,event_id="a" * 64):
    serializer=TypeSerializer()
    from careflow.domain import digest, decide, make_outbox
    pointer = {"bucket": "allowed", "key": "incoming/first.json", "versionId": "v1"}
    item = make_outbox(digest(pointer), decide(first(), None), first(), pointer)
    item["detail"]["eventId"] = event_id
    return {"eventName":"INSERT","dynamodb":{"SequenceNumber":str(sequence),"NewImage":{k:serializer.serialize(v) for k,v in item.items()}}}


class Events:
    def __init__(self,fail=False):self.calls=[];self.fail=fail
    def put_events(self,**kwargs):
        self.calls.append(kwargs)
        return {"FailedEntryCount":1 if self.fail else 0,"Entries":[{"ErrorCode":"InternalFailure"} if self.fail else {"EventId":"transport-id"}]}


def test_publish_failure_returns_stream_sequence_number():
    client=Events(fail=True)
    assert relay_batch({"Records":[stream_record(101)]},client,"domain")=={"batchItemFailures":[{"itemIdentifier":"101"}]}


def test_relay_replay_keeps_business_event_id():
    client=Events()
    record=stream_record(101)
    relay_batch({"Records":[record]},client,"domain")
    relay_batch({"Records":[record]},client,"domain")
    assert len(client.calls)==2
    assert [json.loads(c["Entries"][0]["Detail"])["eventId"] for c in client.calls]==["a" * 64,"a" * 64]


def test_dynamo_transaction_has_atomic_receipt_state_outbox_and_version_guard():
    class Client:
        def transact_write_items(self,**kwargs):self.request=kwargs
    client=Client();store=DynamoStore(client,"state")
    previous={"revision":1,"payloadHash":"old"}
    store.commit({"pk":"receipt"},{"pk":"outbox"},{"pk":"state","revision":2,"payloadHash":"new"},previous)
    items=client.request["TransactItems"]
    assert len(items)==3
    assert items[2]["Put"]["ConditionExpression"]=="#r = :r AND payloadHash = :h"
    assert items[2]["Put"]["ExpressionAttributeValues"][":r"]=={"N":"1"}
