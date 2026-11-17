"""Router Admin untuk analitik dashboard dan kuota AI per cabang.

Menyajikan satu laporan dashboard (aktivitas, pemakaian token, biaya, dan
kuota) dengan cakupan mengikuti wilayah admin yang memintanya.

Penetapan kuota ada di `/admin/ai-quotas`: satu jalur tulis untuk satu tabel.
Dulu ada jalur kedua di sini (`/branch-quota`) yang menulis kolom yang sama
tanpa saling tahu, sehingga perubahan bisa saling menimpa. Endpoint ringkasan
lain (`/overview`, `/timeline`, `/branch-usage`, `/usage`) juga dihapus karena
angkanya sudah ada di laporan dashboard dan tidak ada pemakainya.
"""
import logging
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.database import get_core_pool
from app.core.security import require_company_admin
from app.services.wilayah_admin import wilayah_admin

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/ai-metrics", tags=["Admin - AI Metrics"])


def _perusahaan_mengikat(user: dict, company_code: str | None) -> str | None:
    """Perusahaan yang mengikat permintaan dashboard.

    Admin sistem bebas memilih, termasuk tidak memilih sama sekali (cakupan
    seluruh perusahaan). Admin perusahaan dan admin cabang terikat pada
    perusahaannya: kalau hanya punya satu, itulah yang dipakai walaupun
    browser tidak menyebutkannya; kalau punya beberapa, salah satu miliknya
    wajib disebut.
    """
    if user.get("is_platform_admin"):
        return company_code or None
    milik = list(user.get("companies") or [])
    if company_code:
        if company_code not in milik:
            raise HTTPException(403, "Perusahaan di luar wewenang admin ini.")
        return company_code
    if len(milik) == 1:
        return milik[0]
    if not milik:
        raise HTTPException(403, "Akun ini tidak ditugaskan pada perusahaan mana pun.")
    raise HTTPException(400, "Sebutkan perusahaan yang ingin dilihat.")


def _iris_wilayah(user: dict, company_code: str | None,
                  selected: list[str] | None) -> list[str] | None:
    """Irisan wilayah admin dengan cabang yang diminta.

    `resolve_branches` hanya tahu perusahaan, bukan wewenang admin, jadi tanpa
    irisan ini admin cabang bisa menyebut `company_code` apa pun dan melihat
    seluruh perusahaannya. Di sini wilayah milik si pemanggil yang menang.
    """
    if user.get("is_platform_admin") or not company_code:
        return selected
    wilayah = wilayah_admin(user, company_code)
    if wilayah is None:
        return selected
    izin = set(wilayah)
    if selected is None:
        return sorted(izin)
    tersisa = [code for code in selected if code in izin]
    if not tersisa:
        raise HTTPException(403, "Cabang di luar wewenang admin ini.")
    return tersisa


def _saring_pilihan(user: dict, data: dict) -> dict:
    """Buang perusahaan, cabang, dan kuota di luar wewenang admin.

    `dashboard_report` membaca seluruh perusahaan karena ia juga dipakai admin
    sistem. Untuk admin perusahaan/cabang, daftar pilihan itu sendiri sudah
    informasi: tanpa penyaringan ini mereka melihat nama perusahaan lain.
    """
    if user.get("is_platform_admin"):
        return data
    milik = set(user.get("companies") or [])
    if not milik:
        return data
    data["company_options"] = [row for row in data.get("company_options") or []
                               if row.get("code") in milik]
    izin = set()
    for kode in milik:
        wilayah = wilayah_admin(user, kode)
        if wilayah is None:
            izin.update(row["branch_code"] for row in data.get("branch_options") or []
                        if row.get("company_code") == kode)
        else:
            izin.update(wilayah)
    data["branch_options"] = [row for row in data.get("branch_options") or []
                              if row.get("branch_code") in izin]
    data["quotas"] = [row for row in data.get("quotas") or []
                      if row.get("branch_code") in izin]
    return data


@router.get('/dashboard')
async def get_dashboard(period: str=Query('month',pattern='^(today|month|year|all|custom)$'),
                        branch_code: str | None=Query(None,max_length=100),
                        branch_codes: list[str] | None=Query(None,max_length=1000),
                        company_code: str | None=Query(None,min_length=1,max_length=100),
                        date_from: date | None=Query(None), date_to: date | None=Query(None),
                        offset: int=Query(0,ge=0),
                        user: dict=Depends(require_company_admin)):
    from app.services.admin_dashboard import dashboard_report
    from app.services.admin_report_scope import report_bounds,resolve_branches
    bounds=report_bounds(period,date_from,date_to)
    company=_perusahaan_mengikat(user,company_code)
    diminta=sorted(set((branch_codes or [])+([branch_code] if branch_code else [])))
    pool=await get_core_pool()
    async with pool.acquire() as connection:
        async with connection.transaction(isolation='repeatable_read',readonly=True):
            if company or branch_codes is not None or period=='custom':
                selected=_iris_wilayah(user,company,
                    await resolve_branches(connection,company,branch_codes,branch_code))
                # Admin perusahaan/cabang melihat jumlah cabang wilayahnya sendiri,
                # bukan jumlah yang kebetulan disebut browser.
                pilihan=diminta if user.get("is_platform_admin") else list(selected or [])
                data=await dashboard_report(connection,period,branch_code,offset=offset,bounds=bounds,
                                            branch_codes=selected,company_code=company,
                                            branch_selection=pilihan)
                return _saring_pilihan(user,data)
            if branch_code is not None and not await connection.fetchval('SELECT 1 FROM tenants WHERE branch_code=$1',branch_code):
                raise HTTPException(404,'Cabang tidak tersedia.')
            selected=_iris_wilayah(user,None,None)
            data=await dashboard_report(connection,period,branch_code,offset=offset,branch_codes=selected)
            return _saring_pilihan(user,data)
