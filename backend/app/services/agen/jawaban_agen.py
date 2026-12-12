"""Konfigurasi keamanan kecil untuk server demo Vanna."""

from ipaddress import ip_address
from decimal import Decimal, InvalidOperation
import math
import os
import re
import socket
import time
from pathlib import Path
from app.services.batas_hasil import MAX_LIMIT


def _format_angka_id(value) -> str | None:
    """Format angka SQL finite tanpa mengubah nilainya lewat pembulatan."""
    if isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    if not number.is_finite():
        return None
    normalized = format(number.normalize(), "f")
    whole, separator, fraction = normalized.partition(".")
    sign = ""
    if whole.startswith("-"):
        sign, whole = "-", whole[1:]
    groups = []
    while whole:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    result = sign + ".".join(groups)
    if separator and fraction:
        result += "," + fraction
    return result


def _kolom_uang(sql: str, kolom: str) -> bool:
    """Apakah kolom hasil bernilai uang, dari metadata sumber kolom pada SQL (bukan tebakan nama)."""
    try:
        from app.services.fanout_engine import _rank_money_column
        from app.services.result_semantics import money_rank, result_column_metadata
        return money_rank(kolom, result_column_metadata(sql, [kolom]), _rank_money_column) >= 0
    except Exception:
        return False


def jawaban_agregat_scalar(
    eksekusi: list[dict], rekam_verifier: list[dict], ada_hasil_tool: bool,
    *, natural: bool = False, pertanyaan: str = "", spesifikasi: dict | None = None,
) -> str | None:
    """Buat jawaban deterministik untuk SELECT agregat yang benar-benar skalar.

    Dipakai hanya setelah hasil RunSqlTool masuk kembali ke konteks agent.
    Query kompleks, multi-kolom, multi-baris, meta-query, atau belum diverifikasi
    tetap diteruskan ke LLM.
    """
    if not ada_hasil_tool or len(eksekusi) != 1 or len(rekam_verifier) != 1:
        return None
    catatan = rekam_verifier[0]
    hasil = eksekusi[0]
    if catatan.get("ok") is not True or catatan.get("meta"):
        return None
    if hasil.get("meta") or hasil.get("n_baris") != 1:
        return None
    kolom = hasil.get("kolom") or []
    raw = hasil.get("nilai_agregat_teks")
    if len(kolom) != 1 or raw is None:
        return None

    sql = hasil.get("sql") or ""
    try:
        import sqlglot
        from sqlglot import exp

        tree = sqlglot.parse_one(sql, read="postgres")
        if not isinstance(tree, exp.Select):
            return None
        if (
            len(tree.expressions) != 1
            or not any(tree.find_all(exp.AggFunc))
            or tree.args.get("group")
            or tree.args.get("having")
            or tree.args.get("joins")
            or tree.args.get("with_")
            or tree.args.get("qualify")
            or any(tree.find_all(exp.Subquery))
            or any(tree.find_all(exp.Window))
        ):
            return None
    except Exception:
        return None

    label = str(kolom[0])
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", label):
        label = "hasil"
    label = label.replace("_", " ").lower()
    number = _format_angka_id(raw)
    if number is None:
        return None
    if natural:
        from app.services.jawaban_natural import kalimat_skalar, label_kolom, periode_kalimat
        return kalimat_skalar(label_kolom(str(kolom[0])), number, _kolom_uang(sql, str(kolom[0])),
                              periode_kalimat(pertanyaan, spesifikasi))
    return f"Hasil agregat: {label} = {number}."


def jawaban_agregat_satu_baris(
    eksekusi: list[dict], rekam_verifier: list[dict], ada_hasil_tool: bool,
    *, natural: bool = False, pertanyaan: str = "", spesifikasi: dict | None = None,
) -> str | None:
    """Lewati finalisasi LLM untuk beberapa metrik agregat SQL tervalidasi.

    Hanya satu hasil eksekusi dan satu verdict yang lolos, tanpa GROUP BY,
    subquery, CTE, atau window. Nilai dikutip langsung dari baris SQL.
    """
    if not ada_hasil_tool or len(eksekusi) != 1 or len(rekam_verifier) != 1:
        return None
    hasil, verdict = eksekusi[0], rekam_verifier[0]
    if verdict.get("ok") is not True or verdict.get("meta") or hasil.get("meta"):
        return None
    columns = hasil.get("kolom") or []
    preview = hasil.get("cuplikan") or []
    if (hasil.get("n_baris") != 1 or not 2 <= len(columns) <= 8
            or len(set(columns)) != len(columns)
            or len(preview) != 1 or not isinstance(preview[0], dict)):
        return None
    try:
        import sqlglot
        from sqlglot import exp

        tree = sqlglot.parse_one(hasil.get("sql") or "", read="postgres")
        if (not isinstance(tree, exp.Select)
                or len(tree.expressions) != len(columns)
                or tree.args.get("group") or tree.args.get("having")
                or tree.args.get("with_") or tree.args.get("qualify")
                or any(tree.find_all(exp.Subquery))
                or any(tree.find_all(exp.Window))
                or any(not any(expr.find_all(exp.AggFunc))
                       for expr in tree.expressions)):
            return None
    except Exception:
        return None
    parts = []
    pasangan = []
    for column in columns:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", str(column)):
            return None
        number = _format_angka_id(preview[0].get(column))
        if number is None:
            return None
        parts.append(f"{column.replace('_', ' ').lower()} = {number}")
        pasangan.append((str(column), number, _kolom_uang(hasil.get("sql") or "", str(column))))
    if natural:
        from app.services.jawaban_natural import kalimat_satu_baris, label_kolom, periode_kalimat
        return kalimat_satu_baris([(label_kolom(nama), angka, uang) for nama, angka, uang in pasangan],
                                  periode_kalimat(pertanyaan, spesifikasi))
    return "Hasil agregat: " + "; ".join(parts) + "."


def jawaban_fanout_terverifikasi(
    eksekusi: list[dict], rekam_verifier: list[dict], ada_hasil_tool: bool,
) -> str | None:
    """Akhiri fanout setelah hasil data terverifikasi tanpa panggilan LLM narasi.

    Ringkasan dan tab akhir dibentuk oleh orchestrator dari baris SQL yang sama.
    Fungsi ini hanya memberi penanda netral ke Agent setelah SELECT non-meta
    terakhir benar-benar dieksekusi dan cocok dengan verdict verifier terakhir.
    """
    if not ada_hasil_tool or not eksekusi or not rekam_verifier:
        return None

    hasil = eksekusi[-1]
    sql = str(hasil.get("sql") or "").strip()
    if not sql or hasil.get("meta"):
        return None

    verdict = next((item for item in reversed(rekam_verifier)
                    if not item.get("meta")), None)
    if verdict is None or verdict.get("ok") is not True:
        return None
    sql_terverifikasi = str(verdict.get("sql_final_verifier") or "").strip()
    if not sql_terverifikasi or sql_terverifikasi != sql:
        return None

    try:
        jumlah_baris = int(hasil.get("n_baris") or 0)
    except (TypeError, ValueError):
        return None
    if jumlah_baris < 0:
        return None
    if jumlah_baris == 0:
        return "Query sudah lolos verifikasi, tetapi tidak menemukan baris data."
    return "Query sudah lolos verifikasi. Rincian hasil tersedia pada tabel."


def jawaban_rincian_bulanan(
    eksekusi: list[dict], rekam_verifier: list[dict], ada_hasil_tool: bool,
    pertanyaan: str, *, natural: bool = False, spesifikasi: dict | None = None,
) -> str | None:
    """Ringkas tren bulanan dari baris terverifikasi tanpa panggilan LLM akhir.

    Hanya menerima laporan dengan kontrak bulanan yang eksplisit/terdeteksi,
    satu query eksekusi, satu verdict lolos, dan satu nilai unik per bulan.
    Nilai yang disebut adalah nilai puncak yang benar-benar ada di hasil SQL.
    """
    if not ada_hasil_tool or len(eksekusi) != 1 or len(rekam_verifier) != 1:
        return None
    hasil, verdict = eksekusi[0], rekam_verifier[0]
    if verdict.get("ok") is not True or verdict.get("meta") or hasil.get("meta"):
        return None

    sql = hasil.get("sql") or ""
    sql_terverifikasi = verdict.get("sql_final_verifier") or verdict.get("sql")
    if not sql_terverifikasi or sql_terverifikasi.strip() != sql.strip():
        return None
    try:
        from app.services.result_shape_guard import (
            requested_annual_monthly_contract,
            validate_vanna_result_shape,
        )

        if (not requested_annual_monthly_contract(pertanyaan)
                or validate_vanna_result_shape(sql, pertanyaan) is not None):
            return None
    except Exception:
        return None

    columns = [str(column) for column in (hasil.get("kolom") or [])]
    rows = hasil.get("baris") or []
    if (hasil.get("n_baris") != len(rows) or not 2 <= len(rows) < MAX_LIMIT
            or not columns):
        return None

    lower_columns = [column.casefold().strip() for column in columns]
    month_idx = next((idx for idx, name in enumerate(lower_columns)
                      if name in {"bulan", "month", "bln", "periode_bulan", "period_month"}), None)
    if month_idx is None:
        return None

    month_names = (
        "Januari", "Februari", "Maret", "April", "Mei", "Juni",
        "Juli", "Agustus", "September", "Oktober", "November", "Desember",
    )

    def month_display(value) -> tuple[str, str] | None:
        raw = str(value or "").strip()
        match = re.fullmatch(r"(20\d{2})[-/](0?[1-9]|1[0-2])(?:[-/]\d{1,2})?", raw)
        if match:
            year, month = int(match.group(1)), int(match.group(2))
            return f"{month_names[month - 1]} {year}", f"{year}-{month:02d}"
        if re.fullmatch(r"(?:0?[1-9]|1[0-2])", raw):
            month = int(raw)
            return month_names[month - 1], f"{month:02d}"
        return None

    normalized_rows = []
    seen_months = set()
    for row in rows:
        if not isinstance(row, dict):
            return None
        month = month_display(row.get(columns[month_idx]))
        if month is None or month[1] in seen_months:
            return None
        seen_months.add(month[1])
        normalized_rows.append((month[0], row))

    try:
        from app.services.fanout_engine import (
            _is_column_money, _is_column_qty,
            _rank_money_column, _rank_qty_column,
        )
    except Exception:
        return None

    def numeric(value) -> Decimal | None:
        if isinstance(value, bool):
            return None
        try:
            number = Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            return None
        return number if number.is_finite() else None

    def usable_values(column: str) -> bool:
        return all(numeric(row.get(column)) is not None for _, row in normalized_rows)

    def is_split_status_metric(column: str) -> bool:
        name = column.casefold()
        explicitly_includes_cancelled = bool(re.search(
            r"(?:incl|includ(?:e|ed|ing)|termasuk|gabungan)[_\s-]*"
            r"(?:batal|cancel(?:led)?|retur)", name,
        ))
        return bool(re.search(r"batal|cancel|retur|valid", name)) and not explicitly_includes_cancelled

    qty_columns = sorted(
        (column for column in columns
         if _is_column_qty(column) and usable_values(column)
         and not is_split_status_metric(column)),
        key=_rank_qty_column, reverse=True,
    )
    from app.services.result_semantics import result_column_metadata, money_rank
    metadata=result_column_metadata(sql,columns)
    money_columns = sorted(
        (column for column in columns
         if money_rank(column,metadata,_rank_money_column)>=0 and usable_values(column)
         and not is_split_status_metric(column)),
        key=lambda col:money_rank(col,metadata,_rank_money_column), reverse=True,
    )

    def peak_text(column: str, label: str, money: bool = False) -> str | None:
        scored = [(display, numeric(row.get(column)))
                  for display, row in normalized_rows]
        scored = [(display, value) for display, value in scored if value is not None]
        if not scored:
            return None
        peak = max(value for _, value in scored)
        month_list = [display for display, value in scored if value == peak]
        month_text = " dan ".join(month_list[:3])
        if len(month_list) > 3:
            month_text += f" dan {len(month_list) - 3} bulan lain"
        value_text = _format_angka_id(peak)
        if value_text is None:
            return None
        if money:
            value_text = "Rp " + value_text
        if natural:
            from app.services.jawaban_natural import kalimat_puncak
            if money:
                # Kalimat memakai satuan yang sama dengan kartu dan ringkasan; angka utuh ada di tabel.
                from app.services.format_rupiah import rupiah_singkat
                value_text = rupiah_singkat(peak)
            return kalimat_puncak(label, value_text, month_text).rstrip(".")
        return f"{label} tertinggi: {value_text} pada {month_text}"

    if natural:
        from app.services.jawaban_natural import periode_kalimat
        periode = periode_kalimat(pertanyaan, spesifikasi)
        # Rincian per bulan cocok dengan periode tahun; "bulan Juni 2025" bukan rincian.
        periode = periode if periode and periode.startswith("tahun") else None
        parts = ["Rincian per bulan" + (f" {periode}" if periode else "")
                 + f" ({len(normalized_rows)} bulan)."]
    else:
        parts = [f"Rincian tersedia untuk {len(normalized_rows)} bulan."]
    if money_columns:
        chosen = money_columns[0]
        label = ("nilai pembelian" if re.search(r"pembelian|pengadaan",pertanyaan,re.I)
                 else "omzet" if re.search(r"omzet|omset|penjualan|revenue", chosen, re.I)
                 else "nilai pendapatan")
        if re.search(
            r"(?:incl|includ(?:e|ed|ing)|termasuk|gabungan)[_\s-]*batal",
            chosen, re.I,
        ):
            label += " termasuk transaksi batal"
        text = peak_text(chosen, label, money=True)
        if text:
            parts.append(text + ".")
    if qty_columns:
        chosen = qty_columns[0]
        if re.search(r"unit", chosen, re.I):
            label = "unit terjual"
        elif re.search(r"servis|service|wo|pkb|kunjungan", chosen, re.I):
            label = "kunjungan servis"
        elif re.search(r"transaksi|count|jumlah|jml", chosen, re.I):
            label = "transaksi"
        else:
            label = "volume"
        text = peak_text(chosen, label)
        if text:
            parts.append(text + ".")
    return " ".join(parts)


def pilih_ringkasan_final(
    status: str, ditolak: list[dict], ringkasan_model: str, jawaban_agregat: str | None
) -> str:
    """Jangan tampilkan artefak tool/model bila scalar aggregate tervalidasi tersedia."""
    if status == "OK" and not ditolak and jawaban_agregat:
        return jawaban_agregat
    return ringkasan_model


def adalah_teks_hasil_tool(teks: str) -> bool:
    """Kenali output RunSqlTool yang berisi pratinjau CSV/path file internal."""
    return bool(re.search(r"Results saved to file:\s*query_results_[\w.-]+", teks or "", re.I))


def temperatur_demo() -> float:
    """Baca suhu model POC; rentang OpenAI-compatible yang aman dan eksplisit."""
    try:
        value = float(os.getenv("POC_TEMPERATURE", "0.0"))
    except ValueError as exc:
        raise ValueError("POC_TEMPERATURE harus berupa angka antara 0 dan 2") from exc
    if not math.isfinite(value) or not 0.0 <= value <= 2.0:
        raise ValueError("POC_TEMPERATURE harus berupa angka antara 0 dan 2")
    return value


def kode_error_provider_transien(exc: Exception) -> int | None:
    """Ambil status transient provider tanpa mengklasifikasikan error SQL."""
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and (
        status in {408, 409, 425, 429} or 500 <= status <= 599
    ):
        return status
    return None


def kode_error_provider_akses(exc: Exception) -> int | None:
    """Status kredensial/izin API yang ditolak, berbeda dari SQL/verifier."""
    status = getattr(exc, "status_code", None)
    return status if status in {401, 403} else None


def finalisasi_status_dan_jawaban(
    status: str, teks: list[str], ditolak: list[dict], eksekusi: list[dict], batas: int,
    *, final_query_verified: bool = False, final_result_summary: str | None = None,
) -> tuple[str, bool, str]:
    """Klasifikasikan hasil berdasarkan query final yang benar-benar tervalidasi."""
    gabung = "\n".join(teks)
    batas_tercapai = (
        any("iteration limit" in t.lower() or "tool limit reached" in t.lower() for t in teks)
        or len(eksekusi) + len(ditolak) >= batas
    )
    if status.startswith(("TIMEOUT","ERROR","PROVIDER_UNAVAILABLE","PROVIDER_ACCESS_DENIED")):
        return status, batas_tercapai, gabung
    if final_query_verified:
        if status=='OK' and final_result_summary:
            return 'OK',batas_tercapai,final_result_summary
        if ditolak or batas_tercapai:
            return "OK", batas_tercapai, (
                "Query final lolos verifier dan berhasil dijalankan. "
                "Lihat tabel untuk rincian hasil."
            )
        return status, batas_tercapai, gabung
    if ditolak or batas_tercapai:
        if eksekusi:
            sebab = "Sebagian query ditolak verifier" if ditolak else "Batas iterasi/tool tercapai"
            return "PARTIAL", batas_tercapai, (
                f"Hasil parsial: {sebab}. Ringkasan model tidak ditampilkan; "
                "lihat hanya SQL yang lolos verifier dan hasil eksekusi terakhir."
            )
        return "DITOLAK", batas_tercapai, (
            "Permintaan tidak menghasilkan query yang lolos verifier. Tidak ada hasil data."
        )
    return status, batas_tercapai, gabung


def validasi_host_loopback(host: str) -> str:
    """Batasi demo HTTP ke loopback karena server belum menyediakan TLS."""
    nilai = (host or "").strip().lower()
    if nilai == "localhost":
        return nilai
    try:
        if ip_address(nilai).is_loopback:
            return nilai
    except ValueError:
        pass
    raise ValueError(
        "Vanna demo hanya boleh bind ke localhost/loopback. "
        "Untuk akses jaringan, sediakan terminasi TLS terpisah terlebih dahulu."
    )


def csv_aman(nilai):
    """Prefix string formula CSV, termasuk yang diawali whitespace/control."""
    if not isinstance(nilai, str):
        return nilai
    awal = nilai.lstrip().lstrip("\ufeff").lstrip()
    if awal[:1] in {"=", "+", "-", "@"}:
        return "'" + nilai
    return nilai


def validasi_target_db(database: str, host: str, port: int, target: str = "clone") -> None:
    """Fail closed: izinkan clone, atau backup TST_01 lokal dengan opt-in eksplisit."""
    target_yang_diizinkan = {
        "clone": ("poc_vanna_tenant", 5432),
        "master_tst01_readonly": ("backup_demo_otobitzcloud", 5432),
    }
    if target not in target_yang_diizinkan:
        raise ValueError("Target POC tidak dikenal.")
    database_wajib, port_wajib = target_yang_diizinkan[target]
    if database != database_wajib:
        raise ValueError(f"Target {target} hanya boleh memakai database {database_wajib}.")
    nilai_host = (host or "").strip().lower()
    if nilai_host not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Database POC hanya boleh memakai host loopback lokal.")
    if type(port) is not int or port != port_wajib:
        raise ValueError(f"Database POC hanya boleh memakai port lokal {port_wajib}.")
    try:
        alamat = {
            ip_address(info[4][0])
            for info in socket.getaddrinfo(nilai_host, port, type=socket.SOCK_STREAM)
        }
    except (OSError, ValueError) as exc:
        raise ValueError("Host DB POC tidak dapat divalidasi sebagai loopback.") from exc
    if not alamat or not all(ip.is_loopback for ip in alamat):
        raise ValueError("Resolusi host database POC mengarah ke alamat non-loopback.")


def validasi_target_clone_db(database: str, host: str, port: int) -> None:
    """Kompatibilitas API lama: mode default hanya menerima clone lokal."""
    validasi_target_db(database, host, port, "clone")


def bersihkan_hasil_query_vanna(
    direktori, umur_minimum_detik: int = 0, sekarang: float | None = None
) -> int:
    """Hapus hanya CSV hasil RunSqlTool, langsung atau setelah batas umur."""
    path = Path(direktori)
    if not path.is_dir():
        return 0
    cutoff = (time.time() if sekarang is None else sekarang) - max(0, umur_minimum_detik)
    terhapus = 0
    for file_hasil in path.glob("query_results_*.csv"):
        try:
            if file_hasil.is_file() and file_hasil.stat().st_mtime <= cutoff:
                file_hasil.unlink()
                terhapus += 1
        except OSError:
            continue
    try:
        path.rmdir()
    except OSError:
        pass
    return terhapus


def bersihkan_hasil_query_kedaluwarsa(
    root, umur_minimum_detik: int = 86400, sekarang: float | None = None
) -> int:
    """Bersihkan CSV lama hanya dalam direktori user Vanna berbentuk hash 16 hex."""
    path = Path(root)
    if not path.is_dir():
        return 0
    terhapus = 0
    for direktori in path.iterdir():
        if direktori.is_dir() and re.fullmatch(r"[0-9a-f]{16}", direktori.name):
            terhapus += bersihkan_hasil_query_vanna(
                direktori, umur_minimum_detik, sekarang
            )
    return terhapus
