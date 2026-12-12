"""Dimensi, grain, dan tahun pembanding yang diminta pertanyaan: hanya membaca teks pertanyaan.

Dipisah dari `result_shape_guard` (12 Des 2026) agar `vanna_context` tidak mengimpor gerbang makna yang juga
mengimpornya. Pola regex di sini tetap dihitung ratchet regex gerbang (`test_kesehatan_kode`).
"""
from __future__ import annotations

import re


_DIMENSION_GROUPS = {
    "model": {
        "model", "tipe", "varian", "variant", "tipe_mobil", "model_mobil",
        "nama_model", "nama_tipe", "kendaraan_model", "jenis_kendaraan",
        "tipe_kendaraan", "jenis_mobil", "tipe_mobil", "mobil", "kendaraan",
    },
    "customer": {
        "customer", "pelanggan", "konsumen", "pembeli", "klien",
        "nama_customer", "nama_pelanggan", "nomor_customer", "kode_customer",
    },
    "mekanik": {
        "mekanik", "teknisi", "mechanic", "technician", "kode_mekanik",
        "nama_mekanik", "kode_mechanic", "nama_mechanic",
    },
    "salesman": {
        "sales", "salesman", "wiraniaga", "penjual", "nama_salesman",
        "kode_salesman",
    },
    "dealer": {
        "dealer", "cabang", "branch", "nama_cabang", "kode_cabang", "lokasicabang", "lokasi_cabang",
    },
    "sparepart": {
        "sparepart", "suku_cadang", "onderdil", "part", "nama_part",
        "kode_parts", "kode_part",
    },
    "service_advisor": {
        "service_advisor", "serviceadvisor", "penerima", "nama_sa",
    },
    "month": {"bulan", "bulanan", "month", "monthly"},
    "day": {"hari", "harian", "day", "daily"},
    "week": {"minggu", "mingguan", "week", "weekly"},
    "year": {"tahun", "tahunan", "year", "yearly"},
    "quarter": {"kuartal", "triwulan", "quarter"},
    "semester": {"semester"},
}


_TEMPORAL_DIMENSIONS = {"month", "day", "week", "year", "quarter", "semester"}


_NON_DIMENSION_WORDS = {
    "nama", "kode", "data", "laporan", "analitik", "analisis", "hasil",
    "jumlah", "total", "nilai", "omzet", "omset", "pendapatan", "revenue",
    "transaksi", "kendaraan", "mobil", "unit", "servis", "service", "bengkel",
    "terjual", "terlaris", "tertinggi", "terendah", "terbanyak", "terbesar",
    "paling", "top", "teratas", "detail", "rincian", "breakdown", "permintaan",
    "dong", "ya", "saja", "aja", "tolong",
    # Penghubung kalimat, bukan nama dimensi: "per bulan 2023 dan 2024 masing-masing, lalu bandingkan".
    "masing", "lalu", "kemudian", "bandingkan", "perbandingan", "perbandingannya", "banding",
    "keduanya", "berikan", "serta", "setelah", "itu",
}


_GROUP_CUE = re.compile(
    r"\b(?:per|tiap|setiap|berdasarkan|menurut|by|"
    r"group(?:ed)?\s+by|kelompokkan\s+(?:berdasarkan|menurut|per)|"
    r"dikelompokkan\s+(?:berdasarkan|menurut|per)|"
    r"(?:dibagi|dipecah|dipilah)\s+(?:berdasarkan|menurut|per))\s+",
    re.IGNORECASE,
)


_CLAUSE_END = re.compile(
    r"\b(?:pada|selama|untuk|dengan|dari|hingga|sampai|vs|versus|"
    r"dibandingkan|dibanding|antara|top|teratas|terlaris|terbanyak|terbesar|"
    r"tertinggi|terendah|paling|dalam|bukan|jangan|(?:di)?urut(?:kan)?|"
    r"(?:di)?sort(?:ir)?|order(?:ed)?|tanpa|kecuali|excluding|exclude|exclude(?:kan)?|"
    r"hanya|where|filter)\b|\b(?:tst|jkt|bdg|sby)_\d+\b|[?.;\n]",
    re.IGNORECASE,
)


_RANKING_CUE = re.compile(
    r"\b(?:top\s*\d*|ranking|peringkat|terbaik|terlaku|terlaris|terbanyak|tertinggi|"
    r"terbesar|teratas|paling\s+(?:laku|produktif|banyak|besar))\b",
    re.IGNORECASE,
)


_LIST_CUE = re.compile(r"\b(?:daftar|list|tampilkan|show)\b", re.IGNORECASE)


_COMPARISON_CUE = re.compile(
    r"\b(?:bandingkan|perbandingan(?:nya)?|membandingkan|komparasi|vs|versus|dibandingkan|"
    r"dibanding|berbanding|selisih)\b",
    re.IGNORECASE,
)


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", str(value or "").lower())
            if token}


def normalize_requested_grain(question: str) -> str:
    """Normalize spelling and exclude explicitly rejected grains, not data scope.

    Keep the original message for display. This text is shared by routing,
    prompt instructions and shape validation so a correction cannot require
    the very grouping that the user rejected.
    """
    q = re.sub(r"\bper(bulan|tahun|hari|minggu|kuartal)\b", r"per \1",
               question or "", flags=re.IGNORECASE)
    q = re.sub(
        r"\b(?:bukan|jangan|tidak\s+(?:mau|ingin))\s+(?:lagi\s+)?"
        r"(?:per|tiap|setiap)\s+(?:bulan|tahun|hari|minggu|kuartal)\b",
        "", q, flags=re.IGNORECASE)
    q = re.sub(
        r"\b(?:bukan|jangan|tidak\s+(?:mau|ingin))\s+(?:lagi\s+)?"
        r"(?:per|tiap|setiap)\s+(?:pelanggan|customer|model|mekanik|teknisi|salesman)\b",
        "", q, flags=re.IGNORECASE)
    q = re.sub(
        r"\b(?:kok\s+)?malah\s+(?:per|tiap|setiap)\s+"
        r"(?:bulan|tahun|hari|minggu|kuartal)\s*\?",
        "", q, flags=re.IGNORECASE)
    return q.strip()


def _canonical_dimension(phrase: str) -> str | None:
    words = _tokens(phrase)
    for canonical, aliases in _DIMENSION_GROUPS.items():
        alias_words = set().union(*(_tokens(alias) for alias in aliases))
        if words & alias_words:
            return canonical
    return None


def _clean_dimension_phrase(phrase: str) -> str:
    from app.services.request_semantics import tanpa_nya
    dasar = set().union(*(_tokens(alias) for aliases in _DIMENSION_GROUPS.values() for alias in aliases))
    raw_words = [tanpa_nya(w, dasar) for w in re.findall(r"[a-z0-9]+", phrase.lower())]
    words = [word for word in raw_words
             if word not in _NON_DIMENSION_WORDS and not word.isdigit()]
    return " ".join(words).strip()


def _known_dimensions_in_question(question: str) -> list[str]:
    q = " " + re.sub(r"[^a-z0-9]+", " ", (question or "").lower()) + " "
    found = []
    for canonical, aliases in _DIMENSION_GROUPS.items():
        if any(re.search(rf"\b{re.escape(alias.replace('_', ' '))}\b", q)
               for alias in aliases):
            found.append(canonical)
    return found


def requested_group_dimensions(question: str) -> list[str]:
    """Extract explicit grouping dimensions without guessing from every noun.

    Generic phrases after per/berdasarkan/menurut are retained, so a new
    schema dimension does not need a code change when the user names it using
    the actual field's business label. Common indirect automotive terms are
    normalized through the small, reviewable synonym catalog above.

    On a ranking sentence, a phrase after "berdasarkan/menurut" is the METRIC
    being ranked, not a dimension to group by ("3 pelanggan teratas berdasarkan
    piutang"). Only a phrase made ENTIRELY of catalogued dimension words is kept
    there ("berdasarkan model", "per cabang"); anything else is a measure. A
    hand-written list of measure nouns cannot be complete — it silently missed
    "piutang" and made the guard reject the very queries it exists to check.
    Matching whole words (not a prefix) matters: "nilai dpp faktur servis tahun
    2024" contains "tahun" but is a measure, not a year dimension.
    """
    from app.services.request_semantics import DATE_BASIS_CUE
    q = DATE_BASIS_CUE.sub('', normalize_requested_grain(question)).lower()
    if not q:
        return []

    peringkat = _RANKING_CUE.search(q) is not None

    dimensions: list[str] = []
    for cue in _GROUP_CUE.finditer(q):
        if (cue.group(0).strip().lower() in {'berdasarkan', 'menurut', 'by'}
                and re.search(r'\b(?:(?:di)?urut(?:kan)?|(?:di)?sort(?:ir)?|order(?:ed)?)\s*$', q[:cue.start()])):
            continue  # ORDER BY does not request GROUP BY, even in short follow-ups.
        tail = q[cue.end():]
        end = _CLAUSE_END.search(tail)
        segment = tail[:end.start()] if end else tail
        if peringkat and cue.group(0).strip().lower() in {"berdasarkan", "menurut", "by"}:
            # Dimensi yang dikenal skema tetap dimensi; sisanya ukuran peringkat.
            # Dicocokkan sebagai frasa utuh: "nilai dpp faktur servis tahun 2024"
            # memuat kata "tahun", tetapi bukan dimensi tahun — ia ukuran.
            frasa = _clean_dimension_phrase(segment)
            kata = set(_tokens(frasa))
            alias_kata: set[str] = set()
            for aliases in _DIMENSION_GROUPS.values():
                for alias in aliases:
                    alias_kata.update(_tokens(alias))
            if not kata or not kata <= alias_kata:
                continue
        # Beberapa tahun dalam satu frasa ("masing-masing tahun 2024 dan 2025") tetap
        # meminta pemisahan per tahun.
        satu_tahun_di_frasa = len(set(re.findall(r"\b(?:19|20)\d{2}\b", segment))) <= 1
        for part in re.split(r"\s*(?:,|\band\b|\bdan\b|&|/)\s*", segment):
            periode_dibuang = 0
            if not re.match(r"\s*tahun\b", part) and satu_tahun_di_frasa:
                # "per unit tahun 2025": "tahun <angka>" yang mengikuti kata lain dalam
                # frasa yang sama adalah periode, bukan dimensi tahun. Frasa yang diawali
                # "tahun" ("per tahun", "dan tahun 2025") dan rentang tahun tetap dimensi.
                part, periode_dibuang = re.subn(
                    r"\btahun\s+(?:19|20)\d{2}\b(?!\s*(?:-|–|sampai|hingga|s\.?\s*/?\s*d\b|ke\b|vs\b|versus\b))",
                    " ", part)
            phrase = _clean_dimension_phrase(part)
            if not phrase:
                continue
            canonical = _canonical_dimension(phrase)
            if periode_dibuang and canonical is None:
                # Sisa frasa tanpa dimensi yang dikenal ("per faktur servis tahun 2025")
                # adalah penyebut rata-rata, bukan permintaan pengelompokan.
                continue
            label = canonical or phrase
            if label not in dimensions:
                dimensions.append(label)

    # Ranking/list requests often name the entity but omit a per/by phrase,
    # e.g. "top 5 model terlaris" or "daftar pelanggan terbanyak".
    if (not dimensions or all(d in _TEMPORAL_DIMENSIONS for d in dimensions)) and (
            _RANKING_CUE.search(q) or _LIST_CUE.search(q)):
        for canonical in _known_dimensions_in_question(q):
            if canonical not in _TEMPORAL_DIMENSIONS and canonical not in dimensions:
                dimensions.append(canonical)

    return dimensions


def requested_comparison_years(question: str) -> list[str]:
    """Return explicit years that a comparison must keep distinguishable."""
    q = question or ""
    years = list(dict.fromkeys(re.findall(r"\b20\d{2}\b", q)))
    return years if len(years) >= 2 and _COMPARISON_CUE.search(q) else []
