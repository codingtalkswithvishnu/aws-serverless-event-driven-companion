# Recover one deliberately failed synthetic referral

Use a dedicated full baseline stack named `careflow-recovery-lab`, not a shared
environment. Deploy it through the reviewed reference instructions and select
the approved artifact and CloudFormation roles. This drill changes a rule target
or adds a narrowly scoped temporary IAM denial. The operator needs explicit
resource inspection, the selected fault/restore actions, synthetic upload, queue
inspection/send and state-read access. Runtime roles remain ordinary workers.

The helper makes **no AWS calls without --execute**. With that flag, plan reads
the actual resources; fault and restore change only the selected relationship.
Choose a new run ID and a private plan path outside the checkout for each drill.
Set LAB_ACCOUNT, LAB_PROFILE and LAB_REGION to actual approved values.

## Review the resource snapshot

```bash
uv run --frozen python tools/failure_lab.py plan \
  --mode processing --plan /tmp/careflow-processing-plan.json \
  --run-id a1b2c3d4 --profile "$LAB_PROFILE" \
  --account "$LAB_ACCOUNT" --region "$LAB_REGION" --execute
```

Inspect the saved account, Region, stack, role, rule, original target and recovery
destinations. The helper refuses an unexpected active account and a stack without
the `-lab` suffix. The default dedicated name is shown above. Confirm separately
that it is the isolated learning stack you intend to alter.

For every following phase, use this command shape with the **same** plan and
confirmed profile/account/Region. Substitute fault, upload, inspect, restore,
redrive and verify for PHASE in that order:

```bash
uv run --frozen python tools/failure_lab.py PHASE \
  --plan /tmp/careflow-processing-plan.json --profile "$LAB_PROFILE" \
  --account "$LAB_ACCOUNT" --region "$LAB_REGION" --execute
```

## Processing failure

Fault adds a uniquely named inline policy denying only GetObjectVersion for this
lab bucket's incoming prefix. It does not replace the original role policies.
Upload creates a valid synthetic document with a run-specific referral ID and
saves its exact S3 pointer. The worker cannot read it, reports the SQS record for
retry, and eventually its original queue policy sends it to IntakeDLQ.

Inspect waits for that exact pointer in IntakeDLQ, not merely a nonzero queue
count. It keeps a message ID and body digest without deleting the message. With
the baseline's 180-second visibility and five-receive threshold, allow multiple
visibility periods. The default wait is 1,200 seconds; it is bounded and can be
set from 1 to 1,800 seconds. A wait timeout is an investigation result, not proof
of data loss. Run restore even when an earlier inspection fails.

Restore removes only the injected policy after verifying its exact contents.
Redrive checks that denial is absent and sends the single reviewed pointer into
the original intake queue. This is controlled re-enqueue, not a broad SQS message
move task, and it deliberately leaves the DLQ copy for inspection. Verify waits
for the run-specific accepted revision, receipt, outbox and matching business
event ID in both baseline consumer queues.

## Delivery failure

Create a second plan with `--mode delivery`, a different hexadecimal run ID and
another plan path. Execute the same six phases. Fault changes only the planned
S3 rule's target to a run-specific nonexistent queue and bounds that experiment's
delivery retry age. It preserves the transformer and delivery-DLQ configuration.
Upload should reach DeliveryDLQ without a worker receipt.

Inspect matches either the original S3 envelope or its pointer to the saved input.
Restore reinstates the exact original target only if the current target still
matches the injected fault; it refuses to overwrite another edit. Redrive sends
the reviewed pointer directly to intake after restoration. Verify checks the same
authoritative state and consumer facts as the processing drill. Figures 13 and 17
in the book explain why the two failures begin at different boundaries but return
to the same intake obligation.

## Preserve and clean up the evidence

Queue inspection uses zero visibility and does not delete copies. After verify,
inspect the DLQ under your recovery identity, match the exact saved bucket/key/
version and remove only that run's message using its current receipt handle if
your cleanup procedure calls for it. Do not purge a queue. The source receipt
protects another delivery of the same pointer from creating a second transition.

Confirm the injected denial is absent or the original target is restored. Save
the final evidence, delete the isolated stack and explicitly account for its
retained bucket/table. These cloud experiments have not been run by local tests.
Local tests cover account refusal, bounded waits, target preservation, API-entry
failure handling and refusal to overwrite concurrent target changes.


## Queue key access and cleanup

The baseline and storage checkpoint use their own customer-managed key for classic EventBridge queue targets and the delivery DLQ; read QueueKmsKeyArn from the applicable stack outputs. Their function role includes decrypt access, while EventBridge has the documented producer key grant. The approved CloudFormation role also needs key creation/policy-management authority. An operator receiving from an affected queue needs kms:Decrypt on that key; re-enqueue requires the supported kms:GenerateDataKey and kms:Decrypt permissions as well as sqs:SendMessage. Keep these operator grants separate from the runtime role.

The key is retained on stack deletion and incurs its own costs. Keep it available until all encrypted messages, including relevant processing-DLQ evidence, are dealt with. Review remaining resources and encrypted evidence before approved key deletion. No live deployment or KMS integration is established by the local tests.
