"""Run one local checkpoint; AWS boundaries use controlled clients, not network calls."""
from pathlib import Path
import argparse
import io
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from careflow.checkpoint_worker import inspect_batch
from careflow.domain import decide, strict_json
from careflow.handlers import relay_batch
from careflow.service import process_document
from careflow.store import SQLiteStore

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("contract", "queue", "storage", "commit", "relay")


def run(stage):
    document = strict_json((ROOT / "fixtures/documents/01-first.json").read_text())
    pointer = {"bucket": "synthetic-intake", "key": "incoming/01-first.json", "versionId": "sample-version-1"}
    if stage == "contract":
        return {"checkpoint": stage, "decision": decide(document, None).outcome, "committed": False}
    if stage == "queue":
        response, outcomes = inspect_batch({"Records": [{"messageId": "C1", "body": json.dumps({"kind": "SyntheticCheckpoint", "id": "C1"})}]})
        return {"checkpoint": stage, "outcomes": outcomes, **response}
    if stage == "storage":
        class Objects:
            def get_object(self, **request):
                assert request == {"Bucket": pointer["bucket"], "Key": pointer["key"], "VersionId": pointer["versionId"]}
                return {"Body": io.BytesIO(json.dumps(document).encode())}
        response, outcomes = inspect_batch({"Records": [{"messageId": "C1", "body": json.dumps(pointer)}]}, s3=Objects(), bucket=pointer["bucket"])
        return {"checkpoint": stage, "outcomes": outcomes, "exactVersion": pointer["versionId"], **response}
    store = SQLiteStore()
    process_document(store, pointer, document)
    if stage == "commit":
        return {"checkpoint": stage, "referrals": len(store.list_prefix("REF#")), "receipts": len(store.list_prefix("RECEIPT#")), "outboxEvents": len(store.list_prefix("OUTBOX#"))}
    if stage != "relay":
        raise ValueError("unknown checkpoint")
    from boto3.dynamodb.types import TypeSerializer
    serializer = TypeSerializer()
    class Events:
        calls = []
        def put_events(self, **request):
            self.calls.append(request)
            return {"FailedEntryCount": 0, "Entries": [{"EventId": "synthetic-transport-id"}]}
    item = store.list_prefix("OUTBOX#")[0]
    record = {"eventName": "INSERT", "dynamodb": {"SequenceNumber": "1", "NewImage": {k: serializer.serialize(v) for k, v in item.items()}}}
    events = Events()
    response = relay_batch({"Records": [record]}, events, "synthetic-domain")
    return {"checkpoint": stage, "publications": len(events.calls), "businessEventId": item["detail"]["eventId"], **response}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    args = parser.parse_args()
    print(json.dumps(run(args.stage), sort_keys=True))
