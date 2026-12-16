"""Pembangun filter dasar untuk semua daftar log admin (aktivitas, LLM, SQL, tindakan admin).

Hanya menyusun klausa WHERE dan parameter $n; input pengguna tidak pernah disisipkan ke teks SQL. Nomor parameter
berlanjut dari `next_idx` agar pemanggil bisa menambah filter miliknya sendiri.

`q_ekstra` diisi ekspresi SQL konstanta dari kode saja (disisipkan ke teks SQL), tidak pernah input pengguna.

Pencarian `q` punya dua bentuk. Bentuk lama (`q_ekstra`) satu `OR` lintas kolom dan tabel; planner tidak bisa memakai
indeks untuk `OR` seperti itu, jadi seluruh baris dipindai. Bentuk `IndeksQ` memecahnya per cabang menjadi kumpulan id
log (`kunci = ANY(ARRAY(... UNION ...))`): tiap cabang hanya menyentuh satu tabel, sehingga `prompt_text` memakai indeks
trigram (migrasi 062). Hasilnya sama dengan bentuk lama karena `q` tidak pernah kosong: `COALESCE(x, '') ILIKE '%q%'` dan
`x ILIKE '%q%'` sama-sama salah untuk NULL. Bentuk lama tetap ada karena kueri lama di tes kesetaraan memakainya sebagai
pembanding.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass
class FilterSql:
    where: list[str]
    params: list
    next_idx: int


@dataclass(frozen=True)
class IndeksQ:
    """Pencarian `q` per cabang. Semua teks SQL di sini konstanta dari kode, tidak pernah input pengguna.

    `kunci`: kolom id log di kueri pemanggil (`al.id`, atau `a.audit_id` di tab anak).
    `ekstra_log`: ekspresi tingkat log (alias `al`) yang ikut dicari; `gabung_log` bila ekspresinya butuh JOIN.
    `ekstra_anak`: kolom baris anak (alias `a`) yang ikut dicari, digabung dengan `OR` terhadap `kunci`.
    """
    kunci: str
    ekstra_log: Sequence[str] = ()
    gabung_log: str = ""
    ekstra_anak: Sequence[str] = ()


def _klausa_indeks_q(indeks: IndeksQ, alias: str, user_alias: str, n: int) -> str:
    cabang = [
        f"SELECT {alias}.id FROM audit_logs {alias} WHERE {alias}.prompt_text ILIKE ${n}",
        f"SELECT {alias}.id FROM audit_logs {alias} WHERE {alias}.branch_code ILIKE ${n}",
        f"SELECT {alias}.id FROM audit_logs {alias} JOIN users {user_alias} ON {user_alias}.id = {alias}.user_id "
        f"WHERE {user_alias}.username ILIKE ${n}",
    ]
    gabung = f"{indeks.gabung_log} " if indeks.gabung_log else ""
    cabang += [f"SELECT {alias}.id FROM audit_logs {alias} {gabung}WHERE {ekspresi} ILIKE ${n}"
               for ekspresi in indeks.ekstra_log]
    klausa = f"{indeks.kunci} = ANY(ARRAY({' UNION '.join(cabang)}))"
    if indeks.ekstra_anak:
        klausa = "(" + " OR ".join([klausa, *(f"{kolom} ILIKE ${n}" for kolom in indeks.ekstra_anak)]) + ")"
    return klausa


def escape_like(nilai: str) -> str:
    # escape wildcard LIKE agar %/_ dari user tidak mengubah semantik pencarian
    return nilai.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def susun_filter_dasar(pool, *, alias: str, user_alias: str, company_code, branch_codes, branch_code,
                             bounds, parsed_from, parsed_to, q: str | None,
                             q_ekstra: Sequence[str] = (), indeks_q: IndeksQ | None = None) -> FilterSql:
    if indeks_q is not None and q_ekstra:
        raise ValueError("q_ekstra dan indeks_q tidak boleh dipakai bersamaan")
    where: list[str] = []
    params: list = []
    idx = 1

    if company_code or branch_codes is not None:
        from app.services.admin_report_scope import resolve_branches
        selected = await resolve_branches(pool, company_code, branch_codes, branch_code)
        where.append(f"{alias}.branch_code = ANY(${idx}::text[])")
        params.append(selected)
        idx += 1
    elif branch_code:
        where.append(f"{alias}.branch_code = ${idx}")
        params.append(branch_code)
        idx += 1

    if q and indeks_q is not None:
        where.append(_klausa_indeks_q(indeks_q, alias, user_alias, idx))
        params.append(f"%{escape_like(q)}%")
        idx += 1
    elif q:
        kolom = [f"{user_alias}.username", f"{alias}.branch_code", f"COALESCE({alias}.prompt_text, '')", *q_ekstra]
        where.append("(" + " OR ".join(f"{k} ILIKE ${idx}" for k in kolom) + ")")
        params.append(f"%{escape_like(q)}%")
        idx += 1

    if bounds:
        start, end = bounds
        if start:
            where.append(f"{alias}.created_at >= ${idx}::timestamptz")
            params.append(start)
            idx += 1
        where.append(f"{alias}.created_at < ${idx}::timestamptz")
        params.append(end)
        idx += 1
    else:
        if parsed_from:
            where.append(f"{alias}.created_at >= ${idx}::date::timestamp AT TIME ZONE 'Asia/Jakarta'")
            params.append(parsed_from)
            idx += 1
        if parsed_to:
            where.append(f"{alias}.created_at < (${idx}::date + interval '1 day') AT TIME ZONE 'Asia/Jakarta'")
            params.append(parsed_to)
            idx += 1

    return FilterSql(where=where, params=params, next_idx=idx)
