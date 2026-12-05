"""Submit, poll and complete independent validation jobs through real local commits."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from careflow.operations import submit, read_status, run_job
from careflow.store import SQLiteStore


def demo():
    store = SQLiteStore()
    document = json.loads((Path(__file__).resolve().parents[1] / "fixtures/documents/01-first.json").read_text())
    result = []
    for index, mode in enumerate(["success", "rejection", "failure"]):
        value = dict(document, service="unsupported") if mode == "rejection" else document
        item = submit(store, "T01", "request-" + str(index), value)
        before = read_status(store, "T01", item["operationId"])
        if mode == "failure":
            def broken(value):
                raise RuntimeError("controlled validator failure")
            run_job(store, "T01", item["operationId"], processor=broken)
        else:
            run_job(store, "T01", item["operationId"])
        result.append({"case": mode, "before": before, "after": read_status(store, "T01", item["operationId"])})
    return result


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
