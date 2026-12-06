"""Guard classic EventBridge queue-target compatibility and distinct key access."""
from pathlib import Path
import json
from infra.checkpoints import template

ROOT = Path(__file__).resolve().parents[1]


def key_grants(key):
    return key['Properties']['KeyPolicy']['Statement']


def test_classic_target_and_delivery_failure_queues_use_the_retained_customer_key():
    resources = json.loads((ROOT/'infra/cloudformation.json').read_text())['Resources']
    key = resources['EventQueueKey']
    assert key['Type'] == 'AWS::KMS::Key' and key['DeletionPolicy'] == 'Retain'
    for name in ['IntakeQueue', 'AuditQueue', 'DeliveryDLQ']:
        props = resources[name]['Properties']
        assert props['KmsMasterKeyId'] == {'Fn::GetAtt':['EventQueueKey','Arn']}
        assert 'SqsManagedSseEnabled' not in props
    statements = key_grants(key)
    assert any(s['Principal'] == {'Service':'events.amazonaws.com'} and set(s['Action']) == {'kms:Decrypt','kms:GenerateDataKey'} for s in statements)
    # All classic rule queue targets and delivery DLQs resolve to those protected queues.
    queue_names = {name for name,r in resources.items() if r['Type']=='AWS::SQS::Queue'}
    for resource in resources.values():
        if resource['Type'] != 'AWS::Events::Rule': continue
        for target in resource['Properties']['Targets']:
            for arn in [target['Arn'], target.get('DeadLetterConfig',{}).get('Arn',{})]:
                name = arn.get('Fn::GetAtt',[''])[0]
                if name in queue_names:
                    assert resources[name]['Properties'].get('KmsMasterKeyId') == {'Fn::GetAtt':['EventQueueKey','Arn']}


def test_intake_gets_only_decrypt_on_this_key_and_relay_does_not_inherit_it():
    resources = json.loads((ROOT/'infra/cloudformation.json').read_text())['Resources']
    grants = resources['IntakeRole']['Properties']['Policies'][0]['PolicyDocument']['Statement']
    assert any(s['Action']==['kms:Decrypt'] and s['Resource']=={'Fn::GetAtt':['EventQueueKey','Arn']} for s in grants)
    relay = resources['RelayRole']['Properties']['Policies'][0]['PolicyDocument']['Statement']
    assert not any('kms:' in str(s['Action']) for s in relay)


def test_storage_checkpoint_has_its_own_key_and_consumer_grant():
    resources = template('storage')['Resources']
    assert resources['QueueKey']['DeletionPolicy']=='Retain'
    for name in ['Queue','DeliveryFailureQueue']:
        assert resources[name]['Properties']['KmsMasterKeyId']=={'Fn::GetAtt':['QueueKey','Arn']}
    grants=resources['Role']['Properties']['Policies'][0]['PolicyDocument']['Statement']
    assert any(s['Action']=='kms:Decrypt' and s['Resource']=={'Fn::GetAtt':['QueueKey','Arn']} for s in grants)


def test_queue_only_and_unrelated_extensions_keep_their_independent_encryption_choice():
    resources=template('queue')['Resources']
    assert 'QueueKey' not in resources
    assert resources['Queue']['Properties']['SqsManagedSseEnabled'] is True
