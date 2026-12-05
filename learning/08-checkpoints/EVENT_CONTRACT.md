# Evolve the event without breaking its consumer

`careflow/contracts/domain-event-v1.json` defines the business contract with JSON
Schema. The checked fixture `fixtures/events/accepted-v1.json` shows a complete
synthetic EventBridge-shaped delivery, including transport fields and business
detail. Its envelope ID is illustrative, not issued by AWS.

Run `uv run --frozen python tools/check_contracts.py`. Expect acceptance for the
historical version-1 event and its additive-field variant, and refusal for missing
identity, changed revision type, mismatched outcome and unsupported version.
CI runs those fixtures and the corresponding behavioral tests.

Transport fields and new optional detail fields are allowed. Required business
fields retain their meaning and type. An additional field therefore stays on
version 1, while changing revision into an unrelated arrival counter cannot be
made compatible merely by keeping it numeric. Semantic changes need an agreed
new contract and a supported transition even when schema validation succeeds.

The relay validates the normalized business representation before publishing.
The optional task consumer validates again before changing state. The schema is
packaged with the runtime, not fetched from the internet. This is application
validation; discovering or registering a schema on a classic bus does not impose
these checks on arbitrary producers. New event versions need their own supported
schema and interpretation before they are accepted.

The strict incoming document and tolerant additive event fields are deliberate
different contracts. Valid JSON is not enough for either. Nor can a schema prove
that the producer truly committed a referral or that a caller is authorized.
