"""
Chat con streaming (Server-Sent Events) y generación automática de títulos.

Modo pensar: el razonamiento del modelo se envía en directo (eventos "reasoning")
separado de la respuesta (eventos "token"). Niveles de esfuerzo:
  low / medium / high  -> reasoning_effort de Groq
  ultra                -> modelo más potente + razonamiento a fondo (Plan MAX)
  ultramax             -> borrador + revisión crítica + respuesta final (Plan MAX, límite diario)
Skills: el usuario puede elegir hasta 3 a mano o dejar que un modelo rápido
elija las que encajan con el mensaje (eventos "skills").
Búsqueda web automática: si el mensaje necesita datos actuales, se busca en internet
(Tavily / Exa) y la respuesta cita las fuentes (eventos "search", "sources",
"search_limit" y "search_failed"). Límite diario para todos salvo el owner.
Imágenes: hasta MAX_ATTACHMENTS adjuntos por mensaje. Las imágenes de los últimos
mensajes se descargan en el servidor y se envían en base64 a una cadena de modelos con
visión (Groq → NVIDIA → Mistral), así la IA puede verlas siempre (evento "vision").
Modelos Labs: modelos de prueba solo para admin y owner (NVIDIA NIM).
"""
import asyncio
import logging
import re
import time
from typing import AsyncIterator, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from config import settings
from middleware.auth_middleware import CurrentUser, get_current_user
from middleware.rate_limiter import (
    chat_limiter,
    check_limit,
    consume_ultra_request,
    consume_search_request,
    consume_ultramax_run,
    refund_search_request,
    refund_ultra_request,
    refund_ultramax_run,
    title_limiter,
)
from routes.conversations import get_owned_conversation, touch_conversation
from services.groq_service import (
    EFFORTS,
    MODEL_CATALOG,
    ULTRA_MODEL,
    GroqError,
    base_model,
    groq_service,
    model_allowed,
    reasoning_chain,
)
from services.skills_service import (
    build_skills_block,
    bump_uses,
    load_active_skills_meta,
    load_skills_content,
    route_skills,
)
from services import moderation_service, search_service, vision_service
from services.supabase_service import SupabaseError, supabase
from utils.helpers import IMAGE_TYPES, APIError, clean_text, sse, truncate_words
from utils.system_prompts import (
    TITLE_SYSTEM_PROMPT,
    ULTRA_ADDENDUM,
    ULTRAMAX_DRAFT,
    ULTRAMAX_FINAL,
    ULTRAMAX_REVIEW,
    build_system_prompt,
)

logger = logging.getLogger("pedusia.chat")
router = APIRouter(tags=["chat"])

HISTORY_FIELDS_BASE = "id,role,content,file_url,file_type,file_name,file_text,created_at"
HISTORY_FIELDS = HISTORY_FIELDS_BASE + ",files"
MAX_SAVED_REASONING = 40000

EffortName = Literal["low", "medium", "high", "ultra", "ultramax"]


class ChatRequest(BaseModel):
    conversation_id: UUID
    message: str = Field("", max_length=settings.MAX_MESSAGE_CHARS)
    model: str = "pedus-gpt-2"
    # Adjuntos ya subidos con /files/upload (varias imágenes, PDF o texto a la vez)
    files: list[UUID] = Field(default_factory=list, max_length=settings.MAX_ATTACHMENTS)
    # Compatibilidad con la versión anterior (un solo adjunto; p. ej. una pestaña sin recargar)
    file_id: Optional[UUID] = None
    regenerate: bool = False
    # Modo pensar: mostrar el razonamiento y usar el nivel de esfuerzo elegido
    think: bool = False
    effort: Optional[EffortName] = None
    # Skills elegidas a mano (máx. 3) y selección automática
    skill_ids: list[UUID] = Field(default_factory=list, max_length=3)
    auto_skills: bool = True
    # Botón 🌐 del compositor: False = no buscar en internet en este mensaje
    web_search: bool = True


class TitleRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[UUID] = None


# --------------------------------------------------------------------------
# Construcción del contexto
# --------------------------------------------------------------------------

async def load_history(conversation_id: str) -> list[dict]:
    """Últimos N mensajes de la conversación en orden cronológico."""
    params = {
        "conversation_id": f"eq.{conversation_id}",
        "role": "neq.system",
        "order": "created_at.desc",
        "limit": settings.HISTORY_LIMIT,
    }
    try:
        rows, _ = await supabase.select("messages", {**params, "select": HISTORY_FIELDS})
    except SupabaseError as error:
        # Base de datos sin la columna "files" (schema.sql antiguo): leer sin ella
        text = error.message.lower()
        if not any(key in text for key in ("files", "42703", "pgrst204", "does not exist")):
            raise
        rows, _ = await supabase.select("messages", {**params, "select": HISTORY_FIELDS_BASE})
    return list(reversed(rows))


def message_files(message: dict) -> list[dict]:
    """Adjuntos de un mensaje: la lista nueva ("files") o el adjunto único de versiones anteriores."""
    files = message.get("files")
    if isinstance(files, list) and files:
        return [f for f in files if isinstance(f, dict) and f.get("file_name")]
    if message.get("file_name"):
        return [{
            "file_url": message.get("file_url"),
            "file_type": message.get("file_type"),
            "file_name": message.get("file_name"),
            "has_text": bool(message.get("file_text")),
        }]
    return []


def is_image(file: dict) -> bool:
    return (file.get("file_type") or "") in IMAGE_TYPES


def collect_images(history: list[dict]) -> list[dict]:
    """
    Imágenes que se enviarán a la IA: las de los últimos VISION_HISTORY_MESSAGES mensajes
    del usuario (las más recientes primero), como mucho VISION_MAX_IMAGES.
    Así se puede seguir preguntando por una foto enviada unos mensajes antes.
    """
    if not settings.VISION_ENABLED or not settings.MODEL_CHAIN_VISION:
        return []
    found: list[dict] = []
    user_messages = [m for m in history if m.get("role") == "user"][-settings.VISION_HISTORY_MESSAGES:]
    for message in reversed(user_messages):
        for file in message_files(message):
            if is_image(file) and file.get("file_url") and len(found) < settings.VISION_MAX_IMAGES:
                found.append({"message_id": message["id"], "file_url": file["file_url"],
                              "file_type": file["file_type"], "file_name": file["file_name"]})
    return found


def message_to_model_content(message: dict, images: list[str] | None, vision_down: bool = False):
    """
    Convierte un mensaje guardado en el contenido que entiende el modelo.
    `images`: data URLs de las imágenes de este mensaje que el modelo PUEDE ver.
    `vision_down`: ningún modelo con visión respondió (se avisa al modelo para que lo diga claro).
    """
    text = message.get("content") or ""
    files = message_files(message)
    text_files = [f for f in files if not is_image(f)]
    image_files = [f for f in files if is_image(f)]

    if message.get("file_text") and text_files:
        names = ", ".join(f["file_name"] for f in text_files)
        limit = settings.MAX_FILE_CONTEXT_CHARS * max(1, min(len(text_files), 3))
        snippet = message["file_text"][:limit]
        text += f"\n\n[Archivo(s) adjunto(s): {names}]\n<<<CONTENIDO DEL ARCHIVO\n{snippet}\nFIN DEL ARCHIVO>>>"
    for file in text_files:
        if not message.get("file_text") or file.get("has_text") is False:
            text += f"\n\n[Archivo adjunto: {file['file_name']} — no se pudo extraer texto.]"

    seen = len(images or [])
    if image_files:
        names = ", ".join(f"«{f['file_name']}»" for f in image_files)
        if seen:
            plural = "imagen" if seen == 1 else f"{seen} imágenes"
            text += f"\n\n[El usuario adjuntó {plural} ({names}). Las tienes justo aquí: míralas con atención.]"
        elif vision_down:
            text += (f"\n\n[El usuario adjuntó imagen(es) ({names}), pero ahora mismo no se han podido abrir. "
                     "Díselo con naturalidad y pídele que vuelva a intentarlo en un momento. No inventes su contenido.]")
        else:
            text += (f"\n\n[En este mensaje anterior el usuario adjuntó imagen(es) ({names}) que ya no están en "
                     "tu contexto. Si te pregunta por ellas, pídele que las vuelva a enviar.]")
    if not text.strip():
        text = "Echa un vistazo al archivo adjunto y dime qué ves."
    if images:
        return [{"type": "text", "text": text}, *({"type": "image_url", "image_url": {"url": url}} for url in images)]
    return text


VISION_NOTE = (
    "IMÁGENES: en esta conversación hay {n} imagen(es) adjunta(s) que PUEDES VER (van incluidas en los "
    "mensajes del usuario). Analízalas con detalle: describe lo relevante, lee el texto que aparezca "
    "(ejercicios, apuntes, capturas) y responde a lo que pide el usuario. Nunca digas que no puedes ver "
    "imágenes. Si una imagen está borrosa o cortada, dilo y explica qué parte no se distingue."
)


def build_groq_messages(
    profile: dict, history: list[dict], model_key: str, images: dict[str, list[str]] | None = None,
    skills_block: str = "", search_block: str = "", vision_down: bool = False,
) -> list[dict]:
    """
    [system_prompt (+ skills), ...historial, (resultados de búsqueda)].
    `images`: {message_id: [data_url...]} con las imágenes que se incluyen (vacío = solo texto).
    """
    images = images or {}
    is_new = not any(m["role"] == "assistant" for m in history)
    system = build_system_prompt(profile, MODEL_CATALOG[model_key]["name"], is_new)
    if skills_block:
        system += "\n\n" + skills_block
    total_images = sum(len(v) for v in images.values())
    if total_images:
        system += "\n\n" + VISION_NOTE.format(n=total_images)
    messages = [{"role": "system", "content": system}]
    last_index = len(history) - 1
    for index, message in enumerate(history):
        own = images.get(message.get("id")) if message["role"] == "user" else None
        down = vision_down and index == last_index
        messages.append({"role": message["role"], "content": message_to_model_content(message, own, down)})
    if search_block:
        # Al final, junto a la pregunta, para que el modelo le preste más atención
        messages.append({"role": "system", "content": search_block})
    return messages


def recent_context(history: list[dict], limit: int = 4) -> str:
    """Resumen de los últimos mensajes (para el revisor de UltraMAX)."""
    lines = []
    for message in history[-(limit + 1):-1]:
        who = "Usuario" if message["role"] == "user" else "Asistente"
        lines.append(f"{who}: {clean_text(message.get('content'), 1500)}")
    return "\n".join(lines) or "(sin mensajes anteriores)"


# --------------------------------------------------------------------------
# Generadores de respuesta
# --------------------------------------------------------------------------

def chains_for(model_key: str, effort_key: str | None) -> dict:
    """
    Cadenas de modelos de una respuesta:
      text   -> cadena normal (o la de razonamiento/profunda según el esfuerzo)
      vision -> modelos con visión (los más potentes para Ultra, UltraMAX y Labs)
      deep   -> cadena de UltraMAX (borrador y respuesta final)
      review -> revisor de UltraMAX
    Los Labs usan SOLO modelos de NVIDIA NIM en todas las fases.
    """
    info = MODEL_CATALOG[model_key]
    cfg = EFFORTS.get(effort_key) if effort_key else None
    labs = info["tier"] == "labs"
    if labs:
        return {
            "text": info["chain"],  # los Labs ya son lo más potente: siempre su propia cadena
            "vision": settings.MODEL_CHAIN_VISION_LABS,
            "deep": info["chain"],
            "review": settings.MODEL_CHAIN_REVIEW_LABS,
        }
    if cfg:
        text = settings.MODEL_CHAIN_DEEP if cfg["deep"] else reasoning_chain(info["chain"], info["tier"])
    else:
        text = info["chain"]
    strong = bool(cfg and cfg["deep"])
    return {
        "text": text,
        "vision": settings.MODEL_CHAIN_VISION_DEEP if strong else settings.MODEL_CHAIN_VISION,
        "deep": settings.MODEL_CHAIN_DEEP,
        "review": settings.MODEL_CHAIN_REVIEW,
    }


async def stream_with_fallback(
    messages: list[dict],
    chain: list[str],
    *,
    require_content: bool = True,
    **kwargs,
) -> AsyncIterator[dict]:
    """
    Igual que groq_service.stream_events, pero más resistente:
    - Si un modelo se corta DESPUÉS de empezar a pensar pero ANTES de escribir la respuesta
      (típico de los modelos gigantes de NVIDIA), se sigue con el siguiente de la cadena en vez de fallar.
    - Con require_content, si un modelo termina sin escribir nada (gastó todos los tokens pensando),
      también se prueba el siguiente.
    Emite {"type": "switch"} al cambiar de modelo a mitad.
    """
    remaining = list(chain)
    last_error: GroqError | None = None
    while remaining:
        current: str | None = None
        wrote = False
        stream = groq_service.stream_events(messages, remaining, **kwargs)
        try:
            async for event in stream:
                if event["type"] == "model":
                    current = event["id"]
                elif event["type"] == "content" and event.get("text"):
                    wrote = True
                yield event
            if wrote or not require_content:
                return
            last_error = GroqError(502, "empty_answer", f"{current} no escribió la respuesta",
                                   "La IA no llegó a escribir la respuesta. Intenta de nuevo.")
            logger.warning("%s terminó sin escribir la respuesta. Probando el siguiente modelo.", current)
        except GroqError as error:
            if wrote or current is None:
                raise
            last_error = error
            logger.warning("%s se cortó antes de responder (%s). Probando el siguiente modelo.",
                           current, error.message[:160])
        finally:
            await stream.aclose()
        # Quitar de la cadena el modelo que falló (y los anteriores, que ya se probaron)
        index = next((i for i, model in enumerate(remaining) if base_model(model) == current), None)
        if index is None:
            break
        remaining = remaining[index + 1:]
        if remaining:
            yield {"type": "switch"}
    raise last_error or GroqError(500, "no_models", "Ningún modelo disponible")


async def single_pass(
    text_messages: list[dict],
    vision_messages: list[dict] | None,
    model_key: str,
    effort_key: str | None,
    on_vision_fail=None,
) -> AsyncIterator[dict]:
    """Una sola llamada (con la cadena de visión primero si hay imágenes). Emite eventos de groq_service."""
    info = MODEL_CATALOG[model_key]
    cfg = EFFORTS.get(effort_key) if effort_key else None
    chains = chains_for(model_key, effort_key)
    model_deep = bool(info.get("deep"))
    if cfg:
        level, tokens, show, deep = cfg["level"], cfg["tokens"], True, cfg["deep"] or model_deep
    else:
        level, tokens, show, deep = info.get("reasoning_effort"), settings.MAX_TOKENS, False, model_deep
    if info["tier"] == "labs" and not cfg:
        tokens = max(settings.MAX_TOKENS, 8192)
    # En los esfuerzos profundos y los Labs no se espera eternamente a un modelo de NVIDIA en cola
    read_timeout = settings.ULTRAMAX_NVIDIA_WAIT if (deep or info["tier"] == "labs") else None

    def with_addendum(messages: list[dict]) -> list[dict]:
        if effort_key == "ultra":
            return [*messages, {"role": "system", "content": ULTRA_ADDENDUM}]
        return messages

    if vision_messages:
        emitted = False
        try:
            async for event in stream_with_fallback(
                with_addendum(vision_messages), chains["vision"],
                effort=level, show_reasoning=show, max_tokens=tokens, deep=deep, read_timeout=read_timeout,
            ):
                if event["type"] in ("content", "reasoning"):
                    emitted = True
                yield event
            return
        except GroqError as error:
            if emitted:
                raise
            logger.warning("Ningún modelo con visión disponible (%s). Usando solo texto.", error.message)
            if on_vision_fail is not None:
                text_messages = on_vision_fail()
            yield {"type": "vision_failed"}
    async for event in stream_with_fallback(
        with_addendum(text_messages), chains["text"], effort=level, show_reasoning=show, max_tokens=tokens,
        deep=deep, read_timeout=read_timeout,
    ):
        yield event


async def ultramax_pass(
    text_messages: list[dict],
    vision_messages: list[dict] | None,
    history: list[dict],
    model_key: str = "pedus-gpt-2",
    on_vision_fail=None,
) -> AsyncIterator[dict]:
    """
    UltraMAX en tres fases. El borrador y la revisión se muestran dentro del bloque
    de pensamiento (como razonamiento); solo la fase final es la respuesta.

    Diseñado para no fallar nunca por un solo modelo:
    - Borrador: si un modelo se corta, se prueba el siguiente; si tarda demasiado
      (ULTRAMAX_DRAFT_SECONDS), se sigue con lo que haya escrito o pensado.
    - Revisión: opcional; si falla o tarda más de ULTRAMAX_REVIEW_SECONDS, se sigue sin ella.
    - Final: el modelo ya tiene borrador y revisión, así que responde sin volver a pensar
      (mucho más rápido) y, si uno falla antes de escribir, se prueba el siguiente.
    """
    cfg = EFFORTS["ultramax"]
    chains = chains_for(model_key, "ultramax")
    nvidia_wait = settings.ULTRAMAX_NVIDIA_WAIT
    last_user = clean_text(history[-1].get("content") if history else "", 6000) or "(archivo adjunto)"

    # Fase 1: borrador (con las imágenes si las hay)
    yield {"type": "phase", "phase": "draft"}
    draft_parts: list[str] = []
    thought_parts: list[str] = []
    draft_started = time.monotonic()
    sources = []
    if vision_messages:
        sources.append((vision_messages, chains["vision"]))
    sources.append((text_messages, chains["deep"]))
    for index, (messages, chain) in enumerate(sources):
        if index and vision_messages and on_vision_fail is not None:
            messages = on_vision_fail()
            text_messages = messages
        stream = stream_with_fallback(
            [*messages, {"role": "system", "content": ULTRAMAX_DRAFT}], chain, require_content=False,
            effort=cfg["level"], show_reasoning=True, max_tokens=cfg["tokens"], deep=True, read_timeout=nvidia_wait,
        )
        try:
            async for event in stream:
                if event["type"] == "content":
                    draft_parts.append(event["text"])
                    yield {"type": "reasoning", "text": event["text"]}
                elif event["type"] == "reasoning":
                    thought_parts.append(event["text"])
                    yield event
                elif event["type"] == "switch":
                    yield {"type": "reasoning", "text": "\n\n"}
                else:
                    yield event
                if time.monotonic() - draft_started > settings.ULTRAMAX_DRAFT_SECONDS:
                    logger.info("Borrador de UltraMAX cortado por tiempo (%ss).", settings.ULTRAMAX_DRAFT_SECONDS)
                    break
            break
        except GroqError as error:
            if draft_parts or thought_parts:
                logger.warning("Borrador de UltraMAX incompleto (%s). Se sigue con lo que hay.", error.message[:160])
                break
            if index == len(sources) - 1:
                raise
            logger.warning("Visión no disponible en UltraMAX (%s). Usando solo texto.", error.message)
            yield {"type": "vision_failed"}
        finally:
            await stream.aclose()
    draft = "".join(draft_parts).strip()
    if not draft:
        # El modelo solo llegó a pensar: su razonamiento sirve como borrador
        draft = "".join(thought_parts).strip()[-10000:]

    # Fase 2: revisión crítica con otro modelo (si falla o tarda demasiado, se sigue sin revisión)
    yield {"type": "phase", "phase": "review"}
    review_parts: list[str] = []
    review_messages = [
        {"role": "system", "content": ULTRAMAX_REVIEW},
        {"role": "user", "content": (
            f"CONVERSACIÓN RECIENTE:\n{recent_context(history)}\n\n"
            f"PETICIÓN DEL ESTUDIANTE:\n{last_user}\n\nBORRADOR:\n{draft[:14000] or '(vacío)'}"
        )},
    ]
    review_started = time.monotonic()
    stream = stream_with_fallback(
        review_messages, chains["review"], effort="medium", show_reasoning=False, max_tokens=3072,
        read_timeout=nvidia_wait, max_wait=10,
    )
    try:
        async for event in stream:
            if event["type"] == "content":
                review_parts.append(event["text"])
                yield {"type": "reasoning", "text": event["text"]}
            elif event["type"] in ("alive", "waiting"):
                yield event
            if time.monotonic() - review_started > settings.ULTRAMAX_REVIEW_SECONDS:
                logger.info("Revisión de UltraMAX cortada por tiempo (%ss).", settings.ULTRAMAX_REVIEW_SECONDS)
                break
    except GroqError as error:
        logger.warning("Revisión de UltraMAX no disponible: %s", error.message)
    finally:
        await stream.aclose()
    review = "".join(review_parts).strip() or "(sin revisión disponible: repasa tú mismo el borrador)"

    # Fase 3: respuesta final (con las imágenes si un modelo con visión pudo verlas).
    # Ya está todo pensado: se pide poco razonamiento para que empiece a escribir enseguida.
    yield {"type": "phase", "phase": "final"}
    final_note = {"role": "system", "content": ULTRAMAX_FINAL.format(draft=draft[:12000] or "(vacío)",
                                                                      review=review[:6000])}
    final_sources = []
    if vision_messages:
        final_sources.append(([*vision_messages, final_note], chains["vision"]))
    final_sources.append(([*text_messages, final_note], chains["deep"]))
    for index, (messages, chain) in enumerate(final_sources):
        emitted = False
        try:
            async for event in stream_with_fallback(
                messages, chain, effort="low", show_reasoning=False, max_tokens=cfg["tokens"],
                read_timeout=nvidia_wait,
            ):
                if event["type"] == "content":
                    emitted = True
                yield event
            return
        except GroqError:
            if emitted or index == len(final_sources) - 1:
                raise


# --------------------------------------------------------------------------
# Guardado
# --------------------------------------------------------------------------

def combined_file_text(rows: list[dict]) -> str | None:
    """Texto extraído de todos los adjuntos (PDF/TXT), cada uno con su nombre."""
    parts = [
        (row["file_name"], row.get("extracted_text") or "")
        for row in rows if row.get("extracted_text")
    ]
    if not parts:
        return None
    if len(parts) == 1 and len(rows) == 1:
        return parts[0][1]
    per_file = max(2000, settings.MAX_FILE_CONTEXT_CHARS * 2 // len(parts))
    return "\n\n".join(f"### {name}\n{content[:per_file]}" for name, content in parts)


async def insert_user_message(message: dict) -> str:
    """Guarda el mensaje del usuario. Sin la columna "files" (schema.sql antiguo) guarda solo el primer adjunto."""
    try:
        saved = await supabase.insert("messages", message)
    except SupabaseError as error:
        text = error.message.lower()
        if "files" not in message or not any(k in text for k in ("files", "pgrst204", "42703", "does not exist")):
            raise
        logger.warning("La tabla messages no tiene la columna files: ejecuta schema.sql para guardar varios adjuntos.")
        saved = await supabase.insert("messages", {k: v for k, v in message.items() if k != "files"})
    return saved[0]["id"]


async def insert_assistant(row: dict, extra: dict) -> str | None:
    """Guarda la respuesta. Si la base de datos aún no tiene las columnas nuevas, guarda lo básico."""
    try:
        rows = await supabase.insert("messages", {**row, **extra})
        return rows[0]["id"]
    except SupabaseError as error:
        text = error.message.lower()
        if extra and any(
            key in text for key in ("reasoning", "thinking_ms", "effort", "skills", "sources", "pgrst204", "42703")
        ):
            # Primero sin las fuentes (columna más nueva) y, si aún falla, solo lo básico
            if "sources" in extra:
                try:
                    reduced = {k: v for k, v in extra.items() if k != "sources"}
                    rows = await supabase.insert("messages", {**row, **reduced})
                    return rows[0]["id"]
                except SupabaseError:
                    pass
            rows = await supabase.insert("messages", row)
            return rows[0]["id"]
        raise


# --------------------------------------------------------------------------
# Endpoint de streaming
# --------------------------------------------------------------------------

@router.post("/chat/stream")
async def chat_stream(body: ChatRequest, user: CurrentUser = Depends(get_current_user)):
    check_limit(chat_limiter, user.id)
    if body.model not in MODEL_CATALOG:
        raise APIError(400, "invalid_model", "Modelo no válido.")
    if not model_allowed(body.model, user.is_admin):
        # Modelos Labs: solo admin y owner
        raise APIError(403, "labs_only", "Este modelo de prueba solo está disponible para administradores.")

    conversation_id = str(body.conversation_id)
    await get_owned_conversation(conversation_id, user.id)
    text = clean_text(body.message, settings.MAX_MESSAGE_CHARS)

    # Nivel de esfuerzo (solo con el modo pensar activado)
    effort_key = (body.effort or "medium") if body.think else None
    if effort_key and EFFORTS[effort_key]["max_only"] and not user.has_ultra:
        raise APIError(403, "needs_max", "Los esfuerzos Ultra y UltraMAX son exclusivos del Plan MAX.")
    multipass = bool(effort_key and EFFORTS[effort_key]["multipass"])

    # Archivos adjuntos (deben pertenecer al usuario; se respeta el orden en que se adjuntaron)
    file_rows: list[dict] = []
    if not body.regenerate:
        requested = list(body.files) or ([body.file_id] if body.file_id else [])
        if requested:
            wanted = list(dict.fromkeys(str(file_id) for file_id in requested))
            try:
                rows, _ = await supabase.select(
                    "uploaded_files",
                    {"id": f"in.({','.join(wanted)})", "user_id": f"eq.{user.id}", "select": "*"},
                )
            except SupabaseError as error:
                raise APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.") from error
            by_id = {str(row["id"]): row for row in rows}
            file_rows = [by_id[file_id] for file_id in wanted if file_id in by_id]
            if len(file_rows) != len(wanted):
                raise APIError(404, "file_not_found", "No se encontró el archivo adjunto.")
        if not text and not file_rows:
            raise APIError(400, "empty_message", "Escribe un mensaje.")

    # Moderación automática: puede avisar, borrar el mensaje (no se guarda ni llega a la IA)
    # o suspender la cuenta. Las autolesiones se responden con apoyo, nunca con castigos.
    verdict = moderation_service.Verdict()
    if text and not body.regenerate:
        verdict = await moderation_service.moderate(user, text, source="chat")
    safety_block = ""
    if verdict.action == "support":
        safety_block = moderation_service.support_block()
    elif verdict.action == "warn":
        safety_block = moderation_service.warn_block()

    # 1-2. Permisos del modelo, límite diario de ULTRA y de UltraMAX
    ultra_info = await consume_ultra_request(user) if body.model == ULTRA_MODEL else None
    ultramax_info = None
    if multipass:
        try:
            ultramax_info = await consume_ultramax_run(user)
        except APIError:
            if ultra_info is not None:
                await refund_ultra_request(user)
            raise

    async def refund_all() -> None:
        if ultra_info is not None:
            await refund_ultra_request(user)
        if ultramax_info is not None:
            await refund_ultramax_run(user)

    # 3-4. Guardar mensaje del usuario y cargar historial
    try:
        if body.regenerate:
            history = await load_history(conversation_id)
            trailing = []
            while history and history[-1]["role"] == "assistant":
                trailing.append(history.pop())
            if not history or history[-1]["role"] != "user":
                raise APIError(400, "nothing_to_regenerate", "No hay ningún mensaje para regenerar.")
            if trailing:
                ids = ",".join(m["id"] for m in trailing)
                await supabase.delete("messages", {"id": f"in.({ids})", "conversation_id": f"eq.{conversation_id}"})
            user_message_id = history[-1]["id"]
        else:
            new_message = {
                "conversation_id": conversation_id,
                "role": "user",
                "content": text,
            }
            if file_rows:
                first = file_rows[0]
                # Columnas de siempre (primer adjunto) + lista completa en "files"
                new_message.update({
                    "file_url": first["file_url"],
                    "file_type": first["file_type"],
                    "file_name": first["file_name"],
                    "file_text": combined_file_text(file_rows),
                    "files": [
                        {
                            "id": str(row["id"]),
                            "file_url": row["file_url"],
                            "file_type": row["file_type"],
                            "file_name": row["file_name"],
                            "file_size": row.get("file_size"),
                            "has_text": bool(row.get("extracted_text")),
                        }
                        for row in file_rows
                    ],
                })
            user_message_id = await insert_user_message(new_message)
            if file_rows:
                ids = ",".join(str(row["id"]) for row in file_rows)
                await supabase.update("uploaded_files", {"id": f"in.({ids})"}, {"message_id": user_message_id})
            history = await load_history(conversation_id)
    except APIError:
        await refund_all()
        raise
    except SupabaseError as error:
        await refund_all()
        raise APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.") from error

    # Skills disponibles (solo Plan MAX)
    catalog = await load_active_skills_meta(user.id) if user.has_ultra else []
    catalog_ids = {skill["id"] for skill in catalog}
    manual_ids = [str(i) for i in body.skill_ids if str(i) in catalog_ids]

    last = history[-1] if history else {}
    # Imágenes de los últimos mensajes que la IA debe poder ver
    vision_images = collect_images(history)

    async def event_stream():
        parts: list[str] = []
        reasoning_parts: list[str] = []
        used_skills: list[dict] = []
        used_sources: list[dict] = []
        state = {"saved": False, "think_ms": None}
        started_at = time.monotonic()

        def thinking_ms() -> int | None:
            if not effort_key:
                return None
            if state["think_ms"] is not None:
                return state["think_ms"]
            return int((time.monotonic() - started_at) * 1000)

        async def save_assistant() -> str | None:
            if state["saved"]:
                return None
            state["saved"] = True
            content = "".join(parts).strip()
            if not content:
                return None
            extra = {}
            reasoning = "".join(reasoning_parts).strip()
            if effort_key:
                extra = {"reasoning": reasoning[:MAX_SAVED_REASONING] or None, "thinking_ms": thinking_ms(),
                         "effort": effort_key}
            if used_skills:
                extra["skills"] = used_skills
            if used_sources:
                extra["sources"] = used_sources
            try:
                message_id = await insert_assistant(
                    {"conversation_id": conversation_id, "role": "assistant", "content": content}, extra
                )
                await touch_conversation(conversation_id, {"model_used": body.model})
                return message_id
            except SupabaseError as error:
                logger.error("No se pudo guardar la respuesta: %s", error.message)
                return None

        yield sse({
            "type": "start", "user_message_id": user_message_id, "model": body.model, "ultra": ultra_info,
            "ultramax": ultramax_info, "think": bool(effort_key), "effort": effort_key,
        })
        if verdict.action in ("warn", "support"):
            yield sse({"type": "moderation", **verdict.public()})
        last_ping = time.monotonic()
        try:
            # Skills: las elegidas a mano o las que el selector considere útiles
            chosen_ids = manual_ids
            auto_chosen = False
            if not chosen_ids and body.auto_skills and any(s.get("auto") for s in catalog):
                yield sse({"type": "skills_routing"})
                names = await route_skills(last.get("content") or "", catalog)
                by_name = {s["name"]: s["id"] for s in catalog}
                chosen_ids = [by_name[n] for n in names if n in by_name]
                auto_chosen = bool(chosen_ids)
            skills = await load_skills_content(user.id, chosen_ids) if chosen_ids else []
            skills_block = build_skills_block(skills)
            if safety_block:
                skills_block = f"{skills_block}\n\n{safety_block}".strip()
            if skills:
                used_skills.extend(
                    {"name": s["name"], "title": s.get("title") or s["name"], "emoji": s.get("emoji") or "🧩"}
                    for s in skills
                )
                yield sse({"type": "skills", "skills": used_skills, "auto": auto_chosen})
                asyncio.create_task(bump_uses(skills))

            # Búsqueda web (modo "always": en todas las respuestas salvo que el usuario pida que no)
            search_block = ""
            last_text = last.get("content") or ""
            if search_service.search_enabled() and last_text.strip() and body.web_search:
                language = (user.profile or {}).get("preferred_language") or "es"
                decision = await search_service.decide(last_text, history, language=language)
                if decision.search:
                    # El cupo diario solo se gasta si hay buscadores premium (Tavily/Exa) configurados
                    if search_service.premium_available():
                        quota = await consume_search_request(user)
                    else:
                        quota = {"allowed": False, "reason": "free"}
                    counted = bool(quota.get("allowed"))
                    # Sin búsquedas completas (límite diario o base de datos sin actualizar):
                    # se sigue buscando, pero solo con los buscadores gratis sin cupo.
                    free_only = not counted
                    usage = {k: v for k, v in quota.items() if k != "allowed"} if counted else None
                    if quota.get("reason") == "limit":
                        limit = settings.WEB_SEARCH_DAILY_LIMIT
                        usage = {"unlimited": False, "used": limit, "limit": limit, "remaining": 0, "basic": True}
                        yield sse({"type": "search_limit", "limit": limit, "basic": True})
                    yield sse({"type": "search", "queries": decision.queries})
                    found = await search_service.search(decision, free_only=free_only)
                    if found:
                        search_block = search_service.build_search_block(found, decision.queries)
                        used_sources.extend(search_service.public_sources(found))
                        yield sse({"type": "sources", "sources": used_sources, "usage": usage})
                    else:
                        if counted:
                            await refund_search_request(user)
                        yield sse({"type": "search_failed"})

            # 5-6. System prompt personalizado (+ skills) + historial (+ resultados de búsqueda)
            prepared: dict[str, list[str]] = {}
            if vision_images:
                yield sse({"type": "vision", "images": len(vision_images)})
                prepared = await vision_service.prepare_images(vision_images)
            text_messages = build_groq_messages(
                user.profile, history, body.model, None, skills_block, search_block
            )
            vision_messages = (
                build_groq_messages(user.profile, history, body.model, prepared, skills_block, search_block)
                if prepared else None
            )

            def text_without_vision() -> list[dict]:
                """Si ningún modelo con visión responde, el modelo de texto lo dice claramente."""
                return build_groq_messages(
                    user.profile, history, body.model, None, skills_block, search_block, vision_down=True
                )

            started_at = time.monotonic()

            # 7-8. Llamar a la IA y retransmitir
            source = (
                ultramax_pass(text_messages, vision_messages, history, body.model, text_without_vision)
                if multipass else single_pass(text_messages, vision_messages, body.model, effort_key,
                                              text_without_vision)
            )
            final_phase = not multipass
            async for event in source:
                kind = event["type"]
                if kind == "content":
                    if not final_phase:
                        continue
                    if state["think_ms"] is None and effort_key:
                        state["think_ms"] = int((time.monotonic() - started_at) * 1000)
                    parts.append(event["text"])
                    yield sse({"type": "token", "content": event["text"]})
                elif kind == "reasoning":
                    if parts:
                        continue  # razonamiento tardío tras empezar la respuesta: no se muestra
                    reasoning_parts.append(event["text"])
                    yield sse({"type": "reasoning", "content": event["text"]})
                elif kind == "phase":
                    if event["phase"] == "final":
                        final_phase = True
                    reasoning_parts.append(f"\n\n⟦phase:{event['phase']}⟧\n")
                    yield sse({"type": "phase", "phase": event["phase"]})
                elif kind == "waiting":
                    yield sse({"type": "waiting", "seconds": event["seconds"]})
                elif kind == "vision_failed":
                    yield sse({"type": "vision_failed"})
                elif kind == "switch":
                    # Un modelo se cortó y sigue el siguiente: separar su razonamiento
                    if not parts and reasoning_parts:
                        reasoning_parts.append("\n\n")
                        yield sse({"type": "reasoning", "content": "\n\n"})
                elif kind == "alive":
                    # El modelo está razonando en silencio: mantener viva la conexión
                    if time.monotonic() - last_ping > 3:
                        last_ping = time.monotonic()
                        yield sse({"type": "thinking"})
            # 9. Guardar la respuesta completa
            message_id = await save_assistant()
            yield sse({"type": "done", "message_id": message_id, "thinking_ms": thinking_ms() if parts else None})
        except (asyncio.CancelledError, GeneratorExit):
            # El usuario detuvo la generación o cerró la pestaña: guardar lo que haya
            if parts:
                asyncio.create_task(save_assistant())
            raise
        except GroqError as error:
            logger.warning("Groq error %s: %s", error.status_code, error.message)
            if not parts:
                await refund_all()
            message_id = await save_assistant() if parts else None
            friendly = error.friendly
            if MODEL_CATALOG[body.model]["tier"] == "labs" and not parts:
                friendly = ("Los modelos Labs funcionan solo con NVIDIA NIM y ahora mismo no responden. "
                            "Prueba otro modelo Labs o inténtalo de nuevo en un minuto.")
            yield sse({"type": "error", "code": "ai_error", "status": error.status_code,
                       "message": friendly, "message_id": message_id})
        except Exception:  # noqa: BLE001 - nunca enviar errores crudos al usuario
            logger.exception("Error inesperado en el streaming")
            if not parts:
                await refund_all()
            message_id = await save_assistant() if parts else None
            yield sse({"type": "error", "code": "ai_error", "status": 500,
                       "message": "Ups, algo salió mal. Intenta de nuevo.", "message_id": message_id})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


# --------------------------------------------------------------------------
# Título automático
# --------------------------------------------------------------------------

def _fallback_title(message: str) -> str:
    title = truncate_words(re.sub(r"\s+", " ", message).strip(), 6)
    return (title[:60] or "Nueva conversación")


def _clean_title(raw: str, message: str) -> str:
    title = raw.strip().splitlines()[0] if raw.strip() else ""
    title = re.sub(r"^(t[íi]tulo|title)\s*:\s*", "", title, flags=re.IGNORECASE)
    title = title.strip(" \"'«»“”`*#.").strip()
    title = truncate_words(title, 6)[:60]
    return title or _fallback_title(message)


@router.post("/chat/title")
async def generate_title(body: TitleRequest, user: CurrentUser = Depends(get_current_user)):
    check_limit(title_limiter, user.id)
    if body.conversation_id:
        await get_owned_conversation(body.conversation_id, user.id)

    message = clean_text(body.message, 1500)
    try:
        raw = await groq_service.complete(
            [{"role": "system", "content": TITLE_SYSTEM_PROMPT}, {"role": "user", "content": message}],
            settings.MODEL_CHAIN_TITLE,
            max_tokens=24,
        )
        title = _clean_title(raw, message)
    except GroqError as error:
        logger.warning("No se pudo generar el título: %s", error.message)
        title = _fallback_title(message)

    if body.conversation_id:
        try:
            await supabase.update("conversations", {"id": f"eq.{body.conversation_id}"}, {"title": title})
        except SupabaseError:
            pass
    return {"title": title}
