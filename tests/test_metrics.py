import datetime
import io
import json
from careflow.handlers import process_batch
from careflow.store import SQLiteStore
from test_domain import first


def test_partial_failure_emits_record_outcomes_even_when_handler_returns_normally(caplog):
    class Objects:
        def get_object(self, **kwargs):
            if "bad" in kwargs["Key"]:
                raise RuntimeError("temporary read failure")
            return {"Body": io.BytesIO(json.dumps(first()).encode()), "LastModified": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=2)}
    event = {"Records": [{"messageId": key, "body": json.dumps({"bucket": "allowed", "key": "incoming/" + key, "versionId": "v1"})} for key in ["good", "bad"]]}
    result = process_batch(event, Objects(), SQLiteStore(), "allowed")
    assert result == {"batchItemFailures": [{"itemIdentifier": "bad"}]}
    metrics = [json.loads(r.message) for r in caplog.records if r.name == "careflow.metrics"]
    assert sum(x["Attempts"] for x in metrics) == 2
    assert sum(x["CompletedRecords"] for x in metrics) == 1
    assert sum(x["RetryRecords"] for x in metrics) == 1
    assert metrics[0]["ObjectToDecisionMilliseconds"] >= 2000
    assert "ObjectToDecisionMilliseconds" not in metrics[1]
    assert metrics[0]["_aws"]["CloudWatchMetrics"][0]["Dimensions"] == [["Stack", "Stage"]]
    assert first()["documentText"] not in json.dumps(metrics)


def test_lambda_emits_a_plain_json_log_event_for_emf_extraction(monkeypatch, capsys):
    from careflow.metrics import emit
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "synthetic-test")
    monkeypatch.setenv("METRIC_STACK", "careflow-qa")
    emit("intake", "RETRY", 5)
    entry = json.loads(capsys.readouterr().out)
    assert entry["Stack"] == "careflow-qa" and entry["RetryRecords"] == 1
    assert entry["_aws"]["CloudWatchMetrics"][0]["Namespace"] == "CareFlow/Work"
