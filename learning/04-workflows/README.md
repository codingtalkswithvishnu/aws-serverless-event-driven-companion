# Durable coordination checkpoints

Run commands from the companion root. The baseline does not deploy these optional
workflows. `infra/review-workflow.yaml` creates a Standard state machine and queue.
It sends a task token and suspends, then completes on callback or fails on timeout.
It does not change the intake table or validate a clinical decision.

```bash
aws cloudformation deploy --template-file infra/review-workflow.yaml \
  --stack-name careflow-review --capabilities CAPABILITY_IAM
uv run --frozen python tools/stack_outputs.py careflow-review
```

Use the actual WorkflowArn output to set CAREFLOW_WORKFLOW_ARN, then start a run:

```bash
aws stepfunctions start-execution --state-machine-arn "$CAREFLOW_WORKFLOW_ARN" \
  --input '{"referralId":"R1001","revision":2}'
```

Receive its task from the actual ReviewQueueUrl through an authorized identity.
Protect the task token as a sensitive capability. To demonstrate callback in a
controlled terminal, set CAREFLOW_TASK_TOKEN without placing it in shell history
or ordinary logs, then invoke the documented callback API:

```bash
aws stepfunctions send-task-success --task-token "$CAREFLOW_TASK_TOKEN" \
  --task-output '{"administrativeReview":"completed-for-synthetic-test"}'
```

The test identity needs narrowly managed callback permissions under the service's
supported resource model. A real reviewer backend must verify user, tenant,
expected revision, open task, deadline and allowed decision before this operation.
The API callback alone supplies none of that product authorization. Delete the
optional stack after preserving wanted execution evidence.

`durable_example.py` uses the locked Lambda Durable Execution SDK. It checkpoints a
prepare step, waits ten seconds, and returns REVIEW_REMINDER_DUE. The official local
runner in `tests/test_durable.py` checks its STEP, WAIT and successful result without
AWS calls. It is not a deployed durable function. Deployment
requires durable execution enabled when the function is created, SDK packaging,
appropriate runtime permissions and a qualified-version invocation strategy.

Pipes and Scheduler are design exercises: name the source acknowledgement,
enrichment contract, target identity, current-revision check, retry boundary and
recovery owner before creating them. No Pipe, schedule or partner API is deployed
by the supplied baseline.
