"""Bukti perbandingan antar putaran/tahun untuk ringkasan Vanna: total, selisih dan arah."""
from __future__ import annotations

import json
import re
from decimal import Decimal
from app.services.fanout_engine import _ekstrak_dua_periode, _format_rupiah_singkat, _is_column_qty, _is_column_money, _rank_money_column, _rank_qty_column


async def _bukti_putaran_sebelumnya(core_pool, conversation_id, user_id=None, branch_code=None):
    """Tab hasil putaran terakhir untuk VALIDASI server (bukan untuk prompt).

    SQL boleh sudah tersensor untuk non-admin; tahun pembanding diambil dari
    scope pertanyaan dan angkanya dari baris yang tersimpan.
    """
    # Pemilik wajib cocok di query: tanpa ini ID percakapan orang lain memuat baris hasilnya ke ringkasan.
    if not conversation_id or user_id is None or not branch_code:
        return None
    row = await core_pool.fetchrow(
        "SELECT m.content FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        "WHERE m.conversation_id = $1 AND c.user_id = $2 AND c.branch_code = $3 AND m.role = 'assistant' "
        "ORDER BY m.id DESC LIMIT 1", conversation_id, user_id, branch_code)
    if not row:
        return None
    try:
        data = json.loads(row["content"] or "{}")
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict) or data.get("source") == "memory":
        return None
    kandidat = data.get("tabs") or ([data] if data.get("rows") else [])
    evidence = []
    for tab in kandidat[:8]:
        if not isinstance(tab, dict) or tab.get("error"):
            continue
        columns = list(tab.get("columns") or [])
        rows = list(tab.get("rows") or [])
        if not columns or not rows:
            continue
        evidence.append({"sql": str(tab.get("sql") or ""), "columns": columns,
                         "rows": rows[:500], "row_count": tab.get("row_count", len(rows)),
                         "scope": str(tab.get("query_context") or data.get("query_context")
                                      or data.get("question") or "")})
    return {"tabs": evidence} if evidence else None


def _ringkasan_komparasi_tahunan(question: str, columns: list,
                                rows: list[list]) -> str | None:
    """Bandingkan total periode yang dihitung dari rincian hasil query."""
    periods = _ekstrak_dua_periode(question)
    if not periods or len(rows) < 2:
        return None
    # A follow-up may mention the new year before the inherited old year.
    # Describe change from the earlier year to the later year, independently
    # of textual order or the ORDER BY direction of the result rows.
    years = tuple(str(year) for year in sorted(periods, key=int))
    by_metric: dict[str, dict[str, int]] = {}
    for idx, column in enumerate(columns):
        match = re.fullmatch(r"(.+?)_(20\d{2})", str(column).lower().strip())
        if match and match.group(2) in years:
            by_metric.setdefault(match.group(1), {})[match.group(2)] = idx

    totals: dict[str, dict[str, float]] = {}
    for metric, indexes in by_metric.items():
        if not set(years).issubset(indexes):
            continue
        if not (_is_column_qty(metric) or _is_column_money(metric)):
            continue
        values_by_year = {}
        for year in years:
            values = []
            for row in rows:
                try:
                    values.append(float(row[indexes[year]]))
                except (IndexError, TypeError, ValueError):
                    continue
            if values:
                values_by_year[year] = sum(values)
        if len(values_by_year) == 2:
            totals[metric] = values_by_year

    if not totals:
        cols_lower = [str(column).lower().strip() for column in columns]
        year_idx = next((idx for idx, name in enumerate(cols_lower)
                         if name in {"tahun", "year", "thn"}), None)
        if year_idx is not None:
            for idx, metric in enumerate(cols_lower):
                if idx == year_idx or not (
                        _is_column_qty(metric) or _is_column_money(metric)):
                    continue
                values_by_year = {year: [] for year in years}
                for row in rows:
                    try:
                        year = str(int(float(row[year_idx])))
                        value = float(row[idx])
                    except (IndexError, TypeError, ValueError):
                        continue
                    if year in values_by_year:
                        values_by_year[year].append(value)
                if all(values_by_year[year] for year in years):
                    totals[metric] = {
                        year: sum(values_by_year[year]) for year in years
                    }

    if not totals:
        return None
    volumes = sorted((m for m in totals if _is_column_qty(m)),
                     key=_rank_qty_column, reverse=True)
    monies = sorted((m for m in totals if _is_column_money(m)),
                    key=_rank_money_column, reverse=True)
    topic = ("pembelian" if re.search(r"\bpembelian\b", question, re.I)
             else "penjualan" if re.search(r"penjualan|mobil|unit", question, re.I)
             else "servis" if re.search(r"servis|service|bengkel", question, re.I)
             else "analitik")
    statements = []
    metrics = ([volumes[0]] if volumes else []) + ([monies[0]] if monies else [])
    for metric in metrics:
        old, new = (totals[metric][year] for year in years)
        delta = new - old
        percent = abs(delta) / abs(old) * 100 if old else None
        direction = "naik" if delta > 0 else "turun" if delta < 0 else "tetap"
        if _is_column_money(metric):
            label = "nilai pembelian" if topic == "pembelian" else "omzet"
            pair = (f"{_format_rupiah_singkat(old)} pada {years[0]} vs "
                    f"{_format_rupiah_singkat(new)} pada {years[1]}")
        else:
            label = ("jumlah pembelian" if topic == "pembelian" else "kunjungan servis" if "kunjungan" in metric else
                     "unit terjual" if "unit" in metric else "volume")
            pair = (f"{int(old):,} pada {years[0]} vs {int(new):,} pada {years[1]}"
                    .replace(",", "."))
        change = f"{direction} {percent:.1f}%".replace(".", ",") if percent is not None else direction
        statements.append(f"{label}: {pair} ({change})")
    return f"Perbandingan {topic}: " + "; ".join(statements) + "."


def _satu_nilai(values):
    """Satu nilai unik dari daftar metrik (None bila kosong/beragam)."""
    from decimal import Decimal, InvalidOperation
    unik = {str(v) for v in values or []}
    if len(unik) != 1:
        return None
    try:
        return Decimal(next(iter(unik)))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _total_seluruh_baris(evidence, kind, row_count):
    """Total bukti untuk satu jenis metrik saat hasil bukan satu nilai.

    Hanya menerima SATU kelompok yang menutup seluruh baris yang dikembalikan
    (`group_count == row_count`, coverage `returned_groups`) — total bucket
    yang lengkap & disjoint, bukan penjumlahan bebas antar kelompok.
    """
    if not row_count:
        return None
    meta = evidence.get('column_metadata') or {}
    kandidat = []
    for group in (list(evidence.get('group_totals') or [])
                  + list(evidence.get('monthly_totals') or [])):
        if (group.get('coverage') or '') != 'returned_groups':
            continue
        if int(group.get('group_count') or 0) != int(row_count):
            continue
        for column, value in (group.get('totals') or {}).items():
            if (meta.get(column) or {}).get('kind') == kind:
                kandidat.append(value)
    return kandidat[0] if len(kandidat) == 1 else None


def _selisih_antar_putaran(evidence, previous_tabs, previous_result, row_count=None):
    """Selisih kuantitas & uang antara hasil sekarang dan hasil putaran sebelumnya.

    Kedua metrik dihitung terpisah: jawaban yang hanya memuat satu jenis metrik
    (mis. COUNT unit tanpa kolom uang) tetap boleh menyebut selisihnya. Angka
    selisih adalah turunan dari dua nilai yang sudah lolos validasi — bukan
    angka baru — sehingga aman dijadikan bukti untuk verifier narasi.
    """
    from app.services.summary_evidence import build_summary_evidence
    now = evidence.get('metric_values') or {}
    cur_qty = _satu_nilai(now.get('quantity')) or _total_seluruh_baris(
        evidence, 'quantity', row_count)
    cur_money = _satu_nilai(now.get('money')) or _total_seluruh_baris(
        evidence, 'money', row_count)
    prev_qty = prev_money = None
    for tab in previous_tabs or []:
        rows = list(tab.get('rows') or [])
        try:
            prior = build_summary_evidence(str(tab.get('sql') or ''),
                                           list(tab.get('columns') or []), rows,
                                           int(tab.get('row_count') or len(rows)))
        except Exception:
            continue
        metric = prior.get('metric_values') or {}
        if prev_qty is None:
            prev_qty = _satu_nilai(metric.get('quantity'))
        if prev_money is None:
            prev_money = _satu_nilai(metric.get('money'))
    # float: nilai ikut masuk diagnostics/allowed_numbers yang diserialisasi JSON.
    # Total bucket dikembalikan float, nilai sel tunggal bisa Decimal — samakan
    # ke float agar pengurangan tidak melempar TypeError (Decimal - float).
    def _f(v):
        try:
            return float(v) if v is not None else None
        except (TypeError, ValueError):
            return None
    cur_qty_f, prev_qty_f = _f(cur_qty), _f(prev_qty)
    cur_money_f, prev_money_f = _f(cur_money), _f(prev_money)
    delta_qty = (cur_qty_f - prev_qty_f
                 if cur_qty_f is not None and prev_qty_f is not None else None)
    delta_money = (cur_money_f - prev_money_f
                   if cur_money_f is not None and prev_money_f is not None else None)
    if delta_qty is None and delta_money is None:
        return None
    return (delta_qty, delta_money,
            [abs(d) for d in (delta_qty, delta_money) if d is not None])


def _arah_perbandingan_salah(text, delta_qty, delta_money):
    """Kata arah yang bertentangan dengan selisih kedua putaran (bila sepakat)."""
    deltas = [d for d in (delta_qty, delta_money) if d not in (None, 0)]
    if not deltas:
        return None
    turun = re.search(r'\b(?:penurunan|turun|menurun|lebih\s+rendah)\b', text or '', re.I)
    naik = re.search(r'\b(?:kenaikan|naik|meningkat|lebih\s+tinggi)\b', text or '', re.I)
    if bool(turun) == bool(naik):
        return None  # Tanpa arah, atau dua arah sekaligus: biarkan verifier frasa.
    if turun and all(delta > 0 for delta in deltas):
        return turun.group(0)
    if naik and all(delta < 0 for delta in deltas):
        return naik.group(0)
    return None
