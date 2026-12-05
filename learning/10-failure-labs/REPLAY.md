# Review the exact events before publishing them

The older table/bus/limit inspection command remains available. For a separately
reviewed selection, copy the stable event ID from the retained outbox, set the
actual account/Region and save a new plan outside the checkout:

```bash
uv run --frozen python tools/replay_outbox.py \
  --table "$CAREFLOW_TABLE" --bus "$CAREFLOW_BUS" --limit 10 \
  --event-id "$CAREFLOW_EVENT_ID" --tenant T01 \
  --account "$LAB_ACCOUNT" --region "$LAB_REGION" --profile "$LAB_PROFILE" \
  --save-plan /tmp/careflow-reviewed-replay.json
```

Repeat --event-id for another intended event. The bounded scan refuses a requested
ID it cannot find within the page/selection/tenant bounds. The report records
whether more scan data remains; it does not claim complete reconciliation of an
arbitrarily large table. A tenant filter excludes rejection events that lack
accepted tenant metadata; inspect those under a separately scoped procedure.

Review target account, Region, table, actual bus ARN, event identities, content
and the consumers that current routing will reach. Then publish that saved plan:

```bash
uv run --frozen python tools/replay_outbox.py \
  --from-plan /tmp/careflow-reviewed-replay.json --publish \
  --account "$LAB_ACCOUNT" --region "$LAB_REGION" --profile "$LAB_PROFILE" \
  --events-per-second 1 --results /tmp/careflow-replay-results.jsonl
```

Publication does not rescan. It checks the plan digest, active target, existing
bus identity and every selected retained record before the first publication.
Its digest detects an accidental edit; it is not a signature, permission or
approval system. The operator's role remains the authorization boundary.

Inspection needs Scan and DescribeEventBus. Publishing a reviewed selection also
needs GetItem on the named table for exact record comparison, PutEvents on the
selected bus and the active identity check. Restrict these operator actions
separately from runtime roles. Keep plans/results private because they contain
resource and business metadata.

The rate controls logical publication starts, not every internal SDK retry or
downstream effect. Results retain the business event ID and new transport ID.
A failed or unconfirmed entry stops the run; an ambiguous response can still
represent an accepted publication. Preserve the results and reconcile before
retrying the remaining reviewed obligations. Downstream idempotency is required.
The old immediate --publish form is retained for compatibility and reports that
it does not provide a separately reviewed selection.
