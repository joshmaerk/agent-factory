"""Convert four complete Trivy image reports to browser-readable summary. Never treat missing scans as zero."""
import argparse
import json
from pathlib import Path
import re
def summarize(directory,run,commit,date):
    if not re.fullmatch(r"\d{1,20}",run) or not re.fullmatch(r"[a-f0-9]{40}",commit) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",date):
        raise ValueError("Invalid provenance")
    images=[]
    for file,name in (("api","Backend"),("web","Frontend"),("qdrant","Qdrant"),("postgres","PostgreSQL")):
        report=json.loads((directory/(file+".json")).read_text())
        if not isinstance(report,dict) or not report.get("ArtifactName") or not isinstance(report.get("Results"),list):
            raise ValueError("Missing or incomplete scan")
        entries=[v for r in report["Results"] for v in r.get("Vulnerabilities",[]) or [] if v.get("Severity") in {"HIGH","CRITICAL"}]
        images.append({"name":name,"high":sum(v["Severity"]=="HIGH" for v in entries),
            "critical":sum(v["Severity"]=="CRITICAL" for v in entries),"fixable":sum(bool(v.get("FixedVersion")) for v in entries)})
    return {"run_id":run,"commit":commit,"date":date,"images":images}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("directory",type=Path);p.add_argument("run");p.add_argument("commit");p.add_argument("date");a=p.parse_args()
    print(json.dumps(summarize(a.directory,a.run,a.commit,a.date),indent=2))
