"""Request-scoped metadata and intent. No DB access, replay or AI calls here."""
from __future__ import annotations

import re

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
    return int(next(g for g in matches[-1].groups() if g)) if matches else None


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
    directions=list(re.finditer(r'\b(?:terendah|terkecil|tersedikit|tertinggi|terbesar|terbanyak|terlaku|terlaris|teratas)\b',text,re.I))
    direction=('asc' if directions[-1][0].casefold() in {'terendah','terkecil','tersedikit'} else 'desc') if directions else ('desc' if re.search(r'\btop\s+\d+\b',text,re.I) else None)
    other_mentions=list(re.finditer(r'\b(?:other|sisanya|selebihnya)\b',text,re.I))
    include_other=bool(other_mentions)
    if other_mentions:
        last=other_mentions[-1];prefix=re.split(r'[;?.\n]',text[:last.start()])[-1][-80:]
        if re.search(r'\btanpa\s*$|\b(?:jangan|tidak\s+usah|tidak\s+mau)\s+(?:(?:lagi|ada)\s+)?(?:gabungkan|masukkan|sertakan|tampilkan)?\s*(?:kategori\s+)?$',prefix,re.I):include_other=False
    return {"count":requested_count(text),"include_other":include_other,
            "basis": basis, "direction":direction,
            "cohort": cohort}


def project_request_context(parent: dict, tab_id: str, text: str) -> dict:
    """Split the established contract, never reinterpret a domain's periods."""
    from copy import deepcopy
    result=deepcopy(parent)
    key={'sub_mobil':'penjualan','sub_pembelian':'pembelian','sub_servis':'servis','sub_part':'part'}.get(tab_id)
    result['tab_id']=tab_id
    result['domains']={key:result['domains'][key]} if key in result.get('domains',{}) else domain_specs(text)
    result['resolved_question']=text
    selection=result.get('result_selection')
    if selection and selection.get('domains') and key not in selection['domains']:
        result['result_selection']=None
    result['periods']=list(dict.fromkeys(y for d in result['domains'].values() for y in d.get('periods',[])))
    return result


def merge_projected_source_choices(parent: dict, child: dict, tab_id: str) -> None:
    """A completed domain stream contributes only its declared source choices."""
    from copy import deepcopy
    key={'sub_mobil':'penjualan','sub_pembelian':'pembelian','sub_servis':'servis','sub_part':'part'}.get(tab_id)
    if not isinstance(child,dict) or key not in parent.get('domains',{}):return
    selected=(child.get('domains') or {}).get(key,{})
    if selected.get('source_origin')!='vanna_native_tool_declaration':return
    target=parent['domains'][key]
    for field in ('fact_source','date_source','metric_sources','amount_source','quantity_source',
                  'value_policies','comparison_values','definition_evidence','source_origin','source_provenance'):
        if field in selected:target[field]=deepcopy(selected[field])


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


def runtime_kb_items(schema: dict, kb: dict, *, full_schema: dict | None = None,
                     forbidden: list[str] | None = None) -> list[dict]:
    """Build metadata from the same effective schema/merged KB as the verifier.

    Table column snapshots and saved SQL examples are not reused. Tenant notes
    override global notes before this function is called by the application.
    """
    tables = {t: info for t, info in (schema.get("tables") or {}).items()
              if t not in (forbidden or [])}
    known = set(((full_schema or schema).get("tables") or {})) | set(forbidden or [])
    columns = {t: {c["name"] for c in info.get("columns", []) if c.get("name")}
               for t, info in tables.items()}

    def safe(text):
        if re.match(r"\s*Table\s+", text, re.I):
            return False  # Table dumps in glossary can be stale, too.
        words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text))
        if (words & known) - set(tables):
            return False
        for table, column in re.findall(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b", text):
            if table in known and (table not in columns or column not in columns[table]):
                return False
            if table not in known and len(table) > 2:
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
         "Pembelian pelanggan berasal dari penjualan dealer dan relasi pelanggan, bukan untt_pembelian."),
        ("kunjungan servis", "srvt_wo", {"nomor", "tanggal", "batal"},
         "Kunjungan servis = COUNT(DISTINCT srvt_wo.nomor), tanggal WO srvt_wo.tanggal, WO non-batal."),
        ("faktur dan omzet servis", "srvt_faktur", {"nomor", "tanggal", "batal", "grandtotal"},
         "Jumlah faktur = COUNT(DISTINCT srvt_faktur.nomor). Omzet total servis = SUM(srvt_faktur.grandtotal). "
         "Keduanya memakai tanggal faktur srvt_faktur.tanggal, faktur non-batal. "
         "Omzet total faktur berbeda dari komponen pendapatan jasa."),
        ("pendapatan jasa sebagai komponen", "srvt_faktur", {"total_jasa", "tanggal", "batal"},
         "Jika pengguna secara eksplisit memilih pendapatan jasa sebagai ukuran, gunakan komponen "
         "SUM(srvt_faktur.total_jasa), tanggal faktur, non-batal. Jangan menggantinya dengan grandtotal. "
         "Nilai jasa detail WO srvt_wodetail.jasa adalah sumber/detail berbeda dan bukan total faktur."),
    ]
    for label, table, required, text in definitions:
        if required <= columns.get(table, set()) and safe(text):
            items.append({"id": f"definition:{table}:{label}", "jenis": "glosarium",
                "judul": label, "isi": text, "tabel": [table], "sumber": "application_metric_definition"})
    for table,flags in {'untt_penjualan':['batal','retur'],'untt_pembelian':['batal','retur'],
                        'srvt_wo':['batal'],'srvt_faktur':['batal']}.items():
        available=[flag for flag in flags if flag in columns.get(table,set())]
        if available:
            items[0]['isi'] += f' Transaksi valid {table} default mengecualikan '+', '.join(available)+'.'
    items[0]['isi'] += ' Permintaan status lain yang eksplisit tetap diikuti tanpa mengubah definisi neto.'
    if ({'nomor_faktur','jenis','subtotal','kode_mechanic'} <= columns.get('srvt_fakturdetail',set())
            and {'nomor','tanggal','batal'} <= columns.get('srvt_faktur',set())):
        items.append({'id':'definition:mechanic_jasa', 'jenis':'glosarium',
            'judul':'Pendapatan jasa per mekanik pada faktur',
            'tabel':['srvt_fakturdetail','srvt_faktur']+(['srvm_mechanic'] if 'srvm_mechanic' in tables else []),
            'sumber':'verified_reporting_view_mapping',
            'isi':'Pemetaan view laporan menetapkan jasa = subtotal detail faktur jenis=3. '
                  'Untuk pendapatan jasa per mekanik gunakan SUM(srvt_fakturdetail.subtotal) dengan jenis=3, '
                  'kode mekanik detail dan nama master. Jangan SUM total_jasa faktur induk setelah JOIN detail '
                  'karena nominal seluruh faktur akan berulang. Relasi nomor_faktur = nomor faktur, '
                  'periode dari tanggal faktur induk non-batal. Header kode_mechanic yang kosong tidak '
                  'membuktikan penugasan detail mekanik tidak tersedia. Jenis lain merupakan komponen '
                  'berbeda, bukan jasa. Jangan membatasi rincian semua bulan dengan LIMIT 100; gunakan '
                  'cap hasil standar dan ungkapkan bila terpotong.'})
    if {"nama_tasklist","nomor_wo"} <= columns.get("srvt_wodetail", set()):
        items.append({"id":"definition:service_interval", "jenis":"glosarium", "judul":"Klasifikasi servis berkala kilometer",
            "tabel":["srvt_wodetail","srvt_wo"], "sumber":"application_metric_definition",
            "isi":"Servis 15K/20K/120K/220K adalah klasifikasi nama_tasklist detail WO, bukan rentang odmeter. "
                  "Hitung COUNT(DISTINCT nomor WO) setelah filter tasklist. Regex PostgreSQL dengan batas angka "
                  "misalnya nama_tasklist ~* '(^|[[:space:](])20([.]000|000|k)([^0-9]|$)' "
                  "membedakan 20K dari 120K/220K. Gunakan CASE/FILTER terpisah untuk setiap interval yang dibandingkan, "
                  "bukan pengecualian global yang menghilangkan interval lain yang diminta. "
                  "Kelas [.] menghindari kesalahan escaping titik di JSON tool. "
                  "Untuk 'selain/kecuali paket X', gunakan NOT EXISTS detail paket X yang berkorelasi "
                  "ke nomor WO, bukan NOT LIKE pada satu baris detail karena WO mempunyai banyak detail."})
    if {'kode_referensi','jenis','subtotal','qty','nomor_faktur'} <= columns.get('srvt_fakturdetail',set()) and {'nomor','tanggal','batal'} <= columns.get('srvt_faktur',set()):
        items.append({'id':'definition:invoice_parts','jenis':'glosarium','judul':'Identitas dan nilai parts pada faktur servis',
                      'tabel':['srvt_fakturdetail','srvt_faktur']+(['srvm_parts'] if 'srvm_parts' in tables else []),
                      'sumber':'reviewed_local_reporting_view_mapping',
                      'isi':'Untuk parts pada faktur servis, pemetaan view laporan lokal memakai detail faktur jenis=1, '
                            'kode_referensi sebagai identitas parts, qty sebagai jumlah dan subtotal sebagai DPP. '
                            'Hubungkan nomor_faktur ke srvt_faktur.nomor, tanggal/status dari faktur. '
                            'Detail counter dan detail WO adalah sumber berbeda, bukan pasangan faktur servis. '
                            'Nama master parts membutuhkan kunci cabang/kardinalitas yang sesuai. '
                            'Jika diminta termasuk pajak, bedakan subtotal dan ppnsubtotal sesuai sumber.'})
    if {'nomor','nama'} <= columns.get('glbm_customer',set()):
        items.append({'id':'definition:customer_identity','jenis':'glosarium','judul':'Identitas pelanggan berbeda dari nama',
                      'tabel':['glbm_customer'],'sumber':'effective_schema_customer_identity',
                      'isi':'Rincian/ranking customer mempertahankan nomor unik pelanggan dan nama, GROUP BY keduanya. '
                            'Nama dapat sama atau dianonimkan; jangan menggabungkan pelanggan berbeda hanya karena nama sama. '
                            'Hubungkan penjualan melalui SPK sesuai relasi cabang, ranking unit memakai jumlah unit.'})
    if {'stockawal','masuk','keluar','periode','kode_parts'} <= columns.get('srvt_stockparts',set()):
        items.append({'id':'definition:stock_quantity','jenis':'glosarium','judul':'Saldo stok dan jumlah item berbeda',
                      'tabel':['srvt_stockparts'],'sumber':'reviewed_local_stock_view_formula',
                      'isi':'Stok adalah saldo fisik stockawal+masuk-keluar, bukan COUNT baris/SKU. '
                            'Daftar stok menampilkan identitas item dan saldo; total stok menjumlah saldo pada satu snapshot. '
                            'Jumlah SKU hanya jika itu yang diminta. Periode terakhir tersedia ditentukan dalam scope '
                            'lokasi/cabang lengkap, tidak menjumlahkan saldo antar-periode.'})
    if {"kode", "nama", "kode_model"} <= columns.get("untm_tipe", set()) and {"kode", "nama"} <= columns.get("untm_model", set()):
        coverage_hint = ("Untuk rincian seluruh penjualan gunakan LEFT JOIN dari untt_penjualan ke kendaraan, "
                        "tipe dan model agar transaksi tanpa pemetaan tetap tercakup. Kelompokkan nama kosong "
                        "sebagai 'Model belum tersedia', bukan menghapus transaksi tersebut. "
                        "INNER JOIN hanya tepat untuk cakupan yang secara eksplisit memilih pemetaan tersedia."
                        if {"norangka", "kode_tipe"} <= columns.get("untt_datakendaraan", set())
                        and "norangka" in columns.get("untt_penjualan", set()) else "")
        items.append({"id":"definition:vehicle_model", "jenis":"glosarium", "judul":"Model dan tipe kendaraan berbeda",
            "tabel":["untm_model","untm_tipe"], "sumber":"application_schema_mapping",
            "isi":"Model mobil menggunakan kode dan nama master untm_model (GROUP BY kode dan nama), "
                  "dengan relasi untm_tipe.kode_model = untm_model.kode. Tipe/varian menggunakan "
                  "kode dan nama untm_tipe. Kolom untm_model.model bukan pengganti untm_model.nama. "
                  "Jika yang diminta model jangan mengganti dengan tipe/varian atau kode teknis saja. "
                  + coverage_hint})
    if {"kode", "nama"} <= columns.get("untm_warna", set()) and "kode_warna" in columns.get("untt_datakendaraan", set()):
        items.append({"id":"definition:vehicle_color", "jenis":"glosarium", "judul":"Nama warna kendaraan",
            "tabel":["untm_warna","untt_datakendaraan"], "sumber":"application_schema_mapping",
            "isi":"Rincian per warna memakai nama master untm_warna.nama melalui "
                  "untt_datakendaraan.kode_warna = untm_warna.kode. Kode seperti RABLP bukan nama warna. "
                  "Gunakan LEFT JOIN agar warna tanpa pemetaan tetap tercakup sebagai warna belum tersedia. "
                  "Kode warna dapat disertakan tambahan atau bila pengguna meminta kode secara eksplisit."})
    for table, info in tables.items():
        col_text = ", ".join(f"{c['name']}:{c.get('data_type') or c.get('type') or 'unknown'} "
                             +('NOT NULL' if c.get('nullable') is False else 'NULLABLE' if c.get('nullable') is True else 'NULLABILITY UNKNOWN')
                             for c in info.get("columns", []) if c.get("name"))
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
            "isi": f"Table {table} columns: {col_text}\n{key_text}"})
    for i, entry in enumerate(kb.get("glossary") or []):
        text = str(entry.get("arti") or "")
        if text and safe(text):
            refs = sorted(set(re.findall(r"[A-Za-z_]\w*", text)) & set(tables))
            items.append({"id": f"glossary:{i}", "jenis": "glosarium",
                "judul": str(entry.get("istilah") or "Definisi"), "isi": text,
                "tabel": refs, "sumber": entry.get('sumber') or "merged_tenant_global_kb",
                **({'kb_review': entry['_kb_review']} if entry.get('_kb_review') else {})})
    for key, text in (kb.get("catatan_kolom") or {}).items():
        if "." not in key:  # Old 'Table ... columns' snapshots are superseded.
            continue
        table, column = key.split(".", 1)
        if column in columns.get(table, set()) and safe(str(text)):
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
        if key in seen or ac not in columns.get(a, set()) or bc not in columns.get(b, set()):
            continue
        seen.add(key)
        items.append({"id": f"relation:{len(seen)}", "jenis": "relasi", "judul": f"{a} → {b}",
            "tabel": [a, b], "isi": f"{a}.{ac} = {b}.{bc}", "sumber": "effective_schema_or_tenant_kb"})
    return items


def retrieve_runtime_items(items: list[dict], question: str, *, search_columns: bool = False) -> list[dict]:
    """Select relevant definitions and their entire schemas, never column slices."""
    from app.services.automotive_thesaurus import deteksi_konteks_domain
    tokens = set(re.findall(r"[a-z_0-9]+", question.casefold())) - {
        "select","from","where","join","group","order","count","sum","distinct",
        "tanggal","nomor","nama","kode","bulan","tahun","filter","kolom","tabel",
        "gunakan","hasil","data","baris","query","sql","dengan","untuk","yang",
        "false","true","batal","retur","berdasarkan","sebagai","wajib","dan","atau",
    }
    tokens = {t for t in tokens if not t.isdigit()}
    domain_tables = set()
    for domain in deteksi_konteks_domain(question):
        domain_tables.update(domain.get("primary_tables") or [])
        domain_tables.update(domain.get("related_tables") or [])
    if re.search(r"\b(?:mekanik|teknisi|mechanic)\b", question, re.I):
        domain_tables.update({"srvm_mechanic", "srvt_wodetail", "srvt_wo", "srvt_faktur", "srvt_fakturdetail"})
    if re.search(r"\b(?:salesman|wiraniaga)\b", question, re.I):
        domain_tables.add("untm_salesman")
    column_search = search_columns and bool(re.search(r"\b(?:kolom|column|field)\b", question, re.I))
    selected = []
    for item in items:
        label = set(re.findall(r"[a-z_0-9]+", (item["judul"] + " " + item["isi"]).casefold()))
        score = len({t for t in tokens & label if len(t) >= 3})
        refs = set(item.get("tabel") or [])
        if item["jenis"] == "skema" and not refs & (tokens | domain_tables):
            # Generated SQL instructions mention common column names. They
            # must not retrieve every physical table sharing those columns.
            column_names = set(re.findall(r"\b(\w+):", item["isi"].casefold()))
            if not column_search or not tokens & column_names:
                continue
            score = 2
        if item.get("selalu") or refs & (tokens | domain_tables) or score >= 2:
            selected.append(item)
    required = set().union(*(set(i.get("tabel") or []) for i in selected)) if selected else set()
    seeds = set(required)
    # One adjacency step from requested sources. A customer FK does not make
    # every operational domain relevant. The tool can look up further tables.
    for item in items:
        if item["jenis"] == "relasi" and set(item["tabel"]) & seeds:
            selected.append(item)
            required.update(item["tabel"])
    ids = {i["id"] for i in selected}
    # Relations can match the relevance query and the closure; retain once.
    selected = list({i["id"]: i for i in selected}.values())
    return selected + [i for i in items if i["jenis"] == "skema"
                       and set(i["tabel"]) & required and i["id"] not in ids]
