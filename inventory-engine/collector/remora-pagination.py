"""Bounded evaluation of documented Remora search pagination. Aggregate only."""
import importlib.util
import json
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
spec=importlib.util.spec_from_file_location("catalog",Path(__file__).with_name("catalog-evaluation.py"))
catalog=importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)
BASE="https://forestlake.furymotors.com/mcp-search"
def rows_of(p):
    if not isinstance(p,dict): raise ValueError("response shape")
    for k in ("items","vehicles","results","listings","data"):
        if isinstance(p.get(k),list): return p[k]
    raise ValueError("rows missing")
def evaluate():
    rows=[]; seen=set(); reported=None; pages=0; reason="pilot_limit"
    for page in range(1,17):
        try:
            p=catalog.read(f"{BASE}?page={page}&per_page=25")
            batch=rows_of(p)
            if len(batch)>25: raise ValueError("page size exceeded")
            s=catalog.summary(p)
            totals=s.get("reportedTotals",{})
            if totals.get("page")!=page: raise ValueError("page mismatch")
            current=totals.get("total")
            if reported is None: reported=current
            elif current!=reported: reason="inventory_changed"; break
            ids={r.get("vin") for r in batch if isinstance(r,dict) and catalog.valid(r.get("vin"))}
            if ids & seen: reason="overlapping_pages"; break
            seen.update(ids); rows.extend(batch); pages+=1
            if not batch or page>=totals.get("total_pages",999): reason="end_of_pages"; break
            if page<16: time.sleep(5)
        except HTTPError as e:
            reason=f"http_{e.code}_stop"; break
        except (URLError,TimeoutError,ValueError,TypeError) as e:
            reason=type(e).__name__; break
    print(json.dumps({"source":"remora-forestlake","pagesAccepted":pages,"providerReportedTotal":reported,"stopReason":reason,"completeSnapshot":reason=="end_of_pages" and reported is not None and len(rows)==reported and len(seen)==reported,**catalog.summary(rows),"productionDisplayEnabled":False}))
if __name__=="__main__": evaluate()
