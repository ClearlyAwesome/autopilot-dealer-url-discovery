"""One documented anonymous read per independent network; aggregate only."""
import importlib.util,json
from pathlib import Path
from urllib.error import HTTPError,URLError
p=Path(__file__).with_name("catalog-evaluation.py")
spec=importlib.util.spec_from_file_location("catalog",p)
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
targets={"clcauto":"https://www.clcauto.com/api/v1/cars?limit=5&lang=en","autosxchange":"https://autos-xchange.com/api/inventory.json"}
for name,url in targets.items():
    try:
        data=c.read(url)
        result=c.summary(data)
        if isinstance(data,dict):
            result["responseKeys"]=sorted(data.keys())
            result["topLevelCounts"]={k:v for k,v in data.items() if type(v) is int and k.lower() in ("total","count","totalcount","total_count","total_listings")}
    except HTTPError as e: result={"status":"stop_http","httpStatus":e.code}
    except (URLError,TimeoutError,ValueError,TypeError) as e: result={"status":"stop_error","errorType":type(e).__name__}
    print(json.dumps({"source":name,**result,"productionDisplayEnabled":False}),flush=True)
