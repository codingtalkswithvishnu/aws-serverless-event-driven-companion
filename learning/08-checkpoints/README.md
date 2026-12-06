# Build one responsibility at a time

Keep the completed reference unchanged while trying these independent checkpoints.
Run every command from the companion root. Start with Python 3.13 and the frozen
development install from `learning/01-local/README.md`.

```bash
uv run --frozen python tools/checkpoints.py contract
uv run --frozen python tools/checkpoints.py queue
uv run --frozen python tools/checkpoints.py storage
uv run --frozen python tools/checkpoints.py commit
uv run --frozen python tools/checkpoints.py relay
```

Each command starts cleanly. Contract predicts ACCEPTED but prints `committed:false`.
Queue prints INSPECTED and no failed records. Storage prints VALIDATED and the exact
synthetic version, `sample-version-1`. Commit reports one referral, one receipt and
one outbox event. Relay reports one publication with the stable business event ID.
Storage and relay use controlled SDK clients; commit uses a real SQLite transaction.
These outputs do not establish AWS delivery or cloud permissions.

## Prepare the optional cloud checkpoints

Use an approved sandbox and short-lived profile. Ask its platform owner for a
private artifact bucket in the selected Region, its expected owner account, and
the approved CloudFormation service-role ARN. The owner provisions that bucket
and role through its normal infrastructure process. The role needs resource
creation/update/deletion for the selected checkpoint and scoped runtime-role
passing; the learner needs stack/change-set access, permission to pass the
approved service role and artifact upload access. Runtime roles are supplied by
the templates. CAPABILITY_IAM acknowledges their creation and grants no access.

Set these variables to the actual values supplied by that owner, then verify them:

```bash
export AWS_PROFILE=careflow
export AWS_REGION=us-east-1
export CAREFLOW_EXPECTED_ACCOUNT=111122223333
export CAREFLOW_ARTIFACT_BUCKET=replace-with-approved-artifact-bucket
export CAREFLOW_CF_ROLE=arn:aws:iam::111122223333:role/replace-with-approved-role
aws sts get-caller-identity
aws s3api head-bucket --bucket "$CAREFLOW_ARTIFACT_BUCKET" \
  --expected-bucket-owner "$CAREFLOW_EXPECTED_ACCOUNT"
uv sync --frozen --extra dev --extra infra --extra durable
uv run --frozen python tools/package.py
CAREFLOW_HASH=$(cat artifacts/code-sha256.txt)
aws s3api put-object --bucket "$CAREFLOW_ARTIFACT_BUCKET" \
  --expected-bucket-owner "$CAREFLOW_EXPECTED_ACCOUNT" \
  --key "careflow/$CAREFLOW_HASH.zip" --body artifacts/careflow.zip
```

Replace the illustrative account and role before running cloud commands. Stop if
the identity is unexpected or the bucket check fails. Confirm the bucket's Region
and the target function Region match. These optional commands create billable
resources; local checkpoint commands above create none.

## Queue checkpoint

Generate and lint the independent teaching templates:

```bash
uv run --frozen python infra/checkpoints.py
uv run --frozen cfn-lint infra/checkpoint-queue.json infra/checkpoint-storage.json
aws cloudformation deploy --template-file infra/checkpoint-queue.json \
  --stack-name careflow-queue-checkpoint --capabilities CAPABILITY_IAM \
  --role-arn "$CAREFLOW_CF_ROLE" --parameter-overrides \
  "CodeBucket=$CAREFLOW_ARTIFACT_BUCKET" "CodeKey=careflow/$CAREFLOW_HASH.zip"
uv run --frozen python tools/stack_outputs.py careflow-queue-checkpoint
```

Copy QueueUrl into CAREFLOW_CHECKPOINT_QUEUE and WorkerName into
CAREFLOW_CHECKPOINT_WORKER. Submit the exact synthetic marker:

```bash
aws sqs send-message --queue-url "$CAREFLOW_CHECKPOINT_QUEUE" \
  --message-body '{"kind":"SyntheticCheckpoint","id":"C1"}'
aws logs tail "/aws/lambda/$CAREFLOW_CHECKPOINT_WORKER" --since 10m
```

Look for INSPECTED and the returned SQS message ID. Poll the logs for at most two
minutes rather than uploading repeatedly. If absent, inspect queue age, MappingId
and worker permissions. An unsupported marker returns a failed item and can reach
FailureQueue after the configured receive threshold. No referral is accepted.

## Storage checkpoint

Deploy `infra/checkpoint-storage.json` using the same parameters and role under
`careflow-storage-checkpoint`, then read its outputs. It owns its own bucket,
queue, worker and role; it does not attach resources to the queue checkpoint or
the full baseline. Set CAREFLOW_CHECKPOINT_BUCKET and CAREFLOW_CHECKPOINT_WORKER
from BucketName and WorkerName. Allow S3 integration propagation, then upload:

```bash
aws s3api put-object --bucket "$CAREFLOW_CHECKPOINT_BUCKET" \
  --key incoming/01-first.json --body fixtures/documents/01-first.json \
  --content-type application/json
aws logs tail "/aws/lambda/$CAREFLOW_CHECKPOINT_WORKER" --since 10m
```

Record the returned version. The rule transforms the S3 event into its exact
pointer, and the worker retrieves and validates those bytes. Look for VALIDATED;
there is no accepted-state table or outbox in this checkpoint. Invalid documents
are intentional technical failures in this inspector and can reach its processing
DLQ. The full CareFlow worker instead records readable invalid input as REJECTED.
DeliveryFailureQueue covers the separate EventBridge target-delivery boundary.

## Add the authoritative commit and publication

Return to `learning/02-s3-routing/README.md` to deploy the full reference under a
different stack. Inspect the transaction and outbox as Chapters 10–12 explain.
The local commit and relay checkpoints let you understand those responsibilities
before introducing their cloud dependencies. Never deploy the full template over
one of the small checkpoint stacks or share their queue/bucket identifiers.

## Cleanup

Delete each independent checkpoint stack after inspecting its results. The storage
checkpoint retains its versioned bucket: preserve wanted evidence, then explicitly
remove synthetic versions and delete markers before removing the retained bucket.
Remove unneeded code artifacts under their retention policy. The queue checkpoint
does not retain a bucket. Alarms have no notification action until configured.


## Queue key access and cleanup

The baseline and storage checkpoint use their own customer-managed key for classic EventBridge queue targets and the delivery DLQ; read QueueKmsKeyArn from the applicable stack outputs. Their function role includes decrypt access, while EventBridge has the documented producer key grant. The approved CloudFormation role also needs key creation/policy-management authority. An operator receiving from an affected queue needs kms:Decrypt on that key; re-enqueue requires the supported kms:GenerateDataKey and kms:Decrypt permissions as well as sqs:SendMessage. Keep these operator grants separate from the runtime role.

The key is retained on stack deletion and incurs its own costs. Keep it available until all encrypted messages, including relevant processing-DLQ evidence, are dealt with. Review remaining resources and encrypted evidence before approved key deletion. No live deployment or KMS integration is established by the local tests.
