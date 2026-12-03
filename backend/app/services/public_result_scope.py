"""Public follow-up scope, excluding physical tables, columns and SQL."""
from app.services.sql_analysis import parse_analysis
from app.services.database_source import current_dialect
import re

from app.services.summary_evidence import _sql_period_years
from app.services.vanna_context import month_window


def _saved_scope(item):
    saved=item.get('scope_metadata')
    if isinstance(saved,dict):return saved
    metadata=item.get('result_metadata')
    saved=metadata.get('scope') if isinstance(metadata,dict) else None
    return saved if isinstance(saved,dict) else {}


def restore_calendar_context(spec, sql):
    """Restore lost calendar detail only from stored text AND equal SQL bounds.

    This never changes SQL or supplies missing metric/date-source definitions.
    Native declarations, explicit clears, open periods and precise contracts win.
    """
    from datetime import date
    from app.services.period_scope import normalize_context_periods, set_ranges, range_years, refresh_period_summary
    from app.services.request_semantics import explicit_date_range, explicit_month_ranges
    result=normalize_context_periods(spec if isinstance(spec,dict) else {})
    domains=result.get('domains')
    if not isinstance(domains,dict) or len(domains)!=1:return result
    domain=next(iter(domains.values()))
    if not isinstance(domain,dict):return result
    if (domain.get('all_periods') or domain.get('period_origin') in {'native_declaration','previous_domain'}
            or domain.get('period_kind')=='range_from_year' or result.get('month_window')
            or domain.get('month_window') or any(key in domain or key in result for key in ('date_range','date_ranges'))):
        return result
    text=domain.get('filters_text')
    if not isinstance(text,str) or not text:return result
    bound=explicit_date_range(text)
    bounds=[bound] if bound else explicit_month_ranges(text)
    if not bounds:return result
    declared=domain.get('periods') or result.get('periods') or []
    if not isinstance(declared,list):return result
    if declared and set(map(str,declared))!=set(range_years(bounds)):return result
    from app.services.calendar_evidence import sql_calendar_constraints, _merge
    constraints=sql_calendar_constraints(sql) if sql else []
    requested=_merge([(date.fromisoformat(b['start']).toordinal(),date.fromisoformat(b['end_exclusive']).toordinal()) for b in bounds])
    # Multiple different date-source restrictions cannot identify one calendar
    # basis. Unsupported/unbounded SQL is not permission to infer a whole year.
    if constraints and all(value.intervals==requested for value in constraints):
        set_ranges(domain,bounds)
        domain.pop('calendar_precision',None)
        domain['calendar_origin']='stored_text_and_sql'
        return refresh_period_summary(result)
    domain['calendar_precision']='unavailable'
    return result


def result_request_context(item, parent=None):
    """One read-only calendar frame for response metadata and prior evidence."""
    from app.services.period_scope import normalize_context_periods, refresh_period_summary
    from app.services.vanna_context import request_context
    from copy import deepcopy
    parent=parent if isinstance(parent,dict) else {}
    raw=item.get('request_context')
    inherited=raw is None and isinstance(parent.get('request_context'),dict)
    if inherited:raw=parent['request_context']
    if isinstance(raw,dict):
        spec=normalize_context_periods(raw)
        if inherited and isinstance(spec.get('domains'),dict) and len(spec['domains'])>1:
            identities={'sub_mobil':'penjualan','unit':'penjualan','sales':'penjualan',
                        'sub_pembelian':'pembelian','purchase':'pembelian',
                        'sub_servis':'servis','service':'servis','sub_part':'part','part':'part'}
            name=identities.get(item.get('id')) or _source_domain(item.get('sql') or '')
            if name in spec['domains']:
                spec['domains']={name:spec['domains'][name]}
                spec=refresh_period_summary(spec)
            else:
                # A parent comparison cannot donate all its years to an
                # unidentified tab. Retain only SQL evidence for this tab.
                spec={}
    elif raw is not None:
        spec={}  # Malformed historical metadata is not a new source contract.
    else:
        sql=item.get('sql') or ''
        text=item.get('query_context') or item.get('scope') or parent.get('query_context') or item.get('question') or parent.get('question') or ''
        parsed=request_context(text,text)
        saved=_saved_scope(item)
        name=saved.get('domain') or _source_domain(sql)
        if name not in parsed.get('domains',{}) and len(parsed.get('domains',{}))==1:
            name=next(iter(parsed['domains']))
        local=(parsed.get('domains') or {}).get(name,{})
        calendar={key:deepcopy(saved[key]) for key in ('periods','all_periods','date_range','date_ranges','month_window','calendar_precision') if key in saved}
        calendar.setdefault('periods',[str(y) for y in _sql_period_years(sql)] if sql else [])
        calendar.setdefault('all_periods',False)
        calendar['filters_text']=local.get('filters_text') or text
        spec={'version':2,'domains':{name:calendar},'periods':calendar['periods'],
              'month_window':calendar.get('month_window')} if name else {}
    return restore_calendar_context(spec,item.get('sql') or '')


def restore_active_calendar(active, evidence, *, pending=False):
    """Enrich an owned native frame only from its associated completed result."""
    from copy import deepcopy
    from app.services.period_scope import scope_ranges,refresh_period_summary
    if (pending or not isinstance(active,dict) or not isinstance(evidence,dict)
            or type(evidence.get('query_id')) is not int
            or not active.get('resolved_question') or active['resolved_question']!=evidence.get('question')
            or not isinstance(active.get('domains'),dict)):
        return active
    result=deepcopy(active);changed=False
    for name,domain in active['domains'].items():
        candidates=[]
        for tab in evidence.get('tabs') or []:
            if not isinstance(tab,dict) or not tab.get('sql'):continue
            source=_saved_scope(tab).get('domain') or _source_domain(tab['sql'])
            if source!=name:continue
            projected={**deepcopy(active),'domains':{name:deepcopy(domain)},'periods':domain.get('periods') or []}
            restored=restore_calendar_context(projected,tab['sql'])
            selected=restored['domains'][name]
            if selected.get('calendar_origin')=='stored_text_and_sql' and scope_ranges(selected):
                candidates.append(selected)
        if candidates and all(scope_ranges(c)==scope_ranges(candidates[0]) for c in candidates):
            result['domains'][name]=candidates[0];changed=True
    return refresh_period_summary(result) if changed else active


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
        for child in scope.set_operation_scopes:visit(child)
    try:visit(build_scope(parse_analysis(sql,read=current_dialect())))
    except Exception:return None
    return next(iter(found)) if len(found)==1 else None


def public_result_scope(spec, sql):
    spec = spec if isinstance(spec, dict) else {}
    from app.services.period_scope import normalize_context_periods,scope_ranges
    spec=restore_calendar_context(spec,sql)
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
    result={'domain':name or (_source_domain(sql) if sql else None),'periods':list(dict.fromkeys(periods)),
            'all_periods':all_periods,'month_window':window if valid_window else None,
            'source':source}
    bounds=scope_ranges(domain) or (scope_ranges(spec) if len(names)<=1 else [])
    if bounds or all_periods:result['month_window']=None
    if bounds and not all_periods:
        result['date_range' if len(bounds)==1 else 'date_ranges']=bounds[0] if len(bounds)==1 else bounds
    if (domain.get('calendar_precision') or spec.get('calendar_precision'))=='unavailable':result['calendar_precision']='unavailable'
    return result


def public_reference_scope(tab):
    """Use safe persisted scope for explanations; old references remain readable."""
    saved=_saved_scope(tab)
    spec=result_request_context(tab)
    result=public_result_scope(spec,tab.get('sql') or '')
    if isinstance(saved,dict) and saved.get('source') in {'request','sql'}:
        result['source']=saved['source']
    return result
