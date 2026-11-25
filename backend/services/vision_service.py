"""
Preparación de imágenes para los modelos con visión.

Por qué existe: antes se enviaba a la IA la URL pública de Supabase. Si el bucket era
privado, la URL caducaba, el proveedor no podía descargarla a tiempo o el formato (GIF,
WEBP, fotos enormes del móvil) no le gustaba al modelo, la IA respondía "no puedo ver la
imagen". Ahora el servidor:

1. Descarga la imagen del Storage con la clave de servicio (funciona con buckets privados).
2. La gira según el EXIF (fotos del móvil), la reduce a un tamaño razonable y la convierte
   a JPEG/PNG (formatos que aceptan todos los modelos).
3. La envía incrustada como "data URL" en base64: el proveedor no tiene que descargar nada.

Las imágenes ya preparadas se guardan un rato en memoria para no repetir el trabajo en
cada mensaje de la conversación.
"""
import asyncio
import base64
import io
import logging
from collections import OrderedDict

import httpx
from fastapi.concurrency import run_in_threadpool

from config import settings
from services.supabase_service import supabase
from utils.helpers import IMAGE_TYPES

logger = logging.getLogger("pedusia.vision")

# Groq acepta como mucho ~4 MB por imagen en base64: se deja margen
MAX_DATA_URL_BYTES = 3_600_000
# Tamaño máximo de la caché en memoria (suma de las data URLs guardadas)
CACHE_MAX_BYTES = 48 * 1024 * 1024
CACHE_MAX_ITEMS = 120

_cache: "OrderedDict[str, str]" = OrderedDict()
_cache_size = 0
_lock = asyncio.Lock()
_http: httpx.AsyncClient | None = None


def _client() -> httpx.AsyncClient:
    global _http
    if _http is None or _http.is_closed:
        _http = httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=8.0), follow_redirects=True)
    return _http


async def close() -> None:
    """Cierra el cliente HTTP (al apagar el servidor)."""
    if _http is not None and not _http.is_closed:
        await _http.aclose()


def _cache_get(key: str) -> str | None:
    value = _cache.get(key)
    if value is not None:
        _cache.move_to_end(key)
    return value


def _cache_put(key: str, value: str) -> None:
    global _cache_size
    if key in _cache:
        return
    _cache[key] = value
    _cache_size += len(value)
    while _cache and (_cache_size > CACHE_MAX_BYTES or len(_cache) > CACHE_MAX_ITEMS):
        _old_key, old_value = _cache.popitem(last=False)
        _cache_size -= len(old_value)


def _to_data_url(content: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"


def _process(content: bytes, mime: str) -> str | None:
    """
    Gira, reduce y convierte la imagen (se ejecuta en un hilo aparte).
    Sin Pillow instalado, se envía tal cual si no es demasiado grande.
    """
    try:
        from PIL import Image, ImageOps
    except ImportError:
        if len(content) * 4 / 3 <= MAX_DATA_URL_BYTES:
            return _to_data_url(content, mime)
        return None

    try:
        with Image.open(io.BytesIO(content)) as source:
            source.seek(0)  # GIF animado: solo el primer fotograma
            image = ImageOps.exif_transpose(source) or source
            image.load()
            has_alpha = image.mode in ("RGBA", "LA", "P") and (
                image.mode != "P" or "transparency" in image.info
            )
            image = image.convert("RGBA" if has_alpha else "RGB")
            side = settings.VISION_MAX_SIDE
            if max(image.size) > side:
                image.thumbnail((side, side), Image.LANCZOS)
            for quality in (88, 78, 65):
                buffer = io.BytesIO()
                if has_alpha:
                    # PNG conserva la transparencia (capturas, diagramas)
                    image.save(buffer, format="PNG", optimize=True)
                    out_mime = "image/png"
                else:
                    image.save(buffer, format="JPEG", quality=quality, optimize=True)
                    out_mime = "image/jpeg"
                data = buffer.getvalue()
                if len(data) * 4 / 3 <= MAX_DATA_URL_BYTES:
                    return _to_data_url(data, out_mime)
                if has_alpha:
                    # PNG demasiado grande: pasar a JPEG con fondo blanco
                    background = Image.new("RGB", image.size, (255, 255, 255))
                    background.paste(image, mask=image.split()[-1])
                    image, has_alpha = background, False
            image.thumbnail((side // 2, side // 2), Image.LANCZOS)
            buffer = io.BytesIO()
            image.convert("RGB").save(buffer, format="JPEG", quality=70, optimize=True)
            return _to_data_url(buffer.getvalue(), "image/jpeg")
    except Exception as error:  # noqa: BLE001 - imagen corrupta o formato raro
        logger.warning("No se pudo procesar la imagen: %s", error)
        if len(content) * 4 / 3 <= MAX_DATA_URL_BYTES:
            return _to_data_url(content, mime)
        return None


async def _download(url: str) -> bytes | None:
    """Descarga primero del Storage con la service key; si no, por la URL pública (solo https)."""
    location = supabase.storage_path_from_url(url)
    if location:
        content = await supabase.download_file(location[0], location[1], settings.MAX_UPLOAD_BYTES + 1)
        if content:
            return content
    if not url.startswith("https://"):
        return None
    try:
        response = await _client().get(url)
        if response.status_code == 200 and len(response.content) <= settings.MAX_UPLOAD_BYTES:
            return response.content
    except httpx.HTTPError as error:
        logger.warning("No se pudo descargar la imagen: %s", error)
    return None


async def image_data_url(url: str, mime: str) -> str | None:
    """
    Data URL (base64) de una imagen guardada, lista para enviar a cualquier modelo con visión.
    Si no se puede descargar, devuelve la URL original (el proveedor lo intentará él mismo).
    """
    if not url or (mime or "").lower() not in IMAGE_TYPES:
        return None
    cached = _cache_get(url)
    if cached:
        return cached
    content = await _download(url)
    if not content:
        return url if url.startswith("https://") else None
    data_url = await run_in_threadpool(_process, content, mime)
    if not data_url:
        return url if url.startswith("https://") else None
    async with _lock:
        _cache_put(url, data_url)
    return data_url


async def prepare_images(images: list[dict]) -> dict[str, list[str]]:
    """
    Prepara en paralelo las imágenes de varios mensajes.
    `images`: [{"message_id", "file_url", "file_type"}] -> {message_id: [data_url, ...]} (mismo orden).
    """
    results = await asyncio.gather(
        *(image_data_url(item["file_url"], item["file_type"]) for item in images),
        return_exceptions=True,
    )
    prepared: dict[str, list[str]] = {}
    for item, result in zip(images, results):
        if isinstance(result, str) and result:
            prepared.setdefault(item["message_id"], []).append(result)
        elif isinstance(result, Exception):
            logger.warning("Error preparando una imagen: %s", result)
    return prepared
