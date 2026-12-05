# Submit and poll an asynchronous validation job

This optional example validates a synthetic document in the background. SUCCEEDED
means the validation job completed; it does not mean the full intake accepted a
referral, a review finished or a person was contacted. The original upload and
accepted-state API remains unchanged.

Run `uv run --frozen python tools/operation_demo.py` from the companion root.
Each case first prints PENDING, then SUCCEEDED, REJECTED or FAILED. The store uses
real SQLite transactions. The worker's validator is pure and has no external
effects. FAILED represents two failed pure-validator attempts under this example's
bounded policy. A technical queue or database outage leaves work retrying/PENDING;
it is not automatically a terminal job result.

## Read the durable boundaries

POST commits a request receipt, PENDING operation and JOB_OUTBOX together. A retry
with the same idempotency key and content returns the same operation. Changing
content under that key returns a conflict. Polling reads only; it does not invoke
the validator or issue another job.

The dispatcher reads inserted JOB_OUTBOX stream items and sends the stable
operation/tenant identity to its own queue. Repeated dispatch is safe because the
worker reads terminal state before repeating validation. Result state and its
JOB_RESULT receipt commit atomically. A crash after that commit can redeliver
without another result. The output omits the original document after completion.

## Optional AWS exercise

Rebuild/upload the current Linux runtime ZIP. Generate templates using
`uv run --frozen python infra/extensions.py`, then deploy infra/operations.json
under its own stack with CodeBucket and CodeKey through the approved artifact and
CloudFormation role route. It creates an independent table/stream, API, dispatcher,
queue and worker. It does not replace the baseline API or reuse its intake queue.

The HTTP routes use IAM authorization for one trusted T01 sandbox tenant. The API
role's table access is limited to that tenant's operation/request/dispatch keys.
The worker has its own queue and table actions; the dispatcher has stream reads,
the documented stream-listing wildcard and sends to its queue/failure destination.
API Gateway receives a source-scoped function invocation grant. User-level tenant
identity beyond this sandbox is a separate authorization exercise.

Set CAREFLOW_OPERATION_API from ApiUrl and sign a request using a caller permitted
to invoke this API:

```bash
uv run --frozen python tools/api_request.py POST \
  "$CAREFLOW_OPERATION_API/operations" --region "$AWS_REGION" \
  --body-file fixtures/documents/01-first.json --idempotency-key request-001
```

Expect HTTP 202, operationId, a Location header and Retry-After. Copy the returned
ID into CAREFLOW_OPERATION_ID, then read status:

```bash
uv run --frozen python tools/api_request.py GET \
  "$CAREFLOW_OPERATION_API/operations/$CAREFLOW_OPERATION_ID" --region "$AWS_REGION"
```

Poll at a sensible interval, using the response guidance rather than uploading
again. To exercise REJECTED, submit an owned copy with an unsupported service and
a new idempotency key. Local tests exercise FAILED with a deliberately broken
pure validator; the supplied cloud validator normally returns success/rejection.
Do not induce a live outage and assume every job should immediately become FAILED.

The processing DLQ and stream on-failure destination protect separate boundaries.
The latter retains metadata; JOB_OUTBOX remains a retained recovery source. For
controlled dispatch recovery, re-enqueue only the reviewed operation/tenant pair
after the cause is repaired. A complete operating service needs a reconciliation
process for jobs pending beyond their objective, with approved terminal/expiry
rules. Delete the optional stack and explicitly account for its retained table.
