import pytest
from careflow.agent_tools import dispatch
from careflow.domain import ContractError
from careflow.store import SQLiteStore


def test_model_cannot_supply_tenant_or_request_write_tool():
    store=SQLiteStore()
    with pytest.raises(ContractError):dispatch("get_referral_status",{"tenantId":"T02","referralId":"R1001"},authenticated_tenant="T01",store=store)
    with pytest.raises(ContractError):dispatch("book_appointment",{},authenticated_tenant="T01",store=store)


def test_unavailable_status_is_not_invented():
    assert dispatch("get_referral_status",{"referralId":"R1001"},authenticated_tenant="T01",store=SQLiteStore())=={"status":"UNAVAILABLE"}
