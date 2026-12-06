"""Generate independent queue and storage teaching stacks without AWS calls."""
from pathlib import Path
import json


def template(mode):
    if mode not in {"queue", "storage"}:
        raise ValueError("unknown checkpoint mode")
    ref = lambda name: {"Ref": name}
    att = lambda name: {"Fn::GetAtt": [name, "Arn"]}
    resources = {
        "Logs": {"Type": "AWS::Logs::LogGroup", "Properties": {"LogGroupName": {"Fn::Sub": "/aws/lambda/${AWS::StackName}-worker"}, "RetentionInDays": 7}},
        "FailureQueue": {"Type": "AWS::SQS::Queue", "Properties": {"SqsManagedSseEnabled": True, "MessageRetentionPeriod": 1209600}},
        "Queue": {"Type": "AWS::SQS::Queue", "Properties": {"SqsManagedSseEnabled": True, "VisibilityTimeout": 180, "MessageRetentionPeriod": 345600, "RedrivePolicy": {"deadLetterTargetArn": att("FailureQueue"), "maxReceiveCount": 3}}},
        "Role": {"Type": "AWS::IAM::Role", "Properties": {
            "AssumeRolePolicyDocument": {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]},
            "Policies": [{"PolicyName": "checkpoint", "PolicyDocument": {"Version": "2012-10-17", "Statement": [
                {"Effect": "Allow", "Action": ["logs:CreateLogStream", "logs:PutLogEvents"], "Resource": att("Logs")},
                {"Effect": "Allow", "Action": ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"], "Resource": att("Queue")}]}}]}},
        "Worker": {"Type": "AWS::Lambda::Function", "DependsOn": "Logs", "Properties": {
            "FunctionName": {"Fn::Sub": "${AWS::StackName}-worker"}, "Runtime": "python3.13", "Handler": "careflow.checkpoint_worker." + mode,
            "Role": att("Role"), "Timeout": 30, "MemorySize": 256, "ReservedConcurrentExecutions": 2,
            "Code": {"S3Bucket": ref("CodeBucket"), "S3Key": ref("CodeKey")}}},
        "Mapping": {"Type": "AWS::Lambda::EventSourceMapping", "Properties": {"FunctionName": ref("Worker"), "EventSourceArn": att("Queue"), "BatchSize": 1, "FunctionResponseTypes": ["ReportBatchItemFailures"], "ScalingConfig": {"MaximumConcurrency": 2}}},
        "FailureAlarm": {"Type": "AWS::CloudWatch::Alarm", "Properties": {"ComparisonOperator": "GreaterThanThreshold", "EvaluationPeriods": 1, "MetricName": "ApproximateNumberOfMessagesVisible", "Namespace": "AWS/SQS", "Period": 60, "Statistic": "Maximum", "Threshold": 0, "TreatMissingData": "notBreaching", "Dimensions": [{"Name": "QueueName", "Value": {"Fn::GetAtt": ["FailureQueue", "QueueName"]}}]}}
    }
    outputs = {"QueueUrl": {"Value": ref("Queue")}, "FailureQueueUrl": {"Value": ref("FailureQueue")}, "WorkerName": {"Value": ref("Worker")}, "MappingId": {"Value": ref("Mapping")}}
    if mode == "storage":
        resources["Bucket"] = {"Type": "AWS::S3::Bucket", "DeletionPolicy": "Retain", "UpdateReplacePolicy": "Retain", "Properties": {
            "VersioningConfiguration": {"Status": "Enabled"}, "NotificationConfiguration": {"EventBridgeConfiguration": {"EventBridgeEnabled": True}},
            "BucketEncryption": {"ServerSideEncryptionConfiguration": [{"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]},
            "PublicAccessBlockConfiguration": {"BlockPublicAcls": True, "BlockPublicPolicy": True, "IgnorePublicAcls": True, "RestrictPublicBuckets": True}}}
        resources["Worker"]["Properties"]["Environment"] = {"Variables": {"INTAKE_BUCKET": ref("Bucket")}}
        resources["Role"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"].append({"Effect": "Allow", "Action": "s3:GetObjectVersion", "Resource": {"Fn::Sub": "${Bucket.Arn}/incoming/*"}})
        resources["ArrivalRule"] = {"Type": "AWS::Events::Rule", "Properties": {"EventPattern": {"source": ["aws.s3"], "detail-type": ["Object Created"], "detail": {"bucket": {"name": [ref("Bucket")]}, "object": {"key": [{"wildcard": "incoming/*.json"}]}}}, "Targets": [{"Id": "queue", "Arn": att("Queue"), "RetryPolicy": {"MaximumRetryAttempts": 3, "MaximumEventAgeInSeconds": 300}, "DeadLetterConfig": {"Arn": att("DeliveryFailureQueue")}, "InputTransformer": {"InputPathsMap": {"bucket": "$.detail.bucket.name", "key": "$.detail.object.key", "version": "$.detail.object.version-id"}, "InputTemplate": '{"bucket":"<bucket>","key":"<key>","versionId":"<version>"}'}}]}}
        resources["DeliveryFailureQueue"] = {"Type": "AWS::SQS::Queue", "Properties": {"SqsManagedSseEnabled": True, "MessageRetentionPeriod": 1209600}}
        resources["DeliveryPolicy"] = {"Type": "AWS::SQS::QueuePolicy", "Properties": {"Queues": [ref("Queue"), ref("DeliveryFailureQueue")], "PolicyDocument": {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "events.amazonaws.com"}, "Action": "sqs:SendMessage", "Resource": att(name), "Condition": {"ArnEquals": {"aws:SourceArn": att("ArrivalRule")}}} for name in ["Queue", "DeliveryFailureQueue"]]}}}
        resources["BucketPolicy"] = {"Type": "AWS::S3::BucketPolicy", "Properties": {"Bucket": ref("Bucket"), "PolicyDocument": {"Version": "2012-10-17", "Statement": [{"Effect": "Deny", "Principal": "*", "Action": "s3:*", "Resource": [att("Bucket"), {"Fn::Sub": "${Bucket.Arn}/*"}], "Condition": {"Bool": {"aws:SecureTransport": "false"}}}]}}}
        outputs.update(BucketName={"Value": ref("Bucket")}, DeliveryFailureQueueUrl={"Value": ref("DeliveryFailureQueue")})
    if mode == "storage":
        resources["QueueKey"] = {"Type":"AWS::KMS::Key", "DeletionPolicy":"Retain", "UpdateReplacePolicy":"Retain", "Properties": {
            "EnableKeyRotation":True, "Description":"Storage checkpoint EventBridge queue delivery key", "KeyPolicy":{"Version":"2012-10-17", "Statement":[
                {"Effect":"Allow", "Principal":{"AWS":{"Fn::Sub":"arn:${AWS::Partition}:iam::${AWS::AccountId}:root"}}, "Action":"kms:*", "Resource":"*"},
                {"Effect":"Allow", "Principal":{"Service":"events.amazonaws.com"}, "Action":["kms:GenerateDataKey","kms:Decrypt"], "Resource":"*"}]}}}
        for queue_name in ["Queue", "DeliveryFailureQueue"]:
            resources[queue_name]["Properties"].pop("SqsManagedSseEnabled")
            resources[queue_name]["Properties"]["KmsMasterKeyId"] = att("QueueKey")
        resources["Role"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"].append({"Effect":"Allow", "Action":"kms:Decrypt", "Resource":att("QueueKey")})
        outputs["QueueKmsKeyArn"] = {"Value":att("QueueKey")}
    return {"AWSTemplateFormatVersion": "2010-09-09", "Description": "Independent synthetic " + mode + " checkpoint; no accepted-state persistence", "Parameters": {"CodeBucket": {"Type": "String"}, "CodeKey": {"Type": "String"}}, "Resources": resources, "Outputs": outputs}


if __name__ == "__main__":
    for mode in ["queue", "storage"]:
        path = Path(__file__).resolve().parent / f"checkpoint-{mode}.json"
        path.write_text(json.dumps(template(mode), indent=2) + "\n")
        print(path.name)
