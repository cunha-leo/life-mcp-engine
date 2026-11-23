"""Immutable Recovery ZIP canonical-source adapter for LIFE Continuity.

Operator configuration pins the full archive SHA256. No extraction is done:
only exact allow-listed members can be read, validated, and returned. The
archive is historical evidence, not automatically the latest live state.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, BadZipFile

from .continuity_runtime import Source
from .continuity_service import TrustedAccess


@dataclass(frozen=True)
class RecoveryMember:
    """One explicitly configured canonical document inside a verified R."""
    project_id: str
    ref: str
    zip_member: str
    revision: str
    kind: str
    priority: int = 50


class RecoveryZipSourceProvider:
    """Supply pinned R documents to authenticated adapters, never ZIP paths."""

    def __init__(self, archive_path: Path, *, expected_sha256: str,
                 members: tuple[RecoveryMember, ...],
                 trusted_grants: dict[str, frozenset[str]]) -> None:
        self._archive = Path(archive_path).resolve(strict=True)
        if (not self._archive.is_file() or len(expected_sha256) != 64
                or any(c not in "0123456789abcdef" for c in expected_sha256)):
            raise ValueError("Invalid verified Recovery archive configuration")
        if sha256(self._archive.read_bytes()).hexdigest() != expected_sha256:
            raise ValueError("Recovery ZIP digest mismatch")
        self._expected_sha256 = expected_sha256
        self._members = {}
        with ZipFile(self._archive) as z:
            names = z.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Ambiguous duplicate ZIP members")
            for item in members:
                if not all((item.project_id,item.ref,item.revision,item.zip_member,item.kind)):
                    raise ValueError("Incomplete Recovery source declaration")
                if item.zip_member not in names or item.zip_member.endswith("/"):
                    raise ValueError("Recovery source not found")
                key=(item.project_id,item.ref,item.revision)
                if key in self._members:
                    raise ValueError("Duplicate Recovery source identity")
                data=z.read(item.zip_member)
                self._members[key]=(item,sha256(data).hexdigest())
        self._grants=trusted_grants

    def list_sources(self, project_id: str, access: TrustedAccess) -> tuple[Source, ...]:
        if project_id not in access.authorized_projects:
            return ()
        grants=self._grants.get(project_id,frozenset())
        return tuple(Source(ref=item.ref,revision=item.revision,kind=item.kind,
                            project_id=item.project_id,verified=True,
                            priority=item.priority,digest=digest)
                     for (pid,ref,rev),(item,digest) in self._members.items()
                     if pid==project_id and ref in grants)

    def read_source(self, ref: str, revision: str, access: TrustedAccess) -> bytes:
        matches=[(item,digest) for (pid,key_ref,key_rev),(item,digest) in self._members.items()
                 if key_ref==ref and key_rev==revision and pid in access.authorized_projects
                 and ref in self._grants.get(pid,frozenset())]
        if len(matches)!=1:
            raise PermissionError("Recovery source not authorized or ambiguous")
        if sha256(self._archive.read_bytes()).hexdigest()!=self._expected_sha256:
            raise ValueError("Recovery archive changed after initialization")
        item,digest=matches[0]
        with ZipFile(self._archive) as z:
            payload=z.read(item.zip_member)
        if sha256(payload).hexdigest()!=digest:
            raise ValueError("Recovery member digest mismatch")
        return payload
