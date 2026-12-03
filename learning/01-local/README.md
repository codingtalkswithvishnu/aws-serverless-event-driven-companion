# First complete checkpoint

A referral is a request for another team to review someone for a service. These
fixtures use invented IDs and administrative text. No medical knowledge is needed.
Run all commands from the repository root, not this subfolder.

```bash
uv sync --frozen --extra dev
uv run --frozen python tools/local_demo.py
uv run --frozen pytest -q
```

The six filenames define the teaching order. The outcomes are ACCEPTED, ACCEPTED,
DUPLICATE, REJECTED, UPDATED and STALE. The final line contains `outboxEvents: 4`,
`receipts: 6`, `referrals: 2`, and R1001/R1002 revisions 2/1. Each run starts with an
in-memory database and needs no cleanup beyond closing the process.

Read `careflow/domain.py`, `service.py`, and `store.py` in that order. An exact
storage-pointer receipt detects redelivery. A business revision and semantic
payload hash detect duplicate, stale, and conflicting source content. The hash
excludes ingress `receivedAt`. SQLite commits receipt/state/outbox atomically.

Inspect the failed-outbox regression: no state or receipt survives the deliberate
transaction failure. Then inspect the same-revision conflict and later-ingress
regressions. Keep the reference fixtures unchanged; experiment in your own copy.
If setup fails, check Python 3.13 and the frozen dependency install before adding
AWS. Local success does not prove cloud delivery or IAM behavior.
