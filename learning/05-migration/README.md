# Architecture and migration exercises

These are decision-record exercises, not migration scripts executed against an
existing hospital system. Use synthetic identifiers and an approved source model.

For a greenfield slice, state the first accepted outcome and refusal cases, run
the local checks, then complete one deployed intake path before adding consumers.
Record the input contract, current-state invariant, failure owner and evidence.

For brownfield adoption, identify the existing authoritative write, supported
outbox/CDC/export route, source identity and revision. Specify the consistent
snapshot/change boundary, retained overlap, reconciliation categories, lag
objective, shadow result and behavior when the source is unavailable.

For monolith extraction, identify the capability's invariant and data owner,
capture existing behavior, create a supported facade, isolate shadow side effects,
and define one write owner for each cohort. Include stale-worker fencing,
in-flight workflows, queued commands, external idempotency keys, compatible rollback
and the evidence required to retire the old path.

For Kafka/MSK, inspect `fixtures/kafka-event.json`. Its record encoding, partition,
offset and consumer-group assumptions differ from SQS. Define topic key, retention,
consumer group, starting position, lag objective and side-effect-safe replay. No
Kafka broker, network or MSK cluster is deployed by this repository.

For FHIR, inspect `fixtures/service-request.json` and `careflow/fhir_adapter.py`.
The adapter handles a narrow active-order subset, uses trusted integration tenant,
source revision and ingress time, and refuses cancellation without a separate
contract. It is not a full FHIR/profile/terminology validator. HL7 v2/MLLP reception
belongs in an appropriate integration engine or supported receiver boundary.
