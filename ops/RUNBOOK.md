# Missing or delayed synthetic referral

Establish the account, Region, stack, source pointer and expected business revision.
Begin with the last durable obligation, not only the last visible function error.

If the upload exists but no receipt appears, check bucket integration, rule match,
target-delivery metrics and delivery DLQ, then queue age and mapping state. If a
pointer reached intake, follow correlationId through the saved query and compare
its receipt outcome. Use messageId when parsing failed before a pointer was accepted.

If accepted state/outbox exist without expected consumer evidence, inspect relay
logs, stream mapping lag/failure metadata, and the persisted outbox. Then inspect
domain-rule delivery, SNS subscription DLQ and consumer queue. A queue receive
temporarily hides a message and is not itself a durable delete.

Trace context and application correlation are different. Native S3 arrivals do
not promise one uninterrupted upstream application trace. A queue batch can carry
several origins; use supported per-message spans/links. Replays retain business
event IDs but should have a fresh observed attempt/run. Do not infer missing
business work solely from a sampled-out or expired trace.

If a role or route changed, compare release evidence, CloudFormation events and
CloudTrail management activity. Selected data operations require explicit data
event coverage and may be absent from Event history. Avoid granting an investigator
unrestricted document reads merely to troubleshoot an authorization failure.

Repair the cause, inspect a bounded recovery selection, assess side effects, then
replay under a controlled rate. Reconcile the actual current revision and each
required consumer. Record affected scope, repair, selection, result and remaining
differences. Close only after accepted obligations are accounted for.
