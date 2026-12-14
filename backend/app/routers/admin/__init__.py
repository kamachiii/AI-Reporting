"""Admin router package: satu modul per domain.

main.py cukup melakukan:
    from app.routers import admin
    app.include_router(admin.router)

router gabungan ini menyatukan semua sub-router per domain.
"""
from fastapi import APIRouter

from app.routers.admin.companies import router as companies_router
from app.routers.admin.users import router as users_router
from app.routers.admin.db_connections import router as db_connections_router
from app.routers.admin.db_status import router as db_status_router
from app.routers.admin.tenants import router as tenants_router
from app.routers.admin.knowledge_base import router as knowledge_base_router
from app.routers.admin.global_kb import router as global_kb_router
from app.routers.admin.eval import router as eval_router
from app.routers.admin.ai_configs import router as ai_configs_router
from app.routers.admin.audit_logs_turunan import router as audit_logs_turunan_router
from app.routers.admin.audit_logs import router as audit_logs_router
from app.routers.admin.errors import router as errors_router
from app.routers.admin.ai_metrics import router as ai_metrics_router
from app.routers.admin.ai_quotas import router as ai_quotas_router
from app.routers.admin.roles import router as roles_router
from app.routers.admin.kategori import router as kategori_router
from app.routers.admin.katalog import router as katalog_router
from app.routers.admin.delegasi import router as delegasi_router
from app.routers.admin.perusahaan import router as perusahaan_router

router = APIRouter()
router.include_router(companies_router)
router.include_router(users_router)
router.include_router(db_connections_router)
router.include_router(db_status_router)
router.include_router(tenants_router)
router.include_router(knowledge_base_router)
router.include_router(global_kb_router)
router.include_router(eval_router)
router.include_router(ai_configs_router)
# harus sebelum audit_logs_router: `/audit-logs/{audit_id}` (int) akan menelan `/audit-logs/llm`
router.include_router(audit_logs_turunan_router)
router.include_router(audit_logs_router)
router.include_router(errors_router)
router.include_router(ai_metrics_router)
router.include_router(ai_quotas_router)
router.include_router(roles_router)
router.include_router(kategori_router)
router.include_router(katalog_router)
router.include_router(delegasi_router)
router.include_router(perusahaan_router)
