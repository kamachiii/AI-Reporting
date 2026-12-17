"""Layanan Pembuat Laporan Excel (.xlsx) Eksekutif Berformat + Native Chart.

Menghasilkan file spreadsheet profesional berbasis openpyxl yang dilengkapi:
1. Header metadata eksekutif (Judul, Pertanyaan, Cabang, Tanggal Cetak).
2. Tabel data dengan format akuntansi Indonesia dan pecahan sumber yang utuh.
3. Grafik Native Excel Asli (BarChart / LineChart) yang disematkan langsung di samping tabel,
   sesuai dengan pola spesifikasi '20260327 - Design Dashboard.xlsx'.
"""
import io
import re
import math
import textwrap
from datetime import date, datetime, time, timezone, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

import openpyxl
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.data_source import AxDataSource, StrRef
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


TIME_SERIES_PATTERNS = [
    r'\btahun\b', r'\byear\b', r'\bbulan\b', r'\bmonth\b',
    r'\bkuartal\b', r'\bquarter\b', r'\bq[1-4]\b', r'\bsemester\b',
    r'\btgl\b', r'\btanggal\b', r'\bdate\b', r'\bperiode\b'
]

MONTH_NAMES = ('Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
               'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember')
MONTH_COLUMNS = {'bulan', 'month', 'bln', 'periode_bulan', 'month_period',
                 'bulan_tahun', 'tahun_bulan', 'year_month', 'bulan_servis',
                 'bulan_penjualan', 'nama_bulan', 'month_name'}
YEAR_COLUMNS = {'tahun', 'year', 'thn'}


def _month_label(value: Any, column: str, year: Any = None) -> Optional[str]:
    """Render calendar dimensions only, without changing metric/date columns."""
    if column.strip().lower() not in MONTH_COLUMNS or value is None or isinstance(value, bool):
        return None
    month = label_year = None
    if isinstance(value, (date, datetime)):
        month, label_year = value.month, str(value.year)
    else:
        text = str(value).strip()
        if re.fullmatch(r'\d{1,2}', text):
            month = int(text)
        elif re.fullmatch(r'\d{1,2}\.0+', text):
            # asyncpg may return EXTRACT(month) as Decimal.
            month = int(Decimal(text))
        else:
            iso = re.fullmatch(r'(\d{4})-(\d{2})(?:-(\d{2})(?:[T ].*)?)?', text)
            if iso:
                label_year, month = iso.group(1), int(iso.group(2))
                try:
                    date(int(label_year), month, int(iso.group(3) or 1))
                except ValueError:
                    return None
            else:
                english = ('january', 'february', 'march', 'april', 'may', 'june',
                           'july', 'august', 'september', 'october', 'november', 'december')
                named = re.fullmatch(r'([A-Za-z]+)\.?\s*(\d{4})?', text)
                if named:
                    for index, name in enumerate(MONTH_NAMES):
                        if named.group(1).lower() in {name.lower(), name[:3].lower(), english[index], english[index][:3]}:
                            month, label_year = index + 1, named.group(2)
                            break
    if month is None or not 1 <= month <= 12:
        return None
    if label_year is None and re.fullmatch(r'\d{4}(?:\.0+)?', str(year)):
        label_year = str(int(Decimal(str(year))))
    return MONTH_NAMES[month - 1] + (f' {label_year}' if label_year else '')


def _column_label(column: str) -> str:
    key = column.strip().lower()
    if key in MONTH_COLUMNS:
        return 'Bulan'
    if key in YEAR_COLUMNS:
        return 'Tahun'
    return column.replace('_', ' ').title()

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
    """Only Excel-safe numeric values; canonical API decimal text takes priority."""
    if val is None or isinstance(val,bool):
        return False, None
    if isinstance(val, (int, float, Decimal)):
        clean=str(val)
    elif isinstance(val, str):
        # Bersihkan format Rp dan titik/koma ribuan
        explicit_currency=bool(re.match(r'^\s*-?\s*rp',val,re.I))
        clean = re.sub(r'^\s*(-?)\s*rp\s*',r'\1',val,flags=re.I).replace(' ', '')
        # A single dot in canonical database text is decimal, not thousands.
        # Locale input is explicit via Rp, comma, or multiple grouping dots.
        if (re.fullmatch(r'-?\d{1,3}(?:\.\d{3})+(?:,\d+)?',clean)
                and (explicit_currency or ',' in clean or clean.count('.')>1)):
            clean = clean.replace('.', '').replace(',', '.')
        elif re.fullmatch(r'-?\d+,\d+',clean):
            clean=clean.replace(',','.')
        elif re.fullmatch(r'-?\d+(?:\.\d+)?',clean):
            if re.fullmatch(r'-?0\d+',clean):return False,None
            pass
        else:
            return False, None
    else:return False,None
    try:
        number=Decimal(clean)
        if not number.is_finite():return False,None
        digits=''.join(str(d) for d in number.as_tuple().digits).rstrip('0')
        if len(digits)>15:return False,None
        converted=float(number)
        if not math.isfinite(converted) or Decimal(str(converted))!=number:return False,None
        return True,converted
    except (ValueError,TypeError,InvalidOperation,OverflowError):
        return False,None


def _numeric_cell_format(value: float, currency: bool) -> str:
    places=max(0,-Decimal(str(value)).normalize().as_tuple().exponent)
    # Very small representable values need scientific notation instead of a
    # long fixed format that Excel would round visibly to zero.
    pattern=('0.##############E+00' if places>20 else
             '#,##0'+('.'+'#'*places if places else ''))
    if not currency:return pattern
    return '_("Rp "* #,##0_);_("Rp "* (#,##0);_("Rp "* "-"_);_(@_)'.replace('#,##0',pattern)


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


def _fit_report_headers(ws, column_count):
    """Wrap metadata in its own area; data still starts at row 5 unchanged."""
    end = max(4, column_count)
    width = sum(ws.column_dimensions[get_column_letter(i)].width for i in range(1, end + 1))
    # Narrow reports still need room for a complete question and provenance.
    # Only header cells are merged; extra columns are not result dimensions.
    while width < 96 and end < 8:
        end += 1
        width += ws.column_dimensions[get_column_letter(end)].width
    for row, line_height, chars_per_width in ((1, 20, 0.85), (2, 13.5, 1.18),
                                               (3, 12.5, 1.28), (4, 12.5, 1.28)):
        cell = ws.cell(row, 1)
        if cell.value is None:
            continue
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=end)
        cell.alignment = Alignment(wrap_text=True, vertical='top')
        # Column-width units use the default font's digit width. Smaller
        # 9/10 pt metadata fonts fit more characters than those units suggest.
        # Calibrated against rendered long/short headers, with a small margin.
        chars = max(20, int(width * chars_per_width))
        lines = sum(max(1, len(textwrap.wrap(line, chars, replace_whitespace=False)))
                    for line in str(cell.value).splitlines())
        # Excel's maximum row height is 409.5 pt. The full text remains in the
        # cell for historical metadata longer than today's 2000-character input.
        ws.row_dimensions[row].height = min(409.5, max(line_height + 6, lines * line_height + 6))


def _populate_worksheet(
    ws,
    title: str,
    question: str,
    branch_code: str,
    tab_name: Optional[str],
    rows: list[Any],
    columns: list[str],
    column_metadata: Optional[dict] = None,
    report_notice: Optional[str] = None,
    result_origin: Optional[str] = None,
    report_context: Optional[str] = None,
    report_scope: Optional[str] = None,
) -> None:
    """Isi satu worksheet Excel dengan header eksekutif, tabel berformat akuntansi, dan chart native."""
    ws.views.sheetView[0].showGridLines = True

    # 1. Header Metadata Eksekutif
    ws['A1'] = title
    ws['A1'].font = Font(name="Segoe UI", size=14, bold=True, color="1E3A8A")

    context_text=(f'\nKonteks laporan: {report_context}' if isinstance(report_context,str)
                  and report_context.strip() and report_context.strip()!=question.strip() else '')
    scope_text=f'\nCakupan form tersimpan: {report_scope}' if report_scope else ''
    ws['A2'] = _sel_teks_aman(f"Kueri: {question}{context_text}{scope_text}", batas=32767)
    ws['A2'].font = Font(name="Segoe UI", size=10, italic=True, color="475569")

    kategori_text = f" · Kategori: {tab_name}" if tab_name else ""
    tgl_cetak = datetime.now(timezone(timedelta(hours=7))).strftime("%d %B %Y, %H:%M WIB")
    origin_text = f' · {result_origin}' if result_origin else ''
    ws['A3'] = _sel_teks_aman(f"Cabang: {branch_code}{kategori_text}{origin_text} · Dicetak: {tgl_cetak}", batas=32767)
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
    if report_notice:
        ws['A4']=_sel_teks_aman(report_notice, batas=32767)
        ws['A4'].font=Font(name='Segoe UI',size=9,color='92400E')
        ws['A4'].alignment=Alignment(wrap_text=True,vertical='center')
        ws.row_dimensions[4].height=42
    if not columns:
        ws.cell(row=start_row, column=1, value="(Tidak ada data)")
        _fit_report_headers(ws, 0)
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

    # 3. Tulis Header Tabel
    for col_idx, col_name in enumerate(columns, 1):
        label=(column_metadata or {}).get(col_name,{}).get('label') or _column_label(col_name)
        cell = ws.cell(row=start_row, column=col_idx, value=_sel_teks_aman(label))
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[start_row].height = 24

    # 4. Tulis Baris Data
    numeric_cols: dict[int, bool] = {}  # col_idx -> is_currency
    precision_text_metric=False
    category_col_idx: Optional[int] = None
    def calendar_unit(name):
        unit=(column_metadata or {}).get(name,{}).get('period_unit')
        if unit:return unit
        if name.strip().casefold() in YEAR_COLUMNS:return 'year'
        if name.strip().casefold() in MONTH_COLUMNS:return 'month'
        return None

    # Tentukan kolom kategori (kolom non-numerik pertama atau time series)
    for c_idx, c_name in enumerate(columns, 1):
        if calendar_unit(c_name)=='month':
            category_col_idx = c_idx
            continue
        if calendar_unit(c_name)=='year':
            continue
        kind=(column_metadata or {}).get(c_name,{}).get('kind')
        if kind=='dimension' or calendar_unit(c_name):
            if category_col_idx is None:category_col_idx=c_idx
            continue
        is_curr = kind=='money' if kind else _is_currency_column(c_name)
        # Cek apakah dominan numerik
        parsed_values=[_parse_numeric(r.get(c_name)) for r in rows]
        num_count=sum(item[0] for item in parsed_values)
        observed_count=sum(r.get(c_name) is not None for r in rows)
        metric=kind in {'money','quantity'} or is_curr or any(re.search(p,c_name,re.I) for p in QUANTITY_PATTERNS)
        if metric and any(r.get(c_name) is not None and not isinstance(r.get(c_name),bool) and not parsed[0]
                          for r,parsed in zip(rows,parsed_values,strict=True)):
            precision_text_metric=True
        # NULL is missing evidence, not a non-numeric competing value. A sparse
        # metric must keep its real zeros/numbers as numeric Excel cells.
        if num_count >= max(1, observed_count * 0.7):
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
            year = next((row_data.get(col) for col in columns if calendar_unit(col)=='year'), None)
            period = _month_label(raw_val, 'month' if calendar_unit(col_name)=='month' else col_name, year)

            if period is not None:
                cell.value = period
                cell.alignment = Alignment(horizontal='left', vertical='center')
            elif calendar_unit(col_name)=='year' and is_num:
                cell.value = num_val
                cell.number_format = '0'
                cell.alignment = Alignment(horizontal='left', vertical='center')
            elif is_num and c_idx in numeric_cols:
                cell.value = num_val
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = _numeric_cell_format(num_val,numeric_cols[c_idx])
            elif isinstance(raw_val,bool):
                cell.value=raw_val
                cell.alignment=Alignment(horizontal='center',vertical='center')
            elif is_dt:
                cell.value = dt_val
                cell.number_format = dt_fmt
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.value = _sel_teks_aman(str(raw_val)) if raw_val is not None else None
                if raw_val is None:
                    cell.comment = Comment('Nilai NULL dari hasil sumber; bukan transaksi bernilai nol.', 'DMS AI Platform')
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

    _fit_report_headers(ws, len(columns))

    # 5. Native Excel Chart Generation (Bila data memenuhi syarat)
    if report_notice:return
    if precision_text_metric:
        ws.cell(row=start_row+len(rows)+3,column=1,value='Grafik otomatis tidak dibuat karena ada nilai metrik yang disimpan sebagai teks untuk menjaga presisi atau bentuk data. Seluruh nilai tetap tersedia pada tabel.')
        return
    calendar_columns={c for c in columns if c.strip().casefold() in YEAR_COLUMNS | MONTH_COLUMNS
                      or (column_metadata or {}).get(c,{}).get('period_unit')}
    categorical=[i for i,c in enumerate(columns) if i+1 not in numeric_cols and c not in calendar_columns]
    if categorical and calendar_columns or len(categorical)>1:
        # Keep every exported row, but do not connect distinct entities with a
        # single repeated year/month axis. The UI supplies grouped series.
        ws.cell(row=start_row+len(rows)+3,column=1,value='Grafik otomatis tidak dibuat untuk beberapa dimensi per periode. Seluruh kelompok dan angka tetap tersedia pada tabel.')
        return
    units={is_currency for index,is_currency in numeric_cols.items() if index!=category_col_idx}
    if rows and numeric_cols and len(rows) <= 100:
        metric_groups=[[idx for idx,is_currency in numeric_cols.items()
                        if idx!=category_col_idx and is_currency==unit] for unit in sorted(units)]
        for chart_number,val_col_indices in enumerate(metric_groups):
            cat_col_name = columns[category_col_idx - 1]
            is_time_series = bool(calendar_unit(cat_col_name)) or _is_time_series_column(cat_col_name) or any(
                re.search(pat, question.lower()) for pat in TIME_SERIES_PATTERNS
            )

            # Buat chart sesuai karakteristik data
            if is_time_series and len(rows) >= 3:
                chart = LineChart()
                chart.style = 13
                chart.y_axis.title = "Rupiah" if numeric_cols[val_col_indices[0]] else "Jumlah"
                chart.x_axis.title = _column_label(cat_col_name)
            else:
                chart = BarChart()
                chart.type = "col"
                chart.style = 10
                chart.y_axis.title = "Rupiah" if numeric_cols[val_col_indices[0]] else "Jumlah"
                chart.x_axis.title = _column_label(cat_col_name)

            chart_title = f"Grafik {tab_name or 'Perbandingan'}"
            if len(metric_groups)>1:
                chart_title += ' — Rupiah' if numeric_cols[val_col_indices[0]] else ' — Jumlah'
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
            # Referensi Data (Hanya metrik numerik terpilih)
            for v_col in val_col_indices:
                data_ref = Reference(
                    ws,
                    min_col=v_col,
                    min_row=start_row,
                    max_row=start_row + len(rows)
                )
                chart.add_data(data_ref, titles_from_data=True)

            # Categories attach to existing series. Setting them before add_data
            # leaves every series without its month labels in the exported file.
            chart.set_categories(cats_ref)
            if calendar_unit(cat_col_name)=='month':
                for series in chart.series:
                    series.cat = AxDataSource(strRef=StrRef(f=str(cats_ref)))

            if len(val_col_indices) == 1:
                chart.legend = None

            # Letakkan grafik di samping tabel data
            chart_col_letter = get_column_letter(len(columns) + 2)
            chart_anchor = f"{chart_col_letter}{5+chart_number*23}"
            ws.add_chart(chart, chart_anchor)


def generate_excel_report(
    question: str,
    branch_code: str,
    tab_name: Optional[str] = None,
    rows: Optional[list[dict[str, Any]]] = None,
    columns: Optional[list[str]] = None,
    tabs: Optional[list[dict[str, Any]]] = None,
    column_metadata: Optional[dict] = None,
    report_notice: Optional[str] = None,
    result_origin: Optional[str] = None,
    report_context: Optional[str] = None,
    report_scope: Optional[str] = None,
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
                columns=t_cols,
                column_metadata=tab.get('column_metadata'),
                report_notice=tab.get('report_notice') or report_notice,
                result_origin=result_origin,
                report_context=tab.get('report_context') or report_context,
                report_scope=tab['report_scope'] if 'report_scope' in tab else report_scope,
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
            columns=columns or [],
            column_metadata=column_metadata,
            report_notice=report_notice,
            result_origin=result_origin,
            report_context=report_context,
            report_scope=report_scope,
        )

    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
