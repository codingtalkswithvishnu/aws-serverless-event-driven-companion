"""Explicitly executed sandbox drills; without --execute no AWS calls occur."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import re
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from careflow.domain import digest


def verify_account(sts, expected):
    if sts.get_caller_identity()["Account"] != expected:
        raise ValueError("unexpected account; no fault or recovery action allowed")


def build_plan(cf, events, stack, account, region, run_id, mode):
    if not stack.endswith("-lab") or not re.fullmatch(r"[A-Fa-f0-9]{8,16}", run_id):
        raise ValueError("use a dedicated -lab stack and 8 to 16 hexadecimal run ID")
    response = cf.describe_stacks(StackName=stack)["Stacks"][0]
    outputs = {x["OutputKey"]: x["OutputValue"] for x in response["Outputs"]}
    resources = {x["LogicalResourceId"]: x["PhysicalResourceId"] for x in cf.describe_stack_resources(StackName=stack)["StackResources"]}
    targets = events.list_targets_by_rule(Rule=resources["S3Rule"])["Targets"]
    if len(targets) != 1 or not targets[0].get("DeadLetterConfig"):
        raise ValueError("unexpected route; preserve the baseline delivery DLQ")
    return {"version": 1, "account": account, "region": region, "stack": stack, "runId": run_id,
            "mode": mode, "outputs": outputs, "role": resources["IntakeRole"], "rule": resources["S3Rule"],
            "originalTarget": targets[0], "policyName": "CareFlowSyntheticFailure" + run_id,
            "referralId": "R" + run_id.upper()}


def fault_target(plan):
    target = copy.deepcopy(plan["originalTarget"])
    prefix = target["Arn"].rsplit(":", 1)[0]
    target["Arn"] = prefix + ":careflow-missing-lab-" + plan["runId"]
    target["RetryPolicy"] = {"MaximumRetryAttempts": 1, "MaximumEventAgeInSeconds": 60}
    return target


def ensure_target_result(result):
    if result.get("FailedEntryCount", 0):
        raise RuntimeError("rule target change failed; inspect returned failure and retain plan")


def change_target(events, plan, restore=False):
    current = events.list_targets_by_rule(Rule=plan["rule"])["Targets"]
    expected = fault_target(plan) if restore else plan["originalTarget"]
    if current != [expected]:
        raise ValueError("target changed since reviewed plan; reconcile before overwriting")
    desired = plan["originalTarget"] if restore else fault_target(plan)
    ensure_target_result(events.put_targets(Rule=plan["rule"], Targets=[desired]))


def deny_policy(plan):
    return {"Version": "2012-10-17", "Statement": [{"Effect": "Deny", "Action": "s3:GetObjectVersion",
        "Resource": "arn:" + plan["originalTarget"]["Arn"].split(":")[1] + ":s3:::" + plan["outputs"]["BucketName"] + "/incoming/*"}]}


def change_read(iam, plan, restore=False):
    try:
        current = iam.get_role_policy(RoleName=plan["role"], PolicyName=plan["policyName"])["PolicyDocument"]
    except iam.exceptions.NoSuchEntityException:
        current = None
    if restore:
        if current != deny_policy(plan):
            raise ValueError("fault policy differs or is absent; do not delete an unknown policy")
        iam.delete_role_policy(RoleName=plan["role"], PolicyName=plan["policyName"])
    else:
        if current is not None:
            raise ValueError("policy name already exists; use another run ID")
        iam.put_role_policy(RoleName=plan["role"], PolicyName=plan["policyName"], PolicyDocument=json.dumps(deny_policy(plan)))


def wait_for(predicate, seconds, *, sleep=time.sleep, clock=time.monotonic):
    deadline = clock() + seconds
    while True:
        value = predicate()
        if value:
            return value
        if clock() >= deadline:
            raise TimeoutError("bounded wait expired; retain evidence and restore the injected fault")
        sleep(min(5, max(0, deadline - clock())))



def matching_message(sqs, url, pointer=None, event_id=None):
    response = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, VisibilityTimeout=0, WaitTimeSeconds=0, MessageAttributeNames=["All"])
    for message in response.get("Messages", []):
        try:
            body = json.loads(message["Body"])
            if event_id and body.get("detail", {}).get("eventId") == event_id:
                return {"messageId": message["MessageId"], "eventId": event_id}
            candidate = body
            if body.get("source") == "aws.s3":
                detail = body["detail"]
                candidate = {"bucket": detail["bucket"]["name"], "key": detail["object"]["key"], "versionId": detail["object"]["version-id"]}
            if pointer and candidate == pointer:
                return {"messageId": message["MessageId"], "bodySha256": hashlib.sha256(message["Body"].encode()).hexdigest(), "errorCode": message.get("MessageAttributes", {}).get("ERROR_CODE", {}).get("StringValue")}
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["plan", "fault", "upload", "inspect", "restore", "redrive", "verify"])
    parser.add_argument("--mode", choices=["delivery", "processing"], default="processing")
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--stack", default="careflow-recovery-lab")
    parser.add_argument("--run-id", default="a1b2c3d4")
    parser.add_argument("--profile", required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--wait-seconds", type=int, default=1200)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.wait_seconds <= 1800:
        parser.error("wait-seconds must be 1 to 1800")
    if not args.execute:
        print(json.dumps({"phase": args.phase, "awsCalls": False, "action": "Preview only; --execute runs this phase in the confirmed sandbox"}))
        return
    import boto3
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    verify_account(session.client("sts"), args.account)
    events, sqs, iam = session.client("events"), session.client("sqs"), session.client("iam")
    if args.phase == "plan":
        if args.plan.exists():
            raise ValueError("preserve existing plan; select a new file")
        plan = build_plan(session.client("cloudformation"), events, args.stack, args.account, args.region, args.run_id, args.mode)
        args.plan.write_text(json.dumps(plan, indent=2) + "\n")
        print("Saved read-only resource snapshot; inspect account, route and recovery destinations before fault.")
        return
    plan = json.loads(args.plan.read_text())
    if (plan["account"], plan["region"]) != (args.account, args.region) or not plan["stack"].endswith("-lab"):
        raise ValueError("plan target mismatch")
    outputs = plan["outputs"]
    if args.phase in {"fault", "restore"}:
        restore = args.phase == "restore"
        if plan["mode"] == "delivery":
            change_target(events, plan, restore)
        else:
            change_read(iam, plan, restore)
        print(json.dumps({"phase": args.phase, "runId": plan["runId"]}))
    elif args.phase == "upload":
        if "object" in plan:
            raise ValueError("this run already has an input; preserve its exact version")
        document = json.loads((Path(__file__).resolve().parents[1] / "fixtures/documents/01-first.json").read_text())
        document["referralId"] = plan["referralId"]
        key = "incoming/failure-" + plan["runId"] + ".json"
        result = session.client("s3").put_object(Bucket=outputs["BucketName"], Key=key, Body=json.dumps(document).encode(), ContentType="application/json", ExpectedBucketOwner=args.account)
        plan["object"] = {"bucket": outputs["BucketName"], "key": key, "versionId": result["VersionId"]}
        args.plan.write_text(json.dumps(plan, indent=2) + "\n")
        print(json.dumps({"object": plan["object"], "correlationId": digest(plan["object"])}))
    elif args.phase == "inspect":
        name = "DeliveryDLQUrl" if plan["mode"] == "delivery" else "IntakeDLQUrl"
        result = wait_for(lambda: matching_message(sqs, outputs[name], pointer=plan["object"]), args.wait_seconds)
        plan["failureEvidence"] = {"destination": name, **result}
        args.plan.write_text(json.dumps(plan, indent=2) + "\n")
        print(json.dumps({"destination": name, **result, "next": "Restore the injected fault, then recover the reviewed pointer"}))
    elif args.phase == "redrive":
        # Re-enqueue the exact reviewed pointer once. Never sweep unrelated DLQ work.
        if plan["mode"] == "delivery":
            current = events.list_targets_by_rule(Rule=plan["rule"])["Targets"]
            if current != [plan["originalTarget"]]:
                raise ValueError("restore target before recovery")
        else:
            try:
                iam.get_role_policy(RoleName=plan["role"], PolicyName=plan["policyName"])
            except iam.exceptions.NoSuchEntityException:
                pass
            else:
                raise ValueError("restore object access before recovery")
        response = sqs.send_message(QueueUrl=outputs["IntakeQueueUrl"], MessageBody=json.dumps(plan["object"]))
        print(json.dumps({"recoveryMessageId": response["MessageId"], "originalDlqCopy": "Retained for controlled inspection; not automatically deleted"}))
    else:
        ddb = session.client("dynamodb")
        key = {"pk": {"S": "REF#T01#" + plan["referralId"]}}
        state = wait_for(lambda: ddb.get_item(TableName=outputs["TableName"], Key=key, ConsistentRead=True).get("Item"), args.wait_seconds)
        assert state["revision"] == {"N": "1"} and state["service"] == {"S": "physiotherapy"}
        receipt_key = {"pk": {"S": "RECEIPT#" + digest(plan["object"])}}
        receipt = ddb.get_item(TableName=outputs["TableName"], Key=receipt_key, ConsistentRead=True).get("Item")
        assert receipt and receipt["outcome"] == {"S": "ACCEPTED"}
        event_id = digest([digest(plan["object"]), "ReferralAccepted"])
        outbox = ddb.get_item(TableName=outputs["TableName"], Key={"pk": {"S": "OUTBOX#" + event_id}}, ConsistentRead=True).get("Item")
        assert outbox and outbox["eventType"] == {"S": "ReferralAccepted"}
        consumers = {name: wait_for(lambda name=name: matching_message(sqs, outputs[name], event_id=event_id), args.wait_seconds) for name in ["AuditQueueUrl", "NotificationQueueUrl"]}
        print(json.dumps({"acceptedRevision": 1, "receipt": "ACCEPTED", "outboxEventId": event_id, "consumers": consumers, "dlqCopy": "Retained; remove only this run's inspected copy under the cleanup procedure"}))


if __name__ == "__main__":
    main()
