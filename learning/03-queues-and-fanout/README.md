# Delivery, processing, and recovery

Run from the repository root after the optional baseline. Read stack outputs for
IntakeQueueUrl, IntakeDLQUrl, DeliveryDLQUrl, RelayFailureQueueUrl,
SubscriptionDLQUrl, NotificationQueueUrl and AuditQueueUrl. These represent
different boundaries; no real email or SMS consumer is supplied.

The intake mapping uses batch size 5, maximum concurrency 5, reserved function
concurrency 5, a 30-second function timeout and 180-second visibility. The source
retains four days; recovery queues retain fourteen. Partial failures use SQS
message IDs. The stream relay uses sequence numbers and stable business event IDs.

Inspect CloudWatch alarms and configure an approved notification route. An alarm
without actions can change state without notifying a person. Inspect both delivery
failure and failure-to-reach-recovery metrics in a real operating design.

`tools/replay_outbox.py` performs a bounded administrative scan. Use read inspection
first, with actual table and bus names from outputs:

```bash
uv run --frozen python tools/replay_outbox.py --table "$CAREFLOW_TABLE" \
  --bus "$CAREFLOW_BUS" --limit 10
```

Only after correcting the cause and assessing duplicate consumers, add `--publish`.
The tool does not claim delivery-status tracking; it can republish previously
delivered events. It keeps their business event IDs. Source documents must remain
available under the chosen recovery policy. Stream on-failure SQS messages contain
failure metadata; the retained outbox is the durable publication recovery source.

In an isolated learning stack, temporarily disable the intake mapping, submit a
synthetic object, observe backlog age, then re-enable it and reconcile the result.
Keep the mapping ID and restore action with the experiment. Production failure
injection, external notifications, and broad unrestricted redrive are outside this
exercise. Close the experiment only after the accepted state and consumer evidence
are accounted for, then clean up the learning resources.
