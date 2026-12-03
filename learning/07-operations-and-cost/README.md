# Operations, tracing and cost worksheet

The baseline now creates a CloudWatch dashboard and a saved Logs Insights query.
Find the dashboard using the DashboardName output. Its charts show intake age,
function errors/throttles and the four recovery queues. Configure approved human
alarm actions separately; a dashboard alone does not page an operator.

The worker's correlationId is the digest of its exact S3 pointer and is stored in
the outbox event detail. Logs also carry requestId/messageId for an invocation and
delivery. Relay success logs include the stable business eventId. The privacy
regression verifies correlation without copying document text into logs.

Inspect `ops/` for queries and a boundary-oriented runbook. The baseline does not
provision an organization trail, collector, tracing extension or universal tracing
configuration. Check existing organizational audit coverage first. CloudTrail
management history and explicitly selected data events have different coverage
and charges. Use current OpenTelemetry/ADOT guidance for new instrumentation;
X-Ray service views are separate from older SDK/daemon lifecycle choices.

The worksheet is local, uses supplied rates, and calls no pricing API:

```bash
uv run --frozen python tools/cost_estimate.py \
  --quantities fixtures/monthly-cost-quantities.json \
  --rates fixtures/hypothetical-rates.json
```

Every rate in that demonstration file is invented and visibly labelled. For a
real estimate, create your own rate file with current regional rates, currency,
date and account terms. Add every relevant quantity, including messaging,
storage, reads, networking, observability, retries and AI. Missing rates fail;
they are never silently treated as zero. The listed sample is deliberately not
a complete bill or a purchase recommendation.
