"""Bounded administrative replay. Dry-run by default; publication can duplicate events."""
import argparse,json
import boto3
from boto3.dynamodb.types import TypeDeserializer

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--table",required=True)
parser.add_argument("--bus",required=True)
parser.add_argument("--limit",required=True,type=int)
parser.add_argument("--max-pages",default=10,type=int)
parser.add_argument("--publish",action="store_true")
args=parser.parse_args()
if not 1<=args.limit<=100:parser.error("limit must be between 1 and 100")
if not 1<=args.max_pages<=100:parser.error("max-pages must be between 1 and 100")
ddb=boto3.client("dynamodb");events=boto3.client("events")
# Publishing to a nonexistent classic bus can appear successful. Verify it first.
events.describe_event_bus(Name=args.bus)
decode=TypeDeserializer();cursor=None;count=0;pages=0
while count<args.limit and pages<args.max_pages:
    request={"TableName":args.table,"Limit":100,"ConsistentRead":True}
    if cursor:request["ExclusiveStartKey"]=cursor
    page=ddb.scan(**request)
    pages+=1
    for raw in page["Items"]:
        if raw.get("entityType",{}).get("S")!="OUTBOX":continue
        item={k:decode.deserialize(v) for k,v in raw.items()}
        detail=json.dumps(item["detail"],default=int)
        if args.publish:
            result=events.put_events(Entries=[{"Source":"careflow.intake","DetailType":item["eventType"],"Detail":detail,"EventBusName":args.bus}])
            if result.get("FailedEntryCount",0) or result["Entries"][0].get("ErrorCode"):raise RuntimeError("publication failed; retain replay evidence")
        print(json.dumps({"eventId":item["detail"]["eventId"],"published":args.publish}))
        count+=1
        if count>=args.limit:break
    cursor=page.get("LastEvaluatedKey")
    if not cursor:break
print(json.dumps({"selected":count,"published":args.publish,"pages":pages,"scanHasMore":bool(cursor)}))
