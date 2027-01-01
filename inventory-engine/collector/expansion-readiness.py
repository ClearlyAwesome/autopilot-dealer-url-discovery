"""Prioritize new catalog sources without treating reported counts as unique inventory."""
import json
from pathlib import Path
from collections import Counter
q=json.loads(Path(__file__).with_name("remora-expansion-queue.json").read_text())
assert len({x["host"] for x in q})==len(q)
observed=[x for x in q if x["status"]=="sample_observed"]
ranked=sorted(observed,key=lambda x: -(x.get("reportedTotal") or 0))
print(json.dumps({"queueSize":len(q),"statusCounts":dict(Counter(x["status"] for x in q)),"reportedTotalBeforeOverlap":sum(x.get("reportedTotal") or 0 for x in q),"bulkAuthorized":sum(x.get("bulkAuthorized") is True and bool(x.get("bulkEvidence")) for x in q),"priorities":[{"host":x["host"],"reportedTotal":x.get("reportedTotal"),"nextAction":x["nextAction"]} for x in ranked]},indent=2))
