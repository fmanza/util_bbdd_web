"""API v1: auth, users, sessions y audit (Fase 1); engines, connections y admin/allowlist (Fase 2); projects,
operations y runs (Fase 3); explorer y admin/queries (Fase 4); uploads (Fase 9); document-templates (ADR-011); admin/storage (ADR-012)…

Todo método no seguro bajo ``/api/v1`` exige token CSRF (``csrf_protect``), salvo con un token de API (M4), que solo
llega a los endpoints marcados con ``allow_token``.
"""

from fastapi import APIRouter, Depends

from app.api.deps import csrf_protect
from app.api.v1 import (
    admin_allowlist,
    admin_image,
    admin_queries,
    admin_rate_limits,
    admin_run_limits,
    admin_runs,
    admin_session_policy,
    admin_storage,
    audit,
    auth,
    connections,
    engines,
    explorer,
    notifications,
    operations,
    presets,
    projects,
    roles,
    runs,
    schedules,
    sessions,
    target_databases,
    templates,
    tokens,
    uploads,
    users,
)

router = APIRouter(prefix="/v1", dependencies=[Depends(csrf_protect)])
router.include_router(auth.router)
router.include_router(users.router)
router.include_router(roles.router)
router.include_router(sessions.router)
router.include_router(audit.router)
router.include_router(engines.router)
router.include_router(connections.router)
router.include_router(admin_allowlist.router)
router.include_router(projects.router)
router.include_router(runs.project_router)
router.include_router(target_databases.project_router)
router.include_router(presets.project_router)
router.include_router(schedules.project_router)
router.include_router(notifications.router)
router.include_router(tokens.router)
router.include_router(tokens.admin_router)
router.include_router(runs.router)
router.include_router(operations.router)
router.include_router(explorer.router)
router.include_router(explorer.project_router)
router.include_router(admin_queries.router)
router.include_router(uploads.router)
router.include_router(templates.router)
router.include_router(templates.admin_router)
router.include_router(templates.project_router)
router.include_router(admin_storage.router)
router.include_router(admin_run_limits.router)
router.include_router(admin_image.router)
router.include_router(admin_runs.router)
router.include_router(admin_session_policy.router)
router.include_router(admin_rate_limits.router)
