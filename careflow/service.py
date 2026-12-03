from .domain import ContractError, decide, digest, make_outbox, state_key, validate
from .store import ConcurrentWrite


def process_document(store, pointer, document):
    arrival = digest(pointer)
    key = "RECEIPT#" + arrival
    for _ in range(4):
        existing = store.get(key)
        if existing:
            return "REDELIVERY"
        try:
            valid = validate(document)
            previous = store.get(state_key(valid))
        except ContractError:
            previous = None
        decision = decide(document, previous)
        receipt = {"pk": key, "entityType": "RECEIPT", "outcome": decision.outcome,
                   "object": pointer}
        outbox = make_outbox(arrival, decision, document, pointer)
        try:
            store.commit(receipt, outbox, decision.state, previous)
            return decision.outcome
        except ConcurrentWrite:
            continue
    raise ConcurrentWrite("concurrent update did not settle; retry delivery")
