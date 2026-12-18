"""Host-side offline backup wrapper. No automatic stop, deletion or overwrite."""
import argparse
import os
from pathlib import Path
import re
import subprocess

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["backup","verify","restore"])
    p.add_argument("archive",type=Path)
    p.add_argument("--project",default="portable-agent-factory")
    args=p.parse_args()
    if os.getenv("FACTORY_POSTGRES_DSN") or (Path(__file__).resolve().parents[1]/".env").is_file() and any(line.startswith("FACTORY_POSTGRES_DSN=") and line.split("=",1)[1].strip().strip("\"\'") for line in (Path(__file__).resolve().parents[1]/".env").read_text().splitlines()):
        p.error("SQLite backup helper is not valid for PostgreSQL; use pg_dump plus a cold Qdrant backup")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*",args.project): p.error("Invalid Compose project")
    if args.action=="restore" and args.project=="portable-agent-factory": p.error("Restore to a separate, empty Compose project")
    path=args.archive.expanduser().absolute()
    if args.action=="backup" and path.exists(): p.error("Archive already exists")
    if args.action!="backup" and not path.is_file(): p.error("Archive missing")
    path.parent.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"FACTORY_BACKUP_DIR":str(path.parent)}
    cwd=Path(__file__).resolve().parents[1]
    command=["docker","compose","-p",args.project,"--profile","maintenance"]
    running=subprocess.check_output(command+["ps","--status","running","-q"],cwd=cwd,env=env,text=True)
    if running.strip(): p.error("Stop all project services before offline maintenance")
    subprocess.run(command+["run","--build","--rm","--no-deps","-T","maintenance",args.action,path.name],cwd=cwd,env=env,check=True)
    print("No services restarted automatically. Backups contain application data; store securely.")
if __name__=="__main__": main()
