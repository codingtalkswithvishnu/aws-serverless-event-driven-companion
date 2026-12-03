import argparse,json,boto3
parser=argparse.ArgumentParser()
parser.add_argument("stack")
args=parser.parse_args()
stack=boto3.client("cloudformation").describe_stacks(StackName=args.stack)["Stacks"][0]
print(json.dumps({x["OutputKey"]:x["OutputValue"] for x in stack.get("Outputs",[])},indent=2))
