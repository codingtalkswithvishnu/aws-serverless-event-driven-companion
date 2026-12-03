from pathlib import Path
import pytest
from careflow.domain import strict_json,ContractError
from careflow.fhir_adapter import from_service_request


def resource():
    return strict_json((Path(__file__).resolve().parents[1]/"fixtures/service-request.json").read_text())


def test_fhir_adapter_uses_integration_revision_and_ingress_time():
    doc=from_service_request(resource(),tenant_id="T01",source_revision=7,received_at="2026-01-05T10:00:00Z")
    assert doc["revision"]==7
    assert doc["receivedAt"]=="2026-01-05T10:00:00Z"
    assert doc["referralId"]=="R1001"


def test_cancellation_needs_its_own_business_contract():
    r=resource();r["status"]="revoked"
    with pytest.raises(ContractError):from_service_request(r,tenant_id="T01",source_revision=2,received_at="2026-01-05T10:00:00Z")


@pytest.mark.parametrize("value",[None,[],"Patient/P001",7])
def test_malformed_subject_is_a_contract_failure(value):
    r=resource();r["subject"]=value
    with pytest.raises(ContractError):from_service_request(r,tenant_id="T01",source_revision=1,received_at="2026-01-05T10:00:00Z")
