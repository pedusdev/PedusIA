"""
Endpoints de autenticación y configuración pública.

El login (email + Google OAuth) lo gestiona Supabase Auth directamente desde el
navegador con la anon key. El backend:
- expone la configuración PÚBLICA necesaria (/config), incluido si Google está activado,
- crea las cuentas nuevas ya confirmadas (/auth/register) para no depender del correo
  de confirmación de Supabase (su servidor gratuito solo envía ~2 correos por hora y
  por eso fallaba el registro de la segunda persona),
- valida la sesión y devuelve el perfil (/auth/me).
"""
import logging
import re
import time

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from config import settings
from middleware.auth_middleware import CurrentUser, get_current_user
from middleware.rate_limiter import SlidingWindowLimiter
from routes.users import serialize_profile
from services.groq_service import EFFORTS, public_catalog
from services.search_service import search_enabled
from services.supabase_service import supabase
from utils.helpers import APIError, clean_text

logger = logging.getLogger("pedusia.auth")
router = APIRouter(tags=["auth"])

# Límites del registro: por IP (un instituto comparte IP) y en total (freno ante bots)
register_ip_limiter = SlidingWindowLimiter(limit=settings.REGISTER_IP_HOURLY_LIMIT, window=3600)
register_global_limiter = SlidingWindowLimiter(limit=settings.REGISTER_GLOBAL_HOURLY_LIMIT, window=3600)

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")

# Caché de los ajustes de Supabase Auth (para saber si Google está activado)
_auth_settings: dict = {"value": None, "checked": 0.0}


async def google_enabled() -> bool | None:
    """True/False si Supabase dice si Google está activado; None si no se pudo comprobar."""
    now = time.monotonic()
    if _auth_settings["checked"] and now - _auth_settings["checked"] < 300:
        return _auth_settings["value"]
    _auth_settings["checked"] = now
    value = None
    if settings.SUPABASE_URL and settings.SUPABASE_ANON_KEY:
        try:
            data = await supabase.auth_settings()
            if data is not None:
                value = bool((data.get("external") or {}).get("google"))
        except Exception as error:  # noqa: BLE001 - nunca romper /config
            logger.info("No se pudieron leer los ajustes de Supabase Auth: %s", error)
    _auth_settings["value"] = value
    return value


@router.get("/config")
async def public_config():
    """Configuración pública para el frontend (nunca incluye claves secretas)."""
    return {
        "supabase_url": settings.SUPABASE_URL,
        "supabase_anon_key": settings.SUPABASE_ANON_KEY,
        "contact_email": settings.CONTACT_EMAIL,
        "ultra_daily_limit": settings.ULTRA_DAILY_LIMIT,
        "peduscode_daily_limit": settings.PEDUSCODE_DAILY_LIMIT,
        "peduscode_max_agents": settings.PEDUSCODE_MAX_AGENTS,
        "ultramax_daily_limit": settings.ULTRAMAX_DAILY_LIMIT,
        "efforts": [{"id": key, "max_only": info["max_only"]} for key, info in EFFORTS.items()],
        "skills_max": settings.SKILLS_MAX_PER_USER,
        "web_search": search_enabled(),
        "web_search_mode": settings.WEB_SEARCH_MODE,
        "web_search_daily_limit": settings.WEB_SEARCH_DAILY_LIMIT,
        "register_mode": settings.REGISTER_MODE,
        "google_enabled": await google_enabled(),
        "feedback_daily_limit": settings.FEEDBACK_DAILY_LIMIT,
        "max_upload_mb": settings.MAX_UPLOAD_BYTES // (1024 * 1024),
        "vision_enabled": settings.VISION_ENABLED and bool(settings.MODEL_CHAIN_VISION),
        "max_attachments": settings.MAX_ATTACHMENTS,
        # PedusNotes (plan gratis con límite moderado; MAX tiene más margen)
        "notes_enabled": settings.NOTES_ENABLED,
        "notes_limits": {
            "daily": settings.NOTES_DAILY_LIMIT,
            "daily_max": settings.NOTES_DAILY_LIMIT_MAX,
            "notebooks": settings.NOTES_MAX_NOTEBOOKS,
            "notebooks_max": settings.NOTES_MAX_NOTEBOOKS_MAX,
            "sources": settings.NOTES_MAX_SOURCES,
            "sources_max": settings.NOTES_MAX_SOURCES_MAX,
        },
        "announcements_enabled": settings.ANNOUNCEMENTS_ENABLED,
        "moderation_enabled": settings.MODERATION_ENABLED,
        # Solo los modelos públicos: los Labs (admin/owner) llegan en el perfil
        "models": public_catalog(False),
        "configured": not settings.missing_required(),
    }


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=60)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=6, max_length=72)


def _client_ip(request: Request) -> str:
    # uvicorn se arranca con --proxy-headers: request.client ya es la IP real del usuario
    return (request.client.host if request.client else "") or "desconocida"


@router.post("/auth/register", status_code=201)
async def register(body: RegisterRequest, request: Request):
    """
    Crea una cuenta ya confirmada (modo REGISTER_MODE=direct). Después el navegador
    inicia sesión con email y contraseña. Errores: email_taken, weak_password,
    invalid_email, register_disabled, too_many_requests, register_failed.
    """
    if settings.REGISTER_MODE != "direct":
        raise APIError(400, "register_disabled", "El registro directo está desactivado.")
    if settings.missing_required():
        raise APIError(503, "not_configured", "El servidor no está configurado.")

    name = clean_text(body.name, 60)
    email = body.email.strip().lower()
    if not name:
        raise APIError(400, "name_required", "Escribe tu nombre.")
    if not EMAIL_RE.match(email):
        raise APIError(400, "invalid_email", "El email no es válido.")

    if not register_ip_limiter.allow(_client_ip(request)) or not register_global_limiter.allow("global"):
        raise APIError(429, "too_many_requests", "Se han creado muchas cuentas seguidas. Espera un poco.")

    try:
        status, data = await supabase.admin_create_user(email, body.password, {"full_name": name})
    except Exception as error:  # noqa: BLE001
        logger.warning("No se pudo contactar con Supabase Auth al registrar: %s", error)
        raise APIError(503, "auth_unavailable", "No se pudo crear la cuenta. Inténtalo de nuevo.") from error

    if status in (200, 201):
        return {"ok": True, "email": email}

    code = str(data.get("error_code") or data.get("code") or "").lower()
    message = str(data.get("msg") or data.get("message") or data.get("error_description") or data.get("error") or "")
    text = f"{code} {message}".lower()
    if "email_exists" in text or "already been registered" in text or "already registered" in text or \
            "user_already_exists" in text:
        raise APIError(409, "email_taken", "Ya existe una cuenta con ese email.")
    if "weak_password" in text or "password" in text and ("short" in text or "least" in text or "weak" in text):
        raise APIError(400, "weak_password", "La contraseña es demasiado débil.")
    if "email_address_invalid" in text or "invalid email" in text or "validate email" in text:
        raise APIError(400, "invalid_email", "El email no es válido.")
    if "database error" in text:
        logger.error("Supabase no pudo guardar el usuario (¿trigger de perfiles?): %s", message)
        raise APIError(500, "register_failed", "Error de la base de datos al crear la cuenta.",
                       detail="database_error")
    logger.warning("Registro rechazado por Supabase (%s): %s", status, message[:300])
    if status in (401, 403):
        raise APIError(503, "auth_unavailable", "El servidor no puede crear cuentas (revisa SUPABASE_SERVICE_KEY).")
    raise APIError(400 if status < 500 else 503, "register_failed", "No se pudo crear la cuenta.", detail=code or str(status))


@router.get("/auth/me")
async def me(user: CurrentUser = Depends(get_current_user)):
    """Valida la sesión y devuelve el perfil (403 'banned' si está suspendido)."""
    return {"user": {"id": user.id, "email": user.email}, "profile": serialize_profile(user.profile)}
