# Bind a verified caller to a tenant

Run `uv run --frozen pytest -q tests/test_authorization.py` from the companion root.
These local API-envelope tests cover an allowed caller, a tenant-scoped read,
spoofed tenant fields and missing/unknown identities. They exercise application
policy; they do not test AWS signature validation or real gateway delivery.

The flow is: signed caller → HTTP API AWS_IAM verification → trusted IAM context →
exact principal binding → T01-scoped application keys → T01-scoped DynamoDB role.
The payload uses version 2.0 and requestContext.authorizer.iam.userArn, as represented
in the AWS-maintained Lambda event types. Headers, body and query parameters do
not establish identity. API Gateway performs signature authorization; this handler
does not decode a caller-supplied token and treat it as verified.

Generate `infra/authorized-operations.json` using `infra/extensions.py`. Deploy it
as a separate stack, instead of operations.json, with the same CodeBucket/CodeKey
and an AllowedCallerArn parameter. The empty default refuses everyone. An approved
operator must bind the exact IAM user ARN or STS assumed-role session ARN obtained
from that caller's `aws sts get-caller-identity --query Arn --output text`. Grant
that caller execute-api:Invoke only on this stack's POST /operations and GET
/operations/* routes. Use the signed commands in learning/11-operation-status.
An assumed-role session ARN changes with the session; update the exact binding
through deployment when needed. This deliberately small allowlist is not a
production identity directory or a reason to create permanent IAM-user keys.

The template keeps AWS_IAM on both routes, uses the authorized handler, binds the
expected API ID and grants its function invocation to that API source. Its table
policy still permits only T01 OP/REQUEST/JOB_OUTBOX keys. Unit tests can bind a
second fictional tenant to demonstrate isolation; this deployed example permits
one tenant and does not grant T02 access. Do not deploy both alternatives merely
to add a route to an existing table: each stack owns independent state.

Restrict direct lambda:InvokeFunction access and deployment/configuration access
to trusted operators. A caller who can invoke Lambda directly can manufacture an
event envelope; checking apiId is not cryptographic protection against that
privilege. A production directory needs approved identity lifecycle, role/session
mapping, tenant membership and revocation policy, action-level permissions and
access auditing. The original baseline upload/status API remains a trusted
single-tenant sandbox example.

AWS background: https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-access-control-iam.html
