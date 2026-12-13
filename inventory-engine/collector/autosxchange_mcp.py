"""Documented public read-only AutosXchange client, targeted search only.
No bulk harvesting, lead submission, or production activation.
"""
import json,time
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
URL="https://autos-xchange.com/api/mcp"
def call(method,params):
    headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream","MCP-Protocol-Version":"2026-07-28","Mcp-Method":method,"User-Agent":"AutoPilotInventoryEvaluation/0.1"}
    if method=="tools/call":
        if params["name"] not in ("search_listings","get_listing","get_vin_intel","market_value","dealer_profile"): raise ValueError("read-only allowlist")
        headers["Mcp-Name"]=params["name"]
        params={**params,"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientInfo":{"name":"AutoPilot","version":"0.1"},"io.modelcontextprotocol/clientCapabilities":{}}}
    body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
    opener=build_opener(NoRedirect())
    for attempt in range(2):
        try:
            r=opener.open(Request(URL,data=body,headers=headers),timeout=90)
            break
        except HTTPError as e:
            # One bounded retry for an unavailable service. Rate limits and
            # challenges remain terminal so this pilot never loops on a denial.
            if e.code not in (502,503,504) or attempt: raise
            time.sleep(5)
    with r:
        if r.headers.get("cf-mitigated","").lower()=="challenge": raise ValueError("challenge")
        if "text/event-stream" in r.headers.get("Content-Type",""):
            size=0; data=[]; obj=None
            while size<=2000000:
                line=r.readline(2000001-size)
                if not line: break
                size+=len(line)
                if line.startswith(b"data:"): data.append(line[5:].strip())
                if not line.strip() and data:
                    event=json.loads(b"\n".join(data)); data=[]
                    if event.get("id")==1: obj=event; break
            if obj is None: raise ValueError("missing response or response limit")
        else:
            raw=r.read(2000001)
            if len(raw)>2000000: raise ValueError("response limit")
            obj=json.loads(raw)
        if obj.get("error") or obj.get("result",{}).get("isError"):
            error=obj.get("error") or {}
            # Capture only bounded diagnostics, not raw inventory or credentials.
            msg=str(error.get("message","tool returned isError"))[:240]
            print(json.dumps({"mcpErrorCode":error.get("code"),"mcpErrorMessage":msg}),flush=True)
            raise ValueError("MCP error")
        return obj["result"]
def search(make,model,zip_code,limit=5):
    if not make or not model or not zip_code or not 1<=limit<=25: raise ValueError("targeted query required")
    return call("tools/call",{"name":"search_listings","arguments":{"make":make,"model":model,"zip":zip_code,"radius_mi":50,"limit":limit}})
def inspect(result):
    from pathlib import Path
    import importlib.util
    s=importlib.util.spec_from_file_location("catalog",Path(__file__).with_name("catalog-evaluation.py"))
    c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
    rows=[]; keys=set()
    def walk(x):
        if isinstance(x,dict):
            keys.update(x.keys())
            if c.valid(x.get("vin")): rows.append(x)
            for v in x.values(): walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(result.get("structuredContent",{}))
    for item in ([] if rows else result.get("content",[])):
        if item.get("type")=="text":
            try: walk(json.loads(item["text"]))
            except (ValueError,KeyError): pass
    report=c.summary(rows)
    report["responseFields"]=sorted(keys)
    return report
if __name__=="__main__":
    try:
        print(json.dumps({"source":"autosxchange_mcp",**inspect(search("Toyota","RAV4","89146")),"productionDisplayEnabled":False}))
    except HTTPError as e:
        print(json.dumps({"status":"stop_http","httpStatus":e.code}))
        raise SystemExit(1)
    except (TimeoutError, ValueError) as e:
        print(json.dumps({"status":"stop_error","errorType":type(e).__name__}))
        raise SystemExit(1)
