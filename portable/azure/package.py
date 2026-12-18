"""Build React and package code-only App Service deployment; exclude local state and secrets."""
from pathlib import Path
import argparse
import shutil
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
def build(output):
    npm=shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:raise RuntimeError("Node.js/npm required")
    subprocess.run([npm,"install","--no-audit","--no-fund"],cwd=ROOT/"frontend",check=True)
    subprocess.run([npm,"run","build"],cwd=ROOT/"frontend",check=True)
    output=output.resolve()
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for base,prefix in ((ROOT/"backend/app","app"),(ROOT/"frontend/dist","ui")):
            for p in sorted(base.rglob("*")):
                if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts and not p.name.startswith("."):
                    if prefix=="app" and p.suffix!=".py":continue
                    z.write(p,prefix+"/"+p.relative_to(base).as_posix())
        z.write(ROOT/"backend/requirements.txt","requirements-core.txt")
        z.writestr("requirements.txt",(ROOT/"backend/requirements-azure.txt").read_text().replace("-r requirements.txt","-r requirements-core.txt"))
        z.write(ROOT/"azure/startup.sh","startup.sh")
    print("Created code-only package: "+str(output))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output",type=Path);build(p.parse_args().output)
