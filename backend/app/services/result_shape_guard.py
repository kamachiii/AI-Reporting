"""Deterministic guard for the result shape explicitly requested by a user.

This guard is intentionally query-side: it checks projected dimensions and
their GROUP BY expressions before EXPLAIN or data execution. It does not try to
guess a business metric or invent a schema mapping.
"""

from __future__ import annotations

from app.services.sql_analysis import parse_analysis
from app.services.database_source import current_dialect
from app.services.kamus_nama import kamus_nama
from app.services.kalender_ast import bentuk_kalender, buka_literal, kondisi_agregat_bersyarat, literal_tanggal, punya_grain, sama_dengan_tahun
import logging
import re

import sqlglot
from sqlglot import exp
from app.services.batas_hasil import MAX_LIMIT
from app.services import pesan_gerbang, kebijakan_tanggal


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
_EMPTY_DIMENSION_VALUES = {
    "", "null", "none", "nil", "kosong", "unknown", "undefined",
    "tidak diketahui", "belum diketahui", "belum terisi", "belum ditetapkan",
    "n/a", "na", "-",
}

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
_RECORD_DETAIL_CUE = re.compile(
    r"\b(?:daftar|list)\s+(?:\d+\s+)?(?:transaksi|faktur|work\s*order|wo|"
    r"kendaraan|pelanggan|customer|unit|baris|record|penjualan|pembelian)|"
    r"\b(?:tampilkan|lihat|show)\s+(?:\d+\s+)?data\s+"
    r"(?:penjualan|pembelian)\b|"
    r"\b(?:detail|rincian|data\s+mentah|raw\s+data)\s+"
    r"(?:transaksi|faktur|work\s*order|wo|baris)|"
    r"\b(?:semua|seluruh)\s+(?:transaksi|faktur|work\s*order|wo|baris)\b|"
    r"\b(?:tampilkan|lihat|daftar|list|show)\s+(?:semua|seluruh)\s+"
    r"(?:data\s+)?(?:penjualan|pembelian|transaksi|faktur|invoice|work\s*order|wo)\b",
    re.IGNORECASE,
)
_DATA_TAMPIL_CUE = re.compile(
    r"\b(?:tampilkan|lihat|show)\s+(?:\d+\s+)?data\s+(?:penjualan|pembelian)\b", re.IGNORECASE)


_log_lewati = logging.getLogger(__name__)


def _lewati(pemeriksaan: str) -> None:
    """Review 3.4: pemeriksaan makna dilewati karena SQL tidak bisa dianalisis.

    Perilaku tetap (gerbang sintaks/keamanan yang berwenang menolak SQL), tetapi tidak lagi diam:
    dicatat supaya celah pemeriksaan terlihat di log.
    """
    _log_lewati.warning("result_shape_guard: pemeriksaan %s dilewati, SQL tidak dapat dianalisis", pemeriksaan)
    return None


def _record_detail_requested(question: str) -> bool:
    """Permintaan daftar/rincian transaksi mentah.

    "Tampilkan data penjualan" biasanya daftar transaksi, tetapi bila pertanyaan juga meminta
    perbandingan antar tahun, daftar mentah tidak bisa dibandingkan: frasa itu dibaca sebagai
    ringkasan. Permintaan eksplisit ("daftar transaksi", "rincian faktur", "data mentah") tetap daftar.
    """
    teks = question or ""
    if requested_comparison_years(teks):
        teks = _DATA_TAMPIL_CUE.sub(" ", teks)
    return bool(_RECORD_DETAIL_CUE.search(teks))


_RECORD_COUNT_CUE = re.compile(
    r"\b(?:daftar|list|lihat|tampilkan|show|top)\s+(?:top\s+)?(\d+)\s+"
    r"(?=(?:transaksi|faktur|work\s*order|wo|kendaraan|pelanggan|customer|"
    r"penjualan|pembelian|unit|baris|record)\b)",
    re.IGNORECASE,
)
_MONTHLY_CUE = re.compile(
    r"\b(?:per|tiap|setiap)\s+bulan\b|\b(?:tiap\s+bulannya|bulanan|"
    r"tren\s+bulanan|perkembangan\s+bulanan|dari\s+bulan\s+ke\s+bulan|"
    r"bulan\s+ke\s+bulan|month\s+over\s+month|monthly)\b",
    re.IGNORECASE,
)
_REPORT_CUE = re.compile(
    r"\b(?:laporan|hasil\s+(?:analitik|analisis|penjualan|transaksi|servis|"
    r"service|omzet|omset|pendapatan|unit)|analitik|analisis|tren|perkembangan|"
    r"performa|kinerja|rekap(?:itulasi)?|rincian|rincikan|detail|breakdown|"
    r"sebaran|distribusi|komposisi|bandingkan|perbandingan|komparasi|"
    r"bagaimana|gimana|evaluasi|ulas|review|mau\s+tahu|ingin\s+tahu)\b",
    re.IGNORECASE,
)
_DISPLAY_REPORT_CUE = re.compile(
    r"\b(?:tampilkan|lihat|show)\s+"
    r"(?:(?:laporan|hasil|analitik|analisis|tren|data)\s+)?"
    r"(?:penjualan|pembelian|jasa\s+servis|servis|service|bengkel|"
    r"suku\s+cadang|sparepart|transaksi|unit)\b",
    re.IGNORECASE,
)
_BREAKDOWN_CUE = re.compile(
    r"\b(?:tren|perkembangan|performa|kinerja|rekap(?:itulasi)?|rincian|"
    r"rincikan|detail|breakdown|sebaran|distribusi|komposisi|analitik|"
    r"analisis|perbandingan|bandingkan|komparasi)\b",
    re.IGNORECASE,
)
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


def canonical_month_column(name: str) -> str:
    """Equivalent display names, after the SQL time expression is validated."""
    name = str(name).casefold()
    return "bulan" if name in {"month", "bulan", "periode_bulan", "month_period"} else name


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


def has_non_temporal_grouping_request(question: str) -> bool:
    return any(dimension not in _TEMPORAL_DIMENSIONS
               for dimension in requested_group_dimensions(question))


_FOLLOWUP_HOW = re.compile(
    r"\b(?:bagaimana|gimana)\s+(?:dengan|kalau|untuk|jika)\b|"
    r"\b(?:kalau|jika|kl)\b[^?]*\b(?:bagaimana|gimana)\s*\??\s*$",
    re.IGNORECASE,
)


def requested_annual_monthly_contract(
    question: str, *, allow_implicit_report_monthly: bool = True,
) -> tuple[str, str | None] | None:
    """Use a monthly report as the useful default when no grain was specified."""
    q = normalize_requested_grain(question).lower()
    dimensions = requested_group_dimensions(q)
    monthly = bool(_MONTHLY_CUE.search(q)) or "month" in dimensions
    year = _explicit_single_year(q)
    if monthly:
        return "monthly", year
    if dimensions:
        return None
    if _record_detail_requested(q) or _RECORD_COUNT_CUE.search(q) or re.search(r'\b(?:per\s+faktur|nomor\s+(?:dan\s+)?tanggal|nomor\s+faktur)\b',q):
        return None
    if requested_comparison_years(q):
        return None
    if re.search(
        r"\b(?:dari|mulai|sejak)\s+(?:tahun\s+)?20\d{2}\s+"
        r"(?:hingga|sampai|sampai\s+sekarang|hingga\s+kini|sekarang|kini)\b",
        q,
    ):
        return None
    # "Bagaimana dengan 2024?" / "kalau 2025 bagaimana?" mengubah permintaan sebelumnya, bukan meminta laporan
    # baru; rincian waktunya mengikuti kontrak permintaan, bukan default laporan bulanan.
    q_report = re.sub(_FOLLOWUP_HOW, " ", q)
    asks_report = bool(_REPORT_CUE.search(q_report) or _DISPLAY_REPORT_CUE.search(q_report))
    explicit_total = bool(re.search(
        r"\b(?:berapa|hitung|bandingkan|perbandingan)\s+(?:total|jumlah)\b|"
        r"\b(?:total|jumlah)\s+(?:keseluruhan|tahunan|untuk\s+seluruh\s+tahun)\b|"
        r"\bangka\s+tunggal\b",
        q,
    )) or (
        bool(re.search(
            r"\b(?:berapa|hitung|jumlah|total|rata-rata|rerata|average)\b", q))
        and not _BREAKDOWN_CUE.search(q)
    )
    if asks_report and not explicit_total and allow_implicit_report_monthly:
        return ("annual_monthly", year) if year else ("monthly", None)
    return None


_BAGIAN_TERPISAH_CUE = re.compile(
    r"\b(?:masing[\s-]?masing|terpisah|sendiri[\s-]sendiri)\b|"
    r"\b(?:tampilkan|lihat|show)\b.*\b(?:lalu|kemudian|setelah\s+itu|serta)\b.*"
    r"\b(?:bandingkan|perbandingan(?:nya)?|komparasi)\b",
    re.IGNORECASE | re.DOTALL,
)


def requests_separate_parts(question: str) -> bool:
    """Pengguna meminta tiap tahun ditampilkan sendiri-sendiri, lalu dibandingkan."""
    return bool(requested_comparison_years(question) and _BAGIAN_TERPISAH_CUE.search(question or ""))


def _single_year_part(tree, years: list[str], question: str) -> bool:
    """Satu query yang benar-benar hanya satu tahun dari tahun yang dibandingkan.

    Sah sebagai bagian dari jawaban beberapa blok untuk pertanyaan perbandingan mana pun, tanpa
    kata kunci khusus dari pengguna. Syaratnya ketat: tepat satu tahun diminta yang difilter, dan
    tidak ada nama kolom/alias, filter, atau literal yang menyebut tahun diminta lainnya (kecuali
    batas atas eksklusif tanggal 1 Januari tahun berikutnya). Query yang mencakup beberapa tahun
    atau memberi label tahun lain tetap harus lolos pemeriksaan pemisahan proyeksi.
    Kelengkapan seluruh tahun ditegakkan terpisah oleh `comparison_coverage_error`.
    """
    terfilter = [year for year in years if _has_year_filter(tree, year)]
    if len(terfilter) != 1:
        return False
    tahun = terfilter[0]
    for lain in (year for year in years if year != tahun):
        for node in tree.walk():
            node = node[0] if isinstance(node, tuple) else node
            if isinstance(node, exp.Literal):
                nilai = str(node.this)
                if lain not in nilai:
                    continue
                if nilai == f"{lain}-01-01" and int(lain) == int(tahun) + 1:
                    continue
                return False
            if isinstance(node, (exp.Alias, exp.Column, exp.Identifier)):
                nama = str(getattr(node, "alias_or_name", None) or getattr(node, "name", "") or "")
                if lain in nama:
                    return False
    return True


def comparison_coverage_error(question: str, sqls: list[str]) -> str | None:
    """Gabungan hasil jawaban terpisah wajib menutup setiap tahun yang diminta."""
    years = requested_comparison_years(question)
    if not years:
        return None
    covered: set[str] = set()
    for sql in sqls:
        try:
            tree = parse_analysis(sql or "", read=current_dialect())
        except Exception:
            continue
        branches = _outer_select_branches(tree)
        if branches and all(_comparison_projection_is_separated(tree, b, years) for b in branches):
            covered.update(years)
            continue
        covered.update(year for year in years if _has_year_filter(tree, year))
    hilang = [year for year in years if year not in covered]
    if hilang:
        return ("perbandingan belum lengkap: hasil yang dipilih belum mencakup tahun "
                + ", ".join(hilang) + " yang diminta")
    return None


def requested_comparison_years(question: str) -> list[str]:
    """Return explicit years that a comparison must keep distinguishable."""
    q = question or ""
    years = list(dict.fromkeys(re.findall(r"\b20\d{2}\b", q)))
    return years if len(years) >= 2 and _COMPARISON_CUE.search(q) else []


def _explicit_single_year(question: str) -> str | None:
    years = set(re.findall(r"\b20\d{2}\b", question or ""))
    relative_period = re.search(
        r"\b(?:tahun\s+(?:lalu|sebelumnya|sebelum)|previous\s+year|last\s+year|yoy|"
        r"(?:sejak|mulai|dari)\s+(?:tahun\s+)?20\d{2})\b",
        question or "", re.IGNORECASE,
    )
    if len(years) != 1 or relative_period:
        return None
    return next(iter(years))


def _table_aliases(select: exp.Select) -> dict[str, str]:
    aliases = {}
    for table in select.find_all(exp.Table):
        physical = (table.name or "").lower()
        alias = (table.alias_or_name or physical).lower()
        if alias and physical:
            aliases[alias] = physical
    return aliases


def _expression_columns(expression: exp.Expression) -> set[tuple[str, str]]:
    columns = set()
    for column in expression.find_all(exp.Column):
        columns.add(((column.table or "").lower(), (column.name or "").lower()))
    if isinstance(expression, exp.Column):
        columns.add(((expression.table or "").lower(), (expression.name or "").lower()))
    return columns


def _projection_has_time_grain(projection: exp.Expression, grain: str) -> bool:
    body = projection.this if isinstance(projection, exp.Alias) else projection
    sql = body.sql(dialect=current_dialect(), normalize=True).lower()
    unit = {
        "month": "month", "day": "day", "week": "week",
        "year": "year", "quarter": "quarter",
    }.get(grain)
    if not unit:
        return False
    for formatter in body.find_all(exp.TimeToStr):
        fmt = formatter.args.get("format")
        value = formatter.this
        if isinstance(fmt, exp.Literal) and isinstance(value, exp.Column):
            token = {"month": "%m", "day": "%d", "year": "%Y"}.get(grain)
            if token and token in str(fmt.this) and re.fullmatch(r"tanggal|tgl\w*|date", value.name, re.IGNORECASE):
                return True
    # Kalender kanonik (Fase 1.3): grain dibaca dari AST, sama untuk semua dialek
    # (DATEPART SQL Server, YEAR()/DATE_FORMAT MySQL, toStartOfMonth ClickHouse).
    if punya_grain(body, unit):
        return True
    # Tanggal yang dipotong ke awal bulan tetap membawa tahunnya (dulu: to_char 'YYYY-MM' diterima
    # sebagai dimensi tahun karena formatnya memuat %Y). Potongan harian sengaja tidak dihitung.
    if unit == "year" and ("potong", "month") in bentuk_kalender(body):
        return True
    # Cadangan teks untuk bentuk yang belum terurai sebagai fungsi kalender.
    clickhouse = {
        "month": r"\btostartofmonth\s*\(|\btoyyyymm\s*\(",
        "year": r"\btostartofyear\s*\(",
        "quarter": r"\btostartofquarter\s*\(|\btoquarter\s*\(",
        "week": r"\btostartofweek\s*\(|\btomonday\s*\(|\btoisoweek\s*\(",
        "day": r"\btostartofday\s*\(",
    }[grain]
    return bool(re.search(
        rf"\bextract\s*\(\s*{unit}\s+from\b|"
        rf"\bdate_part\s*\(\s*'{unit}'\s*,|"
        rf"\bdate_?trunc\s*\(\s*'{unit}'\s*,|"
        + clickhouse,
        sql,
    ))


def _projection_matches_dimension(
    projection: exp.Expression,
    select: exp.Select,
    dimension: str,
) -> bool:
    alias = (projection.alias_or_name or "").lower()
    body = projection.this if isinstance(projection, exp.Alias) else projection
    # A membership subquery in CASE chooses a group; it does not provide its
    # displayed value. Trace only returned branches, so both a valid OTHER
    # grouping and a fabricated label are judged by their actual values.
    def returned_values(node):
        if isinstance(node, exp.Case):
            values=[branch.args.get('true') for branch in node.args.get('ifs') or []]
            values.append(node.args.get('default'))
            return exp.Tuple(expressions=[returned_values(value) for value in values if value is not None])
        return node.copy().transform(lambda child: returned_values(child) if isinstance(child,exp.Case) else child)
    body=returned_values(body)
    # A scalar subquery must not make an outer total look like a dimensional
    # result merely because the nested SELECT contains the requested column.
    if body.find(exp.Select) or body.find(exp.Subquery):
        return False
    columns = _expression_columns(body)
    labels = _tokens(alias)
    physical_tables = _aliases_for_select(select)
    column_names = {name for _table, name in columns if name}
    for name in column_names:
        labels.update(_tokens(name))

    canonical = _canonical_dimension(dimension)
    if canonical:
        if canonical in _TEMPORAL_DIMENSIONS:
            if body.find(exp.AggFunc) or body.find(exp.Window):
                return False
            if _projection_has_time_grain(projection, canonical):
                return True
            # Calendar aliases can pass through several grouping CTEs. The
            # value's full lineage supplies proof, rather than its final label.
            try:
                from app.services.sqlglot_kompat import lineage
                from app.services.result_semantics import _value_lineage
                root=select.root();sources={cte.alias:cte.this for cte in root.find_all(exp.CTE)}
                # An unrelated ORDER BY reference must not turn a proven year
                # into a missing-year error. SQL validity is checked separately
                # by the verifier/EXPLAIN, which reports that reference itself.
                probe=select.copy()
                probe.set('order',None)
                values=[node.expression for node in _value_lineage(lineage(projection.alias_or_name,probe,sources=sources,dialect=current_dialect()))]
                if not any(value.find(exp.AggFunc,exp.Window,exp.Case) for value in values) and any(_projection_has_time_grain(value,canonical) for value in values):
                    return True
            except Exception:pass
            # Follow a CTE's renamed calendar expression (e.g. bln) instead
            # of requiring its output alias to literally say month/bulan.
            def resolve_cte_column(column):
                if not isinstance(column, exp.Column):
                    return column
                source_name = physical_tables.get(column.table.lower(), column.table.lower())
                if not source_name and len(physical_tables) == 1:
                    source_name = next(iter(physical_tables.values()))
                scope = select
                while scope is not None:
                    with_clause = scope.args.get("with_")
                    if isinstance(with_clause, exp.With):
                        for cte in with_clause.expressions:
                            if cte.alias_or_name.lower() != source_name:
                                continue
                            source = cte.this
                            if not isinstance(source, exp.Select):
                                return column
                            match = next((p for p in source.expressions
                                          if p.alias_or_name.lower() == column.name.lower()), None)
                            if match is not None and _projection_has_time_grain(match, canonical):
                                return (match.this if isinstance(match, exp.Alias) else match).copy()
                            return column
                    scope = scope.parent
                return column
            resolved = body.transform(resolve_cte_column)
            if _projection_has_time_grain(resolved, canonical):
                return True
            # Direct calendar fields such as `bulan` or `tahun` are meaningful
            # physical dimensions even when they do not use date functions.
            if column_names & _DIMENSION_GROUPS[canonical]:
                return True
        aliases = _DIMENSION_GROUPS[canonical]
        alias_words = set().union(*(_tokens(item) for item in aliases))
        # Alias output alone is not semantic evidence. For example,
        # `nama_foreman AS mekanik` has the requested label but groups the
        # wrong business entity. Accept a physical field whose own name
        # identifies the dimension, or a documented table/column mapping.
        qualifiers = {"nama", "name", "kode", "code", "nomor", "number", "no", "id"}
        identity_words = alias_words - qualifiers
        physical_words = set().union(*(_tokens(name) for name in column_names)) if column_names else set()
        alias_names = {re.sub(r"[^a-z0-9]+", "_", item.lower()).strip("_")
                       for item in aliases}
        if any(name in alias_names for name in column_names) or (
            physical_words & identity_words
        ):
            return True

        for table_alias, column_name in columns:
            table = physical_tables.get(table_alias, table_alias)
            if canonical == "customer" and table == "glbm_customer" and column_name in {
                "nama", "nomor", "nomor_customer", "kode_customer",
            }:
                return True
            if canonical == "model" and table in {
                "untm_model", "untm_tipe", "untt_tipe", "glbm_kendaraan",
            } and column_name in {"nama", "tipe", "model", "kode_tipe", "nama_model"}:
                return True
            mechanic_fields = {
                "kode_mekanik", "nama_mekanik", "mekanik", "kode_mechanic",
                "nama_mechanic", "mechanic", "technician", "kodemechanic",
                "namamechanic", "kodemekanik", "namamekanik",
            }
            mechanic_master_tables = {
                "srvm_mechanic", "srvm_mekanik", "untm_mekanik", "mechanic",
                "mechanics", "technician", "technicians",
            }
            if canonical == "mekanik" and (
                (table in {
                    "srvt_wodetail", "srvt_faktur", "srvt_fakturdetail",
                    "srvt_wo",
                } and column_name in mechanic_fields)
                or (table in mechanic_master_tables and column_name in (
                    mechanic_fields | {"kode", "nama"}
                ))
            ):
                return True
            if canonical == "salesman" and table in {
                "untm_salesman", "glbm_salesman",
            } and column_name in {"nama", "kode", "kode_salesman", "nama_salesman"}:
                return True
            if canonical == "dealer" and table in {
                "glbm_cabang", "glbm_dealer",
            } and column_name in {"nama", "kode", "nama_cabang", "kode_cabang"}:
                return True
            if canonical == "sparepart" and table in {
                "srvm_parts", "srvt_stockparts",
            } and column_name in {
                "nama", "kode", "nama_part", "kode_parts", "kode_part",
            }:
                return True
            if canonical == "sparepart" and table == 'srvt_fakturdetail' and column_name in {'kode_referensi','nama_referensi'}:
                return True
            if canonical == "service_advisor" and table == "srvt_wo" and column_name in {
                "penerima", "nama_sa",
            }:
                return True
        return False

    # For schema-specific dimensions absent from the synonym catalog, require
    # every meaningful word to be represented by the selected alias/column.
    required = _tokens(dimension) - _NON_DIMENSION_WORDS
    return bool(required) and required.issubset(labels)


def _projection_is_grouped(
    select: exp.Select,
    projection: exp.Expression,
    projection_index: int,
) -> bool:
    group = select.args.get("group")
    if not isinstance(group, exp.Group):
        return False

    alias = (projection.alias_or_name or "").lower()
    body = projection.this if isinstance(projection, exp.Alias) else projection
    target_sql = body.sql(dialect=current_dialect(), normalize=True).lower()
    target_columns = _expression_columns(body)

    for group_item in group.expressions:
        if isinstance(group_item, exp.Literal) and not group_item.is_string:
            try:
                if int(group_item.this) == projection_index + 1:
                    return True
            except (TypeError, ValueError):
                pass
        if isinstance(group_item, exp.Column) and group_item.name.lower() == alias and alias:
            return True
        item_sql = group_item.sql(dialect=current_dialect(), normalize=True).lower()
        if item_sql == target_sql:
            return True
        item_columns = _expression_columns(group_item)
        if target_columns and item_columns and target_columns == item_columns:
            return True
    return False


def _has_grouped_mechanic_identity(tree: exp.Expression) -> bool:
    master_tables = {
        "srvm_mechanic", "srvm_mekanik", "untm_mekanik", "mechanic",
        "mechanics", "technician", "technicians",
    }
    key_columns = {
        "kode", "kode_mechanic", "kode_mekanik", "kodemechanic",
        "kodemekanik",
    }
    for select in tree.find_all(exp.Select):
        aliases = _table_aliases(select)
        master_aliases = {
            alias for alias, table in aliases.items() if table in master_tables
        }
        if not master_aliases:
            continue
        for index, projection in enumerate(select.expressions):
            output_name = (projection.alias_or_name or "").casefold()
            output_tokens = _tokens(output_name)
            body = projection.this if isinstance(projection, exp.Alias) else projection
            for table_alias, column_name in _expression_columns(body):
                if (table_alias in master_aliases and column_name in key_columns
                        and _projection_is_grouped(select, projection, index)):
                    return True
    return False


def _groups_transaction_mechanic_name(tree: exp.Expression) -> bool:
    """Avoid splitting one master mechanic across transaction name variants."""
    master_tables = {
        "srvm_mechanic", "srvm_mekanik", "untm_mekanik", "mechanic",
        "mechanics", "technician", "technicians",
    }
    detail_tables = {
        "srvt_wodetail", "srvt_faktur", "srvt_fakturdetail", "srvt_wo",
    }
    name_columns = {
        "nama_mechanic", "nama_mekanik", "namamechanic", "namamekanik",
    }
    for select in tree.find_all(exp.Select):
        aliases = _table_aliases(select)
        if not any(table in master_tables for table in aliases.values()):
            continue
        group = select.args.get("group")
        if not isinstance(group, exp.Group):
            continue
        for item in group.expressions:
            if any(
                aliases.get(table_alias, table_alias) in detail_tables
                and column_name in name_columns
                for table_alias, column_name in _expression_columns(item)
            ):
                return True
    return False


def _outer_select_branches(tree: exp.Expression) -> list[exp.Select]:
    """Return only the result-producing SELECTs, excluding scalar subqueries."""
    if isinstance(tree, exp.Select):
        return [tree]
    if isinstance(tree, exp.SetOperation):
        return (_outer_select_branches(tree.this)
                + _outer_select_branches(tree.expression))
    if isinstance(tree, (exp.Subquery, exp.Paren)):
        return _outer_select_branches(tree.this)
    return []


def _outer_select_has_aggregate(select: exp.Select) -> bool:
    for projection in select.expressions:
        body = projection.this if isinstance(projection, exp.Alias) else projection
        if body.find(exp.Subquery) or body.find(exp.Select):
            continue
        if body.find(exp.AggFunc):
            return True
    return False


def _cte_groups_dimension(tree: exp.Expression, select: exp.Select,
                           dimension: str) -> bool:
    """Allow a row-preserving outer SELECT over a CTE already grouped by dim."""
    ctes = {
        cte.alias_or_name.casefold(): cte.this
        for cte in tree.find_all(exp.CTE)
        if cte.alias_or_name and isinstance(cte.this, exp.Expression)
    }
    if not ctes:
        return False
    referenced_ctes = {
        table.name.casefold()
        for table in select.find_all(exp.Table)
        if table.name and table.name.casefold() in ctes
    }
    for name in referenced_ctes:
        for branch in _outer_select_branches(ctes[name]):
            if not isinstance(branch.args.get("group"), exp.Group):
                continue
            if any(
                _projection_matches_dimension(projection, branch, dimension)
                and _projection_is_grouped(branch, projection, index)
                for index, projection in enumerate(branch.expressions)
            ):
                return True
    return False


def _correlated_dimension_metrics(select: exp.Select, dimension: str) -> bool:
    """A scalar aggregate correlated by the dimension is a valid breakdown.

    Require every scalar measure to constrain that same outer dimension with
    an AND-bound equality. An independent whole-period total is not a breakdown.
    """
    outer_columns = {c.sql(dialect=current_dialect()).casefold()
                     for p in select.expressions if _projection_matches_dimension(p,select,dimension)
                     for c in p.find_all(exp.Column)}
    measures=[]
    for projection in select.expressions:
        if _projection_matches_dimension(projection,select,dimension):
            continue
        measures.extend(projection.find_all(exp.Subquery))
    if not outer_columns or not measures:
        return False
    def conjuncts(node):
        if isinstance(node,(exp.Where,exp.Paren)):
            return conjuncts(node.this)
        if isinstance(node,exp.And):
            return conjuncts(node.this)+conjuncts(node.expression)
        return [] if isinstance(node,exp.Or) else [node]
    for measure in measures:
        inner=measure.this
        if not isinstance(inner,exp.Select) or not _outer_select_has_aggregate(inner):
            return False
        linked=False
        for eq in conjuncts(inner.args.get('where')) if inner.args.get('where') else []:
            if not isinstance(eq,exp.EQ):
                continue
            for source,outer in ((eq.this,eq.expression),(eq.expression,eq.this)):
                if (isinstance(outer,exp.Column) and outer.sql(dialect=current_dialect()).casefold() in outer_columns
                        and _projection_matches_dimension(source,inner,dimension)):
                    linked=True
        if not linked:
            return False
    return True


def _returns_record_rows(tree: exp.Expression) -> bool:
    """Check every result-producing branch returns source records, not totals."""
    branches = _outer_select_branches(tree)
    if not branches:
        return False
    for select in branches:
        if select.args.get("group") or not select.expressions:
            return False
        has_record_column = False
        for projection in select.expressions:
            body = projection.this if isinstance(projection, exp.Alias) else projection
            if body.find(exp.Subquery) or body.find(exp.Select) or body.find(exp.AggFunc):
                continue
            if _expression_columns(body):
                has_record_column = True
                break
        if not has_record_column:
            return False
    return True


def _has_comparison_period_scope(tree: exp.Expression,
                                 years: list[str]) -> bool:
    predicates = [where.this for where in tree.find_all(exp.Where)]
    predicates.extend(
        join.args["on"] for join in tree.find_all(exp.Join)
        if join.args.get("on") is not None
        and str(join.args.get("side") or "").upper() not in {"LEFT", "RIGHT", "FULL"}
    )
    predicate_sql = " ".join(
        predicate.sql(dialect=current_dialect()).lower() for predicate in predicates
    )
    # A date such as the exclusive 2025-01-01 boundary does not include 2025.
    # Only year-valued predicates can prove an explicit year selection here.
    explicit=set()
    for predicate in predicates:
        for condition in predicate.find_all(exp.EQ,exp.In):
            left=condition.this
            while isinstance(left,(exp.Cast,exp.Paren)):left=left.this
            calendar=(isinstance(left,exp.Extract) and str(left.this).upper()=='YEAR'
                      or isinstance(left,exp.Column) and left.name.casefold() in {'year','tahun','thn','yr'})
            if calendar:
                values=[condition.expression] if isinstance(condition,exp.EQ) else condition.expressions
                explicit.update(str(value.this) for value in values if isinstance(value,exp.Literal) and re.fullmatch(r'20\d{2}',str(value.this)))
    if set(years).issubset(explicit):
        return True
    # Perbandingan sub-tahun ("Januari 2024 dengan Januari 2025"): setiap tahun yang diminta punya rentang
    # tanggal sendiri, dibuktikan oleh batas bawah (>=, >, BETWEEN) bertanggal di tahun itu.
    starts=set()
    for predicate in predicates:
        for condition in predicate.find_all(exp.GTE,exp.GT,exp.Between):
            bound=condition.args.get('low') if isinstance(condition,exp.Between) else condition.expression
            while isinstance(bound,(exp.Cast,exp.Paren)):bound=bound.this
            if isinstance(bound,exp.Literal):
                found=re.match(r'(20\d{2})-\d{2}-\d{2}',str(bound.this))
                if found:starts.add(found.group(1))
    if len(years)>1 and set(years).issubset(starts):
        return True
    start = min(int(year) for year in years)
    end = max(int(year) for year in years) + 1
    lower = re.search(rf"\b{start}-01-01\b", predicate_sql)
    upper = re.search(rf"\b{end}-01-01\b", predicate_sql)
    return bool(lower and upper)


def _conditional_measure_years(tree, select, projection):
    """Trace year-filtered measures through CTEs, not their display aliases."""
    from app.services.sqlglot_kompat import lineage
    try:
        sources={cte.alias:cte.this for cte in tree.find_all(exp.CTE)}
        nodes=list(lineage(projection.alias_or_name,select,sources=sources,dialect=current_dialect()).walk())
    except Exception:return set()
    year_columns={n.name.casefold() for n in nodes if any(
        str(e.this).upper()=='YEAR' for e in n.expression.find_all(exp.Extract))}
    def predicate_years(node):
        if isinstance(node,(exp.Where,exp.Paren)):return predicate_years(node.this)
        if isinstance(node,exp.And):
            def parts(value):
                if isinstance(value,(exp.Where,exp.Paren)):return parts(value.this)
                if isinstance(value,exp.And):return parts(value.this)+parts(value.expression)
                return [value]
            bounds={}
            for value in parts(node):
                if not isinstance(value,(exp.GTE,exp.LT)):continue
                literal=value.expression
                while isinstance(literal,(exp.Cast,exp.Paren)):literal=literal.this
                if isinstance(literal,exp.Literal) and literal.is_string and re.fullmatch(r'20\d{2}-01-01',str(literal.this)):
                    key=value.this.sql(dialect=current_dialect()).casefold()
                    bounds.setdefault(key,{})['lower' if isinstance(value,exp.GTE) else 'upper']=str(literal.this)
            bounded={value['lower'][:4] for value in bounds.values() if value.get('lower') and value.get('upper')
                     and int(value['upper'][:4])==int(value['lower'][:4])+1}
            if bounded:return bounded
            left,right=predicate_years(node.this),predicate_years(node.expression)
            return left&right if left and right else left or right
        if isinstance(node,exp.Or):
            left,right=predicate_years(node.this),predicate_years(node.expression)
            return left|right if left and right else set()
        if isinstance(node,exp.EQ):
            for value,literal in [(node.this,node.expression),(node.expression,node.this)]:
                if (isinstance(literal,exp.Literal) and re.fullmatch(r'20\d{2}',str(literal.this))
                        and (isinstance(value,exp.Extract) and str(value.this).upper()=='YEAR'
                             or isinstance(value,exp.Column) and value.sql().casefold() in year_columns)):
                    return {str(literal.this)}
        return set()
    measured=set()
    for node in nodes:
        for filtered in node.expression.find_all(exp.Filter):
            if filtered.this.find(exp.AggFunc):measured.update(predicate_years(filtered.expression))
        for kondisi in kondisi_agregat_bersyarat(node.expression):measured.update(predicate_years(kondisi))
        for aggregate in node.expression.find_all(exp.AggFunc):
            case=aggregate.this if isinstance(aggregate.this,exp.Case) else aggregate.this.find(exp.Case) if isinstance(aggregate.this,exp.Distinct) else None
            if case is None:continue
            fallback=case.args.get('default')
            if fallback is not None and not isinstance(fallback,exp.Null) and not (
                    not isinstance(aggregate,exp.Count) and isinstance(fallback,exp.Literal) and str(fallback.this)=='0'):continue
            for branch in case.args.get('ifs') or []:measured.update(predicate_years(branch.this))
    return measured


_TAHUN_LABEL = re.compile(r"(?<!\d)(20\d{2})(?!\d)")
_TANGGAL_LITERAL = re.compile(r"(20\d{2})-(\d{2})-(\d{2})")


def _tahun_rentang_cabang(select: exp.Select) -> set[str] | None:
    """Tahun yang dicakup filter tanggal WHERE langsung milik cabang ini; None bila tidak terbukti satu rentang.

    Hanya konjungsi (AND) yang dibaca. Batas bawah (>=, >, BETWEEN) menentukan tahunnya; batas atas harus di tahun
    yang sama atau tepat 1 Januari tahun berikutnya dengan `<`. OR pada tanggal dianggap tidak terbukti.
    """
    where = select.args.get("where")
    if where is None:
        return None

    def bagian(node):
        while isinstance(node, (exp.Paren, exp.Where)):
            node = node.this
        if isinstance(node, exp.And):
            return bagian(node.this) + bagian(node.expression)
        return [node]

    def literal(node):
        while isinstance(node, (exp.Cast, exp.Paren)):
            node = node.this
        if isinstance(node, exp.Literal) and node.is_string:
            return _TANGGAL_LITERAL.fullmatch(str(node.this).strip()[:10])
        return None

    bawah, atas = set(), []
    for syarat in bagian(where):
        if isinstance(syarat, exp.Or) and any(literal(n) for n in syarat.find_all(exp.Literal)):
            return None
        if isinstance(syarat, exp.Between):
            rendah, tinggi = literal(syarat.args.get("low")), literal(syarat.args.get("high"))
            if rendah:
                bawah.add(rendah.group(1))
            if tinggi:
                atas.append((tinggi, False))
        elif isinstance(syarat, (exp.GTE, exp.GT)):
            ketemu = literal(syarat.expression)
            if ketemu:
                bawah.add(ketemu.group(1))
        elif isinstance(syarat, (exp.LT, exp.LTE)):
            ketemu = literal(syarat.expression)
            if ketemu:
                atas.append((ketemu, isinstance(syarat, exp.LT)))
    if len(bawah) != 1 or not atas:
        return None
    tahun = next(iter(bawah))
    for ketemu, eksklusif in atas:
        if ketemu.group(1) == tahun:
            continue
        if not (eksklusif and int(ketemu.group(1)) == int(tahun) + 1 and ketemu.group(2, 3) == ("01", "01")):
            return None
    return {tahun}


def _union_cabang_memisahkan_tahun(tree: exp.Expression, years: list[str]) -> bool:
    """UNION berlabel periode: tiap cabang berlabel satu tahun yang diminta dan memfilter rentang tahun itu sendiri.

    Eval run #740 kasus 84: `SELECT '2024-01' AS periode, SUM(..) .. WHERE tanggal >= '2024-01-01' AND tanggal <
    '2024-02-01' UNION ALL SELECT '2025-01' ..` sudah memisahkan tahun, tetapi ditolak karena tiap cabang adalah
    agregat tanpa GROUP BY. Label yang tidak cocok dengan filter cabangnya tetap ditolak.
    """
    root = tree.this if isinstance(tree, (exp.Subquery, exp.Paren)) else tree
    if not isinstance(root, exp.SetOperation) or isinstance(root, (exp.Except, exp.Intersect)):
        return False
    cabang = _outer_select_branches(root)
    if len(cabang) < 2:
        return False
    diminta, tercakup = set(years), []
    for select in cabang:
        label = set()
        for p in select.expressions:
            badan = p.this if isinstance(p, exp.Alias) else p
            if isinstance(badan, exp.Literal) and badan.is_string:
                label |= set(_TAHUN_LABEL.findall(str(badan.this))) & diminta
        if len(label) != 1:
            return False
        if _tahun_rentang_cabang(select) != label:
            return False
        tercakup.append(next(iter(label)))
    return len(tercakup) == len(set(tercakup)) and set(tercakup) == diminta


def _comparison_projection_is_separated(
    tree: exp.Expression,
    select: exp.Select,
    years: list[str],
) -> bool:
    projections = list(select.expressions)
    aliases = [str(item.alias_or_name or "").casefold() for item in projections]
    year_alias_projections = {
        year: [
            projection for alias, projection in zip(aliases, projections)
            if re.search(rf"(?<!\d){re.escape(year)}(?!\d)", alias)
        ]
        for year in years
    }
    if all(year_alias_projections[year] for year in years) and all(
        any(
            _conditional_measure_years(tree,select,projection)=={year}
            for projection in year_alias_projections[year]
        )
        for year in years
    ):
        return True

    year_dimensions = [
        (index, projection)
        for index, projection in enumerate(projections)
        if _projection_matches_dimension(projection, select, "year")
    ]
    if not year_dimensions or not _has_comparison_period_scope(tree, years):
        return False
    # Labeled UNION rows must retain the year of their underlying measure.
    # A literal 2025 does not turn a 2024 count into a 2025 count.
    from sqlglot.optimizer.scope import build_scope
    root=build_scope(tree)
    for scope in root.traverse() if root else []:
        if not scope.set_operation_scopes:continue
        for branch_scope in scope.set_operation_scopes:
            branch=branch_scope.expression
            if not isinstance(branch,exp.Select):continue
            label=next((str((p.this if isinstance(p,exp.Alias) else p).this)
                        for p in branch.expressions if isinstance(p.this if isinstance(p,exp.Alias) else p,exp.Literal)
                        and str((p.this if isinstance(p,exp.Alias) else p).this) in years),None)
            if label:
                for p in branch.expressions:
                    measured=_conditional_measure_years(tree,branch,p)
                    if measured and measured!={label}:return False
    return any(
        _projection_is_grouped(select, projection, index)
        or _cte_groups_dimension(tree, select, "year")
        or not _outer_select_has_aggregate(select)
        for index, projection in year_dimensions
    )


def _query_literal_limit(tree: exp.Expression) -> int | None:
    select = tree if isinstance(tree, exp.Select) else tree.find(exp.Select)
    if not isinstance(select, exp.Select):
        return None
    limit = select.args.get("limit")
    expression = limit.args.get("expression") if isinstance(limit, exp.Limit) else None
    if not isinstance(expression, exp.Literal) or expression.is_string:
        return None
    try:
        return int(expression.this)
    except (TypeError, ValueError):
        return None


def _requested_record_count(question: str) -> int | None:
    match = _RECORD_COUNT_CUE.search(question or "")
    if not match:
        return None
    try:
        count = int(match.group(1))
    except (TypeError, ValueError):
        return None
    return count if count > 0 else None


def _nearest_select(node: exp.Expression) -> exp.Select | None:
    current = node.parent
    while current is not None and not isinstance(current, exp.Select):
        current = current.parent
    return current if isinstance(current, exp.Select) else None


def _aliases_for_select(select: exp.Select) -> dict[str, str]:
    """Map only relations in this SELECT scope, excluding nested SELECTs."""
    aliases = {}
    for table in select.find_all(exp.Table):
        if _nearest_select(table) is not select:
            continue
        physical = (table.name or "").casefold()
        alias = (table.alias_or_name or physical).casefold()
        if alias and physical:
            aliases[alias] = physical
    return aliases


def _join_predicate_restricts_alias(join, alias: str | None) -> bool:
    """ON filters the non-preserved side of an outer join, never both sides."""
    side = str(join.args.get('side') or '').upper()
    if not side: return True
    if not alias or side == 'FULL': return False
    right = join.this.alias_or_name.casefold()
    return alias.casefold() == right if side == 'LEFT' else alias.casefold() != right if side == 'RIGHT' else False


def _has_year_filter(
    tree: exp.Expression, year: str, *, required_table: str | None = None,
    required_alias: str | None = None,
    required_select: exp.Select | None = None,
) -> bool:
    def required_column(column, select):
        if not required_table:
            return True
        if column.name.casefold() not in {kebijakan_tanggal.kolom_tanggal(required_table) or "tanggal", "tgl"} or select is None:
            return False
        aliases = _aliases_for_select(select)
        if required_alias:
            return (column.table.casefold() == required_alias.casefold()
                    if column.table else len(aliases) == 1
                    and next(iter(aliases.values())) == required_table.casefold())
        return aliases.get(column.table.casefold()) == required_table.casefold()

    def unwrap(node):
        return buka_literal(node)

    def split_and(node: exp.Expression) -> list[exp.Expression]:
        node = unwrap(node)
        if isinstance(node, exp.Where):
            return split_and(node.this)
        if isinstance(node, exp.And):
            return split_and(node.this) + split_and(node.expression)
        if isinstance(node, exp.Or):
            return []
        return [node]

    scoped_predicates = [
        (where.this, _nearest_select(where)) for where in tree.find_all(exp.Where)
    ]
    scoped_predicates.extend(
        (join.args["on"], _nearest_select(join)) for join in tree.find_all(exp.Join)
        if join.args.get("on") is not None
        and _join_predicate_restricts_alias(join,required_alias if required_table else None)
    )
    if required_table:
        required_table = required_table.casefold()
        scoped_predicates = [
            (predicate, select)
            for predicate, select in scoped_predicates
            if select is not None
            and (required_select is None or select is required_select)
            and any(
                (column.name or "").casefold() in {kebijakan_tanggal.kolom_tanggal(required_table) or "tanggal", "tgl"}
                and (
                    ((column.table or "").casefold() == (required_alias or "").casefold()
                     or (not column.table and len(_aliases_for_select(select)) == 1
                         and next(iter(_aliases_for_select(select).values())) == required_table))
                    if required_alias else
                    _aliases_for_select(select).get(
                        (column.table or "").casefold()) == required_table
                )
                for column in predicate.find_all(exp.Column)
            )
        ]
        if not scoped_predicates:
            return False
    predicates = [predicate for predicate, _select in scoped_predicates]
    clauses = [part.transform(lambda n: n.this if isinstance(n, exp.Cast) else n).sql(dialect=current_dialect()).lower()
               for predicate, select in scoped_predicates for part in split_and(predicate)
               if not required_table or any(required_column(c,select) for c in part.find_all(exp.Column))]
    year_extract = any(re.search(
        rf"\b(?:extract\s*\(\s*year\s+from\b[^)]*\)\s*(?:::int(?:eger)?\s*)?|"
        rf"cast\s*\(\s*extract\s*\(\s*year\s+from\b[^)]*\)\s+as\s+int(?:eger)?\s*\)|"
        rf"date_part\s*\(\s*'year'\s*,\s*[^)]*\)|"
        rf"to_char\s*\(\s*[^,]+,\s*['\"]yyyy['\"]\s*\)|"
        rf"date_trunc\s*\(\s*'year'\s*,\s*[^)]*\))"
        rf"\s*=\s*'?{year}'?\b",
        clause,
    ) for clause in clauses)
    # Kalender kanonik (Fase 1.3): bentuk tahun = N dibaca dari AST juga, sehingga
    # DATEPART(year, ...) SQL Server dan YEAR() MySQL setara dengan EXTRACT PostgreSQL.
    year_extract = year_extract or any(
        sama_dengan_tahun(part, year)
        for predicate, select in scoped_predicates for part in split_and(predicate)
        if not required_table or any(required_column(c, select) for c in part.find_all(exp.Column)))
    year_trunc = any(re.search(
        rf"\bdate_trunc\s*\(\s*'year'\s*,\s*[^)]*\)\s*=\s*"
        rf"(?:date|timestamp\s+without\s+time\s+zone)?\s*'{year}-01-01(?:\s+00:00:00)?'",
        clause,
    ) for clause in clauses)
    bounded = False
    # Match the AST, not a SQL printer's spelling of ::date versus CAST.
    # Both bounds must constrain the same column in the same predicate scope.
    def range_parts(predicate):
        """AND-parts sebagai (op, kiri, kanan); BETWEEN tanpa CAST DATE diurai jadi >= dan <=."""
        for part in split_and(predicate):
            if isinstance(part,exp.Between):
                raw=part.this
                if isinstance(raw,exp.Cast) and raw.args['to'].sql().upper()=='DATE':
                    yield 'between_date',part,None
                else:
                    yield exp.GTE,part.this,part.args['low']
                    yield exp.LTE,part.this,part.args['high']
            elif isinstance(part, (exp.GTE, exp.LT, exp.LTE, exp.GT)):
                yield type(part),part.this,part.expression
    for predicate, select in scoped_predicates:
        lower, upper = set(), set()
        for op, left, right in range_parts(predicate):
            if op == 'between_date':
                part=left
                column=unwrap(part.this)
                lo,hi=unwrap(part.args['low']),unwrap(part.args['high'])
                if (isinstance(column,exp.Column)
                        and (not required_table or required_column(column,select))
                        and isinstance(lo,exp.Literal) and isinstance(hi,exp.Literal)
                        and lo.this==f'{year}-01-01' and hi.this==f'{year}-12-31'):
                    bounded=True
                continue
            left, right = unwrap(left), unwrap(right)
            if isinstance(left, exp.Literal) and isinstance(right, exp.Column):
                left, right = right, left
                op = {exp.GTE: exp.LTE, exp.LT: exp.GT,
                      exp.LTE: exp.GTE, exp.GT: exp.LT}[op]
            if not isinstance(left, exp.Column) or not isinstance(right, exp.Literal):
                continue
            if required_table and not required_column(left, select):
                continue
            key = left.sql(dialect=current_dialect()).lower()
            value = str(right.this)
            # Batas dengan jam persis tengah malam sama artinya dengan tanggalnya
            # (TIMESTAMP '2026-01-01 00:00:00' = DATE '2026-01-01'). Tanpa ini
            # perbandingan teks menganggapnya melewati batas tahun. Jam lain
            # tidak disamakan dan tetap ditolak (audit 15288).
            midnight = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[ T]00:00:00(?:\.0+)?", value)
            if midnight:
                value = midnight.group(1)
            # `<= 'YYYY-MM-DD 23:59:59'` (juga dari BETWEEN) menutup hari itu: setara `< hari berikutnya`.
            # Batas atas tanggal polos tanpa jam tetap tidak diterima: pada kolom timestamp ia membuang
            # seluruh hari terakhir kecuali tengah malam.
            end_of_day = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[ T]23:59:59(?:\.9+)?", value)
            if op is exp.LTE and end_of_day:
                from datetime import date, timedelta
                try:
                    value = (date.fromisoformat(end_of_day.group(1)) + timedelta(days=1)).isoformat()
                    op = exp.LT
                except ValueError:
                    pass
            if op is exp.GTE and f"{year}-01-01" <= value < f"{int(year)+1}-01-01":
                lower.add(key)
            if op is exp.LT and f"{year}-01-01" < value <= f"{int(year)+1}-01-01":
                upper.add(key)
        bounded = bounded or bool(lower & upper)
    year_column = not required_table and any(
        re.search(rf"\b(?:tahun|year)\s*=\s*{year}\b", clause)
        for clause in clauses
    )
    return year_extract or year_trunc or bounded or year_column


def _service_date_relations(tree: exp.Expression) -> list[tuple[exp.Select, str, str]]:
    """Return each service fact relation in its SELECT scope and its alias."""
    service_sources = {"srvt_wo", "srvt_faktur"}
    relations = []
    for select in tree.find_all(exp.Select):
        projected = {c.table.casefold() for projection in select.expressions
                     for c in projection.find_all(exp.Column) if c.table and _nearest_select(c) is select}
        aliases = _aliases_for_select(select)
        has_invoice_fact = "srvt_faktur" in aliases.values()
        for alias, physical in _aliases_for_select(select).items():
            if physical in service_sources:
                # A WO joined only to classify an invoice is not a second date
                # source. Invoice measures use invoice dates, not both dates.
                if physical == "srvt_wo" and has_invoice_fact and projected and alias not in projected:
                    continue
                relations.append((select, alias, physical))
    return relations


def _passthrough_date_select(select: exp.Select, alias: str) -> bool:
    """SELECT satu sumber yang meneruskan `tanggal` apa adanya: tanpa agregat, GROUP BY, DISTINCT, LIMIT, JOIN.

    Bentuk ini dipakai dataset katalog (subquery proyeksi + filter wajib). Filter tahun di luarnya membatasi baris
    yang sama dengan filter langsung pada tabel sumber.
    """
    if any(select.args.get(k) for k in ("group", "having", "distinct", "limit", "joins", "qualify", "offset")):
        return False
    if any(p.find(exp.AggFunc) or p.find(exp.Window) for p in select.expressions):
        return False
    for p in select.expressions:
        if p.is_star and (not isinstance(p, exp.Column) or not p.table or p.table.casefold() == alias):
            return True
        if p.alias_or_name.casefold() in {"tanggal", "tgl"}:
            inner = p.this if isinstance(p, exp.Alias) else p
            if (isinstance(inner, exp.Column) and inner.name.casefold() == p.alias_or_name.casefold()
                    and (not inner.table or inner.table.casefold() == alias)):
                return True
    return False


def _service_date_levels(tree, select, alias, physical):
    """Tingkat tempat filter tahun relasi servis boleh berada: SELECT relasi itu sendiri, lalu SELECT luar selama
    subquery di antaranya lewat-saja. Tingkat luar diperiksa pada salinan yang subquery-nya diganti tabel fisik
    ber-alias sama, supaya pemeriksa tahun yang sama dipakai tanpa aturan baru.
    """
    yield tree, select, alias
    current, current_alias = select, alias.casefold()
    while _passthrough_date_select(current, current_alias):
        sub = current.parent
        if not isinstance(sub, exp.Subquery) or not sub.alias:
            return
        outer = _nearest_select(sub)
        if outer is None:
            return
        outer_alias = sub.alias.casefold()
        probe = outer.copy()
        target = next((s for s in probe.find_all(exp.Subquery)
                       if s.alias and s.alias.casefold() == outer_alias and _nearest_select(s) is probe), None)
        if target is None:
            return
        target.replace(exp.Table(this=exp.to_identifier(physical),
                                 alias=exp.TableAlias(this=exp.to_identifier(outer_alias))))
        yield probe, probe, outer_alias
        current, current_alias = outer, outer_alias


def _explicit_all_period(question: str) -> bool:
    return bool(re.search(
        r"\b(?:seluruh|semua)\s+periode\b|"
        r"\b(?:sepanjang|semua)\s+waktu\b|\ball[ -]time\b",
        question or "", re.IGNORECASE,
    ))


def _period_scope_error(tree: exp.Expression, question: str) -> str | None:
    """Enforce a requested year on the right service date source, or all-time."""
    if _explicit_all_period(question):
        for where in tree.find_all(exp.Where):
            for predicate in where.find_all((
                exp.EQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Between, exp.In,
            )):
                date_columns = [
                    column for column in predicate.find_all(exp.Column)
                    if re.fullmatch(r"tanggal|tgl\w*|date", column.name, re.IGNORECASE)
                ]
                if date_columns and (
                    any(predicate.find_all(exp.Literal))
                    or predicate.find(exp.CurrentDate)
                ):
                    return (
                        "cakupan seluruh periode tidak boleh dipersempit dengan "
                        "filter tanggal; jangan menyalin tahun dari tab/domain lain"
                    )
        return None

    year = _explicit_single_year(question)
    if not year:
        return None
    service_relations = _service_date_relations(tree)
    if service_relations:
        missing = [
            (alias, source) for select, alias, source in service_relations
            if not any(
                _has_year_filter(
                    root, year, required_table=source,
                    required_alias=level_alias, required_select=level_select,
                )
                for root, level_select, level_alias in _service_date_levels(tree, select, alias, source)
            )
        ]
        if missing:
            source_labels = {
                "srvt_wo": f"tanggal WO (srvt_wo.{kebijakan_tanggal.kolom_tanggal('srvt_wo')})",
                "srvt_faktur": f"tanggal faktur (srvt_faktur.{kebijakan_tanggal.kolom_tanggal('srvt_faktur')})",
            }
            labels = " dan ".join(dict.fromkeys(
                source_labels[source] for _alias, source in missing
            ))
            return f"hasil servis tahun {year} harus membatasi {labels}"
    elif not _has_year_filter(tree, year):
        return f"hasil harus tetap dibatasi pada tahun {year} yang diminta"
    return None


def validate_requested_result_shape(sql: str, question: str) -> str | None:
    """Return a repairable intent error if SQL omits a requested dimension.

    Validation runs before SQL execution. Explicit totals remain valid when no
    grouping dimension is requested. A named year accompanying a grouping is
    also enforced so the repair cannot satisfy the dimension while widening
    the requested period.
    """
    dimensions = requested_group_dimensions(question)
    comparison_years = requested_comparison_years(question)
    record_rows_requested = (
        not dimensions and bool(
            _record_detail_requested(question)
            or _RECORD_COUNT_CUE.search(question or "")
        )
    )
    needs_period_check = bool(
        _explicit_single_year(question) or _explicit_all_period(question)
    )
    if (not dimensions and not record_rows_requested and not comparison_years
            and not needs_period_check):
        return None
    try:
        tree = parse_analysis(sql, read=current_dialect())
    except Exception:
        return "SQL tidak dapat diperiksa terhadap dimensi hasil yang diminta"
    branches = _outer_select_branches(tree)
    if not branches:
        return "hasil SQL tidak memiliki SELECT utama yang dapat diperiksa"

    if (dimensions or record_rows_requested or comparison_years) and re.search(
        r"\b(?:seluruh|semua)\s+periode\b", question, re.IGNORECASE,
    ):
        for where in tree.find_all(exp.Where):
            for predicate in where.find_all((
                exp.EQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Between, exp.In,
            )):
                date_columns = [
                    column for column in predicate.find_all(exp.Column)
                    if re.fullmatch(r"tanggal|tgl\w*|date", column.name, re.IGNORECASE)
                ]
                if date_columns and (
                    any(predicate.find_all(exp.Literal))
                    or predicate.find(exp.CurrentDate)
                ):
                    return (
                        "cakupan seluruh periode tidak boleh dipersempit dengan "
                        "filter tanggal; jangan menyalin tahun dari tab/domain lain"
                    )

    if record_rows_requested and not _returns_record_rows(tree):
        return ("permintaan daftar/rincian transaksi harus mengembalikan baris "
                "record, bukan hanya COUNT/SUM atau satu total")
    if record_rows_requested and _requested_record_count(question) is None:
        limit = _query_literal_limit(tree)
        if limit is not None and limit < MAX_LIMIT:
            return ("daftar/rincian tanpa jumlah baris eksplisit tidak boleh "
                    f"dipotong dengan LIMIT di bawah batas sistem {MAX_LIMIT}")

    if comparison_years and not all(
        _comparison_projection_is_separated(tree, branch, comparison_years)
        for branch in branches
    ) and not _union_cabang_memisahkan_tahun(tree, comparison_years) \
            and not _single_year_part(tree, comparison_years, question):
        return pesan_gerbang.perbandingan_tahun(comparison_years, sql)

    for dimension in dimensions:
        for select in branches:
            projected = False
            projected_and_grouped = False
            for index, projection in enumerate(select.expressions):
                if not _projection_matches_dimension(projection, select, dimension):
                    continue
                projected = True
                if _projection_is_grouped(select, projection, index):
                    projected_and_grouped = True
                    break
            if not projected:
                return (f"hasil wajib mengembalikan dimensi '{dimension}' sebagai kolom "
                        "SELECT pada setiap bagian hasil; jangan menggantinya dengan satu total")
            if not projected_and_grouped and not _correlated_dimension_metrics(select,dimension) and (
                _outer_select_has_aggregate(select)
                or not _cte_groups_dimension(tree, select, dimension)
            ):
                return (f"hasil wajib mengelompokkan metrik berdasarkan dimensi "
                        f"'{dimension}' yang diminta")

    if "mekanik" in dimensions and not _has_grouped_mechanic_identity(tree):
        has_mechanic_master = any(
            table.name.casefold() in {
                "srvm_mechanic", "srvm_mekanik", "untm_mekanik",
                "mechanic", "mechanics", "technician", "technicians",
            }
            for table in tree.find_all(exp.Table)
        )
        if has_mechanic_master:
            return ("rincian per mekanik harus menampilkan dan GROUP BY kode "
                    "mekanik yang unik bersama nama agar mekanik bernama sama "
                    "tidak tergabung")
    if "mekanik" in dimensions and _groups_transaction_mechanic_name(tree):
        return ("rincian per mekanik dengan tabel master tidak boleh GROUP BY "
                "nama dari detail transaksi karena variasi nama dapat memecah "
                "satu kode mekanik menjadi beberapa baris; gunakan nama master")

    if _service_date_relations(tree):
        period_error = _period_scope_error(tree, question)
        if period_error:
            return period_error
    elif dimensions or record_rows_requested or comparison_years:
        year = _explicit_single_year(question)
        if year and not _has_year_filter(tree, year):
            return f"hasil harus tetap dibatasi pada tahun {year} yang diminta"

    return None


def purchase_semantics_error(sql: str, question: str, *, request_spec: dict | None = None) -> str | None:
    """Validate physical purchase sources, including referenced CTE projections."""
    from app.services.request_semantics import customer_purchase, purchase_date_column, explicit_date_range
    from sqlglot.optimizer.scope import build_scope, Scope
    if not re.search(r'\b(?:pembelian|pengadaan|kulakan)\b',question,re.I):
        return None
    try:
        root=build_scope(parse_analysis(sql,read=current_dialect()))
    except Exception:
        return _lewati('purchase_semantics_error')
    if root is None:
        return None
    scopes,seen=[],set()
    def visit(scope):
        if id(scope) in seen:return
        seen.add(id(scope));scopes.append(scope)
        for _node,source in scope.selected_sources.values():
            if isinstance(source,Scope):visit(source)
        for source in scope.subquery_scopes:visit(source)
        for source in scope.set_operation_scopes:visit(source)
    visit(root)
    def physical(scope,column,visited=None):
        visited=visited or set()
        sources=[source for alias,(_node,source) in scope.selected_sources.items()
                 if not column.table or alias.lower()==column.table.lower()]
        if len(sources)!=1:return set()
        source=sources[0]
        if isinstance(source,exp.Table):return {(source.name.lower(),column.name.lower(),id(scope))}
        key=(id(source),column.name.lower())
        if key in visited:return set()
        projections=source.expression.expressions if isinstance(source.expression,exp.Select) else []
        projection=next((p for p in projections if p.alias_or_name.lower()==column.name.lower()),None)
        if projection is None and any(isinstance(p,exp.Star) or isinstance(p.this,exp.Star) for p in projections):
            return physical(source,exp.column(column.name),visited|{key})
        return set().union(*(physical(source,c,visited|{key}) for c in projection.find_all(exp.Column))) if projection is not None else set()
    tables={s.name.lower() for scope in scopes for _n,s in scope.selected_sources.values() if isinstance(s,exp.Table)}
    if customer_purchase(question):
        if 'untt_penjualan' not in tables or 'untt_pembelian' in tables:
            return 'Pembelian pelanggan berasal dari untt_penjualan dan relasi pelanggan, bukan pengadaan dealer untt_pembelian.'
        return None
    if re.search(r'\b(?:laba|profit|margin|hpp)\b',question,re.I):return None
    if re.search(r'\b(?:neto|netto)\b|termasuk\s+retur',question,re.I):
        return ('Laporan pembelian neto memerlukan kebijakan ledger retur dan tanggal kejadian '
                'yang terkonfirmasi. Transaksi pembelian valid positif bukan pengganti laporan neto.')
    if 'untt_pembelian' not in tables:
        return 'Pembelian dealer harus memakai sumber pengadaan untt_pembelian, bukan penjualan ke pelanggan.'
    basis=purchase_date_column(question)
    source_domain=((request_spec or {}).get('domains') or {}).get('pembelian') or {}
    if basis is None:
        declared=source_domain.get('date_source') or ''
        provenance=source_domain.get('source_provenance') or {}
        table,_,column=declared.rpartition('.')
        if (provenance.get('date_source')=='vanna_native_tool_declaration'
                and table.casefold().split('.')[-1]=='untt_pembelian' and column):
            basis=column.casefold()
        else:
            return 'Dasar tanggal bisnis pembelian belum dipetakan ke kolom fisik dari KB/skema. Nyatakan date_source yang terkonfirmasi, jangan menebak nama kolom dari label tanggal.'
    from app.services.vanna_context import month_window
    from datetime import date
    window=month_window(question)
    bounds=source_domain.get('date_range') or explicit_date_range(question)
    expected=('untt_pembelian',basis)
    year=_explicit_single_year(question)
    matched_year=False
    bounded_facts=set()
    purchase_facts={id(scope) for scope in scopes for _n,s in scope.selected_sources.values()
                    if isinstance(s,exp.Table) and s.name.lower()=='untt_pembelian'}
    amounts=set()
    for scope in scopes:
        select=scope.expression
        if not isinstance(select,exp.Select):continue
        where=select.args.get('where')
        date_nodes=[]
        if where is not None:
            date_nodes=[n for n in where.find_all(exp.Predicate)
                        if any(l.is_string and re.match(r'^20\d{2}-',str(l.this)) for l in n.find_all(exp.Literal))
                        or n.find(exp.Extract,exp.DateTrunc,exp.TimestampTrunc,exp.TimeToStr)]
        date_nodes += [p for p in select.expressions if p.find(exp.Extract,exp.DateTrunc,exp.TimestampTrunc,exp.TimeToStr)]
        for node in date_nodes:
            refs=set().union(*(physical(scope,c) for c in node.find_all(exp.Column)))
            dates={c for t,c,_origin in refs if t=='untt_pembelian' and (c=='tanggal' or c.startswith('tgl'))}
            if dates and dates!={basis}:
                label='tanggal campuran' if len(dates)>1 else 'dasar tanggal'
                return f'Pembelian memakai {label} yang tidak sesuai: gunakan untt_pembelian.{basis} sesuai permintaan/KB, bukan '+', '.join(sorted(dates))+'.'
        if where is not None and year:
            lower,upper=set(),set()
            def parts(n):
                if isinstance(n,(exp.Where,exp.Paren)):return parts(n.this)
                if isinstance(n,exp.And):return parts(n.this)+parts(n.expression)
                return [] if isinstance(n,exp.Or) else [n]
            for predicate in parts(where):
                if isinstance(predicate,exp.Between):
                    left=predicate.this
                    # An inclusive date range ends at Dec 31 only after date casting.
                    is_date=isinstance(left,exp.Cast) and left.args['to'].sql().upper()=='DATE'
                    lo,hi=predicate.args.get('low'),predicate.args.get('high')
                    lo,hi=buka_literal(lo),buka_literal(hi)
                    refs=set().union(*(physical(scope,c) for c in left.find_all(exp.Column)))
                    if (is_date and {(t,c) for t,c,_origin in refs}=={expected}
                            and isinstance(lo,exp.Literal) and isinstance(hi,exp.Literal)
                            and lo.this==f'{year}-01-01' and hi.this==f'{year}-12-31'):
                        bounded_facts.update(o for _t,_c,o in refs)
                    continue
                if not isinstance(predicate,(exp.GTE,exp.GT,exp.LTE,exp.LT,exp.EQ)):continue
                left,right=predicate.this,predicate.expression
                left=buka_literal(left)
                right=buka_literal(right)
                op=type(predicate)
                if isinstance(left,exp.Literal):
                    left,right=right,left
                    op={exp.GTE:exp.LTE,exp.GT:exp.LT,exp.LTE:exp.GTE,exp.LT:exp.GT,exp.EQ:exp.EQ}[op]
                if left.find(exp.Add,exp.Sub,exp.Interval):continue
                refs=set().union(*(physical(scope,c) for c in left.find_all(exp.Column)))
                if {(t,c) for t,c,_origin in refs}!={expected}:continue
                right=buka_literal(right)
                if not isinstance(right,exp.Literal):continue
                key=(left.sql(dialect=current_dialect()).lower(),frozenset(o for _t,_c,o in refs))
                expected_lower=bounds['start'] if bounds else date(int(year),window[0],1).isoformat() if window else f'{year}-01-01'
                expected_upper=bounds['end_exclusive'] if bounds else date(int(year)+(window[1]==12),window[1]%12+1,1).isoformat() if window else f'{int(year)+1}-01-01'
                # '2023-01-01 00:00:00' (bentuk ClickHouse/T-SQL) sama dengan batas '2023-01-01'.
                batas=literal_tanggal(right.this)
                if op is exp.GTE and batas==expected_lower:lower.add(key)
                if op is exp.LT and batas==expected_upper:upper.add(key)
                if isinstance(predicate,exp.EQ) and isinstance(left,exp.Extract) and str(left.this).upper()=='YEAR' and right.this==year:
                    matched_year=True
                    bounded_facts.update(o for _t,_c,o in refs)
                if isinstance(predicate,exp.EQ) and right.this==year and re.search(
                        r"(?:EXTRACT\(YEAR|DATE_PART\('year'|TO_CHAR\(.*['\"]YYYY['\"])",
                        left.sql(dialect=current_dialect()),re.I):
                    bounded_facts.update(o for _t,_c,o in refs)
            matched_year=matched_year or bool(lower & upper)
            for _key,origins in lower & upper:bounded_facts.update(origins)
        for summed in select.find_all(exp.Sum):
            if _nearest_select(summed) is select:
                amounts.update((t,c) for t,c,_origin in set().union(*(physical(scope,c) for c in summed.find_all(exp.Column))))
    if year and not purchase_facts.issubset(bounded_facts):
        return f'Pembelian tahun {year} harus membatasi untt_pembelian.{basis} pada setiap sumber fakta.'
    component=bool(re.search(r'\bdpp\b|\bppn\b|sebelum\s+pajak',question,re.I))
    money_requested=bool(re.search(r'\b(?:nilai|nominal|dpp|ppn|omzet)\b',question,re.I))
    if (amounts or money_requested) and not component and ('untt_pembelian','hpunit') not in amounts:
        return 'Nilai total pembelian termasuk pajak berasal dari untt_pembelian.hpunit; DPP/PPN tidak boleh menggantikannya.'
    for token,column in [('dpp','hpdpp'),('ppn','hpppn')]:
        if re.search(rf'\b{token}\b',question,re.I) and ('untt_pembelian',column) not in amounts:
            return f'Metrik {token.upper()} pembelian yang diminta harus memakai untt_pembelian.{column}.'
    return None


# Cadangan untuk tabel yang belum dicakup dataset katalog (review 4.2: katalog adalah sumbernya bila tersedia).
KEBIJAKAN_STATUS_CADANGAN={'untt_penjualan':('batal','retur'),'untt_pembelian':('batal','retur'),
                           'srvt_wo':('batal',),'srvt_faktur':('batal',)}


def transaction_status_error(sql: str, question: str, schema: dict,
                             policy: dict[str, tuple[str, ...]] | None = None) -> str | None:
    """Check valid transaction policy without silently editing Agent SQL.

    Flags are followed through referenced CTEs. A selected label or a filter
    on another relation cannot stand in for filtering the transaction fact.
    Only columns actually present in the effective schema are required.
    `policy` maps table -> flags that mark invalid rows; None = cadangan bawaan.
    """
    from sqlglot.optimizer.scope import build_scope, Scope
    policy=KEBIJAKAN_STATUS_CADANGAN if policy is None else policy
    try:root=build_scope(parse_analysis(sql,read=current_dialect()))
    except Exception:return _lewati('transaction_status_error')  # SQL safety parser reports syntax separately.
    if root is None:return None
    scopes=[];seen=set();facts={}
    def visit(scope):
        if id(scope) in seen:return
        seen.add(id(scope));scopes.append(scope)
        for alias,(_node,source) in scope.selected_sources.items():
            if isinstance(source,Scope):visit(source)
            elif isinstance(source,exp.Table) and source.name.lower() in policy:
                facts[(id(scope),alias.lower())]=source.name.lower()
        for child in scope.subquery_scopes:visit(child)
        for child in scope.set_operation_scopes:visit(child)
    visit(root)
    def ref(scope,node,path=None):
        path=path or set()
        while isinstance(node,(exp.Cast,exp.Paren,exp.Alias)):node=node.this
        if isinstance(node,exp.Coalesce):
            if not all(false_value(v) for v in node.expressions):return set()  # COALESCE(flag,0): bentuk katalog ClickHouse
            return ref(scope,node.this,path)
        if not isinstance(node,exp.Column):return set()
        sources=[(a,s) for a,(_n,s) in scope.selected_sources.items()
                 if not node.table or a.lower()==node.table.lower()]
        if len(sources)!=1:return set()
        alias,source=sources[0]
        if isinstance(source,exp.Table):return {(id(scope),alias.lower(),node.name.lower())}
        key=(id(source),node.name.lower())
        if key in path:return set()
        projections=source.expression.selects
        p=next((p for p in projections if p.alias_or_name.lower()==node.name.lower()),None)
        if p is None and any(p.is_star for p in projections):return ref(source,exp.column(node.name),path|{key})
        return ref(source,p,path|{key}) if p is not None else set()
    # Flag 0/1 (MySQL tinyint(1), ClickHouse Bool/UInt8) setara FALSE/TRUE; nilai angka lain bukan flag.
    def false_value(node):
        return (isinstance(node,exp.Boolean) and node.this is False) or (
            isinstance(node,exp.Literal) and not node.is_string and node.this=='0')
    def true_value(node):
        return (isinstance(node,exp.Boolean) and node.this is True) or (
            isinstance(node,exp.Literal) and not node.is_string and node.this=='1')
    def exclusions(scope,node):
        if node is None:return set()
        if isinstance(node,(exp.Where,exp.Paren)):return exclusions(scope,node.this)
        if isinstance(node,exp.And):return exclusions(scope,node.this)|exclusions(scope,node.expression)
        if isinstance(node,exp.Or):return exclusions(scope,node.this)&exclusions(scope,node.expression)
        if isinstance(node,exp.Not):
            child=node.this
            while isinstance(child,exp.Paren):child=child.this
            if isinstance(child,exp.Is) and true_value(child.expression):return ref(scope,child.this)
            return ref(scope,child)
        if isinstance(node,(exp.EQ,exp.Is,exp.NEQ)):
            for flag,value in [(node.this,node.expression),(node.expression,node.this)]:
                if (isinstance(node,exp.NEQ) and true_value(value)
                        or not isinstance(node,exp.NEQ) and false_value(value)):
                    return ref(scope,flag)
                if isinstance(node,exp.Is) and isinstance(value,exp.Null):return ref(scope,flag)
        return set()
    def selections(scope,node):
        """Filter yang memilih HANYA baris berflag: flag = TRUE, flag IS TRUE, atau flag polos."""
        if node is None:return set()
        if isinstance(node,(exp.Where,exp.Paren)):return selections(scope,node.this)
        if isinstance(node,exp.And):return selections(scope,node.this)|selections(scope,node.expression)
        if isinstance(node,exp.Or):return selections(scope,node.this)&selections(scope,node.expression)
        if isinstance(node,(exp.EQ,exp.Is)):
            for flag,value in [(node.this,node.expression),(node.expression,node.this)]:
                if true_value(value):return ref(scope,flag)
            return set()
        if isinstance(node,(exp.Column,exp.Coalesce)):return ref(scope,node)
        return set()
    filtered=set()
    chosen=set()
    for scope in scopes:
        select=scope.expression
        if not isinstance(select,exp.Select):continue
        filtered|=exclusions(scope,select.args.get('where'))
        chosen|=selections(scope,select.args.get('where'))
        for join in select.args.get('joins') or []:
            exclusions_on=exclusions(scope,join.args.get('on'))
            side=str(join.args.get('side') or '').upper()
            if not side:filtered|=exclusions_on
            elif side in {'LEFT','RIGHT'}:
                right_alias=join.this.alias_or_name.casefold()
                right_origins={(o,a) for (o,a) in facts if o==id(scope) and a==right_alias}
                source=scope.selected_sources.get(right_alias)
                if source and isinstance(source[1],Scope):
                    child_scopes={id(s) for s in source[1].traverse()}
                    right_origins|={(o,a) for (o,a) in facts if o in child_scopes}
                filtered|={r for r in exclusions_on if ((r[0],r[1]) in right_origins)==(side=='LEFT')}
    # Kebijakan memakai nama kanonik huruf kecil; skema ClickHouse memakai "UntT_Penjualan" dan "Retur".
    # Nama fisik lewat kamus nama (Fase 1.2). Kolom yang bentrok beda huruf tetap diwajibkan (default-deny).
    kamus=kamus_nama(schema)
    for (origin,alias),table in facts.items():
        nama_tabel=kamus.tabel(table) or table
        kolom_asli={}
        for flag in policy[table]:
            kolom=kamus.kolom(table,flag) or next(
                (c for c in sorted(kamus.kolom_tabel(table)) if c.casefold()==flag), None)
            if kolom:
                kolom_asli[flag]=kolom
        columns=set(kolom_asli)
        # Sumber yang sengaja memilih baris berflag yang diminta ("penjualan yang dibatalkan")
        # menjawab populasi baris itu, bukan transaksi valid: flag lain pada sumber yang sama
        # tidak diwajibkan dikecualikan (penjualan batal yang juga retur tetap terhitung batal).
        # Keputusan pengguna 2026-12-05, menggantikan aturan run #86.
        if any(f in columns and (origin,alias,f) in chosen and _flag_diminta_positif(question,f)
               for f in policy[table]):
            continue
        for flag in policy[table]:
            included=bool(re.search(r'\b(?:termasuk|sertakan|ikutkan|masukkan|tanpa\s+filter)\s+(?:transaksi\s+)?'+flag+r'\b',question,re.I))
            if flag in columns and not included and (origin,alias,flag) not in filtered:
                kolom=kolom_asli[flag]
                sumber=nama_tabel if alias==table else alias
                return (f'Transaksi valid harus mengecualikan {nama_tabel}.{kolom} pada sumber {sumber}; label valid saja tidak membatasi baris. '
                        f'Tambahkan filter {sumber}.{kolom} = FALSE (atau NOT COALESCE({sumber}.{kolom}, false)) pada WHERE sumber itu, '
                        f'sekalipun filter lain pada kolom status sudah ada. Pertahankan permintaan inklusi yang eksplisit.')
    return None


_KATA_FLAG={'batal':r'(?:di)?batal(?:kan|in)?|pembatalan','retur':r'(?:di)?retur(?:kan)?|pengembalian'}
_NEGASI_FLAG=r'\b(?:tidak|tak|tanpa|bukan|kecuali|selain|non|jangan|exclude|di\s+luar)\b'


def _flag_diminta_positif(question: str, flag: str) -> bool:
    """True bila pertanyaan menyebut flag (mis. "yang dibatalkan") tanpa negasi di dekatnya.

    Negasi seperti "tanpa yang dibatalkan" atau "tidak termasuk batal" artinya pengguna
    ingin baris itu DIKECUALIKAN, sehingga gate tetap mewajibkan pengecualian.
    """
    kata=_KATA_FLAG.get(flag) or rf'(?:di)?{re.escape(flag)}(?:kan|in)?'
    if not re.search(rf'\b(?:{kata})\b',question,re.I):return False
    return not re.search(_NEGASI_FLAG+rf'(?:\s+\w+){{0,3}}\s+(?:yang\s+)?(?:{kata})\b',question,re.I)


def _is_ranking_function(node):
    return isinstance(node,exp.RowNumber) or isinstance(node,exp.Anonymous) and node.name.upper() in {'RANK','DENSE_RANK'}         or type(node).__name__ in {'Rank','DenseRank'}


def _ranking_cohort_error(root, spec, count):
    """Check the scope used to select groups, independently of display rows."""
    cohort=(spec.get('ranking') or {}).get('cohort')
    if cohort not in {'shared','per_period'} or not count or (spec.get('ranking') or {}).get('kelompok_periode'):return None  # periode itu sendiri yang diperingkat
    if len(spec.get('periods') or [])<2 and not set(spec.get('dimensions') or []) & {'month','week','quarter','day'}:return None
    from app.services.sqlglot_kompat import lineage
    from sqlglot.optimizer.scope import Scope
    from app.services.result_semantics import _value_lineage
    sources={cte.alias:cte.this for cte in root.expression.find_all(exp.CTE)}
    def temporal(scope,expression):
        if isinstance(expression,exp.Star):
            return any(temporal(source,p) for _node,source in scope.selected_sources.values() if isinstance(source,Scope)
                       for p in source.expression.selects)
        probe=scope.expression.copy();probe.set('expressions',[exp.alias_(expression.copy(),'__period')])
        try:nodes=list(_value_lineage(lineage('__period',probe,sources=sources,dialect=current_dialect())))
        except Exception:return False
        local=[n for node in nodes for n in node.expression.walk(prune=lambda n:isinstance(n,(exp.Select,exp.Subquery,exp.CTE)))]
        if any(isinstance(n,exp.AggFunc) for n in local):return False
        return any(isinstance(n,exp.Extract) and str(n.this).upper() in {'YEAR','MONTH','DAY','WEEK','QUARTER'}
                   or isinstance(n,(exp.DateTrunc,exp.TimestampTrunc)) for n in local)
    windows=[];selectors=[]
    for scope in root.traverse():
        select=scope.expression
        if not isinstance(select,exp.Select):continue
        limit=select.args.get('limit')
        if limit and isinstance(limit.expression,exp.Literal) and str(limit.expression.this)==str(count):
            selectors.append((scope,select))
        for window in select.find_all(exp.Window):
            if _nearest_select(window) is select and _is_ranking_function(window.this):
                windows.append((scope,window))
    partitioned=[any(temporal(scope,p) for p in window.args.get('partition_by') or []) for scope,window in windows]
    if cohort=='shared':
        if any(partitioned) or any(any(temporal(scope,p) for p in select.args['group'].expressions) for scope,select in selectors if select.args.get('group')):
            return 'Ranking gabungan harus memilih kelompok yang sama dari seluruh periode, bukan ranking terpisah per tahun/bulan.'
    elif not any(partitioned):
        bounded={year for _scope,select in selectors for year in spec.get('periods') or [] if _has_year_filter(select,str(year))}
        if not set(spec.get('periods') or []).issubset(bounded) or not bounded:
            return 'Ranking per periode harus dipilih di dalam setiap tahun/bulan, melalui partisi periode atau pemilihan terpisah yang dibatasi periode tersebut.'
    return None


def _user_asked_for_measure(spec: dict) -> bool:
    """True bila ukuran bisnis datang dari kata-kata pengguna.

    Model kadang mengisi `ranking.basis` sendiri untuk permintaan yang tidak
    meminta ukuran apa pun ("5 work order terbaru"). Memeriksa ukuran yang
    tidak pernah diminta membuat query benar ditolak berulang kali, jadi
    pemeriksaan hanya berlaku bila pengguna menyebut ukurannya. Yang dibaca
    hanya teks pertanyaan, bukan `spec['ranking']` yang diisi model.
    """
    import re
    text=spec.get('resolved_question') or spec.get('original_question') or ''
    from app.services.vanna_context import ranking_context
    if ranking_context(text).get('basis'):
        return True
    # "berdasarkan piutang", "menurut sisa tagihan": apa pun yang dipakai
    # sebagai dasar peringkat adalah ukuran, kecuali urutan tanggal/identitas.
    # Daftar kata ukuran tidak bisa lengkap; yang menentukan adalah bentuk
    # kalimatnya, bukan kosakata ukurannya.
    for match in re.finditer(r'\b(?:berdasarkan|menurut)\s+([^,;.?!\n]{1,40})',text,re.I):
        phrase=' '.join(match[1].split()[:3]).casefold()
        if phrase and not re.match(
                r'(?:tanggal|tgl|waktu|tahun|bulan|periode|abjad|nama|kode|nomor|urutan|kota|wilayah|cabang)\b',
                phrase):
            return True
    money=bool(re.search(r'\b(?:nilai|nominal|omzet|pendapatan|dpp|ppn|biaya|harga|rupiah)\b',text,re.I))
    counted=bool(re.search(
        r'\b(?:jumlah|transaksi|faktur|unit|kunjungan|wo|work\s*order|pelanggan|'
        r'mekanik|salesman|sa)\b[^.?!]{0,24}?'
        r'\b(?:terbanyak|tertinggi|teratas|terlaku|terlaris|paling\s+banyak)\b',text,re.I))
    quantity=counted or bool(re.search(
        r'\b(?:volume|kunjungan|unit\s+entry|jumlah\s+(?:unit|faktur|transaksi|pekerjaan|kunjungan))\b',
        text,re.I))
    return money or quantity


def structured_scope_error(sql: str, spec: dict) -> str | None:
    """Enforce preserved modifiers using physical lineage, not output labels."""
    from sqlglot.optimizer.scope import build_scope
    try:root=build_scope(parse_analysis(sql,read=current_dialect()))
    except Exception:return _lewati('structured_scope_error')  # Security/syntax gates remain authoritative.
    if root is None:return None
    count=spec.get('requested_count')
    ranking=spec.get('ranking') or {}
    if spec.get('purpose')=='diagnostic' and ranking.get('include_other'):count=None
    if count:
        cohort_reason=_ranking_cohort_error(root,spec,count)
        if cohort_reason:return cohort_reason
        # "Tampilkan 5 ..." tanpa ukuran bisnis adalah daftar, bukan peringkat.
        # Membatasi 5 baris tanpa urutan berarti baris yang tampil sembarang.
        if not _user_asked_for_measure(spec):
            for scope in root.traverse():
                select=scope.expression
                limit=select.args.get('limit')
                if (limit and isinstance(limit.expression,exp.Literal)
                        and str(limit.expression.this)==str(count)
                        and not select.args.get('order')
                        and not any(_is_ranking_function(w.this)
                                    for w in select.find_all(exp.Window))):
                    return (f'Daftar {count} baris membatasi hasil tanpa '
                            'urutan. Urutkan berdasarkan kolom yang diminta '
                            '(mis. tanggal terbaru), atau hentikan batas '
                            'tampilan bila seluruh baris yang diminta.')
        direction=ranking.get('direction')
        if direction:
            choices=[]
            for scope in root.traverse():
                select=scope.expression;limit=select.args.get('limit')
                if limit and isinstance(limit.expression,exp.Literal) and str(limit.expression.this)==str(count) and select.args.get('order'):
                    choices.append(select.args['order'].expressions[0])
                choices.extend(window.args['order'].expressions[0] for window in select.find_all(exp.Window)
                               if _is_ranking_function(window.this) and window.args.get('order'))
            if choices and not any(bool(order.args.get('desc'))==(direction=='desc') for order in choices):
                return 'Arah ranking tidak sesuai permintaan tertinggi/terendah. Pertahankan ukuran dan periode, lalu perbaiki arah pemilihan kelompok.'
        bounds=[]
        for scope in root.traverse():
            select=scope.expression
            limit=select.args.get('limit')
            if limit and isinstance(limit.expression,exp.Literal):bounds.append(str(limit.expression.this))
            for node in select.find_all(exp.LTE):
                if isinstance(node.expression,exp.Literal):bounds.append(str(node.expression.this))
        if str(count) not in bounds:
            pesan=pesan_gerbang.ranking_belum_diterapkan(count)
            if spec.get('ranking_origin')=='inherited':
                # Penolakan tetap berlaku (default-deny), tetapi model diberi
                # jalan resmi bila batas warisan tidak relevan untuk topik baru.
                pesan+=(f' Batas {count} ini diwarisi dari permintaan sebelumnya, bukan disebut pada '
                        'pertanyaan saat ini. Bila pertanyaan saat ini bukan lanjutan ranking tersebut, '
                        'kirim ulang run_sql dengan request_interpretation action new_topic dan SQL '
                        'sesuai pertanyaan saat ini.')
            return pesan
        if ranking.get('include_other') and not any(
                isinstance(node,exp.Literal) and node.is_string and str(node.this).casefold()=='other'
                for node in root.expression.find_all(exp.Literal)):
            return 'Permintaan mencakup kelompok OTHER. Jangan membuang kelompok di luar ranking.'
        # Check selection order through the same CTE/alias lineage as metrics,
        # rather than accepting an alias that merely says "nilai" or "jumlah".
        basis=ranking.get('basis')
        orders=[]
        for scope in root.traverse():
            select=scope.expression
            limit=select.args.get('limit')
            if limit and str(limit.expression.this)==str(count) and select.args.get('order'):
                orders.append((scope,select.args['order'].expressions[0].this))
            for window in select.find_all(exp.Window):
                if _is_ranking_function(window.this) and window.args.get('order'):
                    orders.append((scope,window.args['order'].expressions[0].this))
        expected={tuple(d['amount_source'].split('.')) for d in (spec.get('domains') or {}).values() if d.get('amount_source')}
        # Tanpa amount_source yang diketahui, tidak ada dasar menilai apakah
        # ukuran yang dipakai cocok. Menolak di sini akan mengulang bug lama:
        # query benar ditolak berulang karena pemeriksaan tanpa pembanding.
        if basis and orders and expected and _user_asked_for_measure(spec):
            from app.services.sqlglot_kompat import lineage
            sources={cte.alias:cte.this for cte in root.expression.find_all(exp.CTE)}
            def matches(scope,expression):
                expressions=[expression]
                lineage_refs=set()
                for column in expression.find_all(exp.Column):
                    try:ordered_lineage=lineage(column.name,scope.expression,sources=sources,dialect=current_dialect())
                    except Exception:
                        # ORDER BY may use an input field that the selecting
                        # CTE intentionally does not return (e.g. SELECT model).
                        probe=scope.expression.copy()
                        probe.set('expressions',[exp.alias_(column.copy(),'__ranking_input')])
                        try:ordered_lineage=lineage('__ranking_input',probe,sources=sources,dialect=current_dialect())
                        except Exception:return False
                    from app.services.result_semantics import _value_lineage
                    for node in _value_lineage(ordered_lineage):
                        if isinstance(node.expression,exp.Table):lineage_refs.add((node.expression.name.casefold(),node.name.split('.')[-1].casefold()))
                        else:expressions.append(node.expression)
                local=[n for e in expressions for n in e.walk(prune=lambda n:isinstance(n,(exp.Select,exp.Subquery,exp.CTE)))]
                refs=lineage_refs | set().union(*(_physical_projection_refs(scope,c) for c in expression.find_all(exp.Column)))
                is_count=any(isinstance(n,exp.Count) for n in local)
                money_measure=bool(refs&expected and any(isinstance(n,(exp.Sum,exp.Avg,exp.Min,exp.Max)) for n in local))
                return bool(refs&expected and not is_count) if basis=='money' else is_count and not money_measure or any(t=='srvt_fakturdetail' and c=='qty' for t,c in refs)
            if not any(matches(scope,expression) for scope,expression in orders):
                return 'Ukuran ranking tidak sesuai: gunakan nominal yang diminta, bukan jumlah, atau jumlah yang diminta, bukan nominal.'
    window=spec.get('month_window')
    if not window:return None
    start,end=window
    from datetime import date
    for domain in (spec.get('domains') or {}).values():
        source=domain.get('date_source','').split('.')
        years=domain.get('periods') or []
        if len(source)!=2 or not years:continue
        target={tuple(source)}
        covered=set()
        month_covered=False
        for scope in root.traverse():
            where=scope.expression.args.get('where')
            if not where:continue
            def and_parts(node):
                if isinstance(node,(exp.Where,exp.Paren)):return and_parts(node.this)
                if isinstance(node,exp.And):return and_parts(node.this)+and_parts(node.expression)
                if isinstance(node,exp.Or):return []
                return [node]
            lower=set();upper=set()
            for predicate in and_parts(where):
                if isinstance(predicate,exp.Between) and isinstance(predicate.this,exp.Extract) and str(predicate.this.this).upper()=='MONTH':
                    refs=set().union(*(_physical_projection_refs(scope,c) for c in predicate.this.find_all(exp.Column)))
                    if refs==target and str(predicate.args['low'].this)==str(start) and str(predicate.args['high'].this)==str(end):month_covered=True
                if not isinstance(predicate,(exp.GTE,exp.LT)):continue
                refs=set().union(*(_physical_projection_refs(scope,c) for c in predicate.this.find_all(exp.Column)))
                value=predicate.expression
                while isinstance(value,(exp.Cast,exp.Paren)):value=value.this
                if refs!=target or not isinstance(value,exp.Literal):continue
                (lower if isinstance(predicate,exp.GTE) else upper).add(str(value.this))
            for year in years:
                lo=date(int(year),start,1).isoformat()
                hi=date(int(year)+(end==12),end%12+1,1).isoformat()
                if lo in lower and hi in upper:covered.add(year)
        if not month_covered and covered!=set(years):
            return f'Rentang bulan {start}–{end} belum terbukti pada sumber tanggal {domain["date_source"]}; jangan mengambil bulan di luar permintaan.'
    return None


def validate_vanna_result_shape(
    sql: str, question: str, *, allow_implicit_report_monthly: bool = True,
    request_spec: dict | None = None,
) -> str | None:
    """Validate dimensions, compared periods, and the monthly report default."""
    if request_spec:
        question=request_spec.get('resolved_question') or question
        structured_reason=structured_scope_error(sql,request_spec)
        if structured_reason:return structured_reason
        if request_spec.get('purpose')=='diagnostic':
            tree=parse_analysis(sql,read=current_dialect())
            years=request_spec.get('periods') or []
            if len(years)>1 and not _has_comparison_period_scope(tree,years):
                return 'Diagnosis harus mempertahankan seluruh periode pembanding, termasuk batas akhirnya.'
            return (kb_fact_source_error(sql,question) or purchase_semantics_error(sql,question,request_spec=request_spec)
                    or service_fact_aggregation_error(sql) or _period_scope_error(tree,question))
    fact_reason = kb_fact_source_error(sql, question)
    if fact_reason:
        return fact_reason
    from app.services.request_semantics import domain_specs
    if domain_specs(question):
        try:
            parsed=parse_analysis(sql,read=current_dialect())
            from sqlglot.optimizer.scope import build_scope, Scope
            def has_source(scope,seen):
                if scope is None or id(scope) in seen:return False
                seen=seen|{id(scope)}
                for _node,source in scope.selected_sources.values():
                    if isinstance(source,exp.Table) or isinstance(source,Scope) and has_source(source,seen):return True
                return (any(has_source(s,seen) for s in scope.set_operation_scopes)
                        or any(has_source(s,seen) for s in scope.subquery_scopes
                               if not s.expression.find_ancestor(exp.Where)))
            if not has_source(build_scope(parsed),set()):
                return ('Jawaban data transaksi harus memakai sumber database yang nyata. '
                        'VALUES/kalender/literal hanya boleh menjadi label atau pengisi kelompok '
                        'yang dihubungkan ke agregat fakta, bukan pengganti jumlah/nominal transaksi.')
        except Exception:
            pass
    reason = purchase_semantics_error(sql, question,request_spec=request_spec)
    if reason:
        return reason
    if 'model' in requested_group_dimensions(question) and not re.search(r'\bkode\s+model\b',question,re.I):
        try:
            from sqlglot.optimizer.scope import build_scope
            root=build_scope(parse_analysis(sql,read=current_dialect()))
            branches=_outer_select_branches(root.expression) if root else []
            physical={source.name.casefold() for scope in root.traverse()
                      for _node,source in scope.selected_sources.values() if isinstance(source,exp.Table)} if root else set()
            if not physical.intersection({'untt_penjualan','untm_tipe','untm_model','untt_datakendaraan'}):
                branches=[]  # Other effective schemas may have a direct model field.
            for branch in branches:
                scope=next((s for s in root.traverse() if s.expression is branch),None)
                projections=[p for p in branch.expressions if _projection_matches_dimension(p,branch,'model')]
                if scope and projections and not any(any(
                        (table,column)==('untm_model','nama') or column in {'nama_model','model_name'}
                        for table,column in set().union(*(_physical_projection_refs(scope,c) for c in p.find_all(exp.Column))))
                        for p in projections):
                    return ('Rincian/ranking model membutuhkan nama master untm_model.nama. '
                            'kode_model tipe adalah identitas model, bukan nama model. '
                            'Relasikan untm_tipe.kode_model=untm_model.kode lalu tampilkan nama '
                            'serta kode unik master. Kode saja dipakai jika pengguna meminta kode model.')
        except Exception:
            pass
    if "warna" in requested_group_dimensions(question) and not re.search(r"\bkode\s+warna\b",question,re.I):
        try:
            parsed=parse_analysis(sql,read=current_dialect())
            for select in parsed.find_all(exp.Select):
                sources=_aliases_for_select(select)
                projections=[p for p in select.expressions if _projection_matches_dimension(p,select,"warna")]
                for projection in projections:
                    if any(c.name.lower()=="kode_warna" and sources.get(c.table.lower())=="untt_datakendaraan"
                           for c in projection.find_all(exp.Column)):
                        return ("Rincian per warna membutuhkan nama warna, bukan hanya kode kendaraan. "
                                "Gunakan LEFT JOIN untm_warna melalui kode_warna=kode lalu tampilkan "
                                "untm_warna.nama, pertahankan kelompok warna tanpa pemetaan.")
        except Exception:
            pass
    reason = sales_dimension_coverage_error(sql, question)
    if reason:
        return reason
    if re.search(r"\b(?:servis|service|perawatan)\b", question, re.I) and re.search(
            r"\b\d+(?:[.,]\d{3})?\s*(?:km|kilometer|k)\b", question, re.I) and not re.search(
            r"\b(?:odometer|odmeter|jarak\s+tempuh|rentang\s+kilometer)\b", question, re.I):
        try:
            tree = parse_analysis(sql, read=current_dialect())
            for predicate in tree.find_all(exp.RegexpLike,exp.RegexpILike):
                if (isinstance(predicate.this,exp.Column) and predicate.this.name.lower()=='nama_tasklist'
                        and any(l.is_string and "\\\\." in l.this for l in predicate.find_all(exp.Literal))):
                    return ("Regex tasklist memiliki backslash ganda sebelum titik sehingga paket seperti 20.000 "
                            "tidak cocok. Pada literal SQL PostgreSQL biasa gunakan satu backslash sebelum "
                            "titik atau kelas [.] untuk pemisah ribuan, bukan dua backslash.")
            predicates = list(tree.find_all(exp.Where, exp.If, exp.Filter, exp.LogicalOr, exp.Join))
            if not any(c.name.lower() == "nama_tasklist" for p in predicates for c in p.find_all(exp.Column)):
                return ("Klasifikasi servis berkala kilometer berasal dari nama_tasklist pada detail WO. "
                        "Rentang odmeter hanya jarak tempuh kendaraan, bukan bukti paket servis. "
                        "Gunakan predikat tasklist dengan batas angka agar 20K tidak mencakup 120K/220K.")
            if not re.search(r"\b(?:semua|seluruh)\s+(?:kunjungan|servis|service|wo|faktur)\b",question,re.I):
                requested,excluded = _requested_service_intervals(question)
                reason = _service_interval_scope_error(tree, requested, excluded)
                if reason:
                    return reason
        except Exception:
            pass
    reason = service_fact_aggregation_error(sql)
    if reason:
        return reason
    reason = service_jasa_component_error(sql, question)
    if reason:
        return reason
    if re.search(r"\bpendapatan\s+jasa\b", question, re.I) and not re.search(
            r"\b(?:persentase|rasio|dibanding|vs|dan\s+omzet|dan\s+total)\b", question, re.I):
        try:
            tree = parse_analysis(sql, read=current_dialect())
            for summed in tree.find_all(exp.Sum):
                select = _nearest_select(summed)
                sources = {t.alias_or_name.lower(): t.name.lower() for t in select.find_all(exp.Table)
                           if _nearest_select(t) is select} if select is not None else {}
                if any(c.name.lower() == "grandtotal" and (
                        sources.get(c.table.lower()) == "srvt_faktur" or
                        not c.table and "srvt_faktur" in sources.values())
                       for c in summed.find_all(exp.Column)):
                    return ("Pendapatan jasa sebagai komponen tidak sama dengan omzet total faktur. "
                            "Gunakan sumber komponen jasa yang tersedia pada skema/KB, bukan grandtotal.")
        except Exception:
            pass
    reason = validate_requested_result_shape(sql, question)
    if reason:
        return reason

    contract = requested_annual_monthly_contract(
        question, allow_implicit_report_monthly=allow_implicit_report_monthly)
    if not contract:
        return None
    grain, year = contract
    try:
        tree = parse_analysis(sql, read=current_dialect())
    except Exception:
        return "SQL tidak dapat diperiksa terhadap rincian waktu yang diminta"
    sql_lower = (sql or "").lower()
    branches = _outer_select_branches(tree)
    if not branches:
        return "hasil laporan tidak memiliki SELECT utama yang dapat diperiksa"
    for select in branches:
        month_projections = [
            (index, projection)
            for index, projection in enumerate(select.expressions)
            if _projection_matches_dimension(projection, select, "month")
        ]
        if not month_projections:
            return pesan_gerbang.dimensi_bulan(sql)
        grouped_month = any(
            _projection_is_grouped(select, projection, index)
            for index, projection in month_projections
        )
        if not grouped_month and not _correlated_dimension_metrics(select,'month') and (
            _outer_select_has_aggregate(select)
            or not _cte_groups_dimension(tree, select, "month")
        ):
            return ("permintaan laporan memerlukan metrik yang dikelompokkan "
                    "per bulan, bukan agregat total atau baris tanpa pengelompokan")

    comparison_years = requested_comparison_years(question)
    if comparison_years and not all(
        _comparison_projection_is_separated(tree, branch, comparison_years)
        for branch in branches
    ) and not _union_cabang_memisahkan_tahun(tree, comparison_years) \
            and not _single_year_part(tree, comparison_years, question):
        return ("laporan perbandingan harus menampilkan periode secara terpisah, "
                "bukan menggabungkannya menjadi satu total")

    if year:
        year_extract = (_has_year_filter(tree, year) or
                        bool(_service_date_relations(tree)) and _period_scope_error(tree,question) is None)
        if not year_extract:
            return f"laporan bulanan harus dibatasi ke tahun {year} yang diminta"

    if grain == "monthly":
        # Kalender kanonik (Fase 1.3): dibaca dari AST, bukan ejaan PostgreSQL; regex tetap sebagai cadangan.
        bentuk = bentuk_kalender(tree)
        has_year_dimension = ("ekstrak", "year") in bentuk or bool(re.search(
            r"\bextract\s*\(\s*year\s+from\b", sql_lower))
        whole_period_month = ("potong", "month") in bentuk or bool(re.search(
            r"\bdate_trunc\s*\(\s*'month'", sql_lower)
            or re.search(r"\bto_char\s*\([^)]*tanggal[^)]*['\"]yyyy-mm['\"]", sql_lower))
        if not whole_period_month and not has_year_dimension and not year:
            return ("rincian seluruh periode harus membedakan tahun-bulan, "
                    "bukan menggabungkan Januari lintas tahun")
    return None


def kb_fact_source_error(sql: str, question: str) -> str | None:
    """Entity identity and known physical quantities cannot become substitutes.

    This validates AI SQL; it never rewrites SQL, changes values or suppresses
    an equivalent query against a different effective schema.
    """
    from app.services.request_semantics import invoice_parts_request
    from sqlglot.optimizer.scope import build_scope
    try:
        root=build_scope(parse_analysis(sql,read=current_dialect()))
        scopes=list(root.traverse()) if root else []
    except Exception:return _lewati('kb_fact_source_error')
    tables={s.name.casefold() for scope in scopes for _n,s in scope.selected_sources.values() if isinstance(s,exp.Table)}
    branches=_outer_select_branches(root.expression) if root else []
    if 'customer' in requested_group_dimensions(question) and 'glbm_customer' in tables:
        if not re.search(r'\b(?:gabung|kelompokkan)\b.*\bnama\b|\bnama\s+(?:unik|yang sama)\b',question,re.I):
            for branch in branches:
                scope=next((s for s in scopes if s.expression is branch),None)
                if scope is None:continue
                identity=[]
                for i,p in enumerate(branch.expressions):
                    if p.find(exp.AggFunc,exp.Subquery):continue
                    refs=set().union(*(_physical_projection_refs(scope,c) for c in p.find_all(exp.Column)))
                    if ('glbm_customer','nomor') in refs:identity.append((i,p))
                if not identity or branch.args.get('group') and not any(_projection_is_grouped(branch,p,i) for i,p in identity):
                    return ('Rincian/ranking customer harus mempertahankan identitas glbm_customer.nomor '
                            'dalam hasil dan pengelompokan, bersama nama. Nama yang sama tidak membuktikan '
                            'pelanggan yang sama; GROUP BY nama saja dapat menggabungkan pelanggan berbeda.')
    if (invoice_parts_request(question) or 'sparepart' in requested_group_dimensions(question) and 'srvt_fakturdetail' in tables) and tables & {'srvt_faktur','srvt_fakturdetail','srvt_partcounterfakturdetail','srvt_wodetail'}:
        header_component=False
        if 'sparepart' not in requested_group_dimensions(question) and not tables & {'srvt_partcounterfakturdetail','srvt_wodetail'}:
            for scope in scopes:
                if isinstance(scope.expression,exp.Select):
                    for p in scope.expression.expressions:
                        refs=set().union(*(_physical_projection_refs(scope,c) for c in p.find_all(exp.Column)))
                        header_component |= ('srvt_faktur','total_parts') in refs
        if 'srvt_fakturdetail' not in tables and not header_component:
            return ('Sumber parts pada faktur servis adalah srvt_fakturdetail dengan identitas kode_referensi '
                    'dan jenis=1, relasi nomor_faktur ke srvt_faktur. Detail counter adalah sumber berbeda; '
                    'jangan menyambungkan nomor faktur lintas jenis hanya karena nama kolom sama.')
        def restricted(node,scope):
            if node is None:return False
            if isinstance(node,(exp.Where,exp.Paren)):return restricted(node.this,scope)
            if isinstance(node,exp.And):return restricted(node.this,scope) or restricted(node.expression,scope)
            if isinstance(node,exp.Or):return restricted(node.this,scope) and restricted(node.expression,scope)
            if isinstance(node,exp.EQ):
                left,right=node.this,node.expression
                if isinstance(left,exp.Literal):left,right=right,left
                return isinstance(left,exp.Column) and isinstance(right,exp.Literal) and str(right.this)=='1' and _physical_projection_refs(scope,left)=={('srvt_fakturdetail','jenis')}
            return False
        conditionally_filtered=True;found_metric=False
        for scope in scopes:
            select=scope.expression
            if not isinstance(select,exp.Select):continue
            for aggregate in select.find_all(exp.Sum,exp.Avg):
                if _nearest_select(aggregate) is not select:continue
                refs=set().union(*(_physical_projection_refs(scope,c) for c in aggregate.find_all(exp.Column)))
                if not refs & {('srvt_fakturdetail','subtotal'),('srvt_fakturdetail','qty')}:continue
                found_metric=True
                cases=list(aggregate.find_all(exp.Case))
                has_case=bool(cases) and all(
                    (case.args.get('default') is None or isinstance(case.args['default'],exp.Null)
                     or isinstance(case.args['default'],exp.Literal) and str(case.args['default'].this)=='0')
                    and all(restricted(b.this,scope) for b in case.args.get('ifs') or []) for case in cases)
                has_filter=isinstance(aggregate.parent,exp.Filter) and restricted(aggregate.parent.expression,scope)
                conditionally_filtered &= has_case or has_filter
        if 'srvt_fakturdetail' in tables and not (found_metric and conditionally_filtered) and not any(restricted(s.expression.args.get('where'),s) or any(restricted(j.args.get('on'),s) for j in s.expression.args.get('joins') or [])
                   for s in scopes if isinstance(s.expression,exp.Select)):
            return 'Komponen parts faktur servis perlu filter jenis=1 pada sumber detail, bukan semua komponen jasa/bahan/OPL.'
    if re.search(r'\b(?:stok|stock)\b',question,re.I) and 'srvt_stockparts' in tables:
        count_items=bool(re.search(r'\b(?:jumlah|berapa|banyaknya)\s+(?:item|sku|jenis|produk|baris)\b',question,re.I))
        requested_component=bool(re.search(r'\b(?:stok\s+awal|stockawal|masuk|keluar|booking|cogs)\b',question,re.I))
        if not count_items and not requested_component:
            for branch in branches:
                scope=next((s for s in scopes if s.expression is branch),None)
                if scope is None:continue
                refs=set().union(*(_physical_projection_refs(scope,c) for p in branch.expressions for c in p.find_all(exp.Column)))
                fields={c for t,c in refs if t=='srvt_stockparts'}
                if not {'stockawal','masuk','keluar'} <= fields and not any(isinstance(p,exp.Star) or isinstance(p.this,exp.Star) for p in branch.expressions):
                    return ('Ukuran stok adalah saldo fisik stockawal+masuk-keluar pada periode/lokasi yang dipilih. '
                            'COUNT baris/jumlah SKU bukan pengganti sisa stok. Tampilkan saldo per item atau '
                            'SUM saldo sesuai pengelompokan yang diminta, dan pertahankan scope snapshot.')
    return None


def _requested_service_intervals(question: str) -> tuple[set[int],set[int]]:
    """Keep explicit package values separate from exclusions, never from dates."""
    from app.services.request_semantics import service_interval_selection
    return service_interval_selection(question)


def unrequested_result_limit_error(sql: str, question: str, rows: list) -> str | None:
    """A filled, invented global LIMIT is not a complete monthly breakdown."""
    dimensions = requested_group_dimensions(question)
    if 'month' not in dimensions or not any(d not in _TEMPORAL_DIMENSIONS for d in dimensions):
        return None
    if _requested_record_count(question) or re.search(r'\b(?:top|tampilkan|daftar)\s+\d+\b',question,re.I):
        return None
    try:
        tree = parse_analysis(sql,read=current_dialect())
        limit = tree.args.get('limit')
        value = limit.expression if limit is not None else None
        if isinstance(value,exp.Literal) and str(value.this).isdigit():
            count = int(value.this)
            if 0 < count < MAX_LIMIT and len(rows) == count:
                return (f'LIMIT global {count} terisi penuh dan tidak diminta pengguna. '
                        'Rincian entitas per bulan belum terbukti lengkap. Gunakan cap tampilan standar '
                        '500 dan ungkapkan truncation, atau ranking di dalam setiap bulan, bukan '
                        'membuang bulan berikutnya dengan LIMIT global.')
    except Exception:
        pass
    return None


def service_package_result_error(sql: str, question: str, columns: list,
                                 rows: list) -> str | None:
    """A comparison must answer empty packages too, without inventing rows.

    SQL safety and package predicate lineage are checked before execution.
    This check returns a repair request to the Agent for a row-shaped package
    comparison that omits an explicitly requested package. Wide COUNT columns
    remain valid and ordinary single-package empty results remain empty.
    """
    requested, _excluded = _requested_service_intervals(question)
    if len(requested) < 2:
        return None
    try:
        from app.services.sqlglot_kompat import lineage
        tree = parse_analysis(sql, read=current_dialect())
        indexes = []
        measured = set()
        label_pattern = r'^\s*(\d+(?:[.,]\d{3})?)\s*(k|km|kilometer)\s*$'
        for index, column in enumerate(columns):
            nodes = list(lineage(str(column), tree, dialect=current_dialect()).walk())
            if nodes[0].expression.find(exp.Count, exp.Sum, exp.Avg, exp.Min, exp.Max):
                intervals = set().union(*(_task_predicate_intervals(node.expression) for node in nodes))
                if len(intervals) == 1:
                    measured.update(intervals)
                continue  # CASE flags inside a numeric measure are not row labels.
            if any(re.match(label_pattern, literal.this, re.I)
                   for node in nodes for literal in node.expression.find_all(exp.Literal)
                   if literal.is_string):
                indexes.append(index)
            for values in tree.find_all(exp.Values):
                alias = values.args.get('alias')
                names = {c.name for c in (alias.args.get('columns') or [])} if alias else set()
                if alias and any(c.table == values.alias and c.name in names
                                 for c in nodes[0].expression.find_all(exp.Column)) and any(
                        literal.is_string and re.match(label_pattern,literal.this,re.I)
                        for literal in values.find_all(exp.Literal)):
                    indexes.append(index)
    except Exception:
        return _lewati('service_package_result_error')  # The pre-execution SQL shape guard owns unsupported lineage.
    if not indexes and not measured:
        return None
    present = set(measured)
    for row in rows:
        for index in indexes:
            value = row.get(columns[index]) if isinstance(row, dict) else row[index]
            match = re.match(label_pattern, str(value), re.I)
            if match:
                number = int(re.sub(r'[.,]', '', match.group(1)))
                present.add(number * 1000 if match.group(2).lower() == 'k' else number)
    missing = requested - present
    if missing:
        labels = ', '.join(f'{n // 1000}K' for n in sorted(missing))
        return (f'Perbandingan belum lengkap: paket {labels} tidak memiliki baris hasil. '
                'Kembalikan hitungan untuk setiap paket yang diminta, termasuk COUNT 0 '
                'jika tidak ada kunjungan. Gunakan agregat terpisah/UNION ALL atau '
                'daftar paket dengan LEFT JOIN agregat. Nol hitungan bukan transaksi bernilai nol.')
    return None


def _task_predicate_intervals(node) -> set[int]:
    """Read literal package values only from physical tasklist comparisons."""
    values=set()
    for predicate in node.find_all(exp.Like,exp.ILike,exp.RegexpLike,exp.RegexpILike,exp.EQ,exp.In):
        if not isinstance(predicate.this,exp.Column) or predicate.this.name.lower()!='nama_tasklist':
            continue
        literals=list(predicate.find_all(exp.Literal))
        # A fixed regex lookup in a CTE/subquery is equivalent to literal
        # predicates. Resolve only literal projections, never runtime columns.
        rhs=predicate.args.get('expression')
        if isinstance(rhs,exp.Column):
            select=_nearest_select(predicate)
            root=predicate
            while root.parent is not None:root=root.parent
            ctes={c.alias_or_name.lower():c.this for c in root.find_all(exp.CTE)}
            frm=select.args.get('from') or select.args.get('from_') if select is not None else None
            sources=([frm.this] if frm is not None else [])+[j.this for j in select.args.get('joins') or []] if select is not None else []
            source=next((s for s in sources if s.alias_or_name.lower()==rhs.table.lower()),None)
            body=source.this if isinstance(source,exp.Subquery) else ctes.get(source.name.lower()) if isinstance(source,exp.Table) else None
            def leaves(n):
                return leaves(n.this)+leaves(n.expression) if isinstance(n,exp.Union) else [n]
            branches=leaves(body) if body is not None else []
            first=branches[0] if branches else None
            index=next((i for i,p in enumerate(first.expressions) if p.alias_or_name.lower()==rhs.name.lower()),None) if isinstance(first,exp.Select) else None
            constant=[]
            if index is not None:
                for branch in branches:
                    if not isinstance(branch,exp.Select) or index>=len(branch.expressions):constant=[];break
                    value=branch.expressions[index]
                    while isinstance(value,(exp.Alias,exp.Cast,exp.Paren)):value=value.this
                    if not isinstance(value,exp.Literal):constant=[];break
                    constant.append(value)
            literals+=constant
        for literal in literals:
            if not literal.is_string:
                continue
            # Digits in regex boundaries/quantifiers are syntax, not packages.
            pattern = re.sub(r'\[[^]]*\]|\{\d+(?:,\d*)?\}', '', literal.this)
            for match in re.finditer(r"(?<!\d)(\d+)(?:[.,](\d{3}))?(?!\d)",pattern):
                value=int(match.group(1)+(match.group(2) or ''))
                if value:
                    values.add(value*1000 if value<1000 else value)
    return values


def _service_interval_scope_error(tree, requested=None, excluded=None) -> str | None:
    """Every service fact must have the requested classification scope.

    Follow only referenced CTEs, not unrelated CTEs defined in WITH. Scalar
    subqueries and CASE/FILTER measures are checked independently.
    """
    requested=requested or set()
    excluded=excluded or set()
    seen_values=_task_predicate_intervals(tree)
    if (requested|excluded)-seen_values:
        missing_positive=requested-seen_values
        missing_excluded=excluded-seen_values
        parts=[]
        if missing_positive:
            parts.append('filter paket positif '+', '.join(f'{n//1000}K' for n in sorted(missing_positive)))
        if missing_excluded:
            parts.append('pengecualian paket '+', '.join(f'{n//1000}K' for n in sorted(missing_excluded))+' pada seluruh WO terkait menggunakan NOT EXISTS')
        return 'Filter tasklist belum memuat '+ ' dan '.join(parts)+'. Pertahankan paket positif dan pengecualian sesuai permintaan.'
    negative_values=set().union(*(_task_predicate_intervals(n) for n in tree.find_all(exp.Not)))
    if excluded and not excluded.issubset(negative_values):
        return "Paket yang dikecualikan harus memiliki predikat pengecualian, bukan filter positif."
    ctes = {c.alias_or_name.lower():c.this for c in tree.find_all(exp.CTE)}
    def contains_service(select,seen=None):
        seen=seen or set()
        for source in _aliases_for_select(select).values():
            if source in {'srvt_wo','srvt_faktur'}:
                return True
            if source in ctes and source not in seen and isinstance(ctes[source],exp.Select) and contains_service(ctes[source],seen|{source}):
                return True
        return False
    resolving=set()
    def has_task(node):
        if node is None:
            return False
        if isinstance(node,(exp.Where,exp.Paren,exp.Alias)):
            return has_task(node.this)
        if isinstance(node,exp.Column):
            select=_nearest_select(node)
            sources=_aliases_for_select(select) if select is not None else {}
            source=sources.get(node.table.lower())
            if not node.table and len(sources)==1:source=next(iter(sources.values()))
            key=(source,node.name.lower())
            if source not in ctes or key in resolving or not isinstance(ctes[source],exp.Select):
                return False
            projection=next((p for p in ctes[source].expressions if p.alias_or_name.lower()==node.name.lower()),None)
            if projection is None:
                return False
            resolving.add(key)
            try:
                return has_task(projection)
            finally:
                resolving.remove(key)
        if isinstance(node,exp.LogicalOr):
            return has_task(node.this)
        if isinstance(node,exp.Max) and isinstance(node.this,exp.Case):
            # A numeric per-WO flag is equivalent to BOOL_OR only for 1/0.
            # This does not approve COUNT(CASE ... ELSE 0), which counts misses.
            case=node.this
            default=case.args.get('default')
            branches=case.args.get('ifs') or []
            return (isinstance(default,exp.Literal) and not default.is_string and default.this=='0'
                    and bool(branches) and all(has_task(b.this)
                        and isinstance(b.args.get('true'),exp.Literal)
                        and not b.args['true'].is_string and b.args['true'].this=='1' for b in branches))
        if isinstance(node,exp.Coalesce):
            return has_task(node.this) and all(isinstance(e,exp.Null) or isinstance(e,exp.Literal)
                                              and not e.is_string and e.this=='0' for e in node.expressions)
        if isinstance(node,exp.And):
            return has_task(node.this) or has_task(node.expression)
        if isinstance(node,exp.Or):
            return has_task(node.this) and has_task(node.expression)
        if isinstance(node,exp.Not):
            if isinstance(node.this,exp.Is) and isinstance(node.this.expression,exp.Null):
                # CASE WHEN classified THEN package END is NULL for misses.
                # Testing its non-NULL value therefore selects that package.
                flag=node.this.this
                if isinstance(flag,exp.Column):return has_task(flag)
            if not requested and excluded and isinstance(node.this,exp.Exists):
                return excluded.issubset(_task_predicate_intervals(node)) and has_task(node.this)
            return False  # Exclusion is not a positive package classification.
        if isinstance(node,exp.EQ):
            for flag,value in ((node.this,node.expression),(node.expression,node.this)):
                if isinstance(flag, exp.Column) and isinstance(value, (exp.Literal, exp.Boolean)):
                    scope = _nearest_select(flag)
                    sources = _aliases_for_select(scope) if scope is not None else {}
                    source = sources.get(flag.table.lower()) if flag.table else next(iter(sources.values()), None) if len(sources)==1 else None
                    body = ctes.get(source)
                    projection = next((p for p in body.expressions if p.alias_or_name.lower()==flag.name.lower()), None) if isinstance(body, exp.Select) else None
                    case = projection.this if isinstance(projection, exp.Alias) else projection
                    if isinstance(case, exp.Case):
                        default = case.args.get('default')
                        equal = lambda x: x is not None and x.sql(dialect=current_dialect())==value.sql(dialect=current_dialect())
                        matches = [b for b in case.args.get('ifs') or [] if equal(b.args.get('true'))]
                        if matches and not equal(default) and all(has_task(b.this) for b in matches):
                            return True
                if (isinstance(flag,exp.Column) and has_task(flag)
                        and (isinstance(value,exp.Boolean) and value.this is True
                             or isinstance(value,exp.Literal) and not value.is_string and value.this=='1')):
                    return True
        if isinstance(node,exp.Is) and isinstance(node.expression,exp.Boolean) and node.expression.this is True:
            return has_task(node.this)
        if isinstance(node,(exp.Like,exp.ILike,exp.RegexpLike,exp.RegexpILike,exp.EQ,exp.In)):
            if isinstance(node.this,exp.Column) and node.this.name.lower()=="nama_tasklist":
                allowed=requested or excluded
                return bool(_task_predicate_intervals(node) & allowed) if allowed else any(
                    l.is_string and re.search(r"\d",l.this) for l in node.find_all(exp.Literal))
        if isinstance(node,exp.Select):
            return restricted(node,set())
        if isinstance(node,exp.Exists):
            sub = node.this
            if not isinstance(sub,exp.Select):
                return False
            aliases=set(_aliases_for_select(sub))
            where=sub.args.get('where')
            correlated=where is not None and any(
                isinstance(eq.this,exp.Column) and isinstance(eq.expression,exp.Column)
                and bool(eq.this.table) and bool(eq.expression.table)
                and ((eq.this.table.lower() in aliases) != (eq.expression.table.lower() in aliases))
                for eq in where.find_all(exp.EQ))
            return correlated and restricted(sub,set())
        if isinstance(node,exp.In):
            query=node.args.get('query')
            return query is not None and has_task(query)
        if isinstance(node,exp.Subquery):
            return has_task(node.this)
        if isinstance(node,exp.Case):
            default=node.args.get("default")
            aggregate=node.parent
            while aggregate is not None and not isinstance(aggregate,exp.AggFunc):
                aggregate=aggregate.parent
            safe_sum_zero = (isinstance(aggregate,exp.Sum) and isinstance(default,exp.Literal)
                             and not default.is_string and str(default.this)=="0")
            if default is not None and not isinstance(default,exp.Null) and not safe_sum_zero:
                return False
            branches=node.args.get("ifs") or []
            return bool(branches) and all(has_task(b.this) for b in branches)
        if isinstance(node,exp.Filter):
            return has_task(node.expression)
        if isinstance(node,exp.AggFunc):
            select=_nearest_select(node)
            return (select is not None and restricted(select,set()) or
                    isinstance(node,(exp.Sum,exp.Max,exp.Min)) and isinstance(node.this,exp.Column) and has_task(node.this) or
                    any(has_task(c) for c in node.find_all(exp.Case)))
        return False
    def restricted(select, seen):
        if has_task(select.args.get("where")) or any(has_task(j.args.get("on")) for j in select.args.get("joins") or []):
            return True
        for t in select.find_all(exp.Table):
            name=t.name.lower()
            if _nearest_select(t) is select and name in ctes and name not in seen:
                parent_join=t.parent
                if isinstance(parent_join,exp.Join) and str(parent_join.args.get('side') or '').upper() in {'LEFT','FULL'}:
                    continue
                body=ctes[name]
                if isinstance(body,exp.Select) and restricted(body,seen|{name}):
                    return True
        return False
    for select in tree.find_all(exp.Select):
        if not contains_service(select) or restricted(select,set()):
            continue
        measures = [a for a in select.find_all(exp.AggFunc) if _nearest_select(a) is select]
        if not measures and any(select is body for body in ctes.values()):
            continue  # A preparation CTE can be classified by its consuming measure.
        if not measures and (isinstance(select.parent,exp.In) or
                isinstance(select.parent,exp.Subquery) and isinstance(select.parent.parent,exp.In)):
            continue  # An IN membership query is not a separately returned service metric.
        if not measures:
            projections=[p for p in select.expressions if not _projection_matches_dimension(p,select,'month')]
            if projections and all(has_task(p) for p in projections):
                continue
            aliases = _aliases_for_select(select)
            service_aliases = {alias for alias, source in aliases.items()
                               if source in {'srvt_wo', 'srvt_faktur'} or
                               source in ctes and isinstance(ctes[source], exp.Select)
                               and contains_service(ctes[source])}
            metric_projections = [p for p in projections if any(
                c.table.lower() in service_aliases or not c.table
                for c in p.find_all(exp.Column))]
            if metric_projections and all(all(has_task(c) for c in p.find_all(exp.Column)
                if c.table.lower() in service_aliases or not c.table)
                for p in metric_projections):
                continue  # Projecting already classified CTE counts through LEFT JOIN.
        if measures and all(has_task(a) or has_task(a.parent) and isinstance(a.parent,exp.Filter) for a in measures):
            continue
        return ("Setiap metrik servis kilometer harus tetap dibatasi tasklist yang diminta. "
                "Jangan menambahkan hitungan/omzet seluruh WO atau faktur di luar klasifikasi tersebut.")
    return None


def sales_dimension_coverage_error(sql: str, question: str) -> str | None:
    """Keep unfiltered model breakdowns from silently losing unmapped facts.

    Ranking and explicit mapped-only/model selections have narrower contracts.
    This check targets the documented direct sales-to-master relationship only.
    """
    if not {"model", "warna"}.intersection(requested_group_dimensions(question)) or _RANKING_CUE.search(question):
        return None
    if re.search(r"\b(?:hanya|khusus)\s+(?:kendaraan|penjualan|transaksi|model).*?"
                 r"\b(?:pemetaan|terpetakan|tersedia)\b", question, re.I) or re.search(
                 r"\bmodel\s+[A-Z][A-Z0-9-]+\b", question):
        return None
    try:
        tree = parse_analysis(sql, read=current_dialect())
        for select in tree.find_all(exp.Select):
            tables = [t for t in select.find_all(exp.Table) if _nearest_select(t) is select]
            if not any(t.name.lower() == "untt_penjualan" for t in tables):
                continue
            for join in select.args.get("joins", []):
                target = join.this
                if isinstance(target, exp.Table) and target.name.lower() in {
                        "untt_datakendaraan", "untm_tipe", "untm_model", "untm_warna"}:
                    if str(join.args.get("side", "")).upper() not in {"LEFT", "FULL"}:
                        return ("Rincian seluruh penjualan per model/warna harus mempertahankan transaksi "
                                "tanpa pemetaan kendaraan/model. Gunakan LEFT JOIN dari penjualan "
                                "ke master dan kelompokkan pemetaan kosong sebagai belum tersedia, "
                                "jangan menghilangkan transaksi lewat INNER JOIN.")
    except Exception:
        pass  # Syntax and security remain the responsibility of the SQL verifier.
    return None


def _physical_projection_refs(scope, column, visited=None):
    """Resolve a projected column to physical fields, including CTE aliases."""
    from sqlglot.optimizer.scope import Scope
    visited = visited or set()
    sources = [source for alias, (_node, source) in scope.selected_sources.items()
               if not column.table or alias.casefold() == column.table.casefold()]
    if not column.table and len(sources) > 1:
        known = {'srvt_faktur':{'grandtotal','total_jasa','total_part','total_bahan'},
                 'srvt_fakturdetail':{'subtotal','jenis','nomor_faktur'},
                 'srvt_stockparts':{'stockawal','masuk','keluar','kode_parts'},
                 'untt_stockfisikkendaraan':{'stockawal','masuk','keluar','kode_tipe'}}
        sources = [source for source in sources if (
            isinstance(source,exp.Table) and column.name.casefold() in known.get(source.name.casefold(),set())
            or isinstance(source,Scope) and isinstance(source.expression,exp.Select)
            and any(p.alias_or_name.casefold()==column.name.casefold() for p in source.expression.expressions))]
    if len(sources) != 1:
        return set()
    source = sources[0]
    if isinstance(source, exp.Table):
        return {(source.name.casefold(), column.name.casefold())}
    if not isinstance(source, Scope):
        return set()
    key = (id(source), column.name.casefold())
    if key in visited or not isinstance(source.expression, exp.Select):
        return set()
    projections = source.expression.expressions
    projection = next((p for p in projections if p.alias_or_name.casefold() == column.name.casefold()), None)
    if projection is None and any(isinstance(p, exp.Star) or isinstance(p.this,exp.Star) for p in projections):
        return _physical_projection_refs(source, exp.column(column.name), visited | {key})
    return set().union(*(_physical_projection_refs(source, c, visited | {key})
                         for c in projection.find_all(exp.Column))) if projection is not None else set()


def service_jasa_component_error(sql: str, question: str) -> str | None:
    """Detail jasa is subtotal of jenis 3, as defined by the reporting views."""
    if not re.search(r'\bpendapatan\s+jasa\b', question, re.I):
        return None
    from sqlglot.optimizer.scope import build_scope
    try:
        root = build_scope(parse_analysis(sql, read=current_dialect()))
        scopes = list(root.traverse()) if root else []
        if re.search(r'\b(?:berdasarkan|menurut)\s+(?:(?:nilai|total|rata-rata)\s+)?pendapatan\s+jasa\b',question,re.I):
            income=False
            for scope in scopes:
                select=scope.expression
                if not isinstance(select,exp.Select):continue
                for aggregate in select.find_all(exp.Sum,exp.Avg,exp.Min,exp.Max):
                    if _nearest_select(aggregate) is not select:continue
                    refs=set().union(*(_physical_projection_refs(scope,c) for c in aggregate.find_all(exp.Column)))
                    income|=bool(refs & {('srvt_faktur','total_jasa'),('srvt_fakturdetail','subtotal')})
            if not income:
                return ('Ukuran ranking yang dipilih adalah pendapatan jasa. Gunakan nominal jasa '
                        'total_jasa faktur atau subtotal detail jasa jenis=3 sesuai hubungan mekanik. '
                        'COUNT/jumlah pekerjaan bukan pengganti ukuran pendapatan yang diminta.')
        def restricted(node, scope):
            if node is None: return False
            if isinstance(node, (exp.Where, exp.Paren)): return restricted(node.this, scope)
            if isinstance(node, exp.And): return restricted(node.this, scope) or restricted(node.expression, scope)
            if isinstance(node, exp.Or): return restricted(node.this, scope) and restricted(node.expression, scope)
            if isinstance(node, exp.EQ):
                left, right = node.this, node.expression
                if isinstance(left, exp.Literal): left, right = right, left
                return (isinstance(left, exp.Column) and isinstance(right, exp.Literal)
                        and str(right.this) == '3'
                        and _physical_projection_refs(scope, left) == {('srvt_fakturdetail', 'jenis')})
            return False
        def filtered_source(scope, seen):
            from sqlglot.optimizer.scope import Scope
            if id(scope) in seen: return False
            seen = seen | {id(scope)}
            for _node, source in scope.selected_sources.values():
                if isinstance(source, Scope) and isinstance(source.expression, exp.Select):
                    if restricted(source.expression.args.get('where'), source) or filtered_source(source, seen):
                        return True
            return False
        for scope in scopes:
            select = scope.expression
            if not isinstance(select, exp.Select): continue
            for summed in select.find_all(exp.Sum):
                if _nearest_select(summed) is not select: continue
                refs = set().union(*(_physical_projection_refs(scope,c) for c in summed.find_all(exp.Column)))
                if ('srvt_fakturdetail','subtotal') not in refs: continue
                if restricted(select.args.get('where'), scope): continue
                # A filtered preparation CTE or conditional aggregate is equivalent.
                if filtered_source(scope, set()): continue
                if isinstance(summed.parent,exp.Filter) and restricted(summed.parent.expression,scope): continue
                cases = list(summed.find_all(exp.Case))
                if cases and all(
                        (case.args.get('default') is None or isinstance(case.args['default'],exp.Null)
                         or isinstance(case.args['default'],exp.Literal) and str(case.args['default'].this)=='0')
                        and all(restricted(branch.this,scope) for branch in case.args.get('ifs') or [])
                        for case in cases): continue
                return ('Pendapatan jasa dari detail faktur harus memakai subtotal jenis=3 '
                        'sesuai pemetaan view laporan, bukan menjumlah part/bahan/OPL. '
                        'Pertahankan tanggal dan status valid faktur induk.')
    except Exception:
        pass  # Syntax and schema gates remain authoritative.
    return None


def service_fact_aggregation_error(sql: str) -> str | None:
    """Invoice totals must not be multiplied by raw WO detail rows.

    EXISTS/IN and deduplicated/preaggregated CTEs remain valid. Check each
    SELECT's actual source rather than labels on the outer projection.
    """
    try:
        tree = parse_analysis(sql, read=current_dialect())
    except Exception:
        return _lewati('service_fact_aggregation_error')  # Parser gate provides the authoritative syntax verdict.
    from sqlglot.optimizer.scope import build_scope, Scope
    root = build_scope(tree)
    if root is None: return None
    def raw_detail(source, seen):
        if isinstance(source, exp.Table):
            return source.name.casefold() in {'srvt_wodetail','srvt_fakturdetail'}
        if not isinstance(source, Scope) or id(source) in seen: return False
        select = source.expression
        if isinstance(select, exp.Select):
            keys = select.args.get('group')
            keys = list(keys.expressions) if keys else select.expressions if select.args.get('distinct') else []
            if len(keys) == 1 and isinstance(keys[0],exp.Column) and _physical_projection_refs(source,keys[0]) in (
                    {('srvt_fakturdetail','nomor_faktur')}, {('srvt_wodetail','nomor_wo')}):
                return False  # One row per invoice/WO is safe to join to its parent.
        return any(raw_detail(child,seen|{id(source)}) for _node,child in source.selected_sources.values())
    for scope in root.traverse():
        select = scope.expression
        if not isinstance(select,exp.Select) or not any(raw_detail(s,set()) for _n,s in scope.selected_sources.values()): continue
        for summed in select.find_all(exp.Sum):
            if _nearest_select(summed) is not select:
                continue
            for col in summed.find_all(exp.Column):
                if any(t=='srvt_faktur' and c in {'grandtotal','total_jasa','total_part','total_bahan'}
                       for t,c in _physical_projection_refs(scope,col)):
                    return ("Omzet faktur tidak boleh dijumlahkan setelah JOIN ke detail WO mentah "
                            "atau detail faktur mentah karena satu faktur dapat berulang. Gunakan EXISTS/IN "
                            "atau agregasikan detail per nomor_wo/nomor_faktur sebelum JOIN, bukan "
                            "SUM(DISTINCT nominal). Untuk pendapatan per mekanik gunakan subtotal "
                            "jasa detail faktur jenis=3, bukan membagikan total seluruh faktur ke tiap detail.")
    return None


def unavailable_result_dimensions(
    sql: str,
    question: str,
    columns: list[str],
    rows: list[dict] | list[list],
) -> list[str]:
    """Find requested grouping columns whose returned values are all placeholders.

    SQL can be structurally grouped while the source has no assigned values for
    that dimension. Such a result is not a meaningful breakdown (for example,
    one group named ``NULL`` for every mechanic).
    """
    dimensions = requested_group_dimensions(question)
    if not dimensions or not columns or not rows:
        return []
    try:
        tree = parse_analysis(sql, read=current_dialect())
    except Exception:
        return []

    returned = {str(column).casefold(): str(column) for column in columns}
    selects = _outer_select_branches(tree)
    unavailable = []
    for dimension in dimensions:
        matching_columns = set()
        for select in selects:
            for projection in select.expressions:
                if not _projection_matches_dimension(projection, select, dimension):
                    continue
                name = (projection.alias_or_name or "").casefold()
                body = projection.this if isinstance(projection, exp.Alias) else projection
                if not name and isinstance(body, exp.Column):
                    name = body.name.casefold()
                if name in returned:
                    matching_columns.add(returned[name])
        values = []
        for row in rows:
            for column in matching_columns:
                if isinstance(row, dict):
                    value = next((v for k, v in row.items()
                                  if str(k).casefold() == column.casefold()), None)
                elif isinstance(row, (list, tuple)):
                    try:
                        value = row[list(returned.values()).index(column)]
                    except (IndexError, ValueError):
                        value = None
                else:
                    value = None
                values.append(value)
        if values and all(
            value is None or str(value).strip().casefold() in _EMPTY_DIMENSION_VALUES
            for value in values
        ):
            unavailable.append(dimension)
    return unavailable


def append_result_shape_instruction(
    prompt: str, question: str, *, allow_implicit_report_monthly: bool = True,
    request_spec: dict | None = None,
) -> str:
    """Make the same deterministic contract visible to the Vanna SQL agent."""
    from app.services.vanna_context import request_context
    import json
    prompt += '\nKonteks permintaan internal (teks asli tetap acuan): '+json.dumps(
        request_spec or request_context(question,question),ensure_ascii=False)
    dimensions = requested_group_dimensions(question)
    record_rows_requested = (
        not dimensions and bool(
            _record_detail_requested(question)
            or _RECORD_COUNT_CUE.search(question or "")
        )
    )
    year = _explicit_single_year(question)
    temporal_contract = requested_annual_monthly_contract(
        question, allow_implicit_report_monthly=allow_implicit_report_monthly)
    comparison_years = requested_comparison_years(question)
    if (not dimensions and not record_rows_requested and not year
            and not temporal_contract and not comparison_years):
        return prompt
    daftar = ", ".join(f"'{dimension}'" for dimension in dimensions)
    contract = []
    if re.search(r'\b(?:servis|service|perawatan)\b',question,re.I):
        positive,excluded=_requested_service_intervals(question)
        if positive:
            contract.append('Positive service package scope: '+', '.join(f'{n//1000}K' for n in sorted(positive))+'. Classify using bounded nama_tasklist predicates, not odometer.')
        if excluded:
            contract.append('Exclude service packages '+', '.join(f'{n//1000}K' for n in sorted(excluded))+'. Apply exclusion to the whole counted WO using NOT EXISTS over related tasklist rows. A positive package predicate alone does not apply this exclusion.')
    if dimensions:
        contract.append(
            f"Return each requested dimension as a named SELECT column: {daftar}. "
            "Aggregate the requested metrics within each dimension and GROUP BY "
            "the same dimension expression. Do not collapse this request into one total."
        )
    if record_rows_requested:
        contract.append(
            "This request asks for transaction/detail records. Return source row "
            "identifiers and requested record fields; do not replace them with "
            "COUNT/SUM or a single total."
        )
        if _requested_record_count(question) is None:
            contract.append(
                "The user did not specify a row count. Do not add an arbitrary "
                "LIMIT below 500; let the verified result cap detect and disclose truncation."
            )
    if "mekanik" in dimensions:
        contract.append(
            "For mechanic breakdowns with a mechanic master table, use the master "
            "name and unique mechanic code. Do not GROUP BY transaction-detail "
            "mechanic names; spelling variants can split one mechanic into multiple rows."
        )
    if temporal_contract:
        grain, contract_year = temporal_contract
        if grain == "annual_monthly" and contract_year:
            contract.append(
                f"This is a report for year {contract_year}. Return the report "
                "at monthly grain with one row per month and the requested metrics; "
                "do not return only a yearly scalar total."
            )
        elif contract_year:
            contract.append(
                f"Group the requested metrics by calendar month within year "
                f"{contract_year}; return a month column and do not collapse the "
                "period to one total."
            )
        else:
            contract.append(
                "No output grain was specified for this report. Use a monthly "
                "trend as the default, with a year-month value such as "
                "DATE_TRUNC('month', transaction_date), grouped with the requested "
                "metrics. Do not merge January across different years or return "
                "only one aggregate total."
            )
    if comparison_years:
        daftar_tahun = ", ".join(comparison_years)
        contract.append(
            f"This request compares years {daftar_tahun}. Preserve each year in "
            "a separate output row or separate year-labeled metric columns; never "
            "sum the compared years into one combined total."
        )
    if year:
        contract.append(
            f"Restrict every requested fact to calendar year {year}, using an "
            f"inclusive lower date {year}-01-01 and exclusive upper date "
            f"{int(year) + 1}-01-01 (or an equivalent exact year predicate). "
            "Do not widen a named-year request to all available years."
        )
    return (
        f"{prompt}\n\n=== REQUIRED RESULT SHAPE FROM USER REQUEST ===\n"
        + " ".join(contract) + " "
        "The verifier checks these dimensions before execution."
    )
