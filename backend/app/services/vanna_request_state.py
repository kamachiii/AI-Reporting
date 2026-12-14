"""Structured interpretation on existing tools, with partial-update semantics."""
from copy import deepcopy
import json
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field,model_validator,field_validator
from vanna.tools.run_sql import RunSqlToolArgs
from app.services import bagian_jawaban
from app.services.kamus_nama import kamus_nama
from app.services.vanna_context import request_context


class RankingInterpretation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    # Requested rank size is not the 500-row display/execution cap.
    # SQL and export limits are enforced by their existing executors.
    count:int|None=Field(default=None,ge=1)
    basis:Literal['quantity','money']|None=None
    cohort:Literal['shared','per_period']|None=None
    period_unit:Literal['year','month','quarter','week','day']|None=None
    include_other:bool|None=None
    direction:Literal['asc','desc']|None=None


DomainName=Literal['penjualan','pembelian','servis','part']


class MetricSourceInterpretation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source:str|None=None
    sources:list[str]|None=None
    aggregation:str|None=None
    date_source:str|None=None
    definition:str|None=None


class ComparisonValueChoice(BaseModel):
    model_config=ConfigDict(extra='forbid')
    missing_detail:Literal['zero','unavailable']|None=None
    null_header:Literal['preserve','zero']|None=None
    null_comparison:Literal['distinct','exclude']|None=None
    evidence:dict[Literal['missing_detail','null_header','null_comparison'],str]|None=None


class DomainSourceInterpretation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    fact_source:str|None=None
    date_source:str|None=None
    # Complete selected metric map; omission keeps prior choices.
    metric_sources:dict[str,MetricSourceInterpretation]|None=None
    value_policies:dict[str,str]|None=None
    definition_evidence:str|None=None
    comparison_values:ComparisonValueChoice|None=None
    model_source:Literal['order','vehicle']|None=None


class RequestDateRange(BaseModel):
    model_config=ConfigDict(extra='forbid')
    start:str
    end_exclusive:str

    @model_validator(mode='after')
    def validate_bounds(self):
        from app.services.period_scope import checked_range
        checked_range(self.model_dump())
        return self


class RequestInterpretation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    @model_validator(mode='before')
    @classmethod
    def decode_json_object(cls,value):
        # Actual provider transcripts include an object encoded as a JSON string.
        # Decode the transport representation; all fields still validate below.
        if isinstance(value,str):
            value=json.loads(value)
            if not isinstance(value,dict):raise ValueError('request_interpretation harus objek JSON')
        return value
    action:Literal['refine','new_topic']='refine'
    domain:Literal['penjualan','pembelian','servis','part']|None=None
    dimensions:list[str]|None=None
    periods:list[str]|None=Field(default=None,description='Label ISO: tahun YYYY, bulan YYYY-MM, hari YYYY-MM-DD. Omit bila periode tidak berubah; [] hanya untuk seluruh periode.')
    date_ranges:list[RequestDateRange]|None=Field(default=None,description='Rentang sumber eksplisit start inklusif/end_exclusive eksklusif. Beberapa rentang tidak berarti seluruh celah di antaranya.')
    ranking:RankingInterpretation|None=None
    domain_updates:dict[DomainName,DomainSourceInterpretation]|None=None

    @field_validator('periods')
    @classmethod
    def valid_period_labels(cls,value):
        if value is not None:
            from app.services.period_scope import label_range
            for label in value:label_range(label)
        return value


def fisikkan_rujukan_dataset(interpretation, katalog, schema):
    """Ganti rujukan dataset katalog pada request_interpretation dengan tabel/kolom fisik sumbernya.

    Saat katalog runtime aktif model diarahkan menulis `FROM <kode_dataset>`, jadi wajar ia juga menulis
    `faktur_servis_valid.grandtotal` di metadata. Pemeriksaan sumber hanya mengenal nama fisik dan menolaknya (eval
    #699 kasus 86, #721 kasus 88). Rujukan diterjemahkan lewat tabel_sumber dan kolom_fisik dataset; yang tidak bisa
    diterjemahkan dibiarkan apa adanya sehingga tetap ditolak seperti sebelumnya.
    """
    if interpretation is None or not katalog or not interpretation.domain_updates:
        return interpretation
    kamus = kamus_nama(schema)

    def fisik(rujukan, hanya_tabel=False):
        if not isinstance(rujukan, str) or not rujukan.strip():
            return rujukan
        bagian = rujukan.strip().split('.')
        if len(bagian) > 2:
            return rujukan
        ds = katalog.get(bagian[0].lower())
        if ds is None:
            # Nama fisik beda huruf (`srvt_faktur` untuk ClickHouse `SrvT_Faktur`, chat LCL_CH_02 9 Des 2026)
            # disamakan lewat kamus; nama yang tidak ada atau ambigu dibiarkan sehingga tetap ditolak.
            tabel = kamus.tabel(bagian[0])
            if tabel is None:
                return rujukan
            if hanya_tabel or len(bagian) == 1:
                return tabel
            kolom = kamus.kolom(tabel, bagian[1])
            return f'{tabel}.{kolom}' if kolom else rujukan
        # Nama fisik lewat kamus (Fase 1.2) supaya hasilnya cocok dengan sumber case-sensitive.
        sumber = [t for t in (kamus.tabel(n) for n in ds.get('tabel_sumber') or []) if t]
        if hanya_tabel or len(bagian) == 1:
            return sumber[0] if len(sumber) == 1 else rujukan
        peta = ds.get('kolom_fisik') or {}
        kolom = peta.get(bagian[1]) or peta.get(bagian[1].lower()) or bagian[1]
        pemilik = [(t, kamus.kolom(t, kolom)) for t in sumber if kamus.kolom(t, kolom)]
        return f'{pemilik[0][0]}.{pemilik[0][1]}' if len(pemilik) == 1 else rujukan

    domain_baru = {}
    for nama, upd in interpretation.domain_updates.items():
        ubah = {}
        if upd.fact_source:
            ubah['fact_source'] = fisik(upd.fact_source, True)
        if upd.date_source:
            ubah['date_source'] = fisik(upd.date_source)
        if upd.metric_sources:
            ubah['metric_sources'] = {
                k: m.model_copy(update={'source': fisik(m.source) if m.source else m.source,
                                        'date_source': fisik(m.date_source) if m.date_source else m.date_source,
                                        'sources': [fisik(s) for s in m.sources] if m.sources else m.sources})
                for k, m in upd.metric_sources.items()}
        domain_baru[nama] = upd.model_copy(update=ubah)
    return interpretation.model_copy(update={'domain_updates': domain_baru})


def interpretation_source_error(interpretation,schema,kb_forbidden=None):
    """Validate metadata identifiers only; never inspect or rewrite the SQL."""
    if interpretation is None or not interpretation.domain_updates:return None
    def check(reference,table_only=False):
        if not reference:return True
        # Keterangan model setelah nama (`SrvT_StockParts.Periode (snapshot periode YYYYMM)`, LCL_CH_02 #98) bukan
        # bagian identifier; fungsi `SUM(x)` tidak terkena karena butuh spasi sebelum kurung.
        reference=re.sub(r'^([\w."`\[\]]+)\s+\([^()]*\)\s*$',lambda m:m.group(1),reference) if isinstance(reference,str) else reference
        import sqlglot
        from sqlglot import exp,TokenType
        from app.services.database_source import source_from_schema
        from app.services.sql_guard import verify_sql
        dialect=source_from_schema(schema).dialect
        try:
            if any(t.token_type==TokenType.SEMICOLON for t in sqlglot.tokenize(reference,read=dialect)):return False
            node=sqlglot.parse_one(reference,read=dialect,into=exp.Table if table_only else exp.Column)
            if not all(isinstance(p,exp.Identifier) for p in node.parts):return False
            if node.args.get('alias'):return False
            if table_only:
                sql='SELECT 1 FROM '+node.sql(dialect=dialect)
            else:
                if not node.table:return False
                table=exp.Table(this=node.args['table'],db=node.args.get('db'),catalog=node.args.get('catalog'))
                sql='SELECT '+node.sql(dialect=dialect)+' FROM '+table.sql(dialect=dialect)
            return bool(verify_sql(sql,schema,kb_forbidden=kb_forbidden)['ok'])
        except (ValueError,TypeError,AttributeError,sqlglot.errors.ParseError,sqlglot.errors.TokenError):return False  # AttributeError: `SUM(x)` bukan Column
    def ekspresi_ok(reference):
        # Ekspresi katalog (`t.stockawal + t.masuk - t.keluar`, eval #1095): hanya kolom sah, angka, dan + - * /.
        import sqlglot
        from sqlglot import exp
        from app.services.database_source import source_from_schema
        if not isinstance(reference,str) or not reference.strip():return False
        if ',' in reference:  # daftar kolom (`t.a, t.b`, run #1096) = isi `sources`; tiap bagian wajib kolom sah
            bagian=[r.strip() for r in reference.split(',')]
            return len(bagian)>1 and all(bagian) and all(check(r) for r in bagian)
        try:node=sqlglot.parse_one(reference,read=source_from_schema(schema).dialect)
        except (sqlglot.errors.ParseError,sqlglot.errors.TokenError):return False
        boleh=(exp.Column,exp.Identifier,exp.Literal,exp.Paren,exp.Add,exp.Sub,exp.Mul,exp.Div,exp.Neg)
        kolom=list(node.find_all(exp.Column))
        return (not isinstance(node,exp.Column) and bool(kolom) and all(isinstance(n,boleh) for n in node.walk())
                and all(check(k.sql(dialect=source_from_schema(schema).dialect)) for k in kolom))
    for updates in interpretation.domain_updates.values():
        salah=[r for r,t in ((updates.fact_source,True),(updates.date_source,False)) if not check(r,t)]
        if salah:
            return f'Sumber pada request_interpretation tidak tersedia pada skema efektif/izin cabang: {salah[0]!r}. Gunakan nama fisik yang tersedia dari tool KB (tabel sumber katalog, bukan kode dataset), bukan alias SQL atau tebakan.'
        for metric in (updates.metric_sources or {}).values():
            # COUNT(*) counts physical rows, so its source is a table rather
            # than an invented/non-null surrogate column. Column-based COUNT
            # remains valid; SUM/AVG/DISTINCT still require physical columns.
            row_count = str(metric.aggregation or '').strip().casefold() in {'count', 'count_rows', 'row_count', 'count(*)'}
            source_ok = check(metric.source) or (row_count and check(metric.source, True)) or ekspresi_ok(metric.source)
            refs=[metric.date_source]+(metric.sources or [])
            salah=[r for r in ([] if source_ok else [metric.source])+[r for r in refs if not check(r)]]
            if salah:
                return f'Sumber metrik pada request_interpretation tidak tersedia pada skema efektif/izin cabang: {salah[0]!r}. Gunakan kolom fisik yang tersedia dari tool KB (tabel.kolom sumber, bukan kode metrik), bukan alias SQL atau tebakan.'
    return None


class ContextualRunSqlArgs(RunSqlToolArgs):
    result_role:Literal['answer','supporting']|None=Field(default=None,
        description='Field tingkat teratas, sejajar dengan sql, BUKAN di dalam request_interpretation. answer untuk jawaban; supporting untuk pemeriksaan tambahan.')
    request_interpretation:RequestInterpretation|None=Field(default=None,
        description='Opsional: hanya perubahan konteks atau sumber baru yang belum terikat. sql/result_role bukan bagian objek ini.')
    bagian:int|None=bagian_jawaban.bidang_bagian()
    rencana_bagian:list[str]=bagian_jawaban.bidang_rencana()



# Field yang salah tempat dan punya arti (result_role, sql) tetap ditolak supaya model memindahkannya.
_FIELD_SALAH_TEMPAT = frozenset({'sql', 'result_role'})


def buang_field_interpretasi_asing(arguments):
    """Buang field tingkat atas request_interpretation yang tidak dikenali schema run_sql.

    Metadata tidak mengubah SQL; menolak seluruh panggilan hanya karena field tambahan (mis. `metrics`, 68 kali dalam
    audit 14 hari) memaksa putaran ulang dan pada run_sql paralel bisa menghilangkan satu tahun perbandingan (eval
    asap #617 kasus 85). Hanya tingkat atas yang dibersihkan; isi bertingkat (domain_updates, metric_sources) tetap
    divalidasi ketat. Mengembalikan (argumen, daftar field yang dibuang).
    """
    if not isinstance(arguments, dict):
        return arguments, []
    interpretasi = arguments.get('request_interpretation')
    if isinstance(interpretasi, str):  # transkrip provider kadang mengirim objek sebagai teks JSON
        try:
            interpretasi = json.loads(interpretasi)
        except ValueError:
            return arguments, []
    if not isinstance(interpretasi, dict):
        return arguments, []
    dikenal = set(RequestInterpretation.model_fields)
    asing = [k for k in interpretasi if k not in dikenal and k not in _FIELD_SALAH_TEMPAT]
    if not asing:
        return arguments, []
    bersih = {k: v for k, v in interpretasi.items() if k not in asing}
    return {**arguments, 'request_interpretation': bersih}, asing


def explicit_comparison_values(question):
    """Unambiguous user instructions; absence of a choice has no default."""
    result={};text=question or ''
    for detail in re.finditer(r'\b(?:(?:rincian|detail)(?:\s+jasa)?(?:\s+yang)?\s+(?:tidak\s+ada|kosong)|tanpa\s+(?:rincian|detail)(?:\s+jasa)?)\b[^.;\n]{0,80}?\b(?:dianggap|anggap|perlakukan|jadikan)\b[^.;,\n]{0,30}?\b(0|nol|NULL|tidak tersedia)\b',text,re.I):
        if not re.search(r'\b(?:jangan|bukan|tidak boleh)\b',text[max(0,detail.start()-35):detail.start()],re.I):
            result['missing_detail']='zero' if detail[1].casefold() in {'0','nol'} else 'unavailable'
    patterns=[('null_header','preserve',r'\bheader\s+NULL\s+(?:tetap|dipertahankan(?:\s+sebagai)?)\s+NULL\b'),
              ('null_header','zero',r'\bheader\s+NULL\s+(?:dianggap|ubah\s+menjadi|jadikan)\s+(?:0|nol)\b'),
              ('null_comparison','distinct',r'\bNULL\s+(?:dianggap\s+)?berbeda\s+(?:dari|dengan)\s+(?:nilai\s+)?(?:bukan[- ]NULL|non[- ]NULL)'),
              ('null_comparison','exclude',r'\b(?:abaikan|keluarkan)\s+(?:perbandingan|baris)\s+(?:yang\s+)?(?:melibatkan|dengan)\s+NULL\b')]
    ordered=sorted((match.start(),key,value) for key,value,pattern in patterns for match in re.finditer(pattern,text,re.I))
    for _,key,value in ordered:result[key]=value
    return result


def comparison_choice_error(spec,question,*,schema=None):
    """Known input ambiguity, independent of SQL or result-shape validation."""
    text=(spec or {}).get('resolved_question') or question
    if not (re.search(r'\bheader\b',text,re.I) and re.search(r'\b(?:rincian|detail)\b',text,re.I)
            and re.search(r'\b(?:bandingkan|selisih|berbeda|rekonsiliasi|konsistensi)\b',text,re.I)
            and re.search(r'\b(?:tanpa\s+(?:rincian|detail)|(?:rincian|detail)(?:\s+jasa)?\s+(?:tidak\s+ada|kosong)|(?:seluruh|semua)\s+faktur)\b',text,re.I)):
        return None
    domains=(spec or {}).get('domains') or {}
    if not isinstance(domains,dict):return None
    known=explicit_comparison_values(text+' '+question)
    for name,domain in domains.items():
        choices={**known,**(domain.get('comparison_values') or {}),**explicit_comparison_values(question)}
        measures=domain.get('metric_sources') or {}
        def nonnull_refs(label):
            refs=[item.get('source') for key,item in measures.items() if re.search(label,key,re.I)
                  and isinstance(item,dict) and item.get('source')]
            if not refs:return False
            for reference in refs:
                parts=reference.split('.')
                if len(parts)!=2:return False
                kamus=kamus_nama(schema)
                nama_kolom=kamus.kolom(parts[0],parts[1])
                columns=(kamus.info(parts[0]) or {}).get('columns') or []
                column=next((c for c in columns if nama_kolom and c.get('name')==nama_kolom),{})
                if column.get('nullable') is not False:return False
            return True
        header_nonnull=nonnull_refs('header')
        detail_nonnull=nonnull_refs('detail|rincian')
        required=['missing_detail']
        if not header_nonnull:required.append('null_header')
        if not header_nonnull or not detail_nonnull or choices.get('missing_detail')=='unavailable':required.append('null_comparison')
        missing=[key for key in required if not choices.get(key)]
        if missing:
            return ('Perlakuan nilai tidak tersedia pada perbandingan header/rincian belum dipilih pengguna: '
                    +', '.join(missing)+'. Gunakan respond_to_conversation kind clarification dengan '
                    f'clarification_slot domains.{name}.comparison_values. Susun satu pertanyaan spesifik '
                    'tentang pilihan yang belum ada: rincian tidak ada=0 atau tidak tersedia; header NULL '
                    'tetap NULL atau dianggap0; NULL dibanding nilai bukan-NULL dianggap berbeda atau '
                    'dikeluarkan dari perbandingan. Simpan jawaban pengguna melalui '
                    'request_interpretation.domain_updates.'+name+'.comparison_values. '
                    'Jangan memilih sendiri atau mengulang pilihan yang sudah diketahui.')
    return None


def unresolved_choice(spec,question,*,schema=None,runtime_kb=None):
    """Missing user choices that must be asked, independent of SQL/result checks.

    Ranking basis is deliberately not here: an undefined "best" is answered with
    the most reasonable default and the basis stated in the answer, because
    blocking the request costs the user a round trip for a choice they often
    cannot make. What remains are choices whose wrong guess is invisible in the
    result: unavailable-value handling on reconciliation and the return date
    basis of a net report.
    """
    ranking=(spec or {}).get('ranking') or {}
    if ranking.get('count') and len((spec or {}).get('comparison_periods') or [])>1 and not ranking.get('cohort'):
        return 'Pemilihan kelompok ranking lintas periode belum ditentukan pengguna. Gunakan respond_to_conversation kind clarification dengan clarification_slot ranking.cohort: apakah top N dipilih dari gabungan periode atau terpisah di setiap periode? Pilihan yang sudah ada di riwayat tidak ditanyakan ulang.'
    from app.services.model_source_choice import model_source_choice_error
    return (comparison_choice_error(spec,question,schema=schema)
            or model_source_choice_error(spec,question,runtime_kb))


def unresolved_choice_for_run(spec, question, pending, interpretation,*,choice_question=None,schema=None,runtime_kb=None):
    """Do not trust an AI-chosen slot unless it answers a stored user prompt."""
    candidate = apply_pending_choice(spec, pending, interpretation,question=choice_question or question)
    with_sources=apply_confirmed_interpretation(candidate,interpretation,choice_question or question,pending)
    # Metadata sources can explain physical nullability. Ranking choices still
    # require the user's pending reply, never an unsolicited model default.
    with_sources['ranking']=candidate.get('ranking') or {}
    return unresolved_choice(with_sources, question,schema=schema,runtime_kb=runtime_kb)


def apply_pending_choice(spec,pending,interpretation,*,question=None):
    """A native tool may resolve a user's free-form clarification reply."""
    from app.services.model_source_choice import confirmed_model_source
    spec=confirmed_model_source(spec,question,pending)
    if not pending or interpretation is None:
        return spec
    slot=pending.get('slot') or ''
    for name,updates in (interpretation.domain_updates or {}).items():
        if slot==f'domains.{name}.comparison_values' and updates.comparison_values is not None:
            result=deepcopy(spec or {})
            domain=result.setdefault('domains',{}).setdefault(name,{})
            proposed=updates.comparison_values.model_dump(exclude_none=True)
            evidence=proposed.pop('evidence',{})
            choices=explicit_comparison_values(question)
            normalized=' '.join((question or '').casefold().split())
            patterns={'missing_detail':r'\b(?:rincian|detail)\b',
                      'null_header':r'\bheader\b.*\b(?:NULL|kosong)\b',
                      'null_comparison':r'\b(?:banding|perbandingan|berbeda|abaikan|keluarkan)\b.*\bNULL\b|\bNULL\b.*\b(?:berbeda|banding|perbandingan)\b'}
            asked=[key for key,pattern in patterns.items() if re.search(pattern,pending.get('question') or '',re.I)]
            for key,value in proposed.items():
                quote=' '.join(str(evidence.get(key) or '').casefold().split())
                # Quote evidence names the answered concept in the current user
                # message. A quote about detail cannot approve header defaults.
                if quote and quote in normalized and re.search(patterns[key],quote,re.I):
                    choices.setdefault(key,value)
                elif asked==[key] and re.fullmatch(r'(?:ya\s+)?(?:nol|0|NULL|tetap NULL|tidak tersedia)',normalized,re.I):
                    mapping={'nol':'zero','0':'zero','null':'unavailable' if key=='missing_detail' else 'preserve',
                             'tetap null':'preserve','tidak tersedia':'unavailable'}
                    selected=mapping.get(re.sub(r'^ya\s+','',normalized))
                    if selected==value:choices.setdefault(key,value)
            domain['comparison_values']={**domain.get('comparison_values',{}),**choices}
            return result
    if interpretation.ranking is None:return spec
    chosen=interpretation.ranking.model_dump(exclude_none=True)
    # A choice may fill the missing criterion/cohort, never erase other slots.
    choices={key:value for key,value in chosen.items() if key in {'basis','cohort','period_unit'}}
    if not choices:return spec
    result=deepcopy(spec or {})
    result['ranking']={**result.get('ranking',{}),**choices}
    return result


def apply_confirmed_interpretation(spec,interpretation,question,pending):
    """Source declarations do not approve unmentioned business value choices."""
    result=apply_interpretation(spec,interpretation)
    fresh=interpretation is not None and interpretation.action=='new_topic'
    established=apply_pending_choice({} if fresh else spec,None if fresh else pending,interpretation,question=question)
    known=explicit_comparison_values(question)
    for name,domain in result.get('domains',{}).items():
        choices={**(established.get('domains',{}).get(name,{}).get('comparison_values') or {}),**known}
        if choices:domain['comparison_values']=choices
        else:domain.pop('comparison_values',None)
        # A native declaration may describe a source, but cannot invent consent.
        confirmed=established.get('domains',{}).get(name,{})
        for field in ('model_source','model_source_origin','model_source_evidence'):
            if field in confirmed:domain[field]=confirmed[field]
            else:domain.pop(field,None)
    from app.services.model_source_choice import confirmed_model_source
    return confirmed_model_source(result,question,None if fresh else pending)


def apply_interpretation(spec,interpretation):
    """AI declares changes; omitted fields preserve the active request."""
    if interpretation is None:return spec
    values=interpretation.model_dump(exclude_none=True)
    result=deepcopy(spec)
    if values.get('action')=='new_topic':
        original=spec.get('original_question') or spec.get('resolved_question') or ''
        result=request_context(original,original)
        # A new topic drops inherited scope, but keeps this invocation's confirmed form.
        from app.services.chat_deadline import request_state
        current_scope=(request_state.get() or {}).get('template_scope')
        if current_scope:
            from app.services.template_scope import apply_scope
            result=apply_scope(result,current_scope)
    if values.get('domain'):
        from app.services.request_semantics import domain_specs
        name=values['domain']
        if name not in result.get('domains',{}):
            result['domains']=domain_specs(('suku cadang' if name=='part' else name)+' '+result.get('resolved_question',''))
            for domain in result['domains'].values():domain['periods']=result.get('periods',[])
    if 'periods' in values or 'date_ranges' in values:
        from app.services.period_scope import apply_period_update,refresh_period_summary
        targets=result.get('domains',{})
        if values.get('domain') in targets:
            targets={values['domain']:targets[values['domain']]}
        for name,domain in list(targets.items()):
            result['domains'][name]=apply_period_update(domain,values.get('periods'),values.get('date_ranges'))
        if not targets:result=apply_period_update(result,values.get('periods'),values.get('date_ranges'))
        refresh_period_summary(result)
    if 'dimensions' in values:result['dimensions']=values['dimensions']
    if 'ranking' in values:
        result['ranking']={**result.get('ranking',{}),**values['ranking']}
        if 'count' in values['ranking']:result['requested_count']=values['ranking']['count']
    for name,updates in values.get('domain_updates',{}).items():
        if not updates:continue
        if name not in result.get('domains',{}):
            from app.services.request_semantics import domain_specs
            seed=domain_specs(('suku cadang' if name=='part' else name)+' '+result.get('resolved_question',''))
            result.setdefault('domains',{})[name]=seed[name]
        domain=result['domains'][name]
        previous_date=domain.get('date_source')
        domain.update(updates)
        if 'date_source' in updates and 'metric_sources' not in updates:
            for metric in domain.get('metric_sources',{}).values():
                if metric.get('date_source')==previous_date:
                    metric['date_source']=updates['date_source']
        if 'metric_sources' in updates:
            domain['amount_source']=(updates['metric_sources'].get('amount') or {}).get('source')
            domain['quantity_source']=(updates['metric_sources'].get('quantity') or {}).get('source')
        if 'comparison_values' in updates:
            domain['comparison_values']={**spec.get('domains',{}).get(name,{}).get('comparison_values',{}),
                                         **{key:value for key,value in updates['comparison_values'].items() if key!='evidence'}}
        provenance=domain.setdefault('source_provenance',{})
        for field in updates:provenance[field]='vanna_native_tool_declaration'
        if 'metric_sources' in updates:
            provenance.update(amount_source='vanna_native_tool_declaration',quantity_source='vanna_native_tool_declaration')
        domain['source_origin']='vanna_native_tool_declaration'
    result['interpretation_source']='vanna_native_tool'
    if result.get('template_scope'):
        from app.services.chat_deadline import request_state
        current_form=(request_state.get() or {}).get('template_scope')
        if not current_form and ('periods' in values or 'date_ranges' in values):
            # A confirmed template constrains its invocation, not every later
            # calendar correction. Domain contracts now contain the new scope.
            result.pop('template_scope',None)
            (result.get('provenance') or {}).pop('template_scope',None)
            return result
        if not (request_state.get() or {}).get('template_scope') and 'dimensions' in values:
            # A later Agent declaration can change the grain, preserving the
            # previously confirmed date interval. The form is not a permanent constraint.
            scope=deepcopy(result['template_scope'])
            temporal=set(values['dimensions']) & {'day','month','year'}
            scope['grain']=next(iter(temporal)) if len(temporal)==1 else 'question'
            result['template_scope']=scope
        from app.services.template_scope import apply_scope
        result=apply_scope(result,result['template_scope'])
    return result


def inherit_request(spec,previous,question):
    """Missing legacy parser fields never erase established semantics."""
    import re
    if not previous:return spec
    from app.services.period_scope import normalize_context_periods,refresh_period_summary
    previous=normalize_context_periods(previous)
    explicit=spec.get('domains') or {}
    old=previous.get('domains') or {}
    correction = bool(re.search(r'\b(?:ubah|ganti|koreksi|tetap|rincikan|pecah)\b', question, re.I))
    partial_correction = correction and bool(explicit) and set(explicit) < set(old)
    new_topic=bool(re.search(r'\b(?:lupakan|ganti\s+topik)\b',question,re.I)
                   or explicit and set(explicit)!=set(old) and not partial_correction)
    if new_topic:return spec
    if (explicit and spec.get('resolved_question')==spec.get('original_question')
            and not correction and not any(d.get('period_origin')=='previous_domain' for d in explicit.values())
            and not re.search(r'\b(?:sisanya|other|nya)\b',question,re.I)):return spec
    result=deepcopy(spec)
    if partial_correction:
        result['domains'] = {**deepcopy(old), **deepcopy(explicit)}
    if (explicit_comparison_values(question) and previous.get('resolved_question')
            and not re.search(r'\b(?:lupakan|ganti\s+topik)\b',question,re.I)):
        result['resolved_question']=previous['resolved_question']+'\nKoreksi perlakuan nilai pengguna: '+question
        result['filters_text']=result['resolved_question']
        result['constraints_text']=result['resolved_question']
    for field in ('domains','periods','comparison_periods','metrics'):
        if not result.get(field):result[field]=deepcopy(previous.get(field) or ([] if field!='domains' else {}))
    for name,domain in result.get('domains',{}).items():
        prior=(previous.get('domains') or {}).get(name,{})
        if prior.get('model_source_origin')=='user':
            for field in ('model_source','model_source_origin','model_source_evidence'):
                if field in prior:domain[field]=deepcopy(prior[field])
        # An explicit dimension/domain mention does not supply a new period.
        # Keep each domain's scope rather than copying the global year list.
        if not domain.get('periods') and not domain.get('all_periods') and not domain.get('date_range') and not domain.get('date_ranges'):
            for field in ('periods', 'period_kind', 'all_periods', 'date_range','date_ranges'):
                if field in prior:
                    domain[field] = deepcopy(prior[field])
        if prior.get('source_origin')=='vanna_native_tool_declaration':
            declared={key for key,value in (prior.get('source_provenance') or {}).items()
                      if value=='vanna_native_tool_declaration'}
            if not declared:declared={'fact_source','metric_sources','amount_source','quantity_source','value_policies','definition_evidence','date_source','comparison_values'}
            for field in declared-{'date_source'} | {'source_origin','source_provenance'}:
                if field in prior:domain[field]=deepcopy(prior[field])
            from app.services.request_semantics import DATE_BASIS_CUE
            if not DATE_BASIS_CUE.search(question) and 'date_source' in declared and 'date_source' in prior:
                domain['date_source']=prior['date_source']
            if not DATE_BASIS_CUE.search(question) and prior.get('requested_date_basis'):
                domain['requested_date_basis']=prior['requested_date_basis']
            if DATE_BASIS_CUE.search(question):
                # The calculation may stay the same while its date basis is
                # changed. Do not carry the previous date inside each metric.
                for metric in domain.get('metric_sources',{}).values():
                    if metric.get('date_source')==prior.get('date_source'):
                        metric['date_source']=domain.get('date_source')
                domain.setdefault('source_provenance',{})['date_source']='kb_default_candidate'
    inherited_scope=previous.get('template_scope')
    changed_period=bool(re.search(r'\b20\d{2}\b|\b(?:hari ini|bulan ini|tahun ini|tahun lalu|bulan lalu|seluruh periode|semua periode|rentang)\b',question,re.I))
    if inherited_scope and not changed_period and not result.get('template_scope'):
        inherited_scope=deepcopy(inherited_scope)
        for cue,grain in ((r'per\s*hari','day'),(r'per\s*bulan','month'),(r'per\s*tahun','year')):
            if re.search(cue,question,re.I): inherited_scope['grain']=grain
        from app.services.template_scope import apply_scope
        result=apply_scope(result,inherited_scope)
    # A calendar correction already supplies its new per-domain bounds above.
    # Releasing an old form must not erase those bounds or unaffected domains.
    from app.services.request_semantics import presentation_aggregation,PRESENTATION_AGGREGATION_CUE
    mentioned=presentation_aggregation(question)
    if PRESENTATION_AGGREGATION_CUE.search(question):result['presentation_aggregation']=mentioned
    elif not result.get('presentation_aggregation'):result['presentation_aggregation']=previous.get('presentation_aggregation')
    ranking=deepcopy(previous.get('ranking') or {})
    for field,value in (spec.get('ranking') or {}).items():
        if field=='include_other':
            if re.search(r'\b(?:other|sisanya|selebihnya)\b',question,re.I):ranking[field]=value
        elif value is not None:ranking[field]=value
    # A display grain is independent of the period used to choose ranked groups.
    if not re.search(r'\b(?:ranking|peringkat|teratas|top|terlaris|gabungan|terpisah|masing[\s-]+masing|tiap|setiap)\b',question,re.I):
        for key in ('cohort','period_unit'):
            if (previous.get('ranking') or {}).get(key):ranking[key]=previous['ranking'][key]
    result['ranking']=ranking
    # Asal batas ranking: diwarisi (pertanyaan ini tidak menyebut ranking/jumlah)
    # atau dari pertanyaan ini. Verifier memakainya untuk memberi tahu model
    # bahwa batas itu warisan dan dapat dilepas dengan action new_topic bila
    # pertanyaan bukan lanjutan ranking tersebut (audit 15121).
    own_count=(spec.get('ranking') or {}).get('count') or spec.get('requested_count')
    inherited_count=ranking.get('count') or (None if spec.get('requested_count') else previous.get('requested_count'))
    if inherited_count and not own_count:result['ranking_origin']='inherited'
    else:result.pop('ranking_origin',None)
    if not result.get('requested_count'):result['requested_count']=previous.get('requested_count')
    if not result.get('dimensions'):result['dimensions']=deepcopy(previous.get('dimensions') or [])
    if not result.get('result_selection'):result['result_selection']=deepcopy(previous.get('result_selection'))
    result['reference']['uses_history']=True
    return refresh_period_summary(result)


NATIVE_INTERPRETATION_INSTRUCTION='''
Riwayat ini adalah percakapan yang dipilih pengguna, dengan konteks tersimpan.
Pada run_sql, sql dan result_role adalah field tingkat teratas yang sejajar
dengan request_interpretation, bukan berada di dalamnya. Tulis sql lebih dulu.
request_interpretation menyatakan perubahan pemahaman: domain, periode, dimensi
hasil, ranking atau sumber baru yang memang dipilih. Jangan menyalin seluruh
active_request pada setiap panggilan. Bagian yang tidak berubah boleh dihilangkan.
Jika sumber belum terikat/source_origin masih kb_default_candidate, nyatakan
sumber yang dipilih melalui domain_updates untuk domain tersebut. Gunakan ID
KB pada definition_evidence, bukan menyalin ulang dokumen ke setiap metrik.
Metadata tidak mengganti SQL. Jangan mengirim sql atau result_role di dalamnya.
requested_date_basis adalah istilah bisnis, bukan nama kolom fisik. date_source
yang belum terikat berarti parser belum memilih sumber, bukan bukti bahwa kolom
yang dibutuhkan tidak tersedia. Nama bisnis tidak harus sama dengan nama kolom:
gunakan pemetaan KB tenant dan skema efektif, lalu nyatakan date_source fisiknya.
Jangan mengarang nama kolom dari label tanggal. Minta klarifikasi hanya bila
pemetaan belum dapat ditentukan dari KB dan percakapan, bukan karena ejaannya berbeda.
periods memakai tahun YYYY, bulan YYYY-MM, atau hari YYYY-MM-DD. Untuk rentang
lain gunakan date_ranges dengan start inklusif/end_exclusive eksklusif. Beberapa
rentang adalah cakupan terpisah, jangan mengisi celah di antaranya. Pilih domain
agar perubahan periode tidak memengaruhi domain lain. Field periode yang tidak
berubah dihilangkan; periods=[] hanya untuk seluruh periode, bukan modifier
perbulan/permodel. Jika pergantian tahun masih ambigu antara bulan yang sama
dan seluruh tahun, tanyakan pilihan spesifik sebelum query. Rincian waktu
berbeda dari cakupan tanggal dan tidak menghapus batas yang sudah diketahui.
Gunakan domain_updates untuk menyimpan sumber/definisi yang benar-benar dipilih
dalam domain itu: fact_source, date_source, metric_sources, value_policies dan
definition_evidence (kutipan pilihan pengguna atau ID/sumber KB yang dipakai).
metric_sources adalah peta seluruh metrik yang dipilih; tiap metrik memakai
source (tabel.kolom fisik) atau sources untuk perhitungan beberapa sumber,
untuk COUNT(*) sumber boleh nama tabel fisik dengan aggregation count; jangan
mengarang kolom pengganti untuk hitungan baris. COUNT(kolom) dan COUNT DISTINCT
tetap menunjuk kolom yang dihitung, bukan dianggap setara dengan COUNT(*).
aggregation dan definition bila perlu. Beberapa metrik header/rincian/selisih
tetap berbeda; jangan menggantinya dengan satu ukuran amount/grandtotal.
value_policies menyimpan pilihan yang memang diketahui, misalnya perlakuan
rincian tidak ada/header NULL. Jangan mengisi pilihan yang belum ditentukan.
Skema NOT NULL adalah bukti bahwa nilai pada baris sumber tidak NULL. Jangan
menanyakan pilihan header NULL yang tidak mungkin pada sumber itu. LEFT JOIN
yang tidak mendapat rincian masih dapat menghasilkan nilai tidak tersedia;
hal itu berbeda dari NULL di kolom fisik. SUM atas populasi kosong juga dapat
NULL meskipun kolom NOT NULL. Bedakan sumber fisik dan hasil ekspresi tersebut.
Untuk rekonsiliasi header/rincian yang mencakup nilai tidak tersedia, simpan
pilihan pengguna pada domain_updates.<domain>.comparison_values:
missing_detail zero/unavailable, null_header preserve/zero, null_comparison
distinct/exclude. Jangan mengisi slot yang belum dijawab. Jawaban klarifikasi
yang hanya memilih satu slot mempertahankan pilihan lain yang sudah diketahui.
missing_detail=zero hanya mengganti absensi baris rincian. Rincian yang ADA
tetapi seluruh subtotal NULL bukan absensi: SUM atas nilai tersebut tetap NULL
kecuali pengguna/KB memilih penggantian NULL secara eksplisit. Bedakan keberadaan
rincian melalui kunci/COUNT baris saat menghitung; COALESCE(SUM(subtotal),0)
sendiri menyamakan dua keadaan tersebut dan tidak menerapkan pilihan absensi
saja. Pertahankan fakta NULL pada nilai dan selisih, bukan angka nol palsu.
Untuk parafrasa, sertakan comparison_values.evidence berupa peta nama slot ke
kutipan persis dari PESAN PENGGUNA TERBARU yang memilih konsep itu. Kutipan
pilihan rincian tidak ada tidak mengisi perlakuan header/perbandingan NULL.
result_selection adalah syarat baris yang diminta, terpisah dari pengelompokan.
Modifier perbulan/permodel hanya mengubah dimensi, bukan syarat pemilihan hasil.
Jika comparison=different_only, hasil bulanan tetap hanya mencakup perbedaan,
bukan semua bulan dengan jumlah perbedaan nol. Pertahankan syarat pada domain
yang tercantum; jangan menerapkannya ke tab domain lain. Menghapus syarat ini
memerlukan instruksi pengguna yang eksplisit untuk turut menampilkan yang cocok.
source_origin kb_default_candidate berarti kandidat parser, bukan sumber yang
ditetapkan pengguna atau bukti SQL. Definisi pilihan native dipertahankan saat
modifier; field baru hanya mengganti bagian yang disebut. Sumber metadata
harus tersedia dalam skema efektif. Metadata ini tidak mengganti SQL atau
membuktikan kecocokan hasil; SQL tetap dibuat Vanna dan dicatat apa adanya.
Kolom yang tidak diubah diwarisi; topik baru memakai action new_topic.
Untuk "masing masing", "terpisah", "tiap tahun" setelah pertanyaan pilihan
ranking, cohort per_period memilih kelompok DI DALAM tiap tahun. cohort shared
memilih satu daftar dari gabungan periode. Pemisahan tabel saja tidak memilih
cohort. Pisahkan ranking.period_unit dari grain hasil: "perbulan" mengubah
tampilan, tidak menghapus ranking setiap tahun yang telah dipilih.
SQL dan request_interpretation harus menyatakan pilihan yang sama. Untuk ranking
per_period gunakan partisi periode atau pemilihan terpisah yang setara. OTHER
menghitung komplemen kelompok terpilih pada populasi/filter/periode yang sama,
bukan sekadar label. "Tanpa OTHER" menetapkan include_other false.
Kelompok yang tidak masuk ranking pada suatu periode BUKAN transaksi nol.
Jika memakai pivot, nilai untuk kelompok di luar cohort periode harus NULL,
bukan SUM(CASE ... ELSE 0) atau COALESCE 0 pada kolom hasil. Nilainya masuk
OTHER pada periode tersebut bila OTHER diminta. Nol hanya untuk hitungan yang
terbukti nol pada populasi yang diminta. Jangan membuat baris kalender/kelompok
nol hanya agar tabel penuh; lakukan itu hanya jika pengguna meminta periode
tanpa transaksi tetap ditampilkan, dengan status tanpa transaksi yang jelas.
Pada lanjutan perbulan, pilih cohort ranking berdasarkan tahun yang sudah
ditetapkan, lalu tampilkan kelompok/bulan aktual pada cohort tersebut. Jangan
menambahkan OTHER bernilai nol dari bulan yang tidak punya kelompok sisa.
Field parser yang null berarti belum dikenali parser, bukan berarti pengguna
belum memilih. Baca pesan asli dan transcript. Tanyakan hanya informasi yang
benar-benar ambigu; jangan menanyakan pilihan yang sudah dijawab.
'''.strip()
