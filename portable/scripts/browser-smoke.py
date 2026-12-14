"""Browser smoke and screenshots against the actual mock Compose stack."""
import json, os, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
base=os.getenv("SMOKE_URL","http://127.0.0.1:8080")
token=os.environ["FACTORY_TOKEN"]
def api(path,method="GET",body=None):
    req=urllib.request.Request(base+"/api/"+path,method=method,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"},data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req,timeout=10) as res:
        return json.load(res)
def wait_review(jid):
    for _ in range(60):
        d=api("jobs/"+jid)
        if d["status"]=="review": return d
        assert d["status"] not in {"failed","blocked"}
        time.sleep(1)
    raise RuntimeError("Review timeout")
assert api("config")["mode"]=="mock"
for title in ("Research Agent","Executive Reporting","Strategy Analyst"):
    job=api("jobs","POST",{"title":title,"requirement":"Synthetic research and reporting demo","data_class":"SYNTHETIC"})
    d=wait_review(job["id"])
    api("jobs/"+job["id"]+"/review","POST",{"decision":"approve","digest":d["digest"],"note":"Synthetic UI test"})
agent=api("agents")[0]
p=api("schedules","POST",{"title":"Weekly Review","requirement":"Synthetic weekly review","agent_id":agent["id"],"interval_minutes":10080,"max_runs":4,"call_budget":2,"data_class":"SYNTHETIC"})
assert p["enabled"]==0
p=api("schedules/"+p["id"]+"/enabled","POST",{"enabled":True})
assert p["enabled"]==1
api("schedules","POST",{"title":"Daily Research Briefing","requirement":"Synthetic briefing","agent_id":agent["id"],"interval_minutes":1440,"max_runs":10,"call_budget":2,"data_class":"SYNTHETIC"})
j=api("jobs","POST",{"title":"Management Summary","requirement":"Synthetic summary","agent_id":agent["id"],"data_class":"SYNTHETIC"})
wait_review(j["id"])
# Actual reusable workflow and a run awaiting review for the browser.
agents=api("agents")
tpl=api("workflow-templates","POST",{"name":"Executive Briefing Workflow","stages":[
    {"agent_id":agents[0]["id"],"model_profile":"default","instruction":"Structure the research findings.","call_budget":2},
    {"agent_id":agents[1]["id"],"model_profile":"default","instruction":"Review and consolidate the approved findings.","call_budget":2}]})
wr=api("workflow-runs","POST",{"template_id":tpl["id"],"objective":"Synthetic management briefing","data_class":"SYNTHETIC"})
for _ in range(60):
    wd=api("workflow-runs/"+wr["id"])
    if wd["steps"][0]["status"]=="review": break
    assert wd["status"]=="active"
    time.sleep(1)
else: raise RuntimeError("Workflow browser fixture timeout")
out=Path("screenshots");out.mkdir(exist_ok=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True)
    page=browser.new_page(viewport={"width":1440,"height":1000},device_scale_factor=1)
    errors=[]
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.goto(base)
    page.get_by_label("Factory Token").fill(token)
    page.get_by_role("button",name="Anmelden",exact=True).click()
    page.get_by_role("heading",name="Agent Fleet",exact=True).wait_for()
    page.get_by_text("Management Summary",exact=True).wait_for()
    page.screenshot(path=str(out/"01-overview.png"),full_page=True)
    page.get_by_role("button",name="Agent Registry",exact=False).click()
    page.get_by_role("heading",name="Freigegebene Agenten").wait_for()
    page.screenshot(path=str(out/"02-registry.png"),full_page=True)
    page.get_by_role("button",name="Zeitpläne",exact=False).click()
    page.get_by_text("Weekly Review",exact=True).wait_for()
    page.screenshot(path=str(out/"03-schedules.png"),full_page=True)
    page.get_by_role("button",name="Monitoring",exact=False).click()
    page.get_by_role("heading",name="Modellnutzung nach Provider / Modell").wait_for()
    page.screenshot(path=str(out/"04-monitoring.png"),full_page=True)
    page.get_by_role("button",name="Kosten & Budget",exact=False).click()
    page.get_by_role("heading",name="Budget & Modellpreise",exact=True).wait_for()
    page.screenshot(path=str(out/"17-costs.png"),full_page=True)
    page.get_by_role("button",name="Engineering",exact=False).click()
    page.get_by_role("heading",name="Release Registry",exact=True).wait_for()
    page.get_by_text("CI engineering release",exact=True).wait_for()
    page.get_by_role("button",name="CI engineering release",exact=False).click()
    page.get_by_role("heading",name="Release Review",exact=True).wait_for()
    with page.expect_download() as downloaded:
        page.get_by_role("button",name="Engineering-Paket exportieren",exact=True).click()
    assert downloaded.value.suggested_filename.startswith("engineering-release-")
    page.screenshot(path=str(out/"13-engineering.png"),full_page=True)
    page.get_by_role("button",name="Quality Center",exact=False).click()
    page.get_by_role("heading",name="Quality Scorecards · Ergebnisvergleich",exact=True).wait_for()
    page.get_by_text("CI quality · deterministic-demo",exact=True).wait_for()
    page.screenshot(path=str(out/"11-quality.png"),full_page=True)
    page.get_by_role("button",name="Web Search",exact=False).click()
    page.get_by_role("heading",name="Web Search",exact=True,level=1).wait_for()
    page.get_by_label("Suchfrage").fill("Synthetic browser search")
    page.get_by_role("button",name="Websuche starten",exact=True).click()
    page.get_by_text("[W1] Synthetic search result",exact=True).wait_for()
    page.screenshot(path=str(out/"12-web-search.png"),full_page=True)
    page.get_by_role("button",name="Knowledge Base",exact=False).click()
    page.get_by_role("heading",name="Document Library & Berechtigungen",exact=True).wait_for()
    page.get_by_text("Synthetic revenue.txt",exact=True).wait_for()
    page.get_by_text("Synthetic planning.xlsx",exact=True).wait_for()
    page.get_by_text("Synthetic strategy.pptx",exact=True).wait_for()
    page.screenshot(path=str(out/"10-knowledge.png"),full_page=True)
    page.get_by_role("button",name="Workflows",exact=False).click()
    page.get_by_role("heading",name="Workflow Builder",exact=True).wait_for()
    page.get_by_role("heading",name="Workflow-Zeitpläne",exact=True).wait_for()
    page.get_by_text("Synthetic scheduled research",exact=True).wait_for()
    page.screenshot(path=str(out/"16-workflow-schedules.png"),full_page=True)
    page.get_by_role("heading",name="CI research workflow",exact=True).wait_for()
    page.get_by_role("button",name="CI research workflow",exact=False).click()
    page.get_by_role("heading",name="Gemeinsamer Recherche-Snapshot",exact=True).wait_for()
    page.screenshot(path=str(out/"15-research-workflow.png"),full_page=True)
    page.get_by_role("heading",name="Executive Briefing Workflow",exact=True).wait_for()
    page.get_by_role("button",name="Executive Briefing Workflow",exact=False).click()
    page.get_by_role("button",name="Freigeben & weiter",exact=True).wait_for()
    page.screenshot(path=str(out/"08-workflows.png"),full_page=True)
    page.get_by_label("Prüfvermerk").fill("Browser workflow review")
    page.get_by_role("button",name="Freigeben & weiter",exact=True).click()
    page.get_by_role("button",name="Ergebnis freigeben",exact=True).wait_for(timeout=30000)
    page.get_by_label("Prüfvermerk").fill("Browser final review")
    page.get_by_role("button",name="Ergebnis freigeben",exact=True).click()
    page.get_by_text("Abgeschlossen",exact=True).first.wait_for(timeout=30000)
    page.screenshot(path=str(out/"09-workflow-complete.png"),full_page=True)
    page.get_by_role("button",name="Tools & MCP",exact=False).click()
    page.get_by_role("heading",name="Tool & MCP Registry").wait_for()
    page.get_by_role("heading",name="Text statistics",exact=True).wait_for()
    page.screenshot(path=str(out/"07-tool-center.png"),full_page=True)
    page.get_by_role("button",name="Modellkonfiguration",exact=False).click()
    page.get_by_role("heading",name="Model Registry",exact=True).wait_for()
    page.get_by_role("heading",name="Modellzuordnung nach Aufgabe",exact=True).wait_for()
    page.get_by_role("combobox",name="Embedding-Profil",exact=True).select_option("offline")
    page.get_by_role("combobox",name="Websuch-Profil",exact=True).select_option("ci-search")
    page.get_by_role("button",name="Such- und Embedding-Profile speichern",exact=True).click()
    page.get_by_text("Provider gespeichert.",exact=False).wait_for()
    assert api("provider-profiles")["search"]["selected"]=="ci-search"
    page.screenshot(path=str(out/"14-provider-profiles.png"),full_page=True)
    api("provider-profiles","POST",{"selections":{"embedding":"default","search":"default"}})
    page.get_by_role("heading",name="default",exact=True).wait_for()
    page.screenshot(path=str(out/"06-model-registry.png"),full_page=True)
    page.get_by_role("button",name="Übersicht",exact=False).click()
    page.get_by_role("heading",name="Agent Fleet",exact=True).wait_for()
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth+1")
    page.screenshot(path=str(out/"05-mobile.png"),full_page=True)
    assert not errors,errors
    browser.close()
print("PASS: actual React browser navigation, mobile width and screenshots")
