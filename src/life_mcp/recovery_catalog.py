"""Offline structured Recovery catalog. Does not modify PostgreSQL or Drive."""
from __future__ import annotations
import hashlib
import json
import re
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

TEXT_EXT={".md",".txt",".sql",".py",".json",".yaml",".yml",".toml",".sh",".ps1"}
MAX_ENTRY_BYTES=2_000_000
MAX_TOTAL_BYTES=300_000_000
MAX_ENTRIES=4000

def digest(data:bytes)->str:
    return hashlib.sha256(data).hexdigest()

@dataclass(frozen=True)
class Segment:
    source_path:str
    document_sha256:str
    index:int
    segment_sha256:str
    heading:str
    category:str
    body:str

def classify(path:str)->str:
    p=path.lower()
    if p.endswith((".sql",".py",".ps1",".sh")):return "code"
    if "checkpoint" in p or "handoff" in p:return "checkpoint"
    if "runbook" in p or "operacao/" in p:return "procedure"
    if "arquitetura" in p or "architecture" in p:return "architecture"
    if "decision" in p or "decis" in p or "adr/" in p:return "decision"
    if "manifest" in p:return "manifest"
    if p.endswith(".json"):return "structured_data"
    return "document"

def split_document(path:str,data:bytes)->list[Segment]:
    text=data.decode("utf-8-sig",errors="replace")
    sections=[];heading=path;lines=[];in_fence=False
    def flush():
        nonlocal lines
        body="".join(lines).strip()
        if body:
            sections.append(Segment(path,digest(data),len(sections),digest(body.encode("utf-8")),heading,classify(path),body))
        lines=[]
    for line in text.splitlines(keepends=True):
        s=line.strip()
        if s.startswith(("~~~","\x60\x60\x60")):
            in_fence=not in_fence
        elif not in_fence and re.match(r"^#{1,4}\s+\S",line):
            flush();heading=s.lstrip("#").strip()
        lines.append(line)
    flush()
    return sections

def build_catalog(archive:Path)->dict:
    result={"schema":"life.recovery.catalog.v1","archive":archive.name,
      "archive_sha256":digest(archive.read_bytes()),"status":"PREPARED_NOT_INGESTED",
      "segments":[],"skipped":[]}
    total=0
    with zipfile.ZipFile(archive) as z:
        infos=sorted(z.infolist(),key=lambda i:i.filename)
        if len(infos)>MAX_ENTRIES:raise ValueError("Too many entries")
        for info in infos:
            if info.is_dir():continue
            posix=PurePosixPath(info.filename.replace("\\","/"))
            if posix.is_absolute() or ".." in posix.parts:
                raise ValueError("Unsafe ZIP path")
            if info.flag_bits&1:raise ValueError("Encrypted entry")
            total+=info.file_size
            if total>MAX_TOTAL_BYTES:raise ValueError("Uncompressed size limit")
            if posix.suffix.lower() not in TEXT_EXT or info.file_size>MAX_ENTRY_BYTES:
                result["skipped"].append({"path":info.filename,"bytes":info.file_size});continue
            result["segments"] += [asdict(s) for s in split_document(info.filename,z.read(info))]
    result["segment_count"]=len(result["segments"])
    result["document_count"]=len({s["source_path"] for s in result["segments"]})
    return result

def main():
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    cat=build_catalog(args.archive)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(cat,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:cat[k] for k in ("archive","status","segment_count","document_count")}))
if __name__=="__main__":main()
