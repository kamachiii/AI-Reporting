"""Layanan Pembuat Laporan Excel (.xlsx) Eksekutif Berformat + Native Chart.

Menghasilkan file spreadsheet profesional berbasis openpyxl yang dilengkapi:
1. Header metadata eksekutif (Judul, Pertanyaan, Cabang, Tanggal Cetak).
2. Tabel data dengan format akuntansi Indonesia (Rupiah Rp #,##0, pemisah ribuan).
3. Grafik Native Excel Asli (BarChart / LineChart) yang disematkan langsung di samping tabel,
   sesuai dengan pola spesifikasi '20260327 - Design Dashboard.xlsx'.
"""
import io
import re
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any, Optional

import openpyxl
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


TIME_SERIES_PATTERNS = [
    r'\btahun\b', r'\byear\b', r'\bbulan\b', r'\bmonth\b',
    r'\bkuartal\b', r'\bquarter\b', r'\bq[1-4]\b', r'\bsemester\b',
    r'\btgl\b', r'\btanggal\b', r'\bdate\b', r'\bperiode\b'
]

QUANTITY_PATTERNS = [
    r'qty', r'kuantiti', r'kuantitas', r'quantity',
    r'jumlah', r'count', r'cnt', r'unit',
    r'transaksi', r'pkb', r'frekuensi', r'freq',
    r'item', r'pcs', r'lembar', r'orang', r'pelanggan', r'antrean'
]

EXPLICIT_CURRENCY_PATTERNS = [
    r'jumlah_nominal', r'jumlah_uang', r'jumlah_biaya', r'jumlah_rupiah', r'jumlah_rp',
    r'total_nominal', r'total_biaya', r'total_rupiah', r'total_rp', r'total_nilai',
    r'nilai_transaksi'
]

CURRENCY_PATTERNS = [
    r'omzet', r'penjualan', r'harga', r'revenue', r'profit', r'nominal',
    r'pembelian', r'diskon', r'discount', r'nilai', r'bayar', r'total_uang',
    r'ar_', r'ap_', r'piutang', r'hutang', r'biaya', r'tarif', r'uang'
]


def _is_currency_column(col_name: str) -> bool:
    """Deteksi apakah kolom merepresentasikan nominal mata uang."""
    c_lower = col_name.lower()
    if any(re.search(pat, c_lower) for pat in EXPLICIT_CURRENCY_PATTERNS):
        return True
    if any(re.search(pat, c_lower) for pat in QUANTITY_PATTERNS):
        return False
    return any(re.search(pat, c_lower) for pat in CURRENCY_PATTERNS)


def _is_time_series_column(col_name: str) -> bool:
    """Deteksi apakah kolom merupakan dimensi deret waktu."""
    c_lower = col_name.lower()
    return any(re.search(pat, c_lower) for pat in TIME_SERIES_PATTERNS)


def _parse_numeric(val: Any) -> tuple[bool, Optional[float]]:
    """Konversi nilai mentah atau string berformat ke float."""
    if val is None:
        return False, None
    if isinstance(val, (int, float, Decimal)):
        return True, float(val)
    if isinstance(val, str):
        # Bersihkan format Rp dan titik/koma ribuan
        clean = val.replace('Rp', '').replace('rp', '').replace(' ', '')
        # Jika format Indonesia: 14.563.500 atau 14.563.500,00
        if re.match(r'^-?\d{1,3}(\.\d{3})+(,\d+)?$', clean):
            clean = clean.replace('.', '').replace(',', '.')
        elif re.match(r'^-?\d+(\.\d+)?$', clean):
            pass
        else:
            return False, None
        try:
            return True, float(clean)
        except ValueError:
            return False, None
    return False, None


def _parse_date_or_time(val: Any) -> tuple[bool, Any, Optional[str]]:
    """Deteksi dan konversi nilai tanggal / waktu untuk sel Excel dengan format akurat.

    Aturan:
    1. Tanggal saja (atau datetime jam 00:00:00): objek date, format 'DD/MM/YYYY'.
    2. Tanggal dan waktu (jam nyata bukan 00:00:00): objek datetime, format 'DD/MM/YYYY HH:MM' (atau HH:MM:SS jika ada detik).
    3. Waktu saja: objek time, format 'HH:MM' (atau 'HH:MM:SS' jika ada detik).
    """
    if val is None:
        return False, None, None

    if isinstance(val, (datetime, date, time)):
        if isinstance(val, datetime):
            if val.hour == 0 and val.minute == 0 and val.second == 0:
                return True, val.date(), 'DD/MM/YYYY'
            fmt = 'DD/MM/YYYY HH:MM:SS' if val.second > 0 else 'DD/MM/YYYY HH:MM'
            return True, val, fmt
        elif isinstance(val, date):
            return True, val, 'DD/MM/YYYY'
        elif isinstance(val, time):
            fmt = 'HH:MM:SS' if val.second > 0 else 'HH:MM'
            return True, val, fmt

    if not isinstance(val, str):
        return False, None, None

    s = val.strip()
    if not s:
        return False, None, None

    # 1. Waktu saja (HH:mm:ss atau HH:mm)
    m_time = re.match(r'^(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?$', s)
    if m_time:
        hh = int(m_time.group(1))
        mm = int(m_time.group(2))
        ss = int(m_time.group(3)) if m_time.group(3) is not None else 0
        if 0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59:
            fmt = 'HH:MM:SS' if ss > 0 else 'HH:MM'
            return True, time(hh, mm, ss), fmt

    # 2. Format ISO: YYYY-MM-DD atau YYYY/MM/DD
    m_iso = re.match(r'^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T\s](\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?(?:Z|[+-]\d{2}(?::?\d{2})?)?)?$', s)
    if m_iso:
        y, m, d = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        if 1900 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
            try:
                has_time = m_iso.group(4) is not None and (
                    int(m_iso.group(4)) != 0
                    or int(m_iso.group(5)) != 0
                    or (m_iso.group(6) is not None and int(m_iso.group(6)) != 0)
                )
                if has_time:
                    hh = int(m_iso.group(4))
                    mm = int(m_iso.group(5))
                    ss = int(m_iso.group(6)) if m_iso.group(6) is not None else 0
                    fmt = 'DD/MM/YYYY HH:MM:SS' if ss > 0 else 'DD/MM/YYYY HH:MM'
                    return True, datetime(y, m, d, hh, mm, ss), fmt
                return True, date(y, m, d), 'DD/MM/YYYY'
            except ValueError:
                pass

    # 3. Format DD/MM/YYYY atau DD-MM-YYYY
    m_dmy = re.match(r'^(\d{1,2})[-/](\d{1,2})[-/](\d{4})(?:[T\s](\d{1,2}):(\d{2})(?::(\d{2}))?)?$', s)
    if m_dmy:
        d, m, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        if 1900 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31:
            try:
                has_time = m_dmy.group(4) is not None and (
                    int(m_dmy.group(4)) != 0
                    or int(m_dmy.group(5)) != 0
                    or (m_dmy.group(6) is not None and int(m_dmy.group(6)) != 0)
                )
                if has_time:
                    hh = int(m_dmy.group(4))
                    mm = int(m_dmy.group(5))
                    ss = int(m_dmy.group(6)) if m_dmy.group(6) is not None else 0
                    fmt = 'DD/MM/YYYY HH:MM:SS' if ss > 0 else 'DD/MM/YYYY HH:MM'
                    return True, datetime(y, m, d, hh, mm, ss), fmt
                return True, date(y, m, d), 'DD/MM/YYYY'
            except ValueError:
                pass

    return False, None, None


def _sel_teks_aman(nilai: str, batas: int = 500) -> str:
    """Netralisasi formula injection Excel (aturan OWASP CSV-injection).

    Sel yang diawali `= + - @` dieksekusi Excel sebagai formula saat file
    dibuka (mis. `=CMD|...`, `=HYPERLINK(...)`) — awalan berbahaya di-escape
    dengan kutip tunggal + string dipotong agar sel raksasa tak memberatkan.
    Diterapkan ke SEMUA sel string (data, header, judul).
    """
    if not isinstance(nilai, str):
        nilai = str(nilai)
    if len(nilai) > batas:
        nilai = nilai[:batas]
    if nilai[:1] in ("=", "+", "-", "@"):
        return "'" + nilai
    return nilai


def _populate_worksheet(
    ws,
    title: str,
    question: str,
    branch_code: str,
    tab_name: Optional[str],
    rows: list[Any],
    columns: list[str]
) -> None:
    """Isi satu worksheet Excel dengan header eksekutif, tabel berformat akuntansi, dan chart native."""
    ws.views.sheetView[0].showGridLines = True

    # 1. Header Metadata Eksekutif
    ws['A1'] = title
    ws['A1'].font = Font(name="Segoe UI", size=14, bold=True, color="1E3A8A")

    ws['A2'] = _sel_teks_aman(f"Kueri: {question}")
    ws['A2'].font = Font(name="Segoe UI", size=10, italic=True, color="475569")

    kategori_text = f" · Kategori: {tab_name}" if tab_name else ""
    tgl_cetak = datetime.now().strftime("%d %B %Y, %H:%M WIB")
    ws['A3'] = _sel_teks_aman(f"Cabang: {branch_code}{kategori_text} · Dicetak: {tgl_cetak}")
    ws['A3'].font = Font(name="Segoe UI", size=9, color="64748B")

    # Batasi bila kolom kosong
    if not columns and rows:
        if isinstance(rows[0], dict):
            columns = list(rows[0].keys())
        elif isinstance(rows[0], (list, tuple)):
            columns = [f"Kolom_{i+1}" for i in range(len(rows[0]))]

    # Normalisasi rows: jika list of list/tuple, konversi ke list of dict
    normalized_rows = []
    for r in rows:
        if isinstance(r, dict):
            normalized_rows.append(r)
        elif isinstance(r, (list, tuple)):
            normalized_rows.append({col: (r[i] if i < len(r) else None) for i, col in enumerate(columns)})
        else:
            normalized_rows.append({})
    rows = normalized_rows

    start_row = 5
    if not columns:
        ws.cell(row=start_row, column=1, value="(Tidak ada data)")
        return

    # 2. Styling Palet
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    white_fill = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")

    thin_border = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    currency_fmt = '_("Rp "* #,##0_);_("Rp "* (#,##0);_("Rp "* "-"_);_(@_)'
    integer_fmt = '#,##0'

    # 3. Tulis Header Tabel
    for col_idx, col_name in enumerate(columns, 1):
        cell = ws.cell(row=start_row, column=col_idx, value=_sel_teks_aman(col_name.replace('_', ' ').title()))
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[start_row].height = 24

    # 4. Tulis Baris Data
    numeric_cols: dict[int, bool] = {}  # col_idx -> is_currency
    category_col_idx: Optional[int] = None

    # Tentukan kolom kategori (kolom non-numerik pertama atau time series)
    for c_idx, c_name in enumerate(columns, 1):
        is_curr = _is_currency_column(c_name)
        # Cek apakah dominan numerik
        num_count = sum(1 for r in rows if _parse_numeric(r.get(c_name))[0])
        if num_count >= max(1, len(rows) * 0.7):
            numeric_cols[c_idx] = is_curr
        elif category_col_idx is None:
            category_col_idx = c_idx

    if category_col_idx is None:
        category_col_idx = 1

    ws.sheet_format.defaultRowHeight = 20

    for r_offset, row_data in enumerate(rows):
        current_r = start_row + 1 + r_offset
        row_fill = zebra_fill if r_offset % 2 == 1 else white_fill

        for c_idx, col_name in enumerate(columns, 1):
            raw_val = row_data.get(col_name) if isinstance(row_data, dict) else None
            cell = ws.cell(row=current_r, column=c_idx)
            cell.font = Font(name="Segoe UI", size=9.5)
            cell.border = thin_border
            cell.fill = row_fill

            is_num, num_val = _parse_numeric(raw_val)
            is_dt, dt_val, dt_fmt = _parse_date_or_time(raw_val)

            if is_num and c_idx in numeric_cols:
                cell.value = num_val
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if numeric_cols[c_idx]:
                    cell.number_format = currency_fmt
                else:
                    cell.number_format = integer_fmt
            elif is_dt:
                cell.value = dt_val
                cell.number_format = dt_fmt
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.value = _sel_teks_aman(str(raw_val)) if raw_val is not None else "-"
                cell.alignment = Alignment(
                    horizontal="center" if c_idx == category_col_idx and len(str(raw_val)) <= 6 else "left",
                    vertical="center"
                )

    # Auto-adjust lebar kolom (sampling maksimal 100 baris pertama untuk performa skala 50.000 baris)
    sample_max_row = min(start_row + len(rows), start_row + 100)
    for col in ws.iter_cols(min_row=start_row, max_row=sample_max_row, min_col=1, max_col=len(columns)):
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 13)

    # 5. Native Excel Chart Generation (Bila data memenuhi syarat)
    if rows and numeric_cols and len(rows) <= 100:
        val_col_indices = [idx for idx in numeric_cols.keys() if idx != category_col_idx]
        if val_col_indices:
            cat_col_name = columns[category_col_idx - 1]
            is_time_series = _is_time_series_column(cat_col_name) or any(
                re.search(pat, question.lower()) for pat in TIME_SERIES_PATTERNS
            )

            # Buat chart sesuai karakteristik data
            if is_time_series and len(rows) >= 3:
                chart = LineChart()
                chart.style = 13
                chart.y_axis.title = "Nilai"
                chart.x_axis.title = cat_col_name.replace('_', ' ').title()
            else:
                chart = BarChart()
                chart.type = "col"
                chart.style = 10
                chart.y_axis.title = "Nilai"
                chart.x_axis.title = cat_col_name.replace('_', ' ').title()

            chart_title = f"Grafik {tab_name or 'Perbandingan'}"
            chart.title = chart_title
            chart.width = 16
            chart.height = 11

            # Referensi Kategori (X-Axis)
            cats_ref = Reference(
                ws,
                min_col=category_col_idx,
                min_row=start_row + 1,
                max_row=start_row + len(rows)
            )
            chart.set_categories(cats_ref)

            # Referensi Data (Hanya metrik numerik terpilih)
            for v_col in val_col_indices[:3]:  # Maksimal 3 metrik agar chart tidak sesak
                data_ref = Reference(
                    ws,
                    min_col=v_col,
                    min_row=start_row,
                    max_row=start_row + len(rows)
                )
                chart.add_data(data_ref, titles_from_data=True)

            if len(val_col_indices) == 1:
                chart.legend = None

            # Letakkan grafik di samping tabel data
            chart_col_letter = get_column_letter(len(columns) + 2)
            chart_anchor = f"{chart_col_letter}5"
            ws.add_chart(chart, chart_anchor)


def generate_excel_report(
    question: str,
    branch_code: str,
    tab_name: Optional[str] = None,
    rows: Optional[list[dict[str, Any]]] = None,
    columns: Optional[list[str]] = None,
    tabs: Optional[list[dict[str, Any]]] = None
) -> bytes:
    """Buat file spreadsheet Excel .xlsx dengan tabel berformat dan grafik native.

    Mendukung:
    - Mode single-sheet (pertanyaan operasional / tabel tunggal)
    - Mode multi-sheet (3S: Penjualan, Servis, Sparepart) saat parameter `tabs` diberikan.

    Args:
        question: Pertanyaan teks kueri pengguna
        branch_code: Kode cabang dealer
        tab_name: Nama tab/divisi (misal: 'Unit Kendaraan', 'Jasa Servis')
        rows: Daftar dictionary baris hasil kueri (mode single sheet)
        columns: Daftar nama kolom (mode single sheet)
        tabs: Daftar dictionary tab untuk multi-sheet workbook:
              [{tab_name, rows, columns}, ...]
    Returns:
        Bytes data berkas .xlsx
    """
    wb = openpyxl.Workbook()

    if tabs and len(tabs) > 0:
        seen_titles: set[str] = set()
        for idx, tab in enumerate(tabs):
            raw_title = tab.get("tab_name") or tab.get("title") or tab.get("label") or f"Sheet_{idx+1}"
            # Excel sheet title maksimal 31 karakter, dilarang: [ ] : * ? / \
            safe_title = re.sub(r'[\[\]:*?/\\]', '_', str(raw_title))[:28].strip() or f"Sheet_{idx+1}"
            unique_title = safe_title
            counter = 1
            while unique_title.lower() in seen_titles:
                counter += 1
                unique_title = f"{safe_title[:25]}_{counter}"
            seen_titles.add(unique_title.lower())

            if idx == 0:
                ws = wb.active
                ws.title = unique_title
            else:
                ws = wb.create_sheet(title=unique_title)

            t_rows = tab.get("rows", [])
            t_cols = tab.get("columns", [])
            _populate_worksheet(
                ws=ws,
                title="DMS AI PLATFORM — LAPORAN EKSEKUTIF",
                question=question,
                branch_code=branch_code,
                tab_name=str(raw_title),
                rows=t_rows,
                columns=t_cols
            )
    else:
        ws = wb.active
        ws.title = "Laporan Eksekutif"
        _populate_worksheet(
            ws=ws,
            title="DMS AI PLATFORM — LAPORAN EKSEKUTIF",
            question=question,
            branch_code=branch_code,
            tab_name=tab_name,
            rows=rows or [],
            columns=columns or []
        )

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
