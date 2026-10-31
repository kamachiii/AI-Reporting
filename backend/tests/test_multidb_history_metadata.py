import json

import pytest

from app.routers.chat import _mask_sql_if_needed, _public_message_content
from app.services.database_source import current_dialect


@pytest.mark.parametrize('engine,sql', [
    ('postgresql', 'SELECT m.nama AS nama_model, COUNT(*) AS jumlah_unit FROM public.models m GROUP BY m.nama LIMIT 10'),
    ('mysql', 'SELECT m.`nama` AS nama_model, COUNT(*) AS jumlah_unit FROM fixture.models m GROUP BY m.`nama` LIMIT 10'),
    ('mariadb', 'SELECT m.`nama` AS nama_model, COUNT(*) AS jumlah_unit FROM fixture.models m GROUP BY m.`nama` LIMIT 10'),
    ('sqlserver', "SELECT TOP 10 CASE WHEN [m].[nama] IS NULL THEN N'Model belum tersedia' ELSE [m].[nama] END AS nama_model, COUNT(*) AS jumlah_unit FROM dbo.models m GROUP BY CASE WHEN [m].[nama] IS NULL THEN N'Model belum tersedia' ELSE [m].[nama] END"),
])
def test_public_history_keeps_source_dialect_for_optional_metadata(engine, sql, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, 'sql_visible_roles', 'admin')
    source = {'db_engine': engine, 'database': 'fixture', 'schemas': ['dbo' if engine == 'sqlserver' else 'public' if engine == 'postgresql' else 'fixture']}
    body = {'sql': sql, 'columns': ['nama_model', 'jumlah_unit'], 'rows': [['Vespa', 48]],
            'row_count': 1, 'database_source': source}
    for result in (_mask_sql_if_needed(body, {'role': 'user'}),
                   json.loads(_public_message_content('assistant', json.dumps(body), {'role': 'user'}))):
        assert result['column_metadata']['nama_model']['dimension_role'] == 'entity_name'
        assert result['column_metadata']['jumlah_unit']['aggregation'] == 'count'
        assert result['rows'] == [['Vespa', 48]]
        assert result['database_source'] == source
        assert result['sql'] != sql
    assert current_dialect() == 'postgres'
    assert body['sql'] == sql


def test_fanout_history_inherits_source_before_rebuilding_tab_metadata():
    tab = {'sql': 'SELECT TOP 10 [nama] AS nama_model,COUNT(*) AS jumlah_unit FROM dbo.models GROUP BY [nama]',
           'columns': ['nama_model', 'jumlah_unit'], 'rows': [['Vespa', 48]], 'row_count': 1}
    body = {'database_source': {'db_engine': 'sqlserver', 'database': 'fixture', 'schemas': ['dbo']},
            'tabs': [tab]}
    public = _mask_sql_if_needed(body, {'role': 'user'})
    assert public['tabs'][0]['column_metadata']['nama_model']['dimension_role'] == 'entity_name'
    assert current_dialect() == 'postgres'
