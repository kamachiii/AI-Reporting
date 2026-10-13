"""Display types derived from verified SQL lineage, never from result numbers."""
import sqlglot
from sqlglot import exp
from sqlglot.lineage import lineage
import re

MONEY_FIELDS={
    # The stored value is not evidence of an approved tax/fee reconciliation.
    'hpunit':('Nilai Pembelian Tercatat',100),
    'hpdpp':('DPP Pembelian',30),'hpppn':('PPN Pembelian',20),
    'hjakhir':('Omzet Penjualan',100),'grandtotal':('Omzet Faktur',100),
    'total_jasa':('Pendapatan Jasa',30),'jasa':('Nilai Jasa WO',30),
    'part':('Nilai Part WO',30),'bahan':('Nilai Bahan WO',30),
    'subtotal':('Nilai Detail Faktur',30),
}


def _value_nodes(expression):
    """Ordering and CASE conditions cannot become output measures."""
    yield expression
    if isinstance(expression,(exp.Select,exp.Subquery,exp.CTE)):
        return
    if isinstance(expression,exp.Window):
        yield from _value_nodes(expression.this)
    elif isinstance(expression,exp.Case):
        branches=[b.args.get('true') for b in expression.args.get('ifs') or []]+[expression.args.get('default')]
        for branch in branches:
            if branch is not None:yield from _value_nodes(branch)
    else:
        for child in expression.iter_expressions():yield from _value_nodes(child)


def _value_lineage(node):
    """Trace values, excluding CASE predicates and window ordering dependencies."""
    yield node
    def columns(expression):
        if isinstance(expression,(exp.Alias,exp.Cast,exp.Paren)):return columns(expression.this)
        if isinstance(expression,exp.Case):
            branches=[b.args.get('true') for b in expression.args.get('ifs') or []]+[expression.args.get('default')]
            return [c for branch in branches if branch is not None for c in columns(branch)]
        if isinstance(expression,exp.Window):return columns(expression.this)
        return list(expression.find_all(exp.Column))
    refs={f'{c.table}.{c.name}'.casefold().lstrip('.') for c in columns(node.expression)}
    positional_branches=len(node.downstream)>1 and all(child.name.isdecimal() for child in node.downstream)
    for child in node.downstream:
        if positional_branches or child.name.casefold() in refs or child.name.casefold().split('.')[-1] in refs:
            yield from _value_lineage(child)


def _measure_component(node):
    """Resolve this detail measure's discriminator, never another measure's."""
    source=node.source
    aliases={t.alias_or_name.casefold() for t in source.find_all(exp.Table)
             if t.name.casefold()=='srvt_fakturdetail'}
    def kinds(predicate):
        if predicate is None:return None
        if isinstance(predicate,(exp.Where,exp.Paren)):return kinds(predicate.this)
        if isinstance(predicate,exp.And):
            left,right=kinds(predicate.this),kinds(predicate.expression)
            return right if left is None else left if right is None else left&right
        if isinstance(predicate,exp.Or):
            left,right=kinds(predicate.this),kinds(predicate.expression)
            return None if left is None or right is None else left|right
        if (isinstance(predicate,exp.EQ) and isinstance(predicate.this,exp.Column)
                and predicate.this.name.casefold()=='jenis'
                and predicate.this.table.casefold() in aliases
                and isinstance(predicate.expression,exp.Literal)):
            return {str(predicate.expression.this)}
        return None
    conditional=set()
    for case in node.expression.find_all(exp.Case):
        for branch in case.args.get('ifs') or []:
            if branch.args.get('true') and any(c.name.casefold()=='subtotal'
                    for c in branch.args['true'].find_all(exp.Column)):
                conditional|=kinds(branch.this) or set()
    return conditional or kinds(source.args.get('where')) or set()


def requested_metric_focus(spec=None,question=''):
    """Requested measure family; generic reports retain multiple families."""
    spec=spec or {};ranking=spec.get('ranking') or {}
    if ranking.get('basis') in {'quantity','money'}:return ranking['basis']
    text=spec.get('resolved_question') or question
    money=bool(re.search(r'\b(?:nilai|nominal|omzet|pendapatan|dpp|ppn|biaya|harga|rupiah)\b',text,re.I))
    quantity=bool(re.search(r'\b(?:volume|kunjungan|unit\s+entry|jumlah\s+(?:unit|faktur|transaksi|pekerjaan|kunjungan))\b',text,re.I))
    return 'money' if money and not quantity else 'quantity' if quantity and not money else None


def _requested_primary(metadata,field_sources,spec,question):
    from app.services.vanna_context import presentation_aggregation
    from app.services.request_semantics import domain_specs
    focus=requested_metric_focus(spec,question) or 'money'
    candidates=[name for name,info in metadata.items() if info.get('kind')==focus]
    aggregation=(spec or {}).get('presentation_aggregation') or presentation_aggregation(
        (spec or {}).get('resolved_question') or question)
    if aggregation=='avg':
        candidates=[name for name in candidates if metadata[name].get('aggregation')=='avg']
    field='quantity_source' if focus=='quantity' else 'amount_source'
    domains=(spec or {}).get('domains') or {}
    # Legacy history stores domain names as a list, without source metadata.
    domain_details=domains.values() if isinstance(domains,dict) else []
    wanted={d.get(field) for d in domain_details if isinstance(d,dict) and d.get(field)}
    if not wanted:
        parsed=domain_specs((spec or {}).get('resolved_question') or question)
        wanted={d.get(field) for key,d in parsed.items() if d.get(field) and (not domains or key in domains)}
    matching=[name for name in candidates if field_sources.get(name,set()) & wanted]
    if aggregation=='sum':
        summed=[name for name in matching if metadata[name].get('aggregation')=='sum']
        if summed:matching=summed
    if len(matching)==1:return matching[0]
    if not matching and len(candidates)==1:
        candidate=candidates[0]
        # A COUNT(*) may have no physical column lineage. Conflicting known
        # columns never become the requested metric simply by being first.
        if not wanted or not field_sources.get(candidate):return candidate
    return None


def result_column_metadata(sql: str, columns: list[str], *, request_spec=None,question='') -> dict:
    """Optional public labels/types, without exposing SQL or physical identifiers."""
    result={};field_sources={}
    try:tree=sqlglot.parse_one(sql,read='postgres')
    except Exception:return result
    for col in columns:
        try:
            nodes=list(_value_lineage(lineage(col,tree,dialect='postgres')))
            field_sources[col]={n.expression.name.casefold()+'.'+n.name.split('.')[-1].strip('"').casefold()
                                for n in nodes if isinstance(n.expression,exp.Table)}
            expressions=[n.expression for n in nodes if not isinstance(n.expression,exp.Table)]
            local=[item for e in expressions for item in _value_nodes(e)]
            aggregates={type(e).__name__.lower() for e in local if isinstance(e,exp.AggFunc)}
            rank_value=any(type(e).__name__ in {'RowNumber','Rank','DenseRank'}
                or isinstance(e,exp.Anonymous) and e.name.upper() in {'RANK','DENSE_RANK'} for e in local)
            if rank_value and not aggregates - {'rownumber','rank','denserank','min','max'}:
                result[col]={'kind':'annotation','label':'Peringkat','aggregation':'rank','additive':False}
                continue
            nonadditive=bool(aggregates & {'avg','min','max'} or any(isinstance(e,(exp.Div,exp.Distinct,exp.Window)) for e in local))
            aggregation='avg' if 'avg' in aggregates else 'count_distinct' if 'count' in aggregates and any(isinstance(e,exp.Distinct) for e in local) else 'count' if 'count' in aggregates else 'sum' if 'sum' in aggregates else 'scalar'
            # Only an established aggregate may be combined. DISTINCT and
            # ratios need separate evidence, never an inferred additive flag.
            additive=aggregation in {'sum','count'} and not nonadditive
            semantics={'aggregation':aggregation,'additive':additive}
            fields={n.name.split('.')[-1].lower() for n in nodes if isinstance(n.expression,exp.Table)}
            periods={str(e.this).casefold() for e in local if isinstance(e,exp.Extract)}
            periods|={str(e.args.get('unit')).strip("'\"").casefold() for e in local if isinstance(e,(exp.DateTrunc,exp.TimestampTrunc))}
            aggregate_nodes=[e for e in local if isinstance(e,exp.AggFunc)]
            def calendar_target(node):
                target=node.this
                return isinstance(node,(exp.Count,exp.Min,exp.Max)) and target is not None and bool(
                    target.find(exp.Extract,exp.DateTrunc,exp.TimestampTrunc))
            if len(periods)==1 and aggregate_nodes and all(calendar_target(e) for e in aggregate_nodes):
                statistic='min' if aggregates=={'min'} else 'max' if aggregates=={'max'} else 'count_distinct' if aggregation=='count_distinct' else 'calendar_statistic'
                record_period=bool(fields & {'tanggal','tgl','tglinvoice'}) and any(
                    isinstance(n.expression,exp.Table) and n.expression.name.casefold() in
                    {'untt_penjualan','untt_pembelian','srvt_wo','srvt_faktur'} for n in nodes)
                result[col]={'kind':'annotation','label':str(col).replace('_',' ').capitalize(),
                    'aggregation':aggregation,'additive':False,'temporal_statistic':statistic,
                    'statistic_unit':next(iter(periods)),'record_period':record_period}
                continue
            if not aggregates and not any(isinstance(e,exp.Case) for e in local) and len(periods)==1 and periods <= {'year','month','day','week','quarter'}:
                unit=next(iter(periods));result[col]={'kind':'dimension','period_unit':unit,'label':{'year':'Tahun','month':'Bulan','day':'Tanggal','week':'Minggu','quarter':'Kuartal'}[unit]}
                continue
            if not fields and not aggregates and not periods:
                result[col]={'kind':'annotation','label':str(col).replace('_',' ').capitalize()}
                continue
            body=nodes[0].expression
            while isinstance(body,(exp.Alias,exp.Cast,exp.Paren)):body=body.this
            if not aggregates and (str(col).casefold() in {'model','nama','nama_model','customer','customer_name','kode'}
                    or fields & {'nama','nama_model'} and not fields & set(MONEY_FIELDS)):
                result[col]={'kind':'dimension','label':str(col).replace('_',' ').capitalize(),
                             'dimension_role':'entity_name' if fields & {'nama','nama_model'} else 'entity_key'}
                continue  # A rank predicate does not turn a textual CASE result into a count.
            years={str(p.expression.this) for e in expressions for p in e.find_all(exp.EQ)
                   if isinstance(p.this,exp.Extract) and str(p.this.this).upper()=='YEAR'
                   and isinstance(p.expression,exp.Literal) and re.fullmatch(r'20\d{2}',str(p.expression.this))}
            year=next(iter(years)) if len(years)==1 else None
            def label_with_year(label):
                return label+(f' {year}' if year and year not in label else '')
            if any(isinstance(e,exp.Div) for e in local):
                result[col]={'kind':'quantity','label':str(col).replace('_',' ').capitalize(),'aggregation':'ratio','additive':False}
                continue
            indicators=[c for e in expressions for c in e.find_all(exp.Case)]
            indicator_count=bool(indicators) and any(e.find(exp.Sum) for e in expressions) and all(
                all(isinstance(b.args.get('true'),exp.Literal) and str(b.args['true'].this)=='1'
                    for b in c.args.get('ifs') or [])
                and (c.args.get('default') is None or isinstance(c.args.get('default'),exp.Null)
                     or isinstance(c.args.get('default'),exp.Literal) and str(c.args['default'].this)=='0')
                for c in indicators)
            if indicator_count or any(isinstance(e,exp.Count) or e.find(exp.Count) for e in expressions):
                result[col]={'kind':'quantity','label':label_with_year(str(col).replace('_',' ').capitalize()),**semantics}
                continue
            money=fields & set(MONEY_FIELDS)
            if len(money)==1:
                label,priority=MONEY_FIELDS[next(iter(money))]
                if money=={'subtotal'} and any(isinstance(n.expression,exp.Table)
                        and n.expression.name.casefold()=='srvt_fakturdetail' for n in nodes):
                    components=set().union(*(_measure_component(n) for n in nodes
                                             if not isinstance(n.expression,exp.Table)))
                    if len(components)==1:
                        label={'1':'Nilai Part Faktur','2':'Nilai OPL Faktur','3':'Pendapatan Jasa','4':'Nilai Bahan Faktur'}.get(next(iter(components)),label)
                if aggregation=='avg':label='Rata-rata '+label
                result[col]={'kind':'money','label':label_with_year(label),'money_priority':priority,**semantics}
        except Exception:
            continue  # Unknown lineage keeps the old presentation, not a made-up type.
    if request_spec is not None or question:
        primary=_requested_primary(result,field_sources,request_spec or {},question)
        if primary:result[primary]['primary']=True
    return result


def money_rank(column: str, metadata: dict | None, fallback) -> int:
    info=(metadata or {}).get(column) or (metadata or {}).get(str(column).lower())
    if info:
        return (info.get('money_priority',0)+(1000 if info.get('primary') else 0)) if info.get('kind')=='money' else -1
    return fallback(column)
