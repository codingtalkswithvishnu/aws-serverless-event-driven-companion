"""Execute six arrivals against a real SQLite transaction store."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from careflow.domain import strict_json
from careflow.service import process_document
from careflow.store import SQLiteStore

root=Path(__file__).resolve().parents[1]
store=SQLiteStore()
for path in sorted((root/"fixtures/documents").glob("*.json")):
    pointer={"bucket":"synthetic-intake","key":"incoming/"+path.name,"versionId":"version-"+path.stem}
    print(path.name,process_document(store,pointer,strict_json(path.read_text())))
states=store.list_prefix("REF#")
print(json.dumps({"referrals":len(states),"receipts":len(store.list_prefix("RECEIPT#")),
                  "outboxEvents":len(store.list_prefix("OUTBOX#")),
                  "revisions":{s["referralId"]:s["revision"] for s in states}},sort_keys=True))
