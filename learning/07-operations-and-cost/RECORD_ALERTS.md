# Follow a failed record into an operator response

The worker and relay now emit bounded application metrics in CareFlow/Work.
In Lambda, the emitter writes plain JSON to stdout so CloudWatch Logs can extract
Embedded Metric Format fields without a Python logging prefix. Local runs use a
normal logger. Stack and Stage are the only dimensions; no referral, tenant,
message ID or document text creates a metric dimension.

Attempts, CompletedRecords and RetryRecords describe record attempts, not unique
referrals. AcceptedTransitions and BusinessRejections separate accepted changes
from expected rejected input. ProcessingMilliseconds covers active local work.
ObjectToDecisionMilliseconds is emitted after a completed first-time decision
when S3 provides a usable LastModified timestamp. It includes waiting since that
object version was stored, excludes exact REDELIVERY, and depends on compatible
clocks. It is an observed latency sample, not proof that every expected source
arrival reached the system. Reconcile source manifests and durable receipts for
completeness; missing telemetry is not a successful outcome.

## Configure the optional alert route

Rebuild and deploy the current runtime and baseline template through the approved
release path. METRIC_STACK is that baseline's actual stack name. Generate the
optional template with `uv run --frozen python infra/extensions.py`, then deploy
infra/observability.json in the same account/Region. Supply BaselineStackName,
the chosen LatencyMilliseconds threshold and an approved AlarmTopicArn if human
notification is required. An empty topic creates alarms without notification.

The existing runtime log grants carry EMF; the worker does not gain PutMetricData
or permission to administer alarms. The supplied topic must permit the supported
CloudWatch alarm publication under the intended source conditions, with any key
access it requires. Confirm its subscriber and delivery route separately.

The retry alarm watches a positive RetryRecords sum in a minute. The latency alarm
watches observed p95 object-to-decision samples against the selected threshold.
These are learning thresholds to tune, not universal service objectives. Sparse
latency samples can leave evaluation unchanged. Missing data is not a workload
health assertion; preserve the baseline queue-age and recovery alarms.

## Walk one failure through the chain

Use the processing failure lab to produce a known RETRY. Find that messageId and
correlation in the safe intake log, then query the same interval for Stage=intake
and RetryRecords. Inspect the custom metric with Stack set to that exact baseline.
After the metric/period processing delay, inspect the optional retry alarm and the
approved notification destination. Confirm that the intended operator receives
it; a changed alarm state alone does not establish human delivery.

Restore the lab denial and recover its exact pointer. Verify the receipt and
consumer evidence, observe CompletedRecords and inspect the alarm's recovery.
Record the incident owner and action. Never count a rejected document as a retry
failure or use an invocation-only error chart as the complete record-outcome view.
Local emitter tests prove JSON shape and partial-batch accounting, not CloudWatch
ingestion, alarm evaluation or notification delivery in AWS.

The optional stack also provides a record-outcome dashboard and observed object-to-decision p95 widget. It complements the baseline queue/invocation dashboard. Missing samples and low-sample percentile suppression cannot establish completeness.
