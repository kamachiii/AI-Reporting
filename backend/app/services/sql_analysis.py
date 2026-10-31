"""Canonical date-part AST for analysis only. Never used by the SQL runner."""
import sqlglot
from sqlglot import exp
from app.services.database_source import current_dialect
from app.services.native_sql_dialect import parser_dialect


def parse_analysis(sql,**kwargs):
    tree=sqlglot.parse_one(sql,read=parser_dialect(kwargs.pop('read',current_dialect())),**kwargs)
    def canonical(node):
        if isinstance(node, exp.Anonymous) and node.name.lower() in {'toyear', 'tomonth'} and len(node.expressions) == 1:
            return exp.Extract(this=exp.Var(this='YEAR' if node.name.lower() == 'toyear' else 'MONTH'), expression=node.expressions[0].copy())
        for cls,unit in ((exp.Year,'YEAR'),(exp.Month,'MONTH'),(exp.Day,'DAY')):
            if isinstance(node,cls):
                return exp.Extract(this=exp.Var(this=unit),expression=node.this.copy())
        return node
    return tree.transform(canonical)
