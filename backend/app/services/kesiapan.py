"""Status kesiapan per sumber dan domain (Fase 2.5) serta penjagaan definisi saat skema berubah (Fase 2.6).

Domain: penjualan_unit, pembelian, servis, stok. Dataset mewakili domain lewat `dataset.domain`.

- `siap`: setiap dataset aktif domain itu valid terhadap skema, tipe kolom yang dipakai tidak berubah, punya
  metrik disahkan, dan uji silangnya terisi tanpa selisih yang belum dijelaskan.
- `sebagian`: dataset ada, tetapi salah satu syarat di atas belum terpenuhi. Alasannya ditulis per dataset.
- `belum`: tidak ada dataset aktif untuk domain itu.

Bila `tenants.kesiapan_wajib` aktif, pertanyaan yang hanya menyentuh domain berstatus Belum dijawab tanpa
memanggil model ("Data servis belum dikonfigurasi admin."). Domain Sebagian tetap dijawab seperti biasa.
Status disimpan di `kesiapan_domain` beserta sidik skema dan katalog. Chat menghitung ulang hanya bila salah
satu sidik berubah.
"""
from __future__ import annotations

import json
import logging
import re
import time

import sqlglot
from sqlglot import exp

from app.services import katalog_data
from app.services import profil_data as pd
from app.services import uji_silang
from app.services.kamus_nama import kamus_nama

logger = logging.getLogger(__name__)

DOMAIN = ("penjualan_unit", "pembelian", "servis", "stok")
LABEL = {"penjualan_unit": "penjualan unit", "pembelian": "pembelian", "servis": "servis", "stok": "stok"}
# Nama domain di `request_semantics.domain_specs` -> domain kesiapan. `part` (suku cadang) di luar keempatnya.
_DOMAIN_PERTANYAAN = {"penjualan": "penjualan_unit", "pembelian": "pembelian", "servis": "servis"}
_POLA_STOK = re.compile(r"\b(?:stok|stock|persediaan|inventori|inventory)\b")
# Kata yang tidak dikenali `domain_specs` (mis. "unit terjual"). Gerbang hanya menolak bila semua domain
# pertanyaan Belum, jadi domain yang terlewat membuat pertanyaan campuran ditolak keliru. Ditambahkan di sini,
# bukan di `request_semantics`, supaya hanya gerbang kesiapan yang berubah. Lebih banyak cocok berarti lebih
# sedikit penolakan, arah yang aman.
_POLA_DOMAIN = {
    "penjualan_unit": re.compile(r"\b(?:penjualan|jual|terjual|dijual|menjual|omzet|omset|sales)\b"),
    "pembelian": re.compile(r"\b(?:pembelian|beli|dibeli|membeli|pengadaan)\b"),
    "servis": re.compile(r"\b(?:servis|service|bengkel|mekanik|teknisi|wo|work\s*orders?)\b"),
}


# ---------------------------------------------------------------- murni

def domain_pertanyaan(request_spec: dict | None, pertanyaan: str) -> list[str]:
    """Domain kesiapan yang disentuh pertanyaan, dari `request_spec["domains"]` yang disusun engine
    (`request_semantics.domain_specs`). Kosong bila tidak jelas atau menyangkut suku cadang: tidak ditahan."""
    domains = (request_spec or {}).get("domains")
    if not isinstance(domains, dict):
        domains = {}
    if "part" in domains:
        return []
    hasil = [_DOMAIN_PERTANYAAN[d] for d in domains if d in _DOMAIN_PERTANYAAN]
    teks = str(pertanyaan or "").lower()
    if _POLA_STOK.search(teks):
        # Hanya bila stok disebut: tanpa stok, pola tambahan tidak pernah membuat penolakan baru.
        hasil += [d for d, pola in _POLA_DOMAIN.items() if pola.search(teks)]
        hasil.append("stok")
    return list(dict.fromkeys(hasil))


def kolom_dipakai(data: dict, dialect: str) -> set[str]:
    """Nama kolom dataset yang dipakai definisi: tanggal acuan, filter wajib, dan ekspresi metrik aktif."""
    nama = set()
    if data.get("kolom_tanggal"):
        nama.add(str(data["kolom_tanggal"]).lower())
    nama |= {str(f.get("kolom")).lower() for f in data.get("filter_wajib") or [] if f.get("kolom")}
    for m in data.get("metrik") or []:
        if not m.get("aktif", True):
            continue
        try:
            pohon = sqlglot.parse_one(f"SELECT {m['ekspresi']}", read=dialect)
        except sqlglot.errors.ParseError:
            continue
        nama |= {c.name.lower() for c in pohon.find_all(exp.Column)}
    return nama


def sidik_tipe(data: dict, skema: dict, dialect: str) -> dict[str, str]:
    """{"Tabel.kolom": tipe snapshot} untuk kolom yang dipakai dataset."""
    kamus = kamus_nama(skema)
    peta = {k["nama"]: k for k in data.get("kolom") or []}
    hasil = {}
    for n in sorted(kolom_dipakai(data, dialect)):
        k = peta.get(n)
        if not k:
            continue
        info = kamus.info(k["tabel"]) or {}
        tipe = {str(c.get("name")): c.get("type") for c in info.get("columns") or []}
        hasil[f"{k['tabel']}.{k['kolom']}"] = str(tipe.get(k["kolom"]) or "")
    return hasil


def perubahan_tipe(lama: dict | None, baru: dict) -> list[str]:
    """Kolom yang tipenya berubah sejak sidik diterima. Kolom yang hilang ditangani validasi definisi."""
    return [f"{k}: {lama[k]} -> {baru[k]}" for k in sorted(lama or {}) if k in baru and baru[k] != lama[k]]


def nilai_dataset(d: dict) -> list[str]:
    """Alasan dataset belum memenuhi syarat Siap; kosong berarti memenuhi."""
    if d.get("galat"):
        return [f"Definisi {d['kode']} tidak valid terhadap skema saat ini: {d['galat']}"]
    alasan = []
    if d.get("perubahan_tipe"):
        alasan.append(f"Tipe kolom {d['kode']} berubah sejak diterima: {'; '.join(d['perubahan_tipe'])}")
    if not any(m.get("status") == "disahkan" and m.get("aktif", True) for m in d.get("metrik") or []):
        alasan.append(f"{d['kode']} belum punya metrik disahkan.")
    uji = [b for b in d.get("uji_silang") or [] if b.get("status") != "belum_diisi"]
    if not uji:
        alasan.append(f"{d['kode']} belum diuji silang dengan laporan resmi.")
    selisih = sorted(b["tahun"] for b in uji if b.get("status") == "selisih")
    if selisih:
        alasan.append(f"Uji silang {d['kode']} tahun {', '.join(map(str, selisih))} selisih tanpa penjelasan.")
    return alasan


def nilai_domain(dataset: list[dict]) -> tuple[str, list[str]]:
    """(status, alasan) satu domain dari dataset aktifnya."""
    aktif = [d for d in dataset if d.get("aktif", True)]
    if not aktif:
        return "belum", ["Belum ada dataset aktif untuk domain ini."]
    alasan = [a for d in aktif for a in nilai_dataset(d)]
    return ("sebagian", alasan) if alasan else ("siap", [])


def pesan_belum(domain: list[str]) -> str:
    nama = " dan ".join(LABEL[d] for d in domain)
    return f"Data {nama} belum dikonfigurasi admin, jadi pertanyaan ini belum bisa dijawab."


# ---------------------------------------------------------------- core DB

_SQL_REVISI = """
SELECT
  (SELECT md5(t.schema_config_json::text) FROM tenants t
    WHERE t.db_connection_id = $1 AND t.is_active = TRUE ORDER BY t.updated_at DESC LIMIT 1) AS revisi_skema,
  md5(coalesce((SELECT string_agg(concat_ws(':', d.id, d.versi, d.aktif, d.domain, d.sidik_tipe::text,
        (SELECT string_agg(concat_ws(',', m.id, m.status, m.aktif, m.versi), ';' ORDER BY m.id)
           FROM metrik m WHERE m.dataset_id = d.id),
        (SELECT string_agg(concat_ws(',', u.tahun, u.jumlah_pembanding, u.nominal_pembanding, u.penjelasan,
                                     u.jumlah_dataset, u.nominal_dataset), ';' ORDER BY u.tahun)
           FROM uji_silang_dataset u WHERE u.dataset_id = d.id)), '|' ORDER BY d.id)
     FROM dataset d WHERE d.db_connection_id = $1), '')) AS revisi_katalog
"""


async def revisi(core_pool, db_connection_id: int) -> tuple[str | None, str]:
    row = await core_pool.fetchrow(_SQL_REVISI, db_connection_id)
    return row["revisi_skema"], row["revisi_katalog"]


async def _dataset_domain(core_pool, db_connection_id: int, skema: dict, dialect: str) -> list[dict]:
    rows = await core_pool.fetch(
        "SELECT id, domain, sidik_tipe FROM dataset WHERE db_connection_id = $1 AND domain IS NOT NULL ORDER BY id",
        db_connection_id)
    hasil = []
    for r in rows:
        detail = await katalog_data.detail_dataset(core_pool, r["id"])
        uji = (await uji_silang.daftar(core_pool, r["id"]))["items"]
        d = {"id": r["id"], "kode": detail["kode"], "domain": r["domain"], "aktif": detail.get("aktif", True),
             "galat": detail.get("galat"), "metrik": detail.get("metrik") or [], "uji_silang": uji,
             "perubahan_tipe": []}
        if not d["galat"]:
            sekarang = sidik_tipe(detail, skema, dialect)
            lama = katalog_data._json(r["sidik_tipe"])
            d["perubahan_tipe"] = perubahan_tipe(lama, sekarang)
            # Baseline pertama, atau kolom baru dipakai (metrik baru): tambahkan tanpa menimpa tipe lama.
            gabung = {**sekarang, **(lama or {})}
            if gabung != (lama or {}):
                await core_pool.execute("UPDATE dataset SET sidik_tipe = $2::jsonb WHERE id = $1",
                                        r["id"], json.dumps(gabung))
        hasil.append(d)
    return hasil


async def hitung_sumber(core_pool, db_connection_id: int) -> list[dict]:
    """Hitung ulang keempat domain sumber ini, simpan, dan kembalikan statusnya."""
    _t, skema, _e, _d = await pd._konteks_tenant(core_pool, db_connection_id)
    _katalog, dialect = await katalog_data.konteks_sumber(core_pool, db_connection_id)
    dataset = await _dataset_domain(core_pool, db_connection_id, skema, dialect)
    revisi_skema, revisi_katalog = await revisi(core_pool, db_connection_id)
    hasil = []
    for domain in DOMAIN:
        milik = [d for d in dataset if d["domain"] == domain]
        status, alasan = nilai_domain(milik)
        await core_pool.execute(
            "INSERT INTO kesiapan_domain (db_connection_id, domain, status, alasan, dihitung_pada, revisi_skema, "
            " revisi_katalog) VALUES ($1, $2, $3, $4::jsonb, now(), $5, $6) "
            "ON CONFLICT (db_connection_id, domain) DO UPDATE SET status = EXCLUDED.status, "
            " alasan = EXCLUDED.alasan, dihitung_pada = now(), revisi_skema = EXCLUDED.revisi_skema, "
            " revisi_katalog = EXCLUDED.revisi_katalog",
            db_connection_id, domain, status, json.dumps(alasan, ensure_ascii=False), revisi_skema, revisi_katalog)
        hasil.append({"domain": domain, "label": LABEL[domain], "status": status, "alasan": alasan,
                      "dataset": [{"id": d["id"], "kode": d["kode"], "aktif": d["aktif"],
                                   "alasan": nilai_dataset(d), "perubahan_tipe": d["perubahan_tipe"]}
                                  for d in milik]})
    return hasil


async def ringkasan_sumber(core_pool, db_connection_id: int) -> dict:
    """Status terbaru (selalu dihitung ulang) beserta tenant yang memakai sumber ini dan saklar wajibnya."""
    domain = await hitung_sumber(core_pool, db_connection_id)
    tenant = await core_pool.fetch(
        "SELECT branch_code, kesiapan_wajib FROM tenants WHERE db_connection_id = $1 AND diputus_pada IS NULL "
        "ORDER BY branch_code", db_connection_id)
    return {"domain": domain, "tenant": [dict(t) for t in tenant]}


async def status_sumber(core_pool, db_connection_id: int) -> dict[str, str]:
    """Status per domain untuk chat; dihitung ulang bila skema atau katalog berubah sejak terakhir dihitung."""
    rows = await core_pool.fetch(
        "SELECT domain, status, revisi_skema, revisi_katalog FROM kesiapan_domain WHERE db_connection_id = $1",
        db_connection_id)
    sekarang = await revisi(core_pool, db_connection_id)
    if len(rows) == len(DOMAIN) and all((r["revisi_skema"], r["revisi_katalog"]) == sekarang for r in rows):
        return {r["domain"]: r["status"] for r in rows}
    return {d["domain"]: d["status"] for d in await hitung_sumber(core_pool, db_connection_id)}


async def ubah_wajib(core_pool, db_connection_id: int, branch_code: str, aktif: bool) -> None:
    hasil = await core_pool.execute(
        "UPDATE tenants SET kesiapan_wajib = $3, updated_at = CURRENT_TIMESTAMP "
        "WHERE db_connection_id = $1 AND branch_code = $2 AND diputus_pada IS NULL",
        db_connection_id, branch_code, aktif)
    if hasil.split()[-1] == "0":
        raise katalog_data.KatalogTidakAda("Tenant tidak memakai sumber ini.")


async def terima_tipe(core_pool, dataset_id: int) -> dict:
    """Admin menerima tipe kolom saat ini sebagai acuan baru setelah memeriksa definisinya."""
    data = await katalog_data.detail_dataset(core_pool, dataset_id)
    if data.get("galat"):
        raise ValueError(f"Definisi dataset tidak valid terhadap skema saat ini: {data['galat']}")
    _t, skema, _e, _d = await pd._konteks_tenant(core_pool, data["db_connection_id"])
    _k, dialect = await katalog_data.konteks_sumber(core_pool, data["db_connection_id"])
    sidik = sidik_tipe(data, skema, dialect)
    await core_pool.execute("UPDATE dataset SET sidik_tipe = $2::jsonb WHERE id = $1", dataset_id, json.dumps(sidik))
    return {"dataset_id": dataset_id, "sidik_tipe": sidik}


async def gerbang_chat(core_pool, tenant: dict, request_spec: dict | None, pertanyaan: str) -> str | None:
    """Pesan penolakan bila kesiapan wajib aktif dan semua domain pertanyaan berstatus Belum; selain itu None.

    Kegagalan menghitung status tidak menahan chat: dicatat dan pertanyaan diteruskan seperti sebelum Fase 2."""
    if not tenant.get("kesiapan_wajib"):
        return None
    domain = domain_pertanyaan(request_spec, pertanyaan)
    if not domain:
        return None
    mulai = time.monotonic()
    try:
        status = await status_sumber(core_pool, tenant["db_connection_id"])
    except (pd.ProfilTidakTersedia, ValueError, LookupError) as e:
        logger.warning("Kesiapan sumber %s gagal dihitung: %s", tenant.get("db_connection_id"), type(e).__name__)
        return None
    finally:
        logger.debug("Gerbang kesiapan %.0f ms", (time.monotonic() - mulai) * 1000)
    belum = [d for d in domain if status.get(d, "belum") == "belum"]
    return pesan_belum(belum) if len(belum) == len(domain) else None


async def jawab_belum_siap(core_pool, user: dict, branch_code: str, conversation_id, pertanyaan: str, pesan: str,
                           mulai: float, lapor=None) -> dict:
    """Jawaban tanpa model untuk domain Belum: disimpan di percakapan dan diaudit seperti jawaban lain."""
    from app.services.chat_pipeline import ambil_atau_buat_conversation, simpan_pesan, tulis_audit

    durasi = int((time.monotonic() - mulai) * 1000)
    response = {
        "source": "vanna", "confidence": "C", "sql": None, "params": [], "columns": [], "rows": [],
        "row_count": 0, "truncated": False, "is_truncated": False, "duration_ms": durasi,
        "question": pertanyaan, "ringkasan": pesan, "saran": [], "metode": "kesiapan_domain",
        "allow_explain": False, "is_comparison": False, "comparison_meta": None, "is_partial": True,
        "partial_reason": pesan, "result_quality": "domain_belum_siap",
        "verifier": {"aktif": False, "jumlah_dicek": 0, "lolos": 0, "ditolak": 0},
    }
    conv_id = await ambil_atau_buat_conversation(core_pool, user["user_id"], branch_code, pertanyaan,
                                                 conversation_id=conversation_id)
    response["conversation_id"] = conv_id
    await simpan_pesan(core_pool, conv_id, "user", pertanyaan)
    # "rejected", bukan "error": penolakan yang disengaja tidak dihitung sebagai kegagalan dan tidak membuka insiden.
    audit_id = await tulis_audit(
        core_pool, user_id=user["user_id"], branch_code=branch_code, prompt_text=pertanyaan,
        ai_json_filter={"category": "data_query", "mode": "kesiapan_domain", "result_quality": "domain_belum_siap"},
        generated_sql=None, execution_time_ms=durasi, status="rejected", error_message=pesan, atomic_id=True)
    if audit_id:
        response["query_id"] = audit_id
    await simpan_pesan(core_pool, conv_id, "assistant", json.dumps(response, ensure_ascii=False, default=str))
    if lapor:
        await lapor({"jenis": "selesai", "jawaban": response})
    return response
