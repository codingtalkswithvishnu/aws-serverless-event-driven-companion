# Read the actual records through one arrival

From the companion root, run `uv run --frozen python tools/walkthrough.py --arrival 1`.
The command executes the real domain, service, SQLite commit and relay. Only the
publisher is controlled. It prints synthetic data, not a captured live AWS run.
Omit `--arrival` for the full seven-arrival trace.

Follow `object` into `correlationId`. `process_document` in `service.py` hashes the
exact pointer and reads RECEIPT# plus that digest. On the first run no receipt or
current state exists. `validate` checks the document contract; `decide` returns
ACCEPTED, the new state and ReferralAccepted as the event type.

`make_outbox` derives eventId from the arrival digest and event type. The event
keeps the pointer and correlationId, and accepted transitions add tenant, referral,
revision and service. A rejection has a reason but must not invent accepted state.

`SQLiteStore.commit` opens one transaction. Receipt insertion records arrival;
the conditional state change protects the observed revision; outbox insertion
preserves the publication obligation. The `after` object is read only after the
transaction returns. Three separate stores would not have this atomic guarantee.

The walkthrough serializes each newly committed outbox item in the actual DynamoDB
stream attribute format and passes it into `relay_batch`. The controlled client's
request appears under `putEventsRequests`: Source and DetailType are SDK fields,
while Detail is a JSON string. A real EventBridge delivery adds its own transport
envelope; the walkthrough does not fabricate an AWS-issued envelope or delivery.

Compare arrival 3, which produces a receipt but no new transition; arrival 4,
which records REJECTED without another accepted referral; arrival 5, which makes
R1001 revision 2 current; and arrival 6, which retains that state after an older
snapshot. Arrival 7 repeats the exact first pointer. It returns REDELIVERY and
changes no local items. The original event's identity survives a relay retry even
when AWS assigns another transport ID.

Read the corresponding request builder in `DynamoStore.commit`. It serializes
the same item roles but uses conditional transaction Put elements; the state Put
compares the revision/hash originally read. That is cloud request-construction
evidence. SQLite does not establish DynamoDB concurrency or IAM behavior.
