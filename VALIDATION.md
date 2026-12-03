# Companion validation

Local application checks were completed 3 December 2026. The GitHub companion was
prepared for upload on 4 December 2026. No AWS deployment or live model call is
claimed. Hosted CI results are available in the repository's Actions tab for the
exact commit; local results below remain distinct from that hosted evidence.

## Executed

The frozen lock installs with Python 3.13.18. The checked infrastructure toolchain
uses Node.js 22.23.5, CDK 2.278.0 and cfn-lint 1.61.0. Boto3 is 1.44.18. The durable
runtime SDK is 3.1.0 and its separate testing SDK is 1.5.0. These are checked
baselines rather than a claim that every package is the latest release.

`uv run --frozen pytest -q` passes 40 behavioral checks. They cover the six-arrival
story, exact redelivery, same-revision conflicts, tenant-scoped keys, atomic rollback
when outbox insertion fails, strict JSON and revision validation, exact S3-version
reads, partial-batch failures, pointer authorization, per-entry publication failure,
stable business event IDs, DynamoDB transaction construction, bounded FHIR mapping,
AI-output validation, denied agent tools and tenant arguments, API tenant scope,
ingress-time neutrality, privacy-preserving correlation, an actual local durable
STEP/WAIT run, cost arithmetic, missing rates and incompatible units.

`tools/local_demo.py` produces ACCEPTED, ACCEPTED, DUPLICATE, REJECTED, UPDATED and
STALE, followed by two referrals, six receipts, four outbox events and R1001/R1002
revisions 2/1. SQLite executes real transactions locally. AWS clients used in
boundary tests are controlled clients; their results do not establish live AWS
integration behavior.

`infra/app.py` synthesizes without AWS credentials. The generated baseline plus
`api.yaml`, `review-workflow.yaml` and `enhanced-bus.yaml` pass cfn-lint with no
reported findings. The dashboard and saved query are in the synthesized baseline.
Runtime packaging succeeds from locked base dependencies and records a content hash.
The optional AI code imports, but it was not invoked against a model. All Python
source parses, JSON fixtures parse, and supplied YAML definitions load in their
appropriate configuration/template contexts.

## Deployment evidence still required

Use the learning instructions in an approved account to prove actual permissions,
S3/default-bus delivery, transformer output, source mappings, transactional races,
stream failure and replay, topic delivery, alarm routing, API authorization, callback
security, newer-bus regional support, and any live inference. Standard-queue cloud
arrival order can change intermediate decisions; assert the final revision invariant
and reconcile the observed transitions rather than impose the local teaching order.

The baseline has no human notification actions until configured, no clinical
processing, and no complete production tenant-authorization system. Tracing requires
a selected supported instrumentation/export path; an application correlation ID is
not automatically a distributed trace. CloudTrail data events need explicit scope
and can have separate charges. No organization trail is silently created here.

## Repository scope

The intended Git root is this directory. Tracked examples include application,
fixtures, tests, CDK/CloudFormation, learning notes, operating queries and prepared
CI. They exclude the manuscript, cover, private research, virtual environments,
credentials, build packages and publication files. The private remote is
https://github.com/codingtalkswithvishnu/aws-serverless-event-driven-companion.
The uploaded commit and actual CI outcome are recorded in the book's handoff
evidence outside the companion, avoiding a self-referential commit identifier in
this file.
