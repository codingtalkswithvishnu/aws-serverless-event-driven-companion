"""Explicit local control commands for synthetic jobs and administrative tasks."""
from .domain import ContractError, digest
from .operations import operation_key
from .store import ConcurrentWrite


def control_operation(store, tenant, operation_id, status):
    if status not in {"CANCELLED", "EXPIRED"}:
        raise ContractError("unsupported operation control")
    key = operation_key(tenant, operation_id)
    for _ in range(4):
        previous = store.get(key)
        if previous is None:
            raise ContractError("unknown operation")
        if previous["status"] == status or previous["status"] == "EXPIRED":
            return previous["status"]
        if status == "CANCELLED" and previous["status"] != "PENDING":
            return previous["status"]
        state = {k: previous[k] for k in ["pk", "entityType", "operationId", "tenantId", "payloadHash"]}
        state.update(status=status, revision=previous["revision"] + 1, retired=status == "EXPIRED")
        receipt = {"pk": f"OP_CONTROL#{tenant}#{operation_id}#{previous['revision']}", "entityType": "OP_CONTROL", "status": status}
        try:
            store.commit(receipt, None, state, previous)
            return status
        except ConcurrentWrite:
            continue
    raise ConcurrentWrite("operation control did not settle")


def close_task(store, tenant, referral_id, expected_revision):
    key = f"TASK#{tenant}#{referral_id}"
    previous = store.get(key)
    if previous is None or previous["revision"] != expected_revision:
        raise ContractError("task revision must match the reviewed task")
    if previous["status"] == "CLOSED":
        return "CLOSED"
    state = dict(previous, status="CLOSED")
    state["payloadHash"] = digest({k: v for k, v in state.items() if k != "payloadHash"})
    receipt = {"pk": f"TASK_CONTROL#{tenant}#{referral_id}#{expected_revision}", "entityType": "TASK_CONTROL", "status": "CLOSED"}
    store.commit(receipt, None, state, previous)
    return "CLOSED"
