"""Offline SQLite + Qdrant backup; never extract arbitrary tar paths.
Run only with application services stopped. Archives are not encrypted/signed.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path,PurePosixPath
import re
import shutil
import sqlite3
import stat
import tarfile

MAX_BYTES=10*1024**3
MAX_ENTRIES=100000
ROOTS={"data":Path("/data"),"vectors":Path("/vectors")}

def require(ok,message):
    if not ok: raise ValueError(message)

def check_database(root):
    db=root/"factory.sqlite3"
    require(db.is_file() and not db.is_symlink(),"Factory SQLite database missing")
    with sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True) as conn:
        require(conn.execute("PRAGMA quick_check").fetchall()==[("ok",)],"SQLite integrity check failed")
        require(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'").fetchone(),"Not a Factory database")

def file_hash(stream):
    h=hashlib.sha256()
    for block in iter(lambda:stream.read(1024*1024),b""): h.update(block)
    return h.hexdigest()

def members(roots):
    for label,root in roots.items():
        require(root.is_dir() and not root.is_symlink(),"Missing volume")
        yield label,root
        for path in sorted(root.rglob("*")):
            yield label+"/"+path.relative_to(root).as_posix(),path

def safe_name(name):
    parts=PurePosixPath(name).parts
    require(parts and parts[0] in ROOTS and len(name)<=4096 and "\\" not in name
            and not any(p in {"..","."} for p in parts) and "/".join(parts)==name,"Unsafe archive path")
    return parts

def entry(info,sha=None):
    require(info.isdir() or info.isreg(),"Unsupported archive member")
    require(0<=info.uid<=65535 and 0<=info.gid<=65535 and 0<=info.mode<=0o777,"Unsafe ownership or mode")
    require(info.size>=0 and (not info.isdir() or info.size==0),"Invalid member size")
    return {"name":info.name,"kind":"dir" if info.isdir() else "file",
            "size":info.size,"uid":info.uid,"gid":info.gid,"mode":info.mode,"sha256":sha}

def create(path,roots=ROOTS):
    check_database(roots["data"])
    require(not path.exists(),"Backup already exists")
    temporary=path.with_name(path.name+".partial")
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    records=[];total=0
    try:
        with os.fdopen(fd,"wb") as stream,tarfile.open(fileobj=stream,mode="w:gz",dereference=False) as archive:
            for name,src in members(roots):
                safe_name(name)
                info=archive.gettarinfo(str(src),arcname=name)
                # TarInfo from gettarinfo can include file-type and special mode bits.
                # Preserve ordinary rwx permissions only; never restore setuid/setgid.
                info.mode=stat.S_IMODE(info.mode)&0o777
                total+=info.size
                require(len(records)<MAX_ENTRIES and total<=MAX_BYTES,"Backup size limit")
                require(info.isdir() or info.isreg(),"Links and special files unsupported")
                if info.isreg():
                    with src.open("rb") as source:
                        record=entry(info,file_hash(source));source.seek(0)
                        archive.addfile(info,source)
                else:
                    record=entry(info);archive.addfile(info)
                records.append(record)
            raw=json.dumps({"format":"factory-cold-backup-v1","entries":records},sort_keys=True).encode()
            manifest=tarfile.TarInfo("manifest.json");manifest.size=len(raw);manifest.mode=0o600
            archive.addfile(manifest,io.BytesIO(raw))
        verify(temporary)
        os.link(temporary,path) # no overwrite even if another file appeared
    finally:
        temporary.unlink(missing_ok=True)
    return len(records)

def verify(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=MAX_BYTES+64*1024**2,"Invalid archive size or path")
    records=[];seen=set();directories=set();total=0;manifest=None
    with tarfile.open(path,"r:gz") as archive:
        for info in archive:
            require(manifest is None,"Manifest must be last")
            if info.name=="manifest.json":
                require(info.isreg() and info.size<=64*1024**2,"Invalid manifest")
                manifest=json.load(archive.extractfile(info));continue
            parts=safe_name(info.name)
            require(info.name not in seen and len(records)<MAX_ENTRIES,"Duplicate or excessive archive members")
            require(len(parts)==1 or "/".join(parts[:-1]) in directories,"Missing parent directory")
            total+=info.size;require(total<=MAX_BYTES,"Archive expands beyond limit")
            record=entry(info,file_hash(archive.extractfile(info)) if info.isreg() else None)
            if info.isdir(): directories.add(info.name)
            seen.add(info.name);records.append(record)
    require(manifest=={"format":"factory-cold-backup-v1","entries":records},"Manifest or checksum mismatch")
    require(set(ROOTS)<=directories and "data/factory.sqlite3" in seen,"Incomplete backup")
    return records

def restore(path,roots=ROOTS):
    records=verify(path)
    for root in roots.values():
        require(root.is_dir() and not root.is_symlink() and not any(root.iterdir()),"Restore requires empty volumes")
    dirs=[]
    with tarfile.open(path,"r:gz") as archive:
        for record in records:
            info=archive.next()
            require(info is not None and info.name==record["name"],"Archive changed")
            parts=safe_name(info.name);dest=roots[parts[0]].joinpath(*parts[1:])
            if record["kind"]=="dir":
                require(info.isdir(),"Archive changed")
                if len(parts)>1: dest.mkdir(exist_ok=False)
                dirs.append((dest,record))
            else:
                require(info.isreg() and info.size==record["size"],"Archive changed")
                with dest.open("xb") as target,archive.extractfile(info) as source:
                    shutil.copyfileobj(source,target,1024*1024)
                with dest.open("rb") as source: require(file_hash(source)==record["sha256"],"Restore checksum mismatch")
                os.chown(dest,record["uid"],record["gid"]);os.chmod(dest,record["mode"])
        for dest,record in reversed(dirs):
            os.chown(dest,record["uid"],record["gid"]);os.chmod(dest,record["mode"])
    check_database(roots["data"])
    return len(records)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["backup","verify","restore"])
    parser.add_argument("filename")
    args=parser.parse_args()
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,100}\.tar\.gz",args.filename),"Use simple .tar.gz filename")
    path=Path("/backup")/args.filename
    count=create(path) if args.action=="backup" else restore(path) if args.action=="restore" else len(verify(path))
    print(f"{args.action}: {count} verified entries; archive is not encrypted or authenticated")

if __name__=="__main__": main()
