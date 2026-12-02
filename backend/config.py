"""
Configuración central de PedusGPT.
Todas las variables sensibles se leen de variables de entorno (o del archivo .env en local).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent / ".env"
SECRET_NAMES = (
    "GROQ_API_KEY", "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_KEY",
    "MISTRAL_API_KEY", "NVIDIA_API_KEY", "TAVILY_API_KEY", "EXA_API_KEY", "LANGSEARCH_API_KEY",
    "GEMINI_API_KEY", "CLOUDFLARE_API_TOKEN", "OPENROUTER_API_KEY", "GITHUB_MODELS_TOKEN",
)

# Variables que ya existían en el sistema ANTES de leer el .env (útil para el diagnóstico:
# una GROQ_API_KEY antigua guardada en Windows/macOS podía "tapar" la del .env).
SYSTEM_ENV_VARS = {name for name in SECRET_NAMES if os.environ.get(name)}

# Cargar .env si existe. override=True: en local el .env manda sobre las variables del sistema.
# (En Render no hay .env: las variables vienen del panel y esto no cambia nada.)
load_dotenv(ENV_FILE, override=True)

# Caracteres invisibles que a veces se cuelan al copiar y pegar
_INVISIBLE = "\u200b\u200c\u200d\u2060\ufeff\u00a0"


def _env(name: str, default: str = "") -> str:
    """Lee una variable de entorno y elimina espacios, comillas y caracteres invisibles."""
    value = os.getenv(name, default) or ""
    for char in _INVISIBLE:
        value = value.replace(char, "")
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
    return value


def _env_keys(name: str) -> list[str]:
    """
    Claves de API de un proveedor, en orden de preferencia:
    NAME, NAME_2, NAME_3 ... NAME_5 y, además, NAMES (varias separadas por comas).
    Si la primera falla o se satura, se usa la siguiente automáticamente.
    """
    keys: list[str] = []
    candidates = [_env(name)] + [_env(f"{name}_{index}") for index in range(2, 6)]
    candidates += [item.strip() for item in _env(f"{name}S").split(",")]
    for key in candidates:
        if key and key not in keys:
            keys.append(key)
    return keys


def _env_list(name: str, default: str) -> list[str]:
    """Lee una lista separada por comas (ej: cadenas de modelos de respaldo)."""
    raw = _env(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# Modelos retirados (devuelven error y solo hacen perder tiempo) y su sustituto.
# Así, aunque en Render quede una variable GROQ_MODEL_* antigua, no se intenta usar.
RETIRED_MODELS = {
    "llama-3.1-8b-instant": "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile": "openai/gpt-oss-120b",
    "llama-3.1-405b-reasoning": "openai/gpt-oss-120b",
    "llama3-8b-8192": "openai/gpt-oss-20b",
    "llama3-70b-8192": "openai/gpt-oss-120b",
    "groq/compound": "openai/gpt-oss-120b",
    "groq/compound-mini": "openai/gpt-oss-20b",
    "qwen/qwen3-32b": "qwen/qwen3.8-27b",
    "qwen/qwen3.6-27b": "qwen/qwen3.8-27b",
    "meta-llama/llama-4-scout-17b-16e-instruct": "qwen/qwen3.8-27b",
    "moonshotai/kimi-k2-instruct": "openai/gpt-oss-120b",
    "mistral:magistral-medium-latest": "mistral:mistral-medium-latest",
    "mistral:magistral-small-latest": "mistral:mistral-small-latest",
}


# Valores por defecto de versiones anteriores (los copió render.yaml / .env.example).
# Si una variable conserva EXACTAMENTE ese valor antiguo, se usa el nuevo valor por defecto
# (con Mistral y sin modelos retirados) sin que tengas que tocar nada en Render.
LEGACY_CHAIN_DEFAULTS = {
    "GROQ_MODEL_BASIC": "llama-3.1-8b-instant,openai/gpt-oss-20b",
    "GROQ_MODEL_PRO": "llama-3.3-70b-versatile,openai/gpt-oss-120b",
    "GROQ_MODEL_ULTRA": "llama-3.1-405b-reasoning,openai/gpt-oss-120b",
    "GROQ_MODEL_TITLE": "llama-3.1-8b-instant,openai/gpt-oss-20b",
    "GROQ_MODEL_DEEP": "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b",
    "GROQ_MODEL_REVIEW": "qwen/qwen3.8-27b,openai/gpt-oss-20b,openai/gpt-oss-120b",
    "GROQ_MODEL_ROUTER": "openai/gpt-oss-20b,llama-3.1-8b-instant",
    "PEDUSCODE_PLANNER_MODELS": "openai/gpt-oss-120b,llama-3.3-70b-versatile,openai/gpt-oss-20b",
    "PEDUSCODE_WORKER_MODELS": "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b,llama-3.3-70b-versatile",
}

# Valores por defecto de la versión anterior (Mistral primero, sin NVIDIA): si alguien los
# copió tal cual en sus variables, se actualizan solos a las cadenas nuevas.
PREVIOUS_CHAIN_DEFAULTS = {
    "GROQ_MODEL_ULTRA": (
        "mistral:mistral-large-4,mistral:mistral-medium-latest,openai/gpt-oss-120b,qwen/qwen3.8-27b",
    ),
    "GROQ_MODEL_DEEP": (
        "mistral:mistral-large-4,openai/gpt-oss-120b,mistral:mistral-medium-latest,qwen/qwen3.8-27b",
    ),
}


def _env_chain(name: str, default: str) -> list[str]:
    """Cadena de modelos: sustituye los retirados y elimina duplicados manteniendo el orden."""
    current = ",".join(item.strip() for item in _env(name, default).split(",") if item.strip())
    if current == LEGACY_CHAIN_DEFAULTS.get(name) or current in PREVIOUS_CHAIN_DEFAULTS.get(name, ()):
        current = default
    chain: list[str] = []
    for model in [item.strip() for item in current.split(",") if item.strip()]:
        model = RETIRED_MODELS.get(model, model)
        if model not in chain:
            chain.append(model)
    return chain or _env_list(name, default)


def _with_backups(chain: list[str], backups: list[str]) -> list[str]:
    """Añade al final de una cadena los modelos de reserva que aún no estén en ella."""
    return list(chain) + [model for model in backups if model not in chain]


def _nvidia_chain(name: str, default: str) -> list[str]:
    """
    Cadena SOLO con modelos de NVIDIA NIM (para los Labs). Si en Render se pone otro proveedor
    por error, se ignora; si no queda ninguno, se usa la cadena por defecto.
    """
    chain = [model for model in _env_chain(name, default) if model.startswith("nvidia:")]
    return chain or [model for model in _env_list(name, default) if model.startswith("nvidia:")]


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


class Settings:
    """Contenedor de configuración (solo lectura en tiempo de ejecución)."""

    APP_NAME = "PedusGPT"
    VERSION = "1.0.0"

    # --- Entorno ---
    ENVIRONMENT = _env("ENVIRONMENT", "production")
    IS_PRODUCTION = ENVIRONMENT == "production"

    # --- Groq ---
    # Varias claves (GROQ_API_KEY, GROQ_API_KEY_2...): si una falla o se satura se usa la siguiente
    GROQ_API_KEYS = _env_keys("GROQ_API_KEY")
    GROQ_API_KEY = GROQ_API_KEYS[0] if GROQ_API_KEYS else ""
    GROQ_BASE_URL = _env("GROQ_BASE_URL", "https://api.groq.com/openai/v1")

    # Cadenas de modelos por nivel. Se prueba el primero y, si no existe, no está
    # disponible para tu cuenta, está saturado o el proveedor falla, se pasa al siguiente.
    # Formato: "modelo" o "groq:modelo" = Groq · "mistral:modelo" = Mistral (respaldo / ULTRA).
    # Los modelos de Mistral se saltan solos si no hay MISTRAL_API_KEY.
    MODEL_CHAIN_BASIC = _env_chain(
        "GROQ_MODEL_BASIC", "openai/gpt-oss-20b,qwen/qwen3.8-27b,mistral:mistral-small-latest"
    )
    MODEL_CHAIN_PRO = _env_chain(
        "GROQ_MODEL_PRO", "openai/gpt-oss-120b,mistral:mistral-medium-latest,qwen/qwen3.8-27b"
    )
    # PRO ULTRA: Kimi K3.1 Pro y Mistral Large 4 en NVIDIA (los más potentes gratis), después
    # Mistral Large 4 en Mistral y, de respaldo, Groq. Los "nvidia:" se saltan sin NVIDIA_API_KEY.
    MODEL_CHAIN_ULTRA = _env_chain(
        "GROQ_MODEL_ULTRA",
        "nvidia:moonshotai/kimi-k3.1-pro,nvidia:mistralai/mistral-large-4-1t-a52b,mistral:mistral-large-4,"
        "mistral:mistral-medium-latest,openai/gpt-oss-120b,qwen/qwen3.8-27b",
    )
    MODEL_CHAIN_TITLE = _env_chain(
        "GROQ_MODEL_TITLE", "openai/gpt-oss-20b,mistral:ministral-8b-latest,qwen/qwen3.8-27b"
    )
    # Modelo con visión de Groq para analizar imágenes adjuntas (el primero de la cadena de visión)
    _vision = _env("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
    GROQ_VISION_MODEL = RETIRED_MODELS.get(_vision, _vision)
    # Cadena de modelos CON VISIÓN: si uno falla, está saturado o no existe, se prueba el siguiente
    # (de otro proveedor y con otra clave). Así la IA casi nunca dice "no puedo ver la imagen".
    # Los "nvidia:" y "mistral:" se saltan solos si no hay clave de ese proveedor.
    MODEL_CHAIN_VISION = _env_chain(
        "MODEL_CHAIN_VISION",
        ",".join(item for item in (
            GROQ_VISION_MODEL,
            "nvidia:nvidia/nemotron-3.5-super-vl-120b-a12b",
            "nvidia:moonshotai/kimi-k3.1-pro",
            "mistral:mistral-medium-latest",
            "nvidia:google/gemma-3-12b-it",
            "mistral:mistral-small-latest",
        ) if item),
    )
    # Visión para los esfuerzos Ultra/UltraMAX y los modelos Labs: los más potentes primero
    MODEL_CHAIN_VISION_DEEP = _env_chain(
        "MODEL_CHAIN_VISION_DEEP",
        "nvidia:moonshotai/kimi-k3.1-pro,nvidia:nvidia/nemotron-3.5-super-vl-120b-a12b,"
        + ",".join(MODEL_CHAIN_VISION),
    )
    VISION_ENABLED = _env("VISION_ENABLED", "true").lower() != "false"
    # Imágenes que se envían a la IA por petición (las más recientes de la conversación)
    VISION_MAX_IMAGES = max(1, min(8, _env_int("VISION_MAX_IMAGES", 5)))
    # Mensajes del usuario hacia atrás en los que se buscan imágenes (para poder preguntar
    # "¿y qué pone abajo?" sobre una foto enviada antes)
    VISION_HISTORY_MESSAGES = max(1, min(10, _env_int("VISION_HISTORY_MESSAGES", 4)))
    # Lado máximo (px) al que se reducen las imágenes antes de enviarlas (más rápido y compatible)
    VISION_MAX_SIDE = max(512, _env_int("VISION_MAX_SIDE", 1568))
    # Modelo de transcripción (respaldo de voz para navegadores sin Web Speech API)
    GROQ_STT_MODEL = _env("GROQ_STT_MODEL", "whisper-large-v3-turbo")

    # --- Modo pensar y niveles de esfuerzo ---
    # Modelos para los esfuerzos Ultra y UltraMAX (el primero disponible).
    # Si tu cuenta tiene acceso Enterprise puedes poner delante meta-models/muse-spark-open.
    MODEL_CHAIN_DEEP = _env_chain(
        "GROQ_MODEL_DEEP",
        "nvidia:moonshotai/kimi-k3.1-pro,mistral:mistral-large-4,nvidia:mistralai/mistral-large-4-1t-a52b,"
        "openai/gpt-oss-120b,mistral:mistral-medium-latest,qwen/qwen3.8-27b",
    )
    # Modelo revisor de UltraMAX (otro modelo reparte el límite de tokens por minuto)
    MODEL_CHAIN_REVIEW = _env_chain(
        "GROQ_MODEL_REVIEW", "mistral:mistral-medium-latest,qwen/qwen3.8-27b,openai/gpt-oss-20b"
    )
    # Modelo rápido que decide qué skills encajan y si hace falta buscar en internet
    MODEL_CHAIN_ROUTER = _env_chain(
        "GROQ_MODEL_ROUTER", "openai/gpt-oss-20b,mistral:ministral-8b-latest,qwen/qwen3.8-27b"
    )
    # --- Modelos Labs (SOLO admin y owner): modelos de prueba mucho más potentes en NVIDIA NIM ---
    # Funcionan ÚNICAMENTE con NVIDIA NIM (nunca con Groq, Mistral ni los respaldos): si NVIDIA no
    # responde, se prueba otro modelo de NVIDIA. Sin NVIDIA_API_KEY no aparecen en el selector.
    # Puedes poner varias claves (NVIDIA_API_KEY_2...) para repartir el límite por minuto.
    LABS_ENABLED = _env("LABS_ENABLED", "true").lower() != "false"
    # PedusGPT 3 Preview: el más inteligente (Kimi K3.1 Pro, Nemotron 3 Ultra 550B, Mistral Large 4 1T)
    MODEL_CHAIN_LABS = _nvidia_chain(
        "MODEL_CHAIN_LABS",
        "nvidia:moonshotai/kimi-k3.1-pro,nvidia:nvidia/nemotron-3-ultra-550b-a55b,"
        "nvidia:mistralai/mistral-large-4-1t-a52b,nvidia:z-ai/glm-5.3-flash,nvidia:minimaxai/minimax-m3.1-flash",
    )
    # PedusGPT 3 Reasoning Preview: piensa a fondo antes de responder (mates, ciencias, lógica)
    MODEL_CHAIN_LABS_REASON = _nvidia_chain(
        "MODEL_CHAIN_LABS_REASON",
        "nvidia:nvidia/nemotron-3-ultra-550b-a55b,nvidia:stepfun-ai/step-5-preview,"
        "nvidia:moonshotai/kimi-k3.1-pro,nvidia:mistralai/mistral-large-4-1t-a52b,nvidia:z-ai/glm-5.3-flash",
    )
    # PedusGPT 3 Flash Preview: casi tan listo y mucho más rápido
    MODEL_CHAIN_LABS_FLASH = _nvidia_chain(
        "MODEL_CHAIN_LABS_FLASH",
        "nvidia:minimaxai/minimax-m3.1-flash,nvidia:z-ai/glm-5.3-flash,"
        "nvidia:nvidia/nemotron-3.5-lightning-30b-a3b,nvidia:moonshotai/kimi-k3.1-pro",
    )
    # Labs con imágenes: solo modelos de NVIDIA con visión
    MODEL_CHAIN_VISION_LABS = _nvidia_chain(
        "MODEL_CHAIN_VISION_LABS",
        "nvidia:nvidia/nemotron-3.5-super-vl-120b-a12b,nvidia:moonshotai/kimi-k3.1-pro,nvidia:google/gemma-3-12b-it",
    )
    # Revisor de UltraMAX en los Labs (modelos rápidos de NVIDIA)
    MODEL_CHAIN_REVIEW_LABS = _nvidia_chain(
        "MODEL_CHAIN_REVIEW_LABS",
        "nvidia:minimaxai/minimax-m3.1-flash,nvidia:z-ai/glm-5.3-flash,nvidia:mistralai/mistral-large-4-1t-a52b",
    )

    # --- UltraMAX: tiempos máximos por fase (los modelos gigantes de NVIDIA pueden quedarse en cola) ---
    # Borrador: al pasar este tiempo se sigue con lo que haya (borrador o razonamiento)
    ULTRAMAX_DRAFT_SECONDS = max(30, _env_int("ULTRAMAX_DRAFT_SECONDS", 150))
    # Revisión: si tarda más, se sigue sin ella
    ULTRAMAX_REVIEW_SECONDS = max(15, _env_int("ULTRAMAX_REVIEW_SECONDS", 60))
    # Segundos sin recibir nada de NVIDIA antes de probar el siguiente modelo (en Ultra y UltraMAX)
    ULTRAMAX_NVIDIA_WAIT = max(15, _env_int("ULTRAMAX_NVIDIA_WAIT", 35))
    # Razonamiento de Kimi en los esfuerzos profundos: "high" (recomendado) o "max" (tarda minutos)
    KIMI_DEEP_EFFORT = _env("KIMI_DEEP_EFFORT", "high").lower() if _env("KIMI_DEEP_EFFORT", "high").lower() in (
        "low", "high", "max") else "high"

    # Respuestas UltraMAX al día para MAX/admin (el owner no tiene límite)
    ULTRAMAX_DAILY_LIMIT = _env_int("ULTRAMAX_DAILY_LIMIT", 10)
    # Segundos máximos que se espera a Groq cuando responde 429 antes de probar otro modelo
    GROQ_MAX_WAIT = max(0, _env_int("GROQ_MAX_WAIT", 40))

    # --- Skills ---
    SKILLS_MAX_PER_USER = max(1, _env_int("SKILLS_MAX_PER_USER", 20))
    SKILLS_MAX_OWNER = max(1, _env_int("SKILLS_MAX_OWNER", 100))
    # Caracteres de skills que se añaden al contexto de cada respuesta (todas las activas juntas).
    # Con el plan gratuito de Groq (8.000 tokens/min) no conviene pasar de ~12.000.
    SKILL_CONTEXT_CHARS = max(2000, _env_int("SKILL_CONTEXT_CHARS", 12000))
    # Opcional: token de GitHub (sin permisos) para importar skills sin el límite de 60 peticiones/hora
    GITHUB_TOKEN = _env("GITHUB_TOKEN")

    # --- Mistral (proveedor de respaldo y modelo principal de PRO ULTRA) ---
    # Opcional: sin clave, los modelos "mistral:..." de las cadenas se saltan.
    MISTRAL_API_KEYS = _env_keys("MISTRAL_API_KEY")
    MISTRAL_API_KEY = MISTRAL_API_KEYS[0] if MISTRAL_API_KEYS else ""
    MISTRAL_BASE_URL = _env("MISTRAL_BASE_URL", "https://api.mistral.ai/v1").rstrip("/")
    # Tokens por minuto de cada modelo de Mistral en tu cuenta (modo gratis: ~20.000)
    MISTRAL_TPM_LIMIT = max(4000, _env_int("MISTRAL_TPM_LIMIT", 20000))

    # --- NVIDIA NIM (build.nvidia.com): modelos enormes gratis (Kimi K3.1 Pro, Mistral Large 4...) ---
    # Opcional. ~40 peticiones/minuto por modelo. Sus condiciones lo limitan a pruebas/evaluación.
    NVIDIA_API_KEYS = _env_keys("NVIDIA_API_KEY")
    NVIDIA_API_KEY = NVIDIA_API_KEYS[0] if NVIDIA_API_KEYS else ""
    NVIDIA_BASE_URL = _env("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/")
    # NVIDIA no limita tokens por minuto: solo sirve para calcular el máximo de la respuesta
    NVIDIA_TPM_LIMIT = max(8000, _env_int("NVIDIA_TPM_LIMIT", 60000))
    # Segundos sin recibir nada antes de pasar al siguiente modelo (los modelos gigantes a veces hacen cola)
    NVIDIA_TIMEOUT = max(15, _env_int("NVIDIA_TIMEOUT", 60))

    # --- Proveedores gratis EXTRA (todos opcionales, solo de respaldo al final de las cadenas) ---
    # Sin clave se saltan solos. Formato de modelo en las cadenas:
    #   gemini:modelo · cf:@cf/autor/modelo · openrouter:autor/modelo:free · github:autor/modelo
    # Google AI Studio (Gemini / Gemma): sin tarjeta. ~10-15 peticiones/min y ~500/día en Flash-Lite.
    GEMINI_API_KEYS = _env_keys("GEMINI_API_KEY")
    GEMINI_BASE_URL = _env(
        "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"
    ).rstrip("/")
    # Cloudflare Workers AI: 10.000 "neuronas" gratis al día (reinicio 00:00 UTC). Necesita el ID de cuenta.
    CLOUDFLARE_API_KEYS = _env_keys("CLOUDFLARE_API_TOKEN")
    CLOUDFLARE_ACCOUNT_ID = _env("CLOUDFLARE_ACCOUNT_ID")
    CLOUDFLARE_BASE_URL = (
        f"https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/v1" if CLOUDFLARE_ACCOUNT_ID else ""
    )
    # OpenRouter: modelos ":free" (20/min y 50/día en total si nunca has comprado créditos)
    OPENROUTER_API_KEYS = _env_keys("OPENROUTER_API_KEY")
    OPENROUTER_BASE_URL = _env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    # GitHub Models: token personal (PAT) con permiso "models". 50-150 peticiones/día según el modelo.
    GITHUB_MODELS_KEYS = _env_keys("GITHUB_MODELS_TOKEN")
    GITHUB_MODELS_BASE_URL = _env("GITHUB_MODELS_BASE_URL", "https://models.github.ai/inference").rstrip("/")
    # Último recurso de TODAS las cadenas de chat: solo se usan si Groq, Mistral y NVIDIA fallan o
    # están saturados (y solo los proveedores que tengan clave).
    BACKUP_MODELS = _env_chain(
        "BACKUP_MODELS",
        "gemini:gemini-3.1-flash-lite,cf:@cf/openai/gpt-oss-120b,openrouter:openrouter/free,github:openai/gpt-4.1-mini",
    )
    MODEL_CHAIN_BASIC = _with_backups(MODEL_CHAIN_BASIC, BACKUP_MODELS)
    MODEL_CHAIN_PRO = _with_backups(MODEL_CHAIN_PRO, BACKUP_MODELS)
    MODEL_CHAIN_ULTRA = _with_backups(MODEL_CHAIN_ULTRA, BACKUP_MODELS)
    MODEL_CHAIN_TITLE = _with_backups(MODEL_CHAIN_TITLE, BACKUP_MODELS)

    # --- Moderación automática (preguntas muy peligrosas) ---
    # 1) Filtro local rápido (palabras y frases de riesgo en varios idiomas).
    # 2) Si hay riesgo, un modelo clasificador lo confirma (gpt-oss-safeguard de Groq u otro).
    # 3) Según la gravedad: aviso, borrar el mensaje (no se envía a la IA ni se guarda) o baneo.
    # Las preguntas sobre autolesiones NUNCA se castigan: se responde con apoyo y teléfonos de ayuda.
    MODERATION_ENABLED = _env("MODERATION_ENABLED", "true").lower() != "false"
    MODERATION_CHAIN = _env_chain(
        "MODERATION_MODELS",
        "openai/gpt-oss-safeguard-20b,openai/gpt-oss-20b,mistral:mistral-small-latest,qwen/qwen3.8-27b",
    )
    # Baneo automático: al llegar a este número de infracciones graves en MODERATION_STRIKE_DAYS días
    MODERATION_AUTO_BAN = _env("MODERATION_AUTO_BAN", "true").lower() != "false"
    MODERATION_BAN_STRIKES = max(1, _env_int("MODERATION_BAN_STRIKES", 3))
    MODERATION_STRIKE_DAYS = max(1, _env_int("MODERATION_STRIKE_DAYS", 30))
    # Teléfonos de ayuda que se muestran si alguien habla de hacerse daño (España por defecto)
    MODERATION_HELPLINES = _env(
        "MODERATION_HELPLINES", "024 (atención a la conducta suicida, 24 h) · Fundación ANAR 900 20 20 10 · Emergencias 112"
    )

    # --- PedusNotes (cuadernos de estudio con tutor IA, disponible en el plan gratis) ---
    NOTES_ENABLED = _env("NOTES_ENABLED", "true").lower() != "false"
    # Acciones de IA al día (resúmenes, tests, tarjetas y preguntas al tutor)
    NOTES_DAILY_LIMIT = max(1, _env_int("NOTES_DAILY_LIMIT", 25))
    NOTES_DAILY_LIMIT_MAX = max(1, _env_int("NOTES_DAILY_LIMIT_MAX", 60))
    # Cuadernos por usuario y fuentes por cuaderno (plan gratis / Plan MAX)
    NOTES_MAX_NOTEBOOKS = max(1, _env_int("NOTES_MAX_NOTEBOOKS", 10))
    NOTES_MAX_NOTEBOOKS_MAX = max(1, _env_int("NOTES_MAX_NOTEBOOKS_MAX", 30))
    NOTES_MAX_SOURCES = max(1, _env_int("NOTES_MAX_SOURCES", 8))
    NOTES_MAX_SOURCES_MAX = max(1, _env_int("NOTES_MAX_SOURCES_MAX", 15))
    # Caracteres guardados por fuente y caracteres de las fuentes que se envían a la IA en cada acción
    NOTES_SOURCE_CHARS = max(2000, _env_int("NOTES_SOURCE_CHARS", 60000))
    NOTES_CONTEXT_CHARS = max(4000, _env_int("NOTES_CONTEXT_CHARS", 18000))
    NOTES_CHAIN = _env_chain(
        "NOTES_MODELS",
        "openai/gpt-oss-120b,mistral:mistral-small-latest,qwen/qwen3.8-27b,openai/gpt-oss-20b,"
        "nvidia:minimaxai/minimax-m3.1-flash",
    )
    NOTES_CHAIN = _with_backups(NOTES_CHAIN, BACKUP_MODELS)

    # --- Avisos y actualizaciones (panel de administración) ---
    ANNOUNCEMENTS_ENABLED = _env("ANNOUNCEMENTS_ENABLED", "true").lower() != "false"

    # --- Búsqueda web (LangSearch, Tavily, Exa, DuckDuckGo y Wikipedia) ---
    # Todas las claves son opcionales: DuckDuckGo y Wikipedia funcionan sin clave.
    LANGSEARCH_API_KEYS = _env_keys("LANGSEARCH_API_KEY")
    TAVILY_API_KEYS = _env_keys("TAVILY_API_KEY")
    EXA_API_KEYS = _env_keys("EXA_API_KEY")
    TAVILY_API_KEY = TAVILY_API_KEYS[0] if TAVILY_API_KEYS else ""
    EXA_API_KEY = EXA_API_KEYS[0] if EXA_API_KEYS else ""
    WEB_SEARCH_ENABLED = _env("WEB_SEARCH_ENABLED", "true").lower() != "false"
    # "always" = busca en TODAS las respuestas (salvo si el usuario pide que no) · "auto" = la IA decide
    WEB_SEARCH_MODE = "auto" if _env("WEB_SEARCH_MODE", "always").lower() == "auto" else "always"
    # Orden de los buscadores (se usa el primero que dé resultados)
    WEB_SEARCH_ENGINES = [
        e for e in _env_list("WEB_SEARCH_ENGINES", "langsearch,tavily,exa,duckduckgo,wikipedia")
        if e in ("langsearch", "tavily", "exa", "duckduckgo", "wikipedia")
    ] or ["langsearch", "tavily", "exa", "duckduckgo", "wikipedia"]
    # Buscadores con cupo mensual pequeño: solo se usan mientras quedan búsquedas del día
    WEB_SEARCH_PREMIUM_ENGINES = ("tavily", "exa")
    # En modo "always", no buscar en saludos y agradecimientos sueltos ("hola", "gracias", "ok")
    WEB_SEARCH_SKIP_SMALLTALK = _env("WEB_SEARCH_SKIP_SMALLTALK", "true").lower() != "false"
    # Minutos que se reutilizan los resultados de una misma consulta (ahorra cupo)
    WEB_SEARCH_CACHE_MINUTES = max(0, _env_int("WEB_SEARCH_CACHE_MINUTES", 30))
    # Búsquedas "completas" al día para user/max/admin (el owner no tiene límite).
    # Al agotarlas se sigue buscando, pero solo con los buscadores gratis sin cupo.
    WEB_SEARCH_DAILY_LIMIT = max(1, _env_int("WEB_SEARCH_DAILY_LIMIT", 30))
    # Consultas máximas por mensaje (cada una gasta 1 crédito de Tavily)
    WEB_SEARCH_MAX_QUERIES = max(1, min(3, _env_int("WEB_SEARCH_MAX_QUERIES", 2)))
    # Resultados por consulta y caracteres de resultados que se añaden al contexto
    WEB_SEARCH_RESULTS = max(2, min(8, _env_int("WEB_SEARCH_RESULTS", 5)))
    WEB_SEARCH_CONTEXT_CHARS = max(1500, _env_int("WEB_SEARCH_CONTEXT_CHARS", 6000))

    MAX_TOKENS = _env_int("GROQ_MAX_TOKENS", 4096)
    TEMPERATURE = float(_env("GROQ_TEMPERATURE", "0.7") or 0.7)

    # --- Supabase ---
    SUPABASE_URL = _env("SUPABASE_URL").rstrip("/")
    SUPABASE_SERVICE_KEY = _env("SUPABASE_SERVICE_KEY")
    SUPABASE_ANON_KEY = _env("SUPABASE_ANON_KEY")
    # Opcional: si lo defines (proyectos con JWT secret HS256) los tokens se
    # verifican localmente sin llamar a Supabase. Si no, se verifican vía API.
    SUPABASE_JWT_SECRET = _env("SUPABASE_JWT_SECRET")

    BUCKET_UPLOADS = _env("SUPABASE_BUCKET_UPLOADS", "uploads")
    BUCKET_AVATARS = _env("SUPABASE_BUCKET_AVATARS", "avatars")

    # --- Registro ---
    # "direct": el backend crea la cuenta ya confirmada (sin correo, sin el límite de emails
    # de Supabase). "email": registro clásico de Supabase con correo de confirmación.
    REGISTER_MODE = "email" if _env("REGISTER_MODE", "direct").lower() == "email" else "direct"
    # Cuentas nuevas por hora desde una misma IP (un instituto comparte IP: no lo bajes mucho)
    REGISTER_IP_HOURLY_LIMIT = max(1, _env_int("REGISTER_IP_HOURLY_LIMIT", 30))
    # Cuentas nuevas por hora en total (freno ante bots)
    REGISTER_GLOBAL_HOURLY_LIMIT = max(1, _env_int("REGISTER_GLOBAL_HOURLY_LIMIT", 300))

    # --- Sugerencias y bugs ---
    FEEDBACK_DAILY_LIMIT = max(1, _env_int("FEEDBACK_DAILY_LIMIT", 5))

    # --- Roles / negocio ---
    OWNER_EMAIL = _env("OWNER_EMAIL").lower()
    ULTRA_DAILY_LIMIT = _env_int("ULTRA_DAILY_LIMIT", 30)
    CONTACT_EMAIL = _env("CONTACT_EMAIL", "equipo@pedusia.com")

    # --- PedusCode (agente de código con varios agentes en paralelo) ---
    # Ejecuciones al día para MAX/admin (el owner no tiene límite)
    PEDUSCODE_DAILY_LIMIT = _env_int("PEDUSCODE_DAILY_LIMIT", 3)
    # Modelo(s) del organizador: el primero disponible
    PEDUSCODE_PLANNER_MODELS = _env_chain(
        "PEDUSCODE_PLANNER_MODELS", "openai/gpt-oss-120b,mistral:mistral-medium-latest,openai/gpt-oss-20b"
    )
    # Modelos de los agentes. Se reparten entre todos para sumar sus límites por minuto.
    PEDUSCODE_WORKER_MODELS = _env_chain(
        "PEDUSCODE_WORKER_MODELS",
        "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b,mistral:mistral-medium-latest",
    )
    # Modelos rápidos (esfuerzo Bajo) y potentes (esfuerzos Ultra y UltraMAX, NVIDIA NIM / Mistral).
    # Los potentes se saltan si no hay NVIDIA_API_KEY ni MISTRAL_API_KEY (entonces se usan los normales).
    PEDUSCODE_FAST_MODELS = _env_chain(
        "PEDUSCODE_FAST_MODELS",
        "openai/gpt-oss-20b,qwen/qwen3.8-27b,openai/gpt-oss-120b,mistral:mistral-small-latest",
    )
    PEDUSCODE_STRONG_MODELS = _env_chain(
        "PEDUSCODE_STRONG_MODELS",
        "nvidia:moonshotai/kimi-k3.1-pro,nvidia:mistralai/mistral-large-4-1t-a52b,nvidia:z-ai/glm-5.3-flash,"
        "nvidia:minimaxai/minimax-m3.1-flash,mistral:mistral-large-4,mistral:mistral-medium-latest",
    )
    PEDUSCODE_STRONG_PLANNER_MODELS = _env_chain(
        "PEDUSCODE_STRONG_PLANNER_MODELS",
        "nvidia:moonshotai/kimi-k3.1-pro,nvidia:mistralai/mistral-large-4-1t-a52b,mistral:mistral-large-4",
    )
    # Búsqueda web en PedusCode (documentación actual de librerías y APIs)
    PEDUSCODE_WEB_SEARCH = _env("PEDUSCODE_WEB_SEARCH", "true").lower() != "false"
    # Máximo de agentes trabajadores (organizador + 9 = 10 llamadas)
    PEDUSCODE_MAX_AGENTS = max(1, min(9, _env_int("PEDUSCODE_MAX_AGENTS", 9)))
    # Tokens por minuto que permite Groq a CADA modelo en tu cuenta
    # (plan gratuito: 8000). Si pagas el plan Developer, súbelo y irá más rápido.
    GROQ_TPM_LIMIT = max(2000, _env_int("GROQ_TPM_LIMIT", 8000))
    # Tokens máximos que puede escribir cada agente
    PEDUSCODE_WORKER_MAX_TOKENS = max(800, _env_int("PEDUSCODE_WORKER_MAX_TOKENS", 4000))

    # --- Límites ---
    MAX_UPLOAD_BYTES = _env_int("MAX_UPLOAD_MB", 10) * 1024 * 1024
    # Archivos (imágenes, PDF, texto) que se pueden adjuntar en un mismo mensaje
    MAX_ATTACHMENTS = max(1, min(10, _env_int("MAX_ATTACHMENTS", 5)))
    MAX_AVATAR_BYTES = 5 * 1024 * 1024
    MAX_MESSAGE_CHARS = _env_int("MAX_MESSAGE_CHARS", 16000)
    HISTORY_LIMIT = _env_int("HISTORY_LIMIT", 20)
    MAX_FILE_CONTEXT_CHARS = _env_int("MAX_FILE_CONTEXT_CHARS", 12000)

    # --- Seguridad ---
    ALLOWED_ORIGINS = _env_list("ALLOWED_ORIGINS", "")
    ENABLE_CSP = _env("ENABLE_CSP", "true").lower() == "true"

    # --- Rutas ---
    BASE_DIR = Path(__file__).resolve().parent
    FRONTEND_DIR = Path(_env("FRONTEND_DIR", str(BASE_DIR.parent / "frontend"))).resolve()

    def missing_required(self) -> list[str]:
        """Devuelve la lista de variables obligatorias que faltan."""
        required = {
            "GROQ_API_KEY": self.GROQ_API_KEY,
            "SUPABASE_URL": self.SUPABASE_URL,
            "SUPABASE_SERVICE_KEY": self.SUPABASE_SERVICE_KEY,
            "SUPABASE_ANON_KEY": self.SUPABASE_ANON_KEY,
        }
        return [name for name, value in required.items() if not value]


settings = Settings()
