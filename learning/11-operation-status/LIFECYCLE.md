# Cancellation, retirement and late work

Run from the companion root:

```bash
uv run pytest -q tests/test_lifecycle.py
```

The five exercises use real SQLite transactions with synthetic data. They cover cancellation before delivery, cancellation during pure validation, completion winning the race, expiry followed by receipt cleanup and late delivery, and a closed task refusing a newer event. No AWS resources are contacted.

The control functions are `careflow.lifecycle.control_operation` and `close_task`. These are explicit application commands, not HTTP routes. The operation worker rereads terminal state after a conditional-write conflict. Cancellation applies only while PENDING; a committed result cannot be rewritten as cancelled. This is not compensation for remote work. Expiry is an explicit policy decision, not an elapsed-time test or DynamoDB TTL guarantee.

Expiry retains the OP identity, content hash and EXPIRED marker but removes the document and result. Repeated submission with the original key returns the marker. Closed tasks retain their business identity and refuse all event-based reopening. A new authorized reopening workflow is not implemented.

For cloud integration, a control operator would need tenant-scoped GetItem and PutItem transaction access for OP/OP_CONTROL or TASK/TASK_CONTROL on the correct extension table. Those privileges are not added to the public API role. Decide retention with the data owner: keep terminal identities through the supported replay/late-delivery window, then enforce a processing cutoff or retirement registry if identities must be deleted. Never rely on asynchronous TTL deletion to coordinate cancellation. Retained outboxes and backups are also potential replay sources.
