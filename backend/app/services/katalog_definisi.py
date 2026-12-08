"""Validasi dan penyusunan definisi katalog data (dataset, metrik) secara murni.

Tidak menyentuh database. Masukan katalog berbentuk {nama_lower: {"nama", "tipe", "kolom"}}
dari `kategori_pohon.katalog_tabel_sumber`. Semua definisi divalidasi parser SQL (sqlglot)
terhadap katalog skema sumber, sehingga yang tersimpan hanya bentuk terstruktur yang aman:

- sumber dataset: FROM satu tabel/view + JOIN INNER/LEFT dengan kondisi kolom = kolom/literal,
  tanpa subquery, fungsi, WHERE, GROUP BY, dan sejenisnya;
- kolom dataset: semua kolom tabel sumber, diberi nama keluaran unik
  (kolom tabel utama apa adanya, bentrok pada tabel gabungan diberi awalan alias);
- filter wajib, dimensi, kolom tanggal, dan ekspresi metrik merujuk nama kolom dataset;
- ekspresi metrik: satu ekspresi agregat dari fungsi yang diizinkan, tanpa subquery/window.

SQL yang disusun tetap melewati verifier keamanan yang sama ketika dijalankan (fase 4).
"""
from __future__ import annotations

import re
from typing import Any

import sqlglot
from sqlglot import exp

from app.services.dialek import dari_sqlglot
from app.services.galat_domain import PermintaanDitolak

POLA_KODE = re.compile(r"^[a-z][a-z0-9_]{1,59}$")
SATUAN = ("rupiah", "unit", "dokumen", "persen", "hari", "lainnya")
OPERATOR_FILTER = ("=", "<>", "in", "not_in", "is_null", "is_not_null", "bukan_benar")
MAKS_FILTER = 20
MAKS_DIMENSI = 40
MAKS_NILAI_IN = 100
MAKS_SINONIM = 20
ALIAS_DATASET = "ds"

# Fungsi skalar yang boleh muncul di ekspresi metrik selain agregat.
_FUNGSI_SKALAR = (exp.Coalesce, exp.Nullif, exp.Round, exp.Abs, exp.Cast, exp.TryCast,
                  exp.Case, exp.If, exp.Greatest, exp.Least)
_AGREGAT = (exp.Sum, exp.Count, exp.Avg, exp.Min, exp.Max)
_SIMPUL_BOLEH = (
    exp.Column, exp.Identifier, exp.Literal, exp.Boolean, exp.Null, exp.Star, exp.Distinct,
    exp.Paren, exp.Neg, exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod,
    exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.And, exp.Or, exp.Not, exp.Is,
    exp.In, exp.Between, exp.DataType, exp.DataTypeParam, exp.Var, exp.Tuple,
) + _AGREGAT + _FUNGSI_SKALAR


class DefinisiTidakValid(PermintaanDitolak, ValueError):
    """Definisi katalog ditolak; pesannya aman ditampilkan ke admin sistem."""


def normalisasi_kode(teks: str) -> str:
    kode = re.sub(r"[^a-z0-9_]+", "_", (teks or "").strip().lower()).strip("_")
    if kode and not kode[0].isalpha():
        kode = f"d_{kode}"
    return kode[:60]


def periksa_kode(kode: str, label: str) -> str:
    kode = (kode or "").strip()
    if not POLA_KODE.match(kode):
        raise DefinisiTidakValid(
            f"Kode {label} harus huruf kecil/angka/garis bawah, diawali huruf, 2-60 karakter.")
    return kode


def _info_tabel(katalog: dict, nama: str) -> dict | None:
    return katalog.get(nama.lower())


def _parse(sql: str, dialect: str, pesan: str) -> exp.Expression:
    try:
        hasil = sqlglot.parse(sql, read=dialect)
    except sqlglot.errors.ParseError as e:
        raise DefinisiTidakValid(f"{pesan}: {str(e).splitlines()[0][:160]}") from None
    if len(hasil) != 1 or hasil[0] is None:
        raise DefinisiTidakValid(f"{pesan}: harus tepat satu pernyataan.")
    return hasil[0]


def _nama_tabel(t: exp.Table) -> str:
    return ".".join(p for p in (t.args.get("db") and t.db, t.name) if p)


def periksa_sumber(sumber_sql_from: str, katalog: dict, dialect: str) -> dict:
    """Validasi FROM/JOIN dataset. Hasil: {"tabel": [{alias, nama}], "sql": teks ternormalisasi}."""
    teks = (sumber_sql_from or "").strip().rstrip(";").strip()
    if not teks:
        raise DefinisiTidakValid("Sumber dataset (FROM/JOIN) wajib diisi.")
    if re.match(r"(?i)^from\b", teks):
        teks = teks[4:].strip()
    if ";" in teks or "--" in teks or "/*" in teks:
        raise DefinisiTidakValid("Sumber dataset tidak boleh memuat titik koma atau komentar.")
    pohon = _parse(f"SELECT 1 FROM {teks}", dialect, "Sumber dataset tidak dapat dibaca")
    if not isinstance(pohon, exp.Select):
        raise DefinisiTidakValid("Sumber dataset harus berupa daftar FROM/JOIN.")
    lebih = [k for k, v in pohon.args.items()
             if v and k not in {"expressions", "from_", "joins", "kind"}]
    if lebih:
        raise DefinisiTidakValid(
            "Sumber dataset hanya boleh FROM dan JOIN; filter ditulis di bagian filter wajib "
            f"(ditemukan: {', '.join(sorted(lebih))}).")
    if any(pohon.find_all(exp.Subquery, exp.Union, exp.CTE, exp.Lateral, exp.Unnest)):
        raise DefinisiTidakValid("Sumber dataset tidak boleh memuat subquery, UNION, CTE, atau LATERAL.")

    sumber = [pohon.args["from_"].this] + [j.this for j in pohon.args.get("joins") or []]
    tabel: list[dict] = []
    alias_dipakai: set[str] = set()
    for node in sumber:
        if not isinstance(node, exp.Table):
            raise DefinisiTidakValid("Setiap sumber dataset harus berupa nama tabel atau view.")
        if node.args.get("catalog"):
            raise DefinisiTidakValid("Nama sumber dengan katalog/database lain tidak didukung.")
        nama = _nama_tabel(node)
        info = _info_tabel(katalog, nama) or _info_tabel(katalog, node.name)
        if info is None:
            raise DefinisiTidakValid(f"Tabel/view '{nama}' tidak ada di katalog skema sumber ini.")
        alias = (node.alias or node.name).lower()
        if alias in alias_dipakai:
            raise DefinisiTidakValid(f"Alias '{alias}' dipakai lebih dari sekali; beri alias berbeda.")
        alias_dipakai.add(alias)
        # `rujukan` = alias/nama persis seperti ditulis; dialek peka huruf (ClickHouse) menolak kualifikasi
        # berhuruf kecil untuk tabel seperti `UntT_Penjualan`.
        tabel.append({"alias": alias, "rujukan": node.alias or node.name, "nama": info["nama"],
                      "kolom": list(info["kolom"])})

    for join in pohon.args.get("joins") or []:
        sisi = (join.args.get("side") or "").upper()
        jenis = (join.args.get("kind") or "").upper()
        if sisi not in {"", "LEFT"} or jenis not in {"", "INNER"}:
            raise DefinisiTidakValid("Hanya INNER JOIN dan LEFT JOIN yang diizinkan.")
        if join.args.get("using"):
            raise DefinisiTidakValid("JOIN ... USING tidak didukung; tulis kondisi ON eksplisit.")
        kondisi = join.args.get("on")
        if kondisi is None:
            raise DefinisiTidakValid("Setiap JOIN wajib memiliki kondisi ON.")
        _periksa_kondisi_join(kondisi, tabel)
    return {"tabel": tabel, "sql": teks}


def _resolusi_kolom_sumber(kolom: exp.Column, tabel: list[dict]) -> tuple[dict, str]:
    nama = kolom.name.lower()
    if kolom.table:
        alias = kolom.table.lower()
        cocok = [t for t in tabel if t["alias"] == alias]
        if not cocok:
            raise DefinisiTidakValid(f"Alias '{kolom.table}' pada '{kolom.sql()}' tidak dikenal.")
    else:
        cocok = [t for t in tabel if nama in {c.lower() for c in t["kolom"]}]
        if len(cocok) > 1:
            raise DefinisiTidakValid(f"Kolom '{kolom.name}' ambigu; tulis dengan alias tabel.")
    t = cocok[0] if cocok else None
    asli = next((c for c in (t or {}).get("kolom", []) if c.lower() == nama), None)
    if t is None or asli is None:
        raise DefinisiTidakValid(f"Kolom '{kolom.sql()}' tidak ada di tabel sumber.")
    return t, asli


def _periksa_kondisi_join(kondisi: exp.Expression, tabel: list[dict]) -> None:
    if isinstance(kondisi, exp.Paren):
        return _periksa_kondisi_join(kondisi.this, tabel)
    if isinstance(kondisi, exp.And):
        _periksa_kondisi_join(kondisi.left, tabel)
        _periksa_kondisi_join(kondisi.right, tabel)
        return
    if not isinstance(kondisi, exp.EQ):
        raise DefinisiTidakValid("Kondisi JOIN hanya boleh perbandingan '=' yang digabung AND.")
    sisi = [kondisi.left, kondisi.right]
    if not any(isinstance(s, exp.Column) for s in sisi):
        raise DefinisiTidakValid("Kondisi JOIN harus menyebut kolom.")
    for s in sisi:
        if isinstance(s, exp.Column):
            _resolusi_kolom_sumber(s, tabel)
        elif not isinstance(s, (exp.Literal, exp.Boolean)):
            raise DefinisiTidakValid("Kondisi JOIN hanya boleh kolom atau nilai tetap.")


def kolom_dataset(sumber: dict) -> list[dict]:
    """Kolom keluaran dataset: [{nama, alias, kolom, tabel}] dengan nama unik (huruf kecil)."""
    hasil: list[dict] = []
    dipakai: set[str] = set()
    for urutan, t in enumerate(sumber["tabel"]):
        for kolom in t["kolom"]:
            nama = kolom.lower()
            if nama in dipakai:
                nama = f"{t['alias']}_{kolom.lower()}"
            if urutan and nama in dipakai:
                continue
            dipakai.add(nama)
            hasil.append({"nama": nama, "alias": t["alias"], "rujukan": t.get("rujukan", t["alias"]),
                          "kolom": kolom, "tabel": t["nama"]})
    return hasil


def _nama_kolom_dataset(ref: Any, kolom: list[dict], label: str) -> str:
    nama = str(ref or "").strip().lower()
    if not nama:
        raise DefinisiTidakValid(f"{label}: nama kolom wajib diisi.")
    if nama not in {k["nama"] for k in kolom}:
        raise DefinisiTidakValid(f"{label}: kolom '{ref}' tidak ada di dataset.")
    return nama


def _nilai_literal(nilai: Any, label: str):
    if isinstance(nilai, bool) or nilai is None or isinstance(nilai, (int, float)):
        return nilai
    if isinstance(nilai, str) and len(nilai) <= 200:
        return nilai
    raise DefinisiTidakValid(f"{label}: nilai harus teks (maks 200), angka, atau benar/salah.")


def periksa_filter(filter_wajib: Any, kolom: list[dict]) -> list[dict]:
    if not isinstance(filter_wajib, list):
        raise DefinisiTidakValid("Filter wajib harus berupa daftar.")
    if len(filter_wajib) > MAKS_FILTER:
        raise DefinisiTidakValid(f"Filter wajib maksimal {MAKS_FILTER}.")
    hasil = []
    for i, f in enumerate(filter_wajib, 1):
        label = f"Filter ke-{i}"
        if not isinstance(f, dict):
            raise DefinisiTidakValid(f"{label} tidak valid.")
        op = str(f.get("operator") or "").strip().lower()
        if op not in OPERATOR_FILTER:
            raise DefinisiTidakValid(f"{label}: operator '{f.get('operator')}' tidak dikenal.")
        baris = {"kolom": _nama_kolom_dataset(f.get("kolom"), kolom, label), "operator": op}
        if op in {"in", "not_in"}:
            nilai = f.get("nilai")
            if not isinstance(nilai, list) or not 1 <= len(nilai) <= MAKS_NILAI_IN:
                raise DefinisiTidakValid(f"{label}: daftar nilai berisi 1-{MAKS_NILAI_IN} item.")
            baris["nilai"] = [_nilai_literal(v, label) for v in nilai]
            if any(v is None for v in baris["nilai"]):
                raise DefinisiTidakValid(f"{label}: gunakan operator is_null untuk NULL.")
        elif op in {"=", "<>"}:
            if f.get("nilai") is None:
                raise DefinisiTidakValid(f"{label}: gunakan operator is_null/is_not_null untuk NULL.")
            baris["nilai"] = _nilai_literal(f.get("nilai"), label)
        hasil.append(baris)
    return hasil


def periksa_dimensi(dimensi: Any, kolom: list[dict]) -> list[dict]:
    if not isinstance(dimensi, list):
        raise DefinisiTidakValid("Dimensi harus berupa daftar.")
    if len(dimensi) > MAKS_DIMENSI:
        raise DefinisiTidakValid(f"Dimensi maksimal {MAKS_DIMENSI}.")
    hasil, dipakai = [], set()
    for i, d in enumerate(dimensi, 1):
        label = f"Dimensi ke-{i}"
        if not isinstance(d, dict):
            raise DefinisiTidakValid(f"{label} tidak valid.")
        nama = _nama_kolom_dataset(d.get("kolom"), kolom, label)
        if nama in dipakai:
            raise DefinisiTidakValid(f"{label}: kolom '{nama}' sudah ada.")
        dipakai.add(nama)
        teks = str(d.get("label") or "").strip()[:120] or nama
        hasil.append({"kolom": nama, "label": teks})
    return hasil


def periksa_dataset(data: dict, katalog: dict, dialect: str) -> dict:
    """Validasi penuh definisi dataset. Mengembalikan definisi ternormalisasi + kolom."""
    kode = periksa_kode(data.get("kode") or "", "dataset")
    if kode in katalog:
        raise DefinisiTidakValid(f"Kode dataset '{kode}' sama dengan nama tabel sumber; pilih kode lain.")
    nama = str(data.get("nama") or "").strip()
    if not nama or len(nama) > 160:
        raise DefinisiTidakValid("Nama dataset wajib diisi (maks 160 karakter).")
    grain = str(data.get("grain") or "").strip()
    if not grain or len(grain) > 300:
        raise DefinisiTidakValid("Grain (arti satu baris) wajib diisi (maks 300 karakter).")
    sumber = periksa_sumber(data.get("sumber_sql_from") or "", katalog, dialect)
    kolom = kolom_dataset(sumber)
    kolom_tanggal = data.get("kolom_tanggal")
    if kolom_tanggal not in (None, ""):
        kolom_tanggal = _nama_kolom_dataset(kolom_tanggal, kolom, "Kolom tanggal acuan")
    else:
        kolom_tanggal = None
    return {
        "kode": kode, "nama": nama, "grain": grain,
        "deskripsi": str(data.get("deskripsi") or "").strip()[:2000],
        "sumber_sql_from": sumber["sql"],
        "filter_wajib": periksa_filter(data.get("filter_wajib") or [], kolom),
        "kolom_tanggal": kolom_tanggal,
        "dimensi": periksa_dimensi(data.get("dimensi") or [], kolom),
        "_sumber": sumber, "_kolom": kolom,
    }


def _literal(nilai) -> exp.Expression:
    if isinstance(nilai, bool):
        return exp.Boolean(this=nilai)
    if isinstance(nilai, (int, float)):
        return exp.Literal.number(nilai)
    return exp.Literal.string(str(nilai))


def _kondisi_filter(f: dict, dialect: str) -> exp.Expression:
    kol = exp.column(f["kolom"], table=ALIAS_DATASET)
    op = f["operator"]
    if op == "=":
        return exp.EQ(this=kol, expression=_literal(f["nilai"]))
    if op == "<>":
        return exp.NEQ(this=kol, expression=_literal(f["nilai"]))
    if op in {"in", "not_in"}:
        kondisi = exp.In(this=kol, expressions=[_literal(v) for v in f["nilai"]])
        return exp.Not(this=kondisi) if op == "not_in" else kondisi
    if op == "is_null":
        return exp.Is(this=kol, expression=exp.Null())
    if op == "is_not_null":
        return exp.Not(this=exp.Is(this=kol, expression=exp.Null()))
    # bukan_benar: nilai salah ATAU kosong. Tanpa COALESCE baris NULL ikut terbuang.
    palsu = exp.Boolean(this=False) if dari_sqlglot(dialect).boolean_asli else exp.Literal.number(0)
    return exp.EQ(this=exp.Coalesce(this=kol, expressions=[palsu]), expression=palsu.copy())


def susun_sql_dataset(definisi: dict, dialect: str) -> str:
    """SQL dataset virtual: proyeksi kolom bernama unik + filter wajib, tanpa objek di tenant."""
    sumber = definisi["_sumber"]
    proyeksi = ", ".join(
        exp.alias_(exp.column(k["kolom"], table=k.get("rujukan", k["alias"])), k["nama"]).sql(dialect=dialect)
        for k in definisi["_kolom"])
    dalam = _parse(f"SELECT {proyeksi} FROM {sumber['sql']}", dialect, "Sumber dataset")
    luar = exp.select("*").from_(exp.Subquery(this=dalam, alias=exp.TableAlias(
        this=exp.to_identifier(ALIAS_DATASET))))
    for f in definisi["filter_wajib"]:
        luar = luar.where(_kondisi_filter(f, dialect), append=True)
    return luar.sql(dialect=dialect)


def _agregat_di(node: exp.Expression) -> bool:
    return any(isinstance(n, _AGREGAT) for n in node.walk())


def periksa_metrik(data: dict, kolom: list[dict], dialect: str) -> dict:
    """Validasi metrik di atas kolom dataset. Mengembalikan definisi ternormalisasi."""
    kode = periksa_kode(data.get("kode") or "", "metrik")
    nama = str(data.get("nama") or "").strip()
    if not nama or len(nama) > 160:
        raise DefinisiTidakValid("Nama metrik wajib diisi (maks 160 karakter).")
    satuan = str(data.get("satuan") or "").strip().lower()
    if satuan not in SATUAN:
        raise DefinisiTidakValid(f"Satuan harus salah satu dari: {', '.join(SATUAN)}.")
    if not isinstance(data.get("aditif"), bool):
        raise DefinisiTidakValid("Sifat aditif wajib dipilih (ya/tidak).")
    aditif = data["aditif"]
    teks = str(data.get("ekspresi") or "").strip().rstrip(";")
    if not teks or len(teks) > 2000:
        raise DefinisiTidakValid("Ekspresi metrik wajib diisi (maks 2000 karakter).")
    if ";" in teks or "--" in teks or "/*" in teks:
        raise DefinisiTidakValid("Ekspresi metrik tidak boleh memuat titik koma atau komentar.")
    pohon = _parse(f"SELECT {teks} FROM {ALIAS_DATASET}", dialect, "Ekspresi metrik tidak dapat dibaca")
    if not isinstance(pohon, exp.Select) or len(pohon.expressions) != 1:
        raise DefinisiTidakValid("Ekspresi metrik harus tepat satu ekspresi.")
    lebih = [k for k, v in pohon.args.items() if v and k not in {"expressions", "from_", "kind"}]
    if lebih:
        raise DefinisiTidakValid("Ekspresi metrik tidak boleh memuat klausa SQL lain.")
    ekspresi = pohon.expressions[0]
    if isinstance(ekspresi, exp.Alias):
        raise DefinisiTidakValid("Ekspresi metrik tidak memakai alias; nama keluaran memakai kode metrik.")
    for n in ekspresi.walk():
        if isinstance(n, (exp.Subquery, exp.Select, exp.Window)):
            raise DefinisiTidakValid("Ekspresi metrik tidak boleh memuat subquery atau fungsi jendela.")
        if not isinstance(n, _SIMPUL_BOLEH):
            raise DefinisiTidakValid(
                f"Bagian '{n.sql(dialect=dialect)[:60]}' tidak diizinkan di ekspresi metrik.")
    if not _agregat_di(ekspresi):
        raise DefinisiTidakValid("Ekspresi metrik wajib memakai fungsi agregat (SUM, COUNT, AVG, MIN, MAX).")
    nama_kolom = {k["nama"] for k in kolom}
    for c in ekspresi.find_all(exp.Column):
        if c.table and c.table.lower() != ALIAS_DATASET:
            raise DefinisiTidakValid(f"Kolom '{c.sql()}' harus merujuk kolom dataset tanpa alias lain.")
        if c.name.lower() not in nama_kolom:
            raise DefinisiTidakValid(f"Kolom '{c.name}' tidak ada di dataset.")
        c.set("table", None)
        c.set("this", exp.to_identifier(c.name.lower()))
    for agg in ekspresi.find_all(*_AGREGAT):
        if any(isinstance(n, _AGREGAT) for n in agg.walk() if n is not agg):
            raise DefinisiTidakValid("Agregat bertingkat tidak diizinkan.")
    if aditif and not ekspresi_aditif(ekspresi):
        raise DefinisiTidakValid(
            "Ekspresi ini tidak aditif (AVG, MIN, MAX, COUNT DISTINCT, atau pembagian antar agregat); "
            "set aditif = tidak.")
    sinonim = data.get("sinonim") or []
    if not isinstance(sinonim, list) or len(sinonim) > MAKS_SINONIM:
        raise DefinisiTidakValid(f"Sinonim berupa daftar maksimal {MAKS_SINONIM}.")
    sinonim = sorted({str(s).strip().lower()[:80] for s in sinonim if str(s).strip()})
    return {
        "kode": kode, "nama": nama, "satuan": satuan, "aditif": aditif,
        "ekspresi": ekspresi.sql(dialect=dialect),
        "sinonim": sinonim,
        "deskripsi": str(data.get("deskripsi") or "").strip()[:2000],
    }


def ekspresi_aditif(ekspresi: exp.Expression) -> bool:
    """Aditif hanya bila tiap agregat SUM/COUNT non-distinct dan tidak dibagi/dikali antar agregat."""
    for agg in ekspresi.find_all(*_AGREGAT):
        if not isinstance(agg, (exp.Sum, exp.Count)):
            return False
        if agg.find(exp.Distinct):
            return False
    for op in ekspresi.find_all(exp.Div, exp.Mul, exp.Mod):
        if _agregat_di(op.left) and _agregat_di(op.right):
            return False
        if isinstance(op, (exp.Div, exp.Mod)) and _agregat_di(op.right):
            return False
    return True


def susun_sql_metrik(dataset_sql: str, metrik: dict, dialect: str) -> str:
    """Pratinjau SQL total satu metrik di atas dataset (tanpa periode/dimensi; fase 4 menambahkannya)."""
    ekspresi = _parse(f"SELECT {metrik['ekspresi']} FROM x", dialect, "Ekspresi metrik").expressions[0]
    pilih = exp.select(exp.alias_(ekspresi, metrik["kode"])).from_(
        exp.Subquery(this=_parse(dataset_sql, dialect, "SQL dataset"),
                     alias=exp.TableAlias(this=exp.to_identifier(ALIAS_DATASET))))
    return pilih.sql(dialect=dialect)
