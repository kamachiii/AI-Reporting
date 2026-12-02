"""Admin API for tenant AI subscription and quota settings."""
import json
from datetime import UTC, datetime, time
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.database import get_core_pool
from app.core.security import require_admin_role
from app.services.admin_audit import audit_admin
from app.services.ai_entitlements import quota_usage, subscription_state

router = APIRouter(prefix='/admin/ai-quotas', tags=['Admin - AI Quotas'])


class QuotaUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')

    daily_token_quota: int | None = Field(None, ge=1000, le=2_147_483_647)
    daily_cost_quota_usd: Decimal | None = Field(None, gt=0, max_digits=20, decimal_places=8)
    monthly_cost_quota_usd: Decimal | None = Field(None, gt=0, max_digits=20, decimal_places=8)
    quota_period: str | None = None
    quota_reset_time: time | None = None
    quota_timezone: str | None = Field(None, min_length=1, max_length=100)
    subscription_starts_at: datetime | None = None
    subscription_ends_at: datetime | None = None
    subscription_grace_days: int | None = Field(None, ge=0, le=30)
    subscription_suspended: bool | None = None

    @field_validator('quota_period')
    @classmethod
    def valid_period(cls, value):
        if value is not None and value not in {'daily', 'weekly', 'monthly'}:
            raise ValueError('quota_period must be daily, weekly, or monthly')
        return value

    @field_validator('quota_timezone')
    @classmethod
    def valid_timezone(cls, value):
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError):
                raise ValueError('quota_timezone must be a valid IANA timezone')
        return value

    @field_validator('subscription_starts_at', 'subscription_ends_at')
    @classmethod
    def aware_datetimes(cls, value):
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError('Subscription timestamps must include a timezone offset')
            return value.astimezone(UTC)
        return value

    @model_validator(mode='before')
    @classmethod
    def require_setting(cls, value):
        if not isinstance(value, dict) or not value:
            raise ValueError('At least one setting must be provided')
        return value

    @model_validator(mode='after')
    def validate_nonnullable_settings(self):
        for name in ('quota_period', 'quota_reset_time', 'quota_timezone',
                     'subscription_grace_days', 'subscription_suspended'):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f'{name} cannot be null')
        if self.quota_reset_time is not None and (
                self.quota_reset_time.second or self.quota_reset_time.microsecond):
            raise ValueError('quota_reset_time must use HH:MM precision')
        return self


@router.get('')
async def list_ai_quotas(user: Annotated[dict, Depends(require_admin_role)]):
    pool = await get_core_pool()
    rows = await pool.fetch('''
        SELECT t.branch_code, COALESCE(b.name,t.branch_code) AS branch_name,
               COALESCE(c.name,'-') AS company_name, t.is_active,
               t.daily_token_quota, t.daily_cost_quota_usd,
               t.monthly_cost_quota_usd, t.quota_period, t.quota_reset_time,
               t.quota_timezone, t.quota_manual_reset_at,
               t.subscription_starts_at, t.subscription_ends_at,
               t.subscription_grace_days, t.subscription_suspended
        FROM tenants t
        LEFT JOIN branches b ON b.code=t.branch_code
        LEFT JOIN companies c ON c.code=b.company_code
        WHERE t.diputus_pada IS NULL
        ORDER BY t.branch_code
    ''')
    tenants = []
    for row in rows:
        item = dict(row)
        usage = await quota_usage(pool, item)
        item.update(usage)
        item['subscription_state'] = subscription_state(item)
        item['daily_cost_quota_usd'] = _decimal(item.get('daily_cost_quota_usd'))
        item['monthly_cost_quota_usd'] = _decimal(item.get('monthly_cost_quota_usd'))
        item['quota_reset_time'] = _time_hhmm(item.get('quota_reset_time'))
        for key in ('quota_manual_reset_at', 'subscription_starts_at', 'subscription_ends_at',
                    'quota_window_start', 'quota_window_end'):
            item[key] = _iso(item.get(key))
        tenants.append(item)
    return {'tenants': tenants}


def _decimal(value):
    return str(value) if value is not None else None


def _iso(value):
    return value.isoformat() if value is not None else None


def _time_hhmm(value):
    return value.strftime('%H:%M') if value is not None else '00:00'


def _pricing_usd_terbaca(pricing) -> bool:
    """True bila manual_pricing memuat tarif USD input/output yang valid."""
    if isinstance(pricing, str):
        try:
            pricing = json.loads(pricing)
        except ValueError:
            return False
    if not isinstance(pricing, dict):
        return False
    if str(pricing.get('currency') or '').upper() != 'USD':
        return False
    try:
        rates = [Decimal(str(pricing[key]))
                 for key in ('input_per_million', 'output_per_million')]
    except (KeyError, ValueError, ArithmeticError):
        return False
    return all(rate.is_finite() and rate >= 0 for rate in rates)


async def _harga_usd_tersedia(pool, branch_code: str) -> bool:
    """True bila ada konfigurasi AI aktif bercakupan cabang/global/user berharga USD.

    Pemeriksaan sengaja permisif: satu konfigurasi berharga USD sudah cukup,
    karena konfigurasi dapat di-resolve per user (user > tenant > global).
    """
    rows = await pool.fetch(
        '''SELECT manual_pricing FROM ai_configs
           WHERE scope = 'global'
              OR (scope = 'tenant' AND target_id = $1)
              OR scope = 'user' ''', branch_code)
    return any(_pricing_usd_terbaca(row['manual_pricing']) for row in rows)



@router.patch('/{branch_code}')
@audit_admin('ai-quota-update', target='branch_code', branch='branch_code')
async def update_ai_quota(branch_code: str, payload: QuotaUpdate,
                          user: Annotated[dict, Depends(require_admin_role)]):
    fields = payload.model_fields_set
    if not fields:
        raise HTTPException(422, 'At least one setting must be provided')
    pool = await get_core_pool()
    existing = await pool.fetchrow(
        'SELECT branch_code, subscription_starts_at, subscription_ends_at FROM tenants WHERE branch_code=$1',
        branch_code)
    if not existing:
        raise HTTPException(404, 'Cabang tidak tersedia.')
    starts_at = payload.subscription_starts_at if 'subscription_starts_at' in fields else existing['subscription_starts_at']
    ends_at = payload.subscription_ends_at if 'subscription_ends_at' in fields else existing['subscription_ends_at']
    if starts_at is not None and ends_at is not None and ends_at < starts_at:
        raise HTTPException(422, 'Tanggal berakhir tidak boleh mendahului tanggal mulai.')
    batas_biaya = [name for name in ('daily_cost_quota_usd', 'monthly_cost_quota_usd')
                   if name in fields and getattr(payload, name) is not None]
    if batas_biaya and not await _harga_usd_tersedia(pool, branch_code):
        raise HTTPException(
            422,
            'Kuota biaya USD memerlukan harga model yang pasti. Isi manual_pricing '
            '(currency USD, input_per_million, output_per_million) pada konfigurasi AI '
            'cabang/global terlebih dahulu, atau kosongkan kuota biaya USD.')
    names = (
        'daily_token_quota', 'daily_cost_quota_usd', 'monthly_cost_quota_usd',
        'quota_period', 'quota_reset_time', 'quota_timezone',
        'subscription_starts_at', 'subscription_ends_at',
        'subscription_grace_days', 'subscription_suspended',
    )
    assignments = []
    args = []
    for name in names:
        if name in fields:
            args.append(getattr(payload, name))
            cast = '::numeric' if name.endswith('_usd') else ''
            assignments.append(f'{name}=${len(args)}{cast}')
    args.append(branch_code)
    await pool.execute(
        f"UPDATE tenants SET {', '.join(assignments)}, updated_at=CURRENT_TIMESTAMP WHERE branch_code=${len(args)}",
        *args)
    return {'success': True, 'branch_code': branch_code}


@router.post('/{branch_code}/reset')
@audit_admin('ai-quota-reset', target='branch_code', branch='branch_code')
async def reset_ai_quota(branch_code: str, user: Annotated[dict, Depends(require_admin_role)]):
    pool = await get_core_pool()
    status = await pool.execute('''
        UPDATE tenants SET quota_manual_reset_at=CURRENT_TIMESTAMP,
                           updated_at=CURRENT_TIMESTAMP
        WHERE branch_code=$1
    ''', branch_code)
    if status == 'UPDATE 0':
        raise HTTPException(404, 'Cabang tidak tersedia.')
    return {'success': True, 'branch_code': branch_code}
