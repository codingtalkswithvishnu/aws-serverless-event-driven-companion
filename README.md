# Serverless and Event-Driven Programming on AWS

**Build Resilient Applications with Simpler Operations and AWS AI Services**

Companion examples by Vishnu VG. All fixtures are synthetic. CareFlow organizes
administrative referral intake; it performs no clinical decision, appointment
booking, email, SMS, or real patient communication.

## Start here

Open this repository root, containing `pyproject.toml` and `uv.lock`. Install Python
3.13 and uv, then run:

```bash
uv sync --frozen --extra dev
uv run --frozen python tools/local_demo.py
uv run --frozen pytest -q
```

The ordered demo prints `ACCEPTED`, `ACCEPTED`, `DUPLICATE`, `REJECTED`, `UPDATED`,
and `STALE`. Its final result is two referrals, six receipts, four outbox events,
R1001 revision 2 and R1002 revision 1. It uses actual local SQLite transactions,
with no AWS calls or credentials. See [the first exercise](learning/01-local/README.md).

## Learning path and implementation boundary

| Book chapters | Start folder or file | What is supplied |
| --- | --- | --- |
| 1–4 | `learning/01-local/` | Project contract, fixtures, local decisions and access review |
| 5 | `infra/api.yaml`, `infra/openapi.yaml`, `careflow/api.py` | Optional IAM-authorized HTTP API; one sandbox tenant |
| 6–9 | `learning/02-s3-routing/` | Deployable S3/default-bus rule/transformer/SQS intake |
| 10–12 | `learning/03-queues-and-fanout/` | Atomic state/outbox, stream relay, SNS and recovery queues |
| 13–15 | `learning/04-workflows/` | Optional Standard callback stack; durable SDK sample; integration design exercises |
| 16 | `careflow/fhir_adapter.py` | Narrow synthetic FHIR ServiceRequest adapter and negative checks |
| 17–19 | `fixtures/kafka-event.json`, `learning/05-migration/` | Pattern, stream and ownership design exercises; no Kafka cluster |
| 20–22 | `learning/05-migration/` | Greenfield slice, brownfield extraction and monolith cutover records |
| 23–24 | `infra/app.py`, `tools/package.py` | CDK source, synthesized CloudFormation, immutable ZIP packaging and prepared CI |
| 25 | `learning/07-operations-and-cost/`, `ops/` | Dashboard, correlation, investigation, audit and tracing guidance |
| 26–27 | `tools/cost_estimate.py`, `learning/07-operations-and-cost/` | Explicit cost worksheet and alternatives decision |
| 28 | `tools/replay_outbox.py`, `VALIDATION.md` | Security, bounded recovery utility and evidence limits |
| 29 | `learning/06-ai/` | Optional Bedrock call, draft validator, bounded read-only agent tools |
| 30–31 | Learning folders and validation record | Case-derived design exercises and end-to-end capstone |

`careflow/` is the completed reference implementation, not an unfinished starter.
Keep your own changes in a branch or separate copy. `fixtures/` is deterministic;
`tests/` covers behavioral failures. `infra/cloudformation.json` is generated from
`infra/app.py`; regenerate it rather than editing both independently.

The baseline is a trusted synthetic learning integration. A tenant field in a
document and a tenant-scoped key are not a complete multi-tenant access system.
The optional API fixes its read scope to T01. Production tenant identity must be
derived from verified caller context and enforced at every applicable boundary.

## Optional AWS deployment

Use a sandbox account, short-lived credentials and an explicitly selected Region.
Run `aws sts get-caller-identity` before any create/delete action. Install a
supported Node.js LTS (the checked toolchain uses Node.js 22) for Python CDK.

```bash
uv sync --frozen --extra dev --extra infra --extra durable
uv run --frozen python infra/app.py
uv run --frozen cfn-lint infra/cloudformation.json infra/api.yaml infra/review-workflow.yaml infra/enhanced-bus.yaml
uv run --frozen python tools/package.py
```

Use an approved same-Region artifact bucket, set `AWS_PROFILE`, `AWS_REGION`, and
`CAREFLOW_ARTIFACT_BUCKET`, and follow [the deployment exercise](learning/02-s3-routing/README.md).
No deployment is performed by the local checks. The template has IAM resources;
review permissions, replacements and retention before executing a change set.

The baseline enables versioned S3, default-bus routing, exact-version reads,
standard SQS intake with partial failures, DynamoDB conditional transactions,
stream relay to a classic domain bus, audit queue, SNS raw SQS subscription,
separate delivery/processing/subscription/relay recovery queues, and alarms.
CloudWatch alarms have no human notification action until you configure one.

The source queue retains four days of messages; recovery queues retain fourteen.
The input bucket and state table are retained on stack deletion. Explicitly remove
retained synthetic versions/items/resources after preserving wanted evidence.
Queues, logs, event delivery, database operations, storage, backups and AI calls
can incur charges under current account terms. Budgets are alerts, not a universal
immediate spending stop.

## Optional extensions

`infra/api.yaml` needs the baseline bucket/table and uploaded code parameters.
It exposes IAM-authorized `POST /uploads` and `GET /referrals/{referralId}`.
Use `tools/api_request.py` with the active temporary credentials to sign requests.
The upload capability is not referral acceptance; status queries read accepted
state and do not expose a complete rejected-operation status API.

`infra/review-workflow.yaml` is an independent Standard workflow callback exercise.
Its queue contains sensitive task tokens. The stack has no user interface or
authenticated reviewer backend; use a controlled test identity for the callback.
Completion means the callback was received, not that intake state was changed.

`infra/enhanced-bus.yaml` is an isolated enhanced Custom event bus and Subscriber
example with JSONata projection. It does not replace the baseline's classic rules.
Check regional availability and current APIs before optional deployment.

The durable SDK example runs through the official local checkpoint/wait runner and does not deploy a function.
Pipes, Scheduler, Kafka/MSK, HealthLake subscriptions, production AgentCore hosting,
SageMaker endpoints and migration routes are architectural extensions. Their
required contracts and evidence are explained in the book and learning notes.

## Repository and validation status

The GitHub companion is
[codingtalkswithvishnu/aws-serverless-event-driven-companion](https://github.com/codingtalkswithvishnu/aws-serverless-event-driven-companion).
It is public; readers can browse and clone it without a GitHub account.

```bash
git clone https://github.com/codingtalkswithvishnu/aws-serverless-event-driven-companion.git
cd aws-serverless-event-driven-companion
```

The `local-checks` GitHub Actions workflow runs the locked tests, the six-arrival
demo, CDK synthesis, and linting of all supplied CloudFormation templates on Ubuntu.
Check the workflow result for the exact commit you use. Live AWS deployment and
live model inference remain separate optional checks.

Read [VALIDATION.md](VALIDATION.md) for executed checks and limits. The runtime ZIP
is built into ignored `artifacts/`; publication files and private research belong
outside this repository. The book is distributed separately; this repository is its public code companion.

## Smaller runnable checkpoints

Start with `learning/08-checkpoints/README.md` for five independent local runs and optional isolated queue and storage inspector stacks. They lead into the unchanged full reference; inspection and validation are not durable referral acceptance.


## Follow the expanded learning route

Use [the reading milestones](learning/13-reading-path/README.md) for the essential
route and explained prediction exercises. The annotated trace, versioned contract
and fixtures are in learning/08-checkpoints. A runnable optional task consumer is
in learning/09-task-consumer. Guarded failure preparation and reviewed selective
replay are in learning/10-failure-labs. Independent validation-job status and
lifecycle controls are in learning/11-operation-status; exact IAM caller binding
is in learning/12-authorization. These extensions do not implement clinical work,
remote messaging, a coordinator portal or a production identity directory.

`infra/extensions.py` generates optional task, record dashboard/alarm, operation
and caller-binding templates. Select one operation API variant per independent
exercise. `tools/package.py` builds the x86_64 Linux runtime, including its schema
and native dependency, even when invoked on macOS. Rebuild before cloud exercises;
the native wheel is not runnable on macOS merely because its ZIP was built there.


The classic EventBridge queue targets and delivery DLQ now use a scoped customer-managed KMS key. The key policy allows EventBridge data-key generation/decryption; the intake role has decrypt on that key. QueueKmsKeyArn is an output. The independent storage checkpoint has its own key; queue-only and other extensions retain their separate encryption choices. Keys are retained on deletion: preserve them until all encrypted source, audit and recovery messages are accounted for, then use approved cleanup. KMS costs and key-creation permissions are additional to queue access.
