"""Optional API Gateway HTTP API payload v2 handlers for one trusted sandbox tenant."""
import json,os,re,uuid
from .domain import json_integer


def response(status,body,headers=None):
    return {"statusCode":status,"headers":{"content-type":"application/json","cache-control":"no-store",**(headers or {})},"body":json.dumps(body, default=json_integer)}


def handle(event,s3,store,bucket,tenant):
    method=event["requestContext"]["http"]["method"]
    if method=="POST" and event["rawPath"]=="/uploads":
        key="incoming/"+str(uuid.uuid4())+".json"
        url=s3.generate_presigned_url("put_object",Params={"Bucket":bucket,"Key":key,"ContentType":"application/json"},ExpiresIn=300)
        return response(200,{"uploadUrl":url,"objectKey":key,"expiresInSeconds":300})
    if method=="GET":
        referral=(event.get("pathParameters") or {}).get("referralId","")
        if not re.fullmatch(r"[A-Z][A-Z0-9]{1,31}",referral):
            return response(400,{"code":"INVALID_REFERRAL_ID"})
        state=store.get(f"REF#{tenant}#{referral}")
        if state is None:return response(404,{"code":"NOT_FOUND"})
        return response(200,{k:state[k] for k in ("referralId","revision","service","status")})
    return response(404,{"code":"ROUTE_NOT_FOUND"})


def handler(event,context):
    import boto3
    from .store import DynamoStore
    return handle(event,boto3.client("s3"),DynamoStore(boto3.client("dynamodb"),os.environ["TABLE_NAME"]),
                  os.environ["INTAKE_BUCKET"],os.environ["SAMPLE_TENANT"])
