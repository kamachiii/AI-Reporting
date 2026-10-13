"""Shared business metadata; never generates SQL or accesses a database."""
from __future__ import annotations

import re

DATE_BASIS_CUE = re.compile(
    r"\b(?:berdasarkan|menurut|pakai|gunakan|menggunakan|dengan(?:\s+acuan)?)\s+"
    r"(?:tanggal|tgl)\s+(?:pembelian|beli|invoice(?:\s+accounting)?|posting)\b", re.I)


def customer_purchase(question: str) -> bool:
    return bool(re.search(r"\bpembelian\s+(?:oleh|dari)\s+(?:pelanggan|customer)\b|"
                          r"\b(?:pelanggan|customer)\b.{0,45}\b(?:membeli|pembelian)\b|"
                          r"\bpembelian\s+(?:pelanggan|customer)\b", question, re.I))


def purchase_date_column(question: str) -> str:
    """Invoice date is the existing tenant KB default, never a silent fallback."""
    matches = list(DATE_BASIS_CUE.finditer(question))
    cue = matches[-1].group(0).lower() if matches else ''
    if 'posting' in cue:
        return 'tglposting'
    if 'accounting' in cue:
        return 'tglinvoiceacc'
    if 'pembelian' in cue or re.search(r"\btanggal\s+beli\b", cue):
        return 'tanggal'
    return 'tglinvoice'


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


def domain_specs(question: str) -> dict:
    """Observable explicit scope, not a replacement for AI clarification."""
    q = question.lower()
    signal=domain_signal_text(question)
    domains = {}
    patterns = {'penjualan':r'\bpenjualan\b', 'pembelian':r'\bpembelian\b',
                'servis':r'\b(?:servis|service|bengkel|mekanik|teknisi)\b', 'part':r'\b(?:sparepart|suku\s+cadang)\b'}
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
        specs['period_kind']='all_periods' if all_time else 'explicit_years'
        if re.search(r'\b(?:sejak|mulai|dari)\s+(?:tahun\s+)?20\d{2}\b',segment):
            specs['period_kind']='range_from_year'
        if len(specs['periods'])>1:
            specs['period_kind']='comparison_years'
        if name == 'pembelian':
            if customer_purchase(q):
                specs.update(fact_source='untt_penjualan',date_source='untt_penjualan.tanggal',
                             amount_source='untt_penjualan.hjakhir',meaning='pembelian pelanggan')
            else:
                component = 'hpdpp' if re.search(r'\bdpp\b|sebelum\s+pajak',q) else 'hpppn' if re.search(r'\bppn\b',q) else 'hpunit'
                specs.update(fact_source='untt_pembelian',date_source='untt_pembelian.'+purchase_date_column(q),
                             amount_source='untt_pembelian.'+component,meaning='pengadaan dealer')
        elif name == 'penjualan':
            specs.update(fact_source='untt_penjualan',date_source='untt_penjualan.tanggal',amount_source='untt_penjualan.hjakhir')
        elif name == 'servis':
            visits = bool(re.search(r'\bkunjungan\b',q))
            from app.services.result_shape_guard import _requested_service_intervals
            packages=bool(_requested_service_intervals(q)[0])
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
    return domains
