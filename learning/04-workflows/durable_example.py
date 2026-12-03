"""SDK example only: no approval or clinical decision is performed."""
from aws_durable_execution_sdk_python.config import Duration
from aws_durable_execution_sdk_python.context import DurableContext, StepContext, durable_step
from aws_durable_execution_sdk_python.execution import durable_execution


@durable_step
def prepare(ctx: StepContext, referral_id: str) -> dict:
    return {"referralId":referral_id,"status":"WAITING_FOR_REVIEW"}


@durable_execution
def handler(event, context: DurableContext):
    request=context.step(prepare(event["referralId"]))
    context.wait(Duration.from_seconds(10))
    return {**request,"status":"REVIEW_REMINDER_DUE"}
