"""Observe real local task/inbox commits and safe redelivery after a lost response."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from careflow.domain import strict_json
from careflow.service import process_document
from careflow.store import SQLiteStore
from careflow.task_consumer import consume


def demo():
    producer, consumer = SQLiteStore(), SQLiteStore()
    document = strict_json((Path(__file__).resolve().parents[1] / "fixtures/documents/01-first.json").read_text())
    process_document(producer, {"bucket": "synthetic", "key": "incoming/first.json", "versionId": "v1"}, document)
    outbox = producer.list_prefix("OUTBOX#")[0]
    event = {"source": "careflow.intake", "detail-type": outbox["eventType"], "detail": outbox["detail"]}
    outcomes = [consume(consumer, event), consume(consumer, event)]
    return {"outcomes": outcomes, "tasks": consumer.list_prefix("TASK#"), "inbox": consumer.list_prefix("INBOX#")}


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
