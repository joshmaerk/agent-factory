"""No-Docker native launcher for Windows, macOS and Linux. Python 3.12 and Node 22 required."""
import argparse
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import venv

ROOT=Path(__file__).resolve().parents[1]
def config(root):
    path=root/".native.env"
    if not path.exists():
        body=(root/".env.example").read_text(encoding="utf-8").replace("\nFACTORY_TOKEN=\n","\nFACTORY_TOKEN="+secrets.token_hex(32)+"\n")
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as out:out.write(body)
    if path.is_symlink() or os.name!="nt" and path.stat().st_mode&0o077:raise RuntimeError("Protect .native.env (chmod 600)")
    values={}
    for line in path.read_text(encoding="utf-8").splitlines():
        line=line.strip()
        if not line or line.startswith("#"):continue
        key,sep,value=line.partition("=")
        if not sep or not re.fullmatch(r"[A-Z][A-Z0-9_]*",key) or key in values:raise ValueError("Invalid .native.env entry")
        if value[:1] in {"'",'"'}:
            if len(value)<2 or value[-1]!=value[0]:raise ValueError("Unclosed config quote")
            value=value[1:-1]
        values[key]=value
    if len(values.get("FACTORY_TOKEN",""))<24:raise ValueError("Set a private token in .native.env")
    return values

def install(root):
    if sys.version_info[:2]!=(3,12):raise RuntimeError("Use Python 3.12")
    node=shutil.which("node")
    if not node or not subprocess.check_output([node,"--version"],text=True).startswith("v22."):raise RuntimeError("Install Node.js 22")
    npm=shutil.which("npm.cmd" if os.name=="nt" else "npm")
    if not npm:raise RuntimeError("npm not found")
    envdir=root/".native-venv"
    if not envdir.exists():venv.EnvBuilder(with_pip=True).create(envdir)
    python=envdir/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    subprocess.run([str(python),"-m","pip","install","-r",str(root/"backend/requirements.txt"),"tzdata==2026.6"],check=True)
    subprocess.run([npm,"install","--no-audit","--no-fund"],cwd=root/"frontend",check=True)
    subprocess.run([npm,"run","build"],cwd=root/"frontend",check=True)

def environment(root,values):
    data=root/".native-data";data.mkdir(mode=0o700,exist_ok=True)
    env={**os.environ,**values}
    env.pop("FACTORY_AZURE_STORAGE_ACCOUNT",None)
    env.pop("FACTORY_POSTGRES_DSN",None)
    if values.get("FACTORY_POSTGRES_DSN"):env["FACTORY_POSTGRES_DSN"]=values["FACTORY_POSTGRES_DSN"]
    env.update(FACTORY_DB=str(data/"factory.sqlite3"),FACTORY_VECTOR_BACKEND="sql",FACTORY_DEPLOYMENT="native",
               FACTORY_LOCAL_MODEL_HOST="127.0.0.1",FACTORY_UI_DIR=str(root/"frontend/dist"),PYTHONUNBUFFERED="1")
    return env

def start(root,values):
    python=root/".native-venv"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    if not python.is_file() or not (root/"frontend/dist/index.html").is_file():raise RuntimeError("Run native.py install first")
    env=environment(root,values)
    print("Agent Factory: http://127.0.0.1:"+env.get("FACTORY_PORT","8080")+" | Token: see .native.env | Stop with Ctrl+C",flush=True)
    return subprocess.call([str(python),"-m","app.serve"],cwd=root/"backend",env=env)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["install","start","run"])
    args=parser.parse_args()
    values=config(ROOT)
    if args.action in {"install","run"}:install(ROOT)
    if args.action in {"start","run"}:return start(ROOT,values)
    return 0
if __name__=="__main__":
    try:raise SystemExit(main())
    except KeyboardInterrupt:raise SystemExit(130)
