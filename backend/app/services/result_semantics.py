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
    for child in node.downstream:
        if child.name.casefold() in refs or child.name.casefold().split('.')[-1] in refs:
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


def result_column_metadata(sql: str, columns: list[str]) -> dict:
    """Optional public labels/types, without exposing SQL or physical identifiers."""
    result={}
    try:tree=sqlglot.parse_one(sql,read='postgres')
    except Exception:return result
    for col in columns:
        try:
            nodes=list(_value_lineage(lineage(col,tree,dialect='postgres')))
            expressions=[n.expression for n in nodes if not isinstance(n.expression,exp.Table)]
            local=[item for e in expressions for item in e.walk(prune=lambda x:isinstance(x,(exp.Select,exp.Subquery,exp.CTE)))]
            aggregates={type(e).__name__.lower() for e in local if isinstance(e,exp.AggFunc)}
            nonadditive=bool(aggregates & {'avg','min','max'} or any(isinstance(e,(exp.Div,exp.Distinct,exp.Window)) for e in local))
            aggregation='avg' if 'avg' in aggregates else 'count_distinct' if 'count' in aggregates and any(isinstance(e,exp.Distinct) for e in local) else 'count' if 'count' in aggregates else 'sum' if 'sum' in aggregates else 'scalar'
            # Only an established aggregate may be combined. DISTINCT and
            # ratios need separate evidence, never an inferred additive flag.
            additive=aggregation in {'sum','count'} and not nonadditive
            semantics={'aggregation':aggregation,'additive':additive}
            fields={n.name.split('.')[-1].lower() for n in nodes if isinstance(n.expression,exp.Table)}
            periods={str(e.this).casefold() for e in local if isinstance(e,exp.Extract)}
            periods|={str(e.args.get('unit')).strip("'\"").casefold() for e in local if isinstance(e,(exp.DateTrunc,exp.TimestampTrunc))}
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
                result[col]={'kind':'money','label':label_with_year(label),'money_priority':priority,**semantics}
        except Exception:
            continue  # Unknown lineage keeps the old presentation, not a made-up type.
    return result


def money_rank(column: str, metadata: dict | None, fallback) -> int:
    info=(metadata or {}).get(column) or (metadata or {}).get(str(column).lower())
    if info:
        return info.get('money_priority',0) if info.get('kind')=='money' else -1
    return fallback(column)
