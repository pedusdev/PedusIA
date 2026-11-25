"""
Panel de moderación (admin y owner).

- Lista de eventos de la moderación automática (avisos, mensajes borrados, baneos y apoyo).
- Marcar como revisado, borrar un evento (quita sus infracciones) y probar un texto
  sin aplicar sanciones para comprobar cómo lo clasificaría el sistema.

Tabla: public.moderation_events (supabase/schema.sql).
"""
import logging
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from config import settings
from middleware.auth_middleware import CurrentUser, require_admin
from middleware.rate_limiter import SlidingWindowLimiter, check_limit
from services import moderation_service
from services.supabase_service import SupabaseError, supabase
from utils.helpers import APIError

logger = logging.getLogger("pedusia.moderation")
router = APIRouter(tags=["moderation"])

Action = Literal["warn", "block", "ban", "support"]
FIELDS = "id,user_id,user_email,source,category,severity,action,points,excerpt,reason,detector,reviewed,created_at"
test_limiter = SlidingWindowLimiter(limit=10, window=60)


class EventUpdate(BaseModel):
    reviewed: bool


class TestRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=3000)


def _db_error(error: SupabaseError) -> APIError:
    text = (error.message or "").lower()
    if error.status_code == 404 or "does not exist" in text or "schema cache" in text or "moderation" in text:
        return APIError(503, "schema_outdated", "Falta actualizar la base de datos (ejecuta supabase/schema.sql).")
    logger.warning("Error de base de datos en moderación: %s", error.message)
    return APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.")


@router.get("/admin/moderation")
async def list_events(
    action: Optional[Action] = None,
    reviewed: Optional[bool] = None,
    page: int = Query(1, ge=1, le=1000),
    page_size: int = Query(20, ge=5, le=100),
    _actor: CurrentUser = Depends(require_admin),
):
    params: dict = {"select": FIELDS, "order": "created_at.desc"}
    if action:
        params["action"] = f"eq.{action}"
    if reviewed is not None:
        params["reviewed"] = f"eq.{str(reviewed).lower()}"
    start = (page - 1) * page_size
    try:
        rows, total = await supabase.select("moderation_events", params, count=True, range_from=start,
                                            range_to=start + page_size - 1)
        counts = {}
        for name in ("warn", "block", "ban", "support"):
            counts[name] = await supabase.count("moderation_events", {"action": f"eq.{name}"})
        counts["pending"] = await supabase.count("moderation_events", {"reviewed": "eq.false", "points": "gt.0"})
    except SupabaseError as error:
        raise _db_error(error) from error
    for row in rows:
        row["category_label"] = moderation_service.CATEGORIES.get(row.get("category") or "", row.get("category"))
    return {
        "items": rows, "total": total, "page": page, "page_size": page_size, "counts": counts,
        "settings": {
            "enabled": settings.MODERATION_ENABLED,
            "auto_ban": settings.MODERATION_AUTO_BAN,
            "ban_strikes": settings.MODERATION_BAN_STRIKES,
            "strike_days": settings.MODERATION_STRIKE_DAYS,
        },
    }


@router.patch("/admin/moderation/{event_id}")
async def update_event(event_id: UUID, body: EventUpdate, _actor: CurrentUser = Depends(require_admin)):
    try:
        rows = await supabase.update("moderation_events", {"id": f"eq.{event_id}"}, {"reviewed": body.reviewed})
    except SupabaseError as error:
        raise _db_error(error) from error
    if not rows:
        raise APIError(404, "not_found", "No encontrado.")
    return rows[0]


@router.delete("/admin/moderation/{event_id}", status_code=204)
async def delete_event(event_id: UUID, _actor: CurrentUser = Depends(require_admin)):
    """Borra un evento (por ejemplo, un falso positivo): deja de contar como infracción."""
    try:
        rows = await supabase.delete("moderation_events", {"id": f"eq.{event_id}"})
    except SupabaseError as error:
        raise _db_error(error) from error
    if not rows:
        raise APIError(404, "not_found", "No encontrado.")
    return None


@router.post("/admin/moderation/test")
async def test_text(body: TestRequest, actor: CurrentUser = Depends(require_admin)):
    """Clasifica un texto SIN guardar nada ni sancionar a nadie."""
    check_limit(test_limiter, actor.id)
    verdict = await moderation_service.classify(body.text)
    return {
        "action": verdict.action,
        "category": verdict.category,
        "category_label": moderation_service.CATEGORIES.get(verdict.category or "", ""),
        "severity": verdict.severity,
        "reason": verdict.reason,
        "detector": verdict.detector,
        "points": verdict.points,
    }
