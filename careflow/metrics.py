"""Bounded EMF dimensions; business reconciliation remains separate from telemetry."""
import json
import logging
import math
import os
import time

LOG = logging.getLogger(__name__)
LOG.setLevel(logging.INFO)


def emit(stage, outcome, duration_ms, *, object_delay_ms=None):
    if stage not in {"intake", "relay", "task"}:
        return
    values = {"Attempts": 1, "CompletedRecords": int(outcome != "RETRY"), "RetryRecords": int(outcome == "RETRY"),
              "AcceptedTransitions": int(outcome in {"ACCEPTED", "UPDATED"}), "BusinessRejections": int(outcome == "REJECTED"),
              "ProcessingMilliseconds": max(0, duration_ms)}
    if object_delay_ms is not None and math.isfinite(object_delay_ms) and object_delay_ms >= 0 and outcome != "REDELIVERY":
        values["ObjectToDecisionMilliseconds"] = object_delay_ms
    metrics = [{"Name": name, "Unit": "Milliseconds" if name.endswith("Milliseconds") else "Count"} for name in values]
    entry = {"_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{"Namespace": "CareFlow/Work", "Dimensions": [["Stack", "Stage"]], "Metrics": metrics}]},
             "Stack": os.environ.get("METRIC_STACK", "local"), "Stage": stage, **values}
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        print(json.dumps(entry), flush=True)
    else:
        LOG.info(json.dumps(entry))
