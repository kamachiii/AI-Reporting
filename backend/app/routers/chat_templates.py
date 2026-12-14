"""Private question lists with variables, durable runs and explicit execution.

SQL ada di `app.services.template_data` (review 4.3).
"""
import json
import re
from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from app.services.template_scope import TemplateSettings, resolve_items
from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.services import template_data
from app.core.security import require_user_role

router = APIRouter(prefix='/chat', tags=['Question templates'])
VARIABLE = re.compile(r'\{\{([a-zA-Z][a-zA-Z0-9_]{0,39})\}\}')


@router.get('/usage')
async def get_usage(branch_code: str, period: Literal['today','month','year','all','7_days']='7_days',
                    offset: int=Query(0,ge=0), limit: int=Query(50,ge=1,le=100),
                    user=Depends(require_user_role)):
    from app.services.ai_usage import daily_usage
    from app.services.usage_reporting import usage_report
    allowed_branch(user, branch_code)
    pool = await get_core_pool()
    async with pool.acquire() as connection:
        async with connection.transaction(readonly=True, isolation='repeatable_read'):
            today = await daily_usage(connection, branch_code, user['user_id'])
            report = await usage_report(connection, branch_code, user['user_id'], period, offset, limit)
    return {'today':today, **report}


@router.get('/layanan-ai')
async def layanan_ai(branch_code: str, user=Depends(require_user_role)):
    """Apakah layanan AI cabang ini sedang bermasalah (untuk banner di chat)."""
    from app.services.status_layanan import status_ai_cabang
    allowed_branch(user, branch_code)
    return await status_ai_cabang(await get_core_pool(), branch_code)


class TemplateInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    questions: list[str] = Field(min_length=1, max_length=20)
    settings: TemplateSettings = Field(default_factory=TemplateSettings)

    @field_validator('name')
    @classmethod
    def valid_name(cls, value):
        if not value.strip():
            raise ValueError('Nama template wajib diisi.')
        return value.strip()

    @field_validator('questions')
    @classmethod
    def valid_questions(cls, value):
        if any(not q.strip() or len(q) > 2000 for q in value):
            raise ValueError('Setiap pertanyaan harus berisi 1–2.000 karakter.')
        for q in value:
            rest = VARIABLE.sub('', q)
            if '{{' in rest or '}}' in rest:
                raise ValueError('Gunakan variabel seperti {{tahun}} dengan nama huruf/angka/underscore.')
        return [q.strip() for q in value]


class RunInput(BaseModel):
    branch_code: str = Field(min_length=1, max_length=50)
    variables: dict[str, str] = Field(default_factory=dict, max_length=30)
    settings: TemplateSettings | None = None
    preview_fingerprint: str | None = None
    submission_id: UUID | None = None


def render_questions(questions, variables):
    required = set(VARIABLE.findall('\n'.join(questions)))
    if set(variables) != required or any(not v.strip() or len(v) > 500 for v in variables.values()):
        raise HTTPException(422, 'Isi seluruh variabel template. Maksimum 500 karakter per isian.')
    result = [VARIABLE.sub(lambda match: variables[match[1]].strip(), q) for q in questions]
    if any(len(q) > 2000 for q in result):
        raise HTTPException(422, 'Pertanyaan setelah isian maksimum 2.000 karakter.')
    return result


def decode(value):
    return json.loads(value) if isinstance(value, str) else value


def public_template(row):
    data = dict(row)
    data.pop('user_id', None)
    data['questions'] = decode(data['questions'])
    data['settings'] = decode(data.get('settings') or {})
    data['variables'] = sorted(set(VARIABLE.findall('\n'.join(data['questions']))))
    return data


def allowed_branch(user, branch):
    if branch not in (user.get('allowed_branches') or []):
        raise HTTPException(403, 'Cabang bukan penugasan Anda.')


@router.get('/templates')
async def list_templates(page: int | None=Query(None,ge=1), per_page: int=Query(10,ge=1,le=50),
                         q: str=Query('',max_length=200), sort: Literal['updated','name']='updated',
                         user=Depends(require_user_role)):
    pool = await get_core_pool()
    if page is not None:
        from app.services.template_catalog import template_catalog
        async with pool.acquire() as connection:
            async with connection.transaction(isolation='repeatable_read',readonly=True):
                rows,metadata=await template_catalog(connection,user['user_id'],page,per_page,q,sort)
        return {'data':[public_template(row) for row in rows],**metadata}
    # Legacy consumers retain their array response. The web catalog uses page.
    return [public_template(r) for r in await template_data.daftar_template(pool, user['user_id'])]


@router.post('/templates', status_code=201)
async def create_template(payload: TemplateInput, user=Depends(require_user_role)):
    pool = await get_core_pool()
    row = await template_data.buat_template(pool, user['user_id'], payload.name.strip(), json.dumps(payload.questions),
                                            payload.settings.model_dump_json())
    return public_template(row)


@router.put('/templates/{template_id}')
async def update_template(template_id: int, payload: TemplateInput, user=Depends(require_user_role)):
    pool = await get_core_pool()
    row = await template_data.ubah_template(pool, template_id, user['user_id'], payload.name.strip(),
                                            json.dumps(payload.questions), payload.settings.model_dump_json())
    if not row:
        raise HTTPException(404, 'Template tidak tersedia.')
    return public_template(row)


@router.delete('/templates/{template_id}')
async def delete_template(template_id: int, user=Depends(require_user_role)):
    pool = await get_core_pool()
    row = await template_data.hapus_template(pool, template_id, user['user_id'])
    if not row:
        raise HTTPException(404, 'Template tidak tersedia.')
    return {'deleted': True}


def make_preview(row,payload):
    questions = render_questions(decode(row['questions']), payload.variables)
    settings = payload.settings or TemplateSettings.model_validate(decode(row.get('settings') or {}))
    return resolve_items(questions,settings)


@router.post('/templates/{template_id}/preview')
async def preview_template(template_id: int,payload: RunInput,user=Depends(require_user_role)):
    allowed_branch(user,payload.branch_code)
    pool=await get_core_pool()
    row=await template_data.ambil_template(pool,template_id,user['user_id'])
    if not row: raise HTTPException(404,'Template tidak tersedia.')
    return make_preview(row,payload)


@router.post('/templates/{template_id}/runs', status_code=201)
async def create_run(template_id: int, payload: RunInput, user=Depends(require_user_role)):
    allowed_branch(user, payload.branch_code)
    pool = await get_core_pool()
    row = await template_data.ambil_template(pool, template_id, user['user_id'])
    if not row:
        raise HTTPException(404, 'Template tidak tersedia.')
    preview = make_preview(row,payload)
    if payload.preview_fingerprint and payload.preview_fingerprint != preview['preview_fingerprint']:
        raise HTTPException(409,'Pratinjau berubah. Muat ulang dan periksa cakupan sebelum menjalankan.')
    items = preview['items']
    run = await template_data.buat_run(pool, user['user_id'], payload.branch_code, row['name'], json.dumps(items),
                                       payload.submission_id)
    if not run:
        raise HTTPException(409,'Eksekusi ini sudah dibuat. Buka riwayat eksekusi tanpa mengirim ulang.')
    return {'id': run['id'], 'name':row['name'], 'branch_code':payload.branch_code, 'items':items}


@router.get('/template-runs')
async def list_runs(branch_code: str, user=Depends(require_user_role)):
    allowed_branch(user, branch_code)
    pool = await get_core_pool()
    return [dict(r) for r in await template_data.daftar_run(pool, user['user_id'], branch_code)]


@router.get('/template-runs/{run_id}')
async def get_run(run_id: int, user=Depends(require_user_role)):
    pool = await get_core_pool()
    row = await template_data.ambil_run(pool, run_id, user['user_id'])
    if not row:
        raise HTTPException(404, 'Hasil template tidak tersedia.')
    allowed_branch(user, row['branch_code'])
    result = dict(row)
    result.pop('user_id', None)
    result['items'] = decode(result['items'])
    from app.routers.chat import _mask_sql_if_needed
    for item in result['items']:
        if isinstance(item.get('answer'),dict):
            item['answer'] = _mask_sql_if_needed(item['answer'],user)
    return result


@router.post('/template-runs/{run_id}/items/{index}')
async def execute_item(run_id: int, index: int, user=Depends(require_user_role)):
    from app.routers.chat import ChatQueryRequest, _chat_query_impl, _mask_sql_if_needed, _user_for_branch
    from app.services.chat_anggaran import jalankan_dengan_anggaran
    pool = await get_core_pool()
    preflight_run = await template_data.cabang_run(pool, run_id, user['user_id'])
    if not preflight_run:
        raise HTTPException(404, 'Hasil template tidak tersedia.')
    allowed_branch(user, preflight_run['branch_code'])
    from app.services.ai_entitlements import check_ai_entitlement, AIEntitlementError
    try:
        await check_ai_entitlement(pool, preflight_run['branch_code'])
    except AIEntitlementError as error:
        from app.routers.chat import _failure_response
        return _failure_response(error, 403, str(error), user)
    # Claim before paid work. Running/failed items never automatically replay
    # after a disconnect, refresh, duplicate click or backend restart.
    with galat_http():
        row, items, item = await template_data.klaim_item(pool, run_id, user['user_id'], index,
                                                          user.get('allowed_branches'))
    payload = ChatQueryRequest(question=item['question'], branch_code=row['branch_code'], mode='vanna',template_scope=item.get('template_scope'))
    user = await _user_for_branch(user, row['branch_code'])
    try:
        response = await jalankan_dengan_anggaran(_chat_query_impl(payload, user), pool, payload, user)
        if isinstance(response, JSONResponse):
            item.update(status='failed', error=json.loads(response.body), http_status=response.status_code)
        else:
            item.update(status='clarification' if response.get('source') == 'clarification' else 'completed',
                        answer=_mask_sql_if_needed(response, user))
    except Exception as error:
        # Use the chat's public error body, never persist provider credentials.
        item.update(status='failed', http_status=error.status_code if isinstance(error, HTTPException) else 500, error={'detail':error.detail if isinstance(error, HTTPException) else 'Permintaan gagal. Periksa riwayat chat.'})
    await template_data.simpan_item(pool, run_id, index, item, user['user_id'])
    return item
