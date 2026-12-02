"""
Comunicación con los proveedores de IA: Groq (principal), Mistral y NVIDIA NIM
(modelos gigantes para PRO ULTRA). Todos usan la API de chat compatible con OpenAI.

- Los modelos se escriben como "modelo" o "groq:modelo" (Groq), "mistral:modelo"
  (Mistral) y "nvidia:org/modelo" (NVIDIA). Si un proveedor no tiene clave, sus
  modelos se saltan.
- Varias claves por proveedor (GROQ_API_KEY, GROQ_API_KEY_2...): si una se satura
  (429) o falla (clave inválida, sin saldo), se usa la siguiente al momento. La carga
  se reparte entre las claves en turnos rotatorios.

- Streaming de respuestas token a token, separando el RAZONAMIENTO (lo que el
  modelo "piensa") del CONTENIDO (la respuesta final) para el modo pensar.
- Niveles de esfuerzo: Bajo, Medio, Alto, Ultra y UltraMAX.
- Cadenas de modelos de respaldo: si un modelo no existe, tu cuenta no tiene
  acceso, está saturado o su proveedor falla, se prueba el siguiente de la lista
  (que puede ser de otro proveedor).
- Esperas cortas cuando Groq responde 429 (límite por minuto) usando retry-after.
- Ajuste automático de max_tokens al límite de tokens por minuto de la cuenta.
"""
import asyncio
from contextlib import aclosing
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import AsyncIterator

import httpx

from config import settings

logger = logging.getLogger("pedusia.groq")

# --------------------------------------------------------------------------
# Proveedores y claves
# --------------------------------------------------------------------------
PROVIDER_PREFIXES = ("groq", "mistral", "nvidia", "gemini", "cf", "openrouter", "github")
# Proveedores extra compatibles con la API de OpenAI (sin parámetros especiales de razonamiento)
EXTRA_PROVIDERS = ("gemini", "cf", "openrouter", "github")
# Sufijo interno que indica qué clave usar: "openai/gpt-oss-120b#1" = segunda clave de Groq
KEY_SEP = "#"


@dataclass(frozen=True)
class Provider:
    """Datos de conexión de un proveedor con UNA de sus claves (se leen de la configuración en cada uso)."""

    name: str
    label: str
    base_url: str
    api_key: str
    tpm: int
    key_index: int = 0
    key_count: int = 1

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    @property
    def key_label(self) -> str:
        """'Groq' o 'Groq (clave 2)' para los registros."""
        return self.label if self.key_index == 0 else f"{self.label} (clave {self.key_index + 1})"


def provider_keys(name: str) -> list[str]:
    """Claves configuradas de un proveedor."""
    if name == "mistral":
        return list(settings.MISTRAL_API_KEYS)
    if name == "nvidia":
        return list(settings.NVIDIA_API_KEYS)
    if name == "gemini":
        return list(settings.GEMINI_API_KEYS)
    if name == "cf":
        # Cloudflare necesita también el ID de cuenta (va en la URL)
        return list(settings.CLOUDFLARE_API_KEYS) if settings.CLOUDFLARE_BASE_URL else []
    if name == "openrouter":
        return list(settings.OPENROUTER_API_KEYS)
    if name == "github":
        return list(settings.GITHUB_MODELS_KEYS)
    return list(settings.GROQ_API_KEYS)


# Datos de los proveedores extra: (etiqueta, URL base, tokens por minuto aproximados)
def _extra_provider_info(name: str) -> tuple[str, str, int]:
    if name == "gemini":
        return "Gemini", settings.GEMINI_BASE_URL, 250000
    if name == "cf":
        return "Cloudflare", settings.CLOUDFLARE_BASE_URL, 60000
    if name == "openrouter":
        return "OpenRouter", settings.OPENROUTER_BASE_URL, 60000
    return "GitHub Models", settings.GITHUB_MODELS_BASE_URL, 30000


def get_provider(name: str, key_index: int = 0) -> Provider:
    """Proveedor por nombre ("groq", "mistral" o "nvidia") con la clave número key_index."""
    keys = provider_keys(name)
    index = key_index % len(keys) if keys else 0
    key = keys[index] if keys else ""
    if name == "mistral":
        return Provider("mistral", "Mistral", settings.MISTRAL_BASE_URL, key, settings.MISTRAL_TPM_LIMIT,
                        index, max(1, len(keys)))
    if name == "nvidia":
        return Provider("nvidia", "NVIDIA", settings.NVIDIA_BASE_URL, key, settings.NVIDIA_TPM_LIMIT,
                        index, max(1, len(keys)))
    if name in EXTRA_PROVIDERS:
        label, base_url, tpm = _extra_provider_info(name)
        return Provider(name, label, base_url, key if base_url else "", tpm, index, max(1, len(keys)))
    return Provider("groq", "Groq", settings.GROQ_BASE_URL, key, settings.GROQ_TPM_LIMIT, index, max(1, len(keys)))


def _strip_key(model_ref: str) -> tuple[str, int]:
    """'openai/gpt-oss-120b#1' -> ('openai/gpt-oss-120b', 1)."""
    base, sep, index = model_ref.rpartition(KEY_SEP)
    if sep and index.isdigit():
        return base, int(index)
    return model_ref, 0


def base_model(model_ref: str) -> str:
    """Referencia del modelo sin el sufijo de clave."""
    return _strip_key(model_ref)[0]


def key_index_of(model_ref: str) -> int:
    return _strip_key(model_ref)[1]


def split_model(model_ref: str) -> tuple[str, str]:
    """'mistral:mistral-large-4' -> ('mistral', 'mistral-large-4'); 'openai/gpt-oss-20b' -> ('groq', ...)."""
    model_ref = base_model(model_ref)
    prefix, sep, rest = model_ref.partition(":")
    if sep and rest and prefix.strip().lower() in PROVIDER_PREFIXES:
        return prefix.strip().lower(), rest.strip()
    return "groq", model_ref


def provider_of(model_ref: str) -> Provider:
    return get_provider(split_model(model_ref)[0], key_index_of(model_ref))


def model_name(model_ref: str) -> str:
    """Nombre del modelo tal y como lo espera la API del proveedor (sin prefijo ni clave)."""
    return split_model(model_ref)[1]


def usable_chain(chain: list[str]) -> list[str]:
    """Quita los modelos cuyo proveedor no tiene clave configurada."""
    return [model for model in chain if provider_of(model).configured]


class KeyPool:
    """
    Estado de las claves: cuáles están en pausa (saturadas o rechazadas) y a quién le toca.
    Las claves sanas se usan por turnos para repartir los límites por minuto.
    """

    def __init__(self) -> None:
        self._cooldown: dict[tuple[str, int], float] = {}
        self._turn: dict[str, int] = {}

    def penalize(self, model_ref: str, seconds: float) -> None:
        provider = provider_of(model_ref)
        if provider.key_count > 1:
            self._cooldown[(provider.name, provider.key_index)] = time.monotonic() + max(1.0, seconds)

    def resting(self, provider_name: str, index: int) -> bool:
        return self._cooldown.get((provider_name, index), 0.0) > time.monotonic()

    def order(self, provider_name: str) -> list[int]:
        """Índices de clave en el orden en que conviene probarlas."""
        count = len(provider_keys(provider_name))
        if count <= 1:
            return [0]
        start = self._turn.get(provider_name, 0) % count
        self._turn[provider_name] = start + 1
        rotated = [(start + i) % count for i in range(count)]
        # Primero las sanas (por turno); después las que están en pausa (por si ya se recuperaron)
        return [i for i in rotated if not self.resting(provider_name, i)] + \
               [i for i in rotated if self.resting(provider_name, i)]

    def expand(self, chain: list[str]) -> list[str]:
        """Cada modelo, una vez por clave: ['m#0', 'm#1', 'otro'] (sin sufijo si solo hay una clave)."""
        result: list[str] = []
        turns: dict[str, list[int]] = {}
        for model_ref in chain:
            ref = base_model(model_ref)
            name = split_model(ref)[0]
            if len(provider_keys(name)) <= 1:
                result.append(ref)
                continue
            if name not in turns:
                turns[name] = self.order(name)
            result.extend(f"{ref}{KEY_SEP}{index}" for index in turns[name])
        return result

    def expand_all(self, models: list[str]) -> list[str]:
        """Todas las combinaciones modelo-clave (PedusCode reparte la carga entre todas)."""
        result: list[str] = []
        for model_ref in models:
            ref = base_model(model_ref)
            count = len(provider_keys(split_model(ref)[0]))
            result.extend([ref] if count <= 1 else [f"{ref}{KEY_SEP}{i}" for i in range(count)])
        return result


key_pool = KeyPool()


def merge_system_messages(messages: list[dict]) -> list[dict]:
    """Une todas las instrucciones de sistema en un único mensaje al principio (lo exigen muchos modelos abiertos)."""
    return mistral_messages(messages)


def _mistral_reasoning(name: str) -> bool:
    """Modelos de Mistral con razonamiento ajustable (reasoning_effort)."""
    return name.startswith((
        "mistral-small-latest", "mistral-small-2603", "mistral-small-4",
        "mistral-medium-latest", "mistral-medium-3-5", "mistral-medium-2604",
        "mistral-large-4", "magistral-",
    ))


# Catálogo público de modelos de PedusGPT
MODEL_CATALOG: dict[str, dict] = {
    "pedus-gpt-2": {
        "name": "PedusGPT 2",
        "tier": "basic",
        "chain": settings.MODEL_CHAIN_BASIC,
        "reasoning_effort": "low",
    },
    "pedus-gpt-2-pro": {
        "name": "PedusGPT 2 PRO",
        "tier": "pro",
        "chain": settings.MODEL_CHAIN_PRO,
        "reasoning_effort": "medium",
    },
    "pedus-gpt-2-pro-ultra": {
        "name": "PedusGPT 2 PRO ULTRA",
        "tier": "ultra",
        "chain": settings.MODEL_CHAIN_ULTRA,
        "reasoning_effort": "high",
    },
    # --- Labs: modelos de prueba SOLO para admin y owner (NVIDIA NIM, mucho más potentes) ---
    "pedus-gpt-3-preview": {
        "name": "PedusGPT 3 Preview",
        "tier": "labs",
        "chain": settings.MODEL_CHAIN_LABS,
        "reasoning_effort": "high",
        "admin_only": True,
    },
    "pedus-gpt-3-reasoning": {
        "name": "PedusGPT 3 Reasoning Preview",
        "tier": "labs",
        "chain": settings.MODEL_CHAIN_LABS_REASON,
        "reasoning_effort": "high",
        "admin_only": True,
        "deep": True,
    },
    "pedus-gpt-3-flash": {
        "name": "PedusGPT 3 Flash Preview",
        "tier": "labs",
        "chain": settings.MODEL_CHAIN_LABS_FLASH,
        "reasoning_effort": "medium",
        "admin_only": True,
    },
}
ULTRA_MODEL = "pedus-gpt-2-pro-ultra"
LABS_MODELS = {key for key, info in MODEL_CATALOG.items() if info.get("admin_only")}


def model_allowed(model_key: str, is_admin: bool) -> bool:
    """¿Puede este usuario usar el modelo? Los Labs son solo para admin y owner."""
    info = MODEL_CATALOG.get(model_key)
    if not info:
        return False
    if info.get("admin_only"):
        # Los Labs funcionan SOLO con NVIDIA NIM: sin clave de NVIDIA no se muestran
        return is_admin and settings.LABS_ENABLED and bool(settings.NVIDIA_API_KEYS)
    return True


def public_catalog(is_admin: bool = False) -> list[dict]:
    """Modelos visibles para el usuario (sin los Labs si no es admin)."""
    return [
        {"id": key, "name": info["name"], "tier": info["tier"], "labs": bool(info.get("admin_only"))}
        for key, info in MODEL_CATALOG.items()
        if model_allowed(key, is_admin)
    ]

# Modelo con razonamiento de respaldo por nivel (si la cadena elegida no tiene ninguno)
REASONING_FALLBACK = {
    "basic": "openai/gpt-oss-20b",
    "pro": "openai/gpt-oss-120b",
    "ultra": "openai/gpt-oss-120b",
    "labs": "nvidia:moonshotai/kimi-k3.1-pro",  # los Labs nunca usan modelos de Groq
}

# Niveles de esfuerzo del modo pensar.
#   level  -> reasoning_effort que se envía a Groq
#   tokens -> máximo de tokens deseado (razonamiento + respuesta)
#   deep   -> usa la cadena de modelos más potente (GROQ_MODEL_DEEP)
#   multipass -> UltraMAX: borrador + revisión crítica + respuesta final
EFFORTS: dict[str, dict] = {
    "low": {"level": "low", "tokens": settings.MAX_TOKENS, "max_only": False, "deep": False, "multipass": False},
    "medium": {"level": "medium", "tokens": max(settings.MAX_TOKENS, 6144), "max_only": False, "deep": False, "multipass": False},
    "high": {"level": "high", "tokens": max(settings.MAX_TOKENS, 8192), "max_only": False, "deep": False, "multipass": False},
    "ultra": {"level": "high", "tokens": max(settings.MAX_TOKENS, 12288), "max_only": True, "deep": True, "multipass": False},
    "ultramax": {"level": "high", "tokens": max(settings.MAX_TOKENS, 12288), "max_only": True, "deep": True, "multipass": True},
}

# Parámetros opcionales que algunos modelos no aceptan (se quitan si Groq protesta)
EXTRA_KEYS = ("reasoning_effort", "include_reasoning", "reasoning_format", "chat_template_kwargs")


def _nvidia_reasoning(name: str) -> bool:
    """Modelos de NVIDIA NIM que piensan antes de responder (devuelven reasoning_content)."""
    low = name.lower()
    return any(key in low for key in (
        "kimi", "mistral-large", "mistral-medium", "deepseek", "glm", "nemotron", "minimax", "qwen3", "gpt-oss", "step-",
    ))


def is_reasoning_model(model_ref: str) -> bool:
    """True si el modelo puede devolver su razonamiento."""
    provider, name = split_model(model_ref)
    if provider == "mistral":
        return _mistral_reasoning(name)
    if provider == "nvidia":
        return _nvidia_reasoning(name)
    if provider in EXTRA_PROVIDERS:
        # Los proveedores de respaldo se usan sin razonamiento visible
        return False
    return name.startswith(("openai/gpt-oss", "qwen/qwen3", "minimaxai/", "meta-models/muse"))


def reasoning_chain(chain: list[str], tier: str) -> list[str]:
    """Deja solo los modelos con razonamiento (manteniendo el orden) para el modo pensar."""
    models = [model for model in chain if is_reasoning_model(model)]
    return models or [REASONING_FALLBACK.get(tier, "openai/gpt-oss-120b")]


def _content_size(content) -> int:
    """Caracteres de un contenido (texto o lista multimodal). Las imágenes cuentan como ~1.000 tokens."""
    if isinstance(content, str):
        return len(content)
    total = 0
    for part in content or []:
        if part.get("type") == "text":
            total += len(part.get("text") or "")
        else:
            total += 3200
    return total


def estimate_tokens(messages: list[dict]) -> int:
    """Estimación prudente de los tokens de entrada (~3,2 caracteres por token)."""
    chars = sum(_content_size(m.get("content")) for m in messages)
    return int(chars / 3.2) + 8 * len(messages)


def fit_max_tokens(messages: list[dict], desired: int, tpm: int | None = None) -> int:
    """
    Groq rechaza (413) las peticiones cuya entrada + max_tokens supera el límite
    de tokens por minuto de la cuenta. Ajusta max_tokens para que siempre quepa.
    `tpm` permite usar el límite de otro proveedor (Mistral).
    """
    budget = (tpm or settings.GROQ_TPM_LIMIT) - estimate_tokens(messages) - 300
    return max(1024, min(desired, budget))


def _text_of(content) -> str:
    """Texto plano de un contenido (cadena o lista de partes)."""
    if isinstance(content, str):
        return content
    return "\n".join(part.get("text") or "" for part in content or [] if isinstance(part, dict) and part.get("type") == "text")


def mistral_messages(messages: list[dict]) -> list[dict]:
    """
    Mistral exige que el último mensaje sea del usuario y no admite instrucciones
    de sistema al final de la conversación: se unen todas en un único mensaje de
    sistema al principio (en el mismo orden).
    """
    systems = [_text_of(m.get("content")) for m in messages if m.get("role") == "system"]
    rest = [m for m in messages if m.get("role") != "system"]
    result = [{"role": "system", "content": "\n\n".join(part for part in systems if part)}] if systems else []
    result.extend(rest)
    if not rest or rest[-1].get("role") != "user":
        result.append({"role": "user", "content": "Continúa."})
    return result


def split_chunks(content) -> tuple[str, str]:
    """
    Separa (respuesta, razonamiento) de un contenido en formato de Mistral:
    una cadena o una lista de partes {"type": "text"} / {"type": "thinking", "thinking": [...]}.
    """
    if isinstance(content, str):
        return content, ""
    text, thinking = [], []
    for part in content or []:
        if isinstance(part, str):
            text.append(part)
            continue
        if not isinstance(part, dict):
            continue
        if part.get("type") == "thinking":
            for inner in part.get("thinking") or []:
                if isinstance(inner, str):
                    thinking.append(inner)
                elif isinstance(inner, dict) and inner.get("text"):
                    thinking.append(inner["text"])
        elif part.get("type") == "text" and part.get("text"):
            text.append(part["text"])
    return "".join(text), "".join(thinking)


class GroqError(Exception):
    """Error al hablar con Groq. `friendly` es seguro para mostrar al usuario."""

    def __init__(self, status_code: int, code: str, message: str, friendly: str | None = None,
                 retry_after: float | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.friendly = friendly or "Ups, algo salió mal. Intenta de nuevo."
        self.retry_after = retry_after

    @property
    def model_unavailable(self) -> bool:
        """True si el error indica que el modelo no existe o no está disponible."""
        text = f"{self.code} {self.message}".lower()
        if self.status_code in (403, 404):
            return True
        if self.status_code == 400 and any(
            key in text for key in (
                "model_not_found", "decommissioned", "does not exist", "not supported", "model_permission",
                "invalid model", "invalid_model", "unknown model", "no such model",
            )
        ):
            return True
        return False

    @property
    def bad_parameter(self) -> bool:
        text = f"{self.code} {self.message}".lower()
        return self.status_code in (400, 422) and any(
            key in text for key in ("reasoning", "property", "parameter", "extra_forbidden", "extra inputs")
        )

    @property
    def image_rejected(self) -> bool:
        """True si el modelo no acepta (o no pudo descargar) las imágenes: se prueba otro con visión."""
        text = f"{self.code} {self.message}".lower()
        return self.status_code in (400, 415, 422) and any(
            key in text for key in ("image", "vision", "multimodal", "multi-modal", "media type", "modality")
        )

    @property
    def provider_failure(self) -> bool:
        """Fallo del proveedor (clave inválida, sin saldo, caído...): conviene probar otro."""
        return self.status_code in (401, 402, 408, 409) or self.status_code >= 500

    @property
    def rate_limited(self) -> bool:
        return self.status_code == 429

    @property
    def too_large(self) -> bool:
        return self.status_code == 413


class ThinkFilter:
    """Elimina en streaming el contenido entre <think> y </think>."""

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.buffer = ""
        self.inside = False

    def feed(self, chunk: str) -> str:
        self.buffer += chunk
        output = []
        while self.buffer:
            if self.inside:
                end = self.buffer.find(self.CLOSE)
                if end == -1:
                    # Conservar la cola por si la etiqueta llega partida
                    self.buffer = self.buffer[-len(self.CLOSE):]
                    break
                self.buffer = self.buffer[end + len(self.CLOSE):].lstrip("\n")
                self.inside = False
            else:
                start = self.buffer.find(self.OPEN)
                if start == -1:
                    # Emitir todo salvo un posible inicio de etiqueta al final
                    safe = len(self.buffer)
                    for i in range(1, len(self.OPEN)):
                        if self.buffer.endswith(self.OPEN[:i]):
                            safe = len(self.buffer) - i
                            break
                    output.append(self.buffer[:safe])
                    self.buffer = self.buffer[safe:]
                    break
                output.append(self.buffer[:start])
                self.buffer = self.buffer[start + len(self.OPEN):]
                self.inside = True
        return "".join(output)

    def flush(self) -> str:
        rest = "" if self.inside else self.buffer
        self.buffer = ""
        return rest


class ThinkSplitter:
    """
    Separa en streaming el texto entre <think> y </think> (razonamiento) del resto
    (respuesta). Lo usan los modelos que devuelven el razonamiento dentro del contenido.
    """

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.buffer = ""
        self.inside = False

    @staticmethod
    def _safe_cut(text: str, tag: str) -> int:
        """Posición hasta la que se puede emitir sin partir una etiqueta que llega a trozos."""
        for i in range(len(tag) - 1, 0, -1):
            if text.endswith(tag[:i]):
                return len(text) - i
        return len(text)

    def feed(self, chunk: str) -> tuple[str, str]:
        """Devuelve (respuesta, razonamiento) emitibles de este trozo."""
        self.buffer += chunk
        visible, hidden = [], []
        while self.buffer:
            tag = self.CLOSE if self.inside else self.OPEN
            index = self.buffer.find(tag)
            if index == -1:
                cut = self._safe_cut(self.buffer, tag)
                (hidden if self.inside else visible).append(self.buffer[:cut])
                self.buffer = self.buffer[cut:]
                break
            (hidden if self.inside else visible).append(self.buffer[:index])
            self.buffer = self.buffer[index + len(tag):]
            if self.inside:
                self.buffer = self.buffer.lstrip("\n")
            self.inside = not self.inside
        return "".join(visible), "".join(hidden)

    def flush(self) -> tuple[str, str]:
        rest = self.buffer
        self.buffer = ""
        return ("", rest) if self.inside else (rest, "")


def _friendly_from_status(status: int) -> str:
    if status == 429:
        return "PedusGPT está muy solicitado ahora mismo. Espera unos segundos y vuelve a intentarlo."
    if status == 413:
        return "El mensaje o el archivo es demasiado largo para este modelo. Prueba con algo más corto."
    return "Ups, algo salió mal. Intenta de nuevo."


def _parse_retry_after(value: str | None) -> float | None:
    """Convierte la cabecera retry-after ('7', '7.5', '1m30s', '850ms') en segundos."""
    if not value:
        return None
    value = value.strip().lower()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    total, found = 0.0, False
    for amount, unit in re.findall(r"([\d.]+)\s*(ms|h|m|s)", value):
        found = True
        number = float(amount)
        total += {"ms": number / 1000, "s": number, "m": number * 60, "h": number * 3600}[unit]
    return total if found else None


def _build_payload(
    model_ref: str,
    messages: list[dict],
    stream: bool,
    max_tokens: int,
    effort: str | None,
    *,
    show_reasoning: bool = False,
    deep: bool = False,
) -> dict:
    """
    Construye la petición. Cada familia de modelos usa sus propios parámetros de razonamiento:
    - gpt-oss: reasoning_effort (low/medium/high) + include_reasoning
    - qwen3: reasoning_effort (none/low/medium/high) + reasoning_format
    - muse-spark: reasoning_effort hasta xhigh + reasoning_format (temperatura por defecto)
    - Mistral (Small 4, Medium 3.5, Large 4): reasoning_effort "high" (piensa) o "none"
    """
    provider, model_id = split_model(model_ref)
    if provider == "mistral":
        payload = {
            "model": model_id,
            "messages": mistral_messages(messages),
            "stream": stream,
            "temperature": settings.TEMPERATURE,
            "max_tokens": max_tokens,
        }
        if _mistral_reasoning(model_id):
            thinks = show_reasoning or deep or effort == "high"
            payload["reasoning_effort"] = "high" if thinks else "none"
        return payload
    if provider == "nvidia":
        return _nvidia_payload(model_id, messages, stream, max_tokens, effort, show_reasoning, deep)
    if provider in EXTRA_PROVIDERS:
        # Gemini, Cloudflare, OpenRouter y GitHub Models: API de OpenAI estándar.
        # Las instrucciones de sistema se unen al principio (algunos no las aceptan en medio).
        return {
            "model": model_id,
            "messages": mistral_messages(messages),
            "stream": stream,
            "temperature": settings.TEMPERATURE,
            "max_tokens": max_tokens,
        }
    payload = {
        "model": model_id,
        "messages": messages,
        "stream": stream,
        "temperature": settings.TEMPERATURE,
        "max_tokens": max_tokens,
    }
    if model_id.startswith("openai/gpt-oss"):
        if effort in ("low", "medium", "high"):
            payload["reasoning_effort"] = effort
        payload["include_reasoning"] = bool(show_reasoning)
    elif model_id.startswith("qwen/qwen3"):
        if effort:
            payload["reasoning_effort"] = effort
        payload["reasoning_format"] = "parsed" if show_reasoning else "hidden"
    elif model_id.startswith("meta-models/muse"):
        payload.pop("temperature", None)
        if effort:
            payload["reasoning_effort"] = "xhigh" if deep else (effort if effort in ("low", "medium", "high") else "low")
        payload["reasoning_format"] = "parsed" if show_reasoning else "hidden"
    elif model_id.startswith("minimaxai/"):
        payload["reasoning_format"] = "parsed" if show_reasoning else "hidden"
    return payload


def _nvidia_payload(
    model_id: str, messages: list[dict], stream: bool, max_tokens: int, effort: str | None,
    show_reasoning: bool, deep: bool,
) -> dict:
    """
    Petición para NVIDIA NIM. Cada familia controla el razonamiento a su manera:
    - Kimi K3.x: siempre razona; reasoning_effort low / high / max (por defecto low).
    - Mistral Large 4: reasoning_effort "high" para pensar.
    - GLM, DeepSeek, Nemotron, Qwen: chat_template_kwargs (enable_thinking / thinking).
    Si el modelo rechaza un parámetro, se reintenta sin él.
    """
    thinks = show_reasoning or deep or effort == "high"
    low = model_id.lower()
    payload = {
        "model": model_id,
        "messages": merge_system_messages(messages),
        "stream": stream,
        "temperature": 0.6 if "kimi" in low else settings.TEMPERATURE,
        "max_tokens": max_tokens,
    }
    if "kimi" in low:
        payload["reasoning_effort"] = settings.KIMI_DEEP_EFFORT if deep else ("high" if thinks else "low")
    elif "mistral-large" in low or "mistral-medium" in low:
        if thinks:
            payload["reasoning_effort"] = "high"
    elif "gpt-oss" in low:
        if effort in ("low", "medium", "high"):
            payload["reasoning_effort"] = effort
    elif any(key in low for key in ("glm", "deepseek", "nemotron", "qwen3")):
        payload["chat_template_kwargs"] = {"enable_thinking": thinks, "thinking": thinks}
    return payload


class GroqService:
    """Cliente de IA multiproveedor (el nombre se mantiene por compatibilidad)."""

    def __init__(self) -> None:
        self._client: httpx.AsyncClient | None = None
        self._nvidia_models: set[str] | None = None
        self._nvidia_checked = 0.0

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=10.0))
        return self._client

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    @property
    def headers(self) -> dict:
        """Cabeceras de Groq (compatibilidad con el diagnóstico y PedusCode)."""
        return get_provider("groq").headers

    async def nvidia_models(self) -> set[str] | None:
        """
        Modelos que NVIDIA ofrece AHORA (su catálogo cambia a menudo). Se consulta como
        mucho una vez cada 30 min; None si no se pudo comprobar (entonces se prueban todos).
        """
        now = time.monotonic()
        if self._nvidia_checked and now - self._nvidia_checked < 1800:
            return self._nvidia_models
        self._nvidia_checked = now
        try:
            response = await self.client.get(f"{settings.NVIDIA_BASE_URL}/models", timeout=8.0)
            if response.status_code == 200:
                self._nvidia_models = {m.get("id") for m in response.json().get("data", []) if m.get("id")}
        except (httpx.HTTPError, ValueError) as error:
            logger.info("No se pudo leer el catálogo de NVIDIA: %s", error)
        return self._nvidia_models

    async def live_chain(self, chain: list[str]) -> list[str]:
        """Cadena utilizable: con clave, sin modelos de NVIDIA retirados y con una entrada por clave."""
        chain = usable_chain(chain)
        if any(split_model(m)[0] == "nvidia" for m in chain):
            available = await self.nvidia_models()
            if available:
                chain = [m for m in chain if split_model(m)[0] != "nvidia" or model_name(m) in available]
        return key_pool.expand(chain)

    @staticmethod
    def _timeout_for(provider: Provider, read_timeout: float | None = None) -> httpx.Timeout:
        if provider.name == "nvidia":
            return httpx.Timeout(float(read_timeout or settings.NVIDIA_TIMEOUT), connect=10.0)
        return httpx.Timeout(180.0, connect=10.0)

    @staticmethod
    async def _error_from_response(response: httpx.Response) -> GroqError:
        """Convierte una respuesta de error (formato de Groq o de Mistral) en GroqError."""
        try:
            body = json.loads(await response.aread())
            code, message = "groq_error", str(body)
            if isinstance(body, dict):
                err = body.get("error")
                if isinstance(err, dict):
                    code = str(err.get("code") or err.get("type") or "groq_error")
                    message = str(err.get("message") or body)
                elif isinstance(err, str):
                    message = err
                else:
                    # Formato de Mistral: {"object": "error", "message": ..., "type": ..., "code": ...}
                    code = str(body.get("code") or body.get("type") or "provider_error")
                    message = str(body.get("message") or body.get("detail") or body)
        except Exception:  # noqa: BLE001 - cuerpo no JSON
            code, message = "groq_error", f"HTTP {response.status_code}"
        return GroqError(
            response.status_code, code, message, _friendly_from_status(response.status_code),
            retry_after=_parse_retry_after(response.headers.get("retry-after")),
        )

    # ------------------------------------------------------------------ #
    # Streaming con razonamiento separado
    # ------------------------------------------------------------------ #
    async def _stream_single(
        self, payload: dict, provider: Provider | None = None, read_timeout: float | None = None,
    ) -> AsyncIterator[tuple[str, str]]:
        """Emite tuplas (tipo, texto) con tipo 'content' o 'reasoning'."""
        provider = provider or get_provider("groq")
        splitter = ThinkSplitter()
        async with self.client.stream(
            "POST", f"{provider.base_url}/chat/completions", headers=provider.headers, json=payload,
            timeout=self._timeout_for(provider, read_timeout),
        ) as response:
            if response.status_code != 200:
                raise await self._error_from_response(response)
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if chunk.get("error"):
                    err = chunk["error"] if isinstance(chunk["error"], dict) else {"message": str(chunk["error"])}
                    raise GroqError(500, str(err.get("code", "stream_error")), str(err.get("message", "")))
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                reasoning = delta.get("reasoning") or delta.get("reasoning_content")
                if reasoning:
                    yield "reasoning", reasoning
                content = delta.get("content")
                if not content:
                    continue
                if isinstance(content, list):
                    # Mistral: lista de partes "thinking" (razonamiento) y "text" (respuesta)
                    text, thinking = split_chunks(content)
                    if thinking:
                        yield "reasoning", thinking
                    if not text:
                        continue
                    content = text
                visible, hidden = splitter.feed(content)
                if hidden:
                    yield "reasoning", hidden
                if visible:
                    yield "content", visible
        visible, hidden = splitter.flush()
        if hidden:
            yield "reasoning", hidden
        if visible:
            yield "content", visible

    async def stream_events(
        self,
        messages: list[dict],
        chain: list[str],
        *,
        effort: str | None,
        show_reasoning: bool = False,
        max_tokens: int | None = None,
        deep: bool = False,
        max_wait: float | None = None,
        read_timeout: float | None = None,
    ) -> AsyncIterator[dict]:
        """
        Streaming probando la cadena de modelos. read_timeout: segundos máximos sin recibir nada de
        NVIDIA (los modelos gigantes a veces se quedan en cola; así se pasa antes al siguiente). Emite diccionarios:
          {"type": "reasoning", "text": ...}   razonamiento (solo si show_reasoning)
          {"type": "content", "text": ...}     respuesta
          {"type": "alive"}                    el modelo piensa en silencio (mantener la conexión)
          {"type": "waiting", "seconds": n}    el proveedor pidió esperar (límite por minuto)
          {"type": "model", "id": ..., "provider": ...}  modelo que está respondiendo
        Solo cambia de modelo si aún no se ha emitido nada del intento actual.
        """
        chain = await self.live_chain(chain)
        if not chain:
            raise GroqError(500, "missing_api_key", "No hay ningún proveedor de IA configurado (GROQ_API_KEY)")
        wait_limit = settings.GROQ_MAX_WAIT if max_wait is None else max_wait
        last_error: GroqError | None = None
        skipped: set[str] = set()   # modelos que no existen (no vale la pena probarlos con otra clave)
        # Modelo-clave saturado (429) -> segundos que pidió esperar. Nunca se espera mientras quede
        # otro modelo u otra clave libre: solo cuando TODOS están saturados se espera una vez al
        # que antes se libere (y entonces aparece "Servidores ocupados, reintentando...").
        limited: dict[str, float] = {}
        rounds: list[list[str]] = [chain]
        round_index = 0

        while round_index < len(rounds):
            current = rounds[round_index]
            for index, model_ref in enumerate(current):
                if base_model(model_ref) in skipped:
                    continue
                is_last = index == len(current) - 1
                # ¿El siguiente intento es el mismo modelo con otra clave?
                same_next = not is_last and base_model(current[index + 1]) == base_model(model_ref)
                provider = provider_of(model_ref)
                tokens = fit_max_tokens(messages, max_tokens or settings.MAX_TOKENS, provider.tpm)
                payload = _build_payload(
                    model_ref, messages, True, tokens, effort, show_reasoning=show_reasoning, deep=deep
                )
                while True:
                    started = False
                    try:
                        yield {"type": "model", "id": base_model(model_ref), "provider": provider.name}
                        # aclosing: si quien consume corta el streaming (p. ej. por tiempo), la conexión se cierra ya
                        async with aclosing(self._stream_single(payload, provider, read_timeout)) as single:
                            async for kind, text in single:
                                started = True
                                if kind == "reasoning":
                                    yield {"type": "reasoning", "text": text} if show_reasoning else {"type": "alive"}
                                else:
                                    yield {"type": "content", "text": text}
                        return
                    except GroqError as error:
                        if started:
                            raise
                        last_error = error
                        if error.bad_parameter and any(key in payload for key in EXTRA_KEYS):
                            for key in EXTRA_KEYS:
                                payload.pop(key, None)
                            continue  # reintentar el mismo modelo sin parámetros de razonamiento
                        if error.too_large and payload["max_tokens"] > 1024:
                            payload["max_tokens"] = max(1024, payload["max_tokens"] // 2)
                            continue  # pedir menos tokens de salida
                        if error.too_large and not is_last:
                            break  # otro modelo (con más contexto) puede aceptarlo
                        if error.rate_limited:
                            seconds = error.retry_after if error.retry_after is not None else (
                                8.0 if provider.name == "groq" else 3.0
                            )
                            # Esta clave/modelo está saturado: probar AL MOMENTO el siguiente
                            key_pool.penalize(model_ref, seconds)
                            limited[model_ref] = seconds
                            logger.warning("%s saturada con %s (429, %.0fs). Probando el siguiente.",
                                           provider.key_label, base_model(model_ref), seconds)
                            break
                        if error.status_code in (401, 402, 403) and same_next:
                            # Clave inválida, sin saldo o sin acceso a este modelo: otra clave puede tenerlo
                            key_pool.penalize(model_ref, 600.0 if error.status_code != 403 else 60.0)
                            logger.warning("%s rechazada (%s). Probando otra clave.", provider.key_label,
                                           error.status_code)
                            break
                        if error.model_unavailable or error.image_rejected:
                            if error.status_code == 404 or "not found" in error.message.lower() \
                                    or error.image_rejected:
                                skipped.add(base_model(model_ref))
                            logger.warning("Modelo %s no disponible (%s). Probando el siguiente.", model_ref,
                                           error.message[:200])
                            break
                        if error.provider_failure and (not is_last or limited):
                            if error.status_code in (401, 402):
                                key_pool.penalize(model_ref, 600.0)
                            logger.warning(
                                "%s falló con %s (%s). Probando el siguiente modelo.",
                                provider.key_label, base_model(model_ref), error.status_code,
                            )
                            break
                        if limited:
                            break  # quedan modelos saturados a los que esperar: no rendirse aún
                        raise
                    except httpx.HTTPError as error:
                        if started:
                            raise GroqError(
                                502, "connection", str(error), "Se cortó la conexión con PedusGPT. Intenta de nuevo."
                            ) from error
                        last_error = GroqError(
                            502, "connection", str(error), "No se pudo conectar con PedusGPT. Intenta de nuevo."
                        )
                        if isinstance(error, httpx.TimeoutException):
                            # Modelo en cola (típico de los gigantes de NVIDIA): no insistir con otra clave
                            skipped.add(base_model(model_ref))
                            logger.warning("%s tardó demasiado con %s. Probando el siguiente.", provider.label,
                                           base_model(model_ref))
                        break
            round_index += 1
            # Todos los modelos y claves están saturados: esperar UNA vez al primero que se libere
            if round_index == 1 and limited:
                retry = sorted(limited, key=limited.get)
                seconds = limited[retry[0]]
                if seconds <= wait_limit:
                    limited = {}
                    yield {"type": "waiting", "seconds": round(seconds, 1)}
                    await asyncio.sleep(seconds + 0.3)
                    rounds.append([m for m in retry if base_model(m) not in skipped])
                else:
                    last_error = GroqError(
                        429, "all_busy", "Todos los modelos saturados",
                        "PedusGPT está muy solicitado ahora mismo. Prueba de nuevo en un minuto.",
                        retry_after=seconds,
                    )
        if limited and (last_error is None or not last_error.rate_limited):
            last_error = GroqError(429, "all_busy", "Todos los modelos saturados",
                                   _friendly_from_status(429))
        raise last_error or GroqError(500, "no_models", "Ningún modelo disponible")

    async def stream_chat(
        self,
        messages: list[dict],
        model_key: str,
        *,
        model_chain: list[str] | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        """
        Compatibilidad: streaming solo de la respuesta (sin razonamiento visible).
        Emite "" mientras el modelo piensa, como señal de vida.
        """
        info = MODEL_CATALOG[model_key]
        async for event in self.stream_events(
            messages, model_chain or info["chain"], effort=info.get("reasoning_effort"), max_tokens=max_tokens
        ):
            if event["type"] == "content":
                yield event["text"]
            elif event["type"] in ("alive", "reasoning", "waiting"):
                yield ""

    # ------------------------------------------------------------------ #
    # Petición sin streaming (títulos, selector de skills)
    # ------------------------------------------------------------------ #
    async def complete(
        self, messages: list[dict], chain: list[str], max_tokens: int = 30, *, timeout: float = 30.0,
        json_mode: bool = False,
    ) -> str:
        last_error: GroqError | None = None
        chain = await self.live_chain(chain)
        if not chain:
            raise GroqError(500, "missing_api_key", "No hay ningún proveedor de IA configurado")
        skipped: set[str] = set()
        for model_ref in chain:
            if base_model(model_ref) in skipped:
                continue
            provider = provider_of(model_ref)
            # Los modelos con razonamiento gastan tokens "pensando": darles margen
            tokens = max(max_tokens, 400) if is_reasoning_model(model_ref) and provider.name != "mistral" else max_tokens
            payload = _build_payload(model_ref, messages, False, tokens, "low")
            if json_mode:
                payload["response_format"] = {"type": "json_object"}
            request_timeout = min(timeout, float(settings.NVIDIA_TIMEOUT)) if provider.name == "nvidia" else timeout
            try:
                for _attempt in range(3):
                    response = await self.client.post(
                        f"{provider.base_url}/chat/completions", headers=provider.headers, json=payload,
                        timeout=request_timeout,
                    )
                    if response.status_code == 200:
                        break
                    error = await self._error_from_response(response)
                    if error.bad_parameter and any(key in payload for key in (*EXTRA_KEYS, "response_format")):
                        for key in (*EXTRA_KEYS, "response_format"):
                            payload.pop(key, None)
                        continue
                    raise error
                else:
                    raise await self._error_from_response(response)
                message = response.json()["choices"][0]["message"]
                text, _thinking = split_chunks(message.get("content") or "")
                filt = ThinkFilter()
                return (filt.feed(text) + filt.flush()).strip()
            except GroqError as error:
                last_error = error
                if error.rate_limited:
                    key_pool.penalize(model_ref, error.retry_after or 30.0)
                    continue
                if error.status_code in (401, 402):
                    key_pool.penalize(model_ref, 600.0)
                    continue
                if error.model_unavailable:
                    if error.status_code == 404:
                        skipped.add(base_model(model_ref))
                    continue
                if error.provider_failure:
                    continue
                raise
            except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as error:
                last_error = GroqError(502, "connection", str(error))
                if isinstance(error, httpx.TimeoutException):
                    skipped.add(base_model(model_ref))
                continue
        raise last_error or GroqError(500, "no_models", "Ningún modelo disponible")


groq_service = GroqService()
