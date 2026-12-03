from careflow.api import handle
from careflow.store import SQLiteStore


def test_status_does_not_accept_tenant_from_query_string():
    store=SQLiteStore()
    store.db.execute("INSERT INTO items VALUES (?,?)",('REF#T02#R1001','{"referralId":"R1001","revision":1,"service":"cardiology","status":"READY_FOR_REVIEW"}'))
    event={"requestContext":{"http":{"method":"GET"}},"rawPath":"/referrals/R1001",
           "pathParameters":{"referralId":"R1001"},"queryStringParameters":{"tenantId":"T02"}}
    assert handle(event,None,store,"bucket","T01")["statusCode"]==404
