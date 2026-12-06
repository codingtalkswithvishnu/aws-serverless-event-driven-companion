# Optional S3-to-intake deployment

Run from the repository root. Prerequisites are the local checkpoint, approved
short-lived AWS credentials, AWS CLI, Python 3.13, uv, Node.js 22, a sandbox account,
and an approved same-Region private artifact bucket. These commands create AWS
resources and may incur charges. Review templates and policies before execution.

Set the environment variables in your shell to actual approved values. The example
Region is `us-east-1`. An artifact bucket must already exist; it is separate from
the intake bucket created by the stack.

```bash
export AWS_PROFILE=careflow
export AWS_REGION=us-east-1
aws sts get-caller-identity
uv sync --frozen --extra dev --extra infra --extra durable
uv run --frozen pytest -q
uv run --frozen python infra/app.py
uv run --frozen cfn-lint infra/cloudformation.json
uv run --frozen python tools/package.py
CAREFLOW_HASH=$(cat artifacts/code-sha256.txt)
aws s3 cp artifacts/careflow.zip "s3://$CAREFLOW_ARTIFACT_BUCKET/careflow/$CAREFLOW_HASH.zip"
aws cloudformation deploy --template-file infra/cloudformation.json \
  --stack-name careflow-learning --capabilities CAPABILITY_IAM \
  --parameter-overrides "CodeBucket=$CAREFLOW_ARTIFACT_BUCKET" \
  "CodeKey=careflow/$CAREFLOW_HASH.zip"
uv run --frozen python tools/stack_outputs.py careflow-learning
```

For updates, use the team's change-set review process before executing changes.
Save stack outputs in a local file if useful, outside Git. Set `CAREFLOW_INTAKE_BUCKET`
and `CAREFLOW_TABLE` to the actual `BucketName` and `TableName` outputs. After the
bucket integration has propagated, submit one fresh synthetic object:

```bash
aws s3api put-object --bucket "$CAREFLOW_INTAKE_BUCKET" \
  --key incoming/01-first.json --body fixtures/documents/01-first.json \
  --content-type application/json
aws dynamodb get-item --table-name "$CAREFLOW_TABLE" \
  --key '{"pk":{"S":"REF#T01#R1001"}}' --consistent-read
```

Record the returned S3 VersionId. Query after the asynchronous worker has completed;
the expected current item is revision 1, service physiotherapy, READY_FOR_REVIEW.
Inspect the intake/relay logs, receipt/outbox items, and audit/notification messages.
Use `aws sqs receive-message --queue-url` with the actual queue output and understand
that receiving hides messages temporarily. Inspection does not delete them unless
you explicitly use `delete-message` with the received handle.

For the six ordered outcomes, submit one file and wait for its checkpoint before
the next. For a race test, submit together and assert final revisions rather than
the same intermediate event count. Standard SQS and classic EventBridge do not
promise the fixture's teaching order.

If no result appears, inspect upload/version, bucket integration, rule match,
target delivery and policy, queue depth, mapping state, then worker logs. Do not
repeatedly upload unrelated copies while the missing boundary is unknown.

The optional API deploys `infra/api.yaml` with CodeBucket, CodeKey, IntakeBucket and
TableName from the baseline. It creates billable resources under another stack.
Its callers need `execute-api:Invoke` on the permitted methods and API ARN. Use:

```bash
uv run --frozen python tools/api_request.py POST "$CAREFLOW_API_URL/uploads" --region "$AWS_REGION"
uv run --frozen python tools/api_request.py GET "$CAREFLOW_API_URL/referrals/R1001" --region "$AWS_REGION"
```

Set CAREFLOW_API_URL to the optional stack's actual ApiUrl output. The returned
uploadUrl can receive the JSON bytes with content type application/json. Protect
it as a short-lived capability. A successful URL request is not referral acceptance.

Cleanup deletes optional stacks, then the baseline, while retaining its input
bucket and state table by design. Preserve wanted evidence and explicitly delete
retained synthetic object versions/delete markers, bucket and table under your
approved procedure. Remove unneeded artifact versions and check billing/inventory.


## Queue key access and cleanup

The baseline and storage checkpoint use their own customer-managed key for classic EventBridge queue targets and the delivery DLQ; read QueueKmsKeyArn from the applicable stack outputs. Their function role includes decrypt access, while EventBridge has the documented producer key grant. The approved CloudFormation role also needs key creation/policy-management authority. An operator receiving from an affected queue needs kms:Decrypt on that key; re-enqueue requires the supported kms:GenerateDataKey and kms:Decrypt permissions as well as sqs:SendMessage. Keep these operator grants separate from the runtime role.

The key is retained on stack deletion and incurs its own costs. Keep it available until all encrypted messages, including relevant processing-DLQ evidence, are dealt with. Review remaining resources and encrypted evidence before approved key deletion. No live deployment or KMS integration is established by the local tests.
