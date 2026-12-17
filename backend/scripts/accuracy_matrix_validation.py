"""Strict source-oracle comparisons. No AI judge, approximate numbers or dropped rows."""
from collections import Counter
from decimal import Decimal, InvalidOperation
import re

NUMERIC={'jumlah_unit','omzet','jumlah_kunjungan','nilai_pembelian','tahun','bulan',
         'jumlah_anak','nominal','big_number','nomor_angka','hjakhir'}
ALIASES={'jumlah_unit':['jumlah_unit','unit_terjual','total_unit'],
         'omzet':['omzet','total_omzet','nilai_penjualan'],
         'nilai_pembelian':['nilai_pembelian','total_pembelian'],
         'jumlah_kunjungan':['jumlah_kunjungan','jumlah_wo','total_wo','kunjungan',
                             'kunjungan_wo_servis_valid','jumlah_kunjungan_servis']}
MONTHS='januari februari maret april mei juni juli agustus september oktober november desember'.split()


def metric_alias(expected, provided):
    if provided.casefold() in {a.casefold() for a in ALIASES.get(expected,[expected])}:
        return True
    if expected=='jumlah_kunjungan':
        words=provided.casefold().split('_')
        vocabulary={'jumlah','total','count','kunjungan','wo','servis','service','valid'}
        # Bounded visit terminology, not fuzzy string similarity. Detail,
        # invoice, amount and AVG words must never become visit aliases.
        return (all(word in vocabulary for word in words)
                and ('kunjungan' in words or 'wo' in words and any(
                    word in words for word in ['jumlah','total','count'])))
    return False


def canonical(value,column,*,year=None):
    if value is None:return None
    if column=='bulan' and isinstance(value,str):
        text=value.casefold().strip()
        for i,month in enumerate(MONTHS,1):
            if re.fullmatch(month+r'(?:\s+20\d{2})?',text):
                suffix=text.split()
                if len(suffix)==2 and year is not None and int(suffix[1])!=int(year):
                    raise AssertionError('Month label has a different year')
                return Decimal(i)
        if re.fullmatch(r'20\d{2}-\d{2}(?:-01)?(?:T00:00:00(?:Z|[+]00:00)?)?',text,re.I):
            if year is not None and int(text[:4])!=int(year):raise AssertionError('Month date has a different year')
            return Decimal(text[5:7])
    if column in NUMERIC:
        if isinstance(value,bool):raise AssertionError('Boolean substituted for a numeric metric')
        try:
            number=Decimal(str(value))
        except (InvalidOperation,ValueError) as exc:raise AssertionError(f'Non-numeric value in {column}: {value!r}') from exc
        if not number.is_finite():raise AssertionError('Non-finite numeric result')
        return number
    return value


def compare_table(actual,reference):
    expected=reference.get('result')
    assert reference.get('verdict',{}).get('ok') and expected is not None,'Source oracle is not verified'
    assert not expected.get('truncated'),'Source oracle itself is truncated'
    assert not actual.get('is_partial') and not actual.get('truncated') and not actual.get('is_truncated'),'Partial/truncated response'
    columns=expected['columns'];provided=actual.get('columns') or []
    lower={c.casefold():c for c in provided}
    assert len(lower)==len(provided),'Duplicate output column names'
    mapping={c:next((p for p in provided if metric_alias(c,p)),None) for c in columns}
    assert all(mapping.values()),f'Missing requested columns: expected={columns}, actual={provided}'
    extras=[c for c in provided if c not in mapping.values()]
    if extras:
        # A single proven source year may be a context column on a total.
        # Never infer it from the answer's title, rows or self-declared metadata.
        from app.services.summary_evidence import _sql_period_years
        years=_sql_period_years(reference.get('sql') or '')
        assert len(years)==1 and len(extras)==1 and extras[0].casefold() in {'tahun','year'},f'Unexpected/missing dimensions: {provided}'
        for row in actual.get('rows') or []:
            record=dict(zip(provided,row,strict=False)) if isinstance(row,(list,tuple)) else row
            if isinstance(row,(list,tuple)):assert len(row)==len(provided),'Row shape differs from columns'
            assert canonical(record[extras[0]],'tahun')==Decimal(years[0]),'Context year differs from the source oracle'
    assert len(provided)==len(columns)+len(extras),f'Unexpected/missing dimensions: {provided}'
    def rows(values,names,expected_names=False):
        output=[]
        for row in values:
            record=dict(zip(names,row,strict=False)) if isinstance(row,(list,tuple)) else row
            if isinstance(row,(list,tuple)):assert len(row)==len(names),'Row shape differs from columns'
            selected={c:record[c if expected_names else mapping[c]] for c in columns}
            output.append(tuple(canonical(selected[c],c,year=selected.get('tahun')) for c in columns))
        return Counter(output)
    wanted=rows(expected['rows'],columns,True)
    received=rows(actual.get('rows') or [],provided)
    assert received==wanted,f'Rows/groups differ: missing={list((wanted-received).elements())[:8]}, extra={list((received-wanted).elements())[:8]}'
    return {'row_count':len(expected['rows']),'columns':columns,'all_groups_match':True}


def compare_response(body,refs):
    assert not body.get('is_partial'),'Requested domains are incomplete'
    tabs=body.get('tabs') or []
    if set(refs)=={'120K','220K'}:
        expected={'verdict':{'ok':True},'result':{'columns':['paket','jumlah_kunjungan'],
            'rows':[[key,ref['result']['rows'][0][0]] for key,ref in refs.items()]}}
        value=body if body.get('columns') else next((t for t in tabs if 'paket' in (t.get('columns') or [])),{})
        value={**value,'rows':[list(r) for r in value.get('rows',[])]}
        index=(value.get('columns') or []).index('paket')
        for row in value['rows']:
            digits=re.sub(r'\D','',str(row[index]))
            if digits=='120000':digits='120'
            if digits=='220000':digits='220'
            row[index]=digits+'K'
        return {'result':compare_table(value,expected)}
    if set(refs)=={'result'}:
        if body.get('columns'):value=body
        else:
            assert len(tabs)==1,f'Expected one result, got {len(tabs)} tabs'
            value=tabs[0]
        return {'result':compare_table(value,refs['result'])}
    indexed={t.get('id'):t for t in tabs}
    assert set(indexed)==set(refs),f'Missing/extra domains: expected={list(refs)}, actual={list(indexed)}'
    return {key:compare_table(indexed[key],ref) for key,ref in refs.items()}
