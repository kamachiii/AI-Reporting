"""fanout_engine.py — Mesin Dekomposisi Kueri Multi-Domain & Multi-Tab (3S).

Komponen ini mendeteksi pertanyaan umum/makro dealer otomotif dan memecahnya
secara proaktif menjadi pilar operasional 3S (Sales, Service, Sparepart) tanpa
memaksa pengguna memilih tombol klarifikasi kaku.
"""

from typing import Optional, Dict, Any, List
import re
from app.services.result_semantics import money_rank
import json
import logging
from app.models.result_contract import CanonicalResultContract
from app.services.result_normalizer import ResultNormalizer
from app.services.scope_resolver import SemanticScopeResolver
from app.services.waktu_tenant import tahun_ini

logger = logging.getLogger(__name__)

# Aturan deteksi kueri makro dealer yang membutuhkan multi-tab 3S
FANOUT_RULES: List[Dict[str, Any]] = [
    {
        "category": "penjualan",
        "trigger_patterns": [
            r"\b(?:penjualan|omzet|omset|pendapatan|revenue|transaksi)\b",
            r"\b(?:berapa|total|data|rekap|ringkasan)\s+(?:penjualan|omzet|omset|pendapatan)\b",
            r"\b(?:semua|seluruh)\s+data\b",
            r"\bdata\s+(?:semua|seluruh)\b",
            r"\b(?:semua|seluruh)\s+divisi\b",
            r"\b(?:rekap|performa|kinerja)\s+(?:semua|seluruh|dealer)\b",
            r"^(?:gw\s+mau\s+|minta\s+|tampilkan\s+)?(?:semua|seluruh)(?:\s+data)?$",
        ],
        # Jika salah satu qualifier ini ada, pertanyaan SUDAH SPESIFIK -> Jalankan single query normal!
        "qualifiers": [
            "unit", "mobil", "motor", "kendaraan", "chassis", "norangka", "tipe mobil", "model mobil",
            "part", "sparepart", "suku cadang", "aksesoris", "oli", "ban",
            "servis", "service", "bengkel", "jasa", "mekanik", "wo", "pkb"
        ],
        "mode": "3s",
        "domains": [
            {
                "id": "unit",
                "title": "Unit Kendaraan",
                "icon": "Car",
                "focus": "Penjualan unit kendaraan (mobil baru/bekas)",
                "hint": "Gunakan tabel 'untt_penjualan' (filter untt_penjualan.batal = false AND untt_penjualan.retur = false). Nilai omzet = SUM(hjakhir), jumlah unit = COUNT(*).",
            },
            {
                "id": "service",
                "title": "Jasa Servis Bengkel",
                "icon": "Wrench",
                "focus": "Pendapatan jasa servis & perawatan bengkel",
                "hint": "Agregasikan kunjungan srvt_wo dan faktur srvt_faktur secara terpisah. Kembalikan jumlah_kunjungan_wo = COUNT(DISTINCT w.nomor), jumlah_faktur_servis = COUNT(DISTINCT f.nomor), dan omzet_faktur_servis = COALESCE(SUM(f.grandtotal), 0). Terapkan periode pada tanggal WO untuk kunjungan dan tanggal faktur untuk jumlah/omzet faktur; kecualikan batal pada tabel sumber masing-masing. Jangan gabungkan tabel rincian pekerjaan ke agregat faktur atau menyebut jumlah komponen detail sebagai omzet faktur. Jika perlu menyaring jenis pekerjaan, gunakan EXISTS atau IN berdasarkan nomor_wo agar setiap faktur dihitung satu kali.",
            },
            {
                "id": "part",
                "title": "Suku Cadang & Sparepart",
                "icon": "Package",
                "focus": "Penjualan suku cadang, pelumas, dan aksesoris melalui bengkel",
                "hint": "Untuk komponen parts pada faktur servis gunakan srvt_fakturdetail jenis=1, SUM(subtotal) sebagai nilai DPP dan SUM(qty) sebagai kuantitas. Tanggal/status dari srvt_faktur melalui nomor_faktur. Ini komponen faktur servis, bukan revenue tambahan di atas grandtotal. Counter/shop adalah sumber berbeda bila diminta. nama_tasklist menjelaskan pekerjaan, bukan identitas pasti produk.",
            },
        ]
    },
    {
        "category": "stok",
        "trigger_patterns": [
            r"\b(?:stok|stock|persediaan|sisa|gudang|inventory)\b",
            r"\b(?:berapa|total|data|sisa)\s+(?:stok|persediaan)\b",
        ],
        "qualifiers": [
            "mobil", "motor", "kendaraan", "chassis", "norangka", "vin",
            "part", "sparepart", "suku cadang", "oli", "filter", "ban"
        ],
        "mode": "2s",
        "domains": [
            {
                "id": "stok_unit",
                "title": "Stok Unit Kendaraan",
                "icon": "Car",
                "focus": "Persediaan fisik unit mobil di dealer",
                "hint": "Stok fisik unit memakai saldo stockawal+masuk-keluar pada untt_stockfisikkendaraan, periode terakhir tersedia dalam scope lokasi/cabang. Seluruh master kendaraan bukan stok ready; jika diminta ready gunakan sumber/status ketersediaan yang terkonfirmasi.",
            },
            {
                "id": "stok_part",
                "title": "Stok Sparepart Gudang",
                "icon": "Package",
                "focus": "Persediaan komponen dan suku cadang di gudang/bengkel",
                "hint": "Gunakan snapshot srvt_stockparts pada satu periode terakhir tersedia per identitas lokasi/cabang lengkap. Saldo fisik=stockawal+masuk-keluar, SUM saldo untuk total kuantitas. COUNT SKU adalah ukuran berbeda, jangan menjumlah saldo antar-periode.",
            },
        ]
    },
    {
        "category": "pembelian",
        "trigger_patterns": [
            r"\b(?:pembelian|pengadaan|kulakan|beli)\b",
            r"\b(?:berapa|total|data)\s+(?:pembelian|pengadaan)\b",
        ],
        "qualifiers": [
            "unit", "mobil", "motor", "kendaraan", "atpm", "distributor",
            "part", "sparepart", "suku cadang", "vendor"
        ],
        "mode": "2s",
        "domains": [
            {
                "id": "beli_unit",
                "title": "Pembelian Unit Kendaraan",
                "icon": "Car",
                "focus": "Pengadaan unit mobil dari distributor/ATPM",
                "hint": "Gunakan tabel 'untt_pembelian' (filter untt_pembelian.batal = false). Total nominal pembelian = SUM(hpunit), total unit = COUNT(nomor).",
            },
            {
                "id": "beli_part",
                "title": "Pembelian Sparepart",
                "icon": "Package",
                "focus": "Pengadaan suku cadang & bahan bengkel",
                "hint": "Gunakan tabel 'srvt_stockparts' (kolom masuk > 0) atau tabel pengadaan part terkait.",
            },
        ]
    },
]


def _is_verification_question(question: str) -> bool:
    """Deteksi apakah pertanyaan pengguna merupakan pertanyaan verifikasi/audit kebenaran data."""
    if not question:
        return False
    q = re.sub(r'[?!.,;:\'"]+', ' ', question.lower()).strip()
    q = re.sub(r'\s+', ' ', q)

    patterns = [
        # Pertanyaan diawali/mengandung apakah/apa/kamu/anda + konfirmasi kebenaran/validitas data
        r"\b(?:apakah|apa)\b.*(?:data|laporan|tabel|angka|perhitungan|perbandingan|hasil)?.*\b(?:sudah\s+benar|sudah\s+tepat|sudah\s+sesuai|benar|bener|beneran|valid|akurat|tepat)\b",
        # Pola "bener ini datanya", "bener ga datanya", "beneran nih datanya", "valid ga datanya"
        r"\b(?:bener|benar|beneran|valid|akurat|tepat)\b.*\b(?:datanya|angkanya|tabelnya|ini|itu|laporannya|hasilnya)\b",
        # Pola "datanya bener?", "ini bener?", "angkanya valid?"
        r"\b(?:ini|itu|datanya|angkanya|tabelnya|laporannya|hasilnya)\b.*\b(?:sudah\s+bener|sudah\s+benar|bener|benar|beneran|valid|akurat|tepat)\b",
        # Pola interogatif penegasan user: "loh saya tanya bener ini datanya?", "saya tanya bener gak datanya?", "yakin ini bener?"
        r"\b(?:loh\s+)?(?:saya\s+)?(?:nanya|tanya)\b.*\b(?:bener|benar|beneran|valid|akurat)\b",
        r"\b(?:kamu\s+)?(?:yakin|pasti)\b.*\b(?:bener|benar|beneran|valid|akurat|tepat)\b",
        # Pola konfirmasi keheranan: "beneran ini?", "beneran segini?", "bener segini angkanya?", "beneran datanya?"
        r"\b(?:beneran|bener|benar)\s+(?:ini|segini|ga|gak|nggak|nih|tuh|sih|datanya|angkanya)\b",
        # Pertanyaan langsung verifikasi data
        r"^(?:apakah\s+)?(?:data|laporan|angka|hasil|perbandingan).*(?:benar|bener|beneran|valid|akurat|tepat)\??$",
        r"^(?:bener|benar|beneran)\s+(?:ga|gak|nggak)?\s*(?:sih|nih|tuh)?\??$",
        r"^bener(?:an)?\s*\??$",
    ]
    return any(bool(re.search(p, q)) for p in patterns)


def cek_apakah_perlu_fanout(question: str) -> Optional[Dict[str, Any]]:
    """Cek apakah pertanyaan bersifat umum sehingga perlu didekomposisi (Fan-Out).
    
    Returns:
        Dict konfigurasi Fan-Out jika cocok, atau None jika pertanyaan spesifik.
    """
    q_lower = (question or "").strip().lower()
    if not q_lower or len(q_lower) < 4:
        return None

    # Jangan picu fanout jika pertanyaan adalah verifikasi/audit data
    if _is_verification_question(question):
        return None

    # Jika kueri adalah perbandingan antar periode / tahun (mis. 2024 vs 2025),
    # kueri ini adalah komparasi temporal Gaya 1 (tabel tunggal perbandingan),
    # BUKAN kueri makro dealer multi-tab 3S divisi operasional!
    if _ekstrak_dua_periode(question) is not None:
        return None

    for rule in FANOUT_RULES:
        # 1. Apakah memicu pola kueri umum?
        is_triggered = any(re.search(p, q_lower) for p in rule["trigger_patterns"])
        if not is_triggered:
            continue

        # 2. Apakah user sudah menyertakan kata penjelas spesifik?
        has_qualifier = any(re.search(rf"\b{re.escape(q)}\b", q_lower) for q in rule["qualifiers"])
        if has_qualifier:
            # Sudah spesifik, jalankan query tunggal biasa
            continue

        # Cocok untuk Fan-Out Multi-Tab!
        return {
            "category": rule["category"],
            "mode": rule["mode"],
            "domains": rule["domains"]
        }

    return None



# Batas tab fanout: cukup untuk ringkasan eksekutif, bounded untuk pool/LLM.
MAKS_TAB_FANOUT = 6

# Konjungsi pemisah permintaan (diperluas: 'sama', 'dengan', koma).
POLA_KONJUNGSI = r"\b(?:dan|serta|sekaligus|sama|dengan|terhadap|versus|vs|dibanding|dibandingkan)\b|,"

ENTITY_TAXONOMY: Dict[str, Dict[str, Any]] = {
    "mobil": {
        "patterns": [r"\b(?:mobil|unit|kendaraan|chassis|norangka|tipe\s+mobil|model\s+mobil|penjualan|omzet|omset|revenue|spk)\b"],
        "title_default": "Unit Kendaraan",
        "icon": "Car",
        "hint": "Gunakan tabel 'untt_penjualan' (filter untt_penjualan.batal = false AND untt_penjualan.retur = false). Nilai omzet = SUM(hjakhir), jumlah unit = COUNT(*)."
    },
    "customer": {
        "patterns": [r"\b(?:customer|pelanggan|konsumen|pembeli|klien)\b"],
        "title_default": "Data Pelanggan",
        "icon": "Users",
        "hint": "Gunakan untt_penjualan p JOIN untt_pesanankendaraan spk ON p.nomor_pesanan = spk.nomor JOIN glbm_customer c ON spk.nomor_customer = c.nomor (tampilkan c.nama)."
    },
    "servis": {
        "patterns": [r"\b(?:servis|service|bengkel|pkb|wo|perawatan|mekanik|pekerjaan)\b"],
        "title_default": "Jasa Servis Bengkel",
        "icon": "Wrench",
        "hint": (
            "Untuk kunjungan gunakan srvt_wo w; untuk jumlah faktur dan omzet resmi gunakan "
            "srvt_faktur f LEFT JOIN srvt_wo w ON f.nomor_wo = w.nomor. Hitung "
            "COUNT(DISTINCT w.nomor) untuk kunjungan, COUNT(DISTINCT f.nomor) untuk faktur, "
            "dan SUM(f.grandtotal) untuk omzet faktur. Filter kunjungan berdasarkan tanggal WO "
            "dan metrik faktur berdasarkan tanggal faktur, serta kecualikan batal pada sumbernya. "
            "Jangan gabungkan tabel detail pekerjaan ke agregat faktur atau menyebut jumlah "
            "komponen jasa/part/bahan sebagai omzet faktur. Untuk metrik komponen detail yang "
            "diminta secara eksplisit, gunakan srvt_wodetail secara terpisah. "
            "Untuk filter servis berkala kilometer, sesuaikan interval dengan permintaan "
            "pengguna, bukan selalu 20.000 KM. Pada d.nama_tasklist, cocokkan ejaan bertitik, tanpa titik dan K "
            "dengan batas awal teks atau spasi agar 20K tidak mencocokkan 120K/220K. "
            "Pilih nomor WO melalui EXISTS berkorelasi atau IN SELECT DISTINCT dari "
            "srvt_wodetail agar beberapa pekerjaan tidak menggandakan omzet faktur. "
            "Untuk rincian bulanan, agregasikan kunjungan menurut w.tanggal dan faktur "
            "menurut f.tanggal dalam CTE terpisah lalu gabungkan periode bulan. "
            "Tanpa batas tahun, DATE_TRUNC('month', tanggal) mempertahankan tahun "
            "dan bulan, jangan menyatukan Januari dari tahun berbeda."
        )
    },
    "sparepart": {
        "patterns": [r"\b(?:part|parts|sparepart|suku\s+cadang|aksesoris|oli|ban)\b"],
        "title_default": "Suku Cadang & Sparepart",
        "icon": "Package",
        "hint": "Gunakan tabel 'srvt_wodetail' (filter part > 0) atau 'prtt_penjualan'."
    },
    "stok": {
        "patterns": [r"\b(?:stok|stock|persediaan|gudang|inventory)\b"],
        "title_default": "Persediaan & Stok",
        "icon": "Layers",
        "hint": "Gunakan tabel 'untt_datakendaraan' (filter nopenjualan IS NULL OR nopenjualan = '') untuk unit ready stock atau 'srvt_stockparts' untuk sparepart."
    },
    "pembelian": {
        "patterns": [r"\b(?:pembelian|pengadaan|kulakan|beli\s+unit|beli\s+part|supplier|vendor)\b"],
        "title_default": "Pembelian Unit",
        "icon": "ShoppingBag",
        "hint": "Gunakan tabel 'untt_pembelian' (filter untt_pembelian.batal = false)."
    },
    "sales": {
        "patterns": [r"\b(?:sales|salesman|wiraniaga|tenaga\s+penjual)\b"],
        "title_default": "Performa Salesman",
        "icon": "TrendingUp",
        "hint": "Gunakan untt_penjualan p JOIN untm_salesman s ON p.kode_salesman = s.kode (kolom nama: s.nama, omzet: SUM(p.hjakhir))."
    }
}


def cocokkan_entitas_per_bagian(question: str) -> list:
    """Pecah pertanyaan per konjungsi, cocokkan tiap bagian ke entitas.

    Return list [(bagian_teks, kunci_entitas)] yang cocok (bisa kosong).
    Murni (tanpa I/O) agar mudah di-test; dipakai deteksi regex DAN
    keputusan fallback intent-LLM di vanna_engine.
    """
    q_lower = (question or "").strip().lower()
    if not q_lower or len(q_lower) < 5:
        return []
    bagian = [p.strip() for p in re.split(POLA_KONJUNGSI, q_lower) if p.strip()]
    if len(bagian) < 2:
        return []
    hasil = []
    # A metric (omzet/faktur) does not name the vehicle-sales domain. Bind a
    # neutral metric fragment to the single explicit operational domain.
    qualified_service = bool(re.search(r"\b(?:servis|service|bengkel|pkb|wo|mekanik|pekerjaan)\b", q_lower))
    qualified_vehicle = bool(re.search(r"\b(?:mobil|unit|kendaraan|penjualan|spk)\b", q_lower))
    for potong in bagian:
        if (re.search(r"\b(?:servis|service|bengkel|pkb|wo|mekanik|pekerjaan)\b", potong)
                and not re.search(r"\b(?:mobil|unit|kendaraan|penjualan|spk)\b", potong)):
            hasil.append((potong, "servis"))
            continue
        if (qualified_service and not qualified_vehicle
                and re.search(r"\b(?:omzet|omset|revenue|pendapatan|faktur|jasa)\b", potong)
                and not re.search(r"\b(?:part|sparepart|stok|customer|pelanggan|salesman)\b", potong)):
            hasil.append((potong, "servis"))
            continue
        for ent, data in ENTITY_TAXONOMY.items():
            if any(re.search(p, potong) for p in data["patterns"]):
                hasil.append((potong, ent))
                break
    return hasil


def _tentukan_judul(part_text: str, ent_key: str) -> str:
    ent_info = ENTITY_TAXONOMY[ent_key]
    num_match = re.search(r"\b(\d+)\b", part_text)
    num_prefix = f"{num_match.group(1)} " if num_match else ""

    if ent_key == "mobil":
        if "terlaris" in part_text or "terbanyak" in part_text:
            return f"{num_prefix}Mobil Terlaris".strip()
        elif "stok" in part_text:
            return "Stok Unit Mobil"
        return f"{num_prefix}Penjualan Mobil".strip() if num_prefix else ent_info["title_default"]
    elif ent_key == "customer":
        if "teratas" in part_text or "terbesar" in part_text or "terbanyak" in part_text or "loyal" in part_text:
            return f"{num_prefix}Pelanggan Teratas".strip()
        return f"{num_prefix}Data Pelanggan".strip() if num_prefix else ent_info["title_default"]
    elif ent_key == "servis":
        if "pendapatan" in part_text or "omzet" in part_text:
            return "Pendapatan Servis Bengkel"
        return ent_info["title_default"]
    elif ent_key == "sparepart":
        if "stok" in part_text:
            return "Stok Suku Cadang"
        return ent_info["title_default"]
    elif ent_key == "sales":
        return f"{num_prefix}Top Salesman".strip() if num_prefix else ent_info["title_default"]
    return ent_info["title_default"]


def bangun_domain_dari_entitas(permintaan: list) -> list:
    """[(teks_bagian, kunci_entitas)] -> domains fanout (kunci valid, cap).

    Dipakai jalur regex maupun fallback intent-LLM agar judul/ikon/hint
    konsisten. Entitas duplikat dibuang, jumlah dibatasi MAKS_TAB_FANOUT.
    """
    domains = []
    terlihat = set()
    for part, ent in (permintaan or []):
        if ent not in ENTITY_TAXONOMY or ent in terlihat:
            continue
        terlihat.add(ent)
        judul = _tentukan_judul(part or "", ent)
        domains.append({
            "id": f"sub_{ent}",
            "title": judul,
            "icon": ENTITY_TAXONOMY[ent]["icon"],
            "user_scope": part,
            "focus": f"Analisis data {judul} berdasarkan permintaan: '{part}'",
            "hint": ENTITY_TAXONOMY[ent]["hint"],
        })
        if len(domains) >= MAKS_TAB_FANOUT:
            break
    return domains


def cek_apakah_minta_multi_query(question: str) -> Optional[Dict[str, Any]]:
    """Deteksi apakah pengguna secara eksplisit meminta beberapa laporan berbeda dalam satu kueri (Dynamic Multi-Query).
    
    Hanya aktif jika pengguna meminta lebih dari satu topik/entitas data operasional yang berbeda.
    Contoh:
    - 'tampilkan 5 mobil terlaris dan 5 pelanggan teratas' -> Multi-Query (2 Tab)
    - 'tampilkan penjualan mobil dan servis bengkel' -> Multi-Query (2 Tab)
    - 'berapa total penjualan tahun 2025?' -> None (Single Query normal!)
    """
    q_lower = (question or "").strip().lower()
    if not q_lower or len(q_lower) < 5:
        return None

    # Jangan picu multi-query jika pertanyaan adalah verifikasi/audit data
    if _is_verification_question(question):
        return None

    # Jika perbandingan antar periode tanpa kata terpisah, itu komparasi temporal single query
    if _ekstrak_dua_periode(question) is not None:
        if not re.search(r"\b(?:terpisah|pisahkan|dipisah|pisah|pecah|masing-masing\s+tabel|tiap\s+tabel|per\s+tabel)\b", q_lower):
            return None

    # Pecah N-bagian; picu bila >= 2 entitas BISNIS BERBEDA (cap MAKS_TAB_FANOUT)
    cocok = cocokkan_entitas_per_bagian(question)
    unik = []
    for _potong, ent in cocok:
        if ent not in unik:
            unik.append(ent)
    if len(unik) < 2:
        return None

    domains = bangun_domain_dari_entitas(cocok)
    if len(domains) < 2:
        return None

    return {
        "category": "multi_request",
        "mode": "dynamic_multi",
        "domains": domains,
    }


def _ekstrak_temporal_dari_pertanyaan(question: str) -> Optional[str]:
    """Ekstrak constraint temporal (tahun/bulan/range) dari pertanyaan user untuk diterapkan ke semua sub-domain."""
    q_lower = (question or "").lower()

    # Tahun eksplisit: "tahun 2024", "di 2024", "2024"
    tahun_match = re.findall(r"\b(20[1-3][0-9])\b", q_lower)
    if tahun_match:
        # Deduplikasi sambil pertahankan urutan
        seen = []
        for y in tahun_match:
            if y not in seen:
                seen.append(y)
        if len(seen) == 1:
            return (
                f"CRITICAL TEMPORAL CONSISTENCY: The user's question specifies year {seen[0]}. "
                f"You MUST apply a date/year filter for year {seen[0]} to EVERY sub-domain query without exception. "
                f"Use WHERE clauses like: EXTRACT(YEAR FROM tanggal) = {seen[0]} or tanggal >= '{seen[0]}-01-01' AND tanggal < '{int(seen[0])+1}-01-01'. "
                f"Do NOT return all-time data for any sub-domain."
            )
        else:
            years_str = ", ".join(seen)
            return (
                f"CRITICAL TEMPORAL CONSISTENCY: The user's question references years {years_str}. "
                f"Each sub-domain query MUST filter by the relevant year(s) mentioned in the question. "
                f"Do NOT return all-time data for any sub-domain."
            )

    # Bulan eksplisit: "bulan januari 2024", "mei 2025"
    bulan_match = re.search(
        r"\b(?:bulan\s+)?(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember)"
        r"\s+(20[1-3][0-9])\b", q_lower
    )
    if bulan_match:
        return (
            f"CRITICAL TEMPORAL CONSISTENCY: The user specifies {bulan_match.group(1)} {bulan_match.group(2)}. "
            f"Apply this month+year filter to EVERY sub-domain query."
        )

    # Frasa relatif: "tahun ini", "tahun lalu", "bulan ini"
    # Fase 1.4: tahun dihitung di zona data tenant dan ditulis sebagai rentang literal. CURRENT_DATE memakai jam
    # dan zona server database tenant, yang bisa berbeda (mis. 31 Desember malam WIB sudah 1 Januari di sana).
    if any(w in q_lower for w in ["tahun ini", "tahun berjalan", "saat ini"]):
        tahun = tahun_ini()
        return (
            f"CRITICAL TEMPORAL CONSISTENCY: The user asks about 'this year' (tahun ini), which is {tahun}. "
            f"Apply <date_column> >= '{tahun}-01-01' AND <date_column> < '{tahun + 1}-01-01' to EVERY sub-domain "
            "query. Do not use CURRENT_DATE or NOW()."
        )
    if any(w in q_lower for w in ["tahun lalu", "tahun kemarin"]):
        tahun = tahun_ini() - 1
        return (
            f"CRITICAL TEMPORAL CONSISTENCY: The user asks about 'last year' (tahun lalu), which is {tahun}. "
            f"Apply <date_column> >= '{tahun}-01-01' AND <date_column> < '{tahun + 1}-01-01' to EVERY sub-domain "
            "query. Do not use CURRENT_DATE or NOW()."
        )

    return None


def susun_multi_sql_prompt(question: str, fanout_info: Dict[str, Any], context_text: str) -> str:
    """Menyusun 1 prompt tunggal ke LLM untuk menghasilkan SQL semua sub-domain dalam bentuk JSON."""
    domains = fanout_info["domains"]
    domain_instructions = []
    json_keys = []
    
    for d in domains:
        d_id = d["id"]
        json_keys.append(f'"{d_id}": "SELECT ..."')
        focus_text = d.get('focus', d.get('title', ''))
        hint_text = d.get('hint', '')
        domain_instructions.append(
            f"- Sub-Domain '{d_id}' ({d['title']}):\n"
            f"  Fokus: {focus_text}\n"
            f"  Petunjuk: {hint_text}"
        )
        
    domain_text = "\n".join(domain_instructions)
    json_sample = "{\n  " + ",\n  ".join(json_keys) + "\n}"

    if fanout_info.get("category") == "rincian_terpisah":
        intro = (
            f'The user requested detailed transaction breakdowns separated by period: "{question}"\n\n'
            "Generate an independent, valid PostgreSQL SELECT query for each requested period:\n"
        )
    elif fanout_info.get("category") == "multi_request":
        intro = (
            f'The user requested multiple specific reports in a single query: "{question}"\n\n'
            "Generate an independent, valid PostgreSQL SELECT query for each requested report below:\n"
        )
    else:
        intro = (
            f'The user asked a multi-domain dealership question: "{question}"\n\n'
            "To provide a comprehensive 360-degree overview, generate a separate, valid PostgreSQL SELECT query for each of the following sub-domains:\n"
        )

    # Injeksi constraint temporal agar konsisten di semua sub-domain
    temporal_rule = _ekstrak_temporal_dari_pertanyaan(question)
    temporal_block = f"\n{temporal_rule}\n" if temporal_rule else ""

    prompt = f"""You are a PostgreSQL expert for an automotive dealership DMS (Dealer Management System).
{intro}{domain_text}

Relevant Database Context & Rules:
{context_text}
{temporal_block}
CRITICAL REQUIREMENTS:
1. Respond ONLY with a valid JSON object where the keys correspond to the sub-domain IDs ({", ".join(d["id"] for d in domains)}).
2. Each value must be a valid, executable PostgreSQL SELECT query string.
3. Apply correct status filters (e.g. batal = false, retur = false where applicable).
4. Do NOT combine these queries using UNION or CROSS JOIN. Each query must be independent.
5. Wrap the JSON in a markdown codeblock ```json ... ```.
6. CRITICAL TEMPORAL GROUPING: Tables ('srvt_wo', 'untt_penjualan', 'srvt_stockparts', etc.) do NOT have a column named 'bulan' or 'tahun'. For monthly grouping, you MUST use EXTRACT(MONTH FROM tanggal) AS bulan or to_char(tanggal, 'YYYY-MM'). NEVER reference a non-existent column 'bulan' directly.
7. CRITICAL PERIODIC SERVICE FILTERING: For kilometer-based periodic service (e.g. 20.000 KM / 20K), NEVER use loose '%20K%' alone because it will erroneously match '120K' and '220K'. Always explicitly exclude them: ((nama_tasklist ILIKE '% 20.000%' OR nama_tasklist ILIKE '20.000%' OR nama_tasklist ILIKE '% 20K%' OR nama_tasklist ILIKE '20K%' OR nama_tasklist ILIKE '%(20K)%') AND nama_tasklist NOT ILIKE '%120K%' AND nama_tasklist NOT ILIKE '%220K%' AND nama_tasklist NOT ILIKE '%120.000%' AND nama_tasklist NOT ILIKE '%220.000%').
8. CRITICAL SALESMAN SCHEMA: 'untt_penjualan' does NOT have a column named 'salesman'. To query salesman, JOIN untm_salesman s ON untt_penjualan.kode_salesman = s.kode, and select s.nama.
9. HPP/MARGIN: hpunit is stored gross purchase value, not automatically accounting cost. Use the selected verified report/ledger definition, or ask a specific clarification. Never label gross selling-minus-purchase value as official profit without evidence. Preserve cost coverage and JOIN cardinality.
10. PARTS: nama_tasklist describes a job, not a verified product identity. Service invoice parts use srvt_fakturdetail jenis=1, kode_referensi, qty and subtotal under the verified branch mapping; date/status from invoice header. Counter/shop and WO components are distinct sources. Do not add invoice parts again on top of grandtotal.
11. CRITICAL UNIT READY STOCK SCHEMA: For ready stock unit in warehouse / inventory, use physical table 'untt_datakendaraan' (filter nopenjualan IS NULL OR nopenjualan = ''). NEVER use the view 'vw_inventorystockunit' (which violates query complexity budgets and takes tens of seconds).

Format:
```json
{json_sample}
```
"""
    return prompt


def sanitasi_kueri_kilometer(sql: str) -> str:
    """Mencegah polusi data servis berkala kilometer (seperti %10K% mencocokkan 110K/100K, %20K% mencocokkan 120K/220K)
    untuk SEMUA kelipatan kilometer secara universal dengan kedalaman AST rendah."""
    if not sql:
        return sql

    def _replace_km_or(m):
        col = m.group(1)
        km_num = m.group(2)
        neg1 = f"1{km_num}"
        neg2 = f"2{km_num}"
        extra_neg = f" AND {col} NOT ILIKE '%100%'" if km_num == "10" else ""
        return (
            f"({col} ILIKE '%{km_num}.000%' OR {col} ILIKE '% {km_num}K%' OR {col} ILIKE '%({km_num}K)%') "
            f"AND {col} NOT ILIKE '%{neg1}%' AND {col} NOT ILIKE '%{neg2}%'{extra_neg}"
        )

    # 1. Ganti klausa OR: (d.nama_tasklist ILIKE '%20.000%' OR d.nama_tasklist ILIKE '%20K%')
    sql = re.sub(
        r"\(\s*([a-zA-Z0-9_.]*nama_tasklist)\s+ILIKE\s+'%(\d+)\.?000%'\s+OR\s+\1\s+ILIKE\s+'%(\d+)K%'\s*\)",
        lambda m: _replace_km_or(m) if m.group(2) == m.group(3) else m.group(0),
        sql,
        flags=re.IGNORECASE
    )

    # 2. Ganti pola tunggal '%<N>K%' tanpa spasi di depan: d.nama_tasklist ILIKE '%20K%'
    def _replace_km_single(m):
        col = m.group(1)
        km_num = m.group(2)
        neg1 = f"1{km_num}"
        neg2 = f"2{km_num}"
        extra_neg = f" AND {col} NOT ILIKE '%100%'" if km_num == "10" else ""
        return (
            f"({col} ILIKE '% {km_num}K%' OR {col} ILIKE '%({km_num}K)%') "
            f"AND {col} NOT ILIKE '%{neg1}%' AND {col} NOT ILIKE '%{neg2}%'{extra_neg}"
        )

    sql = re.sub(
        r"([a-zA-Z0-9_.]*nama_tasklist)\s+ILIKE\s+'%(\d+)K%'",
        _replace_km_single,
        sql,
        flags=re.IGNORECASE
    )

    return sql


def ekstrak_multi_sql(raw_llm_output: str, domain_ids: List[str]) -> Dict[str, str]:
    """Mengekstrak kueri SQL masing-masing domain dari respons JSON LLM."""
    if not raw_llm_output:
        return {}

    cleaned = raw_llm_output.strip()
    
    # Ekstrak dari json codeblock jika ada
    json_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if json_match:
        json_str = json_match.group(1).strip()
    else:
        # Coba cari kurung kurawal pertama dan terakhir
        brace_match = re.search(r"(\{[\s\S]*\})", cleaned)
        json_str = brace_match.group(1).strip() if brace_match else cleaned

    result: Dict[str, str] = {}
    try:
        parsed = json.loads(json_str)
        if isinstance(parsed, dict):
            for d_id in domain_ids:
                val = parsed.get(d_id)
                if isinstance(val, str) and val.strip():
                    sql = val.strip().rstrip(";")
                    result[d_id] = sanitasi_kueri_kilometer(sql)
                elif isinstance(val, dict) and "sql" in val:
                    sql = str(val["sql"]).strip().rstrip(";")
                    result[d_id] = sanitasi_kueri_kilometer(sql)
    except Exception as e:
        logger.warning("Gagal mem-parsing JSON multi-SQL (%s), mencoba ekstraksi regex...", e)
        # Fallback regex untuk masing-masing key
        for d_id in domain_ids:
            pat = rf'"{re.escape(d_id)}"\s*:\s*"((?:[^"\\]|\\.)*)"'
            m = re.search(pat, cleaned)
            if m:
                sql = m.group(1).encode().decode('unicode_escape').strip().rstrip(";")
                result[d_id] = sanitasi_kueri_kilometer(sql)

    return result


def _format_rupiah_singkat(val: float) -> str:
    """Format angka besar ke format Rupiah singkat (Triliun / Miliar / Juta)."""
    try:
        num = float(val)
    except (ValueError, TypeError):
        return f"Rp {val}"

    abs_val = abs(num)
    if abs_val >= 1_000_000_000_000:
        formatted = f"{num / 1_000_000_000_000:.2f}".rstrip('0').rstrip('.').replace(".", ",")
        return f"Rp {formatted} Triliun"
    elif abs_val >= 1_000_000_000:
        formatted = f"{num / 1_000_000_000:.2f}".rstrip('0').rstrip('.').replace(".", ",")
        return f"Rp {formatted} Miliar"
    elif abs_val >= 1_000_000:
        formatted = f"{num / 1_000_000:.2f}".rstrip('0').rstrip('.').replace(".", ",")
        return f"Rp {formatted} Juta"
    elif abs_val >= 1_000:
        return f"Rp {num:,.0f}".replace(",", ".")
    return f"Rp {num:,.0f}"


def _ekstrak_periode_waktu(question: str) -> List[str]:
    """Mengekstrak seluruh tahun atau periode waktu dari kueri."""
    q_lower = (question or "").lower()
    years = re.findall(r"\b(20[1-3][0-9])\b", q_lower)
    seen_years: List[str] = []
    for y in years:
        if y not in seen_years:
            seen_years.append(y)
    if len(seen_years) >= 2:
        return seen_years[-5:] if len(seen_years) > 5 else seen_years

    quarters = re.findall(r"\b(q[1-4]|kuartal\s*[1-4]|triwulan\s*[1-4]|semester\s*[1-2]|s[1-2])\b", q_lower)
    seen_q: List[str] = []
    for q in quarters:
        if q not in seen_q:
            seen_q.append(q)
    if len(seen_q) >= 2:
        return seen_q

    return seen_years or seen_q


def _ekstrak_dua_periode(question: str) -> Optional[tuple[str, str]]:
    """Mengekstrak 2 tahun atau 2 periode waktu dari kueri."""
    periodes = _ekstrak_periode_waktu(question)
    if len(periodes) >= 2:
        return periodes[0], periodes[1]
    return None


def cek_apakah_minta_rincian_terpisah(question: str) -> Optional[Dict[str, Any]]:
    """
    Deteksi apakah user meminta rincian transaksi ditampilkan dalam tabel terpisah per periode (Gaya 2).
    Contoh: 'Tampilkan rincian transaksi penjualan tahun 2024 dan 2025 secara terpisah',
            'Pisahkan tabel pembelian 2025 dan 2026', 'Detail transaksi 2024 dan 2025 terpisah'.
    """
    q_lower = (question or "").lower()
    if not q_lower:
        return None

    # Jangan picu rincian terpisah jika pertanyaan adalah verifikasi/audit data
    if _is_verification_question(question):
        return None

    has_terpisah = bool(re.search(r"\b(?:terpisah|pisahkan|dipisah|pisah|pecah|masing-masing\s+tabel|tiap\s+tabel|per\s+tabel|sendiri-sendiri)\b", q_lower))
    has_rincian = bool(re.search(r"\b(?:rincian|detail|detil|breakdown)\b", q_lower))

    if not (has_terpisah or (has_rincian and bool(re.search(r"\b(?:dan|vs|versus|serta)\b", q_lower)))):
        return None

    periodes = _ekstrak_periode_waktu(question)
    if len(periodes) < 2:
        return None

    p1, p2 = periodes[0], periodes[1]

    topic = "penjualan"
    table_hint = "untt_penjualan"
    date_col = "tanggal"
    if any(w in q_lower for w in ["beli", "pembelian", "kulakan", "pengadaan"]):
        topic = "pembelian"
        table_hint = "untt_pembelian"
        date_col = "tglinvoice"
    elif any(w in q_lower for w in ["servis", "service", "bengkel", "pkb", "wo"]):
        topic = "servis"
        table_hint = "srvt_wo"
        date_col = "tanggal"
    elif any(w in q_lower for w in ["part", "sparepart", "suku cadang"]):
        topic = "sparepart"
        table_hint = "prtt_penjualan"
        date_col = "tanggal"
    elif any(w in q_lower for w in ["unit", "mobil", "motor", "kendaraan"]):
        topic = "penjualan"
        table_hint = "untt_penjualan"
        date_col = "tanggal"

    domains = [
        {
            "id": f"periode_{p}",
            "title": f"Rincian Tahun {p}",
            "icon": "Calendar",
            "focus": f"Daftar detail transaksi {topic} tahun {p}",
            "hint": f"Tampilkan data baris transaksi dari '{table_hint}' pada tahun {p} (filter {date_col} tahun {p}). Batasi LIMIT 50.",
        }
        for p in periodes
    ]

    return {
        "category": "rincian_terpisah",
        "periods": periodes,
        "p1": p1,
        "p2": p2,
        "topic": topic,
        "domains": domains,
    }


def _deteksi_kueri_komparasi_periode(question: str) -> Optional[Dict[str, Any]]:
    """
    Deteksi apakah pertanyaan adalah komparasi antar periode waktu (Gaya 1).
    Contoh: 'bandingkan penjualan tahun 2024 vs 2025', 'pembelian 2025 versus 2026'.
    """
    q_lower = (question or "").lower()
    # Jika sudah minta rincian terpisah, serahkan ke cek_apakah_minta_rincian_terpisah
    if bool(re.search(r"\b(?:terpisah|pisahkan|dipisah|pisah|pecah)\b", q_lower)):
        return None

    has_comp_kw = bool(re.search(r"\b(?:bandingkan|komparasi|perbandingan|versus|vs|growth|pertumbuhan|tren\s+antar|selisih|dibandingkan|dibanding|banding)\b", q_lower))
    periodes = _ekstrak_periode_waktu(question)
    if len(periodes) < 2:
        return None

    has_connector = bool(re.search(r"\b(?:vs|versus|dan|ke|dengan|serta|dibanding)\b", q_lower))
    if not (has_comp_kw or has_connector):
        return None

    p1, p2 = periodes[0], periodes[1]
    topic = "penjualan"
    if any(w in q_lower for w in ["beli", "pembelian", "kulakan", "pengadaan"]):
        topic = "pembelian"
    elif any(w in q_lower for w in ["servis", "service", "bengkel", "pkb"]):
        topic = "servis"
    elif any(w in q_lower for w in ["part", "sparepart", "suku cadang"]):
        topic = "sparepart"
    elif any(w in q_lower for w in ["unit", "mobil", "motor", "kendaraan"]):
        topic = "unit kendaraan"

    return {
        "is_comparison": True,
        "periods": periodes,
        "p1": p1,
        "p2": p2,
        "topic": topic,
    }


def cek_apakah_perlu_komparasi(question: str) -> bool:
    """Deteksi apakah pertanyaan menuntut komparasi/perbandingan antar divisi."""
    q_lower = (question or "").lower()
    if not q_lower or len(q_lower) < 4:
        return False

    # Guard: komparasi temporal satu topik (mis. "penjualan 2023 vs 2024", "bandingkan servis 2023 vs 2024")
    # adalah single query komparasi temporal, BUKAN komparasi antar divisi/cross-domain fanout.
    if _ekstrak_dua_periode(question) is not None:
        entitas_terdeteksi = set()
        for ent, data in ENTITY_TAXONOMY.items():
            if any(re.search(p, q_lower) for p in data["patterns"]):
                entitas_terdeteksi.add(ent)
        if len(entitas_terdeteksi) < 2:
            return False

    # Pola relasional gramatikal universal komparasi antar entitas/divisi
    relational_pattern = r"\b(?:perbandingan|komparasi|bandingkan|rasio|proporsi)\b.*?\b(?:terhadap|dibandingkan|dibanding|dengan|versus|vs|antara)\b"
    if re.search(relational_pattern, q_lower):
        if "divisi" in q_lower:
            return True
        entitas_terdeteksi = set()
        for ent, data in ENTITY_TAXONOMY.items():
            if any(re.search(p, q_lower) for p in data["patterns"]):
                entitas_terdeteksi.add(ent)
        if len(entitas_terdeteksi) >= 2:
            return True

    patterns = [
        r"\b(?:antar|lintas|tiap|per|semua)\s+divisi\b",
        r"\bkontribusi\s+(?:masing-masing|tiap|semua)?\s*divisi\b",
        r"\b(?:unit\s+vs\s+(?:servis|bengkel|part)|servis\s+vs\s+part|bengkel\s+vs\s+part)\b",
        r"\bkomparasi\s+(?:antar\s+)?divisi\b",
        r"\bperforma\s+(?:antar|lintas|tiap|per|semua)\s+divisi\b",
    ]
    return any(re.search(p, q_lower) for p in patterns)


def _is_column_qty(col_name: str) -> bool:
    """Deteksi apakah kolom merepresentasikan kuantitas / volume / banyaknya unit."""
    c = str(col_name).lower().strip()
    if c == "id" or c.endswith("_id") or c.startswith("nomor_") or c.startswith("no_"):
        return False
    if c in ("tahun", "bulan", "periode", "tgl", "tanggal", "divisi", "norangka", "nomor", "nomor_wo", "no_wo", "nomor_pesanan", "no_spk", "nomor_spk"):
        return False
    # Jika mengandung kata-kata penanda harga/mata uang/omzet, BUKAN kolom kuantitas
    if any(m in c for m in ("harga", "omzet", "omset", "nominal", "rupiah", "rp", "nilai", "biaya", "pendapatan", "dpp", "ppn", "hjunit", "hpunit", "hjakhir", "totalestimasibiaya", "grand_total", "grandtotal")):
        return False
    if any(q in c for q in ("volume", "qty", "kuantiti", "kuantitas", "banyak", "count", "kunjungan", "pkb", "transaksi", "item", "wo", "spk")):
        return True
    if "jumlah" in c:
        return True
    if "unit" in c and not any(m in c for m in ("hp", "hj", "harga", "omzet", "nilai", "rupiah", "rp", "biaya")):
        return True
    if c.startswith("total_") and any(q in c for q in ("mobil", "motor", "kendaraan", "unit", "wo", "pkb", "spk", "item")):
        return True
    return False


def _is_column_money(col_name: str) -> bool:
    """Deteksi apakah kolom merepresentasikan nilai nominal uang / mata uang Rupiah."""
    c = str(col_name).lower().strip()
    if c == "id" or c.endswith("_id") or c.startswith("nomor_") or c.startswith("no_"):
        return False
    if c in ("tahun", "bulan", "periode", "tgl", "tanggal", "divisi", "norangka", "nomor", "nomor_wo", "no_wo", "nomor_pesanan", "no_spk", "nomor_spk"):
        return False
    if _is_column_qty(col_name):
        return False
    return any(u in c for u in (
        "grand_total", "grandtotal", "total_servis", "total_sparepart", "total_bahan",
        "omzet", "omset", "harga", "nilai", "biaya", "pendapatan", "jasa",
        "nominal", "rupiah", "rp", "dpp", "ppn", "tarif",
        "subtotal", "saldo", "diskon", "laba", "rugi", "profit", "margin", "piutang", "hutang",
        "hpunit", "hpdpp", "hpppn", "hppbm", "hp_unit", "hjunit", "hjakhir", "totalakhir", "totalestimasibiaya",
        "total_uang", "total_penjualan", "total_pembelian", "total_omzet", "pembelian", "penjualan",
        "sparepart", "bahan"
    ))


def _rank_money_column(col_name: str) -> int:
    """Beri skor prioritas kolom moneter (skor lebih tinggi = representasi omzet total lebih utama)."""
    c = str(col_name).lower().strip()
    if not _is_column_money(c):
        return -1
    # A component remains a component even when its alias starts with total
    # or pendapatan. It must not outrank the complete invoice amount.
    if re.search(r"(?:^|_)(?:jasa|part|sparepart|bahan)(?:_|$)", c):
        return 30
    # Tier 1: Grand total konsolidasi akhir / omzet keseluruhan (100)
    if any(g in c for g in ("grand_total", "grandtotal", "total_omzet", "totalakhir", "hjakhir", "total_uang", "total_servis", "total_biaya")):
        return 100
    if c in ("total_penjualan", "total_pembelian", "total_pendapatan"):
        return 90
    if c in ('hpunit','total_hpunit','nilai_pembelian','nilai_total_pembelian'):
        return 90
    # Tier 2: Primary omzet / revenue (70)
    if any(o in c for o in ("omzet", "omset", "pendapatan", "penjualan", "subtotal")):
        return 70
    # Tier 3: Harga dasar per unit (40)
    if any(h in c for h in ("hjunit", "hpunit", "harga", "nilai", "nominal")):
        return 40
    # Tier 4: Komponen sub-divisi (30)
    if any(s in c for s in ("jasa", "total_sparepart", "sparepart", "total_bahan", "bahan")):
        return 30
    # Tier 5: Potongan, pajak, margin (10)
    return 10


def _rank_qty_column(col_name: str) -> int:
    """Beri skor prioritas kolom kuantitas (skor lebih tinggi = representasi volume fisik lebih utama)."""
    c = str(col_name).lower().strip()
    if not _is_column_qty(c):
        return -1
    if any(q in c for q in ("jumlah_unit", "total_unit", "jumlah_pkb", "total_pkb", "jumlah_wo", "total_wo", "kuantiti_part", "total_qty", "total_transaksi", "jumlah_transaksi", "volume")):
        return 100
    if any(q in c for q in ("qty", "kuantiti", "kuantitas", "count", "kunjungan", "pkb", "wo", "spk", "item")):
        return 70
    return 50


def _is_time_series_breakdown(columns: list, rows: list) -> bool:
    """Deteksi apakah result set merupakan time-series breakdown (per bulan, minggu, kuartal, periode)."""
    if not rows or len(rows) <= 1:
        return False
    time_series_cols = {
        "bulan", "month", "bln", "periode", "period", "minggu", "week",
        "kuartal", "quarter", "qtr", "triwulan", "semester"
    }
    cols_clean = [str(c).lower().strip() for c in columns]
    return any(c in time_series_cols or any(t in c for t in ("bulan", "month", "periode", "minggu", "kuartal", "quarter", "triwulan")) for c in cols_clean)


def _ringkasan_puncak_bulanan(rows: list, columns: list, column_metadata: dict | None = None) -> str:
    """Narasi tren singkat berbasis hasil bulanan, tanpa menyimpulkan penyebab."""
    nama_bulan = (
        "Januari", "Februari", "Maret", "April", "Mei", "Juni",
        "Juli", "Agustus", "September", "Oktober", "November", "Desember",
    )
    cols_lower = [str(col).lower().strip() for col in columns]
    month_idx = next((i for i, col in enumerate(cols_lower)
                      if col in {"bulan", "month", "bln"}), None)
    if month_idx is None:
        return ""

    def as_row_dict(row):
        if isinstance(row, dict):
            return {str(k).lower().strip(): v for k, v in row.items()}
        if isinstance(row, (list, tuple)):
            return dict(zip(cols_lower, row))
        return {}

    month_values = {}
    for row in rows:
        values = as_row_dict(row)
        raw_month = values.get(cols_lower[month_idx])
        try:
            month_num = int(float(raw_month))
        except (TypeError, ValueError):
            continue
        if 1 <= month_num <= 12:
            month_values[month_num] = values
    if len(month_values) < 2:
        return ""

    money_cols = sorted(
        (col for col in cols_lower if money_rank(col,column_metadata,_rank_money_column)>=0),
        key=lambda col:money_rank(col,column_metadata,_rank_money_column), reverse=True,
    )
    qty_cols = sorted(
        (col for col in cols_lower if _is_column_qty(col)),
        key=_rank_qty_column, reverse=True,
    )
    findings = [f"rincian tersedia untuk {len(month_values)} bulan pada hasil"]
    for candidates, label in ((money_cols, "omzet"), (qty_cols, "volume")):
        col = next((name for name in candidates
                    if any(_angka(row.get(name)) is not None for row in month_values.values())), None)
        if not col:
            continue
        measured = [(month, _angka(values.get(col)))
                    for month, values in month_values.items()]
        measured = [(month, value) for month, value in measured if value is not None]
        if not measured:
            continue
        peak = max(value for _, value in measured)
        if len({value for _, value in measured}) == 1:
            continue
        month = min(month for month, value in measured if value == peak)
        month_name = nama_bulan[month - 1]
        if label == "omzet":
            metric_label = ("pendapatan jasa" if re.search(r"(?:^|_)jasa(?:_|$)",col)
                            else "nilai part" if re.search(r"(?:^|_)(?:part|sparepart)(?:_|$)",col)
                            else "nilai bahan" if re.search(r"(?:^|_)bahan(?:_|$)",col)
                            else (column_metadata or {}).get(col,{}).get('label','omzet').lower())
            findings.append(f"{metric_label} tertinggi {month_name} ({_format_rupiah_singkat(peak)})")
        else:
            unit = ("kunjungan" if re.search(r"kunjungan|pkb|(?:^|_)wo(?:_|$)",col) else
                    "faktur" if "faktur" in col else "transaksi" if "transaksi" in col else
                    "baris detail" if "baris" in col else "item" if re.search(r"part|qty|item",col) else
                    "unit" if "unit" in col else "data")
            findings.append(f"volume tertinggi {month_name} ({int(peak):,} {unit})".replace(",", "."))
    return "; ".join(findings)


def _angka(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _cari_kolom_tahun(columns: list) -> Optional[str]:
    """Mencari kolom tahun dengan prioritas eksplisit (tahun/year/thn) sebelum kolom periode/period."""
    cols = [str(c).lower().strip() for c in columns]
    # 1. Prioritas utama: nama kolom persis tahun / year / thn
    for orig, c in zip(columns, cols):
        if c in ("tahun", "year", "thn"):
            return orig
    # 2. Prioritas kedua: kolom mengandung tahun / year / thn
    for orig, c in zip(columns, cols):
        if any(yc in c for yc in ("tahun", "year", "thn")):
            return orig
    # 3. Prioritas ketiga: periode / period
    for orig, c in zip(columns, cols):
        if any(yc in c for yc in ("periode", "period")):
            return orig
    return None


def _agregasi_baris_time_series(rows: list, columns: list, question: str = "", column_metadata: dict | None = None) -> dict:
    """Agregasi volume dan omzet dari seluruh baris time-series (bukan hanya baris terakhir/Desember)."""
    cols_lower = [str(c).lower().strip() for c in columns]

    # Ekstrak tahun target jika ada dalam pertanyaan user
    q_lower = (question or "").lower()
    tahun_matches = re.findall(r"\b(20[1-3][0-9])\b", q_lower)
    target_year = tahun_matches[-1] if tahun_matches else None
    target_year_int = int(target_year) if target_year else None

    def _to_dict(r):
        if isinstance(r, dict):
            return {str(k).lower().strip(): v for k, v in r.items()}
        if isinstance(r, (list, tuple)) and columns:
            return dict(zip(cols_lower, r))
        return {}

    # Filter baris sesuai target year jika data memuat kolom tahun dan merepresentasikan multi-tahun
    records_to_sum = rows
    if target_year_int is not None and len(rows) > 1:
        year_col_found = _cari_kolom_tahun(columns)
        if year_col_found:
            year_col = str(year_col_found).lower().strip()
            matched = []
            for r in rows:
                rd = _to_dict(r)
                val = rd.get(year_col)
                if val is not None:
                    try:
                        if int(float(str(val)[:4])) == target_year_int:
                            matched.append(r)
                    except (ValueError, TypeError):
                        if target_year in str(val):
                            matched.append(r)
            if matched:
                records_to_sum = matched

    # Tentukan kolom qty dan money terbaik menggunakan ranking
    best_money_col = None
    best_money_rank = -1
    best_qty_col = None
    best_qty_rank = -1
    for c in cols_lower:
        from app.services.result_semantics import money_rank
        mr = money_rank(c,column_metadata,_rank_money_column)
        if mr > best_money_rank:
            best_money_rank = mr
            best_money_col = c
        qr = _rank_qty_column(c)
        if qr > best_qty_rank:
            best_qty_rank = qr
            best_qty_col = c

    component_cols = [c for c in cols_lower if any(s in c for s in ("jasa", "total_sparepart", "total_bahan", "sparepart", "bahan")) and not any(g in c for g in ("grand", "totalakhir", "hjakhir"))]
    has_grand_total = any(_rank_money_column(c) >= 70 for c in cols_lower)
    sum_components = (len(component_cols) >= 2 and not has_grand_total)

    total_vol = 0
    total_omz = 0.0
    total_jasa = 0.0
    has_jasa = False

    for r in records_to_sum:
        rd = _to_dict(r)
        # Ambil volume
        if best_qty_col and best_qty_col in rd:
            try:
                total_vol += int(float(rd[best_qty_col] or 0))
            except (ValueError, TypeError):
                pass
        # Ambil omzet
        if sum_components:
            for cc in component_cols:
                if cc in rd:
                    try:
                        total_omz += float(rd[cc] or 0)
                    except (ValueError, TypeError):
                        pass
        elif best_money_col and best_money_col in rd:
            try:
                total_omz += float(rd[best_money_col] or 0)
            except (ValueError, TypeError):
                pass
        # Ambil jasa jika ada
        for k, v in rd.items():
            if "jasa" in str(k).lower() and v is not None:
                has_jasa = True
                try:
                    total_jasa += float(v or 0)
                except (ValueError, TypeError):
                    pass

    # Buat dictionary baris hasil agregasi
    agg_row = {}
    if target_year_int:
        agg_row["tahun"] = target_year_int
    if best_qty_col:
        agg_row[best_qty_col] = total_vol
    if best_money_col:
        agg_row[best_money_col] = total_omz
    if has_jasa:
        agg_row["total_pendapatan_jasa"] = total_jasa
        agg_row["jasa"] = total_jasa

    return agg_row


def _seleksi_baris_target(rows: list, columns: list, question: str):
    """Pilih baris yang paling relevan dengan pertanyaan user (bukan rows[0] buta).

    Ketika hasil SQL mengembalikan banyak baris (mis. per tahun) dan user bertanya
    soal tahun tertentu, fungsi ini mencari baris yang cocok dengan tahun target.
    Jika hasil SQL merupakan breakdown time-series (per bulan, minggu, kuartal),
    seluruh baris periode tersebut diagregasikan secara utuh.
    Jika hanya 1 baris, langsung kembalikan. Jika tidak ditemukan cocok tahun,
    gunakan baris terakhir (paling baru untuk ORDER BY ASC) sebagai fallback.
    """
    if len(rows) <= 1:
        return rows[0] if rows else {}

    # Jika merupakan breakdown time-series, jangan hanya ambil bulan terakhir (Desember)
    if _is_time_series_breakdown(columns, rows):
        return _agregasi_baris_time_series(rows, columns, question)

    # Ekstrak tahun target dari pertanyaan
    q_lower = (question or "").lower()
    tahun_matches = re.findall(r"\b(20[1-3][0-9])\b", q_lower)
    if not tahun_matches:
        # Tidak ada tahun eksplisit -> kembalikan baris terakhir (paling baru)
        return rows[-1]

    # Tahun target: ambil tahun terakhir yang disebut (biasanya yang paling relevan)
    target_year = tahun_matches[-1]
    target_year_int = int(target_year)

    def _get_row_dict(row):
        if isinstance(row, dict):
            return {str(k).lower().strip(): v for k, v in row.items()}
        if isinstance(row, (list, tuple)) and columns:
            return dict(zip([str(c).lower().strip() for c in columns], row))
        return {}

    year_col_found = _cari_kolom_tahun(columns)
    if year_col_found is not None:
        year_col = str(year_col_found).lower().strip()
        # Cari baris yang tahunnya cocok
        for row in rows:
            rd = _get_row_dict(row)
            val = rd.get(year_col)
            if val is not None:
                try:
                    if int(float(str(val)[:4])) == target_year_int:
                        return row
                except (ValueError, TypeError):
                    # Coba string match: "2024" in "2024-01-01"
                    if target_year in str(val):
                        return row

    # Fallback: baris terakhir (paling baru jika diurutkan ASC by tahun)
    return rows[-1]


def _ekstrak_metrik_domain(item: Dict[str, Any], question: str = "") -> tuple[int, float, str, Optional[float]]:
    """Ekstrak volume (int), omzet (float), label (str), dan jasa_val (float/None) dari domain result item."""
    title = item.get("title", item.get("kategori", "Kategori"))
    if "volume" in item or "total_transaksi" in item or "omzet" in item or "total_omzet" in item:
        vol = int(item.get("volume", item.get("total_transaksi", 0)) or 0)
        omz = float(item.get("omzet", item.get("total_omzet", 0.0)) or 0.0)
        raw_jasa = item.get("jasa") if item.get("jasa") is not None else item.get("total_pendapatan_jasa")
        jasa = float(raw_jasa) if raw_jasa is not None else None
        label = "PKB" if any(w in title.lower() for w in ["servis", "service", "bengkel", "wo"]) else (
            "Unit" if any(w in title.lower() for w in ["unit", "mobil", "motor", "kendaraan", "penjualan"]) else (
                "Part" if any(w in title.lower() for w in ["part", "sparepart", "suku cadang"]) else "Transaksi"
            )
        )
        return vol, omz, label, jasa

    rows = item.get("raw_records", []) or item.get("rows", [])
    columns = [str(c).lower() for c in item.get("columns", [])]
    if not rows:
        return 0, 0.0, "Transaksi", None

    if _is_time_series_breakdown(columns, rows):
        target_row = _agregasi_baris_time_series(rows, columns, question, item.get('column_metadata'))
    else:
        target_row = _seleksi_baris_target(rows, columns, question) if question else rows[-1]
    row_dict = target_row if isinstance(target_row, dict) else dict(zip(columns, target_row)) if isinstance(target_row, (list, tuple)) and columns else {}

    # Cari kolom volume & uang terbaik berdasarkan ranking
    best_qty_col = None
    best_qty_rank = -1
    best_money_col = None
    best_money_rank = -1
    jasa_val = None

    for k, v in row_dict.items():
        if v is None:
            continue
        k_l = str(k).lower()
        # Deteksi khusus jasa untuk context Free Service
        if "jasa" in k_l:
            try:
                jasa_val = float(v)
            except (ValueError, TypeError):
                pass

        q_rank = _rank_qty_column(k_l)
        if q_rank > best_qty_rank:
            best_qty_rank = q_rank
            best_qty_col = k

        from app.services.result_semantics import money_rank
        m_rank = money_rank(k_l,item.get('column_metadata'),_rank_money_column)
        if m_rank > best_money_rank:
            best_money_rank = m_rank
            best_money_col = k

    # Hitung volume
    vol = 0
    if "total_full_count" in item and item.get("total_full_count") is not None:
        try:
            vol = int(item["total_full_count"])
        except (ValueError, TypeError):
            pass

    label = "Transaksi"
    if best_qty_col is not None:
        try:
            vol = int(float(row_dict[best_qty_col]))
            clean_label = str(best_qty_col).lower().replace('total_', '').replace('jumlah_', '').replace('_', ' ').strip()
            if clean_label in ('unit terjual', 'unit'):
                label = "Unit"
            elif 'part' in clean_label or 'suku cadang' in clean_label:
                label = "Part"
            elif 'pkb' in clean_label or 'wo' in clean_label or 'servis' in clean_label:
                label = "PKB"
            else:
                label = clean_label.title()
        except (ValueError, TypeError):
            pass

    # STRICT CANONICAL METRICS: Never use len(rows) from preview as business volume
    # Preview query rows are for illustrative/display purposes and must not pollute aggregates.

    # Hitung omzet: prioritaskan grand total / best money col
    omz = 0.0
    if best_money_col is not None:
        try:
            # Jika hanya ada komponen part/jasa/bahan tanpa grand total terpisah, akumulasikan komponen non-overlapping
            component_cols = [k for k in row_dict if any(c in str(k).lower() for c in ("jasa", "total_sparepart", "total_bahan", "sparepart", "bahan")) and not any(g in str(k).lower() for g in ("grand", "totalakhir", "hjakhir"))]
            has_grand_total = any(any(g in str(k).lower() for g in ("grand_total", "grandtotal", "totalakhir", "hjakhir", "total_omzet", "total_uang", "total_servis")) for k in row_dict)
            if len(component_cols) >= 2 and not has_grand_total:
                omz = sum(float(row_dict.get(c) or 0) for c in component_cols)
            else:
                omz = float(row_dict[best_money_col])
        except (ValueError, TypeError):
            pass

    if label == "Transaksi":
        if any(w in title.lower() for w in ["servis", "service", "bengkel", "wo"]):
            label = "PKB"
        elif any(w in title.lower() for w in ["unit", "mobil", "motor", "kendaraan", "penjualan"]):
            label = "Unit"
        elif any(w in title.lower() for w in ["part", "sparepart", "suku cadang"]):
            label = "Part"

    return vol, omz, label, jasa_val


def _ekstrak_volume_dan_omzet_domain(item: Dict[str, Any], question: str = "") -> tuple[int, float, str]:
    """Ekstrak volume (int), omzet (float), dan label volume (str) dari domain result item."""
    vol, omz, label, _ = _ekstrak_metrik_domain(item, question)
    return vol, omz, label


def _tentukan_urutan_domain_dalam_pertanyaan(item_a: Dict[str, Any], item_b: Dict[str, Any], question: str) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Tentukan urutan domain 1 dan 2 berdasarkan penyebutan pertama dalam pertanyaan user dengan batasan kata (word boundary)."""
    q_l = (question or "").lower()
    if not q_l:
        return item_a, item_b

    def _first_pos(item):
        title = item.get("title", item.get("kategori", "")).lower()
        d_id = item.get("id", "").lower()
        terms = [title]
        if d_id:
            terms.append(d_id)
        if any(w in d_id or w in title for w in ["servis", "service", "bengkel", "wo", "pkb"]):
            terms.extend(["service", "servis", "bengkel", "pkb", "wo"])
        if any(w in d_id or w in title for w in ["unit", "mobil", "motor", "kendaraan", "penjualan"]):
            terms.extend(["mobil", "unit", "penjualan", "spk"])
        if any(w in d_id or w in title for w in ["part", "sparepart"]):
            terms.extend(["part", "sparepart", "suku cadang"])
        if any(w in d_id or w in title for w in ["customer", "pelanggan"]):
            terms.extend(["customer", "pelanggan", "konsumen"])

        pos_list = []
        for t in terms:
            m = re.search(rf"\b{re.escape(t)}\b", q_l)
            if m:
                pos_list.append(m.start())
        return min(pos_list) if pos_list else 999999

    pos_a = _first_pos(item_a)
    pos_b = _first_pos(item_b)
    if pos_b < pos_a:
        return item_b, item_a
    return item_a, item_b


def hitung_rasio_dua_domain(d1: Dict[str, Any], d2: Dict[str, Any], question: str = "") -> Dict[str, Any]:
    """Hitung rasio deterministik antara 2 domain operasional dengan penanganan ZeroDivisionError."""
    t1 = d1.get("title", d1.get("kategori", "Domain 1"))
    t2 = d2.get("title", d2.get("kategori", "Domain 2"))

    # Canonical Result Contract normalization
    c1 = ResultNormalizer.normalize(d1, question=question, domain_hint=t1)
    c2 = ResultNormalizer.normalize(d2, question=question, domain_hint=t2)

    safety_ok, safety_reason = SemanticScopeResolver.validate_ratio_safety(c1, c2)

    v1, o1, l1, j1 = _ekstrak_metrik_domain(d1, question)
    v2, o2, l2, j2 = _ekstrak_metrik_domain(d2, question)

    if c1.has_canonical_quantity():
        v1 = c1.get_canonical_quantity_value() or v1
        l1 = c1.business_quantity.unit if c1.business_quantity else l1
    elif not safety_ok:
        v1 = 0

    if c2.has_canonical_quantity():
        v2 = c2.get_canonical_quantity_value() or v2
        l2 = c2.business_quantity.unit if c2.business_quantity else l2
    elif not safety_ok:
        v2 = 0

    if c1.has_canonical_monetary():
        o1 = c1.get_canonical_monetary_value() or o1
    if c2.has_canonical_monetary():
        o2 = c2.get_canonical_monetary_value() or o2

    # Rasio Volume (v1 terhadap v2) dengan ZeroDivisionError guard dan canonical protection
    if not safety_ok:
        vol_ratio = None
        vol_ratio_str = "-"
        vol_pct = None
        vol_pct_str = "-"
    elif v2 > 0:
        vol_ratio = round(v1 / v2, 2)
        vol_ratio_str = f"{vol_ratio:.2f}x".replace(".", ",")
        vol_pct = round((v1 / v2) * 100.0, 1)
        vol_pct_str = f"{vol_pct:.1f}%".replace(".", ",")
    else:
        vol_ratio = None if v1 > 0 else 0.0
        vol_ratio_str = "-" if v1 > 0 else "0,00x"
        vol_pct = None if v1 > 0 else 0.0
        vol_pct_str = "-" if v1 > 0 else "0,0%"

    # Rasio Omzet (o1 terhadap o2) dengan ZeroDivisionError guard
    if not safety_ok:
        omz_ratio = None
        omz_ratio_str = "-"
        omz_pct = None
        omz_pct_str = "-"
    elif o2 > 0:
        omz_ratio = round(o1 / o2, 2)
        omz_ratio_str = f"{omz_ratio:.2f}x".replace(".", ",")
        omz_pct = round((o1 / o2) * 100.0, 1)
        omz_pct_str = f"{omz_pct:.1f}%".replace(".", ",")
    else:
        omz_ratio = None
        omz_ratio_str = "-"
        omz_pct = None
        omz_pct_str = "-"

    v1_display = f"{v1:,} {l1}".replace(",", ".")
    v2_display = f"{v2:,} {l2}".replace(",", ".")

    return {
        "title_1": t1,
        "title_2": t2,
        "volume_1": v1,
        "volume_2": v2,
        "label_1": l1,
        "label_2": l2,
        "omzet_1": o1,
        "omzet_2": o2,
        "jasa_1": j1,
        "jasa_2": j2,
        "volume_ratio": vol_ratio,
        "volume_ratio_formatted": vol_ratio_str,
        "volume_pct": vol_pct,
        "volume_pct_formatted": vol_pct_str,
        "revenue_ratio": omz_ratio,
        "revenue_ratio_formatted": omz_ratio_str,
        "revenue_pct": omz_pct,
        "revenue_pct_formatted": omz_pct_str,
        "comparison_rows": [
            {
                "metrik": "Rasio Volume Transaksi",
                "perbandingan": f"{t1} vs {t2}",
                "rasio": vol_ratio_str,
                "persentase": vol_pct_str,
                "detail": f"{v1_display} berbanding {v2_display}"
            },
            {
                "metrik": "Rasio Pendapatan / Omzet",
                "perbandingan": f"{t1} vs {t2}",
                "rasio": omz_ratio_str,
                "persentase": omz_pct_str,
                "detail": f"{_format_rupiah_singkat(o1)} berbanding {_format_rupiah_singkat(o2)}"
            }
        ]
    }


def susun_tab_komparasi_divisi(domain_results: List[Dict[str, Any]], question: str) -> Optional[Dict[str, Any]]:
    """Menyusun tab tabel komparasi sejajar antar kategori laporan."""
    valid_items = [d for d in domain_results if (d.get("row_count", 0) > 0 or d.get("rows")) and not d.get("error") and d.get("id") != "komparasi"]
    if len(valid_items) <= 1:
        # Komparasi hanya valid jika ada minimal 2 kategori berbeda
        return None

    # Ekstrak target tahun jika ada dalam pertanyaan user
    q_lower = (question or "").lower()
    tahun_matches = re.findall(r"\b(20[1-3][0-9])\b", q_lower)
    target_year = tahun_matches[-1] if tahun_matches else None
    target_year_int = int(target_year) if target_year else None

    # Hitung total volume dan total omzet per kategori
    summary_rows = []
    total_all_omzet = 0.0

    for item in valid_items:
        title = item.get("title", "Kategori")
        rows = item.get("rows", [])
        columns = [str(c).lower() for c in item.get("columns", [])]
        raw_records = item.get("raw_records", [])

        records = raw_records if raw_records else rows

        # Filter baris tahun target jika data memiliki kolom tahun dan merepresentasikan multi-tahun
        records_to_sum = records
        if target_year_int is not None and len(records) > 1:
            year_col_found = _cari_kolom_tahun(columns)
            if year_col_found:
                year_col = str(year_col_found).lower().strip()
                matched_records = []
                for r in records:
                    r_d = {str(k).lower().strip(): v for k, v in r.items()} if isinstance(r, dict) else (dict(zip(columns, r)) if isinstance(r, (list, tuple)) and len(r) == len(columns) else {})
                    val = r_d.get(year_col)
                    if val is not None:
                        try:
                            if int(float(str(val)[:4])) == target_year_int:
                                matched_records.append(r)
                        except (ValueError, TypeError):
                            if target_year in str(val):
                                matched_records.append(r)
                if matched_records:
                    records_to_sum = matched_records

        # Tentukan kolom omzet dan volume terbaik menggunakan skema ranking
        best_money_idx = -1
        best_money_rank = -1
        best_qty_idx = -1
        best_qty_rank = -1

        for idx, col in enumerate(columns):
            from app.services.result_semantics import money_rank
            m_r = money_rank(col,item.get('column_metadata'),_rank_money_column)
            if m_r > best_money_rank:
                best_money_rank = m_r
                best_money_idx = idx

            q_r = _rank_qty_column(col)
            if q_r > best_qty_rank:
                best_qty_rank = q_r
                best_qty_idx = idx

        # Cek apakah hanya ada kolom komponen tanpa grand total terpisah
        component_indices = [idx for idx, col in enumerate(columns) if any(c in col for c in ("jasa", "total_sparepart", "total_bahan", "sparepart", "bahan")) and not any(g in col for g in ("grand", "totalakhir", "hjakhir"))]
        has_grand_total = any(any(g in col for g in ("grand_total", "grandtotal", "totalakhir", "hjakhir", "total_omzet", "total_uang", "total_servis")) for col in columns)
        sum_components = (len(component_indices) >= 2 and not has_grand_total)

        div_omzet = 0.0
        div_volume = 0
        div_jasa = None
        jasa_indices = [idx for idx, col in enumerate(columns) if "jasa" in col]

        for r in records_to_sum:
            if isinstance(r, dict):
                r_lower = {str(k).lower().strip(): v for k, v in r.items()}
                # Ekstrak jasa jika ada
                for k, v in r_lower.items():
                    if "jasa" in k and v is not None:
                        try:
                            div_jasa = (div_jasa or 0.0) + float(v)
                        except (ValueError, TypeError):
                            pass

                if sum_components:
                    for c_idx in component_indices:
                        col_k = columns[c_idx]
                        try:
                            div_omzet += float(r_lower.get(col_k) or 0)
                        except (ValueError, TypeError):
                            pass
                elif best_money_idx != -1:
                    col_k = columns[best_money_idx]
                    try:
                        div_omzet += float(r_lower.get(col_k) or 0)
                    except (ValueError, TypeError):
                        pass

                if best_qty_idx != -1:
                    col_q = columns[best_qty_idx]
                    try:
                        div_volume += int(float(r_lower.get(col_q) or 0))
                    except (ValueError, TypeError):
                        pass
            elif isinstance(r, (list, tuple)):
                # Ekstrak jasa jika ada
                for j_idx in jasa_indices:
                    if j_idx < len(r) and r[j_idx] is not None:
                        try:
                            div_jasa = (div_jasa or 0.0) + float(r[j_idx])
                        except (ValueError, TypeError):
                            pass

                if sum_components:
                    for c_idx in component_indices:
                        if c_idx < len(r):
                            try:
                                div_omzet += float(r[c_idx] or 0)
                            except (ValueError, TypeError):
                                pass
                elif best_money_idx != -1 and best_money_idx < len(r):
                    try:
                        div_omzet += float(r[best_money_idx] or 0)
                    except (ValueError, TypeError):
                        pass

                if best_qty_idx != -1 and best_qty_idx < len(r):
                    try:
                        div_volume += int(float(r[best_qty_idx] or 0))
                    except (ValueError, TypeError):
                        pass

        # Fallback jika volume belum terhitung: jangan gunakan len(records_to_sum) jika preview transaksi
        contract_item = ResultNormalizer.normalize(item, question=question, domain_hint=title)
        is_preview = (contract_item.grain == "transaction" or contract_item.is_truncated or (contract_item.business_quantity and contract_item.business_quantity.source == "PREVIEW_QUERY"))
        if div_volume == 0 and len(records_to_sum) > 0 and not is_preview:
            div_volume = len(records_to_sum)

        total_all_omzet += div_omzet
        summary_rows.append({
            "kategori": title,
            "title": title,
            "id": item.get("id", ""),
            "total_transaksi": div_volume if div_volume > 0 else (0 if is_preview else len(records_to_sum)),
            "volume": div_volume,
            "total_omzet": div_omzet,
            "omzet": div_omzet,
            "jasa": div_jasa,
            "contract": contract_item,
        })

    # Hitung persentase kontribusi omzet
    table_rows = []
    raw_recs = []
    for s in summary_rows:
        pct = (s["total_omzet"] / total_all_omzet * 100.0) if total_all_omzet > 0 else 0.0
        table_rows.append([
            s["kategori"],
            s["total_transaksi"],
            s["total_omzet"],
            f"{pct:.1f}%".replace(".", ",")
        ])
        raw_recs.append({
            "kategori": s["kategori"],
            "divisi": s["kategori"],  # Dukungan kompatibilitas backward
            "total_transaksi": s["total_transaksi"],
            "total_omzet": s["total_omzet"],
            "kontribusi_omzet": f"{pct:.1f}%".replace(".", ",")
        })

    combined_sql = "-- Ringkasan Komparasi\n" + "\n\n".join(
        f"-- {t['title']}:\n{t.get('sql', '')}" for t in valid_items if t.get("sql")
    )

    res: Dict[str, Any] = {
        "id": "komparasi",
        "title": "Ringkasan Komparasi",
        "label": "Ringkasan Komparasi",
        "icon": "BarChart3",
        "sql": combined_sql,
        "columns": ["kategori", "total_transaksi", "total_omzet", "kontribusi_omzet"],
        "rows": table_rows,
        "row_count": len(table_rows),
        "raw_records": raw_recs,
        "error": None
    }

    # Jika tepat 2 domain dikomparasi, tambahkan rasio volume dan metrik komparasi terstruktur
    if len(valid_items) == 2:
        d_a, d_b = _tentukan_urutan_domain_dalam_pertanyaan(valid_items[0], valid_items[1], question)
        ratio_data = hitung_rasio_dua_domain(d_a, d_b, question)
        res["metrics"] = ratio_data
        res["ratio_metrics"] = ratio_data
        res["comparison_rows"] = ratio_data["comparison_rows"]

    return res


def _summary_year_groups(item):
    """Keep year/value associations from returned rows, including legacy titles."""
    rows=item.get('raw_records') or item.get('rows') or []
    columns=item.get('columns') or []
    year_column=_cari_kolom_tahun(columns)
    if year_column is None:return {}
    groups={}
    for row in rows:
        value=row.get(year_column) if isinstance(row,dict) else row[columns.index(year_column)]
        if not re.fullmatch(r'20\d{2}',str(value)):return {}
        groups.setdefault(str(value),[]).append(row)
    return groups


def _summary_periods(item):
    years=_summary_year_groups(item)
    if years:return set(years)
    spec=item.get('request_context') or {}
    return {str(year) for domain in (spec.get('domains') or {}).values() for year in domain.get('periods',[])}


def susun_ringkasan_eksekutif_multi(domain_results: List[Dict[str, Any]], question: str = "", parent_metrics: Optional[Dict[str, Any]] = None) -> str:
    """Menyusun narasi eksekutif terpadu dari hasil eksekusi multi-tab secara deterministik (0 token)."""
    parts = []
    from app.services.result_semantics import requested_metric_focus
    requested_focus=requested_metric_focus(question=question)
    primary_money_values={}
    
    # Hanya sertakan domain operasional divisi riil (kecualikan tab komparasi konsolidasi)
    valid_items = [d for d in domain_results if (d.get("row_count", 0) > 0 or d.get("rows")) and d.get("id") != "komparasi"]
    target_items = valid_items if valid_items else [d for d in domain_results if d.get("id") != "komparasi"]
    if not target_items:
        target_items = domain_results

    # Render each returned year independently. Never label the final year's row
    # with a title inherited from the first year, or sum a comparison into one KPI.
    expanded=[]
    for item in target_items:
        groups=_summary_year_groups(item)
        requested_years=set(re.findall(r'\b20\d{2}\b',question or ''))
        if (len(requested_years)==1 and not re.search(r'\b(?:kecuali|selain|seluruh|semua)\b',question or '',re.I)
                and next(iter(requested_years)) in groups):
            year=next(iter(requested_years))
            groups={year:groups[year]}
        if groups and not (item.get('truncated') or item.get('is_truncated')):
            title=re.sub(r'\s*\(\s*20\d{2}[^)]*\)\s*$','',item.get('title','Kategori'))
            for year,rows in sorted(groups.items()):
                expanded.append({**item,'title':f'{title} ({year})','rows':rows,
                                 'raw_records':rows,'row_count':len(rows)})
        else:expanded.append(item)
    target_items=expanded
    
    for item in target_items:
        title = item.get("title", "Kategori")
        rows = item.get("raw_records", []) or item.get("rows", [])
        columns = item.get("columns", [])
        if item.get("truncated") or item.get("is_truncated"):
            parts.append(f"{title}: pratinjau {len(rows)} baris, hasil terpotong; bukan total seluruh data")
            continue
        if not rows:
            parts.append(f"{title}: (Data tidak tercatat pada periode ini)")
            continue
            
        # Cek apakah item ini tab rincian detail transaksi atau preview query
        is_ts = _is_time_series_breakdown(columns, rows)
        is_detail_ledger_query = bool(re.search(r"\b(?:rincian|detail|rinci|breakdown|daftar\s+transaksi|semua\s+transaksi)\b", (question or "").lower()))
        is_transaction_table = len(rows) > 1 and any(c in [str(col).lower() for col in columns] for c in ["nomor", "nomor_wo", "nopolisi", "norangka", "no_faktur", "no_spk"])
        is_rincian_item = not is_ts and ("Rincian" in str(title) or is_detail_ledger_query or (is_transaction_table and not any("total" in str(c).lower() for c in columns)))

        if is_rincian_item:
            contract = ResultNormalizer.normalize(item, question=question, domain_hint=title)
            full_count = contract.get_canonical_quantity_value() if contract.has_canonical_quantity() else None
            full_money = contract.get_canonical_monetary_value() if contract.has_canonical_monetary() else None

            # Agregasi nominal dari baris transaksi jika belum ada di contract
            total_nominal = full_money or 0.0
            if total_nominal == 0.0:
                mon_col_idx = None
                for idx, c in enumerate(columns):
                    c_low = str(c).lower()
                    if any(m in c_low for m in ["grand_total", "omzet", "hjakhir", "totalestimasibiaya", "total_pendapatan", "total_omzet", "total_biaya", "subtotal", "harga", "nilai"]):
                        mon_col_idx = idx
                        break
                if mon_col_idx is not None:
                    for r in rows:
                        try:
                            val = r[mon_col_idx] if isinstance(r, (list, tuple)) else (r.get(columns[mon_col_idx]) if isinstance(r, dict) else None)
                            if val is not None:
                                total_nominal += float(val)
                        except (ValueError, TypeError):
                            pass

            unit_label = "transaksi"
            t_low = title.lower()
            if "servis" in t_low or "bengkel" in t_low:
                unit_label = "PKB servis"
            elif "mobil" in t_low or "unit" in t_low:
                unit_label = "unit mobil"
            elif "part" in t_low or "cadang" in t_low:
                unit_label = "item part"

            can_unit = contract.business_quantity.unit if (contract.business_quantity and contract.business_quantity.unit != "Transaksi") else unit_label

            disp_count_str = f"{len(rows):,}".replace(",", ".")
            full_count_str = f"{full_count:,}".replace(",", ".") if full_count is not None else ""
            nom_str = _format_rupiah_singkat(total_nominal)

            if full_count is not None and full_count > len(rows):
                if total_nominal > 0:
                    parts.append(f"{title}: Menampilkan pratinjau {disp_count_str} transaksi terbaru dari total {full_count_str} {can_unit} (Total Omzet: {nom_str})")
                else:
                    parts.append(f"{title}: Menampilkan pratinjau {disp_count_str} transaksi terbaru dari total {full_count_str} {can_unit}")
            elif full_count is not None and full_count > 0:
                if total_nominal > 0:
                    parts.append(f"{title}: {full_count_str} {can_unit} (total {nom_str})")
                else:
                    parts.append(f"{title}: {full_count_str} {can_unit}")
            elif total_nominal > 0:
                parts.append(f"{title}: Menampilkan pratinjau {disp_count_str} transaksi (total {nom_str})")
            else:
                parts.append(f"{title}: Menampilkan pratinjau {disp_count_str} transaksi")
            continue

        target_row = (_agregasi_baris_time_series(rows,columns,question,item.get('column_metadata'))
                      if is_ts else _seleksi_baris_target(rows, columns, question))
        stat_items = []
        if isinstance(target_row, dict):
            row_dict = target_row
        elif isinstance(target_row, (list, tuple)) and columns:
            row_dict = dict(zip(columns, target_row))
        else:
            row_dict = {}

        vol_items = []
        mon_items = []

        for k, v in row_dict.items():
            k_lower = str(k).lower()
            if v is None:
                continue
            try:
                num_v = float(v)
                import math
                if not math.isfinite(num_v):continue
                metadata=(item.get('column_metadata') or {}).get(k,{})
                if _is_column_qty(k_lower) and (not metadata or metadata.get('kind')=='quantity'):
                    clean_label = k_lower.replace('total_', '').replace('jumlah_', '').replace('_', ' ').strip()
                    if clean_label == 'unit terjual':
                        label_str = "unit terjual"
                    elif clean_label in ('unit', 'mobil', 'unit mobil'):
                        if "mobil" in (question or "").lower() or "mobil" in title.lower() or "unit" in title.lower():
                            label_str = "unit mobil"
                        else:
                            label_str = "unit terjual"
                    elif 'baris' in clean_label and 'part' in clean_label:
                        label_str = "baris detail part"
                    elif 'part' in clean_label or 'suku cadang' in clean_label:
                        label_str = "part terjual"
                    elif 'pkb' in clean_label or 'wo' in clean_label or 'servis' in clean_label:
                        label_str = "PKB servis"
                    elif clean_label in ('transaksi', 'count'):
                        label_str = "transaksi"
                    else:
                        label_str = clean_label
                    vol_items.append((_rank_qty_column(k_lower), f"{int(num_v):,} {label_str}".replace(",", ".")))
                elif (metadata.get('kind')=='money' or not metadata and _is_column_money(k_lower)):
                    if metadata.get('primary') or num_v > 0 or not mon_items:
                        component_label = ("pendapatan jasa " if re.search(r"(?:^|_)jasa(?:_|$)", k_lower)
                                           else "nilai part " if re.search(r"(?:^|_)(?:part|sparepart)(?:_|$)", k_lower)
                                           else "nilai bahan " if re.search(r"(?:^|_)bahan(?:_|$)", k_lower) else "")
                        if metadata.get('primary') and metadata.get('label'):
                            component_label=metadata['label'].casefold()+' '
                        from app.services.result_semantics import money_rank
                        mon_items.append((money_rank(k,item.get('column_metadata'),_rank_money_column), f"{component_label}{_format_rupiah_singkat(num_v)}"))
                        if metadata.get('primary'):primary_money_values[item.get('id')]=(num_v,metadata.get('label') or k)
            except (ValueError, TypeError):
                pass

        vol_items.sort(key=lambda x: x[0], reverse=True)
        mon_items.sort(key=lambda x: x[0], reverse=True)

        stat_items = []
        if vol_items and requested_focus!='money':
            stat_items.append(vol_items[0][1])
        if mon_items and requested_focus!='quantity':
            stat_items.append(mon_items[0][1])
        if requested_focus is None:
            if len(stat_items) < 2 and len(vol_items) > 1:
                stat_items.append(vol_items[1][1])
            elif len(stat_items) < 2 and len(mon_items) > 1:
                stat_items.append(mon_items[1][1])

        if stat_items:
            summary = f"{title}: {', '.join(stat_items)}"
            if is_ts:
                tren = _ringkasan_puncak_bulanan(rows, columns,item.get('column_metadata'))
                if tren:
                    summary += f"; {tren}"
            parts.append(summary)
        else:
            parts.append(f"{title}: {len(rows)} baris data")

    ringkasan_teks = " • ".join(parts)
    is_rincian = any("Rincian" in str(d.get("title", "")) for d in valid_items) or bool(re.search(r"\b(?:rincian|detail|rinci|breakdown|transaksi)\b", (question or "").lower()))
    if is_rincian:
        base_narasi = f"Menampilkan rincian sesuai cakupan permintaan: {ringkasan_teks}. Rincian yang tersedia dapat ditinjau pada masing-masing tab atau diunduh via Excel."
    elif len(valid_items) > 1:
        base_narasi = f"Ringkasan sesuai cakupan laporan: {ringkasan_teks}."
    elif len(valid_items) == 1:
        base_narasi = f"Hasil analitik {valid_items[0].get('title', 'data')}: {ringkasan_teks}."
    else:
        base_narasi = f"Ringkasan performa: {ringkasan_teks}."

    # Rasio & Narasi Komparasi Antar 2 Domain
    ratio_sentence = ""
    is_comparison_query = (
        cek_apakah_perlu_komparasi(question) or
        bool(re.search(r"\b(?:perbandingan|komparasi|bandingkan|rasio|proporsi|versus|vs|terhadap|dibandingkan|dibanding)\b", (question or "").lower()))
    )
    periods=[_summary_periods(item) for item in valid_items]
    # A single automatic ratio cannot stand for several yearly comparisons or
    # compare a scoped year with all-time data. Keep the original tables intact.
    ratio_scope_ok=(len(periods)==2 and periods[0]==periods[1] and len(periods[0])<=1)

    if is_comparison_query and len(valid_items) == 2 and ratio_scope_ok and requested_focus=='money':
        if re.search(r'\b(?:rasio|proporsi|persentase)\b',question,re.I):
            first,second=_tentukan_urutan_domain_dalam_pertanyaan(valid_items[0],valid_items[1],question)
            numerator=primary_money_values.get(first.get('id'));denominator=primary_money_values.get(second.get('id'))
            if numerator and denominator and denominator[0]!=0:
                percent=numerator[0]/denominator[0]*100
                ratio_sentence=(f'Rasio {numerator[1]} ({first.get("title")}) terhadap '
                    f'{denominator[1]} ({second.get("title")}) sebesar '+f'{percent:.1f}%'.replace('.',',')+'.')
    elif is_comparison_query and len(valid_items) == 2 and ratio_scope_ok:
        d_first, d_second = _tentukan_urutan_domain_dalam_pertanyaan(valid_items[0], valid_items[1], question)
        ratio_data = hitung_rasio_dua_domain(d_first, d_second, question)
        v1 = ratio_data["volume_1"]
        v2 = ratio_data["volume_2"]

        if v1 > 0 and v2 > 0 and ratio_data["volume_ratio"] is not None:
            r_str = f"{ratio_data['volume_ratio']:.2f}".replace(".", ",")
            v1_disp = f"{v1:,} {ratio_data['label_1']}".replace(",", ".")
            v2_disp = f"{v2:,} {ratio_data['label_2']}".replace(",", ".")
            ratio_sentence = f"Rasio {ratio_data['title_1']} terhadap {ratio_data['title_2']} tercatat sebesar {r_str}x ({v1_disp} berbanding {v2_disp})."

            # A low amount per visit is not evidence of an ATPM subsidy/free service.

    # Fallback jika kueri rincian transaksi membawa metrik induk yang valid (DRILL_DOWN)
    if not ratio_sentence and parent_metrics and len(valid_items) == 2 and ratio_scope_ok and requested_focus!='money':
        s_d = parent_metrics.get("domains", {}).get("servis", {})
        p_d = parent_metrics.get("domains", {}).get("penjualan", {})
        s_vol = s_d.get("volume")
        p_vol = p_d.get("volume")
        r_str = parent_metrics.get("volume_ratio_formatted")
        if not r_str and s_vol and p_vol and p_vol > 0:
            calc_r = round(s_vol / p_vol, 2)
            r_str = f"{calc_r:.2f}x".replace(".", ",")

        if r_str and s_vol and p_vol:
            s_disp = f"{s_vol:,} {s_d.get('unit', 'PKB')}".replace(",", ".")
            p_disp = f"{p_vol:,} {p_d.get('unit', 'Unit')}".replace(",", ".")
            ratio_sentence = f"Rasio Jasa Servis Bengkel terhadap Penjualan Mobil tercatat sebesar {r_str} ({s_disp} berbanding {p_disp})."

    if ratio_sentence:
        base_narasi = f"{base_narasi} {ratio_sentence}"

    # Query row counts never establish a data-availability cutoff.
    return base_narasi
