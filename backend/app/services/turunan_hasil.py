"""Nilai turunan dari hasil yang sudah tampil: total kelompok aditif dan tanggal yang boleh disebut penjelasan.

Dipakai `summary_evidence` dan `previous_result_context`. Dulu tinggal di `previous_result_context` sehingga
`summary_evidence` mengimpor lapisan di atasnya (siklus impor inti chat, 12 Des 2026).
"""
from app.services.sql_analysis import parse_analysis
from app.services.database_source import current_dialect
import re
from decimal import Decimal
from datetime import date
from app.services.result_semantics import result_column_metadata


# Dipindah dari previous_result_context (12 Des 2026): summary_evidence tidak lagi mengimpor lapisan di atasnya.
def _additive_group_totals(tab):
    """Evidence for combining disjoint, complete SQL GROUP BY buckets.

    These are totals of returned scope, never an assertion about omitted groups.
    Ratios, averages, DISTINCT and window values cannot be rolled up.
    """
    from app.services.answer_completion import incomplete_current_data
    if incomplete_current_data(tab) or not tab.get('sample_complete') or tab.get('truncated') or not tab.get('rows'):
        return []
    from decimal import Decimal
    from app.services.result_semantics import result_column_metadata
    import sqlglot
    from sqlglot import exp
    try:
        tree=parse_analysis(tab.get('sql') or '',read=current_dialect())
        if not isinstance(tree,exp.Select) or not tree.args.get('group'):
            return []
        columns=tab['columns']; projections=tree.expressions
        if len(projections)!=len(columns):return []
        group_indexes=[]
        for group in tree.args['group'].expressions:
            index=None
            if isinstance(group,exp.Literal) and not group.is_string and str(group.this).isdigit():
                index=int(group.this)-1
            else:
                for i,p in enumerate(projections):
                    value=p.this if isinstance(p,exp.Alias) else p
                    if group==value or isinstance(group,exp.Column) and not group.table and group.name==p.alias_or_name:
                        index=i;break
            if index is None or not 0<=index<len(columns):return []
            group_indexes.append(index)
        rows=tab['rows']
        if any(len(r)!=len(columns) for r in rows):return []
        keys=[tuple(str(r[i]) for i in group_indexes) for r in rows]
        if len(set(keys))!=len(keys):return []
        metadata=result_column_metadata(tab['sql'],columns)
        measures=[(i,c) for i,c in enumerate(columns) if i not in group_indexes and metadata.get(c,{}).get('additive')]
        if not measures:return []
        year_indexes=[i for i in group_indexes if metadata.get(columns[i],{}).get('period_unit')=='year']
        buckets={}
        for r in rows:
            key=tuple(r[i] for i in year_indexes)
            buckets.setdefault(key,[]).append(r)
        output=[]
        for key,bucket in buckets.items():
            totals={}
            for i,c in measures:
                values=[r[i] for r in bucket if r[i] is not None]
                if values and all(isinstance(v,(int,float,Decimal)) and not isinstance(v,bool) for v in values):
                    totals[c]=float(sum(Decimal(str(v)) for v in values))
            if totals:output.append({'period':dict(zip((columns[i] for i in year_indexes),key)),
                                     'totals':totals,'group_count':len(bucket),'coverage':'returned_groups'})
        return output
    except Exception:
        return []


def _explanation_dates(tab):
    """Dates from returned cells or reachable, constraining period predicates."""
    from datetime import date,datetime
    dates=set()
    def parse(value):
        if isinstance(value,(date,datetime)):return value.date() if isinstance(value,datetime) else value
        if isinstance(value,str) and re.match(r'^\d{4}-\d{2}-\d{2}(?:[ T]|$)',value):
            try:return date.fromisoformat(value[:10])
            except ValueError:return None
        return None
    for row in tab.get('rows',[]):
        for value in row:
            d=parse(value)
            if d:dates.add(d)
    from app.services.calendar_evidence import sql_boundary_dates
    dates.update(sql_boundary_dates(tab.get('sql') or ''))
    return dates
