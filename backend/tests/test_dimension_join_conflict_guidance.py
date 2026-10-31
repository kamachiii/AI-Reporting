"""Audit13799: arbitrary MAX(category) cannot resolve conflicting source identities."""
from test_tool_protocol import run


def test_official_run_sql_guidance_requires_cardinality_and_explicit_conflict_resolution(monkeypatch):
    _, _, _, requests = run(monkeypatch)
    tool=next(t for t in requests[0].tools if t.name=='run_sql')
    assert 'kardinalitas JOIN dimensi' in tool.description
    assert 'MIN/MAX/any/argMax' in tool.description
    assert 'COUNT/COUNT DISTINCT' in tool.description
    assert 'klarifikasi spesifik' in tool.description
