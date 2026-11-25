"""
PedusNotes: cuadernos de estudio con tutor IA.

- Extrae texto de páginas web (con protección SSRF: nunca se conecta a IPs privadas
  ni a la red interna del servidor), de PDF y de archivos de texto.
- Prepara el contexto de las fuentes respetando un presupuesto de caracteres.
- Genera resúmenes, tests de opción múltiple, tarjetas de memoria y preguntas de repaso.
- Corrige respuestas abiertas como un profesor particular.
"""
from __future__ import annotations

import asyncio
import io
import ipaddress
import json
import logging
import re
import socket
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

from config import settings
from services.groq_service import groq_service

logger = logging.getLogger("pedusia.notes")

LANGUAGE_NAMES = {
    "es": "español", "en": "English", "fr": "français", "de": "Deutsch", "it": "italiano", "pt": "português",
    "ca": "català", "ja": "日本語", "zh": "中文", "ko": "한국어", "ru": "русский", "ar": "العربية",
}

MAX_PAGE_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 4
USER_AGENT = "Mozilla/5.0 (compatible; PedusNotes/1.0; +https://pedusia.onrender.com)"


class NotesError(Exception):
    """Error controlado de PedusNotes (código + mensaje amigable)."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


# --------------------------------------------------------------------------
# Extracción de texto de HTML
# --------------------------------------------------------------------------
_SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside", "form", "iframe",
              "template", "canvas", "button", "select", "option", "menu"}
_BLOCK_TAGS = {"p", "div", "section", "article", "main", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
               "tr", "table", "blockquote", "pre", "dd", "dt", "figcaption", "hr"}
_VOID_TAGS = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}


class _TextExtractor(HTMLParser):
    """Convierte HTML en texto legible (títulos con #, listas con •) sin ejecutar nada."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        self.title = ""
        self.meta_title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "meta":
            data = dict(attrs)
            if (data.get("property") or data.get("name") or "").lower() in ("og:title", "twitter:title"):
                self.meta_title = self.meta_title or (data.get("content") or "")
            return
        if tag in _VOID_TAGS:
            if tag in ("br", "hr") and not self.skip_depth:
                self.parts.append("\n")
            return
        if tag == "title":
            self._in_title = True
        if tag in _SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")
        if tag in ("h1", "h2", "h3"):
            self.parts.append("#" * int(tag[1]) + " ")
        elif tag == "li":
            self.parts.append("• ")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        if tag in _SKIP_TAGS:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if not self.skip_depth and tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if not self.skip_depth:
            self.parts.append(data)


def html_to_text(html: str) -> tuple[str, str]:
    """(título, texto) de un documento HTML."""
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: BLE001 - HTML roto: se usa lo que se haya podido leer
        pass
    text = unescape("".join(parser.parts))
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.splitlines()]
    cleaned: list[str] = []
    for line in lines:
        if not line:
            if cleaned and cleaned[-1] != "":
                cleaned.append("")
            continue
        # Fuera migas de pan, menús de una palabra y avisos de cookies sueltos
        if len(line) < 3 and not line.startswith("#"):
            continue
        cleaned.append(line)
    title = re.sub(r"\s+", " ", (parser.meta_title or parser.title or "")).strip()
    return title[:200], "\n".join(cleaned).strip()


# --------------------------------------------------------------------------
# Descarga segura de páginas web
# --------------------------------------------------------------------------
def _ip_allowed(ip: str) -> bool:
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return not (
        address.is_private or address.is_loopback or address.is_link_local or address.is_multicast
        or address.is_reserved or address.is_unspecified or getattr(address, "is_site_local", False)
    )


async def _check_url(url: str) -> str:
    """Valida la URL y que su host resuelva SOLO a IPs públicas. Devuelve la URL normalizada."""
    url = (url or "").strip()
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise NotesError("invalid_url", "La dirección web no es válida.")
    if parsed.username or parsed.password:
        raise NotesError("invalid_url", "La dirección web no es válida.")
    host = parsed.hostname.strip(".").lower()
    if host in ("localhost",) or host.endswith((".local", ".internal", ".localhost")):
        raise NotesError("blocked_url", "No se puede abrir esa dirección.")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    if port not in (80, 443, 8080, 8443):
        raise NotesError("blocked_url", "No se puede abrir esa dirección.")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as error:
        raise NotesError("url_unreachable", "No se encuentra esa página. Revisa la dirección.") from error
    ips = {info[4][0] for info in infos}
    if not ips or not all(_ip_allowed(ip) for ip in ips):
        raise NotesError("blocked_url", "No se puede abrir esa dirección.")
    return url


def pdf_text(content: bytes, max_chars: int) -> str:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:  # noqa: BLE001
                return ""
        parts: list[str] = []
        total = 0
        for page in reader.pages[:80]:
            text = page.extract_text() or ""
            parts.append(text)
            total += len(text)
            if total > max_chars:
                break
        return "\n\n".join(parts).strip()[:max_chars]
    except Exception as error:  # noqa: BLE001 - PDF corrupto o no soportado
        logger.warning("No se pudo leer el PDF: %s", error)
        return ""


async def fetch_web_page(raw_url: str) -> tuple[str, str, str]:
    """
    Descarga una página (HTML, texto o PDF) siguiendo como mucho 4 redirecciones,
    comprobando CADA salto. Devuelve (url_final, título, texto).
    """
    url = await _check_url(raw_url)
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,text/plain,application/pdf;q=0.9,*/*;q=0.5",
               "Accept-Language": "es,en;q=0.8"}
    async with httpx.AsyncClient(follow_redirects=False, timeout=httpx.Timeout(15.0, connect=6.0)) as client:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                async with client.stream("GET", url, headers=headers) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise NotesError("url_unreachable", "La página no responde correctamente.")
                        url = await _check_url(urljoin(url, location))
                        continue
                    if response.status_code >= 400:
                        raise NotesError("url_unreachable", f"La página respondió con un error ({response.status_code}).")
                    content_type = response.headers.get("content-type", "").lower()
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_PAGE_BYTES:
                            break
                        chunks.append(chunk)
                    body = b"".join(chunks)
                    encoding = response.encoding or "utf-8"
            except httpx.TimeoutException as error:
                raise NotesError("url_timeout", "La página tarda demasiado en responder.") from error
            except httpx.HTTPError as error:
                raise NotesError("url_unreachable", "No se pudo abrir la página.") from error

            host = urlparse(url).hostname or url
            if "application/pdf" in content_type or body[:5] == b"%PDF-":
                text = await asyncio.to_thread(pdf_text, body, settings.NOTES_SOURCE_CHARS)
                title = (urlparse(url).path.rsplit("/", 1)[-1] or host)[:200]
            elif "text/plain" in content_type or "text/markdown" in content_type:
                text = body.decode(encoding, errors="replace")
                title = host
            elif "html" in content_type or "xml" in content_type or not content_type:
                html = body.decode(encoding, errors="replace")
                title, text = html_to_text(html)
                title = title or host
            else:
                raise NotesError("unsupported_page", "Ese tipo de página no se puede leer (solo webs, texto o PDF).")
            text = text.strip()
            if len(text) < 80:
                raise NotesError(
                    "empty_page",
                    "No he podido leer texto en esa página (puede que necesite JavaScript o iniciar sesión). "
                    "Copia y pega el texto en su lugar.",
                )
            return url, title, text[: settings.NOTES_SOURCE_CHARS]
    raise NotesError("url_unreachable", "Demasiadas redirecciones.")


# --------------------------------------------------------------------------
# Contexto de las fuentes
# --------------------------------------------------------------------------
def build_context(sources: list[dict], budget: int | None = None) -> str:
    """
    Junta las fuentes en un bloque numerado [F1], [F2]... repartiendo el presupuesto de
    caracteres de forma justa (las fuentes cortas ceden su sobrante a las largas).
    """
    budget = budget or settings.NOTES_CONTEXT_CHARS
    items = [s for s in sources if (s.get("content") or "").strip()]
    if not items:
        return ""
    remaining = budget
    shares: dict[int, int] = {}
    pending = sorted(range(len(items)), key=lambda i: len(items[i]["content"]))
    while pending:
        fair = remaining // len(pending)
        index = pending.pop(0)
        take = min(len(items[index]["content"]), fair)
        shares[index] = take
        remaining -= take
    blocks = []
    for index, source in enumerate(items):
        content = source["content"].strip()
        take = shares.get(index, 0)
        snippet = content[:take]
        if take < len(content):
            snippet = snippet.rsplit(" ", 1)[0] + " […]"
        blocks.append(f"[F{index + 1}] {source.get('title') or 'Fuente'}\n{snippet}")
    return "\n\n---\n\n".join(blocks)


def language_name(code: str | None) -> str:
    return LANGUAGE_NAMES.get((code or "es")[:2], "español")


TUTOR_BASE = (
    "Eres PedusNotes, el profesor particular de PedusGPT para estudiantes de 14 a 17 años. "
    "Trabajas SOLO con las fuentes del cuaderno del estudiante (marcadas [F1], [F2]...). "
    "Si algo no está en las fuentes, dilo y, si ayuda, añade una explicación general breve indicando que no viene "
    "de sus apuntes. Usa un tono cercano, claro y motivador; nada de contenido inapropiado para menores."
)


def _json_from(raw: str) -> dict:
    match = re.search(r"\{.*\}", raw or "", re.DOTALL)
    if not match:
        raise NotesError("ai_bad_output", "La IA no devolvió un formato válido. Inténtalo de nuevo.", 502)
    try:
        data = json.loads(match.group(0))
    except (ValueError, TypeError) as error:
        raise NotesError("ai_bad_output", "La IA no devolvió un formato válido. Inténtalo de nuevo.", 502) from error
    if not isinstance(data, dict):
        raise NotesError("ai_bad_output", "La IA no devolvió un formato válido. Inténtalo de nuevo.", 502)
    return data


def _clip(value, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


# --------------------------------------------------------------------------
# Generadores
# --------------------------------------------------------------------------
SUMMARY_LENGTHS = {
    "short": ("unas 150-250 palabras", 900),
    "medium": ("unas 350-550 palabras", 1600),
    "long": ("unas 700-1000 palabras", 2600),
}


async def generate_summary(context: str, language: str, length: str = "medium") -> dict:
    words, tokens = SUMMARY_LENGTHS.get(length, SUMMARY_LENGTHS["medium"])
    prompt = (
        f"{TUTOR_BASE}\n\nTAREA: escribe un resumen de estudio en {language_name(language)} de {words}, en Markdown:\n"
        "1. Una frase inicial con la idea principal.\n2. Secciones con títulos (##) y viñetas con los conceptos clave en **negrita**.\n"
        "3. Un apartado final \"## Para recordar\" con 3-5 puntos.\n"
        "Cita la fuente entre corchetes cuando sea útil, por ejemplo [F1]. No inventes datos."
    )
    text = await groq_service.complete(
        [{"role": "system", "content": prompt}, {"role": "user", "content": f"FUENTES:\n\n{context}"}],
        settings.NOTES_CHAIN, max_tokens=tokens, timeout=90.0,
    )
    text = (text or "").strip()
    if len(text) < 40:
        raise NotesError("ai_bad_output", "La IA no pudo hacer el resumen. Inténtalo de nuevo.", 502)
    return {"markdown": text[:20000], "length": length}


DIFFICULTIES = {"easy": "fácil", "medium": "media", "hard": "difícil"}


async def generate_quiz(context: str, language: str, count: int = 8, difficulty: str = "medium") -> dict:
    count = max(3, min(15, int(count or 8)))
    level = DIFFICULTIES.get(difficulty, "media")
    prompt = (
        f"{TUTOR_BASE}\n\nTAREA: crea un test de {count} preguntas de opción múltiple de dificultad {level}, "
        f"en {language_name(language)}, basadas SOLO en las fuentes. Cada pregunta tiene 4 opciones y UNA correcta. "
        "Las opciones incorrectas deben ser creíbles. Incluye una explicación breve de la respuesta correcta.\n"
        'Responde SOLO con JSON: {"title": "...", "questions": [{"q": "...", "options": ["...","...","...","..."], '
        '"answer": 0, "explanation": "...", "source": "F1"}]}'
    )
    raw = await groq_service.complete(
        [{"role": "system", "content": prompt}, {"role": "user", "content": f"FUENTES:\n\n{context}"}],
        settings.NOTES_CHAIN, max_tokens=min(4000, 320 * count + 400), timeout=90.0, json_mode=True,
    )
    data = _json_from(raw)
    questions = []
    for item in data.get("questions") or []:
        if not isinstance(item, dict):
            continue
        options = [_clip(o, 200) for o in (item.get("options") or []) if _clip(o, 200)][:4]
        try:
            answer = int(item.get("answer", 0))
        except (TypeError, ValueError):
            answer = 0
        question = _clip(item.get("q") or item.get("question"), 400)
        if len(options) < 2 or not question or not 0 <= answer < len(options):
            continue
        questions.append({
            "q": question, "options": options, "answer": answer,
            "explanation": _clip(item.get("explanation"), 500), "source": _clip(item.get("source"), 10),
        })
    if len(questions) < 2:
        raise NotesError("ai_bad_output", "La IA no pudo crear el test. Inténtalo de nuevo.", 502)
    return {"title": _clip(data.get("title"), 120) or "Test", "difficulty": difficulty, "questions": questions[:count]}


async def generate_flashcards(context: str, language: str, count: int = 12) -> dict:
    count = max(4, min(24, int(count or 12)))
    prompt = (
        f"{TUTOR_BASE}\n\nTAREA: crea {count} tarjetas de memoria (flashcards) en {language_name(language)} con los "
        "conceptos, fechas, definiciones y fórmulas más importantes de las fuentes. Anverso corto (pregunta o concepto), "
        "reverso claro (máx. 40 palabras).\n"
        'Responde SOLO con JSON: {"cards": [{"front": "...", "back": "..."}]}'
    )
    raw = await groq_service.complete(
        [{"role": "system", "content": prompt}, {"role": "user", "content": f"FUENTES:\n\n{context}"}],
        settings.NOTES_CHAIN, max_tokens=min(3500, 120 * count + 300), timeout=90.0, json_mode=True,
    )
    data = _json_from(raw)
    cards = []
    for item in data.get("cards") or []:
        if isinstance(item, dict) and _clip(item.get("front"), 200) and _clip(item.get("back"), 400):
            cards.append({"front": _clip(item.get("front"), 200), "back": _clip(item.get("back"), 400)})
    if len(cards) < 2:
        raise NotesError("ai_bad_output", "La IA no pudo crear las tarjetas. Inténtalo de nuevo.", 502)
    return {"cards": cards[:count]}


async def generate_questions(context: str, language: str, count: int = 6) -> dict:
    count = max(3, min(12, int(count or 6)))
    prompt = (
        f"{TUTOR_BASE}\n\nTAREA: escribe {count} preguntas de repaso ABIERTAS en {language_name(language)} (como las de un "
        "examen: definir, explicar, comparar, aplicar), ordenadas de más fácil a más difícil, con la respuesta modelo "
        "(máx. 80 palabras) y una pista corta.\n"
        'Responde SOLO con JSON: {"questions": [{"q": "...", "hint": "...", "answer": "...", "source": "F1"}]}'
    )
    raw = await groq_service.complete(
        [{"role": "system", "content": prompt}, {"role": "user", "content": f"FUENTES:\n\n{context}"}],
        settings.NOTES_CHAIN, max_tokens=min(3500, 260 * count + 300), timeout=90.0, json_mode=True,
    )
    data = _json_from(raw)
    questions = []
    for item in data.get("questions") or []:
        if isinstance(item, dict) and _clip(item.get("q"), 400) and _clip(item.get("answer"), 900):
            questions.append({
                "q": _clip(item.get("q"), 400), "hint": _clip(item.get("hint"), 200),
                "answer": _clip(item.get("answer"), 900), "source": _clip(item.get("source"), 10),
            })
    if len(questions) < 2:
        raise NotesError("ai_bad_output", "La IA no pudo crear las preguntas. Inténtalo de nuevo.", 502)
    return {"questions": questions[:count]}


async def grade_answer(context: str, language: str, question: str, expected: str, answer: str) -> dict:
    prompt = (
        f"{TUTOR_BASE}\n\nTAREA: corrige la respuesta del estudiante como un profesor amable y justo, en "
        f"{language_name(language)}. Compárala con la respuesta modelo y las fuentes. Da una nota de 0 a 10, qué ha "
        "hecho bien, qué falta o está mal y un consejo para mejorar.\n"
        'Responde SOLO con JSON: {"score": 7, "good": "...", "missing": "...", "tip": "..."}'
    )
    user = (f"FUENTES (extracto):\n{context[:6000]}\n\nPREGUNTA: {question}\nRESPUESTA MODELO: {expected}\n"
            f"RESPUESTA DEL ESTUDIANTE: {answer}")
    raw = await groq_service.complete(
        [{"role": "system", "content": prompt}, {"role": "user", "content": user}],
        settings.NOTES_CHAIN, max_tokens=700, timeout=60.0, json_mode=True,
    )
    data = _json_from(raw)
    try:
        score = max(0, min(10, round(float(data.get("score", 0)))))
    except (TypeError, ValueError):
        score = 0
    return {"score": score, "good": _clip(data.get("good"), 600), "missing": _clip(data.get("missing"), 600),
            "tip": _clip(data.get("tip"), 400)}


def tutor_messages(context: str, language: str, history: list[dict], message: str, extra: str = "") -> list[dict]:
    """Mensajes para el chat con el tutor (las fuentes van en el sistema)."""
    system = (
        f"{TUTOR_BASE}\n\nMODO TUTOR: responde en {language_name(language)}. Explica paso a paso, con ejemplos, y "
        "termina a menudo con una mini pregunta para comprobar que lo ha entendido. Si pide que le preguntes, hazle "
        "preguntas de una en una y corrige sus respuestas. Cita las fuentes [F1] cuando uses información de ellas. "
        "Usa Markdown."
    )
    if extra:
        system += "\n\n" + extra
    messages = [{"role": "system", "content": system}, {"role": "system", "content": f"FUENTES DEL CUADERNO:\n\n{context}"}]
    for item in history[-10:]:
        role = "assistant" if item.get("role") == "assistant" else "user"
        content = str(item.get("content") or "")[:4000]
        if content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})
    return messages
