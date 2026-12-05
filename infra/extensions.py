"""Independent optional teaching extensions; generation performs no AWS calls."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from infra.checkpoints import template


def task_template():
    result = template("queue")
    result["Description"] = "Optional synthetic task consumer with atomic inbox and task state"
    result["Parameters"]["TopicArn"] = {"Type": "String", "Description": "Same-account/Region baseline ReferralTopicArn output"}
    resources = result["Resources"]
    resources["Table"] = {"Type": "AWS::DynamoDB::Table", "DeletionPolicy": "Retain", "UpdateReplacePolicy": "Retain", "Properties": {
        "BillingMode": "PAY_PER_REQUEST", "AttributeDefinitions": [{"AttributeName": "pk", "AttributeType": "S"}], "KeySchema": [{"AttributeName": "pk", "KeyType": "HASH"}], "SSESpecification": {"SSEEnabled": True}, "PointInTimeRecoverySpecification": {"PointInTimeRecoveryEnabled": True}}}
    resources["Worker"]["Properties"].update(Handler="careflow.task_consumer.handler", Environment={"Variables": {"TABLE_NAME": {"Ref": "Table"}}})
    resources["Role"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"].append({"Effect": "Allow", "Action": ["dynamodb:GetItem", "dynamodb:PutItem"], "Resource": {"Fn::GetAtt": ["Table", "Arn"]}})
    resources["Subscription"] = {"Type": "AWS::SNS::Subscription", "Properties": {"TopicArn": {"Ref": "TopicArn"}, "Protocol": "sqs", "Endpoint": {"Fn::GetAtt": ["Queue", "Arn"]}, "RawMessageDelivery": True}}
    resources["QueuePolicy"] = {"Type": "AWS::SQS::QueuePolicy", "Properties": {"Queues": [{"Ref": "Queue"}], "PolicyDocument": {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "sns.amazonaws.com"}, "Action": "sqs:SendMessage", "Resource": {"Fn::GetAtt": ["Queue", "Arn"]}, "Condition": {"ArnEquals": {"aws:SourceArn": {"Ref": "TopicArn"}}}}]}}}
    resources["SubscriptionFailureQueue"] = {"Type": "AWS::SQS::Queue", "Properties": {"SqsManagedSseEnabled": True, "MessageRetentionPeriod": 1209600}}
    resources["Subscription"]["Properties"]["RedrivePolicy"] = {"deadLetterTargetArn": {"Fn::GetAtt": ["SubscriptionFailureQueue", "Arn"]}}
    resources["QueuePolicy"]["Properties"]["Queues"].append({"Ref": "SubscriptionFailureQueue"})
    import copy
    failure_grant = copy.deepcopy(resources["QueuePolicy"]["Properties"]["PolicyDocument"]["Statement"][0])
    failure_grant["Resource"] = {"Fn::GetAtt": ["SubscriptionFailureQueue", "Arn"]}
    resources["QueuePolicy"]["Properties"]["PolicyDocument"]["Statement"].append(failure_grant)
    resources["SubscriptionAlarm"] = copy.deepcopy(resources["FailureAlarm"])
    resources["SubscriptionAlarm"]["Properties"]["Dimensions"][0]["Value"] = {"Fn::GetAtt": ["SubscriptionFailureQueue", "QueueName"]}
    result["Outputs"]["SubscriptionFailureQueueUrl"] = {"Value": {"Ref": "SubscriptionFailureQueue"}}
    result["Outputs"]["TableName"] = {"Value": {"Ref": "Table"}}
    return result


def observability_template():
    ref = lambda name: {"Ref": name}
    dimensions = [{"Name": "Stack", "Value": ref("BaselineStackName")}, {"Name": "Stage", "Value": "intake"}]
    actions = {"Fn::If": ["HasTopic", [ref("AlarmTopicArn")], []]}
    common = {"Namespace": "CareFlow/Work", "Dimensions": dimensions, "Period": 60, "EvaluationPeriods": 1,
              "ComparisonOperator": "GreaterThanThreshold", "TreatMissingData": "notBreaching", "AlarmActions": actions}
    return {"AWSTemplateFormatVersion": "2010-09-09", "Description": "Optional record outcome and observed object-to-decision alarms",
            "Parameters": {"BaselineStackName": {"Type": "String"}, "AlarmTopicArn": {"Type": "String", "Default": ""},
                           "LatencyMilliseconds": {"Type": "Number", "Default": 30000, "MinValue": 1}},
            "Conditions": {"HasTopic": {"Fn::Not": [{"Fn::Equals": [ref("AlarmTopicArn"), ""]}]}},
            "Resources": {
                "RecordDashboard": {"Type": "AWS::CloudWatch::Dashboard", "Properties": {"DashboardBody": {"Fn::Sub": json.dumps({"widgets": [
                    {"type": "metric", "x": 0, "y": 0, "width": 12, "height": 6, "properties": {"title": "Intake record outcomes", "region": "${AWS::Region}", "period": 60, "stat": "Sum", "metrics": [["CareFlow/Work", name, "Stack", "${BaselineStackName}", "Stage", "intake"] for name in ["Attempts", "CompletedRecords", "RetryRecords", "BusinessRejections"]]}},
                    {"type": "metric", "x": 12, "y": 0, "width": 12, "height": 6, "properties": {"title": "Observed object-to-decision p95 (not completeness)", "region": "${AWS::Region}", "period": 60, "stat": "p95", "metrics": [["CareFlow/Work", "ObjectToDecisionMilliseconds", "Stack", "${BaselineStackName}", "Stage", "intake"]]}}
                ]})}}},
                "RecordRetryAlarm": {"Type": "AWS::CloudWatch::Alarm", "Properties": {**common, "MetricName": "RetryRecords", "Statistic": "Sum", "Threshold": 0}},
                "ObservedLatencyAlarm": {"Type": "AWS::CloudWatch::Alarm", "Properties": {**common, "MetricName": "ObjectToDecisionMilliseconds", "ExtendedStatistic": "p95", "Threshold": ref("LatencyMilliseconds"), "EvaluateLowSampleCountPercentile": "ignore"}}},
            "Outputs": {"RetryAlarmName": {"Value": ref("RecordRetryAlarm")}, "LatencyAlarmName": {"Value": ref("ObservedLatencyAlarm")}}}


def operations_template():
    import copy
    result = template("queue")
    result["Description"] = "Independent synthetic validation jobs with durable operation status"
    r = result["Resources"]
    ref = lambda name: {"Ref": name}
    att = lambda name: {"Fn::GetAtt": [name, "Arn"]}
    r["Table"] = {"Type": "AWS::DynamoDB::Table", "DeletionPolicy": "Retain", "UpdateReplacePolicy": "Retain", "Properties": {
        "BillingMode": "PAY_PER_REQUEST", "AttributeDefinitions": [{"AttributeName": "pk", "AttributeType": "S"}], "KeySchema": [{"AttributeName": "pk", "KeyType": "HASH"}], "SSESpecification": {"SSEEnabled": True}, "StreamSpecification": {"StreamViewType": "NEW_IMAGE"}}}
    r["Worker"]["Properties"].update(Handler="careflow.operations.worker", Environment={"Variables": {"TABLE_NAME": ref("Table")}})
    r["Role"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"].append({"Effect": "Allow", "Action": ["dynamodb:GetItem", "dynamodb:PutItem"], "Resource": att("Table")})
    r["ApiLogs"] = {"Type": "AWS::Logs::LogGroup", "Properties": {"LogGroupName": {"Fn::Sub": "/aws/lambda/${AWS::StackName}-api"}, "RetentionInDays": 7}}
    r["ApiRole"] = copy.deepcopy(r["Role"])
    r["ApiRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"] = [
        {"Effect": "Allow", "Action": ["logs:CreateLogStream", "logs:PutLogEvents"], "Resource": att("ApiLogs")},
        {"Effect": "Allow", "Action": ["dynamodb:GetItem", "dynamodb:PutItem"], "Resource": att("Table"), "Condition": {"ForAllValues:StringLike": {"dynamodb:LeadingKeys": ["OP#T01#*", "REQUEST#T01#*", "JOB_OUTBOX#T01#*"]}}}]
    r["ApiFunction"] = {"Type": "AWS::Lambda::Function", "DependsOn": "ApiLogs", "Properties": {"FunctionName": {"Fn::Sub": "${AWS::StackName}-api"}, "Runtime": "python3.13", "Handler": "careflow.operations.api_handler", "Timeout": 30, "MemorySize": 256,
        "Role": att("ApiRole"), "Code": {"S3Bucket": ref("CodeBucket"), "S3Key": ref("CodeKey")}, "Environment": {"Variables": {"TABLE_NAME": ref("Table"), "SAMPLE_TENANT": "T01"}}}}
    r["Api"] = {"Type": "AWS::ApiGatewayV2::Api", "Properties": {"ProtocolType": "HTTP"}}
    r["Integration"] = {"Type": "AWS::ApiGatewayV2::Integration", "Properties": {"ApiId": ref("Api"), "IntegrationType": "AWS_PROXY", "IntegrationUri": att("ApiFunction"), "PayloadFormatVersion": "2.0"}}
    for name, route in [("SubmitRoute", "POST /operations"), ("StatusRoute", "GET /operations/{operationId}")]:
        r[name] = {"Type": "AWS::ApiGatewayV2::Route", "Properties": {"ApiId": ref("Api"), "RouteKey": route, "AuthorizationType": "AWS_IAM", "Target": {"Fn::Join": ["/", ["integrations", ref("Integration")]]}}}
    r["Stage"] = {"Type": "AWS::ApiGatewayV2::Stage", "Properties": {"ApiId": ref("Api"), "StageName": "$default", "AutoDeploy": True, "DefaultRouteSettings": {"ThrottlingBurstLimit": 10, "ThrottlingRateLimit": 5}}}
    r["ApiPermission"] = {"Type": "AWS::Lambda::Permission", "Properties": {"FunctionName": ref("ApiFunction"), "Action": "lambda:InvokeFunction", "Principal": "apigateway.amazonaws.com", "SourceArn": {"Fn::Sub": "arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:${Api}/*/*/*"}}}
    r["DispatchFailureQueue"] = {"Type": "AWS::SQS::Queue", "Properties": {"SqsManagedSseEnabled": True, "MessageRetentionPeriod": 1209600}}
    r["DispatchLogs"] = {"Type": "AWS::Logs::LogGroup", "Properties": {"LogGroupName": {"Fn::Sub": "/aws/lambda/${AWS::StackName}-dispatch"}, "RetentionInDays": 7}}
    r["DispatchRole"] = copy.deepcopy(r["Role"])
    r["DispatchRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"] = [
        {"Effect": "Allow", "Action": ["logs:CreateLogStream", "logs:PutLogEvents"], "Resource": att("DispatchLogs")},
        {"Effect": "Allow", "Action": ["dynamodb:DescribeStream", "dynamodb:GetRecords", "dynamodb:GetShardIterator"], "Resource": {"Fn::GetAtt": ["Table", "StreamArn"]}},
        {"Effect": "Allow", "Action": "dynamodb:ListStreams", "Resource": "*"},
        {"Effect": "Allow", "Action": "sqs:SendMessage", "Resource": [att("Queue"), att("DispatchFailureQueue")]}]
    r["DispatchFunction"] = {"Type": "AWS::Lambda::Function", "DependsOn": "DispatchLogs", "Properties": {"FunctionName": {"Fn::Sub": "${AWS::StackName}-dispatch"}, "Runtime": "python3.13", "Handler": "careflow.operations.dispatch", "Timeout": 30, "MemorySize": 256,
        "Role": att("DispatchRole"), "Code": {"S3Bucket": ref("CodeBucket"), "S3Key": ref("CodeKey")}, "Environment": {"Variables": {"QUEUE_URL": ref("Queue")}}}}
    r["DispatchMapping"] = {"Type": "AWS::Lambda::EventSourceMapping", "Properties": {"FunctionName": ref("DispatchFunction"), "EventSourceArn": {"Fn::GetAtt": ["Table", "StreamArn"]}, "StartingPosition": "TRIM_HORIZON", "BatchSize": 10, "MaximumRetryAttempts": 3, "MaximumRecordAgeInSeconds": 600, "FunctionResponseTypes": ["ReportBatchItemFailures"], "DestinationConfig": {"OnFailure": {"Destination": att("DispatchFailureQueue")}}}}
    result["Outputs"].update(TableName={"Value": ref("Table")}, ApiUrl={"Value": {"Fn::GetAtt": ["Api", "ApiEndpoint"]}}, DispatchFailureQueueUrl={"Value": ref("DispatchFailureQueue")})
    return result


def authorized_operations_template():
    result = operations_template()
    result["Description"] = "Optional IAM caller binding for T01 synthetic operation jobs"
    result["Parameters"]["AllowedCallerArn"] = {"Type": "String", "Default": "", "Description": "Exact approved IAM user or STS assumed-role session ARN; empty denies all callers"}
    props = result["Resources"]["ApiFunction"]["Properties"]
    props["Handler"] = "careflow.authorization.api_handler"
    props["Environment"]["Variables"].update(ALLOWED_CALLER_ARN={"Ref": "AllowedCallerArn"}, EXPECTED_API_ID={"Ref": "Api"})
    return result


if __name__ == "__main__":
    path = Path(__file__).resolve().parent / "task-consumer.json"
    path.write_text(json.dumps(task_template(), indent=2) + "\n")
    print(path.name)
    path = Path(__file__).resolve().parent / "observability.json"
    path.write_text(json.dumps(observability_template(), indent=2) + "\n")
    print(path.name)
    path = Path(__file__).resolve().parent / "operations.json"
    path.write_text(json.dumps(operations_template(), indent=2) + "\n")
    print(path.name)

    path = Path(__file__).resolve().parent / "authorized-operations.json"
    path.write_text(json.dumps(authorized_operations_template(), indent=2) + "\n")
    print(path.name)
