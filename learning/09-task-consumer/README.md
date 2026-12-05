# Observe one consumer effect through redelivery

Run `uv run --frozen python tools/task_demo.py` from the companion root. It commits
the first referral using the actual producer and then feeds its accepted event
to the optional consumer twice. Expect outcomes CREATED and REDELIVERY, one TASK
and one INBOX record. The task is synthetic administrative state, not a booking,
clinical decision or outbound communication.

The consumer writes its inbox and task atomically using the same small store port.
Its tests simulate a lost response after commit, then retry the same event and
assert there is still one task. Other tests prove rollback and stale-revision
protection. Run `uv run --frozen pytest -q tests/test_task_consumer.py`.

## Optional AWS subscription

The extension owns a separate queue, consumer, table, processing DLQ and subscription
delivery DLQ. It adds a subscription to the baseline topic without taking over the
original notification queue. First rebuild the runtime ZIP and record the new
hash; upload it through the approved artifact route. The revised baseline exposes
ReferralTopicArn. An older deployed baseline needs a reviewed template update or
an operator-provided value for that same topic; a new source output alone does
not update an existing AWS stack.

Set CAREFLOW_TOPIC_ARN from that baseline and CAREFLOW_HASH/CAREFLOW_ARTIFACT_BUCKET
from the reviewed artifact. Use the confirmed sandbox account and Region:

```bash
uv run --frozen python infra/extensions.py
uv run --frozen cfn-lint infra/task-consumer.json
aws cloudformation deploy --template-file infra/task-consumer.json \
  --stack-name careflow-tasks --capabilities CAPABILITY_IAM \
  --role-arn "$CAREFLOW_CF_ROLE" --parameter-overrides \
  "CodeBucket=$CAREFLOW_ARTIFACT_BUCKET" "CodeKey=careflow/$CAREFLOW_HASH.zip" \
  "TopicArn=$CAREFLOW_TOPIC_ARN"
uv run --frozen python tools/stack_outputs.py careflow-tasks
```

Deploy in the same account and Region as the selected topic. The deployment
identity needs approved subscription and resource-management access. The queue
policy permits SNS only from that topic, including its subscription failure path.
The worker role reads/deletes only its queue and reads/writes only its task table.
Its conditional transaction uses GetItem and PutItem, not broad database management.

Set CAREFLOW_TASK_TABLE from TableName. Submit one fresh synthetic referral to the
baseline and inspect the task under the operator identity:

```bash
aws dynamodb get-item --table-name "$CAREFLOW_TASK_TABLE" \
  --key '{"pk":{"S":"TASK#T01#R1001"}}' --consistent-read
```

Allow asynchronous delivery and compare revision and service with accepted state.
To exercise exact event redelivery, use the producer's retained event identity and
an owned recovery procedure; uploading another object is a new arrival, not the
same message. The old event must not downgrade an already newer task.

Use the separate subscription and processing failure destinations to diagnose
where responsibility stopped. Configure human alarm actions separately. Delete
the optional stack after the exercise; its table is retained and needs explicit
cleanup after preserving wanted synthetic task/inbox evidence. Cloud delivery,
permissions and subscription recovery remain AWS checks beyond the local tests.
