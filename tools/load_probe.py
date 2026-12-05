"""Measure the local serial handler; controlled storage is not a cloud benchmark."""
from pathlib import Path
import argparse
import io
import json
import statistics
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from careflow.domain import strict_json
from careflow.handlers import process_batch
from careflow.store import SQLiteStore


def probe(records=20, delay_ms=0):
    if not 1 <= records <= 1000 or not 0 <= delay_ms <= 50:
        raise ValueError("use 1 to 1000 records and 0 to 50 milliseconds simulated read delay")
    original = strict_json((Path(__file__).resolve().parents[1] / "fixtures/documents/01-first.json").read_text())
    class Objects:
        def get_object(self, **request):
            time.sleep(delay_ms / 1000)
            referral = "R" + request["Key"].split("/")[-1].split(".")[0]
            return {"Body": io.BytesIO(json.dumps(dict(original, referralId=referral)).encode())}
    durations, store = [], SQLiteStore()
    start = time.perf_counter()
    for index in range(records):
        event = {"Records": [{"messageId": str(index), "body": json.dumps({"bucket": "synthetic", "key": f"incoming/{index:05}.json", "versionId": "v1"})}]}
        before = time.perf_counter()
        assert process_batch(event, Objects(), store, "synthetic") == {"batchItemFailures": []}
        durations.append((time.perf_counter() - before) * 1000)
    elapsed = time.perf_counter() - start
    cuts = statistics.quantiles(durations, n=100, method="inclusive") if len(durations) > 1 else [durations[0]] * 99
    return {"scope": "Local serial SQLite and controlled object client; not AWS throughput or latency", "records": records,
            "durationSeconds": elapsed, "recordsPerSecond": records / elapsed, "p95Milliseconds": cuts[94], "p99Milliseconds": cuts[98],
            "referrals": len(store.list_prefix("REF#")), "outboxEvents": len(store.list_prefix("OUTBOX#"))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", type=int, default=20)
    parser.add_argument("--read-delay-ms", type=float, default=0)
    args = parser.parse_args()
    print(json.dumps(probe(args.records, args.read_delay_ms), indent=2))
