"""Local deployment assistant; never deletes volumes or replaces existing .env."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
def init(root=ROOT):
    env=root/".env"
    if env.exists() or env.is_symlink(): raise ValueError(".env already exists; edit locally")
    template=(root/".env.example").read_text(encoding="utf-8")
    if template.count("\nFACTORY_TOKEN=\n")!=1: raise ValueError("Invalid environment template")
    body=template.replace("\nFACTORY_TOKEN=\n","\nFACTORY_TOKEN="+secrets.token_hex(32)+"\n")
    fd=os.open(env,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as out: out.write(body)
    print("Created local .env with a random token and offline defaults. Keep it private.")
    return env
def command(*args,root=ROOT):
    subprocess.run(["docker","compose",*args],cwd=root,check=True)
def check(root=ROOT):
    env=root/".env"
    if not env.is_file() or env.is_symlink(): raise ValueError("Run deploy.py init or provide local .env")
    if os.name!="nt" and env.stat().st_mode & 0o077:
        raise ValueError(".env is accessible to other users; chmod 600 .env")
    command("version",root=root)
    command("config","--quiet",root=root)
    print("Compose configuration parsed. This does not test provider credentials or host security.")
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["init","check","start","status","stop"])
    args=parser.parse_args()
    try:
        if args.action=="init": init()
        elif args.action=="check": check()
        elif args.action=="start":
            check()
            command("up","-d","--build","--wait","--wait-timeout","120")
            print("Stack started. Verify login at the configured loopback port (default 8080). Existing schedules may resume.")
        elif args.action=="status": command("ps")
        elif args.action=="stop": command("stop","web","worker","api","qdrant")
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        print("Deployment action failed: "+type(exc).__name__,file=sys.stderr)
        return 1
    return 0
if __name__=="__main__": raise SystemExit(main())
