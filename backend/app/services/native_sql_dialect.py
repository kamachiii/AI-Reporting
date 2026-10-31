"""Source-specific parser/rendering corrections; execution stays native SQL.

sqlglot 26.3's T-SQL DATEPART parser returns TimeToStr, whose generator emits
FORMAT (nvarchar). DATEPART returns an integer and must remain an Extract AST.
The upstream global dialect registry is not modified.
"""
from sqlglot import exp
from sqlglot.dialects.tsql import TSQL
from sqlglot.dialects.mysql import MySQL


def _datepart(args):
    if len(args) != 2 or not isinstance(args[0], (exp.Column, exp.Var, exp.Identifier)):
        return exp.Anonymous(this='DATEPART', expressions=args)
    return exp.Extract(this=exp.Var(this=args[0].name), expression=args[1])


class PlatformTSQL(TSQL):
    class Parser(TSQL.Parser):
        FUNCTIONS = {**TSQL.Parser.FUNCTIONS, 'DATEPART': _datepart}


class PlatformMariaDB(MySQL):
    class Parser(MySQL.Parser):
        # REGEXP_LIKE is a MySQL function, not a MariaDB builtin. Keep an
        # explicit function call distinct so the default-deny guard rejects it
        # instead of silently translating AI SQL to a different construct.
        FUNCTIONS = {**MySQL.Parser.FUNCTIONS,
                     'REGEXP_LIKE': lambda args: exp.Anonymous(this='REGEXP_LIKE', expressions=args)}

    class Generator(MySQL.Generator):
        # MySQL's default generator changes native REGEXP/RLIKE into
        # REGEXP_LIKE(), which MariaDB may resolve as an unauthorized routine.
        TRANSFORMS = {**MySQL.Generator.TRANSFORMS,
                      exp.RegexpLike: lambda generator, node: generator.binary(node, 'REGEXP')}


def parser_dialect(dialect=None, *, engine=None):
    if dialect is None:
        from app.services.database_source import current_dialect
        dialect = current_dialect()
    if engine is None:
        from app.services.database_source import current_source
        engine=current_source().db_engine
    if dialect=='mysql' and engine=='mariadb':return PlatformMariaDB
    return PlatformTSQL if dialect == 'tsql' else dialect


def render_dialect(dialect=None, *, engine=None):
    return parser_dialect(dialect,engine=engine)
