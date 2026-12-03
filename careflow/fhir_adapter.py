"""A narrow teaching adapter, not a FHIR conformance validator.

Source revision, authenticated tenant, and ingress time are integration metadata.
FHIR meta.versionId is deliberately never interpreted as a numeric revision.
"""
import re
from .domain import ContractError, validate


def from_service_request(resource, *, tenant_id, source_revision, received_at):
    if not isinstance(resource,dict) or resource.get("resourceType")!="ServiceRequest":
        raise ContractError("expected ServiceRequest")
    if resource.get("status")!="active" or resource.get("intent")!="order":
        raise ContractError("adapter handles active orders only")
    subject,code=resource.get("subject",{}),resource.get("code",{})
    if not isinstance(subject,dict) or not isinstance(code,dict):
        raise ContractError("expected structured subject and code")
    reference=subject.get("reference","")
    if not isinstance(reference,str):
        raise ContractError("expected textual Patient reference")
    match=re.fullmatch(r"Patient/([A-Z][A-Z0-9]{1,31})",reference)
    if not match:
        raise ContractError("expected local synthetic Patient reference")
    notes=resource.get("note",[])
    if not isinstance(notes,list) or any(not isinstance(n,dict) or not isinstance(n.get("text"),str) for n in notes):
        raise ContractError("expected textual notes")
    document={"tenantId":tenant_id,"referralId":resource.get("id"),"revision":source_revision,
              "patientToken":match.group(1),"service":code.get("text"),
              "receivedAt":received_at,"documentText":"\n".join(n["text"] for n in notes)}
    return validate(document)
