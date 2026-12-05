"""Optional HTTP API IAM principal-to-tenant binding; no client tenant selector."""
import os
from .api import response
from .operations import handle
from .store import DynamoStore


def handle_authorized(event, store, bindings, api_id):
    context = event.get("requestContext") or {}
    iam = (context.get("authorizer") or {}).get("iam") or {}
    principal = iam.get("userArn")
    tenant = bindings.get(principal) if isinstance(principal, str) else None
    if event.get("version") != "2.0" or not api_id or context.get("apiId") != api_id or tenant not in {"T01", "T02"}:
        return response(403, {"code": "FORBIDDEN"})
    return handle(event, store, tenant)


def api_handler(event, context):
    import boto3
    from .budget import BudgetedClient, sdk_config
    client = BudgetedClient(boto3.client("dynamodb", config=sdk_config()), getattr(context, "get_remaining_time_in_millis", None))
    return handle_authorized(event, DynamoStore(client, os.environ["TABLE_NAME"]),
                             {os.environ["ALLOWED_CALLER_ARN"]: "T01"}, os.environ["EXPECTED_API_ID"])
