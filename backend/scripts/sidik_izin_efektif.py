"""Sidik izin efektif per role x sumber (GET-only, tanpa mutasi).

Dipakai sebelum/sesudah mengaktifkan mode kategori supaya perubahan akses
terukur, bukan diklaim. Hasil ditulis ke JSON di scratch.
"""
import asyncio
import json
import sys
from pathlib import Path

import asyncpg

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from app.core.config import settings
from app.services.kategori_pohon import skema_tabel_sumber
from app.services.kategori_grant import izin_efektif_sumber
from app.services.role_guard import ambil_izin_role

SUMBER = {17: "TST_01", 20: "TST_02", 23: "TST_03",
          24: "LCL_01", 43: "LCL_CH_01", 44: "LCL_CH_02"}


async def main(keluaran: str) -> None:
    conn = await asyncpg.connect(
        user=settings.core_db_user, password=settings.core_db_password,
        host=settings.core_db_host, port=settings.core_db_port,
        database=settings.core_db_name)
    roles = [r["role"] for r in await conn.fetch(
        "SELECT role FROM role_registry WHERE is_active = TRUE ORDER BY role")]
    hasil = {}
    for sumber, cabang in SUMBER.items():
        skema = await skema_tabel_sumber(conn, sumber)
        per_sumber = {"tabel_skema": len(skema), "role": {}}
        for role in roles:
            izin_lama = await ambil_izin_role(conn, role, sumber)
            entri = {"lama": None, "efektif": None, "galat": None}
            if izin_lama is not None:
                entri["lama"] = {
                    "mode": izin_lama.get("permission_mode"),
                    "allowed": len(izin_lama.get("allowed_tables") or []),
                    "denied_columns": len(izin_lama.get("denied_columns") or []),
                }
            try:
                efektif = await izin_efektif_sumber(
                    conn, role=role, db_connection_id=sumber, branch_code=cabang,
                    izin_lama=izin_lama, nama_tabel_skema=skema)
                daftar = efektif.get("allowed_tables") or [] if efektif else []
                aktual = [t for t in daftar if t.lower() in {k.lower() for k in skema}]
                entri["efektif"] = None if efektif is None else {
                    "allowed": len(daftar),
                    "allowed_ada_di_skema": len(aktual),
                    "denied_columns": len(efektif.get("denied_columns") or []),
                    "mode_cabang": efektif.get("allowed_branches_mode"),
                }
            except Exception as error:
                entri["galat"] = type(error).__name__
            per_sumber["role"][role] = entri
        hasil[str(sumber)] = per_sumber
    await conn.close()
    with open(keluaran, "w", encoding="utf-8") as berkas:
        json.dump(hasil, berkas, ensure_ascii=False, indent=1)
    for sumber, data in hasil.items():
        print(f"sumber {sumber}: {data['tabel_skema']} tabel skema")
        for role, entri in data["role"].items():
            print(f"  {role:22s} lama={entri['lama']} efektif={entri['efektif']} galat={entri['galat']}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "izin_sebelum.json"))