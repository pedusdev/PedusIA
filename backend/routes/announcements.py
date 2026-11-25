"""
Avisos y actualizaciones.

- Avisos ("notice"): los crean admin y owner (mantenimiento, recordatorios, normas...).
- Actualizaciones ("update"): SOLO el owner. Tienen versión, lista de novedades y botón "Probar".
- Los usuarios ven lo nuevo nada más entrar en la web (lo no visto desde announcements_seen_at).

Tabla: public.announcements (supabase/schema.sql) + columna profiles.announcements_seen_at.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from config import settings
from middleware.auth_middleware import CurrentUser, get_current_user, require_admin
from services.groq_service import MODEL_CATALOG
from services.supabase_service import SupabaseError, supabase
from utils.helpers import APIError, clean_text

logger = logging.getLogger("pedusia.announcements")
router = APIRouter(tags=["announcements"])

Kind = Literal["notice", "update"]
Level = Literal["info", "success", "warning", "critical"]
FIELDS = ("id,kind,level,title,body,version,items,action,action_label,published,pinned,expires_at,"
          "created_by_name,created_at,updated_at")
# Acciones del botón "Probar" (el frontend sabe abrir cada una)
SIMPLE_ACTIONS = {"peduscode", "pedusnotes", "new_chat", "settings", "plan", "feedback", "skills"}
# Un usuario nuevo solo ve como "nuevas" las publicaciones de las últimas 2 semanas
NEW_USER_WINDOW_DAYS = 14


class AnnouncementItem(BaseModel):
    emoji: str = Field("✨", max_length=8)
    title: str = Field(..., min_length=1, max_length=100)
    text: str = Field("", max_length=400)
    action: Optional[str] = Field(None, max_length=300)


class AnnouncementBody(BaseModel):
    kind: Kind = "notice"
    level: Level = "info"
    title: str = Field(..., min_length=3, max_length=120)
    body: str = Field("", max_length=4000)
    version: Optional[str] = Field(None, max_length=30)
    items: list[AnnouncementItem] = Field(default_factory=list, max_length=20)
    action: Optional[str] = Field(None, max_length=300)
    action_label: Optional[str] = Field(None, max_length=40)
    published: bool = True
    pinned: bool = False
    expires_in_days: Optional[int] = Field(None, ge=1, le=365)


class AnnouncementUpdate(BaseModel):
    level: Optional[Level] = None
    title: Optional[str] = Field(None, min_length=3, max_length=120)
    body: Optional[str] = Field(None, max_length=4000)
    version: Optional[str] = Field(None, max_length=30)
    items: Optional[list[AnnouncementItem]] = Field(None, max_length=20)
    action: Optional[str] = Field(None, max_length=300)
    action_label: Optional[str] = Field(None, max_length=40)
    published: Optional[bool] = None
    pinned: Optional[bool] = None
    expires_in_days: Optional[int] = Field(None, ge=0, le=365)


def _db_error(error: SupabaseError) -> APIError:
    text = (error.message or "").lower()
    if error.status_code == 404 or "does not exist" in text or "schema cache" in text or "announcement" in text:
        return APIError(503, "schema_outdated", "Falta actualizar la base de datos (ejecuta supabase/schema.sql).")
    logger.warning("Error de base de datos en avisos: %s", error.message)
    return APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.")


def clean_action(value: Optional[str]) -> Optional[str]:
    """Valida la acción del botón "Probar". Devuelve None si no es válida."""
    value = (value or "").strip()
    if not value:
        return None
    if value in SIMPLE_ACTIONS:
        return value
    if value.startswith("model:") and value[6:] in MODEL_CATALOG:
        return value
    if value.startswith("url:") and re.match(r"^https://[^\s<>\"']{4,280}$", value[4:]):
        return value
    raise APIError(400, "invalid_action", "Acción del botón no válida.")


def _items(items: list[AnnouncementItem]) -> list[dict]:
    return [
        {
            "emoji": clean_text(item.emoji, 8) or "✨",
            "title": clean_text(item.title, 100),
            "text": clean_text(item.text, 400),
            "action": clean_action(item.action),
        }
        for item in items if clean_text(item.title, 100)
    ]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _check_kind_permission(actor: CurrentUser, kind: str) -> None:
    if kind == "update" and not actor.is_owner:
        raise APIError(403, "owner_only", "Solo el owner puede publicar actualizaciones.")


def _active_filter() -> list[tuple[str, str]]:
    return [
        ("published", "eq.true"),
        ("or", f"(expires_at.is.null,expires_at.gt.{_now().isoformat()})"),
    ]


# --------------------------------------------------------------------------
# Usuarios
# --------------------------------------------------------------------------
@router.get("/announcements")
async def list_announcements(user: CurrentUser = Depends(get_current_user)):
    """Avisos y actualizaciones activos (los 20 más recientes) con los que aún no ha visto marcados."""
    if not settings.ANNOUNCEMENTS_ENABLED:
        return {"items": [], "unseen": 0, "seen_at": None}
    params: list[tuple[str, str]] = [("select", FIELDS), ("order", "pinned.desc,created_at.desc"), ("limit", "20")]
    params += _active_filter()
    try:
        rows, _ = await supabase.select("announcements", params)
    except SupabaseError as error:
        # Sin la tabla (schema.sql sin ejecutar) la web funciona igual, sin avisos
        logger.info("Avisos no disponibles: %s", error.message)
        return {"items": [], "unseen": 0, "seen_at": None, "unavailable": True}
    seen_at = (user.profile or {}).get("announcements_seen_at")
    if seen_at:
        threshold = str(seen_at)
    else:
        created = (user.profile or {}).get("created_at")
        window = (_now() - timedelta(days=NEW_USER_WINDOW_DAYS)).isoformat()
        threshold = min(str(created), window) if created else window
    unseen = 0
    for row in rows:
        row["unseen"] = str(row.get("created_at") or "") > threshold
        unseen += 1 if row["unseen"] else 0
    return {"items": rows, "unseen": unseen, "seen_at": seen_at}


@router.post("/announcements/seen")
async def mark_seen(user: CurrentUser = Depends(get_current_user)):
    """Marca todo como visto (al cerrar la ventana de novedades)."""
    now = _now().isoformat()
    try:
        await supabase.update("profiles", {"id": f"eq.{user.id}"}, {"announcements_seen_at": now})
    except SupabaseError as error:
        logger.info("No se pudo guardar announcements_seen_at: %s", error.message)
        return {"ok": False, "seen_at": None}
    return {"ok": True, "seen_at": now}


# --------------------------------------------------------------------------
# Administración
# --------------------------------------------------------------------------
@router.get("/admin/announcements")
async def admin_list(
    kind: Optional[Kind] = None,
    page: int = Query(1, ge=1, le=500),
    page_size: int = Query(20, ge=5, le=100),
    actor: CurrentUser = Depends(require_admin),
):
    params: dict = {"select": FIELDS, "order": "created_at.desc"}
    if kind:
        params["kind"] = f"eq.{kind}"
    start = (page - 1) * page_size
    try:
        rows, total = await supabase.select("announcements", params, count=True, range_from=start,
                                            range_to=start + page_size - 1)
    except SupabaseError as error:
        raise _db_error(error) from error
    return {"items": rows, "total": total, "page": page, "page_size": page_size,
            "can_publish_updates": actor.is_owner}


@router.post("/admin/announcements", status_code=201)
async def admin_create(body: AnnouncementBody, actor: CurrentUser = Depends(require_admin)):
    _check_kind_permission(actor, body.kind)
    title = clean_text(body.title, 120)
    if len(title) < 3:
        raise APIError(400, "invalid_title", "El título es demasiado corto.")
    row = {
        "kind": body.kind,
        "level": body.level,
        "title": title,
        "body": (body.body or "").strip()[:4000],
        "version": clean_text(body.version, 30) or None if body.kind == "update" else None,
        "items": _items(body.items) if body.kind == "update" else [],
        "action": clean_action(body.action),
        "action_label": clean_text(body.action_label, 40) or None,
        "published": body.published,
        "pinned": body.pinned,
        "expires_at": (_now() + timedelta(days=body.expires_in_days)).isoformat() if body.expires_in_days else None,
        "created_by": actor.id,
        "created_by_name": clean_text((actor.profile or {}).get("display_name"), 60) or None,
    }
    try:
        rows = await supabase.insert("announcements", row)
    except SupabaseError as error:
        raise _db_error(error) from error
    return rows[0] if rows else row


async def _get(announcement_id: UUID) -> dict:
    try:
        row = await supabase.select_one("announcements", {"id": f"eq.{announcement_id}", "select": FIELDS})
    except SupabaseError as error:
        raise _db_error(error) from error
    if not row:
        raise APIError(404, "not_found", "No encontrado.")
    return row


@router.patch("/admin/announcements/{announcement_id}")
async def admin_update(announcement_id: UUID, body: AnnouncementUpdate, actor: CurrentUser = Depends(require_admin)):
    current = await _get(announcement_id)
    _check_kind_permission(actor, current["kind"])
    changes: dict = {}
    if body.level is not None:
        changes["level"] = body.level
    if body.title is not None:
        changes["title"] = clean_text(body.title, 120)
    if body.body is not None:
        changes["body"] = body.body.strip()[:4000]
    if body.version is not None and current["kind"] == "update":
        changes["version"] = clean_text(body.version, 30) or None
    if body.items is not None and current["kind"] == "update":
        changes["items"] = _items(body.items)
    if body.action is not None:
        changes["action"] = clean_action(body.action)
    if body.action_label is not None:
        changes["action_label"] = clean_text(body.action_label, 40) or None
    if body.published is not None:
        changes["published"] = body.published
    if body.pinned is not None:
        changes["pinned"] = body.pinned
    if body.expires_in_days is not None:
        changes["expires_at"] = (
            (_now() + timedelta(days=body.expires_in_days)).isoformat() if body.expires_in_days else None
        )
    if not changes:
        raise APIError(400, "nothing_to_update", "No hay cambios.")
    changes["updated_at"] = _now().isoformat()
    try:
        rows = await supabase.update("announcements", {"id": f"eq.{announcement_id}"}, changes)
    except SupabaseError as error:
        raise _db_error(error) from error
    return rows[0] if rows else {**current, **changes}


@router.delete("/admin/announcements/{announcement_id}", status_code=204)
async def admin_delete(announcement_id: UUID, actor: CurrentUser = Depends(require_admin)):
    current = await _get(announcement_id)
    _check_kind_permission(actor, current["kind"])
    try:
        await supabase.delete("announcements", {"id": f"eq.{announcement_id}"})
    except SupabaseError as error:
        raise _db_error(error) from error
    return None
