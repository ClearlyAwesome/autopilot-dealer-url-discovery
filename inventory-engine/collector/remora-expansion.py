"""Evaluate new indexed Remora hosts; no writes, redirects, retries or raw inventory logs."""
import json, importlib.util, time, argparse
from pathlib import Path
from urllib.error import HTTPError, URLError
base=Path(__file__).parent
spec=importlib.util.spec_from_file_location("catalog",base/"catalog-evaluation.py")
catalog=importlib.util.module_from_spec(spec); spec.loader.exec_module(catalog)
parser=argparse.ArgumentParser()
parser.add_argument("--shard",type=int,default=0)
parser.add_argument("--shards",type=int,default=1)
a=parser.parse_args()
assert 0<=a.shard<a.shards
pending=[x for x in json.loads((base/"remora-expansion-queue.json").read_text()) if x["status"]=="untested"]
for candidate in pending[a.shard::a.shards]:
    host=candidate["host"]
    if candidate["status"]!="untested": continue
    result={}
    try:
        schema=catalog.read(candidate["schema"])
        op=schema.get("paths",{}).get("/mcp-search",{}).get("get",{})
        if op.get("operationId")!="searchInventory": raise ValueError("unverified read operation")
        time.sleep(2)
        result=catalog.summary(catalog.read(f"https://{host}/mcp-search?page=1&per_page=5"))
    except HTTPError as e: result={"status":"stop_http","httpStatus":e.code}
    except (URLError,TimeoutError,ValueError,TypeError) as e: result={"status":"stop_error","errorType":type(e).__name__}
    print(json.dumps({"source":host,**result,"productionDisplayEnabled":False}),flush=True)
    if result.get("httpStatus")==429: break
    time.sleep(3)
