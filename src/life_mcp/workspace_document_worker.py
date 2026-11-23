"""Automatic content ingestion for canonical LIFE Word/Markdown documents.

Admin-only daemon: reads exact Google Drive IDs, indexes content into protected
PostgreSQL tables, preserves revisions and workspace provenance. Does NOT
approve, create or initialize any workspace. Does not expose content via MCP.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from .recovery_worker import db_literal, run, psql

WORD_MIME="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MD_MIME="text/markdown"
DOC_LIMIT=50 * 1024 * 1024
TEXT_LIMIT=4 * 1024 * 1024
SEGMENT_LIMIT=12000
ID=re.compile(r"[A-Za-z0-9_-]{6,256}\Z")
WORD_NS="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class InvalidDocument(Exception):
    pass


def extract_markdown(raw: bytes) -> str:
    try:
        text=raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidDocument("Markdown not UTF-8") from exc
    return normalize_content(text)


def extract_docx(raw: bytes) -> str:
    if len(raw) > DOC_LIMIT:
        raise InvalidDocument("Word file exceeds size limit")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=z.infolist()
            if (len(infos)>5000
                    or sum(i.file_size for i in infos)>200*1024*1024):
                raise InvalidDocument("Unsafe Word archive expansion")
            names=[i.filename for i in infos]
            if "word/document.xml" not in names:
                raise InvalidDocument("Word body is missing")
            names=[x for x in names if (
                x=="word/document.xml"
                or re.fullmatch(r"word/(header|footer)[0-9]+[.]xml",x)
                or x in ("word/footnotes.xml","word/endnotes.xml"))]
            paragraphs=[]
            for name in names:
                xml=z.read(name)
                if len(xml)>TEXT_LIMIT*5 or b"<!DOCTYPE" in xml.upper():
                    raise InvalidDocument("Word XML is unsafe or too large")
                tree=ET.fromstring(xml)
                for node in tree.iter(WORD_NS+"p"):
                    items=[]
                    for item in node.iter():
                        if item.tag in (WORD_NS+"t",WORD_NS+"instrText"):
                            if item.text: items.append(item.text)
                        elif item.tag==WORD_NS+"tab":
                            items.append("\t")
                        elif item.tag in (WORD_NS+"br", WORD_NS+"cr"):
                            items.append("\n")
                    value="".join(items).strip()
                    if value: paragraphs.append(value)
    except (zipfile.BadZipFile, ET.ParseError, RuntimeError, KeyError) as exc:
        raise InvalidDocument("Corrupt Word package") from exc
    return normalize_content("\n".join(paragraphs))


def normalize_content(text: str) -> str:
    text=text.replace("\x00","").replace("\r\n","\n").replace("\r","\n").strip()
    if not text:
        raise InvalidDocument("No extractable text in document")
    if len(text.encode("utf-8"))>TEXT_LIMIT:
        raise InvalidDocument("Extracted text exceeds configured limit")
    return text


def make_segments(text: str) -> list[str]:
    lines=text.splitlines(keepends=True)
    result=[]
    part=""
    for line in lines:
        while len(line)>SEGMENT_LIMIT:
            if part: result.append(part); part=""
            result.append(line[:SEGMENT_LIMIT])
            line=line[SEGMENT_LIMIT:]
        if len(part)+len(line)>SEGMENT_LIMIT:
            if part: result.append(part)
            part=""
        part+=line
    if part: result.append(part)
    return [segment for segment in result if segment.strip()]


def fetch_candidates(db: str, *, limit: int=15) -> list[dict]:
    if not 1<=limit<=100: raise ValueError("Batch limit invalid")
    sql=("SELECT coalesce(json_agg(row_to_json(p)),'[]'::json)::text "
         "FROM life.pending_workspace_documents("+str(limit)+") p;")
    return json.loads(psql(db,sql) or "[]")


def validate_candidate(row: dict) -> None:
    if (not ID.fullmatch(str(row["drive_file_id"]))
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,64}",str(row["drive_version"]))
            or not isinstance(row["source_bytes"],int)
            or not 0<row["source_bytes"]<=DOC_LIMIT
            or not isinstance(row["workspace_key"],str)
            or not row["workspace_key"].strip()):
        raise InvalidDocument("Invalid canonical metadata")
    ext=Path(row["source_name"]).suffix.lower()
    if not ((ext==".docx" and row["source_mime"]==WORD_MIME)
            or (ext==".md" and row["source_mime"]==MD_MIME)):
        raise InvalidDocument("Unsupported file type")


def insert_sql(row: dict, raw: bytes, text: str, chunks: list[str]) -> str:
    q=db_literal
    file_id,version=row["drive_file_id"],row["drive_version"]
    sha=hashlib.sha256(raw).hexdigest()
    extracted=hashlib.sha256(text.encode("utf-8")).hexdigest()
    base=[r"\set ON_ERROR_STOP on", "BEGIN;",
          "SET LOCAL lock_timeout = '15s';",
          "SET LOCAL statement_timeout = '180s';",
          "SELECT pg_advisory_xact_lock(88213340);",
          "DO $scope$ BEGIN IF NOT EXISTS (SELECT 1 FROM "
          "life.pending_workspace_documents(100) p WHERE "
          "p.drive_file_id="+q(file_id)+" AND p.drive_version="+q(version)
          +" AND p.workspace_key="+q(row["workspace_key"])+
          ") THEN RAISE EXCEPTION 'Source workspace or revision no longer current'; "
          "END IF; END $scope$;",
          "INSERT INTO life.workspace_document_revisions("
          "drive_file_id,drive_version,workspace_key,source_name,source_mime,"
          "source_bytes,source_sha256,extracted_sha256,segment_count) VALUES("
          +",".join([q(file_id),q(version),q(row["workspace_key"]),q(row["source_name"]),
                     q(row["source_mime"]),str(len(raw)),q(sha),q(extracted),
                     str(len(chunks))])+") ON CONFLICT DO NOTHING;"]
    for i,chunk in enumerate(chunks,1):
        base.append("INSERT INTO life.workspace_document_segments("
                    "drive_file_id,drive_version,ordinal,segment_sha256,content) VALUES("
                    +",".join([q(file_id),q(version),str(i),
                              q(hashlib.sha256(chunk.encode("utf-8")).hexdigest()),
                              q(chunk)])+") ON CONFLICT DO NOTHING;")
    base.extend([
       "DO $check$ BEGIN IF NOT EXISTS (SELECT 1 FROM "
       "life.workspace_document_revisions r WHERE r.drive_file_id="+q(file_id)
       +" AND r.drive_version="+q(version)
       +" AND r.workspace_key="+q(row["workspace_key"])
       +" AND r.source_sha256="+q(sha)
       +" AND r.extracted_sha256="+q(extracted)
       +" AND r.segment_count="+str(len(chunks))+") THEN "
       "RAISE EXCEPTION 'Document revision conflict'; END IF; "
       "IF (SELECT count(*) FROM life.workspace_document_segments s "
       "WHERE s.drive_file_id="+q(file_id)+" AND s.drive_version="+q(version)
       +")<>"+str(len(chunks))+" THEN RAISE EXCEPTION "
       "'Document segment count mismatch'; END IF; END $check$;",
       "DELETE FROM life.workspace_document_ingest_failures WHERE drive_file_id="
       +q(file_id)+" AND drive_version="+q(version)+";",
       "COMMIT;"
    ])
    return "\n".join(base)+"\n"


def mark_failure(db: str,row: dict, *, code: str, quarantine: bool) -> None:
    q=db_literal
    if not re.fullmatch(r"[A-Z_]{3,30}",code):
        raise ValueError("Unrecognized failure reason")
    sql=("INSERT INTO life.workspace_document_ingest_failures("
         "drive_file_id,drive_version,reason_code,quarantine,retry_at) VALUES("
         +q(row["drive_file_id"])+","+q(row["drive_version"])+","+q(code)
         +","+("true" if quarantine else "false")+","
         +"now()+interval '30 minutes') ON CONFLICT(drive_file_id,drive_version) "
         "DO UPDATE SET reason_code=EXCLUDED.reason_code,"
         "quarantine=EXCLUDED.quarantine,"
         "attempt_count=life.workspace_document_ingest_failures.attempt_count+1,"
         "retry_at=EXCLUDED.retry_at,updated_at=now();")
    psql(db,sql)


def process(db: str, row: dict, *, folder: Path) -> tuple[str,int]:
    validate_candidate(row)
    ext=Path(row["source_name"]).suffix.lower()
    file_path=folder/("content-"+row["drive_file_id"]+ext)
    run(["rclone","backend","copyid","upexnote-drive:",row["drive_file_id"],
         str(file_path),"--log-level","ERROR"],timeout=300)
    raw=file_path.read_bytes()
    if len(raw)!=row["source_bytes"]:
        raise InvalidDocument("Drive file changed since mirror observation")
    body=extract_docx(raw) if ext==".docx" else extract_markdown(raw)
    chunks=make_segments(body)
    if not chunks:
        raise InvalidDocument("Document contains no usable chunks")
    sql=insert_sql(row,raw,body,chunks)
    with (folder/"document.private.sql").open("wb") as f:
        f.write(sql.encode("utf-8"))
    psql(db,sql)
    got=psql(db,"SELECT count(*) FROM life.workspace_document_segments WHERE "
             "drive_file_id="+db_literal(row["drive_file_id"])+" AND "
             "drive_version="+db_literal(row["drive_version"])+";")
    if int(got)!=len(chunks):
        raise RuntimeError("Document index readback mismatch")
    return row["workspace_key"],len(chunks)


def execute() -> int:
    names=run(["docker","ps","--format","{{.Names}}"]).decode().splitlines()
    matched=[x for x in names if re.fullmatch(r"ai-hub_life-mcp-db[.]\d+[.][a-z0-9]+",x)]
    if len(matched)!=1: raise RuntimeError("LIFE PostgreSQL container ambiguous")
    db=matched[0]
    batch=fetch_candidates(db,limit=int(os.environ.get("LIFE_DOC_BATCH","15")))
    if not batch:
        print("LIFE_DOCUMENTS_IDLE_NO_PENDING")
        return 0
    okay=0;failed=0
    with tempfile.TemporaryDirectory(prefix="life-doc-ingest-",
                                      dir="/root/life-mcp-backups") as td:
        folder=Path(td)
        os.chmod(folder,0o700)
        for row in batch:
            try:
                workspace,segments=process(db,row,folder=folder)
                okay+=1
                print("LIFE_DOCUMENT_INDEXED workspace="+workspace+
                      " segments="+str(segments))
            except InvalidDocument:
                mark_failure(db,row,code="INVALID_SOURCE",quarantine=True)
                failed+=1
            except Exception:
                mark_failure(db,row,code="PROCESS_FAILED",quarantine=False)
                failed+=1
            finally:
                for f in folder.iterdir():
                    if f.is_file(): f.unlink()
    print(f"LIFE_DOCUMENT_RUN indexed={okay} failed={failed}")
    return 1 if failed else 0


def main() -> None:
    import fcntl
    os.umask(0o077)
    with open("/run/lock/life-doc-ingest.lock","w") as lock:
        try:
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print("LIFE_DOCUMENT_WORKER_ALREADY_RUNNING")
            return
        raise SystemExit(execute())


if __name__=="__main__":
    main()
