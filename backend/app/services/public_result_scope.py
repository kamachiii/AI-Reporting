"""Public follow-up scope, excluding physical tables, columns and SQL."""
import re

from app.services.summary_evidence import _sql_period_years
from app.services.vanna_context import month_window


def _source_domain(sql):
    import sqlglot
    from sqlglot import exp
    from sqlglot.optimizer.scope import build_scope, Scope
    found=set();seen=set()
    mapping={'untt_penjualan':'penjualan','untt_pembelian':'pembelian',
             'srvt_wo':'servis','srvt_faktur':'servis','srvt_wodetail':'servis','srvt_fakturdetail':'servis'}
    def visit(scope):
        if scope is None or id(scope) in seen:return
        seen.add(id(scope))
        for _, source in scope.selected_sources.values():
            if isinstance(source,Scope):visit(source)
            elif isinstance(source,exp.Table) and source.name.casefold() in mapping:
                found.add(mapping[source.name.casefold()])
        for child in scope.union_scopes:visit(child)
    try:visit(build_scope(sqlglot.parse_one(sql,read='postgres')))
    except Exception:return None
    return next(iter(found)) if len(found)==1 else None


def public_result_scope(spec, sql):
    spec = spec if isinstance(spec, dict) else {}
    domains = spec.get('domains') if isinstance(spec.get('domains'), dict) else {}
    names = [name for name in domains if name in {'penjualan','pembelian','servis','part'}]
    name = names[0] if len(names) == 1 else None
    domain = domains.get(name) if isinstance(domains.get(name), dict) else {}
    all_periods = domain.get('all_periods') is True
    requested = domain.get('periods') or spec.get('periods') or []
    requested = requested if isinstance(requested, (list,tuple)) else []
    periods = [str(year) for year in requested if re.fullmatch(r'20\d{2}',str(year))]
    source = 'request' if periods or all_periods else 'sql'
    if all_periods:
        periods = []
    elif not periods:
        periods = [str(year) for year in _sql_period_years(sql)] if sql else []
    window = month_window(domain.get('filters_text') or '') or spec.get('month_window')
    valid_window = (isinstance(window,list) and len(window)==2
                    and all(isinstance(value,int) and not isinstance(value,bool) and 1<=value<=12 for value in window))
    return {'domain':name or (_source_domain(sql) if sql else None),'periods':list(dict.fromkeys(periods)),
            'all_periods':all_periods,'month_window':window if valid_window else None,
            'source':source}
