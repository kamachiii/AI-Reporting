"""Pembangun filter dasar untuk semua daftar log admin (aktivitas, LLM, SQL, tindakan admin).

Hanya menyusun klausa WHERE dan parameter $n; input pengguna tidak pernah disisipkan ke teks SQL. Nomor parameter
berlanjut dari `next_idx` agar pemanggil bisa menambah filter miliknya sendiri.

`q_ekstra` diisi ekspresi SQL konstanta dari kode saja (disisipkan ke teks SQL), tidak pernah input pengguna.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass
class FilterSql:
    where: list[str]
    params: list
    next_idx: int


def escape_like(nilai: str) -> str:
    # escape wildcard LIKE agar %/_ dari user tidak mengubah semantik pencarian
    return nilai.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


_escape_like = escape_like


async def susun_filter_dasar(pool, *, alias: str, user_alias: str, company_code, branch_codes, branch_code,
                             bounds, parsed_from, parsed_to, q: str | None,
                             q_ekstra: Sequence[str] = ()) -> FilterSql:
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

    if q:
        kolom = [f"{user_alias}.username", f"{alias}.branch_code", f"COALESCE({alias}.prompt_text, '')", *q_ekstra]
        where.append("(" + " OR ".join(f"{k} ILIKE ${idx}" for k in kolom) + ")")
        params.append(f"%{_escape_like(q)}%")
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
