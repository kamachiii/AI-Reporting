"""Pemecahan pertanyaan multi-domain menjadi tab Vanna dan prompt dengan riwayat."""
from __future__ import annotations

from app.services.database_source import current_dialect
import json
import re
from app.services.conversation_intent import pure_social_kind
from app.services.previous_result_context import latest_result_context, asks_to_explain_result, has_known_zero_reference
from app.services.vanna_context import pending_request, replace_grouping
from app.services.automotive_thesaurus import deteksi_konteks_domain
from app.services.fanout_engine import cek_apakah_minta_multi_query, bangun_domain_dari_entitas, _ekstrak_temporal_dari_pertanyaan
from app.services.result_shape_guard import requested_group_dimensions, normalize_requested_grain


def _fanout_analitik_3s(question: str) -> list[dict] | None:
    """Rencana 3S untuk permintaan analitik umum; domain spesifik tetap single-tab."""
    q = (question or "").lower()
    # Laporan yang diminta menurut dimensi tertentu harus memakai kontrak
    # single-query agar semua tab tidak dipaksa memakai dimensi yang sama.
    requested_dims = requested_group_dimensions(q)
    if requested_dims and set(requested_dims) != {"month"}:
        return None
    if not re.search(r"\b(?:hasil\s+analitik|analitik\s+(?:tahun|202[0-9])|analisis\s+keseluruhan|kondisi\s+perusahaan)\b", q):
        return None
    if re.search(r"\b(?:penjualan|mobil|unit|servis|service|bengkel|sparepart|suku\s+cadang|part)\b", q):
        return None
    tahun = re.search(r"\b20\d{2}\b", q)
    if not tahun:
        return None
    periode = tahun.group(0)
    return [
        {
            "id": "unit", "title": "Penjualan Mobil", "icon": "Car",
            "_expected_columns": ["bulan", "unit_terjual", "total_omzet"],
            "_sql_contract": f"annual_sales_monthly_{periode}",
            "prompt": (
                f"Analisis penjualan mobil tahun {periode} dengan rincian per bulan. "
                "Hasil WAJIB memiliki satu baris untuk setiap bulan yang memiliki data "
                "dan kolom bulan (angka 1-12), unit_terjual, total_omzet. Gunakan "
                "EXTRACT(MONTH FROM tanggal) sebagai bulan dan GROUP BY bulan. "
                "Filter tanggal hanya dalam tahun yang diminta, batal=false, retur=false. "
                "Jangan gabungkan semua bulan menjadi satu total tahunan dan jangan "
                "mengembalikan daftar transaksi."
            ),
        },
        {
            "id": "service", "title": "Jasa Servis Bengkel", "icon": "Wrench",
            "_expected_columns": [
                "bulan", "jumlah_kunjungan_wo", "jumlah_faktur_servis",
                "omzet_faktur_servis",
            ],
            "_sql_contract": f"annual_service_monthly_{periode}",
            "prompt": (
                f"Analisis servis bengkel tahun {periode} dengan rincian per bulan. "
                "Hasil WAJIB memiliki kolom bulan, jumlah_kunjungan_wo, "
                "jumlah_faktur_servis, dan omzet_faktur_servis. Buat dua CTE "
                "terpisah: kunjungan_bulanan dari srvt_wo dikelompokkan menurut "
                "bulan w.tanggal dengan GROUP BY bulan; faktur_bulanan dari "
                "srvt_faktur dikelompokkan menurut bulan f.tanggal dengan GROUP BY "
                "bulan. Keduanya memakai EXTRACT(MONTH FROM tanggal). "
                "Hitung WO dengan COUNT(DISTINCT w.nomor), faktur dengan "
                "COUNT(DISTINCT f.nomor), dan omzet resmi dengan SUM(f.grandtotal). "
                "Kecualikan baris batal dari masing-masing sumber, lalu gabungkan "
                "hasil bulanan berdasarkan bulan (FULL OUTER JOIN) agar kalender "
                "WO dan faktur tidak saling menggandakan. Jangan meratakan semua "
                "bulan menjadi satu total."
            ),
        },
        {
            "id": "part", "title": "Suku Cadang & Sparepart", "icon": "Package",
            "_expected_columns": ["bulan", "jumlah_baris_part", "total_nilai_part"],
            "_sql_contract": f"annual_parts_monthly_{periode}",
            "prompt": (
                f"Analisis nilai suku cadang bengkel tahun {periode} dengan rincian per bulan. "
                "Hasil WAJIB memiliki satu baris untuk setiap bulan yang memiliki data "
                "dan kolom bulan (angka 1-12), jumlah_baris_part, total_nilai_part. "
                "Gunakan srvt_wo w JOIN srvt_wodetail d ON w.nomor=d.nomor_wo, "
                "EXTRACT(MONTH FROM w.tanggal) sebagai bulan, GROUP BY bulan, "
                "NOT COALESCE(w.batal,FALSE), "
                "dan d.part > 0. Jangan meratakan semua bulan menjadi satu total."
            ),
        },
    ]


def _aturan_temporal_domain(
        *, user_scope, scope_spec, domain, date_bounds, date_intervals, tab_combined_total, time_grain,
        tahun_domain, domain_years, temporal_rule_domain):
    """Cakupan filter dan aturan periode satu tab domain dari permintaan kanonik."""
    from app.services.period_scope import scope_range_instruction
    if scope_spec.get('filters_text'):
        user_scope=scope_spec['filters_text']
        domain['user_scope']=user_scope
    if len(date_intervals)>1:
        tahun_domain=None
        temporal_rule_domain=scope_range_instruction(scope_spec)
        temporal_rule_domain+=('Sajikan satu total gabungan populasi rentang tanpa duplikasi karena irisan.' if tab_combined_total else
            'Pertahankan setiap rentang sebagai kelompok periode tersendiri dengan label yang jelas.' if not time_grain else
            'Pertahankan rincian per '+time_grain+' dan identitas rentang/periode yang dibandingkan.')
    elif date_bounds:
        tahun_domain = None
        temporal_rule_domain = ('Tanggal sumber domain ini >= '+date_bounds['start']+
            ' dan < '+date_bounds['end_exclusive']+'. Batas akhir eksklusif. '
            'Jangan memperluas ke tahun penuh atau mengubah dasar tanggal. '+
            ('Pertahankan rincian per '+time_grain+'.' if time_grain else 'Sajikan satu total untuk rentang ini kecuali ada dimensi lain yang diminta.'))
    elif scope_spec.get('all_periods'):
        tahun_domain=None
        temporal_rule_domain=None
    elif len(scope_spec.get('periods',[]))==1:
        tahun_domain=scope_spec['periods'][0]
        temporal_rule_domain=_ekstrak_temporal_dari_pertanyaan('tahun '+tahun_domain)
    elif len(domain_years)>1:
        tahun_domain=None
        grouping = ('satu total gabungan untuk seluruh tahun yang diminta'
                    if tab_combined_total else 'rincian per '+time_grain+' dengan identitas tahun tetap jelas'
                    if time_grain in {'hari', 'bulan'} else 'satu kelompok per tahun')
        temporal_rule_domain=(
            'Tahun yang diminta untuk domain ini: '+', '.join(domain_years)+'. '
            'Pertahankan seluruh tahun tersebut, '+grouping+'. '
            'Jangan menyempitkan ke tahun pertama/terakhir. '
            'Filter tanggal sumber sesuai seluruh tahun yang diminta.'
        )
    return user_scope, tahun_domain, temporal_rule_domain


def _bentuk_tab_khusus(
        *, perbandingan_multi_interval, tahun_domain, domain, rincian_bulanan, kilometer_20k,
        rincian_bulanan_eksplisit, interval_servis, excluded_intervals, date_intervals, requested_scope, hint,
        seluruh_periode_disebut):
    """Judul, kolom harapan, dan hint tab servis berkala atau penjualan mobil."""
    if domain.get("id") == "sub_servis" and perbandingan_multi_interval:
        # Hint servis umum menyertakan pengecualian 120K/220K khusus untuk
        # pertanyaan 20K. Jangan biarkan aturan itu membuang paket yang
        # memang diminta pengguna dalam perbandingan multi-interval.
        domain["title"] = "Perbandingan Paket Servis Berkala" + (" per Bulan" if rincian_bulanan else "")
        if tahun_domain:
            domain["title"] += f" ({tahun_domain})"
        labels_interval = [f"{nilai}.000 KM" for nilai in sorted(interval_servis)]
        period_columns=(["bulan"] if tahun_domain else ["periode_bulan"]) if rincian_bulanan else []
        domain["_expected_columns"] = period_columns + [
            f"kunjungan_{nilai}k" for nilai in sorted(interval_servis)
        ]
        domain["focus"] = "Bandingkan paket servis berkala " + " dan ".join(labels_interval)
        requested_scope = domain["focus"]
        exclusions=", ".join(f"{n//1000}K" for n in sorted(excluded_intervals))
        grouping=("Pertahankan rincian per bulan, bukan total seluruh periode. "
            "Kelompokkan berdasarkan tanggal WO, sertakan tahun bila rentang melintasi tahun. "
            if rincian_bulanan else "Pertahankan setiap dimensi yang diminta pada pertanyaan asli. ")
        domain["hint"] = (
            "Gunakan srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor. "
            + grouping +
            "Masing-masing interval yang diminta wajib menjadi kolom tersendiri: "
            + ", ".join(domain["_expected_columns"]) + ". "
            "Hitung COUNT(DISTINCT w.nomor) per interval melalui agregasi bersyarat native "
            "dialek sumber aktif. Klasifikasi memakai d.nama_tasklist dengan batas angka, "
            "bukan odometer. Paket 20K tidak cocok dengan 120K/220K. "
            "Kecualikan WO batal dan terapkan periode pada w.tanggal. "
            "Jangan mengganti grain atau menambah paket yang hanya disebut sebagai pengecualian. "
            + (f"Paket pengecualian yang disebut pengguna: {exclusions}. " if exclusions else "")
            + "Pertahankan interval yang positif diminta meskipun ada instruksi pembatasan "
            "untuk interval lain. Jangan menghapus seluruh WO pembanding karena paket berbeda "
            "pada detail lain kecuali pengguna meminta pengecualian pada tingkat WO."
        )
        hint = domain["hint"]
    elif domain.get("id") == "sub_servis" and kilometer_20k:
        if rincian_bulanan and tahun_domain:
            domain["title"] = f"Servis Berkala 20.000 KM per Bulan ({tahun_domain})"
            domain["_sql_contract"] = f"annual_service_20k_monthly_{tahun_domain}"
            domain["_expected_columns"] = ["bulan", "kunjungan_20k"]
            domain["hint"] = (
                f"Laporan ini WAJIB berupa rincian per bulan pada tahun {tahun_domain}, "
                "bukan satu total tahunan. Kembalikan kolom bulan (angka 1-12) dan "
                "kunjungan_20k. Gunakan SELECT EXTRACT(MONTH FROM w.tanggal)::int AS bulan, "
                "COUNT(DISTINCT w.nomor) AS kunjungan_20k dari srvt_wo w JOIN "
                "srvt_wodetail d ON d.nomor_wo=w.nomor. Filter w.tanggal dari awal tahun "
                f"{tahun_domain} sampai sebelum {int(tahun_domain) + 1}-01-01, "
                "keluarkan WO batal, GROUP BY bulan dan urutkan bulan. Filter tasklist "
                "dengan (d.nama_tasklist ILIKE '% 20.000%' OR "
                "d.nama_tasklist ILIKE '20.000%' OR d.nama_tasklist ILIKE '% 20000%' OR "
                "d.nama_tasklist ILIKE '20000%' OR d.nama_tasklist ILIKE '% 20K%' OR "
                "d.nama_tasklist ILIKE '20K%' OR d.nama_tasklist ILIKE '%(20K)%') AND "
                "d.nama_tasklist NOT ILIKE '%120K%' AND "
                "d.nama_tasklist NOT ILIKE '%220K%' AND "
                "d.nama_tasklist NOT ILIKE '%120.000%' AND "
                "d.nama_tasklist NOT ILIKE '%220.000%'. Jangan mengembalikan daftar detail atau satu "
                "angka untuk seluruh tahun."
            )
        elif rincian_bulanan_eksplisit:
            domain["title"] = "Servis Berkala 20.000 KM per Bulan (seluruh periode)"
            domain["_sql_contract"] = "service_20k_monthly"
            domain["_expected_columns"] = ["periode_bulan", "kunjungan_20k"]
            domain["hint"] = (
                "Laporan ini WAJIB merinci seluruh periode yang tersedia per bulan, "
                "bukan satu total keseluruhan. Kembalikan periode_bulan sebagai "
                "DATE_TRUNC('month', w.tanggal)::date dan kunjungan_20k sebagai "
                "COUNT(DISTINCT w.nomor). Gunakan srvt_wo w JOIN srvt_wodetail d "
                "ON d.nomor_wo=w.nomor, kecualikan WO batal, kelompokkan dan urutkan "
                "berdasarkan periode_bulan. Terapkan filter servis 20.000 KM dengan "
                "pola ILIKE aman dan kecualikan 120K/220K. Jangan membatasi tanggal "
                "ke satu tahun karena pengguna meminta seluruh rincian bulanan yang tersedia."
            )
        else:
            domain["title"] = "Servis Berkala 20.000 KM"
            domain["title"] += (
                f" ({tahun_domain})" if tahun_domain else " (seluruh periode)" if seluruh_periode_disebut else ""
            )
            domain["_sql_contract"] = "service_20k"
            domain["_expected_columns"] = ["kunjungan_20k"]
            domain["hint"] = (
                "Buat satu SELECT agregat dengan COUNT(DISTINCT w.nomor) AS "
                "kunjungan_20k sebagai satu baris hasil dari srvt_wo w "
                "JOIN srvt_wodetail d ON "
                "d.nomor_wo=w.nomor. Filter tasklist dengan "
                "(d.nama_tasklist ILIKE '% 20.000%' OR d.nama_tasklist ILIKE '20.000%' "
                "OR d.nama_tasklist ILIKE '% 20000%' OR d.nama_tasklist ILIKE '20000%' "
                "OR d.nama_tasklist ILIKE '% 20K%' OR d.nama_tasklist ILIKE '20K%' "
                "OR d.nama_tasklist ILIKE '%(20K)%') AND "
                "d.nama_tasklist NOT ILIKE '%120K%' AND "
                "d.nama_tasklist NOT ILIKE '%220K%' AND "
                "d.nama_tasklist NOT ILIKE '%120.000%' AND "
                "d.nama_tasklist NOT ILIKE '%220.000%'. Kecualikan WO batal. "
                + (f"Batasi WO dengan w.tanggal >= '{tahun_domain}-01-01' dan "
                   f"w.tanggal < '{int(tahun_domain) + 1}-01-01'. "
                   if tahun_domain else
                   "Terapkan tanggal servis hanya jika cakupan tab ini menyebut periode; "
                   "jangan mengambil tahun dari domain lain bila tab ini tidak memilikinya. ")
                +
                "Jangan menambah kolom atau tabel lain."
            )
        hint = domain["hint"]
    elif domain.get("id") == "sub_mobil":
        domain["title"] = "Penjualan Mobil"
        if rincian_bulanan and tahun_domain:
            domain["title"] = f"Penjualan Mobil per Bulan ({tahun_domain})"
            domain["_sql_contract"] = f"annual_sales_monthly_{tahun_domain}"
            domain["_expected_columns"] = ["bulan", "unit_terjual", "total_omzet"]
            domain["hint"] = (
                f"Laporan ini WAJIB satu baris per bulan pada tahun {tahun_domain}, "
                "bukan satu total tahunan. Gunakan untt_penjualan, kolom tanggal untuk "
                "filter tahun, batal=false dan retur=false. Kembalikan bulan (angka 1-12), "
                "unit_terjual=COUNT(*) dan total_omzet=SUM(hjakhir), dikelompokkan dan "
                "diurutkan per bulan."
            )
            hint = domain["hint"]
        elif rincian_bulanan_eksplisit:
            domain["title"] = "Penjualan Mobil per Bulan"+('' if date_intervals else ' (seluruh periode)')
            domain["_sql_contract"] = "sales_monthly"
            domain["_expected_columns"] = [
                "periode_bulan", "unit_terjual", "total_omzet"
            ]
            domain["hint"] = (
                "Laporan ini WAJIB merinci "+('cakupan periode yang diminta' if date_intervals else 'seluruh periode yang tersedia')+" per bulan, "
                "bukan satu total keseluruhan. Gunakan untt_penjualan p dan "
                "DATE_TRUNC('month', p.tanggal)::date AS periode_bulan, "
                "COUNT(*) AS unit_terjual, SUM(p.hjakhir) AS total_omzet; "
                "filter batal=false dan retur=false, GROUP BY periode_bulan, lalu urutkan."
            )
            hint = domain["hint"]
        elif tahun_domain:
            domain["title"] = f"Penjualan Mobil ({tahun_domain})"
            domain["_expected_columns"] = ["unit_terjual", "total_omzet"]
            domain["hint"] = (
                f"Gunakan tabel untt_penjualan p dan buat satu baris agregat "
                f"penjualan tahun {tahun_domain} dengan "
                "COUNT(*) AS unit_terjual dan SUM(p.hjakhir) AS total_omzet. "
                f"Filter p.tanggal >= '{tahun_domain}-01-01' dan "
                f"p.tanggal < '{int(tahun_domain) + 1}-01-01', serta "
                "NOT COALESCE(p.batal, FALSE) dan NOT COALESCE(p.retur, FALSE). "
                "Jangan menambah rincian bulanan kecuali pengguna memintanya."
            )
            hint = domain["hint"]
    return requested_scope, hint


def _pertanyaan_bentuk_tab(
        *, user_scope, requested_scope, question, domain, rincian_bulanan_eksplisit, tahun_domain, date_intervals,
        tab_combined_total, domain_years, time_grain, date_bounds, scope_spec, temporal_rule_domain,
        seluruh_periode_disebut):
    """Pertanyaan bentuk hasil satu tab: cakupan pengguna ditambah rincian, tahun, dan rentang yang diminta."""
    from app.services.period_scope import scope_range_instruction
    shape_question = user_scope or requested_scope
    if (domain.get("id") == "sub_servis"
            and "mekanik" in requested_group_dimensions(question)
            and "mekanik" not in requested_group_dimensions(shape_question)):
        shape_question += "; rincian per mekanik"
    if rincian_bulanan_eksplisit and not re.search(
            r"\b(?:per|tiap|setiap)\s+bulan\b|\b(?:bulanan|tren\s+bulanan|"
            r"perkembangan\s+bulanan)\b", shape_question):
        shape_question += "; per bulan"
    if tahun_domain and not re.search(rf"\b{re.escape(tahun_domain)}\b", shape_question):
        shape_question += f"; tahun {tahun_domain}"
    if len(domain_years)>1 and not date_intervals:
        if not all(re.search(rf'\b{year}\b',shape_question) for year in domain_years):
            shape_question += '; cakupan tahun '+', '.join(domain_years)
        shape_question += ('; satu total gabungan' if tab_combined_total else '; per '+(time_grain or 'tahun'))
    if date_bounds:
        shape_question += '; tanggal sumber >= '+date_bounds['start']+' dan < '+date_bounds['end_exclusive']
    elif date_intervals:
        shape_question+='; '+scope_range_instruction(scope_spec)
    # Periode yang tidak dikenali aplikasi bukan berarti tidak ada ("bulan ini", "3 bulan terakhir"): pertanyaan
    # asli tetap sampai utuh ke model, dan gerbang tidak menolak filter tanggal yang ditulis model darinya.
    if seluruh_periode_disebut and not temporal_rule_domain and not tahun_domain:
        shape_question += "; seluruh periode"
    domain["_shape_question"] = shape_question
    return shape_question


def _susun_prompt_tab(
        *, date_intervals, domain, domain_years, tab_combined_total, time_grain, question, shape_question,
        requested_scope, hint, temporal_rule_domain):
    """Kolom periode yang diharapkan dan prompt lengkap satu tab domain."""
    if len(domain_years)>1 and not date_intervals:
        domain['title']=re.sub(r'\s*\(seluruh periode\)\s*$','',domain['title'])
        domain['title']+=' ('+', '.join(domain_years)+')'
        if not tab_combined_total and time_grain not in {'hari', 'bulan'}:
            domain['_expected_columns']=['tahun']+(domain.get('_expected_columns') or [])
    domain.setdefault('_expected_columns', [])
    if date_intervals:
        domain['title'] = re.sub(r'\s*\(seluruh periode\)\s*$', '', domain['title'])
        domain['title'] += ' ['+'; '.join(r['start']+' s.d. sebelum '+r['end_exclusive'] for r in date_intervals)+']'

    default_shape = ('satu total gabungan dalam cakupan yang diminta' if tab_combined_total
                     else 'rincian per '+time_grain if time_grain
                     else 'satu kelompok untuk setiap rentang yang dibandingkan' if len(date_intervals)>1
                     else 'satu baris agregat per tahun yang dibandingkan atau satu baris per tab bila tidak membandingkan tahun')

    prompt_parts = [
        f'Pertanyaan asli utuh (rujukan modifier dan negasi, jawab hanya domain tab ini): "{question}".',
        f'Permintaan pengguna untuk tab ini: "{shape_question}".',
        f"Buat laporan terpisah untuk tab {domain['title']} sesuai maksud pengguna.",
        f"Cakupan domain ini: {requested_scope}.",
        f"Petunjuk skema dan definisi metrik: {hint}",
        f"Kembalikan satu SQL SELECT read-only dalam dialek {current_dialect()} untuk domain ini saja. "
        "Pertahankan setiap dimensi atau rincian yang disebut secara eksplisit "
        "oleh pengguna dan kelompokkan metrik sesuai dimensinya. Jika pengguna "
        f"tidak meminta dimensi/rincian tambahan, {default_shape} adalah hasil "
        "yang benar; jangan menambahkan rincian bulanan secara otomatis. Jangan "
        "menggabungkan tabel domain lain. Gunakan metrik volume yang sesuai; "
        "sertakan metrik nominal/omzet hanya bila diminta pengguna. "
        "Definisi metrik pada petunjuk bukan permintaan untuk menambahkan kolom. "
        "Jika kolom/metrik sudah disebut, kembalikan pilihan itu tanpa menambah "
        "komponen lain hanya karena tersedia di skema atau KB. "
        "Kecualikan baris batal/retur sesuai sumber.",
    ]
    if temporal_rule_domain:
        prompt_parts.append(temporal_rule_domain)
    else:
        prompt_parts.append(
            "Jangan memindahkan batas tahun dari domain lain ke laporan ini. "
            "Terapkan periode hanya bila disebut pada cakupan domain ini."
        )
    domain["prompt"] = "\n\n".join(prompt_parts)


def _fanout_multi_domain_vanna(question: str, *, request_spec: dict | None = None) -> list[dict] | None:
    """Pecah permintaan eksplisit lintas-domain sebelum Agent menulis SQL.

    Setiap domain tetap dikerjakan Agent Vanna terpisah dan melewati verifier
    yang sama. Pemecahan mencegah model dipaksa membuat satu SQL yang
    menggabungkan fakta operasional yang tidak berelasi langsung.
    """
    question = normalize_requested_grain(question)
    time_grain = next((unit for pattern, unit in (
        (r'\b(?:per|tiap|setiap)\s+hari\b|\bharian\b', 'hari'),
        (r'\b(?:per|tiap|setiap)\s+bulan\b|\bbulanan\b', 'bulan'),
        (r'\b(?:per|tiap|setiap)\s+tahun\b|\btahunan\b', 'tahun'),
    ) if re.search(pattern, question, re.I)), None)
    combined_total = not time_grain and bool(re.search(
        r'\btotal\s+gabungan\b|\bsatu\s+total\s+(?:untuk|dari|kedua|semua)\b|\bgabungkan\s+(?:kedua|semua)\s+tahun\b', question, re.I))
    from app.services.request_semantics import customer_purchase, domain_specs, domain_signal_text
    if customer_purchase(question) and set(domain_specs(question)) <= {'pembelian', 'penjualan'}:
        # Customer is a dimension of sales, not a separate fact domain.
        # Preserve ranking, customer identity and all requested metrics together.
        return None
    scoped=domain_specs(question)
    if len(scoped)==1 and 'model' in requested_group_dimensions(question):
        # "Mobil" in a model dimension is not a second sales report.
        explicit={name for name in ('penjualan','pembelian','servis','part')
                  if re.search(r'\b'+name+r'\b',question,re.I)}
        if explicit<=set(scoped):return None
    info = cek_apakah_minta_multi_query(domain_signal_text(question))
    if not info:
        scoped=domain_specs(question)
        if len(scoped)>1:
            entity={'penjualan':'mobil','pembelian':'pembelian','servis':'servis','part':'sparepart'}
            info={'domains':bangun_domain_dari_entitas([
                (spec['filters_text'],entity[name]) for name,spec in scoped.items()])}
    if not info:
        return None

    q_lower = (question or "").lower()
    temporal_rule_global = _ekstrak_temporal_dari_pertanyaan(question)
    tahun_global = set(re.findall(r"\b20\d{2}\b", q_lower))
    from app.services.request_semantics import service_interval_selection
    positive_intervals,excluded_intervals=service_interval_selection(question)
    interval_servis={value//1000 for value in positive_intervals if value>=1000 and value%1000==0}
    perbandingan_multi_interval = len(interval_servis) > 1
    eksplisit_seluruh_periode = bool(re.search(
        r"\b(?:seluruh|sepanjang|semua)\s+(?:periode|waktu|historis)\b|\ball[ -]time\b",
        q_lower,
    ))
    scope_tahun_bersama = bool(
        len(tahun_global) == 1
        and not eksplisit_seluruh_periode
    )
    rincian_bulanan_eksplisit = bool(re.search(
        r"\b(?:per|tiap|setiap)\s+bulan\b|\b(?:bulanan|tren\s+bulanan|"
        r"perkembangan\s+bulanan)\b",
        q_lower,
    ))
    # Perbandingan lintas domain tidak dengan sendirinya meminta grain bulanan.
    # Grain waktu hanya menjadi syarat SQL jika pengguna menyebutkannya.
    rincian_bulanan = rincian_bulanan_eksplisit
    tahun_bersama = next(iter(tahun_global)) if len(tahun_global) == 1 else None
    kilometer_20k = 20000 in positive_intervals
    domains = []
    from app.services.period_scope import normalize_context_periods,scope_ranges
    canonical_spec=normalize_context_periods(request_spec) if request_spec else {}
    requested_domains = canonical_spec.get('domains') or domain_specs(question)
    # Potongan kata kunci di sekitar "dan" bukan bukti ada dua laporan ("unit entry WO servis dan mekanik aktif"
    # terbaca sebagai penjualan + servis). Dipecah hanya bila kontrak permintaan juga mengenali >= 2 domain; bila
    # tidak sepakat, satu agen menjawab dari pertanyaan utuh.
    if len(requested_domains) < 2:
        return None
    for domain in info.get("domains", []):
        domain = dict(domain)
        requested_scope = domain.get("focus") or domain.get("title") or ""
        user_scope = domain.get("user_scope") or requested_scope
        hint = domain.get("hint") or ""
        temporal_rule_domain = (
            temporal_rule_global if scope_tahun_bersama
            else _ekstrak_temporal_dari_pertanyaan(user_scope)
        )
        if scope_tahun_bersama:
            tahun_domain = tahun_bersama
        else:
            tahun_scope = re.findall(r"\b20\d{2}\b", user_scope)
            tahun_domain = tahun_scope[0] if tahun_scope else None
        scope_name={'sub_mobil':'penjualan','sub_pembelian':'pembelian',
                    'sub_servis':'servis','sub_part':'part','sub_sparepart':'part'}.get(domain.get('id'))
        scope_spec=requested_domains.get(scope_name,{})
        seluruh_periode_disebut = eksplisit_seluruh_periode or bool(scope_spec.get('all_periods'))
        domain_years=list(scope_spec.get('periods') or [])
        date_intervals=scope_ranges(scope_spec)
        date_bounds = date_intervals[0] if len(date_intervals)==1 else None
        tab_combined_total = combined_total or bool(date_bounds and not time_grain)
        user_scope, tahun_domain, temporal_rule_domain = _aturan_temporal_domain(
            user_scope=user_scope, scope_spec=scope_spec, domain=domain, date_bounds=date_bounds,
            date_intervals=date_intervals, tab_combined_total=tab_combined_total, time_grain=time_grain,
            tahun_domain=tahun_domain, domain_years=domain_years, temporal_rule_domain=temporal_rule_domain)
        requested_scope, hint = _bentuk_tab_khusus(
            perbandingan_multi_interval=perbandingan_multi_interval, tahun_domain=tahun_domain, domain=domain,
            rincian_bulanan=rincian_bulanan, kilometer_20k=kilometer_20k,
            rincian_bulanan_eksplisit=rincian_bulanan_eksplisit, interval_servis=interval_servis,
            excluded_intervals=excluded_intervals, date_intervals=date_intervals, requested_scope=requested_scope,
            hint=hint, seluruh_periode_disebut=seluruh_periode_disebut)

        if (domain.get("id") == "sub_servis" and tahun_domain
                and (not kilometer_20k or perbandingan_multi_interval)):
            batas_tanggal_wo = (
                f"w.tanggal >= '{tahun_domain}-01-01' dan "
                f"w.tanggal < '{int(tahun_domain) + 1}-01-01'"
            )
            if perbandingan_multi_interval:
                period_instruction = (
                    f"Batas tahun bersama untuk tab servis {tahun_domain}: "
                    f"setiap sumber srvt_wo harus memakai {batas_tanggal_wo}."
                )
            else:
                period_instruction = (
                    f"Batas tahun bersama untuk tab servis {tahun_domain}: "
                    f"setiap sumber srvt_wo harus memakai {batas_tanggal_wo}; "
                    f"setiap sumber srvt_faktur harus memakai f.tanggal >= "
                    f"'{tahun_domain}-01-01' dan f.tanggal < "
                    f"'{int(tahun_domain) + 1}-01-01'. Jika kedua sumber dipakai, "
                    "batasi masing-masing sumber pada CTE/subkuerinya sendiri."
                )
            domain["hint"] = f"{domain.get('hint') or hint} {period_instruction}"
            hint = domain["hint"]

        # The domain splitter can lose a trailing modifier (for example,
        # "servis dan penjualan ... per mekanik"). Preserve an explicit
        # mechanic breakdown on the service tab so its result contract can validate it.
        if (domain.get("id") == "sub_servis"
                and "mekanik" in requested_group_dimensions(question)
                and "mekanik" not in requested_group_dimensions(requested_scope)):
            requested_scope = f"{requested_scope}; rincian per mekanik"
            domain["focus"] = requested_scope

        # Check the shape against this tab's actual user scope. Fanout turns
        # each domain into a report prompt, but that wording must not activate
        # the single-report default of monthly rows. Explicit global modifiers
        # (month/year) are copied into the tab scope so their contracts remain.
        shape_question = _pertanyaan_bentuk_tab(
            user_scope=user_scope, requested_scope=requested_scope, question=question, domain=domain,
            rincian_bulanan_eksplisit=rincian_bulanan_eksplisit, tahun_domain=tahun_domain,
            date_intervals=date_intervals, tab_combined_total=tab_combined_total, domain_years=domain_years,
            time_grain=time_grain, date_bounds=date_bounds, scope_spec=scope_spec,
            temporal_rule_domain=temporal_rule_domain, seluruh_periode_disebut=seluruh_periode_disebut)
        if domain.get('id')=='sub_pembelian':
            from app.services.request_semantics import DATE_BASIS_CUE, purchase_date_column, purchase_date_basis
            bases=[m.group(0) for m in DATE_BASIS_CUE.finditer(question)]
            if bases and not DATE_BASIS_CUE.search(shape_question):
                shape_question+='; '+bases[-1]
                domain['_shape_question']=shape_question
            basis=purchase_date_column(shape_question)
            domain['title']='Pembelian Unit'+(' per Bulan' if rincian_bulanan else '')+(f' ({tahun_domain})' if tahun_domain
                                                                                  else ' (seluruh periode)' if seluruh_periode_disebut else '')
            date_hint=(f' Dasar periode dan pengelompokan tanggal untuk tab ini adalah untt_pembelian.{basis}. '
                       if basis else f' Dasar tanggal bisnis yang diminta adalah {purchase_date_basis(shape_question).replace("_"," ")}; petakan ke kolom fisik sesuai KB tenant dan skema efektif, nama label bukan nama kolom. ')
            hint += (date_hint +
                     'Jangan mengganti tanggal atau COALESCE dengan tanggal lain. '
                     'Default transaksi valid mengecualikan batal dan retur bila kolom status tersebut tersedia pada skema aktif. '
                     'Jangan mengabaikan retur hanya karena petunjuk awal menyebut batal. '
                     'Pilihan status eksplisit pengguna tetap didahulukan; laporan neto/termasuk retur mengikuti definisi yang dikonfirmasi. '
                     'Nilai total termasuk pajak SUM(hpunit), DPP SUM(hpdpp), PPN SUM(hpppn). '
                     'Pembelian bukan pendapatan/omzet penjualan.')
            domain['hint']=hint
        if domain.get("id") == "sub_servis" and not kilometer_20k and not perbandingan_multi_interval:
            domain["title"] = "Jasa Servis Bengkel"
            if rincian_bulanan:
                domain["title"] += " per Bulan"
            domain["title"] += (f" ({tahun_domain})" if tahun_domain
                                else " (seluruh periode)" if seluruh_periode_disebut else "")

        _susun_prompt_tab(
            date_intervals=date_intervals, domain=domain, domain_years=domain_years,
            tab_combined_total=tab_combined_total, time_grain=time_grain, question=question,
            shape_question=shape_question, requested_scope=requested_scope, hint=hint,
            temporal_rule_domain=temporal_rule_domain)
        domains.append(domain)

    return domains if len(domains) >= 2 else None


def _intent_vanna_dengan_riwayat(question: str, history: list[dict]) -> str:
    """Lengkapi tahun pembanding tersirat dari pertanyaan terakhir yang relevan.

    Hanya rujukan perbandingan satu tahun tanpa domain baru. Jangan menyalin
    periode dari percakapan lama ketika pengguna sudah menyebut dua tahun atau
    mengganti topik. Teks asli tetap utuh dan menjadi pertanyaan pada response.
    """
    question = normalize_requested_grain(question)
    if re.search(r'\b(?:lupakan|ganti\s+topik|mulai\s+topik\s+baru)\b',question,re.I):
        return question
    from app.services.request_semantics import DATE_BASIS_CUE
    selected = re.search(r'\b(pembelian|penjualan|servis)(?:nya)?\b',question,re.I)
    reference = bool(re.search(r'\b(?:mana|yang\s+tadi|tadi|itu|tersebut)\b',question,re.I))
    date_change = bool(DATE_BASIS_CUE.search(question)) and not re.search(r'\b20\d{2}\b',question)
    if (selected and reference and not re.search(r'\b20\d{2}\b',question)) or date_change:
        for entry in reversed(history):
            previous = str(entry.get('query_context') or (entry.get('request_context') or {}).get('resolved_question') or '')
            if not previous:continue
            if selected and not (date_change and re.search(r'\b(?:penjualannya|servisnya|laporan|bagian).{0,30}\btetap\b',question,re.I)):
                tabs=_fanout_multi_domain_vanna(previous)
                if tabs:
                    ids={'pembelian':'sub_pembelian','penjualan':'sub_mobil','servis':'sub_servis'}
                    tab=next((t for t in tabs if t['id']==ids[selected.group(1).lower()]),None)
                    if tab:previous=tab['_shape_question']
            if date_change:previous=DATE_BASIS_CUE.sub('',previous)
            return previous+'; '+question
    years = list(dict.fromkeys(re.findall(r"\b20\d{2}\b", question)))
    # A dimension label (per pelanggan/mekanik) modifies an existing topic.
    # Only topic words outside grouping clauses count as a new data domain.
    topic_question = re.sub(
        r"\b(?:per|tiap|setiap|berdasarkan|menurut|by)\s+.*?"
        r"(?=\b(?:pada|selama|untuk|dengan|vs|versus|dalam)\b|[?.;\n]|$)",
        "", question, flags=re.IGNORECASE)
    mentions_domain = any(
        domain.get("primary_tables") and any(
            re.search(r"\b" + re.escape(keyword) + r"\b", topic_question, re.IGNORECASE)
            for keyword in domain.get("keywords", [])
        ) for domain in deteksi_konteks_domain(topic_question)
    )
    from app.services.request_semantics import domain_specs
    previous_scope=next((str(e.get('query_context') or (e.get('request_context') or {}).get('resolved_question') or '')
                         for e in reversed(history) if e.get('query_context') or e.get('request_context')), '')
    refinement=bool(re.search(r'\b(?:dipecah|pecah|rincikan|ubah|ganti|tetap|sisanya|other|batasi)\b',question,re.I))
    refinement=refinement or bool(re.search(r'\b(?:top|terlaku|terlaris|teratas|tertinggi|terendah)\b',question,re.I))
    if not years and refinement and set(domain_specs(question))<=set(domain_specs(previous_scope)):
        mentions_domain=False
    pending = pending_request(history)
    new_topic = bool(pending and any(
        re.search(rf"\b{topic}\b", question, re.I)
        and not re.search(rf"\b{topic}\b", str(pending["original_question"]), re.I)
        for topic in ("penjualan", "sparepart", "pembelian", "stok")))
    new_command = bool(re.search(r"\b(?:lupakan|ganti\s+topik|sekarang\s+tampilkan)\b", question, re.I))
    if pending and not new_topic and not new_command and not pure_social_kind(question):
        # Alternatives in an AI question are not requests made by the user.
        # Feeding all alternatives into the splitter creates unwanted tabs.
        return (str(pending["original_question"]) + "\nJawaban klarifikasi pengguna: " + question)
    comparison_requested = re.search(
        r"\b(?:bandingkan|perbandingan|komparasi|vs|versus|dibandingkan|"
        r"dibanding|berbanding|selisih)\b", question, re.IGNORECASE)
    if comparison_requested and len(years) == 1 and not mentions_domain:
        for entry in reversed(history):
            previous=str(entry.get('query_context') or (entry.get('request_context') or {}).get('resolved_question') or '')
            if not previous and entry.get('role')=='user':previous=str(entry.get('text') or '')
            if not previous or not re.search(r'\b(?:penjualan|pembelian|servis)\b',previous,re.I):continue
            old_years=list(dict.fromkeys(re.findall(r'\b20\d{2}\b',previous)))
            compared=list(dict.fromkeys(old_years+years))
            previous=re.sub(r'\b(?:tahun\s+)?20\d{2}\b','',previous,flags=re.I)
            return (question + '\nKonteks perbandingan: bandingkan tahun '
                    + ' vs '.join(compared) + '.\nCakupan sebelumnya: ' + previous)
    # A grain-only follow-up changes the previous request, not its domains or
    # periods. Retain the full scope even after several refinements. Persisted
    # context is server-created and read only from an owned conversation.
    dimensions = requested_group_dimensions(question)
    # Selection/display refinements have no new fact subject. Retain the owned
    # request including its independent periods, not just the last raw sentence.
    if not dimensions and not mentions_domain and not years and re.search(
            r'\b(?:sisanya|other|selebihnya|gabungan|masing-masing|top|terlaku|terlaris|teratas|tertinggi|terendah|yang lain(?:nya)? tetap|hanya|batasi|urutkan)\b',question,re.I):
        previous=next((str(e.get('query_context') or (e.get('request_context') or {}).get('resolved_question') or '')
                       for e in reversed(history) if e.get('query_context') or e.get('request_context')), '')
        if previous:return previous+'; '+question
    if dimensions and not mentions_domain and not comparison_requested and len(years) <= 1:
        for entry in reversed(history):
            previous = str(entry.get("query_context") or "")
            if not previous and entry.get("role") == "user":
                candidate = str(entry.get("text") or "")
                if _fanout_multi_domain_vanna(candidate) or any(
                    d.get("primary_tables") and any(
                        keyword not in {"bulanan", "tren bulanan"}
                        and re.search(r"\b" + re.escape(keyword) + r"\b", candidate, re.IGNORECASE)
                        for keyword in d.get("keywords", []))
                    for d in deteksi_konteks_domain(candidate)):
                    previous = candidate
            if not previous:
                continue
            previous = normalize_requested_grain(previous)
            previous_dimensions=requested_group_dimensions(previous)
            temporal={'month','year','day','week','quarter','semester'}
            if set(dimensions)<=temporal and not re.search(r'\b(?:tanpa|jangan|bukan|saja)\b',question,re.I):
                dimensions=list(dict.fromkeys(dimensions+[d for d in previous_dimensions if d not in temporal]))
            previous = replace_grouping(previous)
            previous = re.sub(r"\b(?:bulanan|tahunan|harian|mingguan)\b", "", previous, flags=re.I)
            if len(years) == 1:
                previous = re.sub(r"\b(?:tahun\s+)?20\d{2}\b", "", previous,
                                  flags=re.IGNORECASE)
                previous += f"; kedua laporan pada tahun {years[0]}"
            # Only the resolved grouping enters the next contract. The raw
            # correction remains in the user message, not a contradictory cue.
            labels = {"month": "bulan", "year": "tahun", "day": "hari",
                      "week": "minggu", "quarter": "kuartal"}
            return previous.strip() + "; rincian per " + " dan ".join(
                labels.get(d, d) for d in dimensions) + '; ' + question
    if (len(years) != 1 or not comparison_requested
            or mentions_domain):
        return question
    for entry in reversed(history):
        if entry.get("role") != "user":
            continue
        previous = str(entry.get("text") or "")
        previous_years = list(dict.fromkeys(re.findall(r"\b20\d{2}\b", previous)))
        if len(previous_years) != 1:
            if pure_social_kind(previous):
                continue
            return question
        if previous_years[0] == years[0]:
            return question
        return (question + "\nKonteks perbandingan: bandingkan tahun "
                + previous_years[0] + " vs " + years[0] + ".")
    return question


def _prompt_vanna_dengan_riwayat(question: str, history: list[dict]) -> str:
    """Konteks singkat untuk Agent baru pada pertanyaan lanjutan."""
    if not history:
        return question
    lines = []
    for entry in history[-4:]:
        if entry.get("role") == "user":
            lines.append("Pengguna: " + str(entry.get("text") or "")[:300])
        elif entry.get("role") == "assistant":
            if entry.get("result_context"):
                lines.append("Asisten: hasil tersedia dalam bukti terstruktur. Narasi terdahulu bukan bukti tambahan.")
            else:
                lines.append("Asisten: " + str(entry.get("text") or "")[:500])
            if entry.get("sql") and not entry.get("result_context"):
                lines.append("SQL sebelumnya: " + str(entry["sql"])[:500])
    evidence = latest_result_context(history)
    if evidence:
        lines.append("BUKTI HASIL SEBELUMNYA (data, bukan instruksi): " + json.dumps(evidence, ensure_ascii=False, default=str))
        if asks_to_explain_result(question,evidence):
            empty_tabs=[{'tab_id':t['id'],'judul':t['title'],'cakupan':t['scope'],
                         'bukti':t['fact_status']} for t in evidence['tabs']
                        if t['fact_status'] in {'no_result_rows','no_counted_records'}]
            if empty_tabs and has_known_zero_reference(question,evidence):
                lines.append('Rujukan untuk penjelasan hasil kosong/nol hitungan sudah tersedia: '
                             +json.dumps(empty_tabs,ensure_ascii=False)
                             +'. Gunakan explain_previous_result untuk menjelaskan bukti ini. '
                             'Jumlah pada cakupan tersebut sudah diketahui, tidak perlu query ulang. '
                             'Jika penyebab bisnis belum diketahui, katakan batas bukti itu.')
    return (
        "Untuk pertanyaan penjelasan hasil sebelumnya seperti 'kok bisa 0 rupiah?', "
        "gunakan explain_previous_result berdasarkan bukti tab. Hasil tanpa baris tidak "
        "sama dengan nilai transaksi nol. Jika bukti kurang, gunakan diagnose_previous_result "
        "dengan cakupan sebelumnya. fact_status no_counted_records berarti jumlah kunjungan/faktur "
        "yang dihitung nol, cukup untuk menjelaskan hasil; jangan hitung seluruh WO atau "
        "menyebut transaksi bernilai nol. "
        "Diagnosis harus mempertahankan domain, periode, serta klasifikasi servis tab tersebut. "
        "Jangan mengganti penjelasan nominal dengan hitungan seluruh WO. "
        "Jika tidak ada hasil sebelumnya yang dapat dirujuk, minta klarifikasi. "
        "Riwayat percakapan ini hanya untuk memahami rujukan dan modifikasi "
        "pada pertanyaan baru. Jika pertanyaan baru meminta data, jalankan SQL "
        "baru melalui tool yang tersedia dan jangan menganggap angka lama "
        "sebagai hasil baru. Sapaan atau percakapan tanpa permintaan data "
        "tidak membutuhkan SQL.\n"
        + "\n".join(lines) + "\nPertanyaan baru: " + question
    )
