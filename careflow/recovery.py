"""Reviewed outbox selections and rate-bounded publication, without implicit rescans."""
import copy
import json
import re
import time
from boto3.dynamodb.types import TypeDeserializer
from .domain import ContractError, digest
from .event_contract import publication_event


def decode(raw):
    decoder = TypeDeserializer()
    # The supported contract contains integral numbers, never fractional revisions.
    return json.loads(json.dumps({k: decoder.deserialize(v) for k, v in raw.items()}, default=lambda v: int(v) if v == int(v) else float(v)))


def check_bus(events, bus, account, region):
    arn = events.describe_event_bus(Name=bus)["Arn"]
    parts = arn.split(":")
    if len(parts) < 6 or parts[3:5] != [region, account]:
        raise ValueError("event bus account or Region mismatch")
    return arn


def seal(plan):
    value = copy.deepcopy(plan)
    value.pop("planHash", None)
    return digest(value)


def create_plan(ddb, events, *, table, bus, account, region, limit, max_pages=10, event_ids=(), tenant=None):
    if not 1 <= limit <= 100 or not 1 <= max_pages <= 100:
        raise ValueError("invalid recovery bounds")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,255}", table):
        raise ValueError("use a table name in the confirmed account and Region")
    wanted = set(event_ids)
    if len(wanted) > limit or any(not re.fullmatch(r"[a-f0-9]{64}", item) for item in wanted):
        raise ValueError("event IDs must be 64 hex characters and fit the limit")
    arn = check_bus(events, bus, account, region)
    cursor, selection, pages, more = None, [], 0, False
    while pages < max_pages and len(selection) < limit:
        request = {"TableName": table, "Limit": 100, "ConsistentRead": True}
        if cursor:
            request["ExclusiveStartKey"] = cursor
        page = ddb.scan(**request)
        pages += 1
        for index, raw in enumerate(page["Items"]):
            if raw.get("entityType", {}).get("S") != "OUTBOX":
                continue
            item = decode(raw)
            event_id = item.get("detail", {}).get("eventId")
            if wanted and event_id not in wanted:
                continue
            if tenant and item["detail"].get("tenantId") != tenant:
                continue
            publication_event(item)
            if item["pk"] != "OUTBOX#" + event_id:
                raise ContractError("outbox key does not match event identity")
            selection.append(item)
            if len(selection) == limit:
                more = index + 1 < len(page["Items"])
                break
        cursor = page.get("LastEvaluatedKey")
        more = more or bool(cursor)
        if not cursor:
            break
    if wanted - {x["detail"]["eventId"] for x in selection}:
        raise ValueError("requested events not found within bounded scan and tenant scope")
    plan = {"version": 1, "target": {"table": table, "bus": bus, "busArn": arn, "account": account, "region": region},
            "events": sorted(selection, key=lambda x: x["detail"]["eventId"]), "selection": {"pages": pages, "scanHasMore": more, "tenant": tenant}}
    plan["planHash"] = seal(plan)
    return plan


def publish_plan(ddb, events, plan, *, account, region, rate=1, sleep=time.sleep, clock=time.monotonic, report=lambda result: None):
    if not 0.1 <= rate <= 10:
        raise ValueError("rate must be 0.1 to 10 logical publications per second")
    if plan.get("version") != 1 or plan.get("planHash") != seal(plan):
        raise ValueError("reviewed plan changed or has unsupported version")
    target = plan["target"]
    if (target["account"], target["region"]) != (account, region):
        raise ValueError("reviewed plan target mismatch")
    if not 1 <= len(plan["events"]) <= 100:
        raise ValueError("publish an explicitly bounded nonempty selection")
    if check_bus(events, target["bus"], account, region) != target["busArn"]:
        raise ValueError("bus identity changed")
    seen = set()
    # Validate every retained record before starting any external effect.
    for item in plan["events"]:
        publication_event(item)
        event_id = item["detail"]["eventId"]
        if item["pk"] != "OUTBOX#" + event_id or event_id in seen:
            raise ValueError("duplicate or inconsistent selection identity")
        seen.add(event_id)
        response = ddb.get_item(TableName=target["table"], Key={"pk": {"S": item["pk"]}}, ConsistentRead=True)
        if not response.get("Item") or decode(response["Item"]) != item:
            raise ValueError("retained outbox changed or disappeared since review")
    results, next_start = [], clock()
    for item in plan["events"]:
        pause = next_start - clock()
        if pause > 0:
            sleep(pause)
        next_start = clock() + 1 / rate
        event_id = item["detail"]["eventId"]
        try:
            response = events.put_events(Entries=[{"Source": "careflow.intake", "DetailType": item["eventType"], "Detail": json.dumps(item["detail"]), "EventBusName": target["bus"]}])
        except Exception as exc:
            report({"eventId": event_id, "outcome": "UNCONFIRMED", "errorClass": type(exc).__name__})
            raise
        entry = response.get("Entries", [{}])[0]
        if response.get("FailedEntryCount", 0) or entry.get("ErrorCode") or not entry.get("EventId"):
            report({"eventId": event_id, "outcome": "FAILED", "errorCode": entry.get("ErrorCode", "MISSING_RESULT")})
            raise RuntimeError("publication failed; preserve recovery results")
        result = {"eventId": event_id, "transportId": entry["EventId"], "outcome": "PUBLISHED", "planHash": plan["planHash"]}
        report(result)
        results.append(result)
    return results
