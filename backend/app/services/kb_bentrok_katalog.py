"""Peringatan saat KB tenant disimpan: istilah glosarium yang mendefinisikan ulang metrik katalog.

Katalog adalah satu-satunya rumah definisi angka resmi. Saat katalog runtime aktif, glosarium KB yang judulnya sama
dengan nama/sinonim metrik disahkan dibuang dari prompt (`katalog_runtime.saring_kb_tercakup_katalog`). Tanpa
peringatan ini admin tidak tahu itemnya diabaikan, dan saat katalog mati dua definisi bisa berbeda (mis. glosarium
"unit entry" COUNT(nomor) lawan metrik kunjungan servis COUNT(DISTINCT nomor), 9 Des 2026). Hanya peringatan,
bukan penolakan: menghapus definisi lama adalah keputusan admin.
"""
from __future__ import annotations

import json
import re

_MAPS_TO = re.compile(r"^(.*?)\s+maps to\s+", re.IGNORECASE)


def kunci_judul(teks) -> str:
    """Pencocokan judul glosarium dengan nama/sinonim metrik: huruf kecil, spasi dirapatkan."""
    return " ".join(str(teks or "").lower().split())


def istilah_kb(kb: dict) -> list[str]:
    """Istilah yang menjadi judul glosarium saat runtime: `glossary[].istilah` dan item teks "X maps to Y"."""
    hasil = [e.get("istilah") for e in kb.get("glossary") or [] if isinstance(e, dict)]
    for item in kb.get("knowledge_items") or []:
        if isinstance(item, dict) and item.get("kind", "text") == "text":
            cocok = _MAPS_TO.match(str(item.get("content") or "").strip())
            if cocok:
                hasil.append(cocok.group(1).strip())
    return [h for h in hasil if kunci_judul(h)]


def cari_bentrok(kb: dict, metrik: list[dict]) -> list[str]:
    """Pesan peringatan per istilah KB yang sama dengan nama atau sinonim metrik disahkan."""
    peta: dict[str, str] = {}
    for m in metrik:
        label = f"'{m['nama']}' ({m['dataset']})"
        sinonim = m.get("sinonim") or []
        if isinstance(sinonim, str):
            sinonim = json.loads(sinonim or "[]")
        for nama in [m["nama"], *sinonim]:
            peta.setdefault(kunci_judul(nama), label)
    peta.pop("", None)
    pesan, terlihat = [], set()
    for istilah in istilah_kb(kb):
        kunci = kunci_judul(istilah)
        if kunci in peta and kunci not in terlihat:
            terlihat.add(kunci)
            pesan.append(f"Istilah '{istilah}' sama dengan metrik katalog {peta[kunci]}. Saat katalog aktif "
                         "item ini tidak dikirim ke AI; hapus atau samakan definisinya dengan katalog.")
    return pesan


async def bentrok_kb_tenant(pool, branch_code: str, kb: dict) -> list[str]:
    """Peringatan untuk KB cabang ini terhadap metrik disahkan pada sumber datanya (baca core DB saja)."""
    if not istilah_kb(kb):
        return []
    baris = await pool.fetch(
        "SELECT m.nama, m.sinonim, d.kode AS dataset FROM tenants t "
        "JOIN dataset d ON d.db_connection_id = t.db_connection_id AND d.aktif "
        "JOIN metrik m ON m.dataset_id = d.id AND m.aktif AND m.status = 'disahkan' "
        "WHERE t.branch_code = $1", branch_code)
    return cari_bentrok(kb, [dict(b) for b in baris])
