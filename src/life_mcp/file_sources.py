"""Revision-locked local canonical documents, for trusted LIFE adapters.

Never expose this as a general filesystem reader. A protected admin manifest
pins every document to a project, logical ref, revision and SHA-256 digest.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from .continuity_runtime import Source
from .continuity_service import TrustedAccess


@dataclass(frozen=True)
class ManifestEntry:
    project_id: str
    ref: str
    revision: str
    kind: str
    relative_path: str
    digest: str
    priority: int = 50


class FileManifestSourceProvider:
    """Safe filesystem adapter with explicit grants supplied by the host.

    root and manifest must be controlled by the operator; neither comes from
    model/tool arguments. A file can change after listing: read_source and the
    context bundle both verify the hash again.
    """

    def __init__(self, root: Path, manifest_file: Path, *,
                 trusted_grants: dict[str, frozenset[str]]) -> None:
        self._root = Path(root).resolve(strict=True)
        manifest_path = Path(manifest_file).resolve(strict=True)
        if not manifest_path.is_file():
            raise ValueError("Invalid canonical manifest path")
        entries = json.loads(manifest_path.read_text(encoding='utf-8'))
        if not isinstance(entries, dict) or entries.get('schema') != 'life.sources.v1':
            raise ValueError('Unsupported manifest schema')
        rows = entries.get('sources')
        if not isinstance(rows, list):
            raise ValueError('Missing sources')
        self._entries: dict[tuple[str,str,str], ManifestEntry] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError('Invalid source declaration')
            entry = ManifestEntry(
                project_id=row['project_id'], ref=row['ref'],
                revision=row['revision'], kind=row['kind'],
                relative_path=row['path'], digest=row['sha256'],
                priority=int(row.get('priority',50)),
            )
            if not all((entry.project_id, entry.ref, entry.revision, entry.kind)):
                raise ValueError('Incomplete source')
            if len(entry.digest) != 64 or any(c not in '0123456789abcdef' for c in entry.digest):
                raise ValueError('Invalid sha256')
            self._path(entry.relative_path)
            key = (entry.project_id, entry.ref, entry.revision)
            if key in self._entries:
                raise ValueError('Duplicate ref/revision')
            self._entries[key] = entry
        self._trusted_grants = trusted_grants

    def _path(self, relative_path: str) -> Path:
        candidate = Path(relative_path)
        if candidate.is_absolute() or '..' in candidate.parts:
            raise ValueError('Unsafe canonical path')
        target = (self._root / candidate).resolve(strict=False)
        if not target.is_relative_to(self._root) or not target.is_file():
            raise ValueError('Canonical file missing or outside root')
        return target

    def list_sources(self, project_id: str, access: TrustedAccess) -> tuple[Source, ...]:
        if project_id not in access.authorized_projects:
            return ()
        grants = self._trusted_grants.get(project_id, frozenset())
        return tuple(
            Source(ref=e.ref, revision=e.revision, kind=e.kind,
                   project_id=e.project_id, verified=True,
                   priority=e.priority, digest=e.digest)
            for e in self._entries.values()
            if e.project_id == project_id and e.ref in grants
        )

    def read_source(self, ref: str, revision: str, access: TrustedAccess) -> bytes:
        grants = self._trusted_grants
        matches = [e for e in self._entries.values()
                   if e.ref == ref and e.revision == revision
                   and e.project_id in access.authorized_projects
                   and ref in grants.get(e.project_id, frozenset())]
        if len(matches) != 1:
            raise PermissionError('Source unavailable, ambiguous or not authorized')
        entry = matches[0]
        payload = self._path(entry.relative_path).read_bytes()
        if sha256(payload).hexdigest() != entry.digest:
            raise ValueError('Source integrity changed since manifest')
        return payload
