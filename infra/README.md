# Infrastructure ownership

`app.py` is the canonical Python CDK source for the baseline. Run it from the
repository root to produce `cloudformation.json`; the two are one infrastructure
path. Python CDK requires a supported Node.js runtime. No AWS credentials are
required for this stack's synthesis because the runtime ZIP uses explicit S3
parameters rather than CDK asset publication.

`api.yaml`, `review-workflow.yaml` and `enhanced-bus.yaml` are optional independent
CloudFormation stacks. `openapi.yaml` describes API behavior, not an additional
stack. `review-workflow.asl.json` is the corresponding readable callback definition
with a ReviewQueueUrl substitution, while the YAML template embeds the deployable
definition directly. Do not deploy duplicate definitions over one owned resource.

The enhanced-bus sample uses AWS::EventsV2 resources, one-day bus retention, a
consumer-owned Subscriber and a JSONata projection over PutEvents data at
`$events.Data.detail`. A PutRawEvents shape may use `$events.Data` directly and
needs a corresponding filter/transform contract. Check current Region support.

The baseline uses AWS::Events classic resources. It includes a delivery DLQ,
processing DLQ, SNS subscription DLQ and stream relay failure queue. The latter
contains failure metadata; persisted OUTBOX records support durable replay.
The dashboard and saved log query expose intake age, errors, throttles, recovery
queues and correlated outcomes. Alarms need an approved human notification route. Input bucket and state table
are retained on deletion and require explicit cleanup when no longer needed.
