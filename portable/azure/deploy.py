"""Explicit Azure CLI deployment; review what-if first. No login, delete, scale-out or secret creation."""
import argparse
import ipaddress
from pathlib import Path
import subprocess
import sys
import json

HERE=Path(__file__).resolve().parent
def az(*args):
    import shutil
    exe=shutil.which("az.cmd") or shutil.which("az")
    if not exe:raise RuntimeError("Azure CLI required")
    subprocess.run([exe,*args],check=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["what-if","infra","code"])
    p.add_argument("--group",required=True)
    p.add_argument("--app",required=True)
    p.add_argument("--parameters",type=Path)
    p.add_argument("--package",type=Path)
    p.add_argument("--apply",action="store_true")
    a=p.parse_args()
    if a.action=="code":
        if not a.apply or not a.package or not a.package.is_file():p.error("Code deployment requires --apply and existing --package")
        az("webapp","deploy","--resource-group",a.group,"--name",a.app,"--src-path",str(a.package.resolve()),"--type","zip")
        return
    if not a.parameters or not a.parameters.is_file():p.error("JSON ARM parameters file required")
    values=json.loads(a.parameters.read_text())["parameters"]
    if values["appName"]["value"]!=a.app:p.error("App name mismatch")
    cidr=ipaddress.ip_network(values["allowedClientCidr"]["value"],strict=False)
    if cidr.version!=4 or cidr.prefixlen<24:p.error("Use a narrow approved IPv4 client CIDR (/24 or narrower)")
    for k in ("postgresSecretUri","tokenSecretUri"):
        from urllib.parse import urlsplit
        uri=urlsplit(values[k]["value"])
        if uri.scheme!="https" or uri.hostname!=values["vaultName"]["value"]+".vault.azure.net" or not uri.path.startswith("/secrets/") or uri.query or uri.fragment:
            p.error("Use Key Vault secret URI, never credentials")
    if a.action=="infra" and not a.apply:p.error("Infrastructure creation requires --apply")
    az("deployment","group","what-if" if a.action=="what-if" else "create",
       "--resource-group",a.group,"--template-file",str(HERE/"main.bicep"),"--parameters","@"+str(a.parameters.resolve()))
if __name__=="__main__":main()
