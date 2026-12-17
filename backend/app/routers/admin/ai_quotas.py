"""Admin API for tenant AI subscription and quota settings.

SQL ada di `app.services.kuota_ai_data` (review 4.3); router memvalidasi payload.
"""
from datetime import UTC, datetime, time
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.services.admin_audit import audit_admin
from app.services import kuota_ai_data as svc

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
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError('quota_timezone must be a valid IANA timezone') from exc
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
async def list_ai_quotas(user: Annotated[dict, Depends(require_platform_admin)]):
    pool = await get_core_pool()
    return await svc.daftar_kuota(pool)


@router.patch('/{branch_code}')
@audit_admin('ai-quota-update', target='branch_code', branch='branch_code')
async def update_ai_quota(branch_code: str, payload: QuotaUpdate,
                          user: Annotated[dict, Depends(require_platform_admin)]):
    if not payload.model_fields_set:
        raise HTTPException(422, 'At least one setting must be provided')
    pool = await get_core_pool()
    with galat_http():
        await svc.ubah_kuota(pool, branch_code, payload)
    return {'success': True, 'branch_code': branch_code}


@router.post('/{branch_code}/reset')
@audit_admin('ai-quota-reset', target='branch_code', branch='branch_code')
async def reset_ai_quota(branch_code: str, user: Annotated[dict, Depends(require_platform_admin)]):
    pool = await get_core_pool()
    with galat_http():
        await svc.reset_kuota(pool, branch_code)
    return {'success': True, 'branch_code': branch_code}
