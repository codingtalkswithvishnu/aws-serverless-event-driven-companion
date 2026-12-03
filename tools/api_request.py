"""Call the optional IAM API with the active temporary AWS credentials."""
import argparse,json,urllib.request,boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
parser=argparse.ArgumentParser()
parser.add_argument("method",choices=["GET","POST"])
parser.add_argument("url")
parser.add_argument("--region",required=True)
args=parser.parse_args()
credentials=boto3.Session().get_credentials()
if credentials is None:raise SystemExit("No active AWS credentials")
request=AWSRequest(method=args.method,url=args.url,data=b"",headers={"content-type":"application/json"})
SigV4Auth(credentials.get_frozen_credentials(),"execute-api",args.region).add_auth(request)
prepared=request.prepare()
with urllib.request.urlopen(urllib.request.Request(prepared.url,data=b"" if args.method=="POST" else None,
        headers=dict(prepared.headers.items()),method=args.method),timeout=20) as result:
    print(result.status)
    print(result.read().decode())
