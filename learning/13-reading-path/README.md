# A route from first input to owned recovery

Work from the companion root after frozen dependency setup. All commands below
are local and use synthetic data. AWS exercises are separately identified in the
linked learning folders; they require the approved account and deployment route.

| Milestone | Reading | Command or instructions | Expected evidence |
| --- | --- | --- | --- |
| Understand and inspect | Chapters 1–4, 7 | `uv run --frozen python tools/checkpoints.py contract` and `storage` | ACCEPTED with committed false; VALIDATED exact-version read |
| Own a durable decision | Chapters 5–6, 8–12 | `uv run --frozen python tools/walkthrough.py` | Receipt/state/outbox changes; no extra outbox on exact redelivery |
| Enforce a contract | Chapters 2, 8–9, 24 | `uv run --frozen python tools/check_contracts.py` | Historical/additive events pass; wrong types/versions fail |
| Operate and recover | Chapters 23–26, 28, 31 | learning/10-failure-labs, its REPLAY.md and learning/07-operations-and-cost/RECORD_ALERTS.md | Reviewed target, restored cause, bounded selected recovery and reconciled result |
| Add one consumer | Chapters 11, 17, 19 | `uv run --frozen python tools/task_demo.py` | CREATED then REDELIVERY; one task and inbox receipt |
| Expose progress | Chapters 5, 20 | `uv run --frozen python tools/operation_demo.py` | PENDING then SUCCEEDED/REJECTED/FAILED for separate jobs |
| Bound access and lifetime | Chapters 4, 16–17, 28 | `uv run --frozen pytest -q tests/test_authorization.py tests/test_lifecycle.py` | Allowed/refused scope, cancellation race, retirement and closed-task protection |

For the first route, complete the first four rows, with local checks before an
optional cloud experiment. The remaining rows add independently owned optional
extensions. Return to coordination, standards, streams and migration in Chapters
13–22, hosting alternatives in 27, and AI/case-derived lessons in 29–30 when their
requirements become relevant. Chapter numbers here follow the published order;
source filenames differ after Chapter 25 because cost and alternatives were added.

## Predict first

1. A commit succeeds but its queue acknowledgement is lost. Is another outbox row needed?
2. An S3 key is overwritten after notification. Which content should the worker read?
3. A historical event gains an optional field. Must the consumer fail?
4. A replay receives a new transport ID. Does that authorize another task?
5. A newer business event arrives after task closure. Should it reopen the task?
6. The queue is empty. Is every intended business result complete?

Write your answers before running the linked exercise. Compare actual records,
not just the process exit code. You can explain the milestone when you can identify
its durable state, the owner of incomplete work and a meaningful refusal case.

## Compare your reasoning

1. No. The same input receipt returns REDELIVERY without another decision/outbox.
2. The version named in the pointer, not the latest object at that key.
3. Not under this schema's additive-field policy. A wrong type or unsupported schema version still fails.
4. No. Business event identity, not the new transport ID, protects the task effect.
5. No under the demonstrated lifecycle policy. It records SUPPRESSED; reopening requires a separate authorized workflow.
6. No. Rejection, retained outboxes, delivery failures and pending operation status have different owners and reconciliation evidence.

These are scoped application guarantees. They do not establish exactly-once
remote side effects, live cloud performance or a completed clinical workflow.
