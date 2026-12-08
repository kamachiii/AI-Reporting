"""Evidence from this conversation, never from the reusable SQL Memory library."""
from app.services.sql_analysis import parse_analysis
from app.services.database_source import current_dialect, result_dialect,source_metadata
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, create_model
from app.services.supporting_evidence import SupportingAnswer
from app.services.batas_hasil import MAX_LIMIT
from app.services.request_semantics import KEASLIAN_DATA


def _zero_count_evidence(sql, columns, rows, complete, *, include_columns=False):
    """Trace output count aliases through CTE projections, not money column names."""
    if not complete or not rows:
        return ([],[],[]) if include_columns else []
    import sqlglot
    from sqlglot import exp
    from sqlglot.optimizer.scope import build_scope, Scope
    try:
        tree = parse_analysis(sql, read=current_dialect())
        scope = build_scope(tree)
    except Exception:
        return ([],[],[]) if include_columns else []
    if scope is None or not isinstance(scope.expression, exp.Select):
        return ([],[],[]) if include_columns else []

    def is_count(current_scope, expression, visited, population=False):
        if isinstance(expression, (exp.Alias, exp.Cast, exp.Paren)):
            return is_count(current_scope, expression.this, visited,population)
        if isinstance(expression, exp.Count):
            if not population:return True
            target=expression.this
            if isinstance(target,exp.Distinct):
                target=target.expressions[0] if len(target.expressions)==1 else None
            if isinstance(target,(exp.Star,exp.Literal)):return True
            if isinstance(target,exp.Column) and target.name.casefold()=='nomor':
                base=current_scope.expression.args.get('from_')
                table=base.this if base else None
                return bool(isinstance(table,exp.Table) and table.name.casefold() in
                    {'srvt_wo','srvt_faktur','untt_penjualan','untt_pembelian'} and
                    (target.table.casefold()==table.alias_or_name.casefold() or
                     not target.table and len(current_scope.selected_sources)==1))
            return False
        if isinstance(expression, exp.Filter):
            return not population and is_count(current_scope,expression.this,visited)
        if isinstance(expression, exp.Coalesce):
            return is_count(current_scope, expression.this, visited,population) and all(
                isinstance(e, exp.Literal) and str(e.this) == "0"
                for e in expression.expressions)
        if isinstance(expression,exp.Subquery) and isinstance(expression.this,exp.Select):
            child=next((s for s in current_scope.subquery_scopes if s.expression is expression.this),None)
            if child and len(child.expression.expressions)==1 and not child.expression.args.get('group'):
                key=(id(child),'scalar_count')
                return key not in visited and is_count(child,child.expression.expressions[0],visited|{key},population)
            return False
        if not isinstance(expression, exp.Column):
            return False
        sources = current_scope.selected_sources
        if expression.table:
            source = next((s for alias, (_node, s) in sources.items()
                           if alias.casefold() == expression.table.casefold()), None)
        elif len(sources) == 1:
            source = next(iter(sources.values()))[1]
        else:
            return False
        if not isinstance(source, Scope) or not isinstance(source.expression, exp.Select):
            return False
        key = (id(source), expression.name.casefold())
        if key in visited:
            return False
        projection = next((p for p in source.expression.expressions
                           if p.alias_or_name.casefold() == expression.name.casefold()), None)
        return projection is not None and is_count(source, projection, visited | {key},population)

    count_names = {p.alias_or_name.casefold() for p in scope.expression.expressions
                   if is_count(scope, p, set())}
    zeros = [name for index, name in enumerate(columns)
            if str(name).casefold() in count_names
            and all(index < len(row) and row[index] == 0 for row in rows)]
    names=[name for name in columns if str(name).casefold() in count_names]
    population_names={p.alias_or_name.casefold() for p in scope.expression.expressions
                      if is_count(scope,p,set(),True)}
    population=[name for name in columns if str(name).casefold() in population_names]
    return (zeros,names,population) if include_columns else zeros


@result_dialect
def previous_result_context(answer: dict) -> dict | None:
    if answer.get("source") == "memory":
        return None
    if answer.get("result_context"):
        stored = answer["result_context"]
        # Refresh derived evidence when a previous explanation references the
        # same result. Keep the original query id, not the explanation's audit id.
        refreshed=previous_result_context({"source": answer.get("source"),
            "question": stored.get("question"), "query_id": stored.get("query_id"),
            'is_partial':bool(stored.get('is_partial') or answer.get('is_partial')),
            "tabs": [dict(t, query_context=t.get("scope")) for t in stored["tabs"]]})
        if refreshed:
            for tab,old in zip(refreshed['tabs'],stored['tabs']):
                if old.get('additional_evidence'):tab['additional_evidence']=old['additional_evidence']
                if old.get('supporting_results'):tab['supporting_results']=old['supporting_results']
        return refreshed
    tabs = answer.get("tabs") or [answer]
    evidence = []
    for index, tab in enumerate(tabs[:8]):
        sql = str(tab.get("sql") or "")
        if not sql or tab.get("error"):
            continue
        columns = list(tab.get("columns") or [])
        rows = list(tab.get("rows") or [])
        if not columns:
            continue
        complete = (tab.get("row_count", len(rows)) == len(rows) and len(rows) <= MAX_LIMIT
                    and not (tab.get("truncated") or answer.get("truncated")))
        zero_counts,count_columns,population_columns = _zero_count_evidence(sql, columns, rows, complete,include_columns=True)
        all_counts_zero=bool(population_columns and set(zero_counts)==set(count_columns))
        # Other returned measures can contain data even if every visit count is
        # zero (for example invoices dated this year for WOs dated last year).
        from decimal import Decimal
        other_values_present=any(isinstance(v,(int,float,Decimal)) and not isinstance(v,bool) and v!=0
            for row in rows for i,v in enumerate(row) if i<len(columns)
            and columns[i] not in count_columns
            and str(columns[i]).casefold() not in {'month','bulan','periode_bulan','year','tahun','thn'})
        all_counts_zero=all_counts_zero and not other_values_present
        unavailable = (tab.get('result_quality') or answer.get('result_quality'))=='dimension_data_unavailable'
        from app.services.public_result_scope import result_request_context
        request=result_request_context(tab,answer if tab is not answer else None)
        domains=request.get('domains') or {}
        value_choices=tab.get('requested_value_choices') or {}
        if not value_choices and isinstance(domains,dict):
            value_choices={name:item['comparison_values'] for name,item in domains.items()
                          if isinstance(item,dict) and item.get('comparison_values')}
        if not isinstance(value_choices,dict):value_choices={}
        from app.services.public_result_scope import public_result_scope
        from app.services.answer_completion import incomplete_current_data
        completion=tab.get('answer_completion') if incomplete_current_data(tab) else None
        evidence.append({
            "id": str(tab.get("id") or f"result_{index}"),
            "title": tab.get("title") or "Hasil sebelumnya",
            "scope": tab.get("query_context") or answer.get("query_context")
                     or answer.get("question") or "",
            "scope_metadata":public_result_scope(request,sql),
            "sql": sql, "columns": columns,
            "rows": rows[:MAX_LIMIT], "row_count": tab.get("row_count", len(rows)),
            "sample_complete": complete,
            **({'answer_completion':dict(completion)} if completion else {}),
            "zero_count_columns": zero_counts,
            "count_columns":count_columns,
            "population_count_columns":population_columns,
            "fact_status": ('dimension_data_unavailable' if unavailable else "no_result_rows" if not rows else
                            "no_counted_records" if all_counts_zero else "values_present_or_unknown"),
            "truncated": bool(tab.get("truncated") or answer.get("truncated")),
            'requested_value_choices':value_choices,
            **({'hidden_placeholder_rows':tab.get('excluded_placeholder_rows',answer.get('excluded_placeholder_rows',0))}
               if unavailable else {}),
        })
    if not evidence:
        return None
    for tab in evidence:
        tab['derived_totals'] = [] if tab.get('answer_completion') else _additive_group_totals(tab)
        from app.services.result_semantics import result_column_metadata
        metadata=result_column_metadata(tab['sql'],tab['columns'])
        tab['dimension_cardinalities']={name:len({str(row[i]) for row in tab['rows'] if row[i] is not None})
            for i,name in enumerate(tab['columns']) if metadata.get(name,{}).get('kind')=='dimension'}
        from app.services.summary_evidence import OBSERVATION_MEANING
        from app.services.summary_evidence import comparison_policy_examples
        tab['policy_examples']={name:example for name,choices in tab['requested_value_choices'].items()
                                if (example:=comparison_policy_examples(choices)) is not None}
        tab['observation_basis'] = {'kind':'returned_query_rows',
                                   **({'answer_complete':False} if tab.get('answer_completion') else {}),
                                   'population_absence_proven':False,
                                   'population_presence_proven':any(
                                       i<len(row) and isinstance(row[i],(int,float,Decimal))
                                       and not isinstance(row[i],bool) and row[i]>0
                                       for i,name in enumerate(tab['columns'])
                                       if name in tab['population_count_columns'] for row in tab['rows']),
                                   'source_completeness_proven':False,
                                   'meaning':OBSERVATION_MEANING}
    return {"question": answer.get("query_context") or answer.get("question") or "",
            'database_source':answer.get('database_source') or source_metadata(),
            **({'is_partial':True} if answer.get('is_partial') else {}),
            "query_id": answer.get("query_id"), "tabs": evidence}


def latest_result_context(history: list[dict]) -> dict | None:
    reference_id=None
    for entry in reversed(history):
        if entry.get('role')=='assistant' and entry.get('conversation_kind')=='technical_failure':
            ref=(entry.get('request_context') or {}).get('reference') or {}
            if ref.get('operation')!='explain_previous_result' or not ref.get('query_id'):
                return None  # Never substitute an older result for failed new data.
            reference_id=ref['query_id']
        if entry.get("role") == "assistant" and entry.get("result_context"):
            if reference_id is None or entry['result_context'].get('query_id')==reference_id:
                return entry["result_context"]
    return None


def can_explain_previous(attempts, executions) -> bool:
    """An intent repair can use prior evidence, never a failed SQL execution.

    A rejected diagnostic candidate produced no data. A subsequent correct
    explanation still uses the existing result; all rejections remain in audit.
    Security gate failures cannot be converted into successful explanations.
    """
    return not executions and all(a.get("ok") is False and a.get("gate") == "intent"
                                  for a in attempts)


def can_explain_verified_diagnosis(attempts,executions) -> bool:
    """New evidence is valid only after its own successful verification/execution."""
    return bool(executions and attempts and attempts[-1].get('ok') is True
                and executions[-1].get('sql') and executions[-1].get('sql')==(attempts[-1].get('sql_final_verifier') or attempts[-1].get('sql'))
                and executions[-1].get('kolom') and not executions[-1].get('error'))


def asks_to_explain_result(question: str, context: dict | None = None) -> bool:
    """Used only for contextual diagnostics, never as the general chat router."""
    if context:
        previous_scope = " ".join(t["scope"] + " " + t["title"] for t in context["tabs"])
        from app.services.summary_evidence import _sql_period_years
        scope_years = set(re.findall(r"\b20\d{2}\b", previous_scope))
        scope_years.update(str(year) for tab in context['tabs'] for year in _sql_period_years(tab.get('sql') or ''))
        if set(re.findall(r"\b20\d{2}\b", question)) - scope_years:
            return False
        domains = {"servis": r"\b(?:servis|bengkel|wo)\b", "penjualan": r"\b(?:penjualan|mobil)\b",
                   "sparepart": r"\b(?:sparepart|suku cadang|stok)\b"}
        if any(re.search(pattern, question, re.I) and not re.search(pattern, previous_scope, re.I)
               for pattern in domains.values()):
            return False
    interpretation = bool(context and (re.search(
        r'\b(?:berarti|bermakna|maksudnya|apa\s+artinya|bisa\s+(?:disimpulkan|dikatakan)|kesimpulan(?:nya)?)\b', question, re.I) or KEASLIAN_DATA.search(question)))
    return (interpretation or bool(re.search(r"\b(?:kenapa|mengapa|kok|jelaskan|penjelasan|alasan|"
                          r"apa maksud|bagaimana bisa|dari mana|darimana|sumber data|asal data|"
                          r"cara (?:hitung\w*|menghitung\w*|perhitungan\w*)|dasar perhitungan)\b", question, re.I))) and not bool(
        re.search(r"\b(?:tampilkan|ambil|bandingkan|carikan|daftar|hitung)\b|"
                  r"\b(?:cek|periksa)\s+(?:semua|seluruh|jumlah|total|faktur|wo|transaksi)\b", question, re.I))


def has_known_zero_reference(question: str, context: dict | None) -> bool:
    """Known count-zero/empty evidence answers this reference, not a new query."""
    known = bool(context and asks_to_explain_result(question,context)
                and re.search(r'\b(?:nol|0|kosong)\b',question,re.I)
                and sum(t.get('fact_status') in {'no_result_rows','no_counted_records'}
                        for t in context.get('tabs',[])) == 1)
    if not known:return False
    target=next(t for t in context['tabs'] if t.get('fact_status') in {'no_result_rows','no_counted_records'})
    domain={'sub_servis':'servis','service':'servis','sub_mobil':'penjualan','unit':'penjualan',
            'sub_pembelian':'pembelian','sub_part':'sparepart','part':'sparepart'}.get(target['id'])
    target_text=domain or target['title']+' '+target['scope']
    for pattern in [r'\b(?:penjualan|mobil)\b',r'\b(?:servis|bengkel|wo)\b',r'\b(?:pembelian|pengadaan)\b']:
        if re.search(pattern,question,re.I) and not re.search(pattern,target_text,re.I):
            return False
    return True


class ExplainPreviousResultArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tab_ids: list[str] = Field(min_length=1)
    explanation: str = Field(min_length=1, max_length=2400)
    supporting_answers: list[SupportingAnswer] = Field(default_factory=list,max_length=8)


class DiagnosePreviousResultArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tab_id: str
    sql: str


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


def _returned_evidence_complete(tab):
    return bool(tab.get('sample_complete',tab.get('row_count',0)==len(tab.get('rows') or []))
                and not tab.get('truncated'))


def _explanation_numeric_evidence(tab):
    """Add only proven additive totals of complete single-calendar groups.

    Never sum averages, distinct counts, rankings, duplicated periods or samples.
    Currency text must match the existing formatter exactly, not a loose tolerance.
    """
    from app.services.presenter import kumpulkan_angka_diizinkan
    from app.services.result_semantics import MONEY_FIELDS
    from app.services.fanout_engine import _format_rupiah_singkat
    allowed=kumpulkan_angka_diizinkan('',tab['rows'],tab['row_count'])
    money=set()
    from app.services.result_semantics import result_column_metadata
    metadata=result_column_metadata(tab.get('sql') or '',tab.get('columns') or [])
    from app.services.summary_evidence import build_summary_evidence
    shared = build_summary_evidence(tab.get('sql') or '', tab.get('columns') or [],
        tab.get('rows') or [], tab.get('row_count',0),
        complete=_returned_evidence_complete(tab))
    allowed.extend(shared['allowed_numbers'])
    allowed.extend(tab.get('dimension_cardinalities',{}).values())
    for derived in _additive_group_totals(tab):
        allowed.append(derived['group_count'])
        for column,value in derived['totals'].items():
            allowed.append(value)
            if metadata.get(column,{}).get('kind')=='money':money.add(value)
    try:
        import sqlglot
        from sqlglot import exp
        from app.services.sqlglot_kompat import lineage
        from decimal import Decimal
        tree=parse_analysis(tab.get('sql') or '',read=current_dialect())
        cte_sources={cte.alias:cte.this for cte in tree.find_all(exp.CTE)}
        rows=tab['rows'];columns=tab['columns']
        def calendar(expression):
            return bool(any(str(e.this).upper()=='MONTH' for e in expression.find_all(exp.Extract)) or
                        any(str(e.args.get('unit')).strip("'\"").lower()=='month' for e in expression.find_all(exp.DateTrunc,exp.TimestampTrunc)) or
                        any('%m' in str(e.args.get('format')) or 'MM' in str(e.args.get('format')) for e in expression.find_all(exp.TimeToStr)))
        def calendar_group(select):
            group=select.args.get('group') if isinstance(select,exp.Select) else None
            if not group or len(group.expressions)!=1:return False
            expression=group.expressions[0]
            if isinstance(expression,exp.Literal) and not expression.is_string and str(expression.this).isdigit():
                index=int(expression.this)-1
                expression=select.expressions[index] if 0<=index<len(select.expressions) else expression
            elif isinstance(expression,exp.Column):
                expression=next((p for p in select.expressions if p.alias_or_name==expression.name or
                                 isinstance(p.this,exp.Column) and p.this.name==expression.name),expression)
            if calendar(expression):return True
            if isinstance(expression,exp.Alias):
                try:
                    return any(calendar(n.expression) for n in lineage(expression.alias_or_name,select,
                        sources=cte_sources,dialect=current_dialect()).walk())
                except Exception:return False
            if isinstance(expression,exp.Column):
                # SQLGlot trims unneeded projections from a measure's lineage.
                # Resolve the actual GROUP BY field through the retained CTEs.
                try:
                    probe=select.copy()
                    probe.set('expressions',[exp.alias_(expression.copy(),'calendar_evidence')])
                    return any(calendar(n.expression) for n in lineage('calendar_evidence',probe,
                        sources=cte_sources,dialect=current_dialect()).walk())
                except Exception:return False
            return False
        month_idx=next((i for i,c in enumerate(columns) if str(c).casefold() in {'month','bulan','periode_bulan'}),None)
        complete=bool(tab.get('sample_complete') and not tab.get('truncated') and
                      1<len(rows)<=20 and month_idx is not None and
                      len({str(r[month_idx]) for r in rows})==len(rows) and not tree.find(exp.Window) and
                      all(not str(l.expression.this).isdigit() or int(l.expression.this)>=MAX_LIMIT for l in tree.find_all(exp.Limit)))
        for i,column in enumerate(columns):
            nodes=list(lineage(str(column),tree,dialect=current_dialect()).walk())
            expressions=[n.expression for n in nodes if not isinstance(n.expression,exp.Table)]
            fields={n.name.split('.')[-1].casefold() for n in nodes if isinstance(n.expression,exp.Table)}
            values=[r[i] for r in rows if i<len(r) and isinstance(r[i],(int,float,Decimal)) and not isinstance(r[i],bool)]
            numeric_money=bool(fields & set(MONEY_FIELDS)) and not any(e.find(exp.Count,exp.Div) for e in expressions)
            if numeric_money:money.update(float(v) for v in values)
            additive=[n for n in nodes if n.expression.find(exp.Sum,exp.Count) and calendar_group(n.source)]
            if (complete and i!=month_idx and len(values)==len(rows) and additive and
                    not any(e.find(exp.Avg,exp.Min,exp.Max,exp.Div,exp.Distinct) for e in expressions)):
                total=float(sum(values));allowed.append(total)
                if numeric_money:money.add(total)
    except Exception:
        pass  # Unproven derivations remain unavailable, never fabricated.
    return allowed,{_format_rupiah_singkat(v) for v in money}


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


def _scoped_zero_count_claim(text, evidences):
    """A zero for one returned identity/year cannot establish global emptiness."""
    import sqlglot
    from sqlglot import exp
    from app.services.result_shape_guard import _conditional_measure_years
    from app.services.result_semantics import result_column_metadata
    match=re.search(r'tidak ada (?:transaksi|data|baris)|tidak ditemukan (?:transaksi|data)',text,re.I)
    if not match:return False
    years=re.findall(r'\b20\d{2}\b',text[match.end():])
    if not years:years=re.findall(r'\b20\d{2}\b',text[:match.start()])[-1:]
    if len(set(years))!=1:return False
    claimed_year=set(years)
    for tab in evidences:
        if not tab.get('sample_complete') or tab.get('truncated'):continue
        try:
            tree=parse_analysis(tab['sql'],read=current_dialect())
            if not isinstance(tree,exp.Select):continue
            columns=tab['columns'];metadata=result_column_metadata(tab['sql'],columns)
            identities=[i for i,c in enumerate(columns) if metadata.get(c,{}).get('kind')=='dimension' and not metadata[c].get('period_unit')]
            period_indexes=[i for i,c in enumerate(columns) if metadata.get(c,{}).get('period_unit')=='year']
            for row in tab['rows']:
                labels=[str(row[i]) for i in identities if isinstance(row[i],str) and row[i].strip()]
                if not labels or not all(label.casefold() in text.casefold() for label in labels):continue
                zeros=_zero_count_evidence(tab['sql'],columns,[row],True)
                for column in zeros:
                    index=columns.index(column)
                    projection=tree.expressions[index]
                    measured_years=_conditional_measure_years(tree,tree,projection)
                    if not measured_years and len(period_indexes)==1:
                        measured_years={str(row[period_indexes[0]])}
                    if measured_years==claimed_year:return True
        except Exception:continue
    return False


def explanation_error(context: dict, args: ExplainPreviousResultArgs, *, answer_checks_enabled: bool = True) -> str | None:
    from app.services.presenter import angka_melanggar, kumpulkan_angka_diizinkan
    selected = [t for t in context["tabs"] if t["id"] in args.tab_ids]
    if set(args.tab_ids) != {t["id"] for t in selected}:
        return "Rujukan tab tidak tersedia dalam hasil percakapan ini."
    if args.supporting_answers:
        from app.services.supporting_evidence import validate_supporting_answers
        try:
            validate_supporting_answers([item.model_dump() for item in args.supporting_answers],
                [item for tab in selected for item in tab.get('supporting_results',[])],question=context.get('question',''))
        except ValueError as error:return str(error)
    if answer_checks_enabled and any(t.get('fact_status')=='dimension_data_unavailable' for t in selected) and re.search(
            r'tidak ada (?:transaksi|data|baris)|tidak ditemukan (?:transaksi|data)',args.explanation,re.I):
        return 'Kelompok tanpa pemetaan dimensi disembunyikan. Ini tidak membuktikan transaksi kosong; jelaskan ketiadaan pemetaan, bukan ketiadaan transaksi.'
    if re.search(r"\b(?:fact_status|zero_count_columns|sample_complete|sub_servis|sub_mobil|"
                 r"explain_previous_result|diagnose_previous_result)\b", args.explanation):
        return "Jelaskan dengan bahasa pengguna dan judul tab. Jangan tampilkan nama field/tool internal."
    allowed = []
    money_text=set()
    for tab in selected:
        for evidence in [tab]+tab.get('additional_evidence',[]):
            numbers,formatted=_explanation_numeric_evidence(evidence)
            allowed += numbers;money_text.update(formatted)
    if answer_checks_enabled and any(t.get('fact_status') not in {'no_result_rows','no_counted_records'} for t in selected) and re.search(
            r'\b(?:kedua(?:nya)?|semua|seluruh)\s+tab(?:\s+(?:sebelumnya|tersebut|ini|itu))?\s+'
            r'(?:sama[- ]sama\s+)?(?:kosong|tidak\s+(?:ada|mengembalikan|memiliki)\s+(?:baris|data|transaksi)|hasilnya nol)',args.explanation,re.I):
        return 'Tab dengan hasil terisi tidak boleh disebut kosong bersama tab lain. Jelaskan status setiap tab berdasarkan buktinya.'
    # Zero is permitted as the distinction 'no rows is not Rp0', not a new fact.
    from app.services.result_shape_guard import _requested_service_intervals
    intervals=set()
    for tab in selected:
        positive,excluded=_requested_service_intervals(tab['scope']+' '+tab['title'])
        intervals.update(positive|excluded)
    # A task classification is not a measured count/amount. Canonicalize only
    # explicit kilometer labels that the selected scope already contains.
    # Do not add 15000 to the permitted statistics for a 15K request.
    # Only a line's explicit list marker is formatting. Numbers in the body,
    # including the amount following that marker, remain checked against evidence.
    number_text=re.sub(r'^\s*\d{1,2}[.)]\s+', '', args.explanation, flags=re.M)
    from app.services.summary_evidence import build_summary_evidence,remove_supported_rank_phrases,remove_table_row_numbers,remove_supported_rank_lists
    number_text,_=remove_table_row_numbers(number_text)
    from app.services.summary_evidence import remove_request_number_labels
    unmatched_labels=[]
    for tab in selected:
        number_text,_,unsupported_labels=remove_request_number_labels(number_text,tab['scope']+' '+tab['title'],
            legacy_years=not tab.get('sql'),packages=False)
        unmatched_labels.extend(unsupported_labels)
    unresolved_labels=[label for label in unmatched_labels if re.search(re.escape(label)+r'(?!\w)',number_text,re.I)]
    if unresolved_labels:return 'Label ranking pada penjelasan tidak sesuai permintaan tab pilihan: '+repr(unresolved_labels)
    from app.services.summary_evidence import remove_nonstatistical_zero_phrases
    number_text=remove_nonstatistical_zero_phrases(number_text)
    from app.services.narrative_comparisons import remove_supported_comparisons
    for tab in selected:
        for item in [tab]+tab.get('additional_evidence',[]):
            number_text,_,comparison_errors=remove_supported_comparisons(number_text,item.get('sql') or '',
                item.get('columns') or [],item.get('rows') or [],item.get('row_count',0),
                complete=_returned_evidence_complete(item))
            if comparison_errors:
                return 'Perbandingan angka belum sesuai metrik/periode tab pilihan: '+repr(comparison_errors)
    from app.services.summary_evidence import remove_supported_filter_codes
    for tab in selected:
        for item in [tab]+tab.get('additional_evidence',[]):
            number_text,_=remove_supported_filter_codes(number_text,item.get('sql') or '')
    rank_facts=[];rank_period_facts=[]
    for tab in selected:
        for item in [tab]+tab.get('additional_evidence',[]):
            shared=build_summary_evidence(item.get('sql') or '',item.get('columns') or [],
                item.get('rows') or [],item.get('row_count',0),
                complete=_returned_evidence_complete(item))
            rank_facts.extend(shared['rank_positions'])
            rank_period_facts.extend(shared['ranking_period_facts'])
    number_text,_=remove_supported_rank_lists(number_text,rank_period_facts)
    number_text,_,unsupported_rank=remove_supported_rank_phrases(number_text,rank_facts)
    if unsupported_rank:return 'Posisi ranking belum sesuai bukti kelompok/periode: '+repr(unsupported_rank)
    # Exact returned textual identities may contain digits (engine sizes,
    # model names, invoice codes). Mask the full identity, not its numbers.
    labels={v for tab in selected for evidence in [tab]+tab.get('additional_evidence',[]) for row in evidence['rows'] for v in row
            if isinstance(v,str) and re.search(r'[A-Za-z]',v) and re.search(r'\d',v)}
    for label in sorted(labels,key=len,reverse=True):
        number_text=re.sub(r'(?<!\w)'+re.escape(label)+r'(?!\w)',' identitas hasil ',number_text,flags=re.I)
    from app.services.calendar_evidence import unsupported_date_ranges
    from app.services.summary_evidence import mask_result_entity_labels
    range_narrative=args.explanation
    for tab in selected:
        for evidence in [tab]+tab.get('additional_evidence',[]):
            range_narrative=mask_result_entity_labels(range_narrative,evidence.get('sql') or '',
                evidence.get('columns') or [],evidence.get('rows') or [])
    if unsupported_date_ranges(range_narrative,[t.get('sql') or '' for t in selected]):
        return 'Rentang tanggal pada penjelasan mengisi celah periode yang tidak termasuk cakupan query.'
    from app.services.summary_evidence import remove_supported_dates
    for tab in selected:
        for evidence in [tab]+tab.get('additional_evidence',[]):
            number_text,_=remove_supported_dates(number_text,evidence.get('sql') or '',
                evidence.get('columns') or [],evidence.get('rows') or [])
    for money in sorted(money_text,key=len,reverse=True):
        pattern=r'(?<!\w)'+r'\s*'.join(re.escape(part) for part in money.split())+r'(?![\w\d])'
        number_text=re.sub(pattern,' nilai rupiah terformat ',number_text,flags=re.I)
    from app.services.summary_evidence import build_summary_evidence, remove_supported_money_phrases
    scoped_money=[];scoped_quantity=[];scoped_counts={}
    for tab in selected:
        for item in [tab]+tab.get('additional_evidence',[]):
            shared=build_summary_evidence(item.get('sql') or '', item.get('columns') or [],
                item.get('rows') or [], item.get('row_count',0),
                complete=_returned_evidence_complete(item))
            values=shared['metric_values']
            scoped_money.extend(values['money']+values['untyped'])
            scoped_quantity.extend(values['quantity']+values['untyped'])
            for unit,counts in shared['count_values'].items():scoped_counts.setdefault(unit,[]).extend(counts)
    number_text, _, unsupported_money = remove_supported_money_phrases(number_text,scoped_money)
    if unsupported_money:
        return 'Nominal dengan satuan rupiah belum didukung bukti tab pilihan: '+repr(unsupported_money)
    package_pattern=r'\b(\d{1,3})(?:(?:[.,]000|000)\s*(?:km|kilometer)\b|\s*k\b(?:\s*(?:km|kilometer)\b)?)'
    package_labels=[]
    for match in re.finditer(package_pattern,number_text,re.I):
        # K is a package abbreviation here, never permission to invent 15K
        # transactions or a rupiah amount merely because the interval is 15K.
        if (re.search(r'\b(?:rp|idr)\s*$',number_text[:match.start()],re.I)
                or not re.search(r'\b(?:km|kilometer)\b',match.group(0),re.I)
                and re.match(r'\s+(?:transaksi|kunjungan|unit|faktur|baris|rupiah)\b',number_text[match.end():],re.I)):
            continue
        if int(match.group(1))*1000 not in intervals:
            value=int(match.group(1))*1000
            candidates=[t['id'] for t in context['tabs'] if value in set().union(*_requested_service_intervals(t['scope']+' '+t['title']))]
            excerpt=number_text[max(0,match.start()-80):match.end()+80]
            return ('Paket kilometer dalam penjelasan harus berasal dari cakupan tab yang dirujuk. '
                    f'Label {match.group(0)!r}, tab pilihan {args.tab_ids}, tab dengan label tersebut {candidates}. '
                    f'Pernyataan: {excerpt!r}. Pilih tab sumber label itu; jangan mengubah jumlah transaksi atau menebak paket lain.')
        package_labels.append(match)
    for match in reversed(package_labels):number_text=number_text[:match.start()]+'paket servis'+number_text[match.end():]
    from app.services.summary_evidence import remove_supported_quantity_phrases
    number_text,_,unsupported_quantity=remove_supported_quantity_phrases(number_text,scoped_quantity,count_values=scoped_counts)
    if unsupported_quantity:
        candidates={}
        for tab in context['tabs']:
            if tab['id'] in args.tab_ids:continue
            other=build_summary_evidence(tab.get('sql') or '',tab.get('columns') or [],tab.get('rows') or [],tab.get('row_count',0),
                complete=_returned_evidence_complete(tab))
            values=other['metric_values']
            supported=[phrase for phrase in unsupported_quantity if not remove_supported_quantity_phrases(
                phrase,values['quantity']+values['untyped'],count_values=other['count_values'])[2]]
            if supported:candidates[tab['id']]=supported
        return ('Angka jumlah pada penjelasan belum didukung metrik jumlah tab pilihan: '+repr(unsupported_quantity)
                +'. Tab lain dengan bukti jumlah tersebut: '+repr(candidates))
    violations = sorted(set(angka_melanggar(number_text, allowed + [0])))
    if violations:
        candidates = {t['id']: sorted(set(violations) -
                     set(angka_melanggar(number_text, allowed + [0] +
                         _explanation_numeric_evidence(t)[0])))
                      for t in context['tabs'] if t['id'] not in args.tab_ids}
        candidates = {k:v for k,v in candidates.items() if v}
        return (f'Angka penjelasan belum didukung tab pilihan: {violations}. '
                f'Pernyataan: {args.explanation[:240]!r}. '
                f'Tab lain yang memiliki bukti angka tersebut: {candidates}. '
                'Gunakan angka yang didukung; jangan menambah tab yang tidak dipakai. '
                'Jika menyebut angka dari tab lain (misalnya jumlah bulan penjualan), '
                'sertakan juga id tab itu dalam tab_ids. Untuk nama paket, gunakan '
                'label kilometer seperti 15K atau 15.000 KM, bukan angka hitungan baru.')
    # Ownership, sourced numbers/currency and internal-field privacy above
    # remain enforced. Lexical interpretation checks follow the same switch
    # as other answer semantics; they are not SQL security controls.
    if not answer_checks_enabled:return None
    def asserts_empty(text):
        for match in re.finditer(r'tidak ada (?:transaksi|data|baris)|tidak ditemukan (?:transaksi|data)',text,re.I):
            before=re.split(r'[.;!?\n]',text[:match.start()])[-1]
            after=text[match.end():]
            if re.search(r'\b(?:bukan|tidak\s+(?:berarti|membuktikan|menunjukkan)|belum\s+(?:membuktikan|menunjukkan))\b[^.;!?\n]{0,80}$',before,re.I):continue
            if re.match(r'\s+yang\s+(?:hilang|ditambah|dihapus|bertambah)\b',after,re.I):continue
            return (before+match.group(0)+re.split(r'[.;!?\n]',after)[0]).strip()[:220]
        return None
    empty_claim=asserts_empty(args.explanation)
    evidences=[e for tab in selected for e in [tab]+tab.get('additional_evidence',[])]
    if (all(t["row_count"] != 0 and not t.get("zero_count_columns") for t in selected) and empty_claim
            and not _scoped_zero_count_claim(empty_claim,evidences)):
        return f"Baris agregat saja tidak membuktikan transaksi kosong. Lakukan diagnosis bila perlu. Pernyataan yang belum didukung: {empty_claim!r}."
    if any(t["row_count"] == 0 or t.get("fact_status")=='no_counted_records' for t in selected):
        for sentence in re.split(r"(?<!\d)\.|\.(?!\d)|[!?\n]", args.explanation):
            for claim in re.finditer(r"(?:nilai transaksi|transaksi bernilai)\s+(?:benar-benar\s+)?(?:nol|0)",sentence,re.I):
                # A definition contrasts three states, rather than claiming
                # that the current transactions actually have zero value.
                if (re.search(r'\b(?:bedakan|dibedakan|perbedaan)\b',sentence,re.I)
                        and re.search(r'\bNULL\b',sentence,re.I)
                        and re.search(r'\b(?:hal|keadaan|kondisi)\s+(?:yang\s+)?berbeda\b',sentence[claim.end():],re.I)):
                    continue
                prefix=re.split(r'[,;]|\b(?:tetapi|tapi|namun)\b',sentence[:claim.start()],flags=re.I)[-1]
                if re.search(r"\bbukan(?:lah)?\b|\btidak\s+(?:(?:otomatis|langsung|selalu|serta\s+merta)\s+)?"
                             r"(?:berarti|membuktikan|sama\s+dengan|menunjukkan)|\bbelum\s+(?:membuktikan|menunjukkan|berarti)|"
                             r"\bberbeda\s+(?:dari|dengan)\s*$",prefix,re.I):continue
                return ("COUNT nol/hasil kosong tidak membuktikan transaksi bernilai nol. "
                        "Jelaskan ketiadaan jumlah yang dihitung pada filter tersebut. "
                        f"Pernyataan yang belum didukung: {sentence.strip()[:220]!r}.")
    return None


def diagnostic_scope_error(sql: str, tab: dict) -> str | None:
    """Keep diagnostic queries on the selected domain, period and service class."""
    import sqlglot
    from sqlglot import exp
    from app.services.result_shape_guard import _period_scope_error
    try:
        previous = parse_analysis(tab["sql"], read=current_dialect())
        current = parse_analysis(sql, read=current_dialect())
    except Exception:
        return "SQL diagnosis tidak dapat diparsing."
    def physical_tables(tree):
        ctes = {cte.alias_or_name.casefold() for cte in tree.find_all(exp.CTE)}
        return {table.name.casefold() for table in tree.find_all(exp.Table)
                if table.db or table.name.casefold() not in ctes}

    source = physical_tables(previous)
    target = physical_tables(current)
    prefixes = {name.split("_")[0] for name in source if "_" in name}
    if not source.intersection(target) or any(
            name.split("_")[0] not in prefixes for name in target if "_" in name):
        return "Diagnosis harus memakai domain sumber tab yang dipilih, tanpa join lintas domain."
    error = _period_scope_error(current, tab["scope"] + " " + tab["title"])
    if error:
        return error
    # Preserve literal fact filters as well as package classification. A
    # diagnostic may add a NULL/model check, but must not broaden the source.
    from sqlglot.optimizer.scope import build_scope
    from app.services.result_shape_guard import _physical_projection_refs
    def fact_filters(tree):
        root=build_scope(tree)
        result=set()
        if root is None:return result
        for scope in root.traverse():
            where=scope.expression.args.get('where')
            if not where:continue
            def parts(node):
                if isinstance(node,(exp.Where,exp.Paren)):return parts(node.this)
                if isinstance(node,exp.And):return parts(node.this)+parts(node.expression)
                return [node]
            for predicate in parts(where):
                if not any(l.is_string for l in predicate.find_all(exp.Literal)) and not predicate.find(exp.Literal):continue
                refs=set().union(*(_physical_projection_refs(scope,c) for c in predicate.find_all(exp.Column)))
                if not refs or any(c in {'tanggal','tgl','batal','retur'} or c.startswith('tgl') for _t,c in refs):continue
                if any(c=='nama_tasklist' for _t,c in refs):continue  # Full package logic is checked below.
                normalized=predicate.copy()
                for column in list(normalized.find_all(exp.Column)):
                    physical=_physical_projection_refs(scope,column)
                    if len(physical)==1:
                        table,name=next(iter(physical));column.replace(exp.column(name,table=table))
                def key(node):
                    if isinstance(node,exp.Paren):return key(node.this)
                    if isinstance(node,(exp.And,exp.Or)):
                        children=[]
                        def flatten(n):
                            if isinstance(n,exp.Paren):flatten(n.this)
                            elif isinstance(n,type(node)):flatten(n.this);flatten(n.expression)
                            else:children.append(key(n))
                        flatten(node);return type(node).__name__+'('+','.join(sorted(children))+')'
                    if isinstance(node,exp.EQ):return 'EQ('+','.join(sorted([key(node.this),key(node.expression)]))+')'
                    return node.sql(dialect=current_dialect(),normalize=True)
                result.add(key(normalized))
        return result
    if not fact_filters(previous)<=fact_filters(current):
        return 'Diagnosis harus mempertahankan filter fakta sebelumnya; jangan memperluas cakupan ketika memeriksa hasil.'
    # A predicate in SELECT or under OR TRUE does not constrain source rows.
    # Preserve the complete classification clause, including NOT and OR groups.
    def conjuncts(node):
        if isinstance(node, exp.Paren):
            return conjuncts(node.this)
        if isinstance(node, exp.And):
            return conjuncts(node.this) + conjuncts(node.expression)
        return [node]

    def predicate_key(node):
        if isinstance(node, exp.Paren):
            return predicate_key(node.this)
        if isinstance(node, (exp.And, exp.Or)):
            parts = []

            def flatten(item):
                if isinstance(item, exp.Paren):
                    flatten(item.this)
                elif isinstance(item, type(node)):
                    flatten(item.this)
                    flatten(item.expression)
                else:
                    parts.append(predicate_key(item))

            flatten(node)
            return type(node).__name__ + "(" + ",".join(sorted(parts)) + ")"
        return node.sql(dialect=current_dialect()).casefold()

    def classification_clauses(tree):
        from sqlglot.optimizer.scope import build_scope, Scope
        reachable = set()

        def visit(scope):
            if scope is None or id(scope.expression) in reachable:
                return
            reachable.add(id(scope.expression))
            for _node, source_scope in scope.selected_sources.values():
                if isinstance(source_scope, Scope):
                    visit(source_scope)
            for subquery in scope.subquery_scopes:
                # EXISTS/IN filtering counts; an unrelated SELECT projection does not.
                where = subquery.expression.find_ancestor(exp.Where)
                is_row_where = (where is not None and isinstance(where.parent,exp.Select)
                                and where.parent.args.get('where') is where)
                always_one_row = (isinstance(subquery.expression.parent,exp.Exists)
                    and subquery.expression.find(exp.AggFunc)
                    and not subquery.expression.args.get('group')
                    and not subquery.expression.args.get('having'))
                if is_row_where and not always_one_row:
                    visit(subquery)
            for branch in scope.set_operation_scopes:
                visit(branch)

        visit(build_scope(tree))
        clauses = set()
        for where in tree.find_all(exp.Where):
            select = where.find_ancestor(exp.Select)
            # Only filters attached to the actual detail relation count.
            # SQLGlot also represents COUNT FILTER(WHERE ...) using exp.Where.
            # That WHERE only scopes one aggregate, not all source rows/counts.
            if (not select or select.args.get("where") is not where
                    or id(select) not in reachable or not any(t.name.lower() == "srvt_wodetail"
                    and t.find_ancestor(exp.Select) is select
                    for t in select.find_all(exp.Table))):
                continue
            for clause in conjuncts(where.this):
                if not any(c.name.lower() == "nama_tasklist"
                           for c in clause.find_all(exp.Column)):
                    continue
                normalized = clause.copy()
                for column in normalized.find_all(exp.Column):
                    column.set("table", None)
                clauses.add(predicate_key(normalized))
        return clauses

    patterns = classification_clauses(previous)
    if patterns:
        actual = classification_clauses(current)
        if not patterns.issubset(actual):
            return "Diagnosis harus mempertahankan filter klasifikasi tasklist servis dari tab sebelumnya."
    return None


def build_previous_result_tools(context, question, records, attempts, executions, sql_tool, *, answer_checks_enabled=True):
    from vanna.core.tool import Tool, ToolResult
    from vanna.capabilities.sql_runner import RunSqlToolArgs
    tab_labels={t['id']:t['title'] for t in context['tabs']}
    tab_ref=Literal[tuple(tab_labels)]
    explain_schema=create_model('ScopedExplainPreviousResultArgs',__base__=ExplainPreviousResultArgs,
        tab_ids=(list[tab_ref],Field(min_length=1,description='ID tab bukti yang digunakan, pilih dari '+str(tab_labels))),
        explanation=(str,Field(min_length=1,max_length=2400,description='Penjelasan bahasa pengguna berdasarkan tab yang dipilih. Sertakan semua tab yang angkanya disebut.')))
    diagnose_schema=create_model('ScopedDiagnosePreviousResultArgs',__base__=DiagnosePreviousResultArgs,
        tab_id=(tab_ref,Field(description='Tab yang diselidiki, pilih dari '+str(tab_labels))))

    class ExplainTool(Tool[ExplainPreviousResultArgs]):
        @property
        def name(self):
            return "explain_previous_result"

        @property
        def description(self):
            from app.services.summary_evidence import OBSERVATION_MEANING
            return (
                "Jawab pertanyaan yang meminta penjelasan hasil sebelumnya, misalnya 'kok bisa 0 rupiah?' atau 'datanya asli?' (asal data: tabel sumber tenant pada tab itu). "
                "Tulis explanation dalam bahasa pengguna berdasarkan bukti tab_ids saja. "
                "Gunakan judul tab dan istilah kunjungan/faktur/omzet, tanpa nama field internal "
                "Penjelasan pemeriksaan supporting_results dikirim terpisah melalui supporting_answers "
                "berisi result_id dan answer. explanation memakai angka hasil utama saja. "
                "seperti fact_status, zero_count_columns atau id sub_servis. "
                "Hasil tanpa baris berarti tidak ada hasil pada cakupan query itu, bukan nilai transaksi Rp0. "
                "Jika zero_count_columns tersedia, jumlah kunjungan/faktur yang dihitung nol. "
                "fact_status no_counted_records sudah cukup untuk menjelaskan jumlah kosong pada filter, "
                "tanpa query diagnosis tambahan dan tanpa mengarang sebab bisnis. "
                "Baris bulan dengan COUNT nol dapat berasal dari kalender LEFT JOIN, bukan transaksi nol. "
                "SQL dapat mengisi NULL atau bulan tanpa data menjadi angka nol; jangan mengatakan "
                "SUM atas data kosong menghasilkan nol tanpa pengisian SQL. "
                "Jangan menyebut keadaan COUNT nol sebagai 'nilai transaksi nol'. "
                "SUM nol tanpa jumlah transaksi belum menjelaskan penyebab. Nilai NULL berarti tidak tersedia. "
                "derived_totals menyediakan jumlah terukur per periode dari kelompok aditif yang dikembalikan. "
                "policy_examples adalah contoh logis aturan yang dipilih pengguna, bukan transaksi nyata. "
                "Periksa kedua nilai pada contoh: header NULL vs rincian0 berbeda bila NULL dianggap berbeda, "
                "meskipun selisih aritmetik tetap NULL. Header NULL vs rincian NULL tidak berbeda pada pilihan itu. "
                "Jangan menggabungkan kasus nol dan NULL sebagai satu kesimpulan. Contoh ini tidak membuktikan "
                "kelengkapan sumber atau bahwa SQL benar; jelaskan batas bukti hasil. "
                "Gunakan bukti itu saat menjelaskan total; coverage returned_groups tidak membuktikan kelompok yang tidak tampil. "
                "Jangan mengarang sebab bisnis. Jika bukti kurang, gunakan diagnose_previous_result. "
                "Permintaan data baru tetap memakai run_sql. " + OBSERVATION_MEANING
            )

        def get_args_schema(self):
            return explain_schema

        async def execute(self, context_unused, args):
            active_context=context
            diagnosed=can_explain_verified_diagnosis(attempts,executions)
            if diagnosed:
                result=executions[-1]
                if answer_checks_enabled:
                    matching=[t for t in context['tabs'] if diagnostic_scope_error(result['sql'],t) is None]
                else:
                    referenced=next((a.get('diagnostic_tab_id') for a in reversed(attempts)
                        if a.get('ok') and a.get('tool')=='diagnose_previous_result'),None)
                    matching=[t for t in context['tabs'] if t['id']==referenced]
                if len(matching)!=1:
                    return ToolResult(success=False,error='Rujukan hasil diagnosis belum unik. Pilih tab yang sesuai.',result_for_llm='Rujukan hasil diagnosis belum unik.')
                target=matching[0]
                diagnostic_context=previous_result_context({'source':'vanna','query_id':context.get('query_id'),'query_context':context.get('question'),
                    'tabs':[{'id':target['id'],'title':target['title'],'query_context':target['scope'],'sql':result['sql'],
                             'columns':result['kolom'],'rows':[[r.get(c) for c in result['kolom']] for r in result['baris']],
                             'row_count':result['n_baris'],'truncated':result['n_baris']>=MAX_LIMIT}]})
                from copy import deepcopy
                active_context=deepcopy(context)
                active_target=next(t for t in active_context['tabs'] if t['id']==target['id'])
                active_target.setdefault('additional_evidence',[]).append(diagnostic_context['tabs'][0])
            error = ("SQL sudah dicoba; jawab dari hasil diagnosis, jangan menyamarkan kegagalan."
                     if not (can_explain_previous(attempts, executions) or diagnosed) else
                     "Pesan meminta data baru, gunakan run_sql."
                     if answer_checks_enabled and not asks_to_explain_result(question, context) else explanation_error(active_context, args,answer_checks_enabled=answer_checks_enabled))
            if error:
                return ToolResult(success=False, result_for_llm=error, error=error,
                                  metadata={'error_code':'invalid_result_explanation'})
            selected = [t for t in active_context["tabs"] if t["id"] in args.tab_ids]
            disclosures = []
            if active_context.get('is_partial'):
                disclosures.append('Hasil sebelumnya hanya parsial: sebagian laporan belum tersedia. Bukti ini tidak menjawab seluruh perbandingan.')
            for tab in selected:
                if tab.get('fact_status')=='dimension_data_unavailable':
                    disclosures.append(f"{tab['title']}: rincian dimensi tidak tersedia atau belum terpetakan. Kelompok yang disembunyikan tidak membuktikan bahwa transaksi kosong atau bernilai Rp0.")
                elif tab["row_count"] == 0:
                    disclosures.append(f"{tab['title']}: query sebelumnya tidak mengembalikan baris pada cakupan tersebut. Ini tidak membuktikan adanya transaksi dengan nilai Rp0.")
                elif tab.get("fact_status")=='no_counted_records':
                    disclosures.append(f"{tab['title']}: jumlah yang dihitung bernilai nol pada cakupan query sebelumnya. Nol pada agregat tidak berarti ada transaksi bernilai Rp0.")
                elif tab["rows"] and all(all(v is None for v in r) for r in tab["rows"]):
                    disclosures.append(f"{tab['title']}: nilai hasil tidak tersedia (NULL), bukan nol.")
            from app.services.supporting_evidence import append_supporting_answers
            message = append_supporting_answers(args.explanation,[item.model_dump() for item in args.supporting_answers])
            message += ("\n\n" + "\n".join(disclosures) if disclosures else "")
            records.append({"kind": "result_explanation", "message": message,
                            'explanation':args.explanation,
                            'supporting_answers':[item.model_dump() for item in args.supporting_answers],
                            "tab_ids": args.tab_ids,"result_context":active_context,
                            "evidence_origin":"verified_diagnosis" if diagnosed else "prior_result"})
            return ToolResult(success=True, result_for_llm=message,
                              metadata={"intent": "result_explanation"})

    class DiagnoseTool(Tool[DiagnosePreviousResultArgs]):
        @property
        def name(self):
            return "diagnose_previous_result"

        @property
        def description(self):
            return (
                "Jika penjelasan hasil sebelumnya memerlukan bukti tambahan, pilih tab_id dan jalankan "
                "SQL diagnosis baca-saja dalam domain dan periode tab itu. Pertahankan filter tasklist servis "
                "dari SQL sebelumnya. Periksa jumlah transaksi/jumlah nilai NULL bersama SUM untuk "
                "membedakan data kosong dan nilai nol. Gunakan verifier dan eksekutor run_sql yang sama."
                " Setelah hasil diagnosis tersedia, gunakan explain_previous_result berdasarkan hasil "
                "diagnosis terverifikasi untuk menyelesaikan penjelasan, bukan mengakhiri jawaban dengan tabel."
            )

        def get_args_schema(self):
            return diagnose_schema

        async def execute(self, tool_context, args):
            if answer_checks_enabled and has_known_zero_reference(question,context):
                reason='Bukti jumlah nol/hasil kosong sudah tersedia. Jawab penjelasan memakai explain_previous_result dengan cakupan tab itu dan batas bukti, bukan mengembalikan tabel hitungan ulang.'
                return ToolResult(success=False,error=reason,result_for_llm=reason,
                                  metadata={'error_code':'redundant_result_diagnosis'})
            return await sql_tool.execute(tool_context, RunSqlToolArgs(sql=args.sql))

    return ExplainTool(), DiagnoseTool()
