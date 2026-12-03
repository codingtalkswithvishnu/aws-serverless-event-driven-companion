"""Real local SDK checkpoint/wait runner, without AWS service calls."""
import json,runpy
from pathlib import Path
from aws_durable_execution_sdk_python_testing import DurableFunctionTestRunner


def test_durable_step_wait_and_result():
    sample=runpy.run_path(str(Path(__file__).resolve().parents[1]/"learning/04-workflows/durable_example.py"))
    with DurableFunctionTestRunner(sample["handler"]) as runner:
        result=runner.run(input=json.dumps({"referralId":"R1001"}),execution_timeout=30)
    assert result.status.name=="SUCCEEDED"
    assert json.loads(result.result)=={"referralId":"R1001","status":"REVIEW_REMINDER_DUE"}
    assert [op.operation_type.name for op in result.operations]==["STEP","WAIT"]
