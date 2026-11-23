from dataclasses import dataclass

from life_mcp.continuity_runtime import Request
from life_mcp.continuity_service import TrustedAccess, build_context_bundle
from life_mcp.postgres_registry import PostgresCanonicalRepository


class Cursor:
    def __init__(self, row):
        self.row = row
        self.statement = None
        self.params = None

    def execute(self, query, params=None):
        self.statement = query
        self.params = params

    def fetchone(self):
        return self.row

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class Connection:
    def __init__(self, row):
        self.cursor_impl = Cursor(row)

    def cursor(self):
        return self.cursor_impl

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class Db:
    def __init__(self, row):
        self.connection = Connection(row)

    def __call__(self):
        return self.connection


ROW_NO_STATE = ('034b0ede-9bf3-5234-847e-d46239b67b46', 'LIFE-CORE-RECOVERY',
                'LIFE', 'https://docs.google.com/document/d/scope/edit',
                'RECOVERY-R10-V1', None, None, None)


def test_existing_project_without_branch_is_unknown_not_new():
    db = Db(ROW_NO_STATE)
    repo = PostgresCanonicalRepository(db)
    trusted = TrustedAccess('actor1', frozenset({'LIFE-CORE-RECOVERY'}), 'openai-chat')
    profile, state = repo.resolve_project('LIFE-CORE-RECOVERY', trusted)
    assert state.state.value == 'UNKNOWN'
    assert profile.allowed_source_refs == ()
    assert db.connection.cursor_impl.params == ('main','LIFE-CORE-RECOVERY','LIFE-CORE-RECOVERY')


def test_unverified_project_hint_never_queries_database():
    db = Db(ROW_NO_STATE)
    repo = PostgresCanonicalRepository(db)
    trusted = TrustedAccess('actor1', frozenset(), 'openai-chat')
    assert repo.resolve_project('LIFE-CORE-RECOVERY', trusted) is None
    assert db.connection.cursor_impl.statement is None


def test_unknown_context_bundle_fetches_no_sources():
    db = Db(ROW_NO_STATE)
    repo = PostgresCanonicalRepository(db)
    trusted = TrustedAccess('actor1', frozenset({'LIFE-CORE-RECOVERY'}), 'openai-chat')
    request = Request('req1','actor1','openai-chat','chat','LIFE-CORE-RECOVERY')
    output = build_context_bundle(request, trusted, repo)
    assert output.action == 'RESOLVE_PROJECT'
    assert output.selected == ()
    assert output.evidence_status == 'UNAVAILABLE'


def test_unknown_project_with_grant_fails_closed():
    db = Db(None)
    repo = PostgresCanonicalRepository(db)
    trusted = TrustedAccess('actor1', frozenset({'NOT-FOUND'}), 'openai-chat')
    request = Request('req1','actor1','openai-chat','chat','NOT-FOUND')
    output = build_context_bundle(request, trusted, repo)
    assert output.action == 'RESOLVE_PROJECT'
    assert output.project_id is None


def test_known_branch_state_routes_resume():
    db = Db(ROW_NO_STATE[:5]+('INTERRUPTED', 3, 'checkpoint-ref'))
    repo = PostgresCanonicalRepository(db)
    trusted = TrustedAccess('actor1',frozenset({'LIFE-CORE-RECOVERY'}),'openai-chat')
    request = Request('req1','actor1','openai-chat','chat','LIFE-CORE-RECOVERY')
    output = build_context_bundle(request,trusted,repo)
    assert output.action == 'RESUME'
    assert output.plan['checkpoint'] == 'checkpoint-ref'

def test_single_authorized_project_is_resolved_without_user_hint():
    db = Db(ROW_NO_STATE)
    repo = PostgresCanonicalRepository(db)
    access = TrustedAccess('actor1', frozenset({'LIFE-CORE-RECOVERY'}), 'codex')
    project = repo.resolve_project(None, access)
    assert project is not None and project[0].project_id == 'LIFE-CORE-RECOVERY'


def test_multiple_authorized_projects_require_explicit_selection():
    db = Db(ROW_NO_STATE)
    repo = PostgresCanonicalRepository(db)
    access = TrustedAccess('actor1', frozenset({'LIFE-CORE-RECOVERY','OTHER'}), 'claude')
    assert repo.resolve_project(None, access) is None
    assert db.connection.cursor_impl.statement is None
