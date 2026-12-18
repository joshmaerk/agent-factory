"""Run in the Compose API container; actual Office import, retrieval and RAG."""
import base64
import json
import os
import time
import urllib.request
from io import BytesIO
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

base=os.getenv("OFFICE_SMOKE_URL","http://127.0.0.1:8000")+"/api/"
token=os.environ["FACTORY_TOKEN"]
def api(path,method="GET",body=None):
    req=urllib.request.Request(base+path,method=method,headers={"Authorization":"Bearer "+token,
        "Content-Type":"application/json"},data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req,timeout=60) as res: return json.load(res)
assert api("config")["mode"]=="mock"
agent=next(a for a in api("agents") if a["mode"]=="mock")
collection=api("knowledge/collections","POST",{"name":"Office RAG Test"})
wb=Workbook();ws=wb.active;ws.title="Jahresplanung";ws.append(["Vertriebsbudget",5200000]);ws["C1"]="=1+2"
prs=Presentation();slide=prs.slides.add_slide(prs.slide_layouts[6])
slide.shapes.add_textbox(Inches(1),Inches(1),Inches(5),Inches(1)).text="Strategieinitiativen Omnikanalsteuerung"
table=slide.shapes.add_table(1,2,Inches(1),Inches(3),Inches(4),Inches(1)).table
table.cell(0,0).text="KPI";table.cell(0,1).text="42"
def upload(name,doc):
    buffer=BytesIO();doc.save(buffer)
    result=api("knowledge/documents","POST",{"collection_id":collection["id"],"name":name,
        "content_base64":base64.b64encode(buffer.getvalue()).decode(),"data_class":"SYNTHETIC"})
    api("knowledge/grants","POST",{"agent_id":agent["id"],"document_id":result["id"],"enabled":True})
    return result
xlsx=upload("Synthetic planning.xlsx",wb)
pptx=upload("Synthetic strategy.pptx",prs)
for doc,query,locator,text in ((xlsx,"Vertriebsbudget", "Blatt Jahresplanung","B1: 5200000"),
                             (pptx,"Strategieinitiativen Omnikanalsteuerung","Folie 1","KPI | 42")):
    body={"agent_id":agent["id"],"document_ids":[doc["id"]],"query":query}
    sources=api("knowledge/search","POST",body)
    assert sources and any(locator in s["locator"] and text in s["text"] for s in sources),sources
    job=api("knowledge/jobs","POST",{**body,"title":"Office RAG "+doc["name"],"data_class":"SYNTHETIC"})
    for _ in range(60):
        d=api("jobs/"+job["id"])
        if d["status"]=="review": break
        assert d["status"] not in {"failed","blocked"},d["status"]
        time.sleep(1)
    else: raise RuntimeError("Office RAG timeout")
    assert d["knowledge_context"]["sources"][0]["document_id"]==doc["id"]
    assert "[S1]" in d["phases"][0]["output"]["content"]
print("PASS: XLSX and PPTX upload, vector indexing, exact source locators, and mock RAG")
