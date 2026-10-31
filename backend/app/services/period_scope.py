"""Canonical calendar metadata. No natural-language planning or SQL rewriting."""
from copy import deepcopy
from datetime import date, timedelta
import re


def checked_range(value):
    if not isinstance(value,dict):raise ValueError('Rentang tanggal harus objek')
    try:
        start=date.fromisoformat(value['start'])
        end=date.fromisoformat(value['end_exclusive'])
    except (KeyError,TypeError,ValueError):
        raise ValueError('Gunakan tanggal ISO YYYY-MM-DD pada start/end_exclusive') from None
    if end<=start:raise ValueError('end_exclusive harus sesudah start')
    return {'start':start.isoformat(),'end_exclusive':end.isoformat()}


def label_range(label):
    """Decode explicit native tool labels, not the user's natural language."""
    if not isinstance(label,str):raise ValueError('Label periode harus teks ISO')
    text=label.strip()
    try:
        if re.fullmatch(r'\d{4}',text):
            start=date(int(text),1,1);end=date(start.year+1,1,1)
            unit='year'
        elif re.fullmatch(r'\d{4}-\d{2}',text):
            start=date.fromisoformat(text+'-01')
            end=date(start.year+(start.month==12),start.month%12+1,1)
            unit='month'
        elif re.fullmatch(r'\d{4}-\d{2}-\d{2}',text):
            start=date.fromisoformat(text);end=start+timedelta(days=1)
            unit='day'
        else:raise ValueError()
    except (ValueError,OverflowError):
        raise ValueError('Periode harus tahun YYYY, bulan YYYY-MM, atau hari YYYY-MM-DD yang sah') from None
    return unit,{'start':start.isoformat(),'end_exclusive':end.isoformat()}


def scope_ranges(scope):
    """Read optional old/new metadata without breaking malformed old history."""
    raw=scope.get('date_ranges')
    if not isinstance(raw,list):raw=[scope['date_range']] if isinstance(scope.get('date_range'),dict) else []
    result=[]
    for item in raw:
        try:bounds=checked_range(item)
        except ValueError:continue
        if bounds not in result:result.append(bounds)
    return result


def range_years(ranges):
    return list(dict.fromkeys(str(year) for bounds in ranges
        for year in range(date.fromisoformat(bounds['start']).year,
                          (date.fromisoformat(bounds['end_exclusive'])-timedelta(days=1)).year+1)))


def set_ranges(scope,ranges):
    normalized=[]
    for item in ranges:
        checked=checked_range(item)
        if checked not in normalized:normalized.append(checked)
    scope.pop('date_range',None);scope.pop('date_ranges',None)
    if normalized:
        scope['date_range' if len(normalized)==1 else 'date_ranges']=normalized[0] if len(normalized)==1 else normalized
        scope.update(periods=range_years(normalized),all_periods=False,
                     period_kind='date_range' if len(normalized)==1 else 'comparison_ranges')
    return scope


def apply_period_update(scope,labels=None,ranges=None):
    """Explicit new fields replace themselves; omitted fields retain precision."""
    result=deepcopy(scope)
    if ranges is not None:
        set_ranges(result,ranges)
        if ranges:
            result['period_origin']='native_declaration'
            return result
    if labels is not None:
        labels=list(dict.fromkeys(label.strip() for label in labels))
        decoded=[label_range(label) for label in labels]
        if decoded and any(unit!='year' for unit,_ in decoded):
            set_ranges(result,[bounds for _,bounds in decoded])
        else:
            precise=scope_ranges(result)
            # A year-level declaration must not erase an already precise
            # month/day interval within exactly that same set of years.
            if decoded and precise and set(range_years(precise))==set(labels):
                set_ranges(result,precise)
            else:
                result.pop('date_range',None);result.pop('date_ranges',None)
                result.update(periods=labels,all_periods=not labels,
                              period_kind='comparison_years' if len(labels)>1 else 'single_year' if labels else 'all_periods')
        result['period_origin']='native_declaration'
    elif ranges is not None:
        years=result.get('periods') or []
        result.update(all_periods=not years,period_kind='comparison_years' if len(years)>1 else 'single_year' if years else 'all_periods',
                      period_origin='native_declaration')
    return result


def refresh_period_summary(spec):
    domains=spec.get('domains') or {}
    if not isinstance(domains,dict) or not domains:return spec
    spec['periods']=list(dict.fromkeys(p for d in domains.values() for p in d.get('periods',[])))
    comparisons=[d for d in domains.values() if d.get('period_kind') in {'comparison_years','comparison_ranges'}]
    spec['comparison_periods']=list(dict.fromkeys(p for d in comparisons for p in d.get('periods',[])))
    if len(spec['comparison_periods'])<2:spec['comparison_periods']=[]
    # A formerly common form interval cannot leak into a projected domain or
    # a later correction whose domain scopes have diverged.
    global_ranges=scope_ranges(spec)
    if global_ranges and any(scope_ranges(d)!=global_ranges for d in domains.values()):
        spec.pop('date_range',None);spec.pop('date_ranges',None)
    if any(d.get('period_origin')=='native_declaration' for d in domains.values()):
        # Legacy month_window is global; it cannot override independently
        # declared exact ranges or survive an explicit all-period reset.
        spec.pop('month_window',None)
    return spec


def normalize_context_periods(spec):
    """Normalize a copied legacy contract; stored messages and SQL stay intact."""
    result=deepcopy(spec)
    if not isinstance(result.get('domains'),dict):return result
    for name,domain in (result.get('domains') or {}).items():
        labels=domain.get('periods')
        if not isinstance(labels,list):continue
        if (domain.get('date_range') or domain.get('date_ranges')) and not scope_ranges(domain):continue
        try:
            if domain.get('all_periods') is True:
                updated=apply_period_update(domain,[])
            elif labels:
                updated=apply_period_update(domain,labels)
            elif scope_ranges(domain):
                updated=set_ranges(deepcopy(domain),scope_ranges(domain))
            else:continue
        except (TypeError,ValueError,AttributeError):continue
        if 'period_origin' in domain:updated['period_origin']=domain['period_origin']
        else:updated.pop('period_origin',None)
        result['domains'][name]=updated
    return refresh_period_summary(result)


def scope_range_instruction(scope):
    ranges=scope_ranges(scope)
    if not ranges:return ''
    pieces=['['+r['start']+', '+r['end_exclusive']+')' for r in ranges]
    return ('Cakupan tanggal sumber: '+', '.join(pieces)+'. Awal inklusif, akhir eksklusif. '
            'Hanya rentang tersebut; jangan mengisi celah di antaranya atau memperluas ke tahun penuh. '
            +('Pertahankan tiap rentang sebagai periode yang dibandingkan, kecuali pengguna meminta total gabungan. '
              'Rentang yang beririsan tidak boleh dijumlahkan sebagai total populasi tanpa menghilangkan tumpang tindih. ' if len(ranges)>1 else ''))


def period_title(title,scope):
    ranges=scope_ranges(scope)
    years=scope.get('periods') or []
    years=[str(v) for v in years if re.fullmatch(r'\d{4}',str(v))]
    if not ranges and not years and not scope.get('all_periods'):return title
    base=re.sub(r'\s*\[\d{4}-\d{2}-\d{2} s\.d\. sebelum [^\]]+\]\s*$','',title)
    base=re.sub(r'\s*\((?:seluruh periode|\d{4}(?:,\s*\d{4})*)\)\s*$','',base)
    if ranges:return base+' ['+'; '.join(r['start']+' s.d. sebelum '+r['end_exclusive'] for r in ranges)+']'
    return base+(' (seluruh periode)' if scope.get('all_periods') else ' ('+', '.join(years)+')')
