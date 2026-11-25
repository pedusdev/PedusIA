"""
Limitadores de uso:
1. Limitador general en memoria (ventana deslizante) contra abusos.
2. Límites diarios persistidos en Supabase (incremento atómico con funciones SQL):
   PedusGPT 2 PRO ULTRA, PedusCode, UltraMAX y búsqueda web.
"""
import logging
import time
from collections import defaultdict, deque

from config import settings
from middleware.auth_middleware import CurrentUser
from services.supabase_service import SupabaseError, supabase
from utils.helpers import APIError, next_reset_iso

logger = logging.getLogger("pedusia.limits")


class SlidingWindowLimiter:
    """Permite `limit` peticiones cada `window` segundos por clave."""

    def __init__(self, limit: int, window: float) -> None:
        self.limit = limit
        self.window = window
        self.hits: dict[str, deque] = defaultdict(deque)
        self._last_cleanup = time.time()

    def allow(self, key: str) -> bool:
        now = time.time()
        bucket = self.hits[key]
        while bucket and bucket[0] <= now - self.window:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        self._cleanup(now)
        return True

    def _cleanup(self, now: float) -> None:
        # Limpieza periódica para que la memoria no crezca indefinidamente
        if now - self._last_cleanup < 300:
            return
        self._last_cleanup = now
        for key in [k for k, v in self.hits.items() if not v or v[-1] <= now - self.window]:
            del self.hits[key]


# Límites generales
ip_limiter = SlidingWindowLimiter(limit=240, window=60)       # todas las peticiones /api por IP
chat_limiter = SlidingWindowLimiter(limit=20, window=60)      # mensajes de chat por usuario
upload_limiter = SlidingWindowLimiter(limit=30, window=60)    # subidas por usuario (varios adjuntos por mensaje)
title_limiter = SlidingWindowLimiter(limit=20, window=60)
code_limiter = SlidingWindowLimiter(limit=3, window=60)       # ejecuciones de PedusCode por usuario


def check_limit(limiter: SlidingWindowLimiter, key: str) -> None:
    if not limiter.allow(key):
        raise APIError(429, "too_many_requests", "Vas demasiado rápido. Espera un momento.")


async def consume_ultra_request(user: CurrentUser) -> dict:
    """
    Aplica las reglas del modelo ULTRA:
    - user  -> 403 (necesita Plan MAX)
    - owner -> sin límite
    - max/admin -> máximo ULTRA_DAILY_LIMIT al día (reinicio 00:00 UTC)
    Devuelve el uso actualizado.
    """
    limit = settings.ULTRA_DAILY_LIMIT
    if not user.has_ultra:
        raise APIError(403, "needs_max", "Necesitas el Plan MAX para usar PedusGPT 2 PRO ULTRA.")
    if user.is_owner:
        return {"unlimited": True, "used": 0, "limit": limit, "remaining": None}

    try:
        new_count = await supabase.rpc("consume_405b_request", {"p_user_id": user.id, "p_limit": limit})
    except SupabaseError as error:
        raise APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.") from error

    if new_count is None or int(new_count) < 0:
        raise APIError(
            429,
            "rate_limit",
            f"Has alcanzado tu límite de {limit} mensajes diarios con PedusGPT 2 PRO ULTRA. Se restablecerá mañana.",
            remaining=0,
            resets_at=next_reset_iso(),
        )
    used = int(new_count)
    return {"unlimited": False, "used": used, "limit": limit, "remaining": max(0, limit - used)}


async def refund_ultra_request(user: CurrentUser) -> None:
    """Devuelve una petición ULTRA si Groq falló antes de generar nada."""
    if user.is_owner or not user.has_ultra:
        return
    try:
        await supabase.rpc("refund_405b_request", {"p_user_id": user.id})
    except SupabaseError:
        pass


async def consume_code_run(user: CurrentUser) -> dict:
    """
    Reglas de PedusCode:
    - user  -> 403 (necesita Plan MAX)
    - owner -> sin límite
    - max/admin -> máximo PEDUSCODE_DAILY_LIMIT ejecuciones al día (reinicio 00:00 UTC)
    """
    limit = settings.PEDUSCODE_DAILY_LIMIT
    if not user.has_ultra:
        raise APIError(403, "needs_max", "Necesitas el Plan MAX para usar PedusCode.")
    if user.is_owner:
        return {"unlimited": True, "used": 0, "limit": limit, "remaining": None}
    try:
        new_count = await supabase.rpc("consume_code_run", {"p_user_id": user.id, "p_limit": limit})
    except SupabaseError as error:
        if "consume_code_run" in error.message or "PGRST202" in error.message:
            raise APIError(
                503, "schema_outdated",
                "Falta actualizar la base de datos: ejecuta de nuevo supabase/schema.sql en Supabase.",
            ) from error
        raise APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.") from error
    if new_count is None or int(new_count) < 0:
        raise APIError(
            429,
            "rate_limit",
            f"Has usado tus {limit} ejecuciones de PedusCode de hoy. Se restablecerán mañana.",
            remaining=0,
            resets_at=next_reset_iso(),
            limit=limit,
            feature="peduscode",
        )
    used = int(new_count)
    return {"unlimited": False, "used": used, "limit": limit, "remaining": max(0, limit - used)}


async def refund_code_run(user: CurrentUser) -> None:
    """Devuelve una ejecución de PedusCode si no se llegó a generar nada."""
    if user.is_owner or not user.has_ultra:
        return
    try:
        await supabase.rpc("refund_code_run", {"p_user_id": user.id})
    except SupabaseError:
        pass


async def consume_ultramax_run(user: CurrentUser) -> dict:
    """
    Reglas del esfuerzo UltraMAX (borrador + revisión + respuesta final = 3 llamadas):
    - user  -> 403 (necesita Plan MAX)
    - owner -> sin límite
    - max/admin -> máximo ULTRAMAX_DAILY_LIMIT respuestas al día (reinicio 00:00 UTC)
    """
    limit = settings.ULTRAMAX_DAILY_LIMIT
    if not user.has_ultra:
        raise APIError(403, "needs_max", "Necesitas el Plan MAX para usar el esfuerzo UltraMAX.")
    if user.is_owner:
        return {"unlimited": True, "used": 0, "limit": limit, "remaining": None}
    try:
        new_count = await supabase.rpc("consume_ultramax_run", {"p_user_id": user.id, "p_limit": limit})
    except SupabaseError as error:
        if "consume_ultramax_run" in error.message or "PGRST202" in error.message:
            raise APIError(
                503, "schema_outdated",
                "Falta actualizar la base de datos: ejecuta de nuevo supabase/schema.sql en Supabase.",
            ) from error
        raise APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.") from error
    if new_count is None or int(new_count) < 0:
        raise APIError(
            429,
            "rate_limit",
            f"Has usado tus {limit} respuestas UltraMAX de hoy. Se restablecerán mañana.",
            remaining=0,
            resets_at=next_reset_iso(),
            limit=limit,
            feature="ultramax",
        )
    used = int(new_count)
    return {"unlimited": False, "used": used, "limit": limit, "remaining": max(0, limit - used)}


async def refund_ultramax_run(user: CurrentUser) -> None:
    """Devuelve un uso de UltraMAX si no se llegó a generar nada."""
    if user.is_owner or not user.has_ultra:
        return
    try:
        await supabase.rpc("refund_ultramax_run", {"p_user_id": user.id})
    except SupabaseError:
        pass


async def consume_search_request(user: CurrentUser) -> dict:
    """
    Cupo de búsquedas COMPLETAS (con buscadores premium como Tavily/Exa) para todos los
    roles salvo el owner: WEB_SEARCH_DAILY_LIMIT al día (reinicio 00:00 UTC).
    Devuelve el uso actualizado con "allowed": True, o {"allowed": False, "reason": ...}
    si hoy ya no quedan ("limit") o la base de datos no está actualizada ("unavailable").
    En ambos casos se sigue buscando, pero solo con los buscadores gratuitos.
    """
    limit = settings.WEB_SEARCH_DAILY_LIMIT
    if user.is_owner:
        return {"allowed": True, "unlimited": True, "used": 0, "limit": limit, "remaining": None}
    try:
        new_count = await supabase.rpc("consume_search_request", {"p_user_id": user.id, "p_limit": limit})
    except SupabaseError as error:
        logger.warning("No se pudo contar la búsqueda web (¿falta ejecutar schema.sql?): %s", error.message)
        return {"allowed": False, "reason": "unavailable"}
    if new_count is None or int(new_count) < 0:
        return {"allowed": False, "reason": "limit", "limit": limit, "remaining": 0}
    used = int(new_count)
    return {"allowed": True, "unlimited": False, "used": used, "limit": limit, "remaining": max(0, limit - used)}


async def refund_search_request(user: CurrentUser) -> None:
    """Devuelve una búsqueda si los buscadores no dieron ningún resultado."""
    if user.is_owner:
        return
    try:
        await supabase.rpc("refund_search_request", {"p_user_id": user.id})
    except SupabaseError:
        pass


async def consume_notes_action(user: CurrentUser) -> dict:
    """
    PedusNotes (para todos los planes): NOTES_DAILY_LIMIT acciones de IA al día en el plan gratis
    y NOTES_DAILY_LIMIT_MAX con Plan MAX/admin. El owner no tiene límite. Reinicio a las 00:00 UTC.
    """
    from middleware.auth_middleware import notes_limit_for  # import local: evita ciclos

    limit = notes_limit_for(user.role)
    if user.is_owner:
        return {"unlimited": True, "used": 0, "limit": limit, "remaining": None}
    try:
        new_count = await supabase.rpc("consume_notes_action", {"p_user_id": user.id, "p_limit": limit})
    except SupabaseError as error:
        if "consume_notes_action" in error.message or "PGRST202" in error.message:
            raise APIError(
                503, "schema_outdated",
                "Falta actualizar la base de datos: ejecuta de nuevo supabase/schema.sql en Supabase.",
            ) from error
        raise APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.") from error
    if new_count is None or int(new_count) < 0:
        raise APIError(
            429,
            "rate_limit",
            f"Has usado tus {limit} acciones de PedusNotes de hoy. Se restablecerán mañana.",
            remaining=0,
            resets_at=next_reset_iso(),
            limit=limit,
            feature="notes",
        )
    used = int(new_count)
    return {"unlimited": False, "used": used, "limit": limit, "remaining": max(0, limit - used)}


async def refund_notes_action(user: CurrentUser) -> None:
    """Devuelve una acción de PedusNotes si la IA falló y no se generó nada."""
    if user.is_owner:
        return
    try:
        await supabase.rpc("refund_notes_action", {"p_user_id": user.id})
    except SupabaseError:
        pass


notes_limiter = SlidingWindowLimiter(limit=12, window=60)       # acciones de IA de PedusNotes por usuario
notes_source_limiter = SlidingWindowLimiter(limit=20, window=60)  # fuentes añadidas por usuario
