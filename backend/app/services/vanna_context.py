"""Request-scoped metadata and intent. No DB access, replay or AI calls here."""
from __future__ import annotations

import re

from app.services.kamus_nama import kamus_nama
from app.services.result_shape_guard import requested_group_dimensions, requested_comparison_years
from app.services.request_semantics import domain_specs, DATE_BASIS_CUE

PRESENTATION_AGGREGATION_CUE=re.compile(r'\brata[\s-]+rata\b|\brerata\b|\baverage\b|\bavg\b|\btotal\b|\bjumlahkan\b|\bakumulasi\b',re.I)


def result_selection(original,resolved,domains):
    """Explicit row eligibility, separate from dimensions/aggregation."""
    def mode(text):
        if re.search(r'\b(?:jangan|bukan)\s+hanya\s+(?:yang\s+)?berbeda\b|\b(?:sertakan|tampilkan|termasuk)\s+(?:yang\s+)?(?:cocok|sama)\s+juga\b',text,re.I):return 'all_compared'
        if re.search(r'\b(?:hanya\s+(?:yang\s+)?(?:berbeda|tidak cocok)|(?:yang\s+)?berbeda\s+saja)\b',text,re.I):return 'different_only'
        return None
    for text in (original,resolved):
        selected=mode(text)
        if not selected:continue
        local=domain_specs(text)
        names=[name for name,item in local.items() if mode(item.get('filters_text',''))==selected]
        if not names and len(domains)==1:names=list(domains)
        return {'comparison':selected,'domains':names,'origin':'user','source_text':text}
    return None


def request_context(original: str, resolved: str, *, tab_id: str | None = None) -> dict:
    """One observable representation; original text remains the authority."""
    domains=domain_specs(resolved)
    tab_domain={'sub_mobil':'penjualan','unit':'penjualan',
                'sub_pembelian':'pembelian','sub_servis':'servis','service':'servis',
                'part':'part','sub_part':'part'}.get(tab_id)
    if tab_domain and tab_domain not in domains:
        # A splitter can retain "jumlah unit" but remove the word penjualan.
        # The existing tab identity still supplies its known domain, without
        # changing the original question, period or filters supplied by the user.
        domain_word='suku cadang' if tab_domain=='part' else tab_domain
        domains.update(domain_specs(domain_word+' '+resolved))
    return {
        "version": 2, "original_question": original, "resolved_question": resolved,
        "domains": domains, "filters_text": resolved,
        "reference": {"uses_history": resolved != original},
        "tab_id": tab_id, "dimensions": requested_group_dimensions(resolved),
        "negations": [m.group(0) for m in re.finditer(
            r'\b(?:selain|kecuali|tanpa|bukan|jangan)\s+[^;?\n]*',resolved,re.I)],
        "ordering": [m.group(0) for m in re.finditer(
            r'\b(?:urut(?:kan)?|order\s+by)\s+[^;?\n]*',resolved,re.I)],
        "periods": list(dict.fromkeys(re.findall(r"\b20\d{2}\b", resolved))),
        "comparison_periods": requested_comparison_years(resolved),
        "metrics": [word for word in ("kunjungan", "faktur", "omzet", "pendapatan jasa", "unit")
                    if word in resolved.casefold()],
        "constraints_text": resolved,
        "scope_source": "current_message_and_owned_history" if resolved != original else "current_message",
        "requested_count": requested_count(resolved),
        # Salinan yang hanya dari teks: `requested_count` bisa ditimpa interpretasi model, ini tidak.
        "jumlah_ranking_teks": requested_count(resolved),
        "ranking": ranking_context(resolved),
        "presentation_aggregation": presentation_aggregation(resolved),
        "month_window": month_window(resolved),
        "result_selection": result_selection(original,resolved,domains),
        "provenance": {"original": original, "resolved_from": "owned_history" if resolved != original else "current_message"},
        "sort_text": (m.group(0) if (m := re.search(
            r"\b(?:tertinggi|terendah|terbanyak|terlaris|urut\w*)\b", resolved, re.I)) else None),
    }


def presentation_aggregation(text: str) -> str | None:
    """A display preference from an explicit operator, never an SQL rewrite."""
    choices=[]
    for match in PRESENTATION_AGGREGATION_CUE.finditer(text):
        prefix=text[max(0,match.start()-40):match.start()]
        if re.search(r'\b(?:bukan|jangan|tanpa|tidak\s+(?:mau|usah))\s+(?:gunakan\s+)?$',prefix,re.I):continue
        choices.append('sum' if match[0].casefold() in {'total','jumlahkan','akumulasi'} else 'avg')
    # Multiple operators may describe separate domains/metrics, with no primary.
    return choices[0] if choices and len(set(choices))==1 else None


def requested_count(text: str) -> int | None:
    matches=list(re.finditer(
        r'\b(?:top|ambil|pilih|daftar|tampilkan|lihat)\s+(\d+)\b'
        r'|\b(\d+)\s+(?:(?:tipe|model|mobil|pelanggan|mekanik)\s+){0,3}'
        r'(?:terlaku|terlaris|teratas|terbanyak|tertinggi)\b', text, re.I))
    if matches:
        return int(next(g for g in matches[-1].groups() if g))
    # Ranking tunggal tanpa angka: "Bulan apa ... tertinggi", "Tahun berapa ... terbanyak", "Siapa ... paling laku".
    # Dibaca dari teks supaya batas 1 tidak bergantung pada interpretasi model (10 Des 2026: model mengosongkan
    # count dan SQL tanpa LIMIT 1 lolos). "apa saja"/"siapa saja" meminta daftar, bukan satu kelompok.
    if _SATU_KELOMPOK.search(text) and _SUPERLATIF.search(text):
        return 1
    return None


_SATU_KELOMPOK = re.compile(
    r'\b(?:bulan|tahun|hari|minggu|kuartal|tipe|model|mobil|merek|warna|cabang|salesman|sales|mekanik|'
    r'pelanggan|customer|kota|produk|part|sparepart|leasing)\s+(?:apa|berapa|mana)\b(?!\s+saja)'
    r'|\bsiapa\b(?!\s+saja)', re.I)
_PALING = r'\bpaling\s+(?:banyak|besar|tinggi|laku|laris|sedikit|kecil|rendah)\b'
_SUPERLATIF = re.compile(
    r'\b(?:tertinggi|terbesar|terbanyak|terlaku|terlaris|teratas|terendah|terkecil|tersedikit)\b|' + _PALING, re.I)


def month_window(text: str) -> list[int] | None:
    names='januari februari maret april mei juni juli agustus september oktober november desember'.split()
    pattern='|'.join(names)
    matches=list(re.finditer(rf'\b({pattern})\s+(?:sampai|hingga|s/d|s\.d\.|-)\s*({pattern})\b',text,re.I))
    if not matches:return None
    match=matches[-1];return [names.index(match[1].lower())+1,names.index(match[2].lower())+1]


def ranking_context(text: str) -> dict:
    text=re.sub(r'\bmasing[\s-]+masing\b','masing-masing',text,flags=re.I)
    criteria=list(re.finditer(r'\b(?:berdasarkan|menurut)\s+((?:jumlah|volume)(?:\s+\w+)?|nilai|omzet|pendapatan)\b',text,re.I))
    basis=('quantity' if criteria[-1][1].casefold().startswith(('jumlah','volume')) else 'money') if criteria else None
    if basis is None:
        basis="quantity" if re.search(r'\bterlaku\b|\bterlaris\b|\bpaling\s+laku\b',text,re.I) else None
    cohorts=list(re.finditer(r'\b(?:tiap|setiap|masing-masing)\s+(?:per\s+)?(?:tahun|bulan|periode)\b|\b(?:gabungan|kelompok yang sama|tipe yang sama)\b|\b(?:dihitung|hitung|peringkat)\s+terpisah\b',text,re.I))
    cohort=('shared' if re.match(r'(?:gabungan|kelompok yang sama|tipe yang sama)\b',cohorts[-1][0],re.I) else 'per_period') if cohorts else None
    # "Tahun berapa ... tertinggi antara 2019 sampai 2025": yang diperingkat adalah tahunnya sendiri, jadi seluruh
    # rentang adalah satu kumpulan; tidak ada pilihan ranking per periode yang perlu ditanyakan.
    kelompok_periode=bool(re.search(r'\btahun\s+(?:apa|berapa|mana)\b(?!\s+saja)',text,re.I))
    if cohort is None and kelompok_periode:
        cohort='shared'
    directions=list(re.finditer(r'\b(?:terendah|terkecil|tersedikit|tertinggi|terbesar|terbanyak|terlaku|terlaris|teratas)\b',text,re.I))
    directions=directions or list(re.finditer(_PALING,text,re.I))
    direction=('asc' if re.search(r'terendah|terkecil|tersedikit|sedikit|kecil|rendah',directions[-1][0],re.I) else 'desc') if directions else ('desc' if re.search(r'\btop\s+\d+\b',text,re.I) else None)
    other_mentions=list(re.finditer(r'\b(?:other|sisanya|selebihnya)\b',text,re.I))
    include_other=bool(other_mentions)
    if other_mentions:
        last=other_mentions[-1];prefix=re.split(r'[;?.\n]',text[:last.start()])[-1][-80:]
        if re.search(r'\btanpa\s*$|\b(?:jangan|tidak\s+usah|tidak\s+mau)\s+(?:(?:lagi|ada)\s+)?(?:gabungkan|masukkan|sertakan|tampilkan)?\s*(?:kategori\s+)?$',prefix,re.I):include_other=False
    return {"count":requested_count(text),"include_other":include_other,
            "basis": basis, "direction":direction,
            "cohort": cohort, **({"kelompok_periode": True} if kelompok_periode else {})}


def project_request_context(parent: dict, tab_id: str, text: str) -> dict:
    """Split the established contract, never reinterpret a domain's periods."""
    from app.services.period_scope import normalize_context_periods,refresh_period_summary
    result=normalize_context_periods(parent)
    key={'sub_mobil':'penjualan','sub_pembelian':'pembelian','sub_servis':'servis','sub_part':'part'}.get(tab_id)
    result['tab_id']=tab_id
    result['domains']={key:result['domains'][key]} if key in result.get('domains',{}) else domain_specs(text)
    result['resolved_question']=text
    selection=result.get('result_selection')
    if selection and selection.get('domains') and key not in selection['domains']:
        result['result_selection']=None
    return refresh_period_summary(result)


def merge_projected_source_choices(parent: dict, child: dict, tab_id: str) -> None:
    """A domain stream contributes declared source and calendar choices locally."""
    from copy import deepcopy
    key={'sub_mobil':'penjualan','sub_pembelian':'pembelian','sub_servis':'servis','sub_part':'part'}.get(tab_id)
    if not isinstance(child,dict) or key not in parent.get('domains',{}):return
    selected=(child.get('domains') or {}).get(key,{})
    target=parent['domains'][key]
    if selected.get('source_origin')=='vanna_native_tool_declaration':
        for field in ('fact_source','date_source','metric_sources','amount_source','quantity_source',
                      'value_policies','comparison_values','definition_evidence','source_origin','source_provenance'):
            if field in selected:target[field]=deepcopy(selected[field])
    if selected.get('period_origin')=='native_declaration':
        for field in ('periods','period_kind','all_periods','date_range','date_ranges','period_origin'):
            if field in selected:target[field]=deepcopy(selected[field])
            else:target.pop(field,None)
        from app.services.period_scope import refresh_period_summary
        refresh_period_summary(parent)


def explanation_request_context(question: str, evidence: dict, active: dict | None = None) -> dict:
    """Reference a result without replacing its established source choices."""
    from copy import deepcopy
    spec=deepcopy(active) if active else request_context(question,evidence.get('question') or question)
    spec['original_question']=question
    spec.setdefault('reference',{}).update(uses_history=True,operation='explain_previous_result',
                                         query_id=evidence.get('query_id'))
    return spec


def pending_request(history: list[dict]) -> dict | None:
    """Only the last substantive assistant reply may carry a pending question."""
    for entry in reversed(history):
        if entry.get("role") != "assistant":
            continue
        pending = entry.get("pending_clarification")
        if isinstance(pending, dict) and pending.get("original_question"):
            return pending
        # Social messages do not invalidate a clarification; a new result does.
        if entry.get("conversation_kind") in {"greeting", "thanks"}:
            continue
        return None
    return None


def replace_grouping(previous: str) -> str:
    """Remove old grouping clauses while retaining date/filter clauses."""
    bases = [m.group(0) for m in DATE_BASIS_CUE.finditer(previous)]
    criteria = [m.group(0) for m in re.finditer(
        r'\b(?:berdasarkan|menurut)\s+(?:pendapatan\s+jasa|omzet|nilai|jumlah\s+(?:pekerjaan|wo|kunjungan|unit|faktur))\b',previous,re.I)]
    stripped = re.sub(
        r"\b(?:per|tiap|setiap|berdasarkan|menurut|by)\s+(?:tipe\s+mobil|model(?:\s+mobil)?|pelanggan|customer|mekanik|warna|bulan|tahun|hari|minggu|kuartal|semester)\b",
        "", previous, flags=re.I).strip()
    retained=list(dict.fromkeys(bases+criteria))
    return stripped + ("; " + "; ".join(retained) if retained else "")


# Prompt ringkas (ukur_prompt: skema ~10 ribu token per panggilan). Tipe panjang disingkat dan status NULL
# ditulis sebagai tanda; ketiga status tetap dapat dibedakan sebagai fakta, bukan asumsi default.
LEGENDA_KOLOM = "nama:tipe; ? = boleh NULL, ~ = status NULL tidak diketahui, tanpa tanda = NOT NULL"
_TIPE_RINGKAS = {
    "character varying": "varchar", "timestamp without time zone": "timestamp",
    "timestamp with time zone": "timestamptz", "double precision": "float8", "character": "char",
    "time without time zone": "time", "boolean": "bool", "integer": "int",
}


def _kolom_ringkas(c: dict) -> str:
    tipe = str(c.get("data_type") or c.get("type") or "unknown")
    tipe = _TIPE_RINGKAS.get(tipe.lower(), tipe)
    tanda = "" if c.get("nullable") is False else "?" if c.get("nullable") is True else "~"
    return f"{c['name']}:{tipe}{tanda}"


def runtime_kb_items(schema: dict, kb: dict, *, full_schema: dict | None = None,
                     forbidden: list[str] | None = None) -> list[dict]:
    """Build metadata from the same effective schema/merged KB as the verifier.

    Table column snapshots and saved SQL examples are not reused. Tenant notes
    override global notes before this function is called by the application.
    """
    from app.services.database_source import current_source
    source=current_source()
    table_key=lambda value: str(value) if source.exact_tables else str(value).casefold()
    column_key=lambda value: str(value) if source.exact_columns else str(value).casefold()
    excluded={table_key(t) for t in (forbidden or [])}
    tables = {t: info for t, info in (schema.get("tables") or {}).items()
              if table_key(t) not in excluded}
    known = set(((full_schema or schema).get("tables") or {})) | set(forbidden or [])
    columns = {t: {c["name"] for c in info.get("columns", []) if c.get("name")}
               for t, info in tables.items()}
    # Resolve curated metadata against the source's actual name rules. Keep
    # physical names intact and reject ambiguous matches rather than merging
    # same-named objects. This does not activate source-specific metric hints.
    aliases={}
    for table in known:
        info=((full_schema or schema).get('tables') or {}).get(table) or {}
        names={table}
        if info.get('schema') and info.get('name'):
            names.add(info['schema']+'.'+info['name'])
            if info.get('catalog'):names.add(info['catalog']+'.'+info['schema']+'.'+info['name'])
        for name in names:aliases.setdefault(table_key(name),set()).add(table)
    def physical_table(value):
        if not isinstance(value,str) or not value:return None
        matches=aliases.get(table_key(value),set())
        return next(iter(matches)) if len(matches)==1 else None
    def physical_column(table,value):
        if not isinstance(value,str) or not value:return None
        matches=[c for c in columns.get(table,set()) if column_key(c)==column_key(value)]
        return matches[0] if len(matches)==1 else None
    # Nama kanonik yang ditulis aplikasi (mis. untt_penjualan.retur) dipetakan lewat kamus skema efektif
    # (Fase 1.2), sehingga definisi resmi tetap berlaku pada sumber berhuruf campuran. Teks KB tenant tetap
    # memakai aturan huruf sumber di atas: di sumber case-sensitive `sales` bisa objek lain dari `Sales`.
    kamus=kamus_nama(tables)
    def app_table(value):
        return physical_table(value) or kamus.tabel(value)
    def app_column(table,value):
        found=physical_column(table,value)
        return found if found is not None or table not in columns else kamus.kolom(table,value)
    def has_columns(table,required):
        return table in tables and all(app_column(table,col) is not None for col in required)
    def canonical_has(table,required):
        return has_columns(app_table(table),required)
    def physical_tables(*names):
        return [app_table(n) or n for n in names]

    def safe(text):
        if re.match(r"\s*Table\s+", text, re.I):
            return False  # Table dumps in glossary can be stale, too.
        words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text))
        if {table_key(word) for word in words} & ({table_key(t) for t in known}-{table_key(t) for t in tables}):
            return False
        for ref in re.findall(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){1,3}\b", text):
            table,column=ref.rsplit('.',1)
            physical=physical_table(table)
            if physical is not None and (physical not in columns or physical_column(physical,column) is None):
                return False
            if physical is None and len(table) > 2:
                return False
        return True

    items = [{"id": "runtime:rules", "jenis": "aturan_global", "judul": "Aturan makna dan bukti",
        "tabel": [], "selalu": True, "sumber": "application",
        "isi": "Gunakan skema cabang di bawah. Jangan menebak kolom atau relasi. "
        "Kunjungan, faktur dan pendapatan jasa berbeda. Agregasikan fakta sebelum "
        "JOIN satu-ke-banyak agar nominal tidak berlipat. Jangan mengarang penyebab bisnis. "
        "Jika permintaan mencakup seluruh baris induk, pertahankan induk tanpa master/rincian; "
        "INNER JOIN atau filter anak di WHERE dapat menghilangkan induk tersebut. "
        "Agregasikan rincian per kunci induk dahulu dan pertahankan populasi, misalnya dengan LEFT JOIN. "
        "Populasi boleh dibatasi jika pengguna secara eksplisit mensyaratkan rincian/pemetaan yang ada. "
        "Arti nilai ketika rincian tidak ada mengikuti permintaan atau definisi KB: "
        "NULL/tidak tersedia berbeda dari nol. "
        "Pilihan rincian tidak ada=0 hanya berlaku ketika baris rincian tidak ada. "
        "Rincian yang ada tetapi seluruh subtotalNULL tetap menghasilkan SUM NULL, "
        "kecuali ada pilihan eksplisit penggantian nilai NULL. Bedakan keberadaan rincian "
        "melalui kunci/COUNT baris: COALESCE(SUM(subtotal),0) saja juga mengganti nilai "
        "NULL dari rincian yang ada dan dapat menghasilkan selisih palsu. "
        "Jika aturan itu belum jelas untuk perhitungan, "
        "tanyakan pilihan tersebut secara spesifik, jangan menyisipkan COALESCE atau "
        "menghilangkan induk untuk menyembunyikan ketidakjelasan. Header yang NULL tetap "
        "NULL kecuali pengguna/KB menentukan penggantian nilai secara eksplisit. "
        "Jika definisi/ukuran ambigu, tanyakan satu klarifikasi spesifik. "
        "Jika mapping belum tersedia, jelaskan keterbatasan tersebut. "
        "Pertahankan pengecualian, periode per domain, ranking, dan rincian permintaan. "
        "Angka/statistik historis dalam KB bukan bukti hasil query saat ini."}]
    definitions = [
        ("pembelian unit dealer", "untt_pembelian", {"nomor", "tglinvoice", "batal", "hpunit"},
         "Pembelian unit dealer = pengadaan dari pemasok, bukan pembelian pelanggan. "
         "Jumlah transaksi = COUNT(nomor), nilai pembelian tercatat = SUM(hpunit). "
         "DPP = SUM(hpdpp), PPN = SUM(hpppn), jangan mengganti hpunit dengan DPP/PPN. "
         "Dasar periode dan bulan bawaan = untt_pembelian.tglinvoice sesuai KB cabang. "
         "untt_pembelian.tanggal adalah tanggal pembelian, dipakai bila diminta eksplisit. "
         "Jangan COALESCE dua tanggal atau mengganti dasar tanggal pada lanjutan. "
         "Default transaksi valid non-batal dan non-retur. Laporan neto termasuk retur adalah definisi berbeda: "
         "gunakan aturan ledger/KB yang terkonfirmasi, jangan sekadar menjumlah transaksi valid. "
         "Pembelian pelanggan berasal dari penjualan dealer dan relasi pelanggan, bukan untt_pembelian.",
         "Pembelian unit dealer = pengadaan dari pemasok; pembelian pelanggan berasal dari penjualan dealer, bukan "
         "untt_pembelian. DPP = SUM(hpdpp), PPN = SUM(hpppn), jangan mengganti hpunit dengan DPP/PPN. "
         "untt_pembelian.tanggal hanya bila diminta eksplisit; jangan COALESCE dua tanggal. "
         "Laporan neto termasuk retur adalah definisi berbeda dari transaksi valid."),
        ("kunjungan servis", "srvt_wo", {"nomor", "tanggal", "batal"},
         "Kunjungan servis = COUNT(DISTINCT srvt_wo.nomor), tanggal WO srvt_wo.tanggal, WO non-batal.", ""),
        ("faktur dan omzet servis", "srvt_faktur", {"nomor", "tanggal", "batal", "grandtotal"},
         "Jumlah faktur = COUNT(DISTINCT srvt_faktur.nomor). Omzet total servis = SUM(srvt_faktur.grandtotal). "
         "Keduanya memakai tanggal faktur srvt_faktur.tanggal, faktur non-batal. "
         "Omzet total faktur berbeda dari komponen pendapatan jasa.", ""),
        ("pendapatan jasa sebagai komponen", "srvt_faktur", {"total_jasa", "tanggal", "batal"},
         "Jika pengguna secara eksplisit memilih pendapatan jasa sebagai ukuran, gunakan komponen "
         "SUM(srvt_faktur.total_jasa), tanggal faktur, non-batal. Jangan menggantinya dengan grandtotal. "
         "Nilai jasa detail WO srvt_wodetail.jasa adalah sumber/detail berbeda dan bukan total faktur.",
         "Nilai jasa detail WO srvt_wodetail.jasa adalah sumber/detail berbeda dari pendapatan jasa faktur."),
    ]
    # Teks kedua dipakai bila katalog aktif mencakup tabelnya (`saring_kb_tercakup_katalog`): rumus dan syarat
    # valid sudah ada di katalog, jadi hanya nuansa di luar katalog yang tersisa; kosong = item dibuang.
    for label, table, required, text, teks_katalog in definitions:
        actual_table = app_table(table)
        if not has_columns(actual_table, required):
            continue
        text = kamus.fisikkan(text)
        if safe(text):
            items.append({"id": f"definition:{actual_table}:{label}", "jenis": "glosarium",
                "judul": label, "isi": text, "tabel": [actual_table], "sumber": "application_metric_definition",
                "isi_bila_katalog": kamus.fisikkan(teks_katalog)})
    for table,flags in {'untt_penjualan':['batal','retur'],'untt_pembelian':['batal','retur'],
                        'srvt_wo':['batal'],'srvt_faktur':['batal']}.items():
        actual_table=app_table(table)
        available=[app_column(actual_table,flag) for flag in flags
                   if actual_table in tables and app_column(actual_table,flag) is not None]
        if available:
            kalimat=f' Transaksi valid {actual_table} default mengecualikan '+', '.join(available)+'.'
            items[0]['isi'] += kalimat
            items[0].setdefault('kalimat_tabel', {})[actual_table] = kalimat  # dibuang bila katalog mencakupnya
    items[0]['isi'] += ' Permintaan status lain yang eksplisit tetap diikuti tanpa mengubah definisi neto.'
    if (canonical_has('srvt_fakturdetail',{'nomor_faktur','jenis','subtotal','kode_mechanic'})
            and canonical_has('srvt_faktur',{'nomor','tanggal','batal'})):
        items.append({'id':'definition:mechanic_jasa', 'jenis':'glosarium',
            'judul':'Pendapatan jasa per mekanik pada faktur',
            'tabel':physical_tables('srvt_fakturdetail','srvt_faktur')+([app_table('srvm_mechanic')] if app_table('srvm_mechanic') in tables else []),
            'sumber':'verified_reporting_view_mapping',
            'isi':kamus.fisikkan('Pemetaan view laporan menetapkan jasa = subtotal detail faktur jenis=3. '
                  'Untuk pendapatan jasa per mekanik gunakan SUM(srvt_fakturdetail.subtotal) dengan jenis=3, '
                  'kode mekanik detail dan nama master. Jangan SUM total_jasa faktur induk setelah JOIN detail '
                  'karena nominal seluruh faktur akan berulang. Relasi nomor_faktur = nomor faktur, '
                  'periode dari tanggal faktur induk non-batal. Header kode_mechanic yang kosong tidak '
                  'membuktikan penugasan detail mekanik tidak tersedia. Jenis lain merupakan komponen '
                  'berbeda, bukan jasa. Jangan membatasi rincian semua bulan dengan LIMIT 100; gunakan '
                  'cap hasil standar dan ungkapkan bila terpotong.')})
    if canonical_has("srvt_wodetail",{"nama_tasklist","nomor_wo"}):
        items.append({"id":"definition:service_interval", "jenis":"glosarium", "judul":"Klasifikasi servis berkala kilometer",
            "tabel":physical_tables("srvt_wodetail","srvt_wo"), "sumber":"application_metric_definition",
            "isi":"Servis 15K/20K/120K/220K adalah klasifikasi nama_tasklist detail WO, bukan rentang odmeter. "
                  "Hitung COUNT(DISTINCT nomor WO) setelah filter tasklist. Gunakan pencocokan native sumber aktif "
                  "dengan batas angka untuk membedakan 20K dari 120K/220K. Jangan memakai operator regex PostgreSQL pada SQL Server. "
                  "Gunakan CASE atau agregasi bersyarat native terpisah untuk setiap interval yang dibandingkan, "
                  "bukan pengecualian global yang menghilangkan interval lain yang diminta. "
                  "LIKE/ILIKE bukan regex: titik biasa tidak perlu di-escape, misalnya LIKE '%15.000 KM%'. "
                  "Kelas [.] hanya untuk operator regex yang didukung sumber aktif. Pada LIKE/ILIKE "
                  "PostgreSQL, MySQL, MariaDB dan ClickHouse, [.] mencari literal [.] dan bukan titik. "
                  "SQL Server mempunyai kelas karakter pada LIKE; tetap gunakan titik biasa untuk titik "
                  "literal dan operator native SQL Server, bukan ILIKE PostgreSQL. "
                  "Bedakan klasifikasi nama pekerjaan dari pengecualian tingkat WO: membedakan nama "
                  "20K dari 120K/220K tidak menghapus WO yang juga mempunyai pekerjaan lain. "
                  "Jika pengguna meminta WO tanpa pekerjaan paket X, gunakan NOT EXISTS detail paket X "
                  "yang berkorelasi ke nomor WO, bukan NOT LIKE pada satu baris detail. "
                  "Bila tingkat pengecualian belum jelas dari pertanyaan dan KB, minta klarifikasi "
                  "spesifik apakah hanya nama paket atau seluruh WO yang dikecualikan."})
    if canonical_has('srvt_fakturdetail',{'kode_referensi','jenis','subtotal','qty','nomor_faktur'}) and canonical_has('srvt_faktur',{'nomor','tanggal','batal'}):
        items.append({'id':'definition:invoice_parts','jenis':'glosarium','judul':'Identitas dan nilai parts pada faktur servis',
                      'tabel':physical_tables('srvt_fakturdetail','srvt_faktur')+([app_table('srvm_parts')] if app_table('srvm_parts') in tables else []),
                      'sumber':'reviewed_local_reporting_view_mapping',
                      'isi':kamus.fisikkan('Untuk parts pada faktur servis, pemetaan view laporan lokal memakai detail faktur jenis=1, '
                            'kode_referensi sebagai identitas parts, qty sebagai jumlah dan subtotal sebagai DPP. '
                            'Hubungkan nomor_faktur ke srvt_faktur.nomor, tanggal/status dari faktur. '
                            'Detail counter dan detail WO adalah sumber berbeda, bukan pasangan faktur servis. '
                            'Nama master parts membutuhkan kunci cabang/kardinalitas yang sesuai. '
                            'Jika diminta termasuk pajak, bedakan subtotal dan ppnsubtotal sesuai sumber.')})
    if canonical_has('glbm_customer',{'nomor','nama'}):
        items.append({'id':'definition:customer_identity','jenis':'glosarium','judul':'Identitas pelanggan berbeda dari nama',
                      'tabel':physical_tables('glbm_customer'),'sumber':'effective_schema_customer_identity',
                      'isi':'Rincian/ranking customer mempertahankan nomor unik pelanggan dan nama, GROUP BY keduanya. '
                            'Nama dapat sama atau dianonimkan; jangan menggabungkan pelanggan berbeda hanya karena nama sama. '
                            'Hubungkan penjualan melalui SPK sesuai relasi cabang, ranking unit memakai jumlah unit.'})
    if canonical_has('srvt_stockparts',{'stockawal','masuk','keluar','periode','kode_parts'}):
        items.append({'id':'definition:stock_quantity','jenis':'glosarium','judul':'Saldo stok dan jumlah item berbeda',
                      'tabel':physical_tables('srvt_stockparts'),'sumber':'reviewed_local_stock_view_formula',
                      'isi':'Stok adalah saldo fisik stockawal+masuk-keluar, bukan COUNT baris/SKU. '
                            'Daftar stok menampilkan identitas item dan saldo; total stok menjumlah saldo pada satu snapshot. '
                            'Jumlah SKU hanya jika itu yang diminta. Periode terakhir tersedia ditentukan dalam scope '
                            'lokasi/cabang lengkap, tidak menjumlahkan saldo antar-periode.'})
    model_table,type_table=app_table('untm_model'),app_table('untm_tipe')
    if has_columns(type_table,{'kode','nama','kode_model'}) and has_columns(model_table,{'kode','nama'}):
        vehicle_table,sales_table=app_table('untt_datakendaraan'),app_table('untt_penjualan')
        order_table=app_table('untt_pesanankendaraan')
        candidates=[]
        model_source_candidates=[]
        if has_columns(vehicle_table,{'norangka','kode_tipe'}) and has_columns(sales_table,{'norangka'}):
            model_source_candidates.append({'key':'vehicle','table':vehicle_table,'label':'master stok kendaraan ('+vehicle_table+')'})
            candidates.append(f"data kendaraan {vehicle_table}, melalui kolom "
                f"{sales_table}.{app_column(sales_table,'norangka')} dan "
                f"{vehicle_table}.{app_column(vehicle_table,'norangka')}, "
                f"dengan tipe {vehicle_table}.{app_column(vehicle_table,'kode_tipe')}")
        if has_columns(order_table,{'nomor','kode_tipe'}) and has_columns(sales_table,{'nomor_pesanan'}):
            model_source_candidates.append({'key':'order','table':order_table,'label':'tipe dari pesanan transaksi ('+order_table+')'})
            candidates.append(f"pesanan transaksi {order_table}, melalui kolom "
                f"{sales_table}.{app_column(sales_table,'nomor_pesanan')} dan "
                f"{order_table}.{app_column(order_table,'nomor')}, "
                f"dengan tipe {order_table}.{app_column(order_table,'kode_tipe')}")
        coverage_hint = ("Kandidat pemetaan fisik: "+'; '.join(candidates)+'. '
            "Nama kolom dan kecocokan nilai belum mengesahkan relasi bisnis atau keunikan. "
            "Ikuti jalur yang ditentukan KB atau pilihan pengguna dalam percakapan. "
            "Jika sumber tipe/model masih ambigu, ajukan klarifikasi spesifik antara kandidat tersebut; "
            "jangan otomatis memilih master stok atau pesanan sebagai sumber resmi. "
            "Periksa kardinalitas sebelum JOIN; jangan memakai MIN/MAX untuk memilih label yang bertentangan. "
            f"Pada jalur yang telah dipilih, LEFT JOIN dari {sales_table} menjaga penjualan tanpa pemetaan "
            "tetap tercakup sebagai 'Model belum tersedia'. Jangan menghapus atau menggandakan transaksi. "
            "INNER JOIN hanya tepat bila pengguna secara eksplisit memilih pemetaan tersedia."
            if candidates else "")
        model_name=app_column(model_table,'nama')
        model_code=app_column(model_table,'kode')
        type_model=app_column(type_table,'kode_model')
        type_name=app_column(type_table,'nama')
        items.append({"id":"definition:vehicle_model", "jenis":"glosarium", "judul":"Model dan tipe kendaraan berbeda",
            "tabel":[model_table,type_table], "sumber":"application_schema_mapping",
            "kb_review":{"category":"candidate_physical_mapping","business_authority_approved":False},
            "model_source_candidates":model_source_candidates,
            "isi":f"Model kendaraan menampilkan nama master {model_table}.{model_name} "
                  f"dan mempertahankan identitas {model_table}.{model_code} (GROUP BY kode dan nama), "
                  f"dengan relasi {type_table}.{type_model} = {model_table}.{model_code}. Tipe/varian menggunakan "
                  f"kode dan nama {type_table}.{type_name}. Kode {type_model} bukan nama model; "
                  f"kolom model bukan pengganti {model_table}.{model_name}. "
                  "Jika yang diminta model jangan mengganti dengan tipe/varian atau kode teknis saja. "
                  + coverage_hint})
    if canonical_has("untm_warna",{"kode","nama"}) and canonical_has("untt_datakendaraan",{"kode_warna"}):
        items.append({"id":"definition:vehicle_color", "jenis":"glosarium", "judul":"Nama warna kendaraan",
            "tabel":physical_tables("untm_warna","untt_datakendaraan"), "sumber":"application_schema_mapping",
            "isi":kamus.fisikkan("Rincian per warna memakai nama master untm_warna.nama melalui "
                  "untt_datakendaraan.kode_warna = untm_warna.kode. Kode seperti RABLP bukan nama warna. "
                  "Gunakan LEFT JOIN agar warna tanpa pemetaan tetap tercakup sebagai warna belum tersedia. "
                  "Kode warna dapat disertakan tambahan atau bila pengguna meminta kode secara eksplisit.")})
    for table, info in tables.items():
        col_text = ", ".join(_kolom_ringkas(c) for c in info.get("columns", []) if c.get("name"))
        primary_key = info.get('primary_key') or []
        # Effective schema may retain PK metadata after removing private columns.
        # A partial key is neither safe to expose nor proof of uniqueness.
        if not set(primary_key) <= columns.get(table, set()):
            primary_key = []
        key_text = (f"PRIMARY KEY ({', '.join(primary_key)}). "
                    "Subset kolom kunci tidak otomatis unik."
                    if primary_key else "Keunikan kunci belum tersedia dari skema efektif.")
        if 'norangka' in columns.get(table, set()) and primary_key != ['norangka']:
            key_text += " norangka tidak otomatis unik; jaga grain fakta sebelum JOIN master."
        items.append({"id": f"schema:{table}", "jenis": "skema", "judul": table,
            "tabel": [table], "sumber": "effective_schema",
            "isi": f"Table {table} columns ({LEGENDA_KOLOM}): {col_text}\n{key_text}"})
    # Preserve document identity independently of glossary titles/tenant overrides.
    # Only validated, portable global policies from the merge can be mandatory.
    for policy in kb.get('_mandatory_policies') or []:
        items.append({**policy, 'jenis': 'aturan_global', 'judul': policy['policy_key'],
                      'tabel': [], 'selalu': True})
    for i, entry in enumerate(kb.get("glossary") or []):
        if entry.get('_policy_key'):
            continue  # The complete source document is already mandatory above.
        text = str(entry.get("arti") or "")
        if text and safe(text):
            refs = {physical_table(word) for word in re.findall(r"[A-Za-z_]\w*", text)} & set(tables)
            for ref in re.findall(r"\b[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){1,3}\b",text):
                target=physical_table(ref.rsplit('.',1)[0])
                if target in tables:refs.add(target)
            items.append({"id": f"glossary:{i}", "jenis": "glosarium",
                "judul": str(entry.get("istilah") or "Definisi"), "isi": text,
                "tabel": sorted(refs), "sumber": entry.get('sumber') or "merged_tenant_global_kb",
                **({'kb_review': entry['_kb_review']} if entry.get('_kb_review') else {})})
    for key, text in (kb.get("catatan_kolom") or {}).items():
        if "." not in key:  # Old 'Table ... columns' snapshots are superseded.
            continue
        raw_table, column = key.rsplit(".", 1)
        table=physical_table(raw_table)
        if table in tables and physical_column(table,column) is not None and safe(str(text)):
            items.append({"id": f"note:{key}", "jenis": "glosarium", "judul": key,
                "isi": str(text), "tabel": [table], "sumber": "merged_tenant_global_kb"})
    relations = list(kb.get("relasi_tabel") or [])
    for table, info in tables.items():
        for fk in info.get("foreign_keys", []):
            relations.append({"tabel": table, "kolom": fk.get("column"),
                "merujuk_tabel": fk.get("references_table"), "merujuk_kolom": fk.get("references_column")})
    seen = set()
    for rel in relations:
        key = tuple(rel.get(k) for k in ("tabel", "kolom", "merujuk_tabel", "merujuk_kolom"))
        a, ac, b, bc = key
        a,b=physical_table(a),physical_table(b)
        ac,bc=physical_column(a,ac),physical_column(b,bc)
        key=(a,ac,b,bc)
        if key in seen or a not in tables or b not in tables or ac is None or bc is None:
            continue
        seen.add(key)
        items.append({"id": f"relation:{len(seen)}", "jenis": "relasi", "judul": f"{a} → {b}",
            "tabel": [a, b], "isi": f"{a}.{ac} = {b}.{bc}", "sumber": "effective_schema_or_tenant_kb"})
    return items


# Pertanyaan tanpa kata domain. Seleksi atasnya adalah himpunan DASAR tenant:
# item yang dikirim untuk hampir semua pertanyaan (run TST_01: 75 item, 60 ribu
# karakter, termuat utuh pada pertanyaan penjualan, servis, dan master).
PERTANYAAN_DASAR = "Tampilkan data"
PERTANYAAN_DASAR_DOMAIN = (PERTANYAAN_DASAR, "Tampilkan data servis", "Tampilkan data pembelian",
                           "Tampilkan data sparepart", "Tampilkan data pelanggan")


def item_dasar_ids(items: list[dict]) -> set[str]:
    """ID himpunan dasar KB untuk sumber ini, tanpa melihat pertanyaan pengguna.

    Deterministik untuk sumber yang sama, sehingga bagian ini dapat dibagi lintas
    pertanyaan dan lintas domain lewat cache provider. Hanya memengaruhi
    PENGELOMPOKAN penyajian, bukan item mana yang dikirim.
    """
    # Irisan pilihan untuk satu pertanyaan per domain: hanya item yang memang sama di semua domain. Dulu dasar diambil
    # dari PERTANYAAN_DASAR saja, yang jatuh ke domain penjualan bawaan, sehingga skema penjualan ikut "dasar" dan
    # awalan pertanyaan servis/pembelian berbeda setelah deteksi domain tidak lagi menyeret penjualan.
    dasar = None
    for pertanyaan in PERTANYAAN_DASAR_DOMAIN:
        ids = {i["id"] for i in retrieve_runtime_items(items, pertanyaan)}
        dasar = ids if dasar is None else dasar & ids
    return dasar or set()


def retrieve_runtime_items(items: list[dict], question: str, *, search_columns: bool = False,
                           khas_ids: set | None = None) -> list[dict]:
    """Select relevant definitions and their entire schemas, never column slices.

    khas_ids (opsional, diisi in-place): ID item yang terpilih hanya karena kata
    pertanyaan. Item `selalu` dan item pada tabel domain yang terdeteksi bukan
    khas. Dipakai penyusun prompt agar bagian yang sama antar-pertanyaan berada
    di depan; hasil pemilihan dan urutannya tidak berubah.
    """
    from app.services.automotive_thesaurus import deteksi_konteks_domain
    tokens = set(re.findall(r"[a-z_0-9]+", question.casefold())) - {
        "select","from","where","join","group","order","count","sum","distinct",
        "tanggal","nomor","nama","kode","bulan","tahun","filter","kolom","tabel",
        "gunakan","hasil","data","baris","query","sql","dengan","untuk","yang",
        "false","true","batal","retur","berdasarkan","sebagai","wajib","dan","atau",
    }
    tokens = {t for t in tokens if not t.isdigit()}
    # Retrieval is a text search, not SQL name resolution. Match casing here
    # while returning the exact physical identities and all column metadata.
    # Two case-sensitive database objects remain two separate returned items.
    explicit_tables = {str(ref).casefold() for item in items if item['jenis'] == 'skema'
                       for ref in (item.get('tabel') or [])} & tokens
    domain_tables = set()
    for domain in deteksi_konteks_domain(question):
        domain_tables.update(domain.get("primary_tables") or [])
        domain_tables.update(domain.get("related_tables") or [])
    if re.search(r"\b(?:mekanik|teknisi|mechanic)\b", question, re.I):
        domain_tables.update({"srvm_mechanic", "srvt_wodetail", "srvt_wo", "srvt_faktur", "srvt_fakturdetail"})
    if re.search(r"\b(?:salesman|wiraniaga)\b", question, re.I):
        domain_tables.add("untm_salesman")
    column_search = search_columns and bool(re.search(r"\b(?:kolom|column|field)\b", question, re.I))
    # Frekuensi kata pada judul topik kategori: kata yang muncul di banyak
    # topik terlalu umum untuk memilih topik (mis. "unit").
    label_kategori: dict[str, set[str]] = {}
    df_kategori: dict[str, int] = {}
    for item in items:
        if not item.get("kategori_topik"):
            continue
        judul_tokens = set(re.findall(r"[a-z_0-9]+", str(item.get("judul") or "").casefold()))
        label_kategori[item["id"]] = judul_tokens
        for t in judul_tokens:
            df_kategori[t] = df_kategori.get(t, 0) + 1
    selected = []
    khas: set[str] = set()
    for item in items:
        label = set(re.findall(r"[a-z_0-9]+", (item["judul"] + " " + item["isi"]).casefold()))
        score = len({t for t in tokens & label if len(t) >= 3})
        refs = {str(ref).casefold() for ref in (item.get("tabel") or [])}
        if (explicit_tables and refs and not item.get('selalu')
                and not refs & explicit_tables):
            # A physical source explicitly selected by the user outranks
            # generic shared words in unrelated documents (including negation).
            # Filter before document-to-schema closure, not just schema rows.
            # Related documents mentioning the selected source remain intact.
            continue
        if item['jenis'] == 'skema' and explicit_tables and not refs & explicit_tables:
            # A named source is stronger evidence than generic words such as
            # "jasa" in an explicit exclusion. Required relation schemas are
            # included below; do not expand into every matching column.
            continue
        if item["jenis"] == "skema" and not refs & (tokens | domain_tables):
            # Generated SQL instructions mention common column names. They
            # must not retrieve every physical table sharing those columns.
            column_names = set(re.findall(r"\b(\w+):", item["isi"].casefold()))
            if not column_search or not tokens & column_names:
                continue
            score = 2
        if item.get("kategori_topik"):
            # Judul topik memakai bahasa bisnis, bukan nama tabel fisik. Kata
            # yang cocok harus spesifik: kata umum seperti "unit" muncul di
            # banyak topik sehingga tidak boleh menyeret semua topik masuk.
            cocok = {t for t in tokens if t in label_kategori.get(item["id"], set())
                     and df_kategori.get(t, 0) <= 2}
            if cocok:
                selected.append(item)
                khas.add(item["id"])
            continue
        if item.get("selalu") or refs & (tokens | domain_tables) or score >= 2:
            selected.append(item)
            if not (item.get("selalu") or refs & domain_tables):
                khas.add(item["id"])
    required = set().union(*({str(ref).casefold() for ref in (i.get("tabel") or [])} for i in selected)) if selected else set()
    seeds = set(required)
    # Tabel yang dibutuhkan item inti saja; relasi/skema turunan dari item khas
    # ikut khas supaya tidak memutus bagian inti yang dibagi antar-pertanyaan.
    required_inti = {str(ref).casefold() for i in selected if i["id"] not in khas
                     for ref in (i.get("tabel") or [])}
    sudah_dipilih = {i["id"] for i in selected}
    # One adjacency step from requested sources. A customer FK does not make
    # every operational domain relevant. The tool can look up further tables.
    for item in items:
        if item["jenis"] == "relasi" and {str(ref).casefold() for ref in item['tabel']} & seeds:
            selected.append(item)
            required.update(str(ref).casefold() for ref in item['tabel'])
            if (item["id"] not in sudah_dipilih
                    and not {str(ref).casefold() for ref in item['tabel']} & required_inti):
                khas.add(item["id"])
    ids = {i["id"] for i in selected}
    # Relations can match the relevance query and the closure; retain once.
    selected = list({i["id"]: i for i in selected}.values())
    tambahan = [i for i in items if i["jenis"] == "skema"
                and {str(ref).casefold() for ref in i['tabel']} & required and i["id"] not in ids]
    if khas_ids is not None:
        khas_ids.update(khas)
        khas_ids.update(i["id"] for i in tambahan
                        if not {str(ref).casefold() for ref in i['tabel']} & required_inti)
    return selected + tambahan


_KATA_UMUM = {
    "yang", "paling", "para", "dan", "atau", "di", "dari", "untuk", "pada", "dalam",
    "tahun", "bulan", "ini", "itu", "cabang", "data", "total", "semua", "seluruh",
    "per", "bagi", "dengan", "secara", "mana", "siapa", "apa",
}


def subjek_terbaik(question: str) -> set[str]:
    """Kata benda yang dinilai oleh 'terbaik', misalnya 'mekanik' pada
    'mekanik terbaik siapa tahun 2024'.

    Ambil sampai tiga kata tepat sebelum 'terbaik'/'terbagus'/'tertinggi', buang
    kata fungsi dan satuan waktu. Kata benda inilah yang harus muncul di judul
    definisi agar definisi itu dianggap membicarakan subjek yang sama.
    """
    cocok = re.search(r"([\w-]+(?:\s+[\w-]+){0,2})\s+(?:terbaik|terbagus|tertinggi)\b",
                      question or "", re.I)
    if not cocok:
        return set()
    return {k.casefold() for k in re.findall(r"[\w-]+", cocok.group(1))
            if len(k) >= 4 and k.casefold() not in _KATA_UMUM}


def asumsi_peringkat(question: str, spec: dict | None = None) -> dict | None:
    """Peringkat yang dasarnya dipilih sistem, bukan pengguna.

    Mengembalikan {'istilah', 'dasar'} bila pertanyaan memuat "terbaik" tanpa
    menyebut dasarnya. Pertanyaan seperti itu tetap dijawab, jadi dasarnya pasti
    dipilih salah satu pihak: pengguna (bila disebut) atau sistem. Yang kedua
    itulah yang perlu dicatat, baik untuk catatan di jawaban maupun untuk
    memberi tahu admin bahwa definisinya belum ada.

    Deteksinya tidak bergantung pada pengakuan model: dasarnya tidak disebut
    pengguna sementara jawaban peringkat tetap dihasilkan, jadi asumsi pasti
    terjadi. Dasarnya diambil dari `dasar_peringkat`, fungsi yang sama dengan
    penyusun SQL, sehingga catatan tidak pernah menyebut dasar yang berbeda dari
    yang dipakai query. `dasar_sumber` menandai siapa yang memilih: 'diminta',
    'disebut', atau 'sistem'.
    """
    from app.services.conversation_intent import unresolved_ranking_metric
    if not unresolved_ranking_metric(question or ""):
        return None
    subjek = subjek_terbaik(question)
    if not subjek:
        return None
    from app.services.result_semantics import dasar_peringkat
    dasar, sumber = dasar_peringkat(spec, question)
    return {"istilah": " ".join(sorted(subjek, key=len, reverse=True)),
            "dasar": dasar, "dasar_sumber": sumber}


def catatan_asumsi(question: str, spec: dict | None = None, ringkasan: str = "") -> str:
    """Satu kalimat asumsi untuk jawaban, kosong bila tidak ada asumsi.

    Tidak menambah apa pun bila jawaban sudah menyebutnya, supaya kalimat model
    yang wajar tidak diikuti kalimat sistem yang mengulang hal yang sama.
    """
    info = asumsi_peringkat(question, spec)
    if not info:
        return ""
    if re.search(r"\basumsi\b", ringkasan or "", re.I):
        return ""
    dasar = {"quantity": "jumlah terbanyak", "money": "nilai tertinggi"}.get(info["dasar"])
    if not dasar:
        return f"Dihitung dengan asumsi dasar peringkat yang paling wajar untuk {info['istilah']}."
    if info.get("dasar_sumber") == "sistem":
        return (f"Dihitung dengan asumsi {dasar} untuk {info['istilah']} "
                f"karena dasar peringkat tidak disebut.")
    return f"Dihitung dengan asumsi {dasar} untuk {info['istilah']}."


def definisi_untuk_klarifikasi(items: list[dict], question: str, *,
                               maks_item: int = 12,
                               maks_karakter: int = 3000) -> str:
    """Definisi yang sudah disahkan, untuk tahap pemutus "jawab atau tanya".

    Sumbernya `runtime_kb_items` yang sama dengan penyusun SQL, sehingga satu
    definisi tidak bisa berlaku di satu tahap saja. Hanya entri yang sudah
    disahkan yang dianggap mengikat: entri dengan `kb_review
    business_authority_approved = False` adalah kandidat pemetaan fisik, dan
    justru harus tetap boleh ditanyakan — memasukkannya di sini akan mematikan
    klarifikasi yang sah.
    """
    if not items:
        return ""
    terpilih = [i for i in retrieve_runtime_items(items, question)
                if i.get("jenis") == "glosarium"]
    baris, total = [], 0
    for item in terpilih[:maks_item]:
        review = item.get("kb_review") or {}
        if review.get("business_authority_approved") is False:
            continue
        isi = " ".join(str(item.get("isi") or "").split())
        if not isi:
            continue
        judul = str(item.get("judul") or "").strip()
        teks = f"- {judul}: {isi}" if judul else f"- {isi}"
        if total + len(teks) > maks_karakter:
            break
        baris.append(teks)
        total += len(teks)
    return "\n".join(baris)
