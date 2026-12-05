import json
import runpy
from pathlib import Path


def test_trace_connects_real_records_to_publication_without_inventing_transitions():
    module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/walkthrough.py"))
    report = module["trace"]()
    arrivals = report["arrivals"]
    assert [x["outcome"] for x in arrivals] == ["ACCEPTED", "ACCEPTED", "DUPLICATE", "REJECTED", "UPDATED", "STALE", "REDELIVERY"]
    assert [len(x["newOutbox"]) for x in arrivals] == [1, 1, 0, 1, 1, 0, 0]
    first, rejected, updated, repeated = arrivals[0], arrivals[3], arrivals[4], arrivals[-1]
    assert first["before"] == {"REF#": [], "RECEIPT#": [], "OUTBOX#": []}
    assert first["after"]["RECEIPT#"][0]["pk"] == "RECEIPT#" + first["correlationId"]
    detail = json.loads(first["putEventsRequests"][0]["Entries"][0]["Detail"])
    assert detail == first["newOutbox"][0]["detail"]
    assert detail["correlationId"] == first["correlationId"]
    assert len(rejected["before"]["REF#"]) == len(rejected["after"]["REF#"]) == 2
    assert rejected["newOutbox"][0]["eventType"] == "ReferralRejected"
    assert next(x for x in updated["after"]["REF#"] if x["referralId"] == "R1001")["revision"] == 2
    assert repeated["before"] == repeated["after"]
    assert not repeated["putEventsRequests"]
