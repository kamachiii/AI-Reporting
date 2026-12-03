"""Validate complete comparison phrases; derived numbers are never global allowances."""
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from sqlglot import exp
from sqlglot.errors import ParseError

from app.services.sql_analysis import parse_analysis
from app.services.batas_hasil import MAX_LIMIT


def _quantity_periods(sql, columns, rows, row_count, complete):
    from app.services.summary_evidence import build_summary_evidence

    if complete is False or row_count != len(rows) or not 0 < row_count < MAX_LIMIT:
        return None
    try:
        tree = parse_analysis(sql)
        if (not isinstance(tree, exp.Select) or not tree.args.get('group')
                or any(tree.args.get(key) for key in ['having', 'qualify', 'offset'])):
            return None
        limit = tree.args.get('limit')
        if limit is not None:
            value = limit.expression
            if not isinstance(value, exp.Literal) or value.is_string or row_count >= int(value.this):
                return None
        evidence = build_summary_evidence(sql, columns, rows, row_count, complete=complete)
        metadata = evidence['column_metadata']
        if not evidence['group_totals']:
            return None  # Includes DISTINCT, AVG, ratio, window and unproven grouping.
        years = [i for i,c in enumerate(columns) if metadata.get(c,{}).get('period_unit') == 'year']
        metrics = [i for i,c in enumerate(columns) if metadata.get(c,{}).get('kind') == 'quantity']
        if len(years) != 1 or len(metrics) != 1:
            return None  # A generic "unit" phrase cannot choose between several metrics.
        if any(info.get('kind') == 'dimension' and not info.get('period_unit')
               for info in metadata.values()):
            return None  # Do not compare changing model/ranking cohorts as the population.
        index = metrics[0]
        if not metadata.get(columns[index],{}).get('additive'):
            return None
        buckets = {}
        for row in rows:
            year = row[years[0]]
            if isinstance(year, bool) or str(year) != str(int(year)):
                return None
            if row[index] is None or isinstance(row[index], bool):
                return None  # NULL is not zero or a proven total.
            amount = Decimal(str(row[index]))
            if not amount.is_finite():
                return None
            buckets.setdefault(str(year), []).append(amount)
        month_indexes = [i for i,c in enumerate(columns) if metadata.get(c,{}).get('period_unit') == 'month']
        month_counts, month_values = {}, {}
        if len(month_indexes) == 1:
            for year in buckets:
                months={}
                for row in rows:
                    if str(row[years[0]]) != year:
                        continue
                    if row[month_indexes[0]] is None:
                        return None
                    months.setdefault(str(row[month_indexes[0]]),[]).append(Decimal(str(row[index])))
                month_counts[year] = len(months)
                with localcontext() as context:
                    context.prec=max(50,max(len(v.as_tuple().digits) for v in buckets[year])+10)
                    month_values[year]=[sum(values) for values in months.values()]
        return {'metric':columns[index], 'buckets':buckets, 'monthly':bool(month_indexes),
                'month_counts':month_counts,'month_values':month_values}
    except (ValueError, TypeError, IndexError, InvalidOperation, ParseError):
        return None


def _single_period_buckets(sql, columns, rows, scope_text=''):
    """Tahun tunggal dari hasil agregat tanpa GROUP BY (mis. total 2024 = 172).

    Hanya dipakai bila periode dan metriknya tidak ambigu: satu nilai, satu
    kolom kuantitas, dan tepat satu tahun pada scope/SQL.
    """
    from app.services.summary_evidence import build_summary_evidence, _sql_period_years

    columns = list(columns or [])
    rows = list(rows or [])
    if len(rows) != 1 or not columns:
        return None
    try:
        if sql:
            tree = parse_analysis(sql)
            if not isinstance(tree, exp.Select) or tree.args.get('group'):
                return None  # GROUP BY sudah ditangani _quantity_periods.
        evidence = build_summary_evidence(sql, columns, rows, 1, complete=True)
        metadata = evidence['column_metadata']
        years = set(_sql_period_years(sql)) | {
            int(year) for year in re.findall(r'\b20\d{2}\b', scope_text or '')}
        quantities = [index for index, name in enumerate(columns)
                      if metadata.get(name, {}).get('kind') == 'quantity']
        if len(years) != 1 or len(quantities) != 1:
            return None
        value = rows[0][quantities[0]]
        if value is None or isinstance(value, bool):
            return None
        amount = Decimal(str(value))
        if not amount.is_finite():
            return None
        return {'metric': columns[quantities[0]], 'buckets': {str(next(iter(years))): [amount]},
                'monthly': False, 'month_counts': {}, 'month_values': {}}
    except (ValueError, TypeError, IndexError, KeyError, InvalidOperation, ParseError):
        return None


def _merge_previous_buckets(scope, previous_tabs):
    """Tambahkan periode dari hasil putaran sebelumnya sebagai bukti pembanding."""
    if not scope:
        return scope, set()
    merged = {year: list(values) for year, values in scope['buckets'].items()}
    borrowed = set()
    for tab in previous_tabs or []:
        if not isinstance(tab, dict) or tab.get('error'):
            continue
        rows = list(tab.get('rows') or [])
        if len(rows) > MAX_LIMIT:
            continue
        facts = _quantity_periods(tab.get('sql') or '', list(tab.get('columns') or []),
                                  rows, tab.get('row_count', len(rows)), True)
        if not facts:
            facts = _single_period_buckets(tab.get('sql') or '', tab.get('columns'),
                                           rows, tab.get('scope') or '')
        if not facts or str(facts['metric']).casefold() != str(scope['metric']).casefold():
            continue
        for year, values in facts['buckets'].items():
            if year not in merged:
                merged[year] = list(values)
                borrowed.add(year)
    return {**scope, 'buckets': merged}, borrowed


def previous_result_evidence(previous_result):
    """Angka & tahun dari hasil putaran sebelumnya — bukti percakapan, bukan angka baru.

    Dipakai hanya saat narasi memuat klaim perbandingan, sehingga angka lama yang
    benar-benar pernah ditampilkan tidak membuat seluruh ringkasan ditolak.
    """
    values, years = [], set()
    from app.services.summary_evidence import _sql_period_years
    for tab in (previous_result or {}).get('tabs') or []:
        if not isinstance(tab, dict) or tab.get('error'):
            continue
        rows = list(tab.get('rows') or [])
        if len(rows) > MAX_LIMIT:
            continue
        for row in rows:
            for value in row:
                if isinstance(value, bool):
                    continue
                if isinstance(value, (int, float, Decimal)):
                    values.append(value)
                elif isinstance(value, str) and re.fullmatch(r'20\d{2}', value.strip()):
                    years.add(int(value.strip()))
        years.update(int(year) for year in re.findall(r'\b20\d{2}\b', str(tab.get('scope') or '')))
        years.update(int(year) for year in _sql_period_years(tab.get('sql') or ''))
    return values, sorted(years)


def _comparison_marker_present(text: str) -> bool:
    return bool(re.search(r'lebih\s+(?:rendah|tinggi|besar|kecil|banyak|sedikit)|'
                          r'dibanding|selisih|naik|turun|peningkatan|penurunan',
                          text or '', re.I))


def remove_supported_comparisons(narrative, sql, columns, rows, row_count, *, complete=None,
                                 previous_tabs=None, question=''):
    """Mask only a proven phrase, never make its delta/threshold a measured value."""
    from app.services.summary_evidence import _AMOUNT, _narrative_decimal

    scope = _quantity_periods(sql, columns, rows, row_count, complete)
    borrowed_years = set()
    if previous_tabs:
        # Hasil putaran sebelumnya adalah bukti yang sah untuk tahun pembanding.
        if not scope and complete is not False:
            scope = _single_period_buckets(sql, columns, rows, question)
        scope, borrowed_years = _merge_previous_buckets(scope, previous_tabs)
        if scope:
            scope['current_years'] = {year for year in scope['buckets']
                                      if year not in borrowed_years}
    if not scope:
        return narrative, [], []
    matched, unsupported = [], []
    units = r'(?:unit|transaksi|kunjungan|faktur|WO)'
    difference = re.compile(
        r'(?<!\w)(?P<year>20\d{2})\s+(?:lebih\s+)?(?P<direction>rendah|tinggi|turun|naik)\s+'
        r'(?:(?:sebesar|sebanyak)\s+)?'
        r'(?P<amount>'+_AMOUNT+r')\s*'+units+r'\s+dibanding(?:kan)?(?:\s+dengan)?\s+'
        r'(?P<base>20\d{2})(?!\w)'
        r'(?:\s*\((?P<comparison_clause>[^()]{0,300})\))?', re.I)
    percent_clause=re.compile(
        r'\s*(?:(?P<change>turun|naik|penurunan|kenaikan)\s+)?'
        r'(?:(?:sekitar|sebesar)\s+){0,2}(?P<percent>[+-]?\d+(?:[.,]\d+)?)\s*%'
        r'(?:\s+lebih\s+(?P<percent_direction>rendah|tinggi|sedikit|banyak))?'
        r'(?:\s+(?:dari|terhadap|dibanding(?:kan)?(?:\s+dengan)?)\s+'
        r'(?:(?:tahun|periode)\s+)?(?P<base>20\d{2}))?\s*',re.I)

    def delta(match):
        facts=match.groupdict()
        clause=facts.get('comparison_clause')
        if clause is not None:
            parsed=percent_clause.fullmatch(clause)
            if not parsed or parsed['base'] and parsed['base']!=match['base']:
                unsupported.append(match[0]);return match[0]
            facts.update({key:value for key,value in parsed.groupdict().items() if key!='base'})
        if re.search(r'\b(?:bukan(?:lah)?|tidak|jangan)\s*$',match.string[:match.start()],re.I):
            unsupported.append(match[0]);return match[0]
        new = scope['buckets'].get(match['year'])
        old = scope['buckets'].get(match['base'])
        if not new or not old or match['year'] == match['base']:
            unsupported.append(match[0])
            return match[0]
        precision = max(50,max(len(v.as_tuple().digits) for v in new+old)+len(str(len(new+old)))+10)
        with localcontext() as context:
            context.prec = precision
            after, before = sum(new), sum(old)
            value = after-before
        direction = 'tinggi' if value > 0 else 'rendah' if value < 0 else None
        described_direction = {'penurunan':'rendah','turun':'rendah','kenaikan':'tinggi',
                               'naik':'tinggi'}.get(match['direction'].lower(),match['direction'].lower())
        inner_direction=match.groupdict().get('inner_direction')
        if inner_direction and {'bawah':'rendah','atas':'tinggi'}[inner_direction.lower()] != described_direction:
            unsupported.append(match[0])
            return match[0]
        percent_direction=facts.get('percent_direction')
        if percent_direction:
            percent_direction={'sedikit':'rendah','banyak':'tinggi'}.get(percent_direction.lower(),percent_direction.lower())
        if percent_direction and percent_direction.lower() != described_direction:
            unsupported.append(match[0])
            return match[0]
        if described_direction != direction or _narrative_decimal(match['amount']) != abs(value):
            unsupported.append(match[0])
            return match[0]
        if facts.get('percent') is not None:
            change=facts.get('change')
            change={'penurunan':'turun','kenaikan':'naik'}.get((change or '').lower(),change)
            if before <= 0 or change and change.lower() != ('naik' if value > 0 else 'turun'):
                unsupported.append(match[0])
                return match[0]
            raw_percent=facts['percent']
            if (raw_percent.startswith('-') and value >= 0 or
                    raw_percent.startswith('+') and value <= 0):
                unsupported.append(match[0])
                return match[0]
            shown = abs(_narrative_decimal(raw_percent))
            with localcontext() as context:
                context.prec = precision+len(raw_percent)+10
                rate = abs(value)/before*100
                rounded = rate.quantize(Decimal(1).scaleb(shown.as_tuple().exponent), rounding=ROUND_HALF_UP)
            if rounded != shown:
                unsupported.append(match[0])
                return match[0]
        matched.append({'text':match[0], 'metric':scope['metric'], 'base_year':match['base'],
                        'year':match['year'], 'base_value':str(before), 'value':str(after),
                        'difference':str(value), 'coverage':'returned_calendar_groups'})
        return ' [perbandingan dari hasil] '

    # Strip paired Markdown emphasis only. Asterisks in arithmetic/code are
    # not formatting and must not collapse "10**3" into a measured "103".
    checked=re.sub(r'(?<!\w)(?:\*\*(?P<bold>\S(?:.*?\S)?)\*\*|__(?P<under>\S(?:.*?\S)?)__)(?!\w)',
                   lambda match:match['bold'] or match['under'],narrative or '')
    checked = difference.sub(delta, checked)
    # Audit 13827 puts the measured difference before its direction. Validate
    # the complete comparison and adjacent percentage with the same arithmetic.
    amount_first=re.compile(
        r'(?<!\w)(?P<year>20\d{2})\s+(?:tercatat\s+)?(?P<amount>'+_AMOUNT+r')\s*'+units+
        r'\s+lebih\s+(?P<direction>rendah|tinggi)\s+dibanding(?:kan)?(?:\s+dengan)?\s+'
        r'(?P<base>20\d{2})(?!\w)(?:\s*\((?P<comparison_clause>[^()]{0,300})\))?',re.I)
    checked=amount_first.sub(delta,checked)
    direction_first=re.compile(
        r'(?<!\w)(?:Terjadi\s+)?(?P<direction>penurunan|kenaikan|turun|naik)\s+'
        r'(?:(?:sebesar|sebanyak)\s+)?(?P<amount>'+_AMOUNT+r')\s*'+units+
        r'(?:\s*\(\s*(?P<percent>[+-]?\d+(?:[.,]\d+)?)\s*%\s*\))?'
        r'\s+dari\s+(?P<base>20\d{2})\s+ke\s+(?P<year>20\d{2})(?!\w)',re.I)
    checked=direction_first.sub(delta,checked)
    base_in_parentheses=re.compile(
        r'(?<!\w)(?P<year>20\d{2})\s+lebih\s+(?P<direction>rendah|tinggi)\s+'
        r'(?P<amount>'+_AMOUNT+r')\s*'+units+r'\s*\(\s*(?:sekitar\s+)?'
        r'(?P<percent>[+-]?\d+(?:[.,]\d+)?)\s*%\s+di\s+'
        r'(?P<inner_direction>bawah|atas)\s+(?P<base>20\d{2})\s*\)',re.I)
    checked=base_in_parentheses.sub(delta,checked)
    # Frasa tanpa tahun hasil saat ini ("22 unit lebih rendah dibandingkan tahun
    # 2024"): tahun pembanding boleh berasal dari hasil putaran sebelumnya, dan
    # selisihnya diperiksa terhadap total kedua putaran.
    implicit_base = re.compile(
        r'(?<![\w.,])(?P<amount>'+_AMOUNT+r')\s*'+units+r'\s+'
        r'(?P<direction>lebih\s+(?P<direction_word>rendah|tinggi)|turun|naik)\s+'
        r'dibanding(?:kan)?(?:\s+dengan)?\s+(?:tahun\s+|periode\s+)?(?P<base>20\d{2})(?!\w)', re.I)

    def implicit(match):
        current = scope.get('current_years') or set()
        old = scope['buckets'].get(match['base'])
        if not current or match['base'] in current or not old:
            unsupported.append(match[0])
            return match[0]  # Pembanding harus dari putaran lain yang terbukti.
        new = [value for year in current for value in scope['buckets'].get(year, [])]
        if not new:
            unsupported.append(match[0])
            return match[0]
        with localcontext() as context:
            context.prec = max(50, max(len(v.as_tuple().digits) for v in new + old) + 10)
            after, before = sum(new), sum(old)
            value = after - before
        direction = 'tinggi' if value > 0 else 'rendah' if value < 0 else None
        word = (match['direction_word'] or match['direction']).lower()
        described = {'rendah':'rendah','tinggi':'tinggi','turun':'rendah','naik':'tinggi'}[word]
        if described != direction or _narrative_decimal(match['amount']) != abs(value):
            unsupported.append(match[0])
            return match[0]
        matched.append({'text':match[0], 'metric':scope['metric'], 'base_year':match['base'],
                        'year':sorted(current)[0], 'base_value':str(before), 'value':str(after),
                        'difference':str(value), 'coverage':'previous_turn_result'})
        return ' [perbandingan dengan hasil sebelumnya] '

    checked=implicit_base.sub(implicit,checked)
    rate_only = re.compile(r'(?<!\w)(?P<year>20\d{2})\s+'
        r'(?:lebih\s+(?P<prefix_direction>rendah|tinggi)\s+)?(?:sekitar\s+)?'
        r'(?P<percent>[+-]?\d+(?:[.,]\d+)?)\s*%\s+'
        r'(?:lebih\s+(?P<suffix_direction>rendah|tinggi)\s+)?'
        r'(?:dari|dibanding(?:kan)?(?:\s+dengan)?)\s+(?P<base>20\d{2})(?!\w)',re.I)

    def rate(match):
        new,old=(scope['buckets'].get(match[name]) for name in ['year','base'])
        described=[value.lower() for name in ['prefix_direction','suffix_direction']
                   if (value:=match[name])]
        if not described:
            return match[0]  # "X% dari Y" is a ratio, not a rate of change.
        if (not new or not old or match['year']==match['base']
                or re.search(r'\b(?:bukan(?:lah)?|tidak|jangan)\s*$',match.string[:match.start()],re.I)):
            unsupported.append(match[0]);return match[0]
        precision=max(50,max(len(v.as_tuple().digits) for v in new+old)+len(str(len(new+old)))+10)
        with localcontext() as context:
            context.prec=precision+len(match['percent'])+10
            before,after=sum(old),sum(new)
            change=after-before
            direction='tinggi' if change>0 else 'rendah' if change<0 else None
            raw=match['percent'];shown=abs(_narrative_decimal(raw))
            if (before<=0 or any(value!=direction for value in described)
                    or raw.startswith('-') and change>=0 or raw.startswith('+') and change<=0):
                unsupported.append(match[0]);return match[0]
            computed=abs(change)/before*100
            rounded=computed.quantize(Decimal(1).scaleb(shown.as_tuple().exponent),rounding=ROUND_HALF_UP)
        if rounded!=shown:
            unsupported.append(match[0]);return match[0]
        matched.append({'text':match[0],'metric':scope['metric'],'base_year':match['base'],
                        'year':match['year'],'base_value':str(before),'value':str(after),
                        'percent':str(computed),'coverage':'returned_calendar_groups'})
        return ' [persentase dari hasil] '

    checked=rate_only.sub(rate,checked)
    if not scope['monthly']:
        return checked, matched, unsupported
    threshold = re.compile(r'(?<!\w)(?P<year>20\d{2})\s+semua\s+bulan'
        r'(?:\s+yang\s+(?:ada|tampil|tercatat))?\s+(?:berada\s+)?(?:di\s+)?'
        r'(?P<direction>bawah|atas)\s+(?P<amount>'+_AMOUNT+r')\s*'+units+r'\b', re.I)

    def bound(match):
        values = scope['month_values'].get(match['year'])
        if not values:
            unsupported.append(match[0])
            return match[0]  # A missing year is not a vacuously true comparison.
        amount = _narrative_decimal(match['amount'])
        valid = all(v < amount for v in values) if match['direction'].lower() == 'bawah' else all(v > amount for v in values)
        if not valid:
            unsupported.append(match[0])
            return match[0]
        matched.append({'text':match[0], 'metric':scope['metric'], 'year':match['year'],
                        'threshold':str(amount), 'min':str(min(values)), 'max':str(max(values)),
                        'groups':len(values), 'coverage':'returned_calendar_groups'})
        return ' [batas kelompok hasil] '

    checked = threshold.sub(bound, checked)
    # Month counts belong to the stated year. Do not add 11 to the global
    # numeric vocabulary where it could authorize 11 units or another year.
    calendar_count = re.compile(r'(?<!\w)(?P<year>20\d{2})'
        r'(?P<lead>\s*\(\s*(?:total\s+'+_AMOUNT+r'\s*'+units+r'\s*,\s*)?'
        r'|\s+(?:memiliki|memuat|mencakup)\s+)'
        r'(?P<count>'+_AMOUNT+r')\s+bulan\b',re.I)

    def counted_months(match):
        count = scope['month_counts'].get(match['year'])
        if count is None or _narrative_decimal(match['count']) != count:
            unsupported.append(match[0])
            return match[0]
        matched.append({'text':match[0], 'year':match['year'], 'calendar_unit':'month',
                        'count':count, 'coverage':'returned_calendar_groups'})
        offset=match.start('count')-match.start()
        return match[0][:offset]+' [jumlah bulan dari hasil] '

    return calendar_count.sub(counted_months, checked), matched, unsupported
