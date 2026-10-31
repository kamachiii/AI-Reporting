"""Audit13786: sorting a detail list must not add an unrequested ID column."""
from test_tool_protocol import run


def test_official_run_sql_guidance_preserves_an_explicit_raw_column_list(monkeypatch):
    _, _, _, requests = run(monkeypatch)
    tools = requests[0].tools
    tool = next(t for t in tools if t.name == 'run_sql')
    assert 'daftar baris mentah dengan daftar kolom eksplisit' in tool.description
    assert 'ORDER BY' in tool.description
    assert 'agregasi/ranking' in tool.description
