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
    rows=[]; seen=set(); reported=None; pages=0; reason="incomplete"; page=1; expected_pages=None
    while True:
        try:
            p=catalog.read(f"{BASE}?page={page}&per_page=25")
            batch=rows_of(p)
            if len(batch)>25: raise ValueError("page size exceeded")
            s=catalog.summary(p)
            totals=s.get("reportedTotals",{})
            if totals.get("page")!=page: raise ValueError("page mismatch")
            current=totals.get("total")
            if type(current) is not int or current<0 or type(totals.get("total_pages")) is not int: raise ValueError("pagination metadata missing")
            if reported is None: reported=current; expected_pages=totals["total_pages"]
            elif expected_pages!=totals["total_pages"]: reason="page_count_changed"; break
            elif current!=reported: reason="inventory_changed"; break
            ids={r.get("vin") for r in batch if isinstance(r,dict) and catalog.valid(r.get("vin"))}
            if ids & seen: reason="overlapping_pages"; break
            seen.update(ids); rows.extend(batch); pages+=1
            if page>=expected_pages: reason="end_of_pages"; break
            if not batch: reason="unexpected_empty_page"; break
            page+=1
            time.sleep(5)
        except HTTPError as e:
            reason=f"http_{e.code}_stop"; break
        except (URLError,TimeoutError,ValueError,TypeError) as e:
            reason=type(e).__name__; break
    print(json.dumps({"source":"remora-forestlake","pagesAccepted":pages,"providerReportedTotal":reported,"stopReason":reason,"completeSnapshot":reason=="end_of_pages" and reported is not None and len(rows)==reported and len(seen)==reported,**catalog.summary(rows),"productionDisplayEnabled":False}))
if __name__=="__main__": evaluate()
