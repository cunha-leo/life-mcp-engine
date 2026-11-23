from pathlib import Path

def test_m26_draft_reader_is_isolated_and_opt_in():
    p=Path(__file__).parents[1]/"migrations"/"0004_life_core_read_gateway_DRAFT.sql"
    sql=p.read_text(encoding="utf-8")
    assert "DRAFT ONLY" in sql
    assert "SECURITY DEFINER" in sql
    assert "SET search_path=pg_catalog" in sql
    assert "p.project_key='LIFE-CORE-RECOVERY'" in sql
    assert "src.canonical_scope='LIFE-CORE-RECOVERY'" in sql
    assert "p_limit NOT BETWEEN 1 AND 20" in sql
    assert "REVOKE ALL ON FUNCTION" in sql
    assert "TO life_mcp_reader" in sql
    assert "GRANT SELECT ON" not in sql
    assert "GRANT EXECUTE ON FUNCTION" in sql
