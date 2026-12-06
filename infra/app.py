"""CDK source for the exact CloudFormation checkpoint supplied with the book.

Run with Python from the repository root. CDK requires a supported Node.js LTS.
The application ZIP is uploaded separately, so synthesis needs no AWS credentials.
"""
from pathlib import Path
import json
import aws_cdk as cdk
from aws_cdk import aws_s3 as s3, aws_sqs as sqs, aws_sns as sns
from aws_cdk import aws_dynamodb as ddb, aws_lambda as lam
from aws_cdk import aws_events as events, aws_iam as iam, aws_logs as logs
from aws_cdk import aws_cloudwatch as cw, aws_kms as kms


class CareFlowStack(cdk.Stack):
    def __init__(self, scope, identifier, **kwargs):
        super().__init__(scope, identifier, **kwargs)
        code_bucket = cdk.CfnParameter(self, "CodeBucket", type="String", description="S3 bucket containing the immutable code ZIP")
        code_key = cdk.CfnParameter(self, "CodeKey", type="String", description="Content-addressed object key for the code ZIP")
        bucket = s3.CfnBucket(self, "IntakeBucket",
            versioning_configuration=s3.CfnBucket.VersioningConfigurationProperty(status="Enabled"),
            bucket_encryption=s3.CfnBucket.BucketEncryptionProperty(server_side_encryption_configuration=[
                s3.CfnBucket.ServerSideEncryptionRuleProperty(server_side_encryption_by_default=
                    s3.CfnBucket.ServerSideEncryptionByDefaultProperty(sse_algorithm="AES256"))]),
            public_access_block_configuration=s3.CfnBucket.PublicAccessBlockConfigurationProperty(
                block_public_acls=True, block_public_policy=True, ignore_public_acls=True, restrict_public_buckets=True),
            notification_configuration=s3.CfnBucket.NotificationConfigurationProperty(event_bridge_configuration=
                s3.CfnBucket.EventBridgeConfigurationProperty(event_bridge_enabled=True)))
        bucket.apply_removal_policy(cdk.RemovalPolicy.RETAIN)
        s3.CfnBucketPolicy(self, "BucketPolicy", bucket=bucket.ref, policy_document={"Version":"2012-10-17", "Statement":[{
            "Effect":"Deny", "Principal":"*", "Action":"s3:*", "Resource":[bucket.attr_arn, cdk.Fn.join("",[bucket.attr_arn,"/*"])],
            "Condition":{"Bool":{"aws:SecureTransport":"false"}}}]})
        table = ddb.CfnTable(self, "StateTable", billing_mode="PAY_PER_REQUEST",
            key_schema=[ddb.CfnTable.KeySchemaProperty(attribute_name="pk", key_type="HASH")],
            attribute_definitions=[ddb.CfnTable.AttributeDefinitionProperty(attribute_name="pk", attribute_type="S")],
            stream_specification=ddb.CfnTable.StreamSpecificationProperty(stream_view_type="NEW_IMAGE"),
            point_in_time_recovery_specification=ddb.CfnTable.PointInTimeRecoverySpecificationProperty(point_in_time_recovery_enabled=True),
            sse_specification=ddb.CfnTable.SSESpecificationProperty(sse_enabled=True))
        table.apply_removal_policy(cdk.RemovalPolicy.RETAIN)
        bus = events.CfnEventBus(self, "DomainBus", name=cdk.Fn.sub("${AWS::StackName}-domain"))

        queue_key = kms.CfnKey(self, "EventQueueKey", enable_key_rotation=True,
            description="Key for classic EventBridge queue targets and delivery failures",
            key_policy={"Version":"2012-10-17", "Statement":[
                {"Sid":"EnableAccountIAM", "Effect":"Allow", "Principal":{"AWS":cdk.Fn.sub("arn:${AWS::Partition}:iam::${AWS::AccountId}:root")}, "Action":"kms:*", "Resource":"*"},
                {"Sid":"AllowEventBridgeDelivery", "Effect":"Allow", "Principal":{"Service":"events.amazonaws.com"}, "Action":["kms:GenerateDataKey","kms:Decrypt"], "Resource":"*"}]})
        queue_key.apply_removal_policy(cdk.RemovalPolicy.RETAIN)

        def queue(name, visibility=180, redrive=None, retention=1209600, event_target=False):
            return sqs.CfnQueue(self, name, visibility_timeout=visibility,
                message_retention_period=retention, receive_message_wait_time_seconds=20,
                redrive_policy=redrive, **({"kms_master_key_id":queue_key.attr_arn} if event_target else {"sqs_managed_sse_enabled":True}))

        intake_dlq = queue("IntakeDLQ")
        delivery_dlq = queue("DeliveryDLQ", event_target=True)
        relay_dlq = queue("RelayFailureQueue")
        subscription_dlq = queue("SubscriptionDLQ")
        intake_q = queue("IntakeQueue", event_target=True, retention=345600, redrive={"deadLetterTargetArn":intake_dlq.attr_arn,"maxReceiveCount":5})
        notify_q = queue("NotificationQueue")
        audit_q = queue("AuditQueue", event_target=True)
        topic = sns.CfnTopic(self, "ReferralTopic")
        subscription = sns.CfnSubscription(self, "NotificationSubscription", protocol="sqs", endpoint=notify_q.attr_arn,
            topic_arn=topic.ref, raw_message_delivery=True,
            redrive_policy={"deadLetterTargetArn":subscription_dlq.attr_arn})
        sns_policy = sns.CfnTopicPolicy(self, "TopicPolicy", topics=[topic.ref], policy_document={"Version":"2012-10-17","Statement":[{
            "Effect":"Allow","Principal":{"Service":"events.amazonaws.com"},"Action":"sns:Publish","Resource":topic.ref,
            "Condition":{"ArnEquals":{"aws:SourceArn":cdk.Fn.sub("arn:${AWS::Partition}:events:${AWS::Region}:${AWS::AccountId}:rule/${AWS::StackName}-domain/${AWS::StackName}-accepted")}}}]})

        def role(name, statements):
            return iam.CfnRole(self, name, assume_role_policy_document={"Version":"2012-10-17","Statement":[{
                "Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]},
                policies=[iam.CfnRole.PolicyProperty(policy_name="application", policy_document={"Version":"2012-10-17","Statement":statements})])

        def allow(actions, resources):
            return {"Effect":"Allow", "Action":actions, "Resource":resources}

        def log_group(suffix):
            return logs.CfnLogGroup(self,suffix+"Logs", log_group_name=cdk.Fn.sub("/aws/lambda/${AWS::StackName}-"+suffix.lower()), retention_in_days=14)

        intake_log, relay_log = log_group("Intake"), log_group("Relay")
        intake_role = role("IntakeRole",[
            allow(["logs:CreateLogStream","logs:PutLogEvents"],intake_log.attr_arn),
            allow(["s3:GetObjectVersion"],cdk.Fn.join("",[bucket.attr_arn,"/incoming/*"])),
            allow(["dynamodb:GetItem","dynamodb:PutItem"],table.attr_arn),
            allow(["kms:Decrypt"],queue_key.attr_arn),
            allow(["sqs:ReceiveMessage","sqs:DeleteMessage","sqs:GetQueueAttributes"],intake_q.attr_arn)])
        relay_role = role("RelayRole",[
            allow(["logs:CreateLogStream","logs:PutLogEvents"],relay_log.attr_arn),
            allow(["dynamodb:DescribeStream","dynamodb:GetRecords","dynamodb:GetShardIterator"],table.attr_stream_arn),
            allow(["dynamodb:ListStreams"],"*"),
            allow(["events:PutEvents"],bus.attr_arn),
            allow(["sqs:SendMessage"],relay_dlq.attr_arn)])
        code = lam.CfnFunction.CodeProperty(s3_bucket=code_bucket.value_as_string, s3_key=code_key.value_as_string)
        intake = lam.CfnFunction(self,"IntakeFunction",function_name=cdk.Fn.sub("${AWS::StackName}-intake"),
            code=code,role=intake_role.attr_arn,runtime="python3.13",handler="careflow.handlers.intake",timeout=30,memory_size=256,
            reserved_concurrent_executions=5,environment=lam.CfnFunction.EnvironmentProperty(variables={"TABLE_NAME":table.ref,"INTAKE_BUCKET":bucket.ref,"METRIC_STACK":cdk.Fn.ref("AWS::StackName")}))
        relay = lam.CfnFunction(self,"RelayFunction",function_name=cdk.Fn.sub("${AWS::StackName}-relay"),
            code=code,role=relay_role.attr_arn,runtime="python3.13",handler="careflow.handlers.relay",timeout=30,memory_size=256,
            environment=lam.CfnFunction.EnvironmentProperty(variables={"BUS_NAME":bus.ref,"METRIC_STACK":cdk.Fn.ref("AWS::StackName")}))
        intake.add_resource_dependency(intake_log); relay.add_resource_dependency(relay_log)
        lam.CfnEventSourceMapping(self,"IntakeMapping",function_name=intake.ref,event_source_arn=intake_q.attr_arn,
            batch_size=5,function_response_types=["ReportBatchItemFailures"],scaling_config=lam.CfnEventSourceMapping.ScalingConfigProperty(maximum_concurrency=5))
        lam.CfnEventSourceMapping(self,"OutboxMapping",function_name=relay.ref,event_source_arn=table.attr_stream_arn,
            starting_position="TRIM_HORIZON",batch_size=10,maximum_retry_attempts=5,maximum_record_age_in_seconds=3600,
            bisect_batch_on_function_error=True,function_response_types=["ReportBatchItemFailures"],
            destination_config=lam.CfnEventSourceMapping.DestinationConfigProperty(on_failure=lam.CfnEventSourceMapping.OnFailureProperty(destination=relay_dlq.attr_arn)))

        retry = events.CfnRule.RetryPolicyProperty(maximum_event_age_in_seconds=3600,maximum_retry_attempts=10)
        dlq = events.CfnRule.DeadLetterConfigProperty(arn=delivery_dlq.attr_arn)
        s3_rule = events.CfnRule(self,"S3Rule",event_bus_name="default",name=cdk.Fn.sub("${AWS::StackName}-s3"),
            event_pattern={"source":["aws.s3"],"detail-type":["Object Created"],"detail":{"bucket":{"name":[bucket.ref]},"object":{"key":[{"wildcard":"incoming/*.json"}]}}},
            targets=[events.CfnRule.TargetProperty(id="intake",arn=intake_q.attr_arn,retry_policy=retry,dead_letter_config=dlq,
                input_transformer=events.CfnRule.InputTransformerProperty(input_paths_map={"bucket":"$.detail.bucket.name","key":"$.detail.object.key","version":"$.detail.object.version-id"},
                    input_template='{"bucket": "<bucket>", "key": "<key>", "versionId": "<version>"}'))])
        accepted_rule = events.CfnRule(self,"AcceptedRule",event_bus_name=bus.ref,name=cdk.Fn.sub("${AWS::StackName}-accepted"),
            event_pattern={"source":["careflow.intake"],"detail-type":["ReferralAccepted","ReferralUpdated"]},
            targets=[events.CfnRule.TargetProperty(id="notify",arn=topic.ref,retry_policy=retry,dead_letter_config=dlq)])
        accepted_rule.add_resource_dependency(sns_policy)
        audit_rule = events.CfnRule(self,"AuditRule",event_bus_name=bus.ref,name=cdk.Fn.sub("${AWS::StackName}-audit"),
            event_pattern={"source":["careflow.intake"]},targets=[events.CfnRule.TargetProperty(id="audit",arn=audit_q.attr_arn,retry_policy=retry,dead_letter_config=dlq)])
        statements = []
        for source, target, principal in [(s3_rule.attr_arn,intake_q.attr_arn,"events.amazonaws.com"),
            (s3_rule.attr_arn,delivery_dlq.attr_arn,"events.amazonaws.com"),
            (accepted_rule.attr_arn,delivery_dlq.attr_arn,"events.amazonaws.com"),
            (audit_rule.attr_arn,delivery_dlq.attr_arn,"events.amazonaws.com"),
            (audit_rule.attr_arn,audit_q.attr_arn,"events.amazonaws.com"),
            (topic.ref,notify_q.attr_arn,"sns.amazonaws.com"),
            (topic.ref,subscription_dlq.attr_arn,"sns.amazonaws.com")]:
            statements.append({"Effect":"Allow","Principal":{"Service":principal},"Action":"sqs:SendMessage","Resource":target,
                               "Condition":{"ArnEquals":{"aws:SourceArn":source}}})
        sqs.CfnQueuePolicy(self,"DeliveryPolicies",queues=[intake_q.ref,delivery_dlq.ref,audit_q.ref,notify_q.ref,subscription_dlq.ref],
                           policy_document={"Version":"2012-10-17","Statement":statements})
        for logical, q in [("Intake",intake_dlq),("Delivery",delivery_dlq),("Relay",relay_dlq),("Subscription",subscription_dlq)]:
            cw.CfnAlarm(self,logical+"FailureAlarm",comparison_operator="GreaterThanThreshold",evaluation_periods=1,
                metric_name="ApproximateNumberOfMessagesVisible",namespace="AWS/SQS",period=60,statistic="Maximum",threshold=0,
                treat_missing_data="notBreaching",dimensions=[cw.CfnAlarm.DimensionProperty(name="QueueName",value=q.attr_queue_name)])
        cw.CfnAlarm(self,"IntakeAgeAlarm",comparison_operator="GreaterThanThreshold",evaluation_periods=2,
            metric_name="ApproximateAgeOfOldestMessage",namespace="AWS/SQS",period=60,statistic="Maximum",threshold=120,
            treat_missing_data="notBreaching",dimensions=[cw.CfnAlarm.DimensionProperty(name="QueueName",value=intake_q.attr_queue_name)])
        dashboard = cw.CfnDashboard(self,"Dashboard",dashboard_name=cdk.Fn.sub("${AWS::StackName}-${AWS::Region}-operations"),
            dashboard_body=cdk.Fn.to_json_string({"widgets":[
                {"type":"metric","x":0,"y":0,"width":12,"height":6,"properties":{"title":"Intake and relay errors / throttles",
                 "region":self.region,"period":60,"stat":"Sum","metrics":[
                    ["AWS/Lambda","Errors","FunctionName",intake.ref],
                    ["AWS/Lambda","Throttles","FunctionName",intake.ref],
                    ["AWS/Lambda","Errors","FunctionName",relay.ref]]}},
                {"type":"metric","x":12,"y":0,"width":12,"height":6,"properties":{"title":"Intake waiting time",
                 "region":self.region,"period":60,"stat":"Maximum","metrics":[
                    ["AWS/SQS","ApproximateAgeOfOldestMessage","QueueName",intake_q.attr_queue_name]]}},
                {"type":"metric","x":0,"y":6,"width":24,"height":6,"properties":{"title":"Recovery queue visible messages",
                 "region":self.region,"period":60,"stat":"Maximum","metrics":[
                    ["AWS/SQS","ApproximateNumberOfMessagesVisible","QueueName",q.attr_queue_name]
                    for q in (intake_dlq,delivery_dlq,relay_dlq,subscription_dlq)]}}
            ]}))
        logs.CfnQueryDefinition(self,"OutcomeQuery",name=cdk.Fn.sub("${AWS::StackName}/outcomes"),
            log_group_names=[intake_log.ref,relay_log.ref],query_string=
            "fields @timestamp, stage, correlationId, eventId, outcome, messageId, requestId\n| filter ispresent(stage)\n| sort @timestamp asc\n| limit 200")
        for name, value in {"QueueKmsKeyArn":queue_key.attr_arn,"ReferralTopicArn":topic.ref,"BucketName":bucket.ref,"TableName":table.ref,"BusName":bus.ref,"IntakeQueueUrl":intake_q.ref,
                            "IntakeDLQUrl":intake_dlq.ref,"DeliveryDLQUrl":delivery_dlq.ref,"RelayFailureQueueUrl":relay_dlq.ref,"SubscriptionDLQUrl":subscription_dlq.ref,
                            "NotificationQueueUrl":notify_q.ref,"AuditQueueUrl":audit_q.ref}.items():
            cdk.CfnOutput(self,name,value=value)
        cdk.CfnOutput(self,"DashboardName",value=dashboard.ref)


if __name__ == "__main__":
    app = cdk.App(outdir="cdk.out", analytics_reporting=False)
    stack = CareFlowStack(app,"CareFlow",description="CareFlow synthetic referral intake; classic EventBridge baseline")
    assembly = app.synth()
    template = assembly.get_stack_by_name(stack.stack_name).template
    # CDK bootstrap metadata is not needed: no CDK asset references are used.
    path = Path("infra/cloudformation.json")
    path.write_text(json.dumps(template,indent=2)+"\n")
    print(path)
