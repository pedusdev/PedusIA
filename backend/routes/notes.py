"""
PedusNotes: cuadernos de estudio con tutor IA (disponible en TODOS los planes).

- Cuadernos con fuentes: documentos (PDF, TXT, MD, CSV), texto pegado y páginas web.
- La IA genera: resumen, test de opción múltiple, tarjetas de memoria y preguntas de repaso,
  corrige respuestas abiertas y hace de profesor particular (chat con streaming).
- Límite diario moderado de acciones de IA (NOTES_DAILY_LIMIT, más con Plan MAX).

Tablas: notebooks, notebook_sources, notebook_outputs (supabase/schema.sql).
"""
import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from config import settings
from middleware.auth_middleware import CurrentUser, get_current_user, notes_usage
from middleware.rate_limiter import (
    check_limit,
    consume_notes_action,
    notes_limiter,
    notes_source_limiter,
    refund_notes_action,
)
from services import moderation_service, notes_service
from services.groq_service import GroqError, groq_service
from services.notes_service import NotesError
from services.supabase_service import SupabaseError, supabase
from utils.helpers import APIError, clean_text, decode_text, detect_mime, next_reset_iso, safe_filename, sse

logger = logging.getLogger("pedusia.notes")
router = APIRouter(tags=["notes"])

OutputKind = Literal["summary", "quiz", "flashcards", "questions"]
NOTEBOOK_FIELDS = "id,title,emoji,created_at,updated_at"
SOURCE_FIELDS = "id,notebook_id,kind,title,url,chars,created_at"
TEXT_TYPES = ("text/plain", "text/markdown", "text/csv")
MAX_TUTOR_HISTORY = 40


# --------------------------------------------------------------------------
# Modelos de entrada
# --------------------------------------------------------------------------
class NotebookCreate(BaseModel):
    title: str = Field("", max_length=80)
    emoji: Optional[str] = Field(None, max_length=8)


class NotebookUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=80)
    emoji: Optional[str] = Field(None, max_length=8)


class TextSource(BaseModel):
    title: str = Field("", max_length=200)
    content: str = Field(..., min_length=20, max_length=200000)


class UrlSource(BaseModel):
    url: str = Field(..., min_length=4, max_length=2000)


class GenerateRequest(BaseModel):
    kind: OutputKind
    length: Literal["short", "medium", "long"] = "medium"
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    count: int = Field(8, ge=3, le=24)
    source_ids: list[UUID] = Field(default_factory=list, max_length=20)


class GradeRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=600)
    expected: str = Field("", max_length=1200)
    answer: str = Field(..., min_length=1, max_length=3000)


class TutorRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    source_ids: list[UUID] = Field(default_factory=list, max_length=20)


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def _db_error(error: SupabaseError) -> APIError:
    text = (error.message or "").lower()
    if error.status_code == 404 or "does not exist" in text or "schema cache" in text or "notebook" in text:
        return APIError(503, "schema_outdated", "Falta actualizar la base de datos (ejecuta supabase/schema.sql).")
    logger.warning("Error de base de datos en PedusNotes: %s", error.message)
    return APIError(503, "db_unavailable", "Error al cargar datos. Recarga la página.")


def _notes_error(error: NotesError) -> APIError:
    return APIError(error.status, error.code, error.message)


def _require_enabled() -> None:
    if not settings.NOTES_ENABLED:
        raise APIError(403, "notes_disabled", "PedusNotes está desactivado en este servidor.")


def _limits(user: CurrentUser) -> dict:
    ultra = user.has_ultra
    return {
        "notebooks": settings.NOTES_MAX_NOTEBOOKS_MAX if ultra else settings.NOTES_MAX_NOTEBOOKS,
        "sources": settings.NOTES_MAX_SOURCES_MAX if ultra else settings.NOTES_MAX_SOURCES,
        "source_chars": settings.NOTES_SOURCE_CHARS,
        "max_upload_mb": settings.MAX_UPLOAD_BYTES // (1024 * 1024),
    }


def _usage(user: CurrentUser) -> dict:
    return {**notes_usage(user.profile), "resets_at": next_reset_iso()}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _get_notebook(notebook_id: UUID, user: CurrentUser) -> dict:
    try:
        row = await supabase.select_one(
            "notebooks", {"id": f"eq.{notebook_id}", "user_id": f"eq.{user.id}", "select": NOTEBOOK_FIELDS}
        )
    except SupabaseError as error:
        raise _db_error(error) from error
    if not row:
        raise APIError(404, "not_found", "No se encontró el cuaderno.")
    return row


async def _touch(notebook_id: UUID | str) -> None:
    try:
        await supabase.update("notebooks", {"id": f"eq.{notebook_id}"}, {"updated_at": _now()})
    except SupabaseError:
        pass


async def _load_sources(notebook_id: UUID | str, source_ids: list[UUID] | None = None, *, full: bool = True) -> list[dict]:
    params = {
        "notebook_id": f"eq.{notebook_id}",
        "select": "id,kind,title,url,chars,created_at" + (",content" if full else ""),
        "order": "created_at.asc",
    }
    if source_ids:
        params["id"] = f"in.({','.join(str(i) for i in source_ids)})"
    try:
        rows, _ = await supabase.select("notebook_sources", params)
    except SupabaseError as error:
        raise _db_error(error) from error
    return rows


async def _source_count(notebook_id: UUID | str) -> int:
    try:
        return await supabase.count("notebook_sources", {"notebook_id": f"eq.{notebook_id}"})
    except SupabaseError as error:
        raise _db_error(error) from error


async def _add_source(user: CurrentUser, notebook_id: UUID, kind: str, title: str, content: str,
                      url: str | None = None) -> dict:
    """Guarda una fuente respetando el máximo por cuaderno."""
    content = (content or "").replace("\x00", "").strip()
    if len(content) < 20:
        raise APIError(400, "source_empty", "La fuente no tiene texto suficiente.")
    limits = _limits(user)
    if await _source_count(notebook_id) >= limits["sources"]:
        raise APIError(
            409, "notes_sources_limit",
            f"Este cuaderno ya tiene {limits['sources']} fuentes, el máximo de tu plan. Borra alguna para añadir otra.",
            limit=limits["sources"],
        )
    truncated = len(content) > settings.NOTES_SOURCE_CHARS
    content = content[: settings.NOTES_SOURCE_CHARS]
    try:
        rows = await supabase.insert("notebook_sources", {
            "notebook_id": str(notebook_id),
            "user_id": user.id,
            "kind": kind,
            "title": clean_text(title, 200) or "Fuente",
            "url": url,
            "content": content,
            "chars": len(content),
        })
    except SupabaseError as error:
        raise _db_error(error) from error
    await _touch(notebook_id)
    row = rows[0] if rows else {}
    item = {key: row.get(key) for key in SOURCE_FIELDS.split(",")}
    item["preview"] = content[:280]
    item["truncated"] = truncated
    return item


async def _context_for(notebook_id: UUID, source_ids: list[UUID]) -> tuple[str, list[dict]]:
    sources = await _load_sources(notebook_id, source_ids or None)
    if not sources:
        raise APIError(400, "notes_no_sources", "Añade al menos una fuente (documento, texto o web) al cuaderno.")
    return notes_service.build_context(sources), sources


async def _save_output(user: CurrentUser, notebook_id: UUID, kind: str, data: dict) -> dict:
    """Guarda el último resultado de cada tipo (sustituye al anterior)."""
    try:
        await supabase.delete("notebook_outputs", {"notebook_id": f"eq.{notebook_id}", "kind": f"eq.{kind}"})
        rows = await supabase.insert("notebook_outputs", {
            "notebook_id": str(notebook_id), "user_id": user.id, "kind": kind, "data": data,
        })
    except SupabaseError as error:
        raise _db_error(error) from error
    await _touch(notebook_id)
    row = rows[0] if rows else {}
    return {"id": row.get("id"), "kind": kind, "data": data, "created_at": row.get("created_at") or _now()}


def _language(user: CurrentUser) -> str:
    return (user.profile or {}).get("preferred_language") or "es"


# --------------------------------------------------------------------------
# Cuadernos
# --------------------------------------------------------------------------
@router.get("/notes")
async def list_notebooks(user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    try:
        rows, _ = await supabase.select("notebooks", {
            "user_id": f"eq.{user.id}", "select": NOTEBOOK_FIELDS, "order": "updated_at.desc", "limit": 100,
        })
        counts: dict[str, int] = {}
        if rows:
            ids = ",".join(row["id"] for row in rows)
            sources, _ = await supabase.select("notebook_sources", {"notebook_id": f"in.({ids})", "select": "notebook_id"})
            for item in sources:
                counts[item["notebook_id"]] = counts.get(item["notebook_id"], 0) + 1
    except SupabaseError as error:
        raise _db_error(error) from error
    for row in rows:
        row["source_count"] = counts.get(row["id"], 0)
    return {"notebooks": rows, "usage": _usage(user), "limits": _limits(user)}


@router.post("/notes", status_code=201)
async def create_notebook(body: NotebookCreate, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    limits = _limits(user)
    try:
        total = await supabase.count("notebooks", {"user_id": f"eq.{user.id}"})
    except SupabaseError as error:
        raise _db_error(error) from error
    if total >= limits["notebooks"]:
        raise APIError(
            409, "notes_notebooks_limit",
            f"Ya tienes {limits['notebooks']} cuadernos, el máximo de tu plan. Borra alguno para crear otro.",
            limit=limits["notebooks"],
        )
    title = clean_text(body.title, 80) or "Nuevo cuaderno"
    emoji = clean_text(body.emoji, 8) or "📒"
    try:
        rows = await supabase.insert("notebooks", {"user_id": user.id, "title": title, "emoji": emoji})
    except SupabaseError as error:
        raise _db_error(error) from error
    row = rows[0] if rows else {}
    item = {key: row.get(key) for key in NOTEBOOK_FIELDS.split(",")}
    item["source_count"] = 0
    return item


@router.get("/notes/{notebook_id}")
async def get_notebook(notebook_id: UUID, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    notebook = await _get_notebook(notebook_id, user)
    sources = await _load_sources(notebook_id, full=True)
    try:
        outputs, _ = await supabase.select("notebook_outputs", {
            "notebook_id": f"eq.{notebook_id}", "select": "id,kind,data,created_at,updated_at", "order": "created_at.desc",
        })
    except SupabaseError as error:
        raise _db_error(error) from error
    latest: dict[str, dict] = {}
    for row in outputs:
        latest.setdefault(row["kind"], row)
    tutor = latest.pop("tutor", None)
    for source in sources:
        content = source.pop("content", "") or ""
        source["preview"] = content[:280]
    return {
        "notebook": notebook,
        "sources": sources,
        "outputs": latest,
        "tutor": (tutor or {}).get("data", {}).get("messages", []) if tutor else [],
        "usage": _usage(user),
        "limits": _limits(user),
    }


@router.patch("/notes/{notebook_id}")
async def update_notebook(notebook_id: UUID, body: NotebookUpdate, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    await _get_notebook(notebook_id, user)
    changes: dict = {}
    if body.title is not None:
        title = clean_text(body.title, 80)
        if not title:
            raise APIError(400, "invalid_title", "El título no puede estar vacío.")
        changes["title"] = title
    if body.emoji is not None:
        changes["emoji"] = clean_text(body.emoji, 8) or "📒"
    if not changes:
        raise APIError(400, "nothing_to_update", "No hay cambios.")
    changes["updated_at"] = _now()
    try:
        rows = await supabase.update("notebooks", {"id": f"eq.{notebook_id}", "user_id": f"eq.{user.id}"}, changes)
    except SupabaseError as error:
        raise _db_error(error) from error
    row = rows[0] if rows else {}
    return {key: row.get(key) for key in NOTEBOOK_FIELDS.split(",")}


@router.delete("/notes/{notebook_id}", status_code=204)
async def delete_notebook(notebook_id: UUID, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    await _get_notebook(notebook_id, user)
    try:
        await supabase.delete("notebooks", {"id": f"eq.{notebook_id}", "user_id": f"eq.{user.id}"})
    except SupabaseError as error:
        raise _db_error(error) from error
    return None


# --------------------------------------------------------------------------
# Fuentes
# --------------------------------------------------------------------------
@router.post("/notes/{notebook_id}/sources/text", status_code=201)
async def add_text_source(notebook_id: UUID, body: TextSource, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    check_limit(notes_source_limiter, user.id)
    await _get_notebook(notebook_id, user)
    content = body.content.strip()
    title = clean_text(body.title, 200) or clean_text(content.splitlines()[0] if content else "", 60) or "Texto pegado"
    return await _add_source(user, notebook_id, "text", title, content)


@router.post("/notes/{notebook_id}/sources/url", status_code=201)
async def add_url_source(notebook_id: UUID, body: UrlSource, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    check_limit(notes_source_limiter, user.id)
    await _get_notebook(notebook_id, user)
    if await _source_count(notebook_id) >= _limits(user)["sources"]:
        limit = _limits(user)["sources"]
        raise APIError(409, "notes_sources_limit",
                       f"Este cuaderno ya tiene {limit} fuentes, el máximo de tu plan.", limit=limit)
    try:
        final_url, title, text = await notes_service.fetch_web_page(body.url)
    except NotesError as error:
        raise _notes_error(error) from error
    return await _add_source(user, notebook_id, "url", title, text, url=final_url[:2000])


@router.post("/notes/{notebook_id}/sources/file", status_code=201)
async def add_file_source(notebook_id: UUID, file: UploadFile = File(...), user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    check_limit(notes_source_limiter, user.id)
    await _get_notebook(notebook_id, user)
    content = await file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(content) > settings.MAX_UPLOAD_BYTES:
        raise APIError(413, "file_too_large", f"El archivo supera los {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    if not content:
        raise APIError(400, "empty_file", "El archivo está vacío.")
    mime = detect_mime(content, file.filename)
    if mime == "application/pdf":
        text = await run_in_threadpool(notes_service.pdf_text, content, settings.NOTES_SOURCE_CHARS)
        if len(text.strip()) < 20:
            raise APIError(400, "pdf_no_text",
                           "Ese PDF no tiene texto seleccionable (parece escaneado). Prueba a copiar y pegar el texto.")
    elif mime in TEXT_TYPES:
        text = decode_text(content)
    else:
        raise APIError(415, "invalid_file_type", "Solo se pueden añadir PDF, TXT, MD o CSV.")
    name = safe_filename(file.filename, "documento")
    return await _add_source(user, notebook_id, "file", name, text)


@router.get("/notes/{notebook_id}/sources/{source_id}")
async def get_source(notebook_id: UUID, source_id: UUID, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    await _get_notebook(notebook_id, user)
    try:
        row = await supabase.select_one("notebook_sources", {
            "id": f"eq.{source_id}", "notebook_id": f"eq.{notebook_id}", "select": SOURCE_FIELDS + ",content",
        })
    except SupabaseError as error:
        raise _db_error(error) from error
    if not row:
        raise APIError(404, "not_found", "No se encontró la fuente.")
    return row


@router.delete("/notes/{notebook_id}/sources/{source_id}", status_code=204)
async def delete_source(notebook_id: UUID, source_id: UUID, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    await _get_notebook(notebook_id, user)
    try:
        rows = await supabase.delete("notebook_sources", {"id": f"eq.{source_id}", "notebook_id": f"eq.{notebook_id}"})
    except SupabaseError as error:
        raise _db_error(error) from error
    if not rows:
        raise APIError(404, "not_found", "No se encontró la fuente.")
    await _touch(notebook_id)
    return None


# --------------------------------------------------------------------------
# Generar con IA (resumen, test, tarjetas, preguntas)
# --------------------------------------------------------------------------
@router.post("/notes/{notebook_id}/generate")
async def generate(notebook_id: UUID, body: GenerateRequest, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    check_limit(notes_limiter, user.id)
    await _get_notebook(notebook_id, user)
    context, sources = await _context_for(notebook_id, body.source_ids)
    usage = await consume_notes_action(user)
    language = _language(user)
    try:
        if body.kind == "summary":
            data = await notes_service.generate_summary(context, language, body.length)
        elif body.kind == "quiz":
            data = await notes_service.generate_quiz(context, language, min(body.count, 15), body.difficulty)
        elif body.kind == "flashcards":
            data = await notes_service.generate_flashcards(context, language, body.count)
        else:
            data = await notes_service.generate_questions(context, language, min(body.count, 12))
    except NotesError as error:
        await refund_notes_action(user)
        raise _notes_error(error) from error
    except GroqError as error:
        await refund_notes_action(user)
        logger.warning("IA no disponible en PedusNotes: %s", error.message)
        raise APIError(503, "ai_error", error.friendly) from error
    except Exception as error:  # noqa: BLE001 - nunca errores crudos al usuario
        await refund_notes_action(user)
        logger.exception("Error inesperado generando en PedusNotes")
        raise APIError(500, "ai_error", "Ups, algo salió mal. Intenta de nuevo.") from error
    data["sources"] = [{"id": s["id"], "title": s["title"]} for s in sources]
    output = await _save_output(user, notebook_id, body.kind, data)
    return {"output": output, "usage": usage}


@router.post("/notes/{notebook_id}/grade")
async def grade(notebook_id: UUID, body: GradeRequest, user: CurrentUser = Depends(get_current_user)):
    """Corrige una respuesta abierta como un profesor (gasta 1 acción)."""
    _require_enabled()
    check_limit(notes_limiter, user.id)
    await _get_notebook(notebook_id, user)
    context, _sources = await _context_for(notebook_id, [])
    usage = await consume_notes_action(user)
    try:
        result = await notes_service.grade_answer(
            context, _language(user), clean_text(body.question, 600), clean_text(body.expected, 1200),
            clean_text(body.answer, 3000),
        )
    except NotesError as error:
        await refund_notes_action(user)
        raise _notes_error(error) from error
    except GroqError as error:
        await refund_notes_action(user)
        raise APIError(503, "ai_error", error.friendly) from error
    except Exception as error:  # noqa: BLE001
        await refund_notes_action(user)
        logger.exception("Error inesperado corrigiendo en PedusNotes")
        raise APIError(500, "ai_error", "Ups, algo salió mal. Intenta de nuevo.") from error
    return {"result": result, "usage": usage}


# --------------------------------------------------------------------------
# Tutor (chat con streaming)
# --------------------------------------------------------------------------
async def _load_tutor(notebook_id: UUID) -> tuple[str | None, list[dict]]:
    try:
        row = await supabase.select_one("notebook_outputs", {
            "notebook_id": f"eq.{notebook_id}", "kind": "eq.tutor", "select": "id,data",
        })
    except SupabaseError as error:
        raise _db_error(error) from error
    if not row:
        return None, []
    messages = (row.get("data") or {}).get("messages") or []
    return row["id"], [m for m in messages if isinstance(m, dict)]


async def _save_tutor(user: CurrentUser, notebook_id: UUID, row_id: str | None, messages: list[dict]) -> None:
    data = {"messages": messages[-MAX_TUTOR_HISTORY:]}
    try:
        if row_id:
            await supabase.update("notebook_outputs", {"id": f"eq.{row_id}"}, {"data": data, "updated_at": _now()})
        else:
            await supabase.insert("notebook_outputs", {
                "notebook_id": str(notebook_id), "user_id": user.id, "kind": "tutor", "data": data,
            })
        await _touch(notebook_id)
    except SupabaseError as error:
        logger.error("No se pudo guardar el chat del tutor: %s", error.message)


@router.post("/notes/{notebook_id}/tutor")
async def tutor(notebook_id: UUID, body: TutorRequest, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    check_limit(notes_limiter, user.id)
    await _get_notebook(notebook_id, user)
    message = clean_text(body.message, 4000)
    if not message:
        raise APIError(400, "empty_message", "Escribe un mensaje.")
    row_id, history = await _load_tutor(notebook_id)
    # Moderación automática (puede borrar el mensaje o suspender la cuenta)
    context_hint = " ".join(str(m.get("content") or "")[:200] for m in history[-2:])
    verdict = await moderation_service.moderate(user, message, source="notes", context=context_hint)
    context, _sources = await _context_for(notebook_id, body.source_ids)
    usage = await consume_notes_action(user)
    extra = ""
    if verdict.action == "support":
        extra = moderation_service.support_block()
    elif verdict.action == "warn":
        extra = moderation_service.warn_block()
    messages = notes_service.tutor_messages(context, _language(user), history, message, extra)

    async def event_stream():
        parts: list[str] = []
        started = time.monotonic()
        last_ping = started
        yield sse({"type": "start", "usage": usage,
                   "moderation": verdict.public() if verdict.action in ("warn", "support") else None})
        try:
            async for event in groq_service.stream_events(messages, settings.NOTES_CHAIN, effort="low",
                                                          max_tokens=1800):
                kind = event.get("type")
                if kind == "content":
                    parts.append(event["text"])
                    yield sse({"type": "token", "content": event["text"]})
                elif kind == "waiting":
                    yield sse({"type": "waiting", "seconds": event.get("seconds")})
                elif kind in ("alive", "reasoning") and time.monotonic() - last_ping > 3:
                    last_ping = time.monotonic()
                    yield sse({"type": "thinking"})
            answer = "".join(parts).strip()
            if not answer:
                await refund_notes_action(user)
                yield sse({"type": "error", "code": "ai_error", "message": "La IA no respondió. Inténtalo de nuevo."})
                return
            now = _now()
            history.extend([
                {"role": "user", "content": message, "at": now},
                {"role": "assistant", "content": answer[:12000], "at": now},
            ])
            await _save_tutor(user, notebook_id, row_id, history)
            yield sse({"type": "done", "seconds": round(time.monotonic() - started, 1)})
        except (asyncio.CancelledError, GeneratorExit):
            if parts:
                history.extend([{"role": "user", "content": message, "at": _now()},
                                {"role": "assistant", "content": "".join(parts)[:12000], "at": _now()}])
                asyncio.create_task(_save_tutor(user, notebook_id, row_id, history))
            raise
        except GroqError as error:
            logger.warning("IA no disponible en el tutor: %s", error.message)
            if not parts:
                await refund_notes_action(user)
            yield sse({"type": "error", "code": "ai_error", "message": error.friendly})
        except Exception:  # noqa: BLE001 - nunca errores crudos al usuario
            logger.exception("Error inesperado en el tutor de PedusNotes")
            if not parts:
                await refund_notes_action(user)
            yield sse({"type": "error", "code": "ai_error", "message": "Ups, algo salió mal. Intenta de nuevo."})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@router.delete("/notes/{notebook_id}/tutor", status_code=204)
async def clear_tutor(notebook_id: UUID, user: CurrentUser = Depends(get_current_user)):
    _require_enabled()
    await _get_notebook(notebook_id, user)
    try:
        await supabase.delete("notebook_outputs", {"notebook_id": f"eq.{notebook_id}", "kind": "eq.tutor"})
    except SupabaseError as error:
        raise _db_error(error) from error
    return None
