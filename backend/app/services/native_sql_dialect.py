"""Source-specific parser/rendering corrections; execution stays native SQL.

sqlglot 26.3's T-SQL DATEPART parser returns TimeToStr, whose generator emits
FORMAT (nvarchar). DATEPART returns an integer and must remain an Extract AST.
The upstream global dialect registry is not modified.

sqlglot 30 maps several function names that sqlglot 26 left as `exp.Anonymous` onto typed classes the SQL feature
profile already allows (e.g. Postgres MAKE_DATE -> DateFromParts, ClickHouse toStartOfMonth -> TimestampTrunc
rendered as dateTrunc). Accepting them would add vocabulary without a profile revision and change the executed SQL,
so the platform dialects keep those names as anonymous calls: the profile judges them by name as before (btrim,
toStartOfMonth stay allowed; make_date, curdate, ... stay rejected) and they render unchanged.
"""
from sqlglot import exp
from sqlglot.dialects.clickhouse import ClickHouse
from sqlglot.dialects.postgres import Postgres
from sqlglot.dialects.tsql import TSQL
from sqlglot.dialects.mysql import MySQL

# Fungsi yang di sqlglot 26 masih Anonymous tetapi di sqlglot 30 dipetakan ke kelas yang sudah diizinkan profil.
# Daftar dibangkitkan dengan membandingkan Parser.FUNCTIONS kedua versi (review 3.2, PROGRES 3gu); tes
# `test_sqlglot_kompat.py` memastikan setiap nama tetap Anonymous.
FUNGSI_TETAP_ANONIM = {
    'postgres': ('BTRIM', 'MAKE_DATE'),
    'mysql': ('CURDATE', 'CURTIME', 'MID'),
    'tsql': ('DATEDIFF_BIG',),
    'clickhouse': ('AND', 'OR', 'ILIKE', 'NOTLIKE', 'TOMONDAY', 'TOSTARTOFDAY', 'TOSTARTOFHOUR',
                   'TOSTARTOFMICROSECOND', 'TOSTARTOFMILLISECOND', 'TOSTARTOFMINUTE', 'TOSTARTOFMONTH',
                   'TOSTARTOFQUARTER', 'TOSTARTOFSECOND', 'TOSTARTOFYEAR', 'TRIMBOTH', 'TRIMLEFT', 'TRIMRIGHT'),
}


def _tanpa_pemetaan(pemetaan: dict, dialek: str) -> dict:
    """Buang pemetaan nama itu supaya parser jatuh ke `exp.Anonymous` dengan ejaan asli (ClickHouse peka huruf)."""
    return {k: v for k, v in pemetaan.items() if k not in FUNGSI_TETAP_ANONIM[dialek]}


def _datepart(args):
    if len(args) != 2 or not isinstance(args[0], (exp.Column, exp.Var, exp.Identifier)):
        return exp.Anonymous(this='DATEPART', expressions=args)
    return exp.Extract(this=exp.Var(this=args[0].name), expression=args[1])


class PlatformTSQL(TSQL):
    class Parser(TSQL.Parser):
        FUNCTIONS = {**_tanpa_pemetaan(TSQL.Parser.FUNCTIONS, 'tsql'), 'DATEPART': _datepart}
        FUNCTION_PARSERS = _tanpa_pemetaan(TSQL.Parser.FUNCTION_PARSERS, 'tsql')


class PlatformPostgres(Postgres):
    class Parser(Postgres.Parser):
        FUNCTIONS = _tanpa_pemetaan(Postgres.Parser.FUNCTIONS, 'postgres')
        FUNCTION_PARSERS = _tanpa_pemetaan(Postgres.Parser.FUNCTION_PARSERS, 'postgres')


class PlatformClickHouse(ClickHouse):
    class Parser(ClickHouse.Parser):
        FUNCTIONS = _tanpa_pemetaan(ClickHouse.Parser.FUNCTIONS, 'clickhouse')
        FUNCTION_PARSERS = _tanpa_pemetaan(ClickHouse.Parser.FUNCTION_PARSERS, 'clickhouse')


class PlatformMySQL(MySQL):
    class Parser(MySQL.Parser):
        FUNCTIONS = _tanpa_pemetaan(MySQL.Parser.FUNCTIONS, 'mysql')
        FUNCTION_PARSERS = _tanpa_pemetaan(MySQL.Parser.FUNCTION_PARSERS, 'mysql')


class PlatformMariaDB(PlatformMySQL):
    class Parser(PlatformMySQL.Parser):
        # REGEXP_LIKE is a MySQL function, not a MariaDB builtin. Keep an
        # explicit function call distinct so the default-deny guard rejects it
        # instead of silently translating AI SQL to a different construct.
        FUNCTIONS = {**PlatformMySQL.Parser.FUNCTIONS,
                     'REGEXP_LIKE': lambda args: exp.Anonymous(this='REGEXP_LIKE', expressions=args)}

    class Generator(MySQL.Generator):
        # MySQL's default generator changes native REGEXP/RLIKE into
        # REGEXP_LIKE(), which MariaDB may resolve as an unauthorized routine.
        TRANSFORMS = {**MySQL.Generator.TRANSFORMS,
                      exp.RegexpLike: lambda generator, node: generator.binary(node, 'REGEXP')}


# Generator khusus satu engine yang berbagi dialek sqlglot dengan engine lain.
_VARIAN_ENGINE = {('mysql', 'mariadb'): PlatformMariaDB}


def parser_dialect(dialect=None, *, engine=None):
    if dialect is None:
        from app.services.database_source import current_dialect
        dialect = current_dialect()
    if engine is None:
        from app.services.database_source import current_source
        engine=current_source().db_engine
    varian=_VARIAN_ENGINE.get((dialect,engine))
    if varian is not None:return varian
    return {'tsql': PlatformTSQL, 'postgres': PlatformPostgres, 'clickhouse': PlatformClickHouse,
            'mysql': PlatformMySQL}.get(dialect, dialect)


def render_dialect(dialect=None, *, engine=None):
    return parser_dialect(dialect,engine=engine)
