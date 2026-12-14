"""Rancangan C (prototipe, di balik flag `KATALOG_TANYA_ENABLED`): tool `tanya_katalog`.

Model tidak menulis SQL untuk pertanyaan yang seluruhnya tercakup katalog. Ia hanya memilih dataset, metrik,
dimensi, periode, dan filter sama-dengan; aplikasi menyusun SQL satu tabel dari definisi katalog (ekspresi metrik,
syarat wajib, kolom tanggal). Panggilan itu lalu diteruskan sebagai `run_sql` biasa, jadi verifier keamanan dan
gerbang makna tetap berlaku dan hasilnya tampil seperti hasil query lain.

Batas cakupan sengaja sempit dan dikunci tes (`tests/test_katalog_tanya.py`): satu dataset bersumber satu tabel;
SQL keluaran tanpa JOIN, CTE, subquery, window, atau UNION (CASE hanya dari ekspresi metrik yang disahkan); dimensi hanya kolom dimensi dataset, tahun, atau bulan;
filter hanya sama-dengan/IN pada kolom dimensi. Di luar itu model memakai run_sql. Melebarkan batas ini berarti
membangun ulang `sql_composer` yang sudah dihapus (commit 029452e); lihat docs/RANCANGAN-LAPISAN-SEMANTIK.md.
"""
from __future__ import annotations

import re
from datetime import date

import sqlglot
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlglot import exp

from app.services import bagian_jawaban, katalog_definisi as kd
from app.services.dialek import dari_sqlglot
from app.services.katalog_runtime import _kolom_fisik, ekspresi_fisik, syarat_fisik

NAMA_TOOL = "tanya_katalog"
MAKS_METRIK = 6
MAKS_DIMENSI = 3
MAKS_FILTER = 5
MAKS_NILAI = 50
MAKS_BATAS = 500
MAKS_PERIODE = 6
WAKTU = ("tahun", "bulan")
_TANGGAL = re.compile(r"\d{4}-\d{2}-\d{2}")

DESKRIPSI = (
    "Angka dari SATU dataset katalog tanpa menulis SQL; aplikasi menyusun SQL (syarat wajib otomatis) dan "
    "menjalankannya seperti run_sql. Termasuk baris yang dibatalkan/diretur (isi kebalikan) dan perbandingan "
    "periode tak bersebelahan (isi periode). Untuk JOIN/tabel master, daftar baris, periode terakhir, atau rumus "
    "di luar katalog: isi di_luar_cakupan, lalu tulis SQL dengan run_sql. Bila pertanyaan juga meminta hal lain "
    "(dataset lain atau di luar katalog), isi rencana_bagian dan bagian di SETIAP panggilan, satu panggilan per bagian."
)


class FilterKatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dimensi: str
    nilai: list[str | int] = Field(min_length=1, max_length=MAKS_NILAI,
                                   description="Satu nilai (=) atau beberapa (IN).")


# Satu periode. Model mengisi satuan kalender (tahun, bulan) atau rentang dengan tanggal akhir inklusif; batas
# `[dari, sampai)` yang dipakai penyusun dihitung di sini. Batas eksklusif tulisan model meleset sehari
# (sampai 2024-12-31 untuk tahun 2024) di beberapa run (rancangan bagian 23).
class PeriodeKatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tahun: int | None = Field(default=None, ge=1900, le=2100, description="Tahun kalender, mis. 2024.")
    bulan: int | None = Field(default=None, ge=1, le=12, description="Bulan 1-12 di tahun itu; kosong = setahun.")
    dari: str | None = Field(default=None, description="Rentang bebas: tanggal awal YYYY-MM-DD.")
    sampai_tanggal: str | None = Field(default=None,
                                       description="Rentang bebas: tanggal akhir YYYY-MM-DD, ikut dihitung.")
    sampai: str | None = Field(default=None, description="Batas eksklusif (diisi aplikasi).")

    @model_validator(mode="after")
    def _batas(self):
        if self.tahun is not None:
            if self.dari or self.sampai or self.sampai_tanggal:
                raise ValueError("isi tahun/bulan atau dari/sampai_tanggal, bukan keduanya")
            if self.bulan is None:
                self.dari, self.sampai = f"{self.tahun}-01-01", f"{self.tahun + 1}-01-01"
            else:
                awal = date(self.tahun, self.bulan, 1)
                self.dari = awal.isoformat()
                self.sampai = date(awal.year + awal.month // 12, awal.month % 12 + 1, 1).isoformat()
        elif self.bulan is not None:
            raise ValueError("bulan butuh tahun")
        elif self.sampai_tanggal:
            if self.sampai or not self.dari:
                raise ValueError("rentang bebas butuh dari dan sampai_tanggal")
            self.sampai = date.fromordinal(date.fromisoformat(self.sampai_tanggal).toordinal() + 1).isoformat()
        if not (self.dari and self.sampai):
            raise ValueError("periode butuh tahun (dan bulan) atau dari dan sampai_tanggal")
        self.tahun = self.bulan = self.sampai_tanggal = None  # bentuk kanonik: hanya [dari, sampai)
        return self


class TanyaKatalogArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: str = Field(description="Kode dataset.")
    metrik: list[str] = Field(min_length=1, max_length=MAKS_METRIK, description="Kode metrik dataset itu.")
    dimensi: list[str] = Field(default_factory=list, max_length=MAKS_DIMENSI,
                               description="Kolom dimensi dataset, 'tahun', atau 'bulan'.")
    dari: str | None = Field(default=None, description="YYYY-MM-DD, inklusif.")
    sampai: str | None = Field(default=None, description="YYYY-MM-DD, eksklusif.")
    filter: list[FilterKatalog] = Field(default_factory=list, max_length=MAKS_FILTER)
    kebalikan: list[str] = Field(
        default_factory=list, max_length=1,
        description="Kolom syarat wajib yang dibalik untuk menghitung baris yang dibuang dataset, mis. ['batal'] "
                    "untuk 'yang dibatalkan', ['retur'] untuk 'yang diretur'.")
    periode: list[PeriodeKatalog] = Field(
        default_factory=list, max_length=MAKS_PERIODE,
        description="Beberapa periode tak bersebelahan yang dibandingkan (mis. Januari 2024 dan Januari 2025); "
                    "dipakai menggantikan dari/sampai.")
    urut: str | None = Field(default=None, description="Kode metrik atau dimensi.")
    menurun: bool = True
    batas: int | None = Field(default=None, ge=1, le=MAKS_BATAS, description="Jumlah baris teratas.")
    bagian: int | None = bagian_jawaban.bidang_bagian()
    rencana_bagian: list[str] = bagian_jawaban.bidang_rencana()
    di_luar_cakupan: str | None = Field(
        default=None, max_length=200,
        description="Alasan singkat bila pertanyaan tidak bisa dijawab dari katalog (daftar baris, nama dari tabel "
                    "master, periode terakhir, rumus lain). Bila diisi, SQL tidak disusun dan run_sql tersedia.")


class DiLuarCakupan(ValueError):
    """Permintaan tidak bisa disusun dari katalog; pesannya mengarahkan model ke run_sql atau pilihan yang sah."""


def _tanggal(teks: str | None, label: str) -> str | None:
    if teks is None:
        return None
    if not _TANGGAL.fullmatch(teks):
        raise DiLuarCakupan(f"{label} harus berbentuk YYYY-MM-DD.")
    try:
        date.fromisoformat(teks)
    except ValueError:
        raise DiLuarCakupan(f"{label} bukan tanggal yang sah: {teks}.") from None
    return teks


def _dimensi_dataset(ds: dict) -> dict[str, str]:
    """Nama dimensi dataset (huruf kecil) -> nama dimensi resmi."""
    return {str(x["kolom"]).lower(): str(x["kolom"]) for x in ds.get("dimensi") or []}


def _bagian_waktu(kolom: exp.Expression, bagian: str, dialect: str) -> exp.Expression:
    native = dari_sqlglot(dialect).fungsi_tahun_bulan
    if native:
        return exp.Anonymous(this=native[WAKTU.index(bagian)], expressions=[kolom])
    return (exp.Year if bagian == "tahun" else exp.Month)(this=kolom)


def alias_metrik(kode: str, args: TanyaKatalogArgs) -> str:
    """Nama kolom hasil metrik. Pada kebalikan syarat diberi akhiran kolomnya (jumlah_wo_batal), supaya jawaban
    dan tabel tidak menyebut angka baris yang dibuang dengan nama metrik populasi sah."""
    return kode + "".join(f"_{k.strip().lower()}" for k in args.kebalikan)


def _syarat_populasi(args: TanyaKatalogArgs, ds: dict, dialect: str) -> list[exp.Expression]:
    """Syarat wajib dataset, atau populasi kebalikannya ("yang dibatalkan").

    Mengikuti golden set TST_01 (kasus 28, 37, 91): baris yang dibatalkan = tanda itu benar, tanpa tanda
    bukan-benar lain (penjualan batal tidak dibatasi retur). Syarat jenis lain (mis. `tgllunas IS NULL`) tetap.
    """
    wajib = ds.get("filter_wajib") or []
    if not args.kebalikan:
        return [sqlglot.parse_one(syarat_fisik(f, ds, dialect), read=dialect) for f in wajib]
    k = args.kebalikan[0].strip().lower()
    tanda = [f for f in wajib if f.get("operator") == "bukan_benar" and str(f["kolom"]).lower() == k]
    if not tanda:
        pilihan = [str(f["kolom"]) for f in wajib if f.get("operator") == "bukan_benar"]
        raise DiLuarCakupan(f"kebalikan hanya untuk tanda syarat wajib dataset {args.dataset}: "
                            f"{', '.join(pilihan) or 'tidak ada'}; selain itu run_sql.")
    asli = dari_sqlglot(dialect).boolean_asli
    palsu = exp.Boolean(this=False) if asli else exp.Literal.number(0)
    benar = exp.Boolean(this=True) if asli else exp.Literal.number(1)
    hasil = [exp.EQ(this=exp.Coalesce(this=exp.column(_kolom_fisik(tanda[0]["kolom"], ds)), expressions=[palsu]),
                    expression=benar)]
    for f in wajib:
        if f.get("operator") != "bukan_benar":
            hasil.append(sqlglot.parse_one(syarat_fisik(f, ds, dialect), read=dialect))
    return hasil


def _rentang_periode(args: TanyaKatalogArgs, ada_tanggal: bool) -> tuple[list[tuple[str, str]], list[str]]:
    """Periode perbandingan yang sah dan dimensi waktu yang memisahkannya di hasil.

    Cakupan: tiap periode di dalam satu tahun kalender; periode berbeda tahun dipisah dimensi `tahun`, periode
    dalam tahun yang sama harus masing-masing satu bulan penuh dan dipisah `bulan`. Selain itu run_sql.
    """
    if not args.periode:
        return [], []
    if args.dari or args.sampai:
        raise DiLuarCakupan("Isi periode atau dari/sampai, bukan keduanya.")
    if not ada_tanggal:
        raise DiLuarCakupan(f"Dataset {args.dataset} tidak punya kolom tanggal; periode memakai run_sql.")
    rentang = sorted((_tanggal(p.dari, "periode.dari"), _tanggal(p.sampai, "periode.sampai")) for p in args.periode)
    for (a, b), berikut in zip(rentang, rentang[1:] + [None]):
        if a >= b:
            raise DiLuarCakupan("Pada tiap periode, dari harus sebelum sampai (sampai bersifat eksklusif).")
        if berikut and b > berikut[0]:
            raise DiLuarCakupan("Periode yang dibandingkan tidak boleh tumpang tindih.")
        akhir = date.fromisoformat(b)
        tahun_akhir = akhir.year if (akhir.month, akhir.day) != (1, 1) else akhir.year - 1
        if a[:4] != str(tahun_akhir):
            raise DiLuarCakupan("Tiap periode harus di dalam satu tahun kalender; periode lintas tahun memakai run_sql.")
    tahun = [a[:4] for a, _ in rentang]
    if len(set(tahun)) == len(tahun):
        return rentang, ["tahun"]

    def sebulan(a: str, b: str) -> bool:
        awal = date.fromisoformat(a)
        return awal.day == 1 and b == (date(awal.year + awal.month // 12, awal.month % 12 + 1, 1)).isoformat()

    if all(sebulan(a, b) for a, b in rentang):
        return rentang, ["bulan"]
    raise DiLuarCakupan("Periode dalam tahun yang sama hanya bisa dibandingkan per bulan penuh; selain itu run_sql.")


def susun_sql(args: TanyaKatalogArgs, katalog: dict, dialect: str) -> str:
    """SQL satu tabel dari definisi katalog. DiLuarCakupan bila permintaan melewati batas prototipe."""
    ds = (katalog or {}).get(args.dataset)
    if ds is None:
        raise DiLuarCakupan(f"Dataset {args.dataset!r} tidak ada di katalog. Pilihan: "
                            + ", ".join(sorted(katalog or {})) + ". Topik di luar katalog memakai run_sql.")
    tabel = ds.get("tabel_sumber") or []
    sumber = sqlglot.parse_one(f"SELECT 1 FROM {ds.get('sumber') or ''}", read=dialect)
    if len(tabel) != 1 or sumber.find(exp.Join):
        raise DiLuarCakupan(f"Dataset {args.dataset} bersumber lebih dari satu tabel; pakai run_sql.")

    metrik = {m["kode"]: m for m in ds["metrik"]}
    tidak_ada = [k for k in args.metrik if k not in metrik]
    if tidak_ada:
        raise DiLuarCakupan(f"Metrik {', '.join(tidak_ada)} tidak ada di dataset {args.dataset}. Pilihan: "
                            + ", ".join(metrik) + ". Rumus di luar katalog memakai run_sql.")
    if len(set(args.metrik)) != len(args.metrik):
        raise DiLuarCakupan("Metrik tidak boleh diulang.")

    kolom_tanggal = ds.get("kolom_tanggal")
    tanggal = exp.column(_kolom_fisik(kolom_tanggal, ds)) if kolom_tanggal else None
    dimensi_ds = _dimensi_dataset(ds)
    diminta = [d.strip().lower() for d in args.dimensi]
    rentang, waktu_wajib = _rentang_periode(args, tanggal is not None)
    for d in waktu_wajib:
        if d not in diminta:
            diminta.append(d)  # tiap periode tetap terpisah di hasil (perbandingan tidak boleh digabung)
    if "bulan" in diminta and "tahun" not in diminta:
        diminta.insert(diminta.index("bulan"), "tahun")  # bulan tanpa tahun menggabungkan Januari lintas tahun
    if len(set(diminta)) != len(diminta):
        raise DiLuarCakupan("Dimensi tidak boleh diulang.")
    kelompok: list[tuple[str, exp.Expression]] = []
    for d in diminta:
        if d in WAKTU:
            if tanggal is None:
                raise DiLuarCakupan(f"Dataset {args.dataset} tidak punya kolom tanggal; dimensi {d} memakai run_sql.")
            kelompok.append((d, _bagian_waktu(tanggal.copy(), d, dialect)))
        elif d in dimensi_ds:
            kelompok.append((dimensi_ds[d], exp.column(_kolom_fisik(dimensi_ds[d], ds))))
        else:
            raise DiLuarCakupan(f"Dimensi {d!r} bukan dimensi dataset {args.dataset}. Pilihan: "
                                + ", ".join(list(dimensi_ds.values()) + list(WAKTU))
                                + ". Nama dari tabel master (JOIN) memakai run_sql.")

    pilih = [exp.alias_(ekspr, nama) for nama, ekspr in kelompok]
    for kode in args.metrik:
        node = sqlglot.parse_one(ekspresi_fisik(metrik[kode]["ekspresi"], ds, dialect), read=dialect)
        if not kelompok and isinstance(node, exp.Sum):
            # Total tanpa baris (tahun 2030, asap #1109 kasus 88) = 0, bukan NULL. NULL membatalkan jawaban cepat
            # satu baris sehingga butuh panggilan AI kedua. Rasio (SUM/NULLIF) tidak disentuh: NULL di sana bermakna.
            node = exp.Coalesce(this=node, expressions=[exp.Literal.number(0)])
        pilih.append(exp.alias_(node, alias_metrik(kode, args)))
    query = exp.select(*pilih).from_(exp.to_table(tabel[0], dialect=dialect))

    for kondisi in _syarat_populasi(args, ds, dialect):
        query = query.where(kondisi, append=True)
    if rentang:
        query = query.where(exp.Paren(this=exp.or_(*[
            exp.and_(exp.GTE(this=tanggal.copy(), expression=exp.Literal.string(a)),
                     exp.LT(this=tanggal.copy(), expression=exp.Literal.string(b)))
            for a, b in rentang])), append=True)
        if len({a[:4] for a, _ in rentang}) == 1:
            # Batas tahun penutup tidak mengubah hasil, tetapi menyatakan tahun yang diminta secara tegas
            # (gerbang makna laporan bulanan memeriksa batas tahun, bukan isi rentang OR).
            y = int(rentang[0][0][:4])
            query = query.where(exp.and_(
                exp.GTE(this=tanggal.copy(), expression=exp.Literal.string(f"{y}-01-01")),
                exp.LT(this=tanggal.copy(), expression=exp.Literal.string(f"{y + 1}-01-01"))), append=True)
    dari, sampai = _tanggal(args.dari, "dari"), _tanggal(args.sampai, "sampai")
    if dari or sampai:
        if tanggal is None:
            raise DiLuarCakupan(f"Dataset {args.dataset} tidak punya kolom tanggal; periode memakai run_sql.")
        if dari and sampai and dari >= sampai:
            raise DiLuarCakupan("dari harus sebelum sampai (sampai bersifat eksklusif).")
        if dari:
            query = query.where(exp.GTE(this=tanggal.copy(), expression=exp.Literal.string(dari)), append=True)
        if sampai:
            query = query.where(exp.LT(this=tanggal.copy(), expression=exp.Literal.string(sampai)), append=True)
    for f in args.filter:
        nama = dimensi_ds.get(f.dimensi.strip().lower())
        if nama is None:
            raise DiLuarCakupan(f"Filter hanya pada kolom dimensi dataset ({', '.join(dimensi_ds.values())}); "
                                f"{f.dimensi!r} memakai run_sql.")
        kolom = exp.column(_kolom_fisik(nama, ds))
        nilai = [kd._literal(v) for v in f.nilai]
        query = query.where(exp.EQ(this=kolom, expression=nilai[0]) if len(nilai) == 1
                            else exp.In(this=kolom, expressions=nilai), append=True)

    if kelompok:
        query = query.group_by(*[ekspr.copy() for _, ekspr in kelompok])
    if (args.urut or args.batas) and not kelompok:
        raise DiLuarCakupan("urut/batas tanpa dimensi tidak membentuk peringkat (hasilnya satu baris). Isi dimensi "
                            "yang diperingkat, mis. 'bulan' untuk 'bulan apa', atau kosongkan urut dan batas.")
    if args.urut:
        sah = [n for n, _ in kelompok] + list(args.metrik)
        cocok = [n for n in sah if n.lower() == args.urut.strip().lower()]
        if not cocok:
            raise DiLuarCakupan(f"urut harus salah satu dari: {', '.join(sah)}.")
        kolom_urut = alias_metrik(cocok[0], args) if cocok[0] in args.metrik else cocok[0]
        query = query.order_by(exp.Ordered(this=exp.column(kolom_urut), desc=args.menurun))
    elif any(n in WAKTU for n, _ in kelompok):
        query = query.order_by(*[exp.column(n) for n, _ in kelompok if n in WAKTU])
    if args.batas:
        query = query.limit(args.batas)

    # CASE tidak dipagari: penyusun tidak pernah membuatnya, dan metrik disahkan boleh memakainya (spk_batal).
    if query.find(exp.Join, exp.CTE, exp.Subquery, exp.Window, exp.Union):
        raise DiLuarCakupan("Bentuk ini di luar cakupan tanya_katalog; pakai run_sql.")  # pagar batas prototipe
    return query.sql(dialect=dialect)


def _periode_tunggal(args: TanyaKatalogArgs) -> TanyaKatalogArgs:
    """Satu periode = rentang biasa (dari/sampai). Skema model hanya punya `periode`, jadi rentang biasa dan
    perbandingan tidak bisa diisi bersamaan; penyusun dan isian tetap memakai dari/sampai untuk satu rentang."""
    if len(args.periode) != 1 or args.dari or args.sampai:
        return args
    p = args.periode[0]
    return TanyaKatalogArgs.model_validate({**args.model_dump(), "periode": [], "dari": p.dari, "sampai": p.sampai})


def ke_run_sql(tool_call, katalog: dict, dialect: str, spec: dict | None = None, catatan: list | None = None,
               jejak: dict | None = None):
    """(tool_call run_sql, None) dari panggilan tanya_katalog, atau (None, alasan) bila tidak bisa disusun.

    `spec` (konteks permintaan) melengkapi isian dari maksud yang dibaca dari teks (`katalog_isian`);
    perubahannya ditambahkan ke `catatan`. `jejak['args']` menerima isian akhir yang dipakai menyusun SQL.
    """
    from app.services import katalog_isian
    try:
        args = TanyaKatalogArgs.model_validate(tool_call.arguments or {})
        if args.di_luar_cakupan:  # pintu keluar yang dipilih model, bukan galat isian
            return None, f"Di luar cakupan katalog ({args.di_luar_cakupan.strip()[:200]}): tulis SQL dengan run_sql."
        args = _periode_tunggal(args)
        args, diubah = katalog_isian.lengkapi(args, spec, MAKS_DIMENSI)
        if catatan is not None:
            catatan.extend(diubah)
        # "yang dibatalkan"/"diretur" dibaca dari teks: tanpa ini populasi sah dihitung diam-diam (asap #1233).
        dibuang = katalog_isian.baris_dibuang_diminta(spec, (katalog or {}).get(args.dataset))
        if dibuang and not args.kebalikan:
            args = TanyaKatalogArgs.model_validate({**args.model_dump(), "kebalikan": [dibuang]})
            if catatan is not None:
                catatan.append(f"kebalikan {dibuang}")
        sql = susun_sql(args, katalog, dialect)
        if jejak is not None:
            jejak["args"] = args
    except ValidationError as e:
        pesan = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:5])
        return None, f"{_ARGUMEN_TIDAK_VALID} ({pesan})."
    except (DiLuarCakupan, sqlglot.errors.ParseError) as e:
        return None, str(e)
    return tool_call.model_copy(update={"name": "run_sql", "arguments": {
        "sql": sql, "result_role": "answer", **bagian_jawaban.teruskan(tool_call.arguments or {})}}), None


_ARGUMEN_TIDAK_VALID = "Argumen tanya_katalog tidak valid"


def wajib_lewat_tanya(sql: str, katalog: dict | None, timing: dict, dialect: str, tool_name: str,
                      result_role: str | None, spec: dict | None = None, args=None) -> str | None:
    """Alasan menolak SQL bebas yang seharusnya lewat tanya_katalog (tahap 3, keputusan pengguna 10 Des 2026).

    Ditolak hanya bila SQL itu jelas bisa disusun penyusun (`_bisa_disusun`): satu SELECT agregat dari tabel sumber
    dataset bertabel tunggal, semua syarat wajib ada dalam bentuk positifnya, kondisi lain hanya rentang tanggal atau
    sama-dengan/IN pada dimensi dataset, dan pengelompokan hanya tahun/bulan/dimensi. Kebalikan syarat ("yang
    dibatalkan"), OR, periode tak bersebelahan, atau filter kolom lain tetap boleh lewat run_sql (asap #1233: menolak
    `batal = TRUE` membuat model menjawab jumlah yang TIDAK batal lewat tanya_katalog).

    Tidak berlaku untuk SQL susunan tanya_katalog sendiri, hasil pendukung, tool selain run_sql, atau setelah
    penyusun menyatakan bentuk pertanyaan di luar cakupannya pada permintaan ini (pintu keluar).
    """
    if (tool_name != "run_sql" or result_role == "supporting" or not aktif(katalog)
            or timing.get("_tanya_katalog_di_luar")):
        return None
    from app.services.jawaban_katalog import _KUNCI, _sql_kunci
    if _sql_kunci(sql) in (timing.get(_KUNCI) or {}):
        return None
    try:
        pohon = sqlglot.parse_one(sql, read=dialect)
    except sqlglot.errors.ParseError:
        return None  # verifier menolak SQL yang tidak terbaca
    if (not isinstance(pohon, exp.Select) or not pohon.find(exp.AggFunc)
            or pohon.find(exp.Join, exp.CTE, exp.Subquery, exp.Window, exp.Union)):
        return None
    tabel = {t.name.lower() for t in pohon.find_all(exp.Table)}
    for kode, ds in (katalog or {}).items():
        sumber = [str(t).lower() for t in ds.get("tabel_sumber") or []]
        if len(sumber) == 1 and tabel == set(sumber) and _bisa_disusun(pohon, ds, dialect):
            if args is not None and _alihkan_sql_bebas(pohon, kode, katalog, dialect, spec, timing, args):
                return None  # SQL model diganti SQL susunan katalog: tanpa putaran ulang model
            metrik = ", ".join(m["kode"] for m in ds.get("metrik") or [])
            return (f"Angka dari tabel {sumber[0]} tercakup dataset katalog {kode} (metrik: {metrik}). Panggil "
                    "tanya_katalog, jangan menulis SQL: syarat wajib, kolom tanggal, dan batas ranking disusun "
                    "aplikasi. Bila bentuk pertanyaan di luar cakupan tanya_katalog, penolakannya membuka run_sql.")
    return None


def _bentuk_agregat(node: exp.Expression, dialect: str) -> set[str]:
    """Bentuk ternormalisasi satu ekspresi agregat untuk dicocokkan dengan definisi metrik.

    Kualifikasi tabel dibuang; `COALESCE(SUM(x), 0)` setara `SUM(x)` (beda hanya pada himpunan kosong). Metrik
    `COUNT(kolom)` tanpa DISTINCT juga dianggap setara `COUNT(*)`: kolom yang dihitung metrik baris transaksi adalah
    nomor dokumen, dan angka yang dijawab memakai definisi katalog, bukan ekspresi model.
    """
    node = node.copy()
    for kolom in node.find_all(exp.Column):
        kolom.set("table", None)
    if (isinstance(node, exp.Coalesce) and isinstance(node.this, exp.AggFunc) and len(node.expressions) == 1
            and isinstance(node.expressions[0], exp.Literal) and node.expressions[0].this == "0"):
        node = node.this
    bentuk = {node.sql(dialect=dialect).lower()}
    if isinstance(node, exp.Count) and isinstance(node.this, exp.Column):
        bentuk.add("count(*)")
    return bentuk


def _tanggal_literal(node: exp.Expression) -> str | None:
    teks = node.this if isinstance(node, exp.Literal) and node.is_string else None
    if isinstance(node, exp.Cast) and isinstance(node.this, exp.Literal) and node.this.is_string:
        teks = node.this.this
    return teks if teks and re.fullmatch(r"\d{4}-\d{2}-\d{2}", teks) else None


def _hari_berikut(tanggal: str) -> str:
    import datetime
    return (datetime.date.fromisoformat(tanggal) + datetime.timedelta(days=1)).isoformat()


def _alihkan_sql_bebas(pohon, kode: str, katalog: dict, dialect: str, spec, timing: dict, args) -> bool:
    """Ganti SQL bebas yang setara katalog dengan SQL susunan tanya_katalog di `args.sql` (asap #1322).

    Model yang enggan memakai tanya_katalog menulis SQL yang benar, ditolak, lalu mengulang sampai batas putaran
    (kasus 16, 42, 45: enam panggilan). Isian diturunkan dari SQL itu dan disusun lewat jalur yang sama dengan
    panggilan tanya_katalog (`ke_run_sql`: pelengkap teks, kebalikan syarat, penyusun), sehingga angka dan jawaban
    aplikasinya sama. Gagal diturunkan atau disusun: False, penolakan lama berlaku.
    """
    isian = isian_dari_sql(pohon, kode, katalog[kode], dialect)
    if isian is None:
        return False

    class _Panggilan:
        name, arguments = NAMA_TOOL, isian

        def model_copy(self, update):
            return type("P", (), update)()

    catatan: list[str] = []
    jejak: dict = {}
    baru, alasan = ke_run_sql(_Panggilan(), katalog, dialect, spec, catatan, jejak)
    if alasan or baru is None:
        return False
    try:
        args.sql = baru.arguments["sql"]
    except (AttributeError, TypeError, ValueError):
        return False
    from app.services import jawaban_katalog
    jawaban_katalog.catat(timing, args.sql, jejak["args"], katalog)
    timing["tanya_katalog"] = int(timing.get("tanya_katalog") or 0) + 1
    timing["tanya_katalog_dialihkan"] = int(timing.get("tanya_katalog_dialihkan") or 0) + 1
    if catatan:
        timing.setdefault("tanya_katalog_dilengkapi", []).append(catatan)
    return True


def _bentuk_metrik(ds: dict, dialect: str) -> dict[str, str]:
    """Bentuk agregat ternormalisasi -> kode metrik dataset."""
    metrik: dict[str, str] = {}
    for m in ds.get("metrik") or []:
        try:
            node = sqlglot.parse_one(ekspresi_fisik(m["ekspresi"], ds, dialect), read=dialect)
        except (sqlglot.errors.ParseError, KeyError, TypeError):
            continue
        for b in _bentuk_agregat(node, dialect):
            metrik.setdefault(b, m["kode"])
    return metrik


def isian_dari_sql(pohon: exp.Select, kode: str, ds: dict, dialect: str) -> dict | None:
    """Isian tanya_katalog yang setara SQL bebas yang lolos `_bisa_disusun`, atau None bila ada bagian yang tidak
    terpetakan pasti (metrik tak dikenal, batas tanggal non-literal, pengelompokan waktu selain tahun/bulan)."""
    from app.services.katalog_runtime import _bentuk_setara, _konjungsi, _ternormalisasi
    fisik = ds.get("kolom_fisik") or {}
    tanggal = str(_kolom_fisik(ds["kolom_tanggal"], ds)).lower() if ds.get("kolom_tanggal") else None
    dimensi = {str(_kolom_fisik(d, ds)).lower(): nama for nama, d in _dimensi_dataset(ds).items()}
    metrik = _bentuk_metrik(ds, dialect)
    isian: dict = {"dataset": kode, "metrik": [], "dimensi": [], "filter": []}
    where = pohon.args.get("where")
    sisa = list(_konjungsi(where.this)) if where else []
    for f in ds.get("filter_wajib") or []:
        setara = _bentuk_setara(f, fisik.get(f["kolom"], f["kolom"]), dialect)
        cocok = next((k for k in sisa if _ternormalisasi(k, dialect) in setara), None)
        if cocok is None:
            return None
        sisa.remove(cocok)
    for k in sisa:
        if isinstance(k, (exp.GTE, exp.LT, exp.LTE)):
            nilai = _tanggal_literal(k.expression)
            if nilai is None:
                return None
            kunci = "dari" if isinstance(k, exp.GTE) else "sampai"
            if kunci in isian:
                return None
            isian[kunci] = _hari_berikut(nilai) if isinstance(k, exp.LTE) else nilai
        elif isinstance(k, exp.Between):
            bawah, atas = _tanggal_literal(k.args["low"]), _tanggal_literal(k.args["high"])
            if bawah is None or atas is None or "dari" in isian or "sampai" in isian:
                return None
            isian.update(dari=bawah, sampai=_hari_berikut(atas))
        elif isinstance(k, (exp.EQ, exp.In)):
            nama = dimensi.get(k.this.name.lower())
            nilai = [k.expression] if isinstance(k, exp.EQ) else k.expressions
            isian["filter"].append({"dimensi": nama, "nilai": [v.to_py() for v in nilai]})
        else:
            return None  # mis. GT pada tanggal: batas eksklusif bawah tidak punya padanan isian
    kelompok = {}
    group = pohon.args.get("group")
    for g in (group.expressions if group else []):
        if isinstance(g, exp.Literal) and g.is_int:
            e = pohon.expressions[int(g.this) - 1]
            g = e.this if isinstance(e, exp.Alias) else e
        kelompok[g.sql(dialect=dialect).lower()] = g
    alias_metrik_model = {}
    for e in pohon.expressions:
        inti = e.this if isinstance(e, exp.Alias) else e
        if inti.find(exp.AggFunc):
            kode_m = next((metrik[b] for b in _bentuk_agregat(inti, dialect) if b in metrik), None)
            if kode_m is None or kode_m in isian["metrik"]:
                return None
            isian["metrik"].append(kode_m)
            alias_metrik_model[e.alias_or_name.lower()] = kode_m
            continue
        if isinstance(inti, exp.Column) and inti.name.lower() in dimensi:
            isian["dimensi"].append(dimensi[inti.name.lower()])
        elif isinstance(inti, (exp.Year, exp.Extract)) or (isinstance(inti, exp.Anonymous)
                                                          and str(inti.this).lower() in {"year", "month"}):
            bagian = (str(inti.this).lower() if isinstance(inti, (exp.Extract, exp.Anonymous)) else "year")
            if bagian not in {"year", "month"}:
                return None
            isian["dimensi"].append("tahun" if bagian == "year" else "bulan")
        elif isinstance(inti, exp.Month):
            isian["dimensi"].append("bulan")
        else:
            return None
        if inti.sql(dialect=dialect).lower() not in kelompok:
            return None  # kolom non-agregat tanpa GROUP BY: bukan bentuk rekap
    if not isian["metrik"] or len(kelompok) != len(isian["dimensi"]):
        return None
    order = pohon.args.get("order")
    if order:
        pertama = order.expressions[0]
        inti = pertama.this
        kode_urut = alias_metrik_model.get(inti.name.lower()) if isinstance(inti, exp.Column) else None
        if kode_urut is None and inti.find(exp.AggFunc):
            kode_urut = next((metrik[b] for b in _bentuk_agregat(inti, dialect) if b in metrik), None)
        if kode_urut:
            isian.update(urut=kode_urut, menurun=bool(pertama.args.get("desc")))
        elif not all(o.this.sql(dialect=dialect).lower() in kelompok or (isinstance(o.this, exp.Column) and
                     o.this.name.lower() in {"tahun", "bulan"}) for o in order.expressions):
            return None
    limit = pohon.args.get("limit")
    if limit is not None:
        n = limit.expression
        if not (isinstance(n, exp.Literal) and n.is_int and "urut" in isian):
            return None
        isian["batas"] = int(n.this)
    return isian


def _bisa_disusun(pohon: exp.Select, ds: dict, dialect: str) -> bool:
    from app.services.katalog_runtime import _bentuk_setara, _konjungsi, _ternormalisasi
    fisik = ds.get("kolom_fisik") or {}
    tanggal = str(_kolom_fisik(ds["kolom_tanggal"], ds)).lower() if ds.get("kolom_tanggal") else None
    dimensi = {str(_kolom_fisik(d, ds)).lower() for d in _dimensi_dataset(ds).values()}
    where = pohon.args.get("where")
    konjungsi = list(_konjungsi(where.this)) if where else []
    sisa = list(konjungsi)
    for f in ds.get("filter_wajib") or []:
        setara = _bentuk_setara(f, fisik.get(f["kolom"], f["kolom"]), dialect)
        cocok = [k for k in sisa if _ternormalisasi(k, dialect) in setara]
        if not cocok:
            return False  # populasi lain (mis. yang dibatalkan): bukan dataset ini
        sisa.remove(cocok[0])

    def nama_kolom(node):
        return {(c.name or "").lower() for c in node.find_all(exp.Column)}

    for k in sisa:
        if isinstance(k, (exp.GTE, exp.GT, exp.LT, exp.LTE)):
            kiri = k.this.this if isinstance(k.this, exp.Cast) else k.this
            if not (isinstance(kiri, exp.Column) and kiri.name.lower() == tanggal and not nama_kolom(k.expression)):
                return False
        elif isinstance(k, exp.Between):
            if not (isinstance(k.this, exp.Column) and k.this.name.lower() == tanggal
                    and not nama_kolom(k.args["low"]) and not nama_kolom(k.args["high"])):
                return False
        elif isinstance(k, (exp.EQ, exp.In)):
            kiri = k.this
            kanan = [k.expression] if isinstance(k, exp.EQ) else k.expressions
            if not (isinstance(kiri, exp.Column) and kiri.name.lower() in dimensi
                    and kanan and all(isinstance(v, exp.Literal) for v in kanan)):
                return False
        else:
            return False

    pilih = {e.alias_or_name.lower(): (e.this if isinstance(e, exp.Alias) else e) for e in pohon.expressions}
    # Tiap kolom agregat harus satu metrik katalog utuh. Rasio antar-metrik atau agregat lain (AVG, MAX) tidak bisa
    # ditulis penyusun; menolaknya memaksa tanya_katalog yang membuang kolom itu dari jawaban (rancangan bagian 26).
    bentuk_metrik = _bentuk_metrik(ds, dialect)
    if any(inti.find(exp.AggFunc) and not _bentuk_agregat(inti, dialect) & bentuk_metrik.keys()
           for inti in pilih.values()):
        return False
    group = pohon.args.get("group")
    for g in (group.expressions if group else []):
        if isinstance(g, exp.Literal) and g.is_int and 0 < int(g.this) <= len(pohon.expressions):
            e = pohon.expressions[int(g.this) - 1]
            g = e.this if isinstance(e, exp.Alias) else e
        elif isinstance(g, exp.Column) and not g.table and g.name.lower() in pilih and g.name.lower() not in dimensi:
            g = pilih[g.name.lower()]
        kolom = nama_kolom(g)
        if isinstance(g, exp.Column):
            if g.name.lower() not in dimensi:
                return False
        elif kolom != {tanggal}:
            return False  # pengelompokan selain bagian waktu dari kolom tanggal dataset
    return True


def skema_argumen(katalog: dict | None) -> dict:
    """Skema argumen yang dikirim ke model: semua nama berupa pilihan tertutup dari katalog role ini.

    Asap #1339 kasus 45: dengan nama teks bebas model menulis 'penjualan unit' dan 'omzet' dan ditolak lima kali.
    Pilihan per permintaan membuat nama di luar katalog tidak bisa ditulis. Rentang tanggal hanya lewat `periode`
    (dari/sampai tidak ditawarkan), jadi rentang biasa dan perbandingan tidak bisa diisi bersamaan. Kecocokan
    dataset-metrik tetap diperiksa `susun_sql`.
    """
    katalog = katalog or {}
    dimensi = sorted({n for ds in katalog.values() for n in _dimensi_dataset(ds).values()} | set(WAKTU))
    metrik = sorted({m["kode"] for ds in katalog.values() for m in ds.get("metrik") or []})
    tanda = sorted({str(f["kolom"]) for ds in katalog.values() for f in ds.get("filter_wajib") or []
                    if f.get("operator") == "bukan_benar"})
    skema = TanyaKatalogArgs.model_json_schema()
    prop = skema["properties"]
    for kunci in ("dari", "sampai"):
        prop.pop(kunci, None)
    prop["dataset"]["enum"] = sorted(katalog)
    prop["metrik"]["items"] = {"type": "string", "enum": metrik}
    prop["dimensi"]["items"] = {"type": "string", "enum": dimensi}
    prop["urut"] = {"type": "string", "enum": sorted(set(metrik) | set(dimensi)),
                    "description": prop["urut"].get("description", "")}
    prop["periode"]["description"] = (
        "Periode. Satu item = satu periode, mis. {\"tahun\": 2025} atau {\"tahun\": 2024, \"bulan\": 1}; rentang "
        "lain {\"dari\": \"2025-03-15\", \"sampai_tanggal\": \"2025-04-14\"} (tanggal akhir ikut dihitung). "
        "Beberapa item = periode yang dibandingkan (mis. Januari 2024 dan Januari 2025).")
    skema["$defs"]["PeriodeKatalog"]["properties"].pop("sampai", None)  # batas eksklusif hanya diisi aplikasi
    if tanda:
        prop["kebalikan"]["items"] = {"type": "string", "enum": tanda}
    else:
        prop.pop("kebalikan", None)
    skema["$defs"]["FilterKatalog"]["properties"]["dimensi"]["enum"] = [d for d in dimensi if d not in WAKTU]
    return skema


def buat_tool(katalog: dict | None = None):
    """Tool untuk didaftarkan ke agen. Eksekusinya dialihkan registry ke run_sql (`ke_run_sql`)."""
    from vanna.core.tool import Tool, ToolResult

    skema = skema_argumen(katalog)

    class ArgumenKatalog(TanyaKatalogArgs):
        @classmethod
        def model_json_schema(cls, *a, **kw):
            return skema

    class TanyaKatalogTool(Tool[TanyaKatalogArgs]):
        @property
        def name(self):
            return NAMA_TOOL

        @property
        def description(self):
            return DESKRIPSI

        def get_args_schema(self):
            return ArgumenKatalog

        async def execute(self, context, args):  # hanya tercapai bila registry tidak mengalihkan
            alasan = "tanya_katalog tidak tersedia pada permintaan ini; pakai run_sql."
            return ToolResult(success=False, error=alasan, result_for_llm=alasan)

    return TanyaKatalogTool()


ARAHAN_PROMPT = (
    "- Pertanyaan angka yang seluruhnya tercakup SATU dataset di atas (metrik katalog, dimensi dataset/tahun/bulan, "
    "periode, filter sama-dengan pada dimensi): panggil tanya_katalog, jangan menulis SQL. Selain itu pakai run_sql.\n"
)


def aktif(katalog: dict | None) -> bool:
    """Tool hanya ditawarkan bila flag nyala dan katalog runtime untuk permintaan ini tidak kosong."""
    from app.core.config import settings
    return bool(settings.katalog_tanya_enabled and katalog)


def arahan_prompt(katalog: dict | None) -> str:
    return ARAHAN_PROMPT if aktif(katalog) else ""


def buka_run_sql(timing: dict) -> None:
    """Pintu keluar: run_sql yang ditahan jalur katalog (`jalur_katalog.saring_skema`) ditawarkan lagi."""
    daftar = timing.get("_daftar_alat")
    if daftar is not None and daftar.buka():
        timing["run_sql_dibuka"] = 1


def alihkan(tool_call, katalog: dict | None, timing: dict, ToolResult, spec: dict | None = None):
    """Badan pengalihan di registry: (tool_call run_sql, None) atau (tool_call, ToolResult penolakan)."""
    from app.services.database_source import current_dialect
    if not aktif(katalog):
        baru, alasan = None, "tanya_katalog tidak aktif pada permintaan ini; pakai run_sql."
    else:
        catatan: list[str] = []
        jejak: dict = {}
        baru, alasan = ke_run_sql(tool_call, katalog, current_dialect(), spec, catatan, jejak)
        if baru is not None:
            from app.services import jawaban_katalog  # jawaban disusun dari isian ini, tanpa model kedua
            jawaban_katalog.catat(timing, baru.arguments["sql"], jejak["args"], katalog)
        if catatan:
            timing.setdefault("tanya_katalog_dilengkapi", []).append(catatan)
        if alasan and not alasan.startswith(_ARGUMEN_TIDAK_VALID):
            timing["_tanya_katalog_di_luar"] = True  # pintu keluar: SQL bebas diizinkan untuk permintaan ini
            buka_run_sql(timing)
    if alasan:
        timing.setdefault("tool_rejections", []).append({"tool": NAMA_TOOL, "reason": alasan[:600], "kind": "tool"})
        timing["_penolakan_tertunda"] = True
        return tool_call, ToolResult(success=False, error=alasan, result_for_llm=alasan,
                                     metadata={"sql_executed": False})
    timing["tanya_katalog"] = int(timing.get("tanya_katalog") or 0) + 1
    return baru, None
