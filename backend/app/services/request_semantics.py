"""Shared business metadata; never generates SQL or accesses a database."""
from __future__ import annotations

import re

DATE_BASIS_CUE = re.compile(
    r"\b(?:berdasarkan|menurut|pakai|gunakan|menggunakan|dengan(?:\s+acuan)?)\s+"
    r"(?:tanggal|tgl)\s+(?:pembelian|beli|invoice(?:\s+accounting)?|posting)\b", re.I)


def service_interval_selection(question):
    """Separate package targets, exclusions and comparison references in text.

    This records evidence from the user's words; it never writes SQL or chooses
    a physical data source. A trailing unit can apply to a numeric list.
    """
    positive,excluded=set(),set()
    pattern=r'(?<![\w])([0-9]+(?:[.,][0-9]{3})*)\s*(kilometer|km|ribu|k)?(?![\w])'
    for match in re.finditer(pattern,question,re.I):
        literal=re.sub(r'[.,]','',match[1])
        unit=(match[2] or '').lower()
        if not unit:
            if not literal.endswith('000') or int(literal)<1000:continue
            prefix=question[:match.start()]
            direct_service=re.search(r'\b(?:servis|service|paket|berkala)\s*$',prefix,re.I)
            shared_unit=re.match(r'\s*(?:,|dan|atau|&)\s*[0-9.,]+\s*(?:kilometer|km|ribu|k)\b',question[match.end():],re.I)
            if not direct_service and not shared_unit:continue
        value=int(literal)*(1000 if unit in {'k','ribu'} else 1)
        prefix=re.split(r'[;?!]|\.(?![0-9])|\b(?:tetapi|tapi|melainkan)\b',question[:match.start()],flags=re.I)[-1]
        negative=bool(re.search(r'\b(?:selain|kecuali|bukan|tanpa|tidak\s+termasuk|jangan(?:\s+(?:hitung|masukkan|sertakan))?)\b',prefix,re.I))
        if negative and re.search(r'\bsebagai\b',prefix,re.I):continue
        (excluded if negative else positive).add(value)
    return positive,excluded


def customer_purchase(question: str) -> bool:
    return bool(re.search(r"\bpembelian\s+(?:oleh|dari)\s+(?:pelanggan|customer)\b|"
                          r"\b(?:pelanggan|customer)\b.{0,45}\b(?:membeli|pembelian)\b|"
                          r"\bpembelian\s+(?:pelanggan|customer)\b", question, re.I))


def purchase_date_basis(question: str) -> str:
    """Business wording is not a physical column-name declaration."""
    matches = list(DATE_BASIS_CUE.finditer(question))
    cue = matches[-1].group(0).lower() if matches else ''
    if 'posting' in cue:
        return 'posting'
    if 'accounting' in cue:
        return 'invoice_accounting'
    if 'pembelian' in cue or re.search(r"\btanggal\s+beli\b", cue):
        return 'purchase'
    return 'invoice'


def purchase_date_column(question: str) -> str | None:
    """Tanpa sebutan dasar tanggal: kolom tanggal pembelian dari katalog (cadangan tglinvoice); sebutan eksplisit
    hanya kandidat lama, dasar lain perlu pemetaan skema/KB."""
    from app.services.kebijakan_tanggal import kolom_tanggal
    if not DATE_BASIS_CUE.search(question or ''):
        return kolom_tanggal('untt_pembelian')
    return {'purchase':'tanggal','invoice':'tglinvoice'}.get(purchase_date_basis(question))


def domain_signal_text(question: str) -> str:
    """Only classification text changes; original intent/filters stay intact.

    'Parts from service invoices' has one fact subject, not two requested
    reports. A coordinating 'and/vs' still declares separate subjects.
    """
    q=question.lower();parts=list(re.finditer(r'\b(?:sparepart|suku\s+cadang|parts?)\b',q))
    if not parts:return q
    if any(not re.search(r'(?:tanpa|kecuali|tidak\s+termasuk)\s*$',q[max(0,m.start()-22):m.start()])
           for m in re.finditer(r'\bjasa\b',q)):return q
    signals=list(q)
    for invoice in re.finditer(r'\b(?:faktur|invoice)\s+(servis|service|bengkel)\b',q):
        preceding=[p for p in parts if 0 <= invoice.start()-p.end() <= 90]
        if not preceding:continue
        between=q[preceding[-1].end():invoice.start()]
        if re.search(r'\b(?:dan|vs|versus|dibandingkan)\b|[,;]',between):continue
        a,b=invoice.span(1);signals[a:b]='_'*(b-a)
    return ''.join(signals)


def invoice_parts_request(question: str) -> bool:
    return domain_signal_text(question) != question.lower()


def _calendar_reference_text(text: str) -> str:
    """Ignore anaphoric diagnostic dates only inside an already explicit scope.

    This is input to the calendar readers, never a replacement for filters_text
    or the Agent prompt. New dates, scope corrections and ambiguous years stay
    untouched. Prefix parsing is non-recursive and preserves gaps.
    """
    from datetime import date, timedelta
    names='januari februari maret april mei juni juli agustus september oktober november desember'.split()
    month=r'(?:'+'|'.join(names)+r')'
    diagnostic=re.compile(r'\b(?:mengapa|kenapa|kok|penyebab|alasan)\b[^.;!?\n]*',re.I)
    result=text
    for match in diagnostic.finditer(text):
        # A later correction is not an explanatory repetition of old scope.
        tail=text[match.start():]
        corrections=re.findall(r'\b(?:ubah|ganti|perluas|tambahkan|sertakan|batasi)\b[^.;!?\n]*',tail,re.I)
        calendar_change=rf'\b(?:{month}|20\d{{2}}|periode|tanggal|rentang|seluruh|(?:tahun|bulan|hari)\s+(?:ini|lalu|depan|berikutnya)|\d+\s+(?:tahun|bulan|hari))\b'
        if (any(re.search(calendar_change,part,re.I) for part in corrections)
                or re.search(r'\b(?:seluruh|semua)\s+(?:(?:tahun|periode)\s+)?(?:20\d{2}|periode)\b',tail,re.I)):
            continue
        clause=match[0]
        if re.search(r'\b(?:sampai|hingga|sejak|mulai|sebelum|sesudah|setelah|rentang)\b',clause,re.I):continue
        prefix=result[:match.start()]
        bound=explicit_date_range(prefix,_read_references=False)
        bounds=[bound] if bound else explicit_month_ranges(prefix,_read_references=False)
        if not bounds:continue
        intervals=[(date.fromisoformat(b['start']),date.fromisoformat(b['end_exclusive'])) for b in bounds]
        tokens=list(re.finditer(rf'\b(?:(\d{{1,2}})\s+)?({month})(?:\s+(\d{{4}}))?\b',clause,re.I))
        iso=list(re.finditer(r'\b\d{4}-\d{1,2}-\d{1,2}\b',clause))
        if not tokens and not iso:continue
        covered_years={str(y) for start,end in intervals for y in range(start.year,(end-timedelta(days=1)).year+1)}
        if set(re.findall(r'\b20\d{2}\b',clause))-covered_years:continue
        valid=True
        for token in tokens:
            if not token[3] and re.match(r'\s+\d{4,}',clause[token.end():]):valid=False;break
            number=names.index(token[2].casefold())+1
            years={year for start,end in intervals for year in range(start.year,(end-timedelta(days=1)).year+1)
                   if date(year,number,1)<end and date(year+(number==12),number%12+1,1)>start}
            if token[3]:years &= {int(token[3])}
            if len(years)!=1:valid=False;break
            if token[1]:
                try:day=date(next(iter(years)),number,int(token[1]))
                except ValueError:valid=False;break
                if not any(start<=day<end for start,end in intervals):valid=False;break
        for token in iso:
            try:day=date(*map(int,token[0].split('-')))
            except ValueError:valid=False;break
            if not any(start<=day<end for start,end in intervals):valid=False;break
        if valid:
            result=result[:match.start()]+' '*(match.end()-match.start())+result[match.end():]
    return result


def explicit_date_range(text: str, *, _read_references=True) -> dict | None:
    """Only explicit, unambiguous calendar bounds; never infer current year."""
    from datetime import date, timedelta
    if _read_references:text=_calendar_reference_text(text)
    months = 'januari februari maret april mei juni juli agustus september oktober november desember'.split()
    month = '(?:'+'|'.join(months)+')'
    separator = r'\s*(?:sampai|hingga|s/d|s\.d\.|–|—|\s-\s)\s*'
    iso = r'20\d{2}-\d{2}-\d{2}'
    named = rf'(?:(\d{{1,2}})\s+)?({month})\s+(20\d{{2}})'
    try:
        match = re.search(rf'\b({iso}){separator}({iso})\b', text, re.I)
        if match:
            start, end = date.fromisoformat(match[1]), date.fromisoformat(match[2]) + timedelta(days=1)
        else:
            month_tokens=list(re.finditer(rf'\b{month}\b',text,re.I))
            shared=re.search(rf'\b(?:(\d{{1,2}})\s+)?({month}){separator}(?:(\d{{1,2}})\s+)?({month})\s+(20\d{{2}})\b',text,re.I)
            if shared:
                if len(month_tokens)!=2:return None
                start_month=months.index(shared[2].casefold())+1
                end_month=months.index(shared[4].casefold())+1
                # A missing start year must not invent a crossing-year range.
                if start_month>end_month:return None
                year=int(shared[5])
                start=date(year,start_month,int(shared[1] or 1))
                end=(date(year,end_month,int(shared[3]))+timedelta(days=1) if shared[3]
                     else date(year+(end_month==12),end_month%12+1,1))
                if end<=start:return None
                return {'start':start.isoformat(),'end_exclusive':end.isoformat()}
            matches = list(re.finditer(rf'\b{named}\b', text, re.I))
            if not matches or len(matches) > 2 or len(month_tokens)!=len(matches):
                return None
            if len(matches) == 2 and not re.fullmatch(separator, text[matches[0].end():matches[1].start()], re.I):
                return None  # Two compared months are not one continuous period.
            first, last = matches[0], matches[-1]
            start = date(int(first[3]), months.index(first[2].casefold()) + 1, int(first[1] or 1))
            end_month = months.index(last[2].casefold()) + 1
            if last[1]:
                end = date(int(last[3]), end_month, int(last[1])) + timedelta(days=1)
            else:
                end = date(int(last[3]) + (end_month == 12), end_month % 12 + 1, 1)
        if end <= start:
            return None
        return {'start': start.isoformat(), 'end_exclusive': end.isoformat()}
    except ValueError:
        return None  # Leave invalid/ambiguous calendar input to AI clarification.


def explicit_month_ranges(text: str, *, _read_references=True) -> list[dict] | None:
    """Explicit named month lists only; ambiguous/incomplete scope stays with AI.

    The existing continuous-range reader deliberately refuses a list. Preserve
    the union here, without depending on optional tool interpretation metadata.
    Do not use a partial match to discard other positive calendar references.
    """
    from datetime import date
    if _read_references:text=_calendar_reference_text(text)
    names='januari februari maret april mei juni juli agustus september oktober november desember'.split()
    month=r'(?:'+'|'.join(names)+r')'
    year=r'20\d{2}'
    join=r'\s*(?:,\s*(?:dan\s+)?|dan\s+)\s*'
    named=month+r'(?:\s+'+year+r')?'
    # Only explicit excluded month lists are removed from positive evidence.
    # Their original text remains in filters_text/negations for the Agent.
    excluded=r'\b(?:bukan|kecuali|selain|tanpa|jangan\s+(?:sertakan|masukkan|tampilkan|ambil))\s+(?:bulan\s+)?'+named+r'(?:'+join+named+r')*\b'
    positive=re.sub(excluded,lambda m:' '*len(m[0]),text,flags=re.I)
    patterns=[month+r'(?:'+join+month+r')+\s+'+year+r'\b',
              month+r'\s+'+year+r'(?:'+join+month+r'\s+'+year+r')+\b']
    candidates=[m for pattern in patterns for m in re.finditer(r'\b'+pattern,positive,re.I)]
    selected=[]
    for candidate in sorted(candidates,key=lambda m:(-(m.end()-m.start()),m.start())):
        if not any(candidate.start()<m.end() and candidate.end()>m.start() for m in selected):selected.append(candidate)
    selected.sort(key=lambda m:m.start())
    if not selected:return None
    if any(not any(m.start()<=token.start()<m.end() for m in selected)
           for token in re.finditer(r'\b'+month+r'\b',positive,re.I)):return None
    if re.search(r'\b\d{4}-\d{1,2}-\d{1,2}\b',positive):return None
    ranges=[];covered_years=set()
    for match in selected:
        prefix=positive[:match.start()]
        if re.search(r'\b\d{1,2}\s*$|\b(?:bukan|tidak)\s+hanya\s*$',prefix,re.I):return None
        periods=list(re.finditer(r'('+month+r')(?:\s+('+year+r'))?',match[0],re.I))
        shared_year=re.search(year+r'\s*$',match[0])[0].strip()
        for token in periods:
            selected_year=int(token[2] or shared_year);number=names.index(token[1].casefold())+1
            covered_years.add(str(selected_year))
            bounds={'start':date(selected_year,number,1).isoformat(),
                    'end_exclusive':date(selected_year+(number==12),number%12+1,1).isoformat()}
            if bounds not in ranges:ranges.append(bounds)
    if set(re.findall(r'\b'+year+r'\b',positive))!=covered_years:return None
    if set(re.findall(r'\b(?:tahun|periode)\s+(\d{4})\b',positive,re.I))-covered_years:return None
    return ranges


def domain_specs(question: str) -> dict:
    """Observable explicit scope, not a replacement for AI clarification."""
    q = question.lower()
    signal=domain_signal_text(question)
    domains = {}
    patterns = {'penjualan':r'\bpenjualan\b', 'pembelian':r'\bpembelian\b',
                # "WO"/"work order" adalah istilah servis paling umum di DMS ini
                # (srvt_wo). Tanpa ini, pertanyaan WO tidak punya domain dan
                # inherit_request tidak bisa mengenali pergantian topik (audit 15121).
                'servis':r'\b(?:servis|service|bengkel|mekanik|teknisi|wo|work\s*orders?)\b', 'part':r'\b(?:sparepart|suku\s+cadang)\b'}
    if invoice_parts_request(q):patterns['part']=r'\b(?:sparepart|suku\s+cadang|parts?)\b'
    years = list(dict.fromkeys(re.findall(r'\b20\d{2}\b', q)))
    named_domains=[name for name,pattern in patterns.items() if re.search(pattern,signal)]
    for name, pattern in patterns.items():
        m = re.search(pattern, signal)
        if not m:
            continue
        next_positions = [n.start() for other,p in patterns.items() if other!=name
                          for n in re.finditer(p, signal) if n.start() > m.start()]
        segment = q[m.start():min(next_positions)] if next_positions else q[m.start():]
        own_years = list(dict.fromkeys(re.findall(r'\b20\d{2}\b', segment)))
        all_time = bool(re.search(r'\b(?:seluruh|semua)\s+periode\b', segment))
        specs = {'periods':[] if all_time else own_years or (years if len(years)==1 or len(named_domains)==1 else []),
                 'all_periods':all_time, 'filters_text':segment}
        specs['period_origin'] = 'current_domain' if own_years or all_time else 'shared'
        bounds = explicit_date_range(segment)
        month_ranges = explicit_month_ranges(segment) if not bounds and not all_time else None
        # A domain explicitly retained by the user is a reference to its own
        # previous scope. It is not an unqualified recipient of another
        # domain's new year/month. Explicit local dates still take precedence.
        retained_scope = not own_years and not all_time and not bounds and bool(re.search(
            r'\b(?:tetap|seperti\s+(?:sebelumnya|semula)|tidak\s+berubah|tanpa\s+perubahan)\b', segment))
        if retained_scope:
            specs.update(periods=[], period_origin='previous_domain')
        if bounds and not all_time:
            specs['date_range'] = bounds
        specs['period_kind']='all_periods' if all_time else 'explicit_years'
        if re.search(r'\b(?:sejak|mulai|dari)\s+(?:tahun\s+)?20\d{2}\b',segment):
            specs['period_kind']='range_from_year'
        if len(specs['periods'])>1:
            specs['period_kind']='comparison_years'
        if month_ranges:
            from app.services.period_scope import set_ranges
            set_ranges(specs,month_ranges)
        if name == 'pembelian':
            if customer_purchase(q):
                specs.update(fact_source='untt_penjualan',date_source='untt_penjualan.tanggal',
                             amount_source='untt_penjualan.hjakhir',meaning='pembelian pelanggan')
            else:
                component = 'hpdpp' if re.search(r'\bdpp\b|sebelum\s+pajak',q) else 'hpppn' if re.search(r'\bppn\b',q) else 'hpunit'
                date_column=purchase_date_column(q)
                specs.update(fact_source='untt_pembelian',date_source='untt_pembelian.'+date_column if date_column else None,
                             requested_date_basis=purchase_date_basis(q),
                             amount_source='untt_pembelian.'+component,meaning='pengadaan dealer')
        elif name == 'penjualan':
            specs.update(fact_source='untt_penjualan',date_source='untt_penjualan.tanggal',amount_source='untt_penjualan.hjakhir')
        elif name == 'servis':
            visits = bool(re.search(r'\bkunjungan\b',q))
            packages=bool(service_interval_selection(q)[0])
            visits=visits or packages and not re.search(r'\b(?:omzet|pendapatan|nilai|faktur|nominal)\b',q)
            specs.update(fact_source='srvt_wo' if visits else 'srvt_faktur',
                         date_source='srvt_wo.tanggal' if visits else 'srvt_faktur.tanggal',
                         amount_source='srvt_faktur.total_jasa' if 'pendapatan jasa' in q else 'srvt_faktur.grandtotal')
            if 'pendapatan jasa' in q and re.search(r'\b(?:mekanik|teknisi|mechanic)\b',q):
                specs.update(fact_source='srvt_fakturdetail',amount_source='srvt_fakturdetail.subtotal',
                             date_source='srvt_faktur.tanggal',component_filter={'srvt_fakturdetail.jenis':3},
                             dimension_source='srvt_fakturdetail.kode_mechanic')
        elif name == 'part' and invoice_parts_request(q):
            specs.update(fact_source='srvt_fakturdetail',date_source='srvt_faktur.tanggal',
                         amount_source='srvt_fakturdetail.subtotal',quantity_source='srvt_fakturdetail.qty',
                         quantity_aggregation='sum',component_filter={'srvt_fakturdetail.jenis':1},
                         dimension_source='srvt_fakturdetail.kode_referensi')
        domains[name] = specs
        specs['source_origin']='kb_default_candidate'
        specs['source_provenance']={key:'kb_default_candidate' for key in ('fact_source','date_source','amount_source') if key in specs}
        if specs.get('fact_source'):
            table=specs['fact_source']
            specs['quantity_source']=specs.get('quantity_source') or table+('.nomor_faktur' if table=='srvt_fakturdetail' else '.nomor')
            specs['metric_sources']={'quantity':{'source':specs['quantity_source'],
                                                'aggregation':specs.get('quantity_aggregation') or ('count_distinct' if table in {'srvt_wo','srvt_fakturdetail'} else 'count')},
                                     'amount':{'source':specs.get('amount_source'),'aggregation':'sum'}}
            for metric in specs['metric_sources'].values():
                metric['date_source']=('srvt_faktur.tanggal' if name=='servis' and metric['source'].startswith('srvt_faktur.') else specs.get('date_source'))
            if name=='pembelian' and not customer_purchase(q):
                for token,column in [('dpp','hpdpp'),('ppn','hpppn')]:
                    if re.search(rf'\b{token}\b',q):
                        specs['metric_sources'][token]={'source':'untt_pembelian.'+column,'aggregation':'sum'}
            specs['date_basis']='explicit' if DATE_BASIS_CUE.search(q) else 'kb_default'
    # A common list attached to one coordinated domain applies to the other
    # unqualified domains too. Distinct explicit scopes and all-time exceptions
    # stay local; never take just the first year of a comparison.
    period_sets={tuple(spec['periods']) for spec in domains.values() if spec['periods']}
    if len(period_sets)==1:
        shared=next(iter(period_sets))
        if len(shared)>1:
            for spec in domains.values():
                if not spec['periods'] and not spec['all_periods'] and spec['period_origin'] != 'previous_domain':
                    spec['periods']=list(shared)
                    spec['period_kind']='comparison_years'
    from app.services.period_scope import scope_ranges,set_ranges
    ranges = {tuple(tuple(sorted(bounds.items())) for bounds in scope_ranges(spec))
              for spec in domains.values() if scope_ranges(spec)}
    if len(ranges) == 1:
        shared_ranges = [dict(bounds) for bounds in next(iter(ranges))]
        for spec in domains.values():
            if not scope_ranges(spec) and spec.get('period_origin') == 'shared' and not spec['all_periods']:
                set_ranges(spec,shared_ranges)
    for spec in domains.values():
        if spec.get('date_range'):
            spec['period_kind'] = 'date_range'
    return domains


# "datanya rill asli?": menanyakan keaslian hasil yang sudah tampil, bukan meminta data baru (audit 19589).
_KEASLIAN = r"(?:asli|riil|rill|real|nyata|dummy|palsu|fiktif|sungguhan|beneran)"
KEASLIAN_DATA = re.compile(
    rf"\b(?:data|angka|hasil)\w*\b.{{0,30}}\b{_KEASLIAN}\b|\b{_KEASLIAN}\b.{{0,30}}\b(?:data|angka|hasil)\w*\b", re.I)


def tanpa_nya(kata: str, kata_dasar: set[str]) -> str:
    """"bulannya" -> "bulan" bila kata dasarnya dikenal; kata lain ("punya") dibiarkan."""
    return kata[:-3] if kata.endswith("nya") and kata[:-3] in kata_dasar else kata


PRESENTATION_AGGREGATION_CUE=re.compile(r'\brata[\s-]+rata\b|\brerata\b|\baverage\b|\bavg\b|\btotal\b|\bjumlahkan\b|\bakumulasi\b',re.I)


def presentation_aggregation(text: str) -> str | None:
    """A display preference from an explicit operator, never an SQL rewrite."""
    choices=[]
    for match in PRESENTATION_AGGREGATION_CUE.finditer(text):
        prefix=text[max(0,match.start()-40):match.start()]
        if re.search(r'\b(?:bukan|jangan|tanpa|tidak\s+(?:mau|usah))\s+(?:gunakan\s+)?$',prefix,re.I):continue
        choices.append('sum' if match[0].casefold() in {'total','jumlahkan','akumulasi'} else 'avg')
    # Multiple operators may describe separate domains/metrics, with no primary.
    return choices[0] if choices and len(set(choices))==1 else None


def unresolved_ranking_metric(question: str) -> bool:
    """'Best' does not identify a business measure, unlike 'most units sold'."""
    return bool(re.search(r"\bterbaik\b", question, re.I) and not re.search(
        r"\b(?:jumlah|total|omzet|pendapatan|jasa|profit|laba|volume|unit|kunjungan|faktur|pekerjaan|rating|kepuasan|nilai|durasi|waktu)\b",
        question, re.I))
