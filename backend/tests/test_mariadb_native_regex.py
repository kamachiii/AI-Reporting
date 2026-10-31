"""MariaDB REGEXP must survive native validation/capping (audit13670)."""
import pytest
import sqlglot
from sqlglot import exp

from app.services.database_source import SourceConfig, source_scope
from app.services.internal_sql import compile_internal_sql
from app.services.sql_guard import verify_sql
from app.services.sql_parameters import _petakan_sql_eksekusi, offline_parameter_sql, ExecutorError


def schema(engine='mariadb'):
    return {'source': {'db_engine':engine,'database':'fixture','schemas':['fixture']},
            'tables': {'detail': {'columns':[{'name':'nomor_wo','type':'varchar'},
                                            {'name':'nama_tasklist','type':'varchar'}]}}}


@pytest.mark.parametrize('query', [
    "SELECT COUNT(*) AS n FROM detail WHERE nama_tasklist REGEXP '(^|[^0-9])20[.,]?000([^0-9]|$)'",
    "SELECT nomor_wo FROM detail WHERE nama_tasklist NOT REGEXP '120|220' LIMIT 2",
    "SELECT nomor_wo FROM detail WHERE nama_tasklist RLIKE 'Servis 20[.]000'",
    "SELECT * FROM detail WHERE nama_tasklist REGEXP '^Servis'",
])
def test_mariadb_native_regex_operator_is_preserved_after_verification(query):
    verdict=verify_sql(query,schema())
    assert verdict['ok'],verdict
    final=verdict['detail']['final_sql']
    assert 'REGEXP_LIKE' not in final.upper()
    assert ' REGEXP ' in final.upper()
    if 'SELECT *' in query:
        assert not any(isinstance(p,exp.Star) for p in sqlglot.parse_one(final,read='mysql').expressions)


def test_mariadb_parameter_mapping_does_not_reintroduce_mysql_function():
    original="SELECT nomor_wo FROM detail WHERE nama_tasklist REGEXP ?"
    with source_scope({'db_engine':'mariadb'}):
        final=verify_sql(offline_parameter_sql(original),schema())['detail']['final_sql']
        result=_petakan_sql_eksekusi(original,final,['20[.]000'])
    assert 'REGEXP_LIKE' not in result.upper() and ' REGEXP ?' in result.upper()
    assert 'LIMIT 500' in result.upper()


def test_mariadb_bind_structure_cannot_change_regex_or_source():
    with source_scope({'db_engine':'mariadb'}):
        with pytest.raises(ExecutorError):
            _petakan_sql_eksekusi('SELECT nomor_wo FROM detail WHERE nama_tasklist REGEXP ?',
                                 "SELECT nomor_wo FROM detail WHERE nama_tasklist REGEXP 'changed' LIMIT 500",['20K'])


def test_trusted_regex_template_renders_native_mariadb_without_context_override():
    source=SourceConfig(db_engine='mariadb',db_name='fixture')
    native,_=compile_internal_sql("SELECT nomor_wo FROM detail WHERE nama_tasklist ~ '^Servis'",[],source)
    assert 'REGEXP_LIKE' not in native.upper() and ' REGEXP ' in native.upper()


def test_mysql_function_is_not_silently_translated_for_mariadb():
    query="SELECT nomor_wo FROM detail WHERE REGEXP_LIKE(nama_tasklist,'20K')"
    assert not verify_sql(query,schema('mariadb'))['ok']
    assert verify_sql(query,schema('mysql'))['ok']
    # Installing the platform dialect must not overwrite upstream MySQL.
    assert 'REGEXP_LIKE' in sqlglot.parse_one("SELECT a REGEXP 'x'",read='mysql').sql(dialect='mysql')


@pytest.mark.parametrize('query', [
    "SELECT unknown_column FROM detail WHERE nama_tasklist REGEXP '20K'",
    "SELECT nama_tasklist FROM other.detail WHERE nama_tasklist REGEXP '20K'",
    "SELECT nama_tasklist FROM detail WHERE LOAD_FILE('/etc/passwd') REGEXP 'x'",
    "SELECT nama_tasklist FROM detail WHERE nama_tasklist REGEXP 'x'; DELETE FROM detail",
])
def test_native_operator_does_not_relax_access_or_statement_guards(query):
    assert not verify_sql(query,schema())['ok']
