"""
Sugerencias y bugs.

- Cualquier usuario (no baneado) puede enviar una sugerencia, un bug u otro comentario
  (máx. FEEDBACK_DAILY_LIMIT al día) y ver el estado de los suyos.
- Admin y owner los ven todos, cambian su estado, responden con una nota y los borran.

Tabla: public.feedback (supabase/schema.sql). Si aún no existe, se responde 503
"schema_outdated" para que el frontend avise de que hay que ejecutar schema.sql.
"""
import logging
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from config import settings
from middleware.auth_middleware import CurrentUser, get_current_user, require_admin
from middleware.rate_limiter import SlidingWindowLimiter, check_limit
from services.supabase_service import SupabaseError, supabase
from utils.helpers import APIError, clean_text

logger = logging.getLogger("pedusia.feedback")
router = APIRouter(tags=["feedback"])

FeedbackKind = Literal["suggestion", "bug", "other"]
FeedbackStatus = Literal["new", "reviewing", "planned", "done", "rejected"]
STATUSES = ("new", "reviewing", "planned", "done", "rejected")

PUBLIC_FIELDS = "id,kind,title,message,status,admin_note,created_at,updated_at"
ADMIN_FIELDS = "id,user_id,user_email,user_name,kind,title,message,context,status,admin_note,created_at,updated_at"

feedback_limiter = SlidingWindowLimiter(limit=3, window=60)  # contra envíos en ráfaga


class FeedbackCreate(BaseModel):
    kind: FeedbackKind = "suggestion"
    title: str = Field(..., min_length=3, max_length=120)
    message: str = Field(..., min_length=10, max_length=4000)
    # Datos técnicos opcionales que ayudan a reproducir un bug
    page: Optional[str] = Field(None, max_length=60)
    model: Optional[str] = Field(None, max_length=60)
    language: Optional[str] = Field(None, max_length=8)
    theme: Optional[str] = Field(None, max_length=16)
    screen: Optional[str] = Field(None, max_length=20)
    app_version: Optional[str] = Field(None, max_length=40)


class FeedbackUpdate(BaseModel):
    status: Optional[FeedbackStatus] = None
    admin_note: Optional[str] = Field(None, max_length=1000)


def _schema_error(error: SupabaseError) -> APIError:
    text = (error.message or "").lower()
    if error.status_code in (404,) or "feedback" in text and ("does not exist" in text or "schema cache" in text):
        return APIError(503, "schema_outdated", "Falta actualizar la base de datos (ejecuta supabase/schema.sql).")
    logger.warning("Error de base de datos en sugerencias: %s", error.message)
    return APIError(503, "db_unavailable", "Error al guardar. Inténtalo de nuevo.")


def _today_start_iso() -> str:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


@router.post("/feedback", status_code=201)
async def create_feedback(body: FeedbackCreate, request: Request, user: CurrentUser = Depends(get_current_user)):
    """Envía una sugerencia o un bug."""
    check_limit(feedback_limiter, user.id)
    title = clean_text(body.title, 120)
    message = clean_text(body.message, 4000)
    if len(title) < 3:
        raise APIError(400, "invalid_title", "El título es demasiado corto.")
    if len(message) < 10:
        raise APIError(400, "invalid_message", "Cuéntanos un poco más (mínimo 10 caracteres).")

    try:
        if not user.is_owner:
            sent_today = await supabase.count(
                "feedback", {"user_id": f"eq.{user.id}", "created_at": f"gte.{_today_start_iso()}"}
            )
            if sent_today >= settings.FEEDBACK_DAILY_LIMIT:
                raise APIError(
                    429, "feedback_limit", "Has enviado muchas sugerencias hoy. ¡Gracias! Vuelve mañana.",
                    limit=settings.FEEDBACK_DAILY_LIMIT,
                )
        context = {
            key: clean_text(value, 80)
            for key, value in {
                "page": body.page, "model": body.model, "language": body.language, "theme": body.theme,
                "screen": body.screen, "app_version": body.app_version,
                "user_agent": request.headers.get("user-agent", "")[:200],
                "role": user.role,
            }.items() if value
        }
        rows = await supabase.insert("feedback", {
            "user_id": user.id,
            "user_email": user.email,
            "user_name": clean_text(user.profile.get("display_name"), 60) or None,
            "kind": body.kind,
            "title": title,
            "message": message,
            "context": context,
        })
    except SupabaseError as error:
        raise _schema_error(error) from error
    item = rows[0] if rows else {}
    return {key: item.get(key) for key in PUBLIC_FIELDS.split(",")}


@router.get("/feedback/mine")
async def my_feedback(user: CurrentUser = Depends(get_current_user)):
    """Mis envíos (los 50 más recientes) con su estado y la respuesta del equipo."""
    try:
        rows, _ = await supabase.select("feedback", {
            "user_id": f"eq.{user.id}", "select": PUBLIC_FIELDS, "order": "created_at.desc", "limit": 50,
        })
    except SupabaseError as error:
        raise _schema_error(error) from error
    return {"items": rows, "limit": settings.FEEDBACK_DAILY_LIMIT}


@router.get("/admin/feedback")
async def admin_list_feedback(
    status: Optional[FeedbackStatus] = None,
    kind: Optional[FeedbackKind] = None,
    page: int = Query(1, ge=1, le=1000),
    page_size: int = Query(20, ge=5, le=100),
    _actor: CurrentUser = Depends(require_admin),
):
    """Bandeja de sugerencias y bugs para admin/owner, con contadores por estado."""
    params: dict = {"select": ADMIN_FIELDS, "order": "created_at.desc"}
    if status:
        params["status"] = f"eq.{status}"
    if kind:
        params["kind"] = f"eq.{kind}"
    start = (page - 1) * page_size
    try:
        rows, total = await supabase.select("feedback", params, count=True, range_from=start,
                                            range_to=start + page_size - 1)
        counts = {}
        for name in STATUSES:
            filters = {"status": f"eq.{name}"}
            if kind:
                filters["kind"] = f"eq.{kind}"
            counts[name] = await supabase.count("feedback", filters)
    except SupabaseError as error:
        raise _schema_error(error) from error
    return {"items": rows, "total": total, "page": page, "page_size": page_size, "counts": counts}


@router.patch("/admin/feedback/{feedback_id}")
async def admin_update_feedback(feedback_id: UUID, body: FeedbackUpdate, _actor: CurrentUser = Depends(require_admin)):
    """Cambia el estado y/o la nota de respuesta (la ve quien lo envió)."""
    changes: dict = {}
    if body.status is not None:
        changes["status"] = body.status
    if body.admin_note is not None:
        changes["admin_note"] = clean_text(body.admin_note, 1000) or None
    if not changes:
        raise APIError(400, "nothing_to_update", "No hay cambios.")
    changes["updated_at"] = datetime.now(timezone.utc).isoformat()
    try:
        rows = await supabase.update("feedback", {"id": f"eq.{feedback_id}"}, changes)
    except SupabaseError as error:
        raise _schema_error(error) from error
    if not rows:
        raise APIError(404, "not_found", "No encontrado.")
    item = rows[0]
    return {key: item.get(key) for key in ADMIN_FIELDS.split(",")}


@router.delete("/admin/feedback/{feedback_id}", status_code=204)
async def admin_delete_feedback(feedback_id: UUID, _actor: CurrentUser = Depends(require_admin)):
    try:
        rows = await supabase.delete("feedback", {"id": f"eq.{feedback_id}"})
    except SupabaseError as error:
        raise _schema_error(error) from error
    if not rows:
        raise APIError(404, "not_found", "No encontrado.")
    return None
