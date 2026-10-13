"""Shared evidence for the Agent's result context and numeric summary check."""
import json
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import date, timedelta

from app.services.presenter import kumpulkan_angka_diizinkan
from app.services.result_semantics import result_column_metadata

OBSERVATION_MEANING = (
    'Hasil tanpa baris setelah filter perbedaan/HAVING belum membuktikan populasi sumber '
    'ada atau kosong. Pada rekonsiliasi, tidak ditemukan perbedaan belum membuktikan '
    'semua induk mempunyai rincian atau semua header terisi. Induk bernilai nol '
    'tanpa rincian dapat cocok bila rincian yang tidak ada dianggap nol. '
    'Induk NULL tanpa rincian juga dapat cocok bila rincian tidak ada tetap '
    'NULL dan pembandingan memakai IS DISTINCT FROM: NULL dan NULL tidak '
    'berbeda. Jangan menyatakan setiap induk tanpa rincian pasti muncul '
    'pada daftar perbedaan; perlakuan kedua nilai menentukan kecocokannya. '
    'Jangan menyebut tidak ada rincian hilang atau seluruh sumber lengkap tanpa '
    'pemeriksaan kelengkapan tersendiri. population_presence_proven=false berarti '
    'belum ada bukti populasi hadir, bukan bukti populasi kosong. '
    'Jumlah kelompok dan period_membership menunjukkan kelompok yang tampil '
    'pada hasil query, bukan seluruh transaksi sumber. Kelompok yang hanya '
    'muncul pada satu periode hanya terbukti tampil pada hasil periode tersebut. '
    'Kelompok yang tidak tampil dapat berada di luar ranking, batas baris, '
    'HAVING atau filter hasil lainnya meskipun mempunyai transaksi. '
    'Gunakan "masuk/tidak masuk daftar hasil" untuk perbandingan keanggotaan. '
    'Jangan mengubah ketiadaan pada daftar menjadi tidak ada penjualan/transaksi '
    'pada periode pembanding. Klaim transaksi tidak ada memerlukan bukti '
    'COUNT nol atau diagnosis sumber yang menjaga periode dan filter relevan. '
    'AVG yang sama antar kelompok tidak membuktikan setiap transaksi bernilai '
    'sama atau besarnya jumlah transaksi; variasi transaksi membutuhkan bukti '
    'seperti MIN/MAX atau distribusi sumber, bukan rata-rata saja. '
    'Keanggotaan daftar tidak membuktikan model '
    'berhenti diproduksi/dijual, pelanggan tidak aktif, mekanik berhenti bekerja '
    'atau stok habis. Kelompok yang baru tercatat tidak membuktikan peluncuran '
    'produk baru. Status tersebut memerlukan bukti status langsung; jangan '
    'menyimpulkannya dari keanggotaan hasil. Kardinalitas dimensi menghitung label kelompok '
    'hasil, termasuk placeholder tanpa pemetaan, bukan jumlah entitas master '
    'valid. Pertahankan nama persis dari data. Batas tahun SQL menunjukkan '
    'periode yang diminta, bukan kelengkapan pengisian data. Bulan tanpa '
    'transaksi tidak membuktikan data tahun belum lengkap. Jangan menyatakan '
    'tahun belum lengkap tanpa bukti cakupan sumber yang terpisah.')


def comparison_policy_examples(choices):
    """Hypothetical truth examples of chosen rules, never source observations."""
    if (not isinstance(choices,dict) or choices.get('missing_detail') not in {'zero','unavailable'}
            or choices.get('null_header') not in {'preserve','zero'}
            or choices.get('null_comparison') not in {'distinct','exclude'}):return None
    cases=[]
    for header,has_detail,detail in [(0,False,None),(None,False,None),(None,True,0),(None,True,None),(0,True,None)]:
        left=0 if header is None and choices['null_header']=='zero' else header
        right=0 if not has_detail and choices['missing_detail']=='zero' else detail
        selected=(left!=right if choices['null_comparison']=='distinct' else
                  left is not None and right is not None and left!=right)
        cases.append({'header':header,'detail_rows_present':has_detail,'compared_header':left,
            'compared_detail':right,'selected':selected,
            'difference':left-right if left is not None and right is not None else None})
    return {'hypothetical':True,'source_population_claim':False,'sql_correctness_proven':False,
            'meaning':'Contoh logis aturan yang dipilih pengguna, bukan baris atau jumlah transaksi nyata. Cocok/tidak cocok bergantung kedua nilai. Ini tidak membuktikan SQL menerapkan aturan tersebut atau sumber lengkap.',
            'cases':cases}


def _sql_period_years(sql):
    """Literal calendar restrictions on reachable sources, excluding OR claims."""
    import sqlglot
    from sqlglot import exp
    from sqlglot.optimizer.scope import build_scope, Scope
    years = set()
    try:
        root = build_scope(sqlglot.parse_one(sql, read='postgres'))
        seen = set()

        def unwrap(node):
            while isinstance(node, (exp.Cast, exp.Paren)):
                node = node.this
            return node

        def clauses(node):
            node = unwrap(node)
            if isinstance(node, exp.And):
                return clauses(node.this) + clauses(node.expression)
            return [] if isinstance(node, (exp.Or, exp.Not)) else [node]

        def visit(scope):
            if scope is None or id(scope) in seen: return
            seen.add(id(scope))
            where = scope.expression.args.get('where')
            bounds = {}
            for predicate in clauses(where.this) if where else []:
                left = unwrap(predicate.this)
                if isinstance(left, exp.Extract) and str(left.this).upper() == 'YEAR':
                    values = predicate.expressions if isinstance(predicate, exp.In) else [predicate.expression] if isinstance(predicate, exp.EQ) else []
                    years.update(int(v.this) for v in values if isinstance(v, exp.Literal) and re.fullmatch(r'20\d{2}', str(v.this)))
                if not isinstance(left, exp.Column) or not isinstance(predicate, (exp.GTE, exp.GT, exp.LTE, exp.LT, exp.EQ)): continue
                value = unwrap(predicate.expression)
                if not isinstance(value, exp.Literal) or not value.is_string: continue
                try: day = date.fromisoformat(str(value.this))
                except ValueError: continue
                key = left.sql(dialect='postgres')
                if isinstance(predicate, exp.EQ): years.add(day.year)
                elif isinstance(predicate, (exp.GTE, exp.GT)):
                    day += timedelta(days=1) if isinstance(predicate, exp.GT) else timedelta()
                    bounds.setdefault(key, {})['lower'] = max(bounds.get(key, {}).get('lower', day), day)
                else:
                    day -= timedelta(days=1) if isinstance(predicate, exp.LT) else timedelta()
                    bounds.setdefault(key, {})['upper'] = min(bounds.get(key, {}).get('upper', day), day)
            for bound in bounds.values():
                if 'lower' in bound and 'upper' in bound and bound['lower'] <= bound['upper']:
                    years.update(range(bound['lower'].year, bound['upper'].year + 1))
            for _, source in scope.selected_sources.values():
                if isinstance(source, Scope): visit(source)
            for source in scope.union_scopes: visit(source)
        visit(root)
    except Exception:
        pass  # Unknown period evidence cannot become an allowed claim.
    return sorted(years)


def _period_membership(sql, columns, rows, metadata):
    """Count returned dimension values with positive transaction counts per year."""
    import sqlglot
    from sqlglot import exp
    from app.services.result_shape_guard import _conditional_measure_years
    try:
        tree = sqlglot.parse_one(sql, read='postgres')
        if not isinstance(tree, exp.Select) or len(tree.expressions) != len(columns): return {}
        dimensions = [i for i,c in enumerate(columns) if metadata.get(c,{}).get('kind') == 'dimension'
                      and not metadata.get(c,{}).get('period_unit')]
        year_index = next((i for i,c in enumerate(columns) if metadata.get(c,{}).get('period_unit') == 'year'), None)
        measures = [(i, _conditional_measure_years(tree, tree, tree.expressions[i]))
                    for i,c in enumerate(columns) if metadata.get(c,{}).get('kind')=='quantity'
                    and metadata.get(c,{}).get('aggregation') in {'count','count_distinct'}]
        # MAX(CASE YEAR(date)=year THEN 1 ELSE 0 END) proves presence,
        # irrespective of its alias. Other MAX values are not presence flags.
        def unwrap(node):
            while isinstance(node,(exp.Alias,exp.Cast,exp.Paren)):node=node.this
            return node
        for i,projection in enumerate(tree.expressions):
            body=unwrap(projection)
            if isinstance(body,exp.EQ):
                left,right=unwrap(body.this),unwrap(body.expression)
                if isinstance(left,exp.Literal):left,right=right,left
                if not isinstance(right,exp.Literal) or right.this!='1':continue
                body=left
            if not isinstance(body,exp.Max):continue
            case=unwrap(body.this)
            if not isinstance(case,exp.Case):continue
            branches=case.args.get('ifs') or []
            fallback=case.args.get('default')
            if len(branches)!=1 or not isinstance(fallback,exp.Literal) or fallback.this!='0':continue
            branch=branches[0];value=branch.args.get('true');predicate=unwrap(branch.this)
            if not isinstance(value,exp.Literal) or value.this!='1' or not isinstance(predicate,exp.EQ):continue
            calendar,literal=unwrap(predicate.this),unwrap(predicate.expression)
            if (isinstance(calendar,exp.Extract) and str(calendar.this).upper()=='YEAR'
                and isinstance(calendar.expression,exp.Column) and isinstance(literal,exp.Literal)
                and re.fullmatch(r'20\d{2}',str(literal.this))):
                measures.append((i,{str(literal.this)}))
        bounds = [i for i,c in enumerate(columns) if metadata.get(c,{}).get('statistic_unit')=='year'
                  and metadata.get(c,{}).get('temporal_statistic') in {'min','max'} and metadata.get(c,{}).get('record_period')]
        constrained_years=set(map(str,_sql_period_years(sql)))
        result = {}
        for dimension in dimensions:
            groups = {}
            for row in rows:
                for i, years in measures:
                    if not isinstance(row[i], (int,float,Decimal)) or row[i] <= 0: continue
                    periods = [str(row[year_index])] if year_index is not None else years
                    if not periods and len(constrained_years)<=2:
                        periods={str(row[b]) for b in bounds if row[b] is not None} & constrained_years
                    for year in periods:
                        groups.setdefault(str(year), set()).add(str(row[dimension]))
            if len(groups) < 2: continue
            values = list(groups.values())
            result[columns[dimension]] = {
                'period_counts': {y:len(v) for y,v in sorted(groups.items())},
                'common_to_all_periods': len(set.intersection(*values)),
                'exclusive_to_period': {y:len(v - set.union(*(other for other in values if other is not v))) for y,v in sorted(groups.items())},
                'members_by_period':{y:sorted(v) for y,v in sorted(groups.items())},
                'common_members':sorted(set.intersection(*values)),
                'exclusive_members':{y:sorted(v-set.union(*(other for other in values if other is not v))) for y,v in sorted(groups.items())},
                'coverage': 'returned_groups_with_positive_count',
                'population_absence_proven': False}
        return result
    except Exception:
        return {}


def _grouped_totals(columns,rows,metadata,proven_groups,time_indexes):
    """Roll up complete disjoint groups at the returned calendar grain."""
    if not proven_groups:return []
    measures=[(i,c) for i,c in enumerate(columns) if metadata.get(c,{}).get('additive')
              and metadata.get(c,{}).get('kind') in {'quantity','money'}]
    groups={}
    for row in rows:
        key=tuple(str(row[i]) for i in time_indexes)
        group=groups.setdefault(key,{'period':{columns[i]:row[i] for i in time_indexes},'totals':{},'group_count':0,'coverage':'returned_groups'})
        group['group_count']+=1
        for i,c in measures:
            if isinstance(row[i],(int,float,Decimal)) and not isinstance(row[i],bool):
                group['totals'][c]=group['totals'].get(c,Decimal(0))+Decimal(str(row[i]))
    return [{**group,'totals':{c:float(value) for c,value in group['totals'].items()}} for group in groups.values()]


def _dimension_order_facts(dimension_totals,metadata):
    """Extrema of proven additive groups, scoped by period and metric with ties."""
    import math
    result={}
    for dimension,groups in dimension_totals.items():
        partitions={}
        for group in groups:
            period={key:value for key,value in group['period'].items() if key!=dimension}
            key=tuple(sorted((name,str(value)) for name,value in period.items()))
            partitions.setdefault(key,{'period':period,'groups':[]})['groups'].append(group)
        facts=[]
        for partition in partitions.values():
            measures=set().union(*(set(g['totals']) for g in partition['groups']))
            for metric in sorted(measures):
                values={}
                if any(metric not in g['totals'] or not math.isfinite(g['totals'][metric]) for g in partition['groups']):continue
                for group in partition['groups']:
                    value=group['totals'][metric]
                    values.setdefault(value,[]).append(str(group['period'][dimension]))
                ordered=sorted(values)
                def entries(keys):return [{'value':value,'groups':sorted(values[value])} for value in keys]
                facts.append({'period':partition['period'],'metric':metric,
                    'metric_kind':metadata.get(metric,{}).get('kind'),'coverage':'returned_groups',
                    'largest_values':entries(list(reversed(ordered))[:3]),
                    'smallest_values':entries(ordered[:3])})
        if facts:result[dimension]=facts
    return result


def _rank_positions(sql, columns, rows, metadata, complete):
    """Prove ordinal positions for a complete ranking prefix, not row order.

    Only a direct projection of one ranked CTE and its prefix predicate is
    supported. A post-ranking filter or missing prefix does not prove an
    unprojected ordinal. SQL collation is never guessed for tied ordering.
    """
    if not complete or not rows:return []
    import sqlglot
    from sqlglot import exp
    try:
        tree=sqlglot.parse_one(sql,read='postgres')
        if not isinstance(tree,exp.Select) or len(tree.expressions)!=len(columns):return []
        if any(tree.args.get(k) for k in ('joins','group','having','distinct','offset','qualify')):return []
        source=tree.args.get('from') or tree.args.get('from_')
        if source is None or not isinstance(source.this,exp.Table):return []
        ctes=list(tree.find_all(exp.CTE))
        if len({c.alias_or_name.casefold() for c in ctes})!=len(ctes):return []
        ranked=next((c.this for c in ctes if c.alias_or_name.casefold()==source.this.name.casefold()),None)
        if not isinstance(ranked,exp.Select):return []
        windows=[p for p in ranked.expressions if isinstance(p,exp.Alias)
                 and isinstance(p.this,exp.Window) and (isinstance(p.this.this,exp.RowNumber)
                 or isinstance(p.this.this,exp.Anonymous) and p.this.this.name.upper() in {'RANK','DENSE_RANK'}
                 and not p.this.this.expressions)]
        if len(windows)!=1:return []
        position=windows[0];window=position.this
        function='row_number' if isinstance(window.this,exp.RowNumber) else window.this.name.lower()
        # A computed replacement of an ordered column is a different measure.
        projected=set()
        for projection in ranked.expressions:
            if projection is position:continue
            if not isinstance(projection,exp.Column):return []
            projected.add(projection.name.casefold())
        limit=tree.args.get('limit')
        if limit:
            cap=limit.expression
            if not isinstance(cap,exp.Literal) or not str(cap.this).isdigit() or len(rows)>=int(cap.this):return []
        where=tree.args.get('where')
        predicate=where.this if where else None
        while isinstance(predicate,exp.Paren):predicate=predicate.this
        if (not isinstance(predicate,(exp.LTE,exp.LT)) or not isinstance(predicate.this,exp.Column)
                or predicate.this.name.casefold()!=position.alias.casefold()
                or not isinstance(predicate.expression,exp.Literal)
                or not str(predicate.expression.this).isdigit()):return []
        bound=int(predicate.expression.this)-(1 if isinstance(predicate,exp.LT) else 0)
        if bound<1:return []
        # Output names may differ from the columns used inside the window.
        mapping={}
        for i,projection in enumerate(tree.expressions):
            body=projection.this if isinstance(projection,exp.Alias) else projection
            if not isinstance(body,exp.Column):return []
            if body.name.casefold() not in projected|{position.alias.casefold()}:return []
            if body.name.casefold() in mapping:return []
            mapping[body.name.casefold()]=i
        partitions=window.args.get('partition_by') or []
        if any(not isinstance(p,exp.Column) or p.name.casefold() not in mapping for p in partitions):return []
        partition_indexes=[mapping[p.name.casefold()] for p in partitions]
        order=window.args.get('order')
        if not order or not order.expressions:return []
        measure=order.expressions[0]
        if not isinstance(measure.this,exp.Column) or measure.this.name.casefold() not in mapping:return []
        metric_index=mapping[measure.this.name.casefold()]
        if metadata.get(columns[metric_index],{}).get('kind') not in {'quantity','money'}:return []
        identities=[i for i,c in enumerate(columns) if metadata.get(c,{}).get('kind')=='dimension'
                    and i not in partition_indexes and not metadata[c].get('period_unit')]
        if not identities:return []
        groups={}
        for row in rows:groups.setdefault(tuple(row[i] for i in partition_indexes),[]).append(row)
        facts=[]
        explicit_rank=mapping.get(position.alias.casefold())
        if explicit_rank is None and function!='row_number' and len(order.expressions)!=1:return []
        for key,group in groups.items():
            if (function=='row_number' and len(group)>bound
                    or len({tuple(r[i] for i in identities) for r in group})!=len(group)):return []
            values=[Decimal(str(row[metric_index])) for row in group]
            if not all(v.is_finite() for v in values):return []
            descending=bool(measure.args.get('desc'))
            for row,value in zip(group,values):
                if explicit_rank is not None:
                    rank_value=Decimal(str(row[explicit_rank]))
                    if not rank_value.is_finite() or rank_value<1 or rank_value>bound or rank_value!=rank_value.to_integral_value():return []
                    rank=int(rank_value)
                else:
                    if function=='row_number' and values.count(value)>1:continue
                    better=[other for other in values if (other>value if descending else other<value)]
                    rank=1+(len(set(better)) if function=='dense_rank' else len(better))
                facts.append({'period':{columns[i]:row[i] for i in partition_indexes},
                    'group':{columns[i]:row[i] for i in identities},'metric':columns[metric_index],
                    'rank':rank,'direction':'desc' if descending else 'asc',
                    'coverage':'returned_ranking_prefix','rank_function':function})
        return facts
    except Exception:
        return []


def _ranking_period_facts(columns,rows,metadata,complete,rank_positions=None):
    """Count observed rows and rank values separately, without reranking them."""
    if not complete:return []
    from collections import Counter
    calendars=[i for i,c in enumerate(columns) if metadata.get(c,{}).get('period_unit')]
    ranks=[(i,c) for i,c in enumerate(columns) if metadata.get(c,{}).get('aggregation')=='rank']
    facts=[]
    for index,column in ranks:
        groups={}
        for row in rows:
            key=tuple(row[i] for i in calendars)
            try:
                value=Decimal(str(row[index]))
                if not value.is_finite() or value<1 or value!=value.to_integral_value():return []
            except (InvalidOperation,ValueError,IndexError):return []
            groups.setdefault(key,Counter())[int(value)]+=1
        for key,counts in groups.items():
            fact={'period':dict(zip((columns[i] for i in calendars),key)),
                'rank_column':column,'returned_rows':sum(counts.values()),
                'distinct_rank_count':len(counts),
                'rows_per_rank':{str(rank):count for rank,count in sorted(counts.items())},
                'ties':{str(rank):count for rank,count in sorted(counts.items()) if count>1},
                'coverage':'returned_rows'}
            prefix=[p for p in rank_positions or [] if p['period']==fact['period']]
            functions={p['rank_function'] for p in prefix}
            if len(prefix)==sum(counts.values()) and len(functions)==1:
                function=next(iter(functions))
                fact.update(rank_function=function,
                    next_possible_rank=len(counts)+1 if function=='dense_rank' else sum(counts.values())+1,
                    next_position_is_hypothetical=True)
            facts.append(fact)
    return facts


def _ranking_entity_facts(columns,rows,metadata,complete):
    """Keep entity/rank/period associations and every other dimension in scope."""
    if not complete:return {}
    calendars=sorted((i for i,c in enumerate(columns) if metadata.get(c,{}).get('period_unit')),
        key=lambda i:({'year':0,'quarter':1,'month':2,'week':3,'day':4}.get(metadata[columns[i]]['period_unit'],5),columns[i]))
    dimensions=sorted((i for i,c in enumerate(columns) if metadata.get(c,{}).get('kind')=='dimension'
                       and not metadata[c].get('period_unit')),key=lambda i:columns[i])
    ranks=sorted((i for i,c in enumerate(columns) if metadata.get(c,{}).get('aggregation')=='rank'),key=lambda i:columns[i])
    result={}
    def period_key(values):
        return tuple((0,float(v)) if isinstance(v,(int,float,Decimal)) and not isinstance(v,bool)
                     else (1,str(v)) for v in values)
    try:
        for dimension in dimensions:
            others=[i for i in dimensions if i!=dimension]
            groups=[]
            for rank_index in ranks:
                buckets={}
                for row in rows:
                    if row[dimension] is None:continue
                    rank=Decimal(str(row[rank_index]))
                    if not rank.is_finite() or rank<1 or rank!=rank.to_integral_value():return {}
                    scope=tuple(row[i] for i in others)
                    key=(scope,row[dimension])
                    bucket=buckets.setdefault(key,{'value':row[dimension],
                        'scope':{columns[i]:row[i] for i in others},'rank_column':columns[rank_index],
                        'ranks':{},'periods':set(),'returned_rows':0,'coverage':'returned_label_values',
                        'periods_projected':bool(calendars)})
                    observed=bucket['ranks'].setdefault(str(int(rank)),{'returned_rows':0,'periods':set(),'unprojected_or_unknown_period_rows':0})
                    bucket['returned_rows']+=1;observed['returned_rows']+=1
                    period=tuple(row[i] for i in calendars)
                    if calendars and all(value is not None for value in period):
                        observed['periods'].add(period);bucket['periods'].add(period)
                    else:observed['unprojected_or_unknown_period_rows']+=1
                for bucket in buckets.values():
                    periods=bucket.pop('periods')
                    if calendars:bucket['period_count']=len(periods)
                    bucket['ranks']={rank:{**observed,**({'period_count':len(observed['periods'])} if calendars else {}),
                        'periods':[dict(zip((columns[i] for i in calendars),period))
                                   for period in sorted(observed['periods'],key=period_key)]}
                        for rank,observed in sorted(bucket['ranks'].items(),key=lambda item:int(item[0]))}
                    groups.append(bucket)
            if groups:result[columns[dimension]]=sorted(groups,key=lambda g:(str(g['value']),
                json.dumps(g['scope'],sort_keys=True,default=str),g['rank_column']))
        return result
    except (IndexError,TypeError,ValueError,InvalidOperation):
        return {}


def remove_supported_rank_lists(narrative,facts):
    """Comma-separated ordinal lists are not decimal business measurements."""
    matches=[]
    text=narrative or ''
    def replace(match, bare=False):
        if bare:
            before=text[max(0,match.start()-80):match.start()].replace('**','').replace('__','')
            if re.search(r'\b(?:rp\.?|idr|usd|eur|rupiah|nominal|nilai|harga|omzet|pendapatan)\s*[:=(\[]?\s*$',before,re.I):
                return match[0]
        values=[int(v.strip()) for v in match[1].split(',')]
        for fact in facts:
            counts=fact['rows_per_rank']
            observed=sorted(int(rank) for rank,count in counts.items() for _ in range(count))
            distinct=sorted(map(int,counts))
            if sorted(values) in (observed,distinct):
                matches.append({'text':match[0],'values':values,
                    'period':fact['period'],'rank_column':fact['rank_column']})
                return ' [daftar peringkat dari hasil] '
        return match[0]
    pattern=r'\b(?:peringkat|posisi)\s+(?:\*\*|__|\[|\()?(\d+(?:\s*,\s*\d+)+)(?![\d,]|\.\d)'
    text=re.sub(pattern,replace,text,flags=re.I)
    # A scalar decimal has one comma. A bare collection needs >=3 integers,
    # an exact observed rank multiset, and no currency/amount or identifier cue.
    collection=r'(?<![\w.,])(\d+(?:\s*,\s*\d+){2,})(?![\w,]|\.\d)'
    return re.sub(collection,lambda m:replace(m,True),text),matches


def remove_table_row_numbers(narrative):
    """Ignore only sequential numbering under an explicit Markdown row header."""
    lines=(narrative or '').splitlines(keepends=True)
    markers=[]
    for index,line in enumerate(lines[:-1]):
        cells=[c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells)<2 or cells[0].casefold() not in {'#','no.','nomor urut'}:continue
        separators=[c.strip() for c in lines[index+1].strip().strip('|').split('|')]
        if len(separators)!=len(cells) or not all(re.fullmatch(r':?-{3,}:?',c) for c in separators):continue
        numbered=[]
        for cursor in range(index+2,len(lines)):
            parts=[c.strip() for c in lines[cursor].strip().strip('|').split('|')]
            if len(parts)!=len(cells):break
            if not parts[0].isdigit() or int(parts[0])!=len(numbered)+1:
                numbered=[];break
            numbered.append(cursor)
        for ordinal,cursor in enumerate(numbered,1):
            markers.append({'line':cursor+1,'number':ordinal})
            lines[cursor]=re.sub(r'^(\s*\|?\s*)\d+\s*(?=\|)',r'\1 [nomor baris] ',lines[cursor])
    return ''.join(lines),markers


def remove_supported_rank_phrases(narrative, facts):
    """An ordinal claim is supported for its named group/period, not a count."""
    matches=[];unsupported=[]
    def replace(match):
        start=max(narrative.rfind('\n',0,match.start()),narrative.rfind(';',0,match.start()))+1
        ends=[p for separator in ('\n',';') if (p:=narrative.find(separator,match.end()))>=0]
        clause=narrative[start:min(ends) if ends else len(narrative)]
        candidates=[fact for fact in facts if all(
            re.search(r'(?<!\w)'+re.escape(str(value))+r'(?!\w)',clause,re.I)
            for value in [*fact['group'].values(),*fact['period'].values()])]
        if len(candidates)!=1:return match[0]
        fact=candidates[0]
        if fact['rank']==int(match[1]):
            matches.append({'text':match[0],**fact})
            return ' [posisi ranking dari hasil] '
        unsupported.append({'text':match[0],'expected_rank':fact['rank'],
                            'group':fact['group'],'period':fact['period']})
        return match[0]
    text=re.sub(r'\b(?:peringkat|ranking)\s+(?:ke[-\s]*)?(\d+)\b',replace,narrative or '',flags=re.I)
    return text,matches,unsupported


def build_summary_evidence(sql, columns, rows, row_count, *, complete=None):
    """Describe returned scope; only proven complete, disjoint aggregates roll up."""
    from app.services.previous_result_context import _additive_group_totals

    metadata = result_column_metadata(sql, columns) if sql else {}
    complete = row_count == len(rows) and row_count < 500 and complete is not False
    tab = {'sql': sql, 'columns': columns, 'rows': rows, 'row_count': row_count,
           'sample_complete': complete, 'truncated': row_count >= 500}
    totals = _additive_group_totals(tab) if sql else []
    time_indexes=[i for i,c in enumerate(columns) if metadata.get(c,{}).get('period_unit') in {'year','month'}]
    monthly = _grouped_totals(columns,rows,metadata,totals,time_indexes) if complete and any(
        metadata.get(columns[i],{}).get('period_unit')=='month' for i in time_indexes) else []
    years=[i for i,c in enumerate(columns) if metadata.get(c,{}).get('period_unit')=='year']
    dimension_totals={c:_grouped_totals(columns,rows,metadata,totals,years+[i]) for i,c in enumerate(columns)
        if complete and metadata.get(c,{}).get('kind')=='dimension' and not metadata.get(c,{}).get('period_unit')}
    cardinalities = {}
    if complete:
        for i, column in enumerate(columns):
            if metadata.get(column, {}).get('kind') == 'dimension':
                cardinalities[column] = len({str(row[i]) for row in rows
                                             if i < len(row) and row[i] is not None})
    money = [float(row[i]) for i, column in enumerate(columns)
             if metadata.get(column, {}).get('kind') == 'money'
             for row in rows if i < len(row) and isinstance(row[i], (int, float, Decimal))
             and not isinstance(row[i], bool)]
    allowed = kumpulkan_angka_diizinkan('', rows, row_count)
    periods = _sql_period_years(sql) if sql else []
    memberships = _period_membership(sql, columns, rows, metadata) if sql and complete else {}
    allowed.extend(periods)
    for membership in memberships.values():
        allowed.extend(membership['period_counts'].values())
        allowed.append(membership['common_to_all_periods'])
        allowed.extend(membership['exclusive_to_period'].values())
    allowed.extend(cardinalities.values())
    rank_positions=_rank_positions(sql,columns,rows,metadata,complete)
    ranking_facts=_ranking_period_facts(columns,rows,metadata,complete,rank_positions)
    entity_ranking=_ranking_entity_facts(columns,rows,metadata,complete)
    for fact in ranking_facts:
        allowed.extend([fact['returned_rows'],fact['distinct_rank_count'],*fact['rows_per_rank'].values()])
        if 'next_possible_rank' in fact:allowed.append(fact['next_possible_rank'])
    for groups in entity_ranking.values():
        for group in groups:
            allowed.extend([group['returned_rows']]+([group['period_count']] if 'period_count' in group else []))
            for rank in group['ranks'].values():allowed.extend([rank['returned_rows']]+([rank['period_count']] if 'period_count' in rank else []))
    for group in totals+monthly+[group for groups in dimension_totals.values() for group in groups]:
        allowed.append(group['group_count'])
        for column, value in group['totals'].items():
            allowed.append(value)
            if metadata.get(column, {}).get('kind') == 'money':
                money.append(value)
    return {'returned_scope_complete': complete, 'column_metadata': metadata,
            'group_totals': totals, 'dimension_cardinalities': cardinalities,
            'monthly_totals':monthly,
            'dimension_totals':dimension_totals,
            'dimension_order_facts':_dimension_order_facts(dimension_totals,metadata),
            'rank_positions':rank_positions,
            'ranking_period_facts':ranking_facts,
            'ranking_entity_facts':entity_ranking,
            'period_years': periods, 'period_membership': memberships,
            'allowed_numbers': allowed, 'money_values': money}


_MONEY = re.compile(
    r'\bRp\.?\s*(?P<amount>-?(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?))'
    r'\s*(?P<unit>triliun|miliar|milyar|juta|ribu|rb|M|B|T)(?!\w)', re.I)
_SCALES = {'triliun': 10**12, 't': 10**12, 'miliar': 10**9,
           'milyar': 10**9, 'm': 10**9, 'b': 10**9,
           'juta': 10**6, 'ribu': 10**3, 'rb': 10**3}


def remove_supported_money_phrases(narrative, money_values):
    """Accept only the stated currency scale and exact rounding precision."""
    matches = []
    unsupported = []

    def replace(match):
        token = match.group('amount')
        if re.fullmatch(r'-?\d{1,3}(?:\.\d{3})+(?:,\d+)?', token):
            normalized = token.replace('.', '').replace(',', '.')
        else:
            normalized = token.replace(',', '.')
        try:
            stated = Decimal(normalized)
            precision = len(normalized.split('.')[1]) if '.' in normalized else 0
            quantum = Decimal(1).scaleb(-precision)
            scale = Decimal(_SCALES[match.group('unit').casefold()])
            for value in money_values:
                actual = Decimal(str(value))
                if actual.is_finite() and (actual / scale).quantize(quantum, rounding=ROUND_HALF_UP) == stated:
                    matches.append({'text': match.group(0), 'source_value': float(actual),
                                    'scale': int(scale), 'decimal_places': precision})
                    return ' [nilai rupiah dari hasil] '
        except (InvalidOperation, ValueError, KeyError):
            pass
        unsupported.append(match.group(0))
        return match.group(0)

    return _MONEY.sub(replace, narrative or ''), matches, unsupported


def remove_supported_filter_codes(narrative,sql):
    """Mask only an exact column/code predicate, never its number in statistics."""
    import sqlglot
    from sqlglot import exp
    from sqlglot.optimizer.scope import build_scope,Scope
    pairs=set();seen=set()
    def visit(scope):
        if scope is None or id(scope) in seen:return
        seen.add(id(scope))
        for clause in [scope.expression.args.get('where')]+[
                join.args.get('on') for join in scope.expression.args.get('joins') or []]:
            if clause is None:continue
            for predicate in clause.find_all(exp.EQ,exp.In):
                if predicate.find_ancestor(exp.Select) is not scope.expression:continue
                left=predicate.this
                values=predicate.expressions if isinstance(predicate,exp.In) else [predicate.expression]
                if isinstance(predicate,exp.EQ) and isinstance(predicate.expression,exp.Column):
                    left=predicate.expression;values=[predicate.this]
                if not isinstance(left,exp.Column):continue
                for value in values:
                    if isinstance(value,exp.Literal) and re.fullmatch(r'\d{1,8}',str(value.this)):
                        pairs.add((left.name.casefold(),str(value.this)))
        for _,source in scope.selected_sources.values():
            if isinstance(source,Scope):visit(source)
        for child in scope.subquery_scopes+scope.union_scopes:visit(child)
    try:visit(build_scope(sqlglot.parse_one(sql,read='postgres')))
    except Exception:return narrative,[]
    matches=[]
    def replace(match):
        column,value=match['column'].casefold(),match['value']
        if (column,value) not in pairs:return match[0]
        matches.append({'text':match[0],'column':column,'value':value})
        return ' [kode filter dari bukti] '
    pattern=r'(?<![\w.])(?:[A-Za-z_]\w*\.)?(?P<column>[A-Za-z_]\w*)\s*=\s*\x27?(?P<value>\d{1,8})\x27?(?![\w.,])'
    return re.sub(pattern,replace,narrative or ''),matches


def remove_supported_dates(narrative,sql,columns,rows):
    from app.services.previous_result_context import _explanation_dates
    supported=_explanation_dates({'sql':sql,'rows':rows})
    names='januari februari maret april mei juni juli agustus september oktober november desember'.split()
    lookup={name:i+1 for i,name in enumerate(names)}
    lookup.update({name[:3]:i+1 for i,name in enumerate(names)})
    lookup.update(ags=8,sept=9)
    matches=[]
    def replace(match):
        try:day=date(int(match['year']),lookup[match['month'].casefold()],int(match['day']))
        except (ValueError,KeyError):return match[0]
        if day in supported:
            matches.append({'text':match[0],'source_date':day.isoformat()})
            return ' [tanggal dari bukti] '
        return match[0]
    pattern=r'\b(?P<day>\d{1,2})\s+(?P<month>'+('|'.join(sorted(lookup,key=len,reverse=True)))+r')\.?\s*,?\s+(?P<year>20\d{2})\b'
    checked=re.sub(pattern,replace,narrative or '',flags=re.I)
    def replace_numeric(match):
        try:day=date(int(match['year']),int(match['month']),int(match['day']))
        except ValueError:return match[0]
        if day not in supported:return match[0]
        matches.append({'text':match[0],'source_date':day.isoformat()})
        return ' [tanggal dari bukti] '
    # A literal upper date can belong to the next year without authorizing
    # a statistical claim for that year. Mask the whole evidenced date only.
    boundary_left=r'(?<![\w./-])'
    boundary_right=r'(?![\w./-])'
    checked=re.sub(boundary_left+r'(?P<year>20\d{2})-(?P<month>\d{1,2})-(?P<day>\d{1,2})'+boundary_right,
                   replace_numeric,checked)
    checked=re.sub(boundary_left+r'(?P<day>\d{1,2})(?P<separator>[/-])(?P<month>\d{1,2})(?P=separator)(?P<year>20\d{2})'+boundary_right,
                   replace_numeric,checked)
    return checked,matches


def result_context_for_agent(sql, columns, records, row_count, *, max_chars=24000):
    """Whole rows within a character budget; no mid-row or mid-label truncation."""
    rows = [[record.get(column) for column in columns] for record in records]
    evidence = build_summary_evidence(sql, columns, rows, row_count)
    selected = []
    used = 0
    for record in records:
        size = len(json.dumps(record, ensure_ascii=False, default=str)) + 1
        if used + size > max_chars:
            break
        selected.append(record)
        used += size
    return json.dumps({
        'row_count': row_count, 'columns': columns, 'rows_in_context': len(selected),
        'context_complete': len(selected) == row_count,
        'display_truncated': row_count >= 500,
        'rows': selected, 'group_totals': evidence['group_totals'],
        'monthly_totals':evidence['monthly_totals'],
        'dimension_totals':evidence['dimension_totals'],
        'dimension_order_facts':evidence['dimension_order_facts'],
        'rank_positions':evidence['rank_positions'],
        'ranking_period_facts':evidence['ranking_period_facts'],
        'ranking_entity_facts':evidence['ranking_entity_facts'],
        'dimension_cardinalities': evidence['dimension_cardinalities'],
        'period_years': evidence['period_years'], 'period_membership': evidence['period_membership'],
        'membership_meaning': OBSERVATION_MEANING,
        'column_metadata': evidence['column_metadata'],
        'instructions': (
            'Jawab singkat berdasarkan hasil ini; tabel lengkap ditampilkan aplikasi. '
            'Jangan salin ulang seluruh tabel. group_totals hanya mencakup kelompok '
            'yang dikembalikan query; jangan menyebutnya total populasi bila ranking/filter '
            'membatasi kelompok. context_complete=false berarti cuplikan untuk AI, '
            'bukan bukti tabel pengguna terpotong. display_truncated menunjukkan batas '
            'tampilan. Gunakan period_membership untuk jumlah kelompok tiap periode '
            'dan irisan/selisihnya; jangan menebak atau menghitungnya dari cuplikan. '
            'Gunakan dimension_order_facts untuk klaim tertinggi/terlaris/terendah. '
            'Setiap fakta terikat ke period dan metric, kelompok bernilai sama '
            'terdaftar bersama. Peringkat jumlah unit berbeda dari peringkat '
            'nominal; jangan menyebut kelompok peringkat kedua sebagai terlaris. '
            'rank_positions membuktikan posisi ordinal hanya bagi kelompok/periode '
            'dan metric yang tercantum; posisi bukan jumlah transaksi. '
            'ranking_period_facts menghitung baris hasil dan nilai peringkat yang '
            'berbeda secara terpisah. Dua peringkat berbeda bukan dua baris: '
            'nilai 1,2,2 berarti tiga baris, dua peringkat berbeda, dua baris seri '
            'di peringkat 2. Gunakan returned_rows untuk jumlah baris tiap periode, '
            'bukan distinct_rank_count; jangan menyimpulkan seri mengurangi baris. '
            'next_possible_rank menjelaskan nomor berikutnya menurut fungsi '
            'ranking setelah prefix yang dikembalikan, bila ada kelompok berikutnya; '
            'ini bukan bukti bahwa baris/peringkat tersebut ada pada sumber atau hasil. '
            'ranking_entity_facts mengikat label kelompok, scope dimensi lain, '
            'nilai peringkat dan daftar periode yang tepat. Gunakan ranks[n].periods '
            'untuk klaim kelompok berperingkat n pada bulan/tahun tertentu. '
            'period_count keseluruhan berarti muncul di daftar hasil, bukan selalu '
            'berperingkat tertentu. Jangan menyebut semua bulan kemunculan sebagai '
            'bulan peringkat 2 bila beberapa bulan berada pada peringkat 3. '
            'periods_projected=false berarti periode tidak diproyeksikan pada baris, '
            'bukan muncul nol bulan; jangan menebak frekuensi kalender dari jumlah baris. '
            'Jangan menyimpulkan data tahun belum lengkap atau penyebab bisnis '
            'tanpa bukti. Nilai uang ringkas harus menyebut Rp dan satuan rupiahnya.')
    }, ensure_ascii=False, default=str)
