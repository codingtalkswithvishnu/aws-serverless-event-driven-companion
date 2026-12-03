"""Bounded tools; authenticated tenant must come from verified server context."""
import re
from .domain import ContractError


def dispatch(name,arguments,*,authenticated_tenant,store):
    if name=="get_review_policy" and arguments=={}:
        return {"policyVersion":"synthetic-1","text":"A coordinator reviews the current accepted revision. No automated booking or clinical decision is permitted."}
    if name!="get_referral_status":
        raise ContractError("tool is not allowed")
    if not isinstance(arguments,dict) or set(arguments)!={"referralId"}:
        raise ContractError("invalid tool arguments")
    referral=arguments["referralId"]
    if not isinstance(referral,str) or not re.fullmatch(r"[A-Z][A-Z0-9]{1,31}",referral):
        raise ContractError("invalid referral identifier")
    state=store.get(f"REF#{authenticated_tenant}#{referral}")
    if not state:return {"status":"UNAVAILABLE"}
    return {k:state[k] for k in ("referralId","revision","service","status")}
