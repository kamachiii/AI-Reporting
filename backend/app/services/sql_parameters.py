"""Structural bind proof shared by native preflight and execution."""
import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError
from app.services.database_source import current_dialect
from app.services.dialek import dari_sqlglot
from app.services.native_sql_dialect import parser_dialect, render_dialect
from datetime import date, datetime
from decimal import Decimal
import math


class ExecutorError(Exception):
    """Pelanggaran invarian internal executor (fail-closed, tidak dieksekusi)."""


def requires_bind_values(sql):
    """Native placeholders require values; literals/identifiers/comments do not."""
    try:tree=sqlglot.parse_one(sql,read=parser_dialect())
    except ParseError as error:
        raise ExecutorError('Struktur parameter SQL eksekusi tidak dapat diperiksa') from error
    return tree is not None and any(isinstance(node,(exp.Parameter,exp.Placeholder)) for node in tree.walk())



def _petakan_sql_eksekusi(sql: str, final_sql: str, params) -> str:
    """Tentukan SQL yang dieksekusi + buktikan struktur == SQL terverifikasi.

    - Tanpa params: kembalikan `final_sql` (render sqlglot dari SQL yang baru
      diverifikasi) — bukti paling kuat.
    - Dengan params: SQL asli (berparameter) dipertahankan agar asyncpg
      mengirim nilai via protokol prepared statement. Struktur asli dibuktikan
      identik dengan `final_sql` (Parameter -> Null lalu bandingkan render).
    """
    if not params:
        return final_sql
    try:
        ast_asli = sqlglot.parse_one(sql, read=parser_dialect())
        ast_cek = sqlglot.parse_one(final_sql, read=parser_dialect())
    except ParseError as e:
        raise ExecutorError(f"SQL eksekusi tidak bisa diparse ulang: {e}") from e

    def _null_kan(node):
        return exp.Null() if isinstance(node, (exp.Parameter, exp.Placeholder)) else node

    # The verifier may add the outer cap when the original parameterized
    # statement has none. Apply ONLY that verified literal cap, keeping binds.
    # Existing limits and every other part must still match exactly.
    added_limit=False
    checked_limit=ast_cek.args.get('limit')
    if ast_asli.args.get('limit') is None and checked_limit is not None:
        from app.services.sql_guard import MAX_LIMIT
        limit_value=checked_limit.expression
        if (not isinstance(limit_value,exp.Literal) or limit_value.is_string
                or not str(limit_value.this).isdigit() or not 1<=int(limit_value.this)<=MAX_LIMIT):
            raise ExecutorError('Batas baris terverifikasi tidak valid')
        ast_asli.set('limit',checked_limit.copy())
        added_limit=True
    ast_null = ast_asli.copy().transform(_null_kan)
    if ast_null.sql(dialect=render_dialect()) != ast_cek.sql(dialect=render_dialect()):
        raise ExecutorError(
            "struktur SQL eksekusi tidak cocok dengan SQL terverifikasi "
            "(fail-closed) — jangan eksekusi")
    if added_limit and dari_sqlglot(current_dialect()).placeholder_posisional:
        # sqlglot 26 renders anonymous placeholders as invalid {?: } for CH.
        # Keep positional application binds until the adapter adds native types.
        from sqlglot.dialects.clickhouse import ClickHouse
        class PositionalGenerator(ClickHouse.Generator):
            TRANSFORMS = {**ClickHouse.Generator.TRANSFORMS,
                          exp.Placeholder: lambda generator, node: '?' if not node.this else generator.unsupported('Named application bind')}
        return PositionalGenerator().generate(ast_asli)
    return ast_asli.sql(dialect=render_dialect()) if added_limit else sql



def offline_parameter_sql(sql):
    tree=sqlglot.parse_one(sql,read=parser_dialect())
    return tree.transform(lambda node: exp.Null() if isinstance(node,(exp.Parameter,exp.Placeholder)) else node).sql(dialect=render_dialect())


def sqlserver_plan_sql(sql, params):
    """Bind typed AST constants ONLY for SHOWPLAN's direct batch.

    Driver18's prepared RPC returns no plan under SHOWPLAN_XML. This renders
    native constants in an already verified tree; it never renders arbitrary
    user SQL fragments. Data execution continues to use the original binds.
    """
    tree = sqlglot.parse_one(sql, read=parser_dialect('tsql'))
    values = iter(params)
    consumed = 0
    def literal(value):
        if value is None: return exp.Null()
        if isinstance(value, bool): return exp.Literal.number(int(value))
        if isinstance(value, int): return exp.Literal.number(value)
        if isinstance(value, Decimal):
            if not value.is_finite(): raise ExecutorError('Parameter desimal preflight tidak finite')
            return exp.Literal.number(format(value, 'f'))
        if isinstance(value, float):
            if not math.isfinite(value): raise ExecutorError('Parameter float preflight tidak finite')
            return exp.Literal.number(repr(value))
        if isinstance(value, datetime):
            dtype = 'datetimeoffset' if value.utcoffset() is not None else 'datetime2'
            return exp.Cast(this=exp.National(this=value.isoformat()), to=exp.DataType.build(dtype, dialect='tsql'))
        if isinstance(value, date):
            return exp.Cast(this=exp.National(this=value.isoformat()), to=exp.DataType.build('date', dialect='tsql'))
        if isinstance(value, str): return exp.National(this=value)
        if isinstance(value, (bytes, bytearray, memoryview)): return exp.HexString(this=bytes(value).hex())
        raise ExecutorError('Tipe parameter preflight SQL Server tidak didukung')
    def bind(node):
        nonlocal consumed
        if isinstance(node, exp.Parameter) or isinstance(node, exp.Placeholder) and node.this:
            raise ExecutorError('Preflight SQL Server memerlukan placeholder posisi native')
        if not isinstance(node, exp.Placeholder): return node
        try: value = next(values)
        except StopIteration: raise ExecutorError('Parameter preflight SQL Server kurang') from None
        consumed += 1
        return literal(value)
    result = tree.transform(bind).sql(dialect='tsql')
    if consumed != len(params): raise ExecutorError('Parameter preflight SQL Server berlebih')
    return result
