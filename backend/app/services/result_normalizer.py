"""result_normalizer.py — Result Normalizer for Canonical Result Contracts.

Normalizes raw query results into CanonicalResultContract.
Enforces strict segregation between:
- displayed_count (preview rows returned to client)
- business_quantity (true canonical business volume, e.g. 981 PKBs, 952 Units)
- monetary_total (canonical financial total)

Guarantees that preview query rows (e.g. 500 rows limit) are NEVER mistakenly
treated as the total business quantity.
"""

from typing import Dict, Any, List, Optional, Tuple
import re
from decimal import Decimal
from app.models.result_contract import MetricValue, CanonicalResultContract
from app.services.batas_hasil import MAX_LIMIT


def _is_col_money(col_name: str) -> bool:
    c = str(col_name).lower().strip()
    if c in ("id", "nomor", "nomor_wo", "nopolisi", "norangka", "no_spk", "tahun", "bulan"):
        return False
    return any(u in c for u in (
        "grand_total", "grandtotal", "total_servis", "total_sparepart", "total_bahan",
        "total_pendapatan", "total_omzet", "total_omset", "total_biaya", "total_harga",
        "total_uang", "totalakhir", "totalestimasibiaya", "omzet", "omset", "revenue",
        "pendapatan", "harga", "nilai", "rupiah", "rp", "biaya", "dpp", "ppn",
        "hjunit", "hpunit", "hjakhir", "hjpokok", "subtotal", "diskon"
    ))


def _is_col_qty(col_name: str) -> bool:
    c = str(col_name).lower().strip()
    if c == "id" or c.endswith("_id") or c.startswith("nomor_") or c.startswith("no_"):
        return False
    if any(c.startswith(p) for p in ("nama_", "kode_", "status_", "tipe_", "jenis_", "warna_", "model_")):
        return False
    if c in ("account", "rekening", "tahun", "bulan", "periode", "tgl", "tanggal", "divisi", "norangka", "nomor", "nomor_wo", "no_wo", "nomor_pesanan", "no_spk", "nomor_spk", "customer", "pelanggan", "nopolisi"):
        return False
    if _is_col_money(col_name):
        return False
    if any(c.startswith(p) for p in ("total_", "jumlah_", "banyak_", "count_")):
        return True
    if any(c.endswith(s) for s in ("_qty", "_count", "_volume", "_total", "_pkb", "_wo", "_unit", "_item", "_spk")):
        return True
    if re.search(r'\b(volume|qty|kuantiti|kuantitas|banyak|count|pkb|wo|spk|unit|mobil|transaksi|item|jumlah)\b', c):
        return True
    return False


def _rank_qty_col(col_name: str) -> int:
    c = str(col_name).lower().strip()
    if any(q in c for q in ["total_pkb", "total_wo", "jumlah_pkb", "jumlah_wo", "total_pkb_servis"]):
        return 10
    if any(q in c for q in ["total_unit", "jumlah_unit", "total_mobil", "unit_terjual", "jumlah_unit_terjual", "total_unit_terjual"]):
        return 9
    if any(q in c for q in ["total_item", "total_part", "jumlah_part", "item_terjual"]):
        return 8
    if any(q in c for q in ["total_transaksi", "jumlah_transaksi", "total_spk", "jumlah_spk"]):
        return 7
    if any(q in c for q in ["volume", "qty", "kuantitas", "kuantiti"]):
        return 6
    if "total" in c or "jumlah" in c:
        return 5
    if _is_col_qty(c):
        return 3
    return 0


def _rank_money_col(col_name: str) -> int:
    c = str(col_name).lower().strip()
    if any(m in c for m in ["grand_total", "grandtotal", "total_omzet", "total_omset", "total_pendapatan"]):
        return 10
    if any(m in c for m in ["total_servis", "total_biaya", "totalestimasibiaya", "totalakhir", "hjakhir", "total_omzet_unit"]):
        return 8
    if any(m in c for m in ["total_jasa", "jasa", "total_sparepart", "sparepart", "total_bahan", "bahan"]):
        return 6
    if _is_col_money(c):
        return 4
    return 0


def _is_time_series_breakdown(columns: list, rows: list) -> bool:
    if not rows or len(rows) <= 1:
        return False
    time_series_cols = {
        "bulan", "month", "bln", "periode", "period", "minggu", "week",
        "kuartal", "quarter", "qtr", "triwulan", "semester"
    }
    cols_clean = [str(c).lower().strip() for c in columns]
    return any(c in time_series_cols or any(t in c for t in ("bulan", "month", "periode", "minggu", "kuartal", "quarter", "triwulan")) for c in cols_clean)


def _cari_kolom_tahun(columns: list) -> Optional[str]:
    cols = [str(c).lower().strip() for c in columns]
    for orig, c in zip(columns, cols):
        if c in ("tahun", "year", "thn"):
            return orig
    for orig, c in zip(columns, cols):
        if any(yc in c for yc in ("tahun", "year", "thn")):
            return orig
    for orig, c in zip(columns, cols):
        if any(yc in c for yc in ("periode", "period")):
            return orig
    return None


def _agregasi_time_series(rows: list, columns: list, question: str = "") -> dict:
    cols_lower = [str(c).lower().strip() for c in columns]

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

    best_money_col = None
    best_money_rank = -1
    best_qty_col = None
    best_qty_rank = -1
    for c in cols_lower:
        mr = _rank_money_col(c)
        if mr > best_money_rank:
            best_money_rank = mr
            best_money_col = c
        qr = _rank_qty_col(c)
        if qr > best_qty_rank:
            best_qty_rank = qr
            best_qty_col = c

    component_cols = [c for c in cols_lower if any(s in c for s in ("jasa", "total_sparepart", "total_bahan", "sparepart", "bahan")) and not any(g in c for g in ("grand", "totalakhir", "hjakhir"))]
    has_grand_total = any(any(g in c for g in ("grand_total", "grandtotal", "totalakhir", "hjakhir", "total_omzet", "total_uang", "total_servis")) for c in cols_lower)
    sum_components = (len(component_cols) >= 2 and not has_grand_total)

    total_vol = 0
    total_omz = 0.0

    for r in records_to_sum:
        rd = _to_dict(r)
        if best_qty_col and best_qty_col in rd:
            try:
                total_vol += int(float(rd[best_qty_col] or 0))
            except (ValueError, TypeError):
                pass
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

    res = {}
    if best_qty_col:
        res[best_qty_col] = total_vol
    if best_money_col:
        res[best_money_col] = total_omz
    return res


def _seleksi_baris_target_normalizer(rows: list, columns: list, question: str):
    """Pilih baris yang paling relevan dengan pertanyaan user (bukan rows[0] buta)."""
    if len(rows) <= 1:
        return rows[0] if rows else {}
    q_lower = (question or "").lower()
    tahun_matches = re.findall(r"\b(20[1-3][0-9])\b", q_lower)
    if not tahun_matches:
        return rows[-1]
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
        for row in rows:
            rd = _get_row_dict(row)
            val = rd.get(year_col)
            if val is not None:
                try:
                    if int(float(str(val)[:4])) == target_year_int:
                        return row
                except (ValueError, TypeError):
                    if target_year in str(val):
                        return row
    return rows[-1]


class ResultNormalizer:
    """Normalizes raw DB outputs and domain results into CanonicalResultContract."""

    @classmethod
    def normalize(
        cls,
        item: Dict[str, Any] | Any,
        question: str = "",
        domain_hint: str = "",
        default_branch: Optional[str] = None
    ) -> CanonicalResultContract:
        """Normalizes a raw result dict or fanout item into CanonicalResultContract."""
        if isinstance(item, CanonicalResultContract):
            return item

        # Extract basic fields
        if isinstance(item, dict):
            raw_title = item.get("title", item.get("kategori", domain_hint or "Laporan"))
            columns = [str(c) for c in item.get("columns", [])]
            rows = item.get("raw_records", []) or item.get("rows", [])
            full_count = item.get("total_full_count")
            full_money = item.get("total_full_money")
            is_truncated_flag = item.get("truncated", False)
            preview_limit = item.get("preview_limit", MAX_LIMIT)
            branch = item.get("branch") or default_branch or "CURRENT_TENANT"
            period = item.get("period")
            explicit_vol = item.get("volume", item.get("total_transaksi"))
            explicit_omz = item.get("omzet", item.get("total_omzet"))
        else:
            raw_title = domain_hint or "Laporan"
            columns = []
            rows = []
            full_count = None
            full_money = None
            is_truncated_flag = False
            preview_limit = MAX_LIMIT
            branch = default_branch or "CURRENT_TENANT"
            period = None
            explicit_vol = None
            explicit_omz = None

        displayed_count = len(rows)
        domain = raw_title

        # Detect period and branch from question if not provided
        if question:
            from app.services.scope_resolver import SemanticScopeResolver
            q_scope = SemanticScopeResolver.resolve_from_query(question, default_branch=default_branch)
            if not period and q_scope.period != "UNKNOWN":
                period = q_scope.period
            if not branch or branch == "CURRENT_TENANT":
                if q_scope.branch != "UNKNOWN":
                    branch = q_scope.branch
        if not period and question:
            y_match = re.search(r"\b(20[12]\d)\b", question)
            if y_match:
                period = y_match.group(1)

        # Count semantics detection
        title_lower = raw_title.lower()
        if any(w in title_lower for w in ["servis", "service", "bengkel", "wo", "pkb"]):
            count_semantics = "DISTINCT_PKBS"
            default_unit = "PKB"
        elif any(w in title_lower for w in ["unit", "mobil", "motor", "kendaraan", "penjualan"]):
            count_semantics = "DISTINCT_VEHICLES"
            default_unit = "Unit"
        elif any(w in title_lower for w in ["part", "sparepart", "suku cadang"]):
            count_semantics = "ROW_COUNT"
            default_unit = "Part"
        else:
            count_semantics = "ROW_COUNT"
            default_unit = "Transaksi"

        # Grain detection
        q_lower = (question or "").lower()
        cols_lower = [c.lower() for c in columns]

        is_ts = _is_time_series_breakdown(columns, rows)
        is_detail_q = bool(re.search(r"\b(?:rincian|detail|detil|breakdown|daftar\s+transaksi|semua\s+transaksi)\b", q_lower))
        has_transaction_keys = any(c in cols_lower for c in ["nomor", "nomor_wo", "norangka", "nopolisi", "no_faktur", "no_spk"])
        has_aggregates = any(any(agg in c for agg in ["total_", "jumlah_", "sum(", "count(", "grand_total"]) for c in cols_lower)

        if is_ts:
            grain = "monthly" if any("bulan" in c for c in cols_lower) else "daily"
        elif (is_detail_q or has_transaction_keys) and not has_aggregates:
            grain = "transaction"
        elif any("bulan" in c for c in cols_lower) and displayed_count > 1:
            grain = "monthly"
        elif any("tanggal" in c or "tgl" in c for c in cols_lower) and displayed_count > 1:
            grain = "daily"
        else:
            grain = "summary"

        is_truncated = is_truncated_flag or (displayed_count >= preview_limit if preview_limit else False)

        # Build business_quantity and monetary_total
        business_quantity: Optional[MetricValue] = None
        monetary_total: Optional[MetricValue] = None

        if explicit_vol is not None:
            # Case 1: Explicit volume provided in dictionary
            is_preview = (grain == "transaction" or is_truncated_flag)
            business_quantity = MetricValue(
                name="explicit_volume",
                value=int(explicit_vol),
                unit=default_unit,
                source="PREVIEW_QUERY" if is_preview else "CANONICAL_AGGREGATE"
            )
        elif full_count is not None and full_count > 0:
            # Case 2: Explicit canonical count available (e.g. COUNT(*) OVER() or dedicated count)
            business_quantity = MetricValue(
                name="total_count",
                value=int(full_count),
                unit=default_unit,
                source="EXPLICIT_COUNT"
            )
        elif is_ts and rows:
            # Case 3: Time-series breakdown -> aggregate across months/days
            ts_agg = _agregasi_time_series(rows, columns, question)
            for k, v in ts_agg.items():
                if _is_col_qty(k) and business_quantity is None:
                    business_quantity = MetricValue(
                        name=k,
                        value=int(v),
                        unit=default_unit,
                        source="CANONICAL_AGGREGATE"
                    )
                elif _is_col_money(k) and monetary_total is None:
                    monetary_total = MetricValue(
                        name=k,
                        value=float(v),
                        unit="IDR",
                        source="CANONICAL_AGGREGATE"
                    )
        elif grain == "summary" and rows:
            # Case 4: Summary / Aggregate query with canonical aggregate columns
            if len(rows) > 1 and question:
                target_row = _seleksi_baris_target_normalizer(rows, columns, question)
            else:
                target_row = rows[0]
            row_dict = target_row if isinstance(target_row, dict) else dict(zip(columns, target_row)) if isinstance(target_row, (list, tuple)) and columns else {}

            best_qty_col = None
            best_qty_rank = -1
            best_mon_col = None
            best_mon_rank = -1

            for k, v in row_dict.items():
                if v is None:
                    continue
                k_str = str(k)
                q_rank = _rank_qty_col(k_str)
                if q_rank > best_qty_rank:
                    best_qty_rank = q_rank
                    best_qty_col = k_str
                m_rank = _rank_money_col(k_str)
                if m_rank > best_mon_rank:
                    best_mon_rank = m_rank
                    best_mon_col = k_str

            if best_qty_col is not None and best_qty_rank > 0:
                try:
                    qty_val = int(float(row_dict[best_qty_col]))
                    business_quantity = MetricValue(
                        name=best_qty_col,
                        value=qty_val,
                        unit=default_unit,
                        source="CANONICAL_AGGREGATE"
                    )
                except (ValueError, TypeError):
                    pass

            if best_mon_col is not None and best_mon_rank > 0:
                try:
                    mon_val = float(row_dict[best_mon_col])
                    monetary_total = MetricValue(
                        name=best_mon_col,
                        value=mon_val,
                        unit="IDR",
                        source="CANONICAL_AGGREGATE"
                    )
                except (ValueError, TypeError):
                    pass
        elif grain == "transaction":
            # Case 5: Pure preview query.
            # BUSINESS QUANTITY IS PREVIEW_QUERY AND NEVER CANONICAL AGGREGATE!
            business_quantity = MetricValue(
                name="preview_count",
                value=displayed_count,
                unit=default_unit,
                source="PREVIEW_QUERY"
            )

        if explicit_omz is not None and monetary_total is None:
            monetary_total = MetricValue(
                name="explicit_omzet",
                value=float(explicit_omz),
                unit="IDR",
                source="CANONICAL_AGGREGATE"
            )
        elif full_money is not None and full_money > 0 and monetary_total is None:
            monetary_total = MetricValue(
                name="total_money",
                value=float(full_money),
                unit="IDR",
                source="CANONICAL_AGGREGATE"
            )

        return CanonicalResultContract(
            domain=domain,
            grain=grain,
            business_quantity=business_quantity,
            monetary_total=monetary_total,
            displayed_count=displayed_count,
            total_count=int(full_count) if full_count is not None else None,
            count_semantics=count_semantics,
            is_truncated=is_truncated,
            columns=columns,
            raw_rows=rows,
            preview_limit=preview_limit,
            period=period,
            branch=branch,
            notes=item.get("notes", []) if isinstance(item, dict) else []
        )

    @classmethod
    def normalize_domain_results(
        cls,
        domain_results: List[Dict[str, Any]],
        question: str = "",
        default_branch: Optional[str] = None
    ) -> List[CanonicalResultContract]:
        """Batch-normalizes a list of domain results from fanout execution."""
        return [
            cls.normalize(d, question=question, default_branch=default_branch)
            for d in domain_results
        ]
