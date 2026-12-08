"""Usulan definisi per domain dari profil data (Fase 2.2).

Untuk empat domain inti (penjualan unit, pembelian, servis, stok) modul ini mengusulkan dataset: tabel, kolom tanggal,
kolom nominal, dan filter tidak sah, masing-masing dengan alternatifnya. Usulan disusun dari:

- struktur snapshot skema (kolom tanggal/nominal/flag, lihat `profil_data.kandidat_tabel`);
- petunjuk nama yang umum di DMS (jual, beli, faktur, wo, stok, konteks unit/servis), dicocokkan per token nama
  tabel, bukan daftar nama tabel tenant mana pun;
- profil tersimpan bila ada (jumlah baris, kolom tanggal yang terisi, nominal yang tidak nol, NULL pada flag).

Usulan hanya bahan konfirmasi admin (2.3); tidak ada yang tersimpan sebagai definisi dari sini. Angka dampak dan baris
contoh dihitung dengan SQL yang disusun sebagai AST dan dijalankan lewat `verify_and_execute`.
"""
from __future__ import annotations

import math
import re
from typing import Any

from sqlglot import exp

from app.services import katalog_definisi as kd
from app.services import profil_data as pd
from app.services.kamus_nama import kamus_nama

DOMAIN = {
    "penjualan_unit": {
        "label": "Penjualan unit", "grain": "satu unit terjual",
        "inti": {"penjualan": 10, "jual": 9, "sales": 8, "sale": 8},
        "konteks": ("unit", "unt"), "wajib_nominal": True, "tanggal_pilihan": (),
    },
    "pembelian": {
        "label": "Pembelian unit", "grain": "satu transaksi pembelian",
        "inti": {"pembelian": 10, "beli": 9, "purchase": 9},
        "konteks": ("unit", "unt"), "wajib_nominal": True, "tanggal_pilihan": ("invoice", "faktur"),
    },
    "servis": {
        "label": "Servis (faktur dan work order)", "grain": "satu faktur servis",
        "inti": {"faktur": 10, "invoice": 10, "wo": 9, "workorder": 9, "servis": 6, "service": 6},
        "konteks": ("srv", "servis", "service", "bengkel"), "wajib_nominal": False, "tanggal_pilihan": (),
    },
    "stok": {
        "label": "Stok", "grain": "satu mutasi stok",
        "inti": {"stok": 10, "stock": 10, "persediaan": 10, "inventory": 9, "inventori": 9},
        "konteks": (), "wajib_nominal": False, "tanggal_pilihan": (),
    },
}

# Token nama tabel yang menandai salinan, tampilan, atau rincian, bukan tabel transaksi kepala.
_TOKEN_TURUN = {"vw", "view", "cari", "find", "get", "legacy", "history", "hist", "log", "tmp", "temp", "backup",
                "bak", "detail", "dtl", "summary", "rekap", "laporan", "report", "query", "cetak", "target", "api",
                "dashboard", "koreksi", "revisi", "incentive", "lockdata", "old", "arsip", "archive"}
_FLAG_TIDAK_SAH = {"batal", "retur", "void", "cancel", "cancelled", "canceled", "dibatalkan", "isbatal", "is_batal",
                   "isvoid", "is_void", "deleted", "isdeleted", "is_deleted", "hapus", "isretur", "is_retur"}
_TANGGAL_BUKAN = ("batal", "retur", "tempo", "jttempo", "ppn", "posting", "simpan", "update", "create", "input",
                  "edit", "modif", "entry", "insert", "followup", "reminder", "transfer", "close", "berakhir",
                  "estimasi", "approv", "cetak", "print", "sync", "login", "hapus", "delete", "pengambilan",
                  "pelayanan", "lunas", "kirim")
_TANGGAL_UTAMA = ("tanggal", "tgl", "date", "tgltransaksi", "transaction_date", "trxdate")
_NOMINAL_NAIK = (("grandtotal", 100), ("grand_total", 100), ("akhir", 90), ("netto", 80), ("nett", 80),
                 ("total", 70), ("unit", 60), ("nilai", 50), ("amount", 50), ("harga", 40))
_NOMINAL_TURUN = ("koreksi", "ppn", "pph", "dpp", "diskon", "discount", "disc", "persen", "point", "materai",
                  "estimasi", "pricelist", "margin", "bunga", "cetakan", "odmeter", "history", "interval")
MAKS_ALTERNATIF = 4
MAKS_CONTOH = 5


def token_nama(nama: str) -> list[str]:
    return [t for t in re.split(r"[^0-9a-z]+", str(nama).lower()) if t]


def skor_tabel(nama: str, domain: str) -> tuple[int, list[str]]:
    """Skor nama tabel untuk satu domain beserta alasannya. 0 berarti tidak cocok sama sekali."""
    aturan = DOMAIN[domain]
    token = token_nama(nama)
    skor, alasan = 0, []
    persis = [(t, aturan["inti"][t]) for t in token if t in aturan["inti"]]
    if persis:
        t, bobot = max(persis, key=lambda x: x[1])
        skor += bobot
        alasan.append(f"nama memuat kata '{t}'")
    else:
        bagian = [(k, b) for k, b in aturan["inti"].items() if len(k) >= 4 and any(k in t for t in token)]
        if not bagian:
            return 0, []
        k, b = max(bagian, key=lambda x: x[1])
        skor += max(1, b // 3)
        alasan.append(f"nama mengandung '{k}' di dalam kata lain")
    if aturan["konteks"] and any(t == k or t.startswith(k) for t in token for k in aturan["konteks"]):
        skor += 4
        alasan.append("awalan/konteks nama sesuai domain")
    turun = sorted({t for t in token if t in _TOKEN_TURUN})
    if turun:
        skor -= 8 * len(turun)
        alasan.append(f"nama bertanda salinan/tampilan/rincian ({', '.join(turun)})")
    return skor, alasan


# ---------------------------------------------------------------- profil tersimpan

def indeks_profil(baris_profil: list[dict]) -> dict[str, dict]:
    """{tabel: {jenis: {kolom: baris}}} dari `profil_data.daftar_profil`; profil basi atau gagal diabaikan."""
    hasil: dict[str, dict] = {}
    for b in baris_profil or []:
        if b.get("basi") or b.get("status") != "ok":
            continue
        hasil.setdefault(b["tabel"], {}).setdefault(b["jenis"], {})[b.get("kolom")] = b.get("statistik") or {}
    return hasil


def _jumlah_baris(profil: dict | None) -> int | None:
    stat = ((profil or {}).get("tabel") or {}).get(None)
    nilai = (stat or {}).get("jumlah_baris")
    return int(nilai) if isinstance(nilai, (int, float)) else None


def _terisi(profil: dict | None, jenis: str, kolom: str) -> int | None:
    stat = ((profil or {}).get(jenis) or {}).get(kolom)
    nilai = (stat or {}).get("terisi")
    return int(nilai) if isinstance(nilai, (int, float)) else None


# ---------------------------------------------------------------- pemilihan kolom

def pilih_tanggal(struktur: dict, domain: str, profil: dict | None) -> list[str]:
    """Kolom tanggal urut kecocokan: pilihan domain, nama tanggal transaksi, lalu yang paling terisi."""
    pilihan = DOMAIN[domain]["tanggal_pilihan"]

    def kunci(nama: str):
        n = nama.lower()
        terisi = _terisi(profil, "tanggal", nama)
        kosong = terisi == 0
        bukan = any(k in n for k in _TANGGAL_BUKAN)
        domain_cocok = any(k in n for k in pilihan)
        utama = n in _TANGGAL_UTAMA or n.endswith(("tanggal", "date"))
        return (kosong, bukan and not domain_cocok, not domain_cocok, not utama, -(terisi or 0), len(n), n)
    return sorted(struktur["tanggal"], key=kunci)


def pilih_nominal(struktur: dict, profil: dict | None) -> list[str]:
    """Kolom nominal urut kecocokan: total/akhir/unit lebih dulu, komponen pajak/diskon/koreksi terakhir."""
    def kunci(nama: str):
        n = nama.lower()
        stat = ((profil or {}).get("nominal") or {}).get(nama) or {}
        nol = stat.get("total") in (0, 0.0) or stat.get("terisi") == 0
        turun = any(k in n for k in _NOMINAL_TURUN)
        naik = max((b for k, b in _NOMINAL_NAIK if k in n), default=0)
        return (nol, turun, -naik, len(n), n)
    return sorted(struktur["nominal"], key=kunci)


def filter_tidak_sah(struktur: dict, profil: dict | None) -> list[dict]:
    """Flag bernama batal/retur/void/...: diusulkan `bukan_benar` (NULL dianggap sah), dengan hitungan NULL."""
    hasil = []
    for f in struktur["flag"]:
        if f.lower() not in _FLAG_TIDAK_SAH:
            continue
        stat = ((profil or {}).get("flag") or {}).get(f) or {}
        sebaran = {"true": 0, "false": 0, "null": 0}
        for per in (stat.get("per_tahun") or {}).values():
            for k, v in (per or {}).items():
                kunci = k if k in sebaran else "true"
                sebaran[kunci] += v or 0
        item = {"kolom": f, "operator": "bukan_benar", "sebaran": sebaran if stat else None}
        if stat and sebaran["null"]:
            item["arti_null"] = "perlu_dipilih"
            item["pilihan_null"] = [
                {"operator": "bukan_benar", "arti": "NULL dianggap sah (tidak batal)"},
                {"operator": "=", "nilai": False, "arti": "NULL dibuang (status tidak diketahui)"}]
        else:
            item["arti_null"] = "tidak_ada_null" if stat else "belum_diprofil"
        hasil.append(item)
    return hasil


# ---------------------------------------------------------------- usulan

def _skor_total(nama: str, domain: str, struktur: dict, profil: dict | None) -> tuple[float, list[str]]:
    skor, alasan = skor_tabel(nama, domain)
    if skor <= 0:
        return 0, []
    baris = _jumlah_baris(profil)
    if baris is not None:
        if baris == 0:
            skor -= 20
            alasan.append("tabel kosong menurut profil")
        else:
            skor += min(6.0, math.log10(baris + 1))
            alasan.append(f"{baris} baris menurut profil")
    if any(f.lower() in _FLAG_TIDAK_SAH for f in struktur["flag"]):
        skor += 1
        alasan.append("punya flag batal/retur")
    return skor, alasan


def keyakinan(nama: str, domain: str, profil: dict | None) -> str:
    """tinggi: kata inti persis dan tabel berisi menurut profil; sedang: kata inti persis tetapi belum diprofil;
    rendah: hanya cocok sebagian kata atau tabel kosong."""
    persis = any(t in DOMAIN[domain]["inti"] for t in token_nama(nama))
    baris = _jumlah_baris(profil)
    if not persis or baris == 0:
        return "rendah"
    return "tinggi" if baris else "sedang"


def susun_usulan(skema: dict, baris_profil: list[dict] | None = None) -> list[dict]:
    """Usulan untuk keempat domain. Murni: tidak menyentuh database."""
    profil = indeks_profil(baris_profil or [])
    kandidat = pd.kandidat_tabel(skema)
    keluaran = []
    for domain, aturan in DOMAIN.items():
        nilai = []
        for s in kandidat:
            if aturan["wajib_nominal"] and not s["nominal"]:
                continue
            p = profil.get(s["tabel"])
            skor, alasan = _skor_total(s["tabel"], domain, s, p)
            if skor > 0:
                nilai.append((skor, s, alasan, p))
        nilai.sort(key=lambda x: (-x[0], len(x[1]["tabel"]), x[1]["tabel"].lower()))
        if not nilai:
            keluaran.append({"domain": domain, "label": aturan["label"], "status": "tidak_ada_kandidat",
                             "usulan": None, "alternatif_tabel": [], "perlu_profil": []})
            continue
        skor, s, alasan, p = nilai[0]
        tanggal = pilih_tanggal(s, domain, p)
        nominal = pilih_nominal(s, p)
        keluaran.append({
            "domain": domain, "label": aturan["label"], "status": "usulan",
            "usulan": {
                "kode": f"{domain}_valid", "nama": f"{aturan['label']} valid", "grain": aturan["grain"],
                "tabel": s["tabel"], "kolom_tanggal": tanggal[0] if tanggal else None,
                "kolom_nominal": nominal[0] if nominal else None,
                "filter_wajib": filter_tidak_sah(s, p), "skor": round(skor, 2), "alasan": alasan,
                "diprofil": p is not None, "jumlah_baris": _jumlah_baris(p),
                "keyakinan": keyakinan(s["tabel"], domain, p),
                "alternatif_tanggal": tanggal[1:1 + MAKS_ALTERNATIF],
                "alternatif_nominal": nominal[1:1 + MAKS_ALTERNATIF],
            },
            "alternatif_tabel": [{"tabel": x[1]["tabel"], "skor": round(x[0], 2), "alasan": x[2],
                                  "diprofil": x[3] is not None}
                                 for x in nilai[1:1 + MAKS_ALTERNATIF]],
            "perlu_profil": [x[1]["tabel"] for x in nilai[:3] if x[3] is None],
        })
    return keluaran


# ---------------------------------------------------------------- dampak dan contoh

def _kol(nama: str) -> exp.Column:
    return exp.column(nama, table=kd.ALIAS_DATASET, quoted=True)


def _sumber(tabel: str) -> exp.Table:
    return exp.Table(this=exp.to_identifier(tabel, quoted=True), alias=exp.TableAlias(
        this=exp.to_identifier(kd.ALIAS_DATASET)))


def _kondisi_sah(filter_wajib: list[dict], dialect: str) -> exp.Expression | None:
    kondisi = [kd._kondisi_filter(f, dialect) for f in filter_wajib]
    return exp.and_(*kondisi) if kondisi else None


def susun_sql_dampak(pilihan: dict, dialect: str) -> str:
    """Per tahun kolom tanggal: jumlah semua baris dan yang sah, total nominal semua dan yang sah."""
    tahun = exp.Year(this=_kol(pilihan["kolom_tanggal"]))
    sah = _kondisi_sah(pilihan.get("filter_wajib") or [], dialect) or exp.true()
    pilih = [tahun.copy().as_("tahun"), exp.Count(this=exp.Star()).as_("jumlah_semua"),
             exp.Sum(this=exp.Case(ifs=[exp.If(this=sah.copy(), true=exp.Literal.number(1))],
                                   default=exp.Literal.number(0))).as_("jumlah_sah")]
    if pilihan.get("kolom_nominal"):
        n = _kol(pilihan["kolom_nominal"])
        pilih += [exp.Sum(this=n.copy()).as_("nominal_semua"),
                  exp.Sum(this=exp.Case(ifs=[exp.If(this=sah.copy(), true=n.copy())])).as_("nominal_sah")]
    sql = exp.select(*pilih).from_(_sumber(pilihan["tabel"])).group_by(tahun.copy()).limit(pd.MAKS_TAHUN + 1)
    return sql.sql(dialect=dialect)


def kolom_contoh(pilihan: dict, info: dict | None) -> list[str]:
    """Kolom untuk baris contoh: dua kolom pengenal pertama, tanggal, nominal, dan flag filter."""
    pengenal = [str(c["name"]) for c in (info or {}).get("columns") or []
                if c.get("name") and pd.jenis_kolom(c.get("type")) is None][:2]
    kolom = pengenal + [pilihan["kolom_tanggal"], pilihan.get("kolom_nominal")]
    kolom += [f["kolom"] for f in pilihan.get("filter_wajib") or []]
    return list(dict.fromkeys(k for k in kolom if k))


def susun_sql_contoh(pilihan: dict, kolom: list[str], dialect: str, *, sah: bool) -> str:
    """Lima baris terbaru yang lolos filter (sah) atau yang dibuang filter (tidak sah)."""
    kondisi = _kondisi_sah(pilihan.get("filter_wajib") or [], dialect)
    sql = exp.select(*[_kol(k).as_(k) for k in kolom]).from_(_sumber(pilihan["tabel"]))
    if kondisi is not None:
        sql = sql.where(kondisi if sah else exp.Not(this=exp.Paren(this=kondisi)))
    sql = sql.order_by(exp.Ordered(this=_kol(pilihan["kolom_tanggal"]), desc=True)).limit(MAKS_CONTOH)
    return sql.sql(dialect=dialect)


def _angka(nilai):
    return pd._angka(nilai)


def baca_dampak(hasil: dict) -> dict[str, dict]:
    per_tahun = {}
    for b in pd._baris_dict(hasil):
        th = pd._tahun(b.get("tahun"))
        per_tahun["null" if th is None else str(th)] = {
            k: _angka(b.get(k)) for k in ("jumlah_semua", "jumlah_sah", "nominal_semua", "nominal_sah") if k in b}
    return dict(sorted(per_tahun.items()))


def periksa_pilihan(pilihan: dict, skema: dict) -> dict:
    """Normalisasi pilihan admin ke nama fisik; tolak kolom yang tidak ada atau berjenis salah."""
    kamus = kamus_nama(skema)
    tabel = kamus.tabel(pilihan.get("tabel"))
    if tabel is None:
        raise ValueError(f"Tabel '{pilihan.get('tabel')}' tidak ada di snapshot skema sumber ini.")
    info = kamus.info(tabel)
    tipe = {str(c.get("name")): c.get("type") for c in (info or {}).get("columns") or []}

    def kolom(nama, jenis, label, wajib):
        if not nama:
            if wajib:
                raise ValueError(f"{label} wajib dipilih.")
            return None
        fisik = kamus.kolom(tabel, nama)
        if fisik is None or pd.jenis_kolom(tipe.get(fisik)) != jenis:
            raise ValueError(f"{label} '{nama}' tidak ada di {tabel} atau bukan kolom {jenis}.")
        return fisik

    filter_wajib = []
    for f in pilihan.get("filter_wajib") or []:
        fisik = kolom(f.get("kolom"), "flag", "Kolom filter", True)
        operator = f.get("operator") or "bukan_benar"
        if operator not in ("bukan_benar", "="):
            raise ValueError("Operator filter usulan hanya 'bukan_benar' atau '='.")
        item = {"kolom": fisik, "operator": operator}
        if operator == "=":
            item["nilai"] = bool(f.get("nilai", False))
        filter_wajib.append(item)
    return {"tabel": tabel, "kolom_tanggal": kolom(pilihan.get("kolom_tanggal"), "tanggal", "Kolom tanggal", True),
            "kolom_nominal": kolom(pilihan.get("kolom_nominal"), "nominal", "Kolom nominal", False),
            "filter_wajib": filter_wajib}


async def hitung_dampak(pilihan: dict, *, skema: dict, pool_tenant, kb_forbidden, dialect: str,
                        jalankan) -> dict:
    """Angka dampak per tahun dan baris contoh (sah dan dibuang) untuk satu pilihan yang sudah diperiksa."""
    keluaran: dict[str, Any] = {"pilihan": pilihan}
    info = kamus_nama(skema).info(pilihan["tabel"])
    kolom = kolom_contoh(pilihan, info)
    tugas = [("dampak", susun_sql_dampak(pilihan, dialect)),
             ("contoh_sah", susun_sql_contoh(pilihan, kolom, dialect, sah=True))]
    if pilihan.get("filter_wajib"):
        tugas.append(("contoh_dibuang", susun_sql_contoh(pilihan, kolom, dialect, sah=False)))
    for nama, sql in tugas:
        hasil = await jalankan(pool_tenant, sql, skema, kb_forbidden=kb_forbidden)
        verdict = hasil.get("verdict") or {}
        if not verdict.get("ok"):
            keluaran[nama] = {"status": "ditolak", "alasan": f"Verifier menolak ({verdict.get('gate')}): "
                                                             f"{verdict.get('reason')}"}
            continue
        r = hasil.get("result") or {}
        keluaran[nama] = (baca_dampak(r) if nama == "dampak"
                          else {"kolom": r.get("columns") or kolom, "baris": r.get("rows") or []})
    return keluaran


# ---------------------------------------------------------------- core DB

async def usulan_sumber(core_pool, db_connection_id: int) -> list[dict]:
    _tenant, skema, _efektif, _dilarang = await pd._konteks_tenant(core_pool, db_connection_id)
    return susun_usulan(skema, await pd.daftar_profil(core_pool, db_connection_id))


async def dampak_sumber(core_pool, db_connection_id: int, pilihan: dict, *, pool_manager=None,
                        jalankan=None) -> dict:
    from app.services.database_source import _tenant, current_dialect, source_from_tenant, source_scope

    tenant, skema, _efektif, dilarang = await pd._konteks_tenant(core_pool, db_connection_id)
    pilihan = periksa_pilihan(pilihan, skema)
    if jalankan is None:
        from app.services.query_executor import verify_and_execute as jalankan
    if pool_manager is None:
        from app.services.tenant_pool import get_tenant_pool_manager
        pool_manager = get_tenant_pool_manager()
    token = _tenant.set(tenant)
    try:
        with source_scope(source_from_tenant(tenant)):
            pool_tenant = await pool_manager.get_pool(tenant)
            return await hitung_dampak(pilihan, skema=skema, pool_tenant=pool_tenant, kb_forbidden=dilarang,
                                       dialect=current_dialect(), jalankan=jalankan)
    finally:
        _tenant.reset(token)


# ---------------------------------------------------------------- konfirmasi (2.3)

SATUAN_JUMLAH = {"penjualan_unit": "unit", "pembelian": "unit", "servis": "dokumen", "stok": "lainnya"}


def payload_konfirmasi(domain: str, pilihan: dict, *, kode: str | None = None,
                       nama: str | None = None) -> tuple[dict, list[dict]]:
    """(payload dataset, payload metrik dasar) dari pilihan yang sudah diperiksa `periksa_pilihan`.

    Nama kolom dataset adalah nama kolom sumber berhuruf kecil (`katalog_definisi.kolom_dataset`)."""
    if domain not in DOMAIN:
        raise ValueError(f"Domain '{domain}' tidak dikenal.")
    aturan = DOMAIN[domain]
    filter_wajib = []
    for f in pilihan.get("filter_wajib") or []:
        item = {"kolom": f["kolom"].lower(), "operator": f["operator"]}
        if f["operator"] == "=":
            item["nilai"] = f.get("nilai", False)
        filter_wajib.append(item)
    dataset = {
        "kode": kode or f"{domain}_valid", "nama": nama or f"{aturan['label']} valid",
        "deskripsi": "Diusulkan dari profil data dan dikonfirmasi admin.",
        "sumber_sql_from": pilihan["tabel"], "filter_wajib": filter_wajib,
        "kolom_tanggal": pilihan["kolom_tanggal"].lower(), "grain": aturan["grain"], "dimensi": [],
        "domain": domain,
    }
    metrik = [{"kode": "jumlah_transaksi", "nama": f"Jumlah {aturan['label'].lower()}", "sinonim": [],
               "deskripsi": "Metrik dasar dari usulan definisi.", "ekspresi": "COUNT(*)", "aditif": True,
               "satuan": SATUAN_JUMLAH[domain]}]
    if pilihan.get("kolom_nominal"):
        metrik.append({"kode": "total_nominal", "nama": f"Total nilai {aturan['label'].lower()}", "sinonim": [],
                       "deskripsi": "Metrik dasar dari usulan definisi.",
                       "ekspresi": f"SUM({pilihan['kolom_nominal'].lower()})", "aditif": True,
                       "satuan": "rupiah"})
    return dataset, metrik


async def konfirmasi_usulan(core_pool, db_connection_id: int, payload: dict, user_id: int | None) -> dict:
    """Buat dataset dan metrik dasar (draf) dari pilihan admin. Validasi penuh tetap oleh katalog_data."""
    from app.services import katalog_data

    _tenant, skema, _efektif, _dilarang = await pd._konteks_tenant(core_pool, db_connection_id)
    pilihan = periksa_pilihan(payload, skema)
    dataset, metrik = payload_konfirmasi(payload.get("domain"), pilihan, kode=payload.get("kode"),
                                         nama=payload.get("nama"))
    hasil = await katalog_data.buat_dataset(core_pool, db_connection_id, dataset, user_id)
    for m in metrik:
        await katalog_data.buat_metrik(core_pool, hasil["id"], m, user_id)
    return await katalog_data.detail_dataset(core_pool, hasil["id"])
