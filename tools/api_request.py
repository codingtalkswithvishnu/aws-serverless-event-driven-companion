"""Call the optional IAM API with the active temporary AWS credentials."""
import argparse,json,urllib.request,boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
parser=argparse.ArgumentParser()
parser.add_argument("method",choices=["GET","POST"])
parser.add_argument("url")
parser.add_argument("--region",required=True)
parser.add_argument("--body-file")
parser.add_argument("--idempotency-key")
args=parser.parse_args()
if args.method=="GET" and args.body_file:parser.error("GET does not accept body-file")
body=open(args.body_file,"rb").read() if args.body_file else b""
headers={"content-type":"application/json"}
if args.idempotency_key:headers["idempotency-key"]=args.idempotency_key
credentials=boto3.Session().get_credentials()
if credentials is None:raise SystemExit("No active AWS credentials")
request=AWSRequest(method=args.method,url=args.url,data=body,headers=headers)
SigV4Auth(credentials.get_frozen_credentials(),"execute-api",args.region).add_auth(request)
prepared=request.prepare()
with urllib.request.urlopen(urllib.request.Request(prepared.url,data=body if args.method=="POST" else None,
        headers=dict(prepared.headers.items()),method=args.method),timeout=20) as result:
    print(result.status)
    for name in ("Location","Retry-After"):
        if result.headers.get(name):print(name+": "+result.headers[name])
    print(result.read().decode())
