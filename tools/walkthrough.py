"""Print synthetic evidence from real local decisions and a controlled stream relay."""
from pathlib import Path
import argparse
import copy
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from careflow.domain import digest, strict_json
from careflow.handlers import relay_batch
from careflow.service import process_document
from careflow.store import SQLiteStore


def trace():
    from boto3.dynamodb.types import TypeSerializer
    serializer = TypeSerializer()
    root = Path(__file__).resolve().parents[1]
    store, results = SQLiteStore(), []
    files = sorted((root / "fixtures/documents").glob("*.json"))
    arrivals = [(p, {"bucket": "synthetic-intake", "key": "incoming/" + p.name, "versionId": "version-" + p.stem}) for p in files]
    arrivals.append(arrivals[0])
    for number, (path, pointer) in enumerate(arrivals, 1):
        before = {prefix: store.list_prefix(prefix) for prefix in ["REF#", "RECEIPT#", "OUTBOX#"]}
        outcome = process_document(store, pointer, strict_json(path.read_text()))
        after = {prefix: store.list_prefix(prefix) for prefix in before}
        old_ids = {item["pk"] for item in before["OUTBOX#"]}
        fresh = [item for item in after["OUTBOX#"] if item["pk"] not in old_ids]
        class Events:
            def __init__(self):
                self.requests = []
            def put_events(self, **request):
                self.requests.append(copy.deepcopy(request))
                return {"FailedEntryCount": 0, "Entries": [{"EventId": "synthetic-transport-" + str(number)}]}
        publisher = Events()
        for item in fresh:
            stream = {"Records": [{"eventName": "INSERT", "dynamodb": {"SequenceNumber": str(number), "NewImage": {key: serializer.serialize(value) for key, value in item.items()}}}]}
            assert relay_batch(stream, publisher, "synthetic-domain") == {"batchItemFailures": []}
        results.append({"arrival": number, "fixture": path.name, "object": pointer, "correlationId": digest(pointer),
                        "outcome": outcome, "before": before, "after": after,
                        "newOutbox": fresh, "putEventsRequests": publisher.requests})
    return {"scope": "Synthetic SQLite state and actual application/relay code; controlled publisher, no AWS calls", "arrivals": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arrival", type=int, choices=range(1, 8))
    args = parser.parse_args()
    report = trace()
    print(json.dumps(report if args.arrival is None else report["arrivals"][args.arrival - 1], indent=2))
