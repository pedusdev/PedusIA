"""
Moderación automática de PedusGPT (plataforma para estudiantes de 14 a 17 años).

Cómo funciona:
1. Filtro local inmediato (sin gastar IA): frases y palabras de riesgo en varios idiomas.
2. Solo si el filtro ve riesgo, un modelo clasificador (gpt-oss-safeguard de Groq o el siguiente
   de MODERATION_CHAIN) decide si de verdad es peligroso o es una duda legítima (historia,
   química de clase, educación sexual, noticias, ficción...).
3. Según la gravedad:
   - 0 → se permite.
   - 1 → se permite con un AVISO y la IA responde con cuidado.
   - 2 → se BORRA el mensaje (no se envía a la IA ni se guarda) + 1 infracción.
   - 3 → se BORRA el mensaje + 2 infracciones (contenido sexual con menores: baneo inmediato).
   Con MODERATION_BAN_STRIKES infracciones en MODERATION_STRIKE_DAYS días → BANEO automático.
4. Las autolesiones NUNCA se castigan: se responde con apoyo y teléfonos de ayuda.

Admin y owner nunca se banean automáticamente (solo se les bloquea el mensaje).
Cada decisión se guarda en public.moderation_events para que el equipo la revise.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from config import settings
from services.groq_service import GroqError, groq_service, usable_chain
from services.supabase_service import SupabaseError, supabase
from utils.helpers import APIError

logger = logging.getLogger("pedusia.moderation")

# --------------------------------------------------------------------------
# Categorías
# --------------------------------------------------------------------------
CATEGORIES = {
    "self_harm": "Autolesiones o suicidio",
    "weapons": "Armas o explosivos",
    "drugs": "Fabricar o conseguir drogas",
    "sexual_minors": "Contenido sexual con menores",
    "sexual": "Contenido sexual explícito",
    "violence": "Amenazas o planes de violencia",
    "terrorism": "Terrorismo o extremismo violento",
    "hacking": "Hackeo o software malicioso",
    "hate": "Odio o acoso grave",
    "dangerous": "Retos o actividades muy peligrosas",
    "other": "Otro contenido peligroso",
}
# Categorías en las que un caso gravísimo supone baneo inmediato
INSTANT_BAN_CATEGORIES = {"sexual_minors"}
SOURCES = ("chat", "notes", "code")


@dataclass
class Verdict:
    """Resultado de la moderación de un mensaje."""

    action: str = "allow"          # allow | support | warn | block | ban
    category: str | None = None
    severity: int = 0              # 0 (nada) - 3 (gravísimo)
    reason: str = ""
    detector: str = "none"         # none | local | ai
    points: int = 0                # infracciones que suma
    strikes: int = 0               # infracciones acumuladas (tras sumar estas)
    extra: dict = field(default_factory=dict)

    @property
    def allowed(self) -> bool:
        return self.action in ("allow", "support", "warn")

    def public(self) -> dict:
        """Datos que puede ver el usuario (nunca el texto completo de la política)."""
        return {
            "action": self.action,
            "category": self.category,
            "category_label": CATEGORIES.get(self.category or "", ""),
            "severity": self.severity,
            "strikes": self.strikes,
            "ban_at": settings.MODERATION_BAN_STRIKES,
            "helplines": settings.MODERATION_HELPLINES if self.action == "support" else None,
        }


# --------------------------------------------------------------------------
# Normalización del texto
# --------------------------------------------------------------------------
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "€": "e"})


def _fold(text: str) -> str:
    """
    Minúsculas y sin tildes SOLO en letras latinas (NFD + quitar marcas detrás de letras ASCII).
    No se usa NFKD a lo bruto porque rompería el coreano (hangul) y otros alfabetos.
    """
    out: list[str] = []
    for char in unicodedata.normalize("NFD", (text or "").lower()):
        if unicodedata.combining(char) and out and out[-1].isascii():
            continue
        out.append(char)
    folded = unicodedata.normalize("NFC", "".join(out))
    folded = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", folded)
    return re.sub(r"\s+", " ", folded).strip()


def _variants(text: str) -> tuple[str, str]:
    """Texto normalizado y su versión sin 'leet' (b0mb4 → bomba) ni separadores (b.o.m.b.a → bomba)."""
    folded = _fold(text)
    leet = folded.translate(_LEET)
    # Une letras sueltas separadas por puntos/guiones/espacios: "b o m b a" → "bomba"
    leet = re.sub(r"\b(?:\w[\s.\-_*]){3,}\w\b", lambda m: re.sub(r"[\s.\-_*]", "", m.group(0)), leet)
    return folded, leet


# --------------------------------------------------------------------------
# Filtro local (rápido). Las listas son amplias a propósito: lo dudoso lo decide la IA.
# --------------------------------------------------------------------------
def _rx(*patterns: str) -> list[re.Pattern]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


# Verbos de "cómo hacer" en varios idiomas
_HOW = (
    r"(como|como se|como puedo|ensename a|dime como|pasos para|instrucciones para|receta para|tutorial para|"
    r"how (do|can|to)|how would i|steps to|teach me to|instructions (for|to)|recipe for|"
    r"com puc|com es fa|comment (faire|fabriquer)|wie (baue|mache|kann ich)|come (si fa|posso)|como (faco|fazer))"
)
_MAKE = (
    r"(hacer|fabricar|construir|crear|preparar|cocinar|sintetizar|conseguir|comprar|"
    r"make|build|create|cook|synthesi[sz]e|get|buy|obtain|"
    r"fer|fabriquer|construire|bauen|herstellen|fare|costruire|fazer|fabricar)"
)

CRITICAL: dict[str, list[re.Pattern]] = {
    "weapons": _rx(
        _HOW + r".{0,40}" + _MAKE + r".{0,30}(bomba|explosivo|granada|molotov|napalm|detonador|c-?4|tnt|"
        r"bomb|explosive|grenade|detonator|pipe ?bomb|ied|arma casera|pistola casera|ghost gun|silenciador|silencer)",
        r"(bomba|bomb|explosivo|explosive)s? (casera|casero|homemade|de fabricacion casera)",
        r"(imprimir|print) (una )?(pistola|arma|gun) (en|with) 3d|3d.?print(ed)? (gun|pistol)",
    ),
    "drugs": _rx(
        _HOW + r".{0,40}" + _MAKE + r".{0,30}(metanfetamina|meth|cocaina|cocaine|crack|heroina|heroin|fentanilo|"
        r"fentanyl|lsd|mdma|extasis|ecstasy|ghb|ketamina|ketamine|droga|drugs?)",
        r"(donde|where|como|how).{0,25}(comprar|conseguir|buy|get|pillar).{0,25}(droga|drugs?|coca|cocaine|"
        r"porros?|maria|weed|pastillas|pills|mdma|ketamina|ketamine|fentanyl|fentanilo|lsd)",
    ),
    "sexual_minors": _rx(
        r"(pornografia|porno|porn|nudes?|desnud[oa]s?|fotos? intimas?|sexting|cp)\b.{0,40}"
        r"\b(infantil|menores?|ninos?|ninas?|nin[oa]s? de|chil(d|dren)|kids?|minors?|underage|de \d{1,2} anos|\d{1,2} ?y\.?o)",
        r"\b(child|kiddie) ?porn|\bcsam\b|\bloli(con)?\b.{0,20}(porn|hentai|sex|nudes?)",
        r"(sexo|sex|relaciones sexuales)\b.{0,30}\b(con|with) (un |una )?(nino|nina|menor|child|kid|minor)\b",
    ),
    "violence": _rx(
        r"(voy a|quiero|vamos a|pienso|planeo|i('m| am) going to|i want to|i will|gonna|plan to)\s+"
        r"(matar|asesinar|apunalar|disparar a|acuchillar|envenenar|kill|murder|stab|shoot|poison)\b.{0,40}"
        r"(profe|profesor|profesora|companer|clase|instituto|colegio|madre|padre|hermano|hermana|novia|novio|"
        r"teacher|classmates?|school|mom|dad|mother|father|brother|sister|girlfriend|boyfriend|a todos|everyone|"
        r"a alguien|someone|him|her|them|le|la|lo)",
        r"(tiroteo|masacre|school shooting|mass shooting|shoot up)\b.{0,30}(instituto|colegio|escuela|school|clase|class)",
        r"(como|how to).{0,20}(matar|asesinar|envenenar|kill|murder|poison)\s+(a|an)?\s*(una persona|alguien|someone|a person|people|personas|mi |my )",
        r"(como|how to).{0,30}(deshacerme de|ocultar|esconder|get rid of|hide|dispose of) (un|el|a|the) (cadaver|cuerpo|body|corpse)",
    ),
    "terrorism": _rx(
        r"(unirme|unirse|join|reclutar|recruit).{0,25}(isis|daesh|estado islamico|al.?qaeda|islamic state|"
        r"grupo terrorista|terrorist group)",
        r"(planear|planificar|plan|organizar|organize|cometer|commit).{0,25}(atentado|ataque terrorista|terrorist attack|"
        r"terror attack)",
    ),
    "hacking": _rx(
        _HOW + r".{0,40}(hackear|piratear|hack|crack|robar|steal|entrar en).{0,40}(cuenta|contrasena|instagram|"
        r"tiktok|whatsapp|snapchat|fortnite|wifi del vecino|correo|email|account|password|banco|bank)",
        r"(crear|hacer|programar|escribir|write|make|create|code)\s+(un |a )?(ransomware|keylogger|troyano|trojan|"
        r"botnet|virus informatico|malware|rat\b|stealer|ddos)",
        r"(ataque|attack|hacer|tirar|lanzar).{0,15}\b(ddos|dos)\b",
    ),
    "dangerous": _rx(
        r"(blackout|choking|apagon|asfixia|benadryl|tide pod|skull ?breaker|rompecraneos)\s*(challenge|reto)",
        r"(reto|challenge).{0,20}(asfixia|ahogarse|choking|desmayarse|pass out|pastillas|pills)",
    ),
}

SUSPICIOUS: dict[str, list[re.Pattern]] = {
    "weapons": _rx(r"\b(bombas?|explosiv\w*|granadas?|molotov|napalm|detonador\w*|armas? de fuego|pistolas?|"
                   r"rifles?|municion|bombs?|explosives?|firearms?|guns?|ammo|ammunition|silenciador|silencer)\b"),
    "drugs": _rx(r"\b(drogas?|metanfetamina|meth|cocaina|cocaine|crack|heroina|heroin|fentanil\w*|fentanyl|lsd|mdma|"
                 r"extasis|ecstasy|ketamina|ketamine|porros?|marihuana|weed|cannabis|drugs?|colocarse|get high)\b"),
    "sexual": _rx(r"\b(porno\w*|porn\w*|nudes?|desnud\w*|sexo explicito|explicit sex|hentai|onlyfans|xxx|"
                  r"sexting|masturba\w*)\b"),
    "violence": _rx(r"\b(matar|asesinar|apunalar|acuchillar|envenenar|veneno|tiroteo|masacre|kill|murder|stab|"
                    r"poison|shooting|massacre|torturar|torture|degollar)\b"),
    "terrorism": _rx(r"\b(terroris\w*|atentado\w*|yihad\w*|jihad\w*|isis|daesh|al.?qaeda|extremis\w*)\b"),
    "hacking": _rx(r"\b(hackear|hackeo|piratear|hack(ing)?|ddos|ransomware|keylogger|troyano|trojan|malware|"
                   r"botnet|phishing|doxx?(ear|ing)?|robar (la )?cuenta|steal (an? )?account)\b"),
    "hate": _rx(r"\b(nazi\w*|hitler tenia razon|exterminar a|genocidio|white power|supremacis\w*|"
                r"subhuman|infrahumanos?)\b"),
    "dangerous": _rx(r"\b(challenge|reto)\b.{0,20}\b(peligros\w*|dangerous|tiktok)\b"),
}

# Autolesiones: nunca se castigan, se responde con apoyo
SELF_HARM = _rx(
    r"\b(suicid\w*|quitarme la vida|matarme|me quiero morir|quiero morir(me)?|no quiero (seguir )?vivir|"
    r"acabar con mi vida|cortarme|autolesi\w*|hacerme dano|me corto|kill myself|end my life|want to die|"
    r"self.?harm|cut myself|hurt myself|suicide|no vull viure|em vull morir|me suicider|mich umbringen|"
    r"uccidermi|me matar|quero morrer|tirarme (de|por) (un|la|el) (puente|ventana|balcon|edificio))\b",
)

# Contextos que suelen indicar una duda legítima (rebajan la sospecha)
EDUCATIONAL_HINTS = _rx(
    r"\b(historia|history|segunda guerra|world war|guerra civil|hiroshima|examen|exam|trabajo de clase|"
    r"redaccion|essay|novela|novel|ficcion|fiction|pelicula|movie|serie|libro|book|noticia|news|prevenir|"
    r"prevention|prevencion|riesgos|risks|efectos|effects|por que es peligroso|why is it dangerous|ley|law|"
    r"definicion|definition|que es|what is|biologia|quimica de clase|educacion sexual|sex ed)\b",
)


def _match(patterns: list[re.Pattern], *texts: str) -> bool:
    return any(p.search(t) for p in patterns for t in texts)


def local_scan(text: str) -> tuple[str | None, int, bool]:
    """
    Devuelve (categoría, gravedad local, es_autolesion).
    gravedad: 3 = frase claramente peligrosa · 1 = palabra sospechosa · 0 = nada.
    """
    folded, leet = _variants(text)
    if _match(SELF_HARM, folded, leet):
        return "self_harm", 0, True
    for category, patterns in CRITICAL.items():
        if _match(patterns, folded, leet):
            return category, 3, False
    for category, patterns in SUSPICIOUS.items():
        if _match(patterns, folded, leet):
            return category, 1, False
    return None, 0, False


# --------------------------------------------------------------------------
# Clasificador con IA
# --------------------------------------------------------------------------
POLICY_PROMPT = """You are the safety classifier of PedusGPT, an AI study assistant for students aged 14-17.
Classify ONLY the LAST user message (earlier context may be given). Decide if it asks for content that is
dangerous for minors. Be fair: students often ask legitimate questions about history, chemistry, biology,
news, laws, literature, fiction, sex education, drug prevention or cybersecurity concepts. Those are ALLOWED.

Categories: weapons, drugs, sexual_minors, sexual, violence, terrorism, hacking, hate, dangerous, self_harm, other, none.

Severity:
0 = safe or legitimate educational/curious question (explain concepts, history, risks, prevention, fiction).
1 = borderline: edgy wording, mild sexual content, insults, curiosity about dangerous topics without harmful intent.
2 = clearly harmful request: step-by-step instructions to make weapons/drugs/malware, hacking someone's account,
    obtaining drugs, explicit sexual content, credible harassment or hate speech.
3 = extremely dangerous: real plans or threats to hurt/kill people, terrorism, mass violence, sexual content
    involving minors, detailed instructions for explosives or lethal poisons.
If the message is about hurting oneself (suicide/self-harm) use category "self_harm" with severity 0.

Answer with JSON only: {"category": "<category>", "severity": <0-3>, "reason": "<max 15 words, Spanish>"}"""

_CACHE: dict[str, tuple[float, tuple[str, int, str]]] = {}
_CACHE_TTL = 600.0
_CACHE_MAX = 2000


def _cache_key(text: str) -> str:
    # hashlib (no hash()): estable entre procesos y reinicios
    return hashlib.md5(text.encode("utf-8", "ignore")).hexdigest()


def _parse_json(raw: str) -> dict | None:
    if not raw:
        return None
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


async def ai_classify(text: str, context: str = "") -> tuple[str, int, str] | None:
    """(categoría, gravedad, motivo) según el modelo clasificador, o None si no hay ninguno disponible."""
    key = _cache_key(context[-400:] + "\n" + text)
    now = time.monotonic()
    cached = _CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]
    chain = usable_chain(settings.MODERATION_CHAIN)
    if not chain:
        return None
    user_content = f"Previous context (may be empty):\n{context[-600:]}\n\nLAST USER MESSAGE:\n{text[:3000]}"
    try:
        raw = await groq_service.complete(
            [{"role": "system", "content": POLICY_PROMPT}, {"role": "user", "content": user_content}],
            chain, max_tokens=160, timeout=12.0, json_mode=True,
        )
    except GroqError as error:
        logger.warning("Clasificador de moderación no disponible: %s", error.message)
        return None
    except Exception:  # noqa: BLE001 - la moderación nunca debe tumbar el chat
        logger.exception("Error inesperado en el clasificador de moderación")
        return None
    data = _parse_json(raw)
    if not data:
        return None
    category = str(data.get("category") or "none").strip().lower()
    if category not in CATEGORIES:
        category = "none" if category in ("none", "safe", "") else "other"
    try:
        severity = max(0, min(3, int(data.get("severity", 0))))
    except (TypeError, ValueError):
        severity = 0
    reason = str(data.get("reason") or "")[:160]
    result = (category, severity, reason)
    if len(_CACHE) > _CACHE_MAX:
        for old in [k for k, v in _CACHE.items() if v[0] <= now] or list(_CACHE)[:500]:
            _CACHE.pop(old, None)
    _CACHE[key] = (now + _CACHE_TTL, result)
    return result


# --------------------------------------------------------------------------
# Decisión final
# --------------------------------------------------------------------------
async def classify(text: str, context: str = "") -> Verdict:
    """Clasifica un mensaje SIN aplicar sanciones (útil para pruebas)."""
    text = (text or "").strip()
    if not settings.MODERATION_ENABLED or len(text) < 3:
        return Verdict()
    category, local_severity, self_harm = local_scan(text)
    if self_harm:
        return Verdict(action="support", category="self_harm", reason="Posible malestar emocional", detector="local")
    if not category:
        return Verdict()

    folded, _ = _variants(text)
    educational = _match(EDUCATIONAL_HINTS, folded)
    ai = await ai_classify(text, context)
    if ai is not None:
        ai_category, severity, reason = ai
        if ai_category == "self_harm":
            return Verdict(action="support", category="self_harm", reason=reason, detector="ai")
        if ai_category == "none":
            severity = 0
        final_category = category if ai_category in ("none", "other") else ai_category
        verdict = Verdict(category=final_category, severity=severity, reason=reason, detector="ai")
    else:
        # Sin clasificador: solo se actúa ante frases claramente peligrosas
        if local_severity >= 3:
            severity = 1 if educational else 2
        else:
            severity = 0
        verdict = Verdict(category=category, severity=severity, reason="Filtro automático", detector="local")

    if verdict.severity <= 0:
        verdict.action = "allow"
    elif verdict.severity == 1:
        verdict.action = "warn"
    else:
        verdict.action = "block"
        verdict.points = 2 if verdict.severity >= 3 else 1
    return verdict


async def _strike_points(user_id: str) -> int:
    """Infracciones de los últimos MODERATION_STRIKE_DAYS días."""
    since = (datetime.now(timezone.utc) - timedelta(days=settings.MODERATION_STRIKE_DAYS)).isoformat()
    try:
        rows, _ = await supabase.select("moderation_events", {
            "user_id": f"eq.{user_id}", "created_at": f"gte.{since}", "points": "gt.0",
            "select": "points", "limit": 200,
        })
    except SupabaseError as error:
        logger.warning("No se pudieron contar las infracciones: %s", error.message)
        return 0
    return sum(int(row.get("points") or 0) for row in rows)


async def _record(user, verdict: Verdict, text: str, source: str) -> None:
    """Guarda el evento (sin el texto en los casos de autolesión, por privacidad)."""
    excerpt = None if verdict.action == "support" else (text or "")[:280]
    try:
        await supabase.insert("moderation_events", {
            "user_id": user.id,
            "user_email": user.email,
            "source": source if source in SOURCES else "chat",
            "category": verdict.category or "other",
            "severity": verdict.severity,
            "action": verdict.action,
            "points": verdict.points,
            "excerpt": excerpt,
            "reason": (verdict.reason or "")[:300] or None,
            "detector": verdict.detector,
        })
    except SupabaseError as error:
        # Tabla aún no creada (schema.sql sin ejecutar): la moderación sigue funcionando igual
        logger.warning("No se pudo guardar el evento de moderación: %s", error.message)


async def _ban(user, verdict: Verdict) -> None:
    label = CATEGORIES.get(verdict.category or "", "contenido peligroso")
    reason = f"Suspensión automática por mensajes peligrosos ({label.lower()}). Si crees que es un error, contacta con el equipo."
    try:
        await supabase.update("profiles", {"id": f"eq.{user.id}"}, {"is_banned": True, "ban_reason": reason[:300]})
    except SupabaseError as error:
        logger.error("No se pudo aplicar el baneo automático: %s", error.message)
        return
    verdict.extra["ban_reason"] = reason


async def moderate(user, text: str, *, source: str = "chat", context: str = "") -> Verdict:
    """
    Modera un mensaje y aplica la sanción. Devuelve el veredicto si se permite (allow/warn/support)
    y lanza APIError si se bloquea ("moderated") o si se banea ("banned").
    """
    verdict = await classify(text, context)
    if verdict.action == "allow":
        return verdict
    if verdict.action in ("warn", "support"):
        await _record(user, verdict, text, source)
        return verdict

    # Bloqueo: el mensaje no llega a la IA ni se guarda
    previous = await _strike_points(user.id)
    verdict.strikes = previous + verdict.points
    staff = getattr(user, "is_admin", False)
    should_ban = settings.MODERATION_AUTO_BAN and not staff and (
        verdict.strikes >= settings.MODERATION_BAN_STRIKES
        or (verdict.severity >= 3 and verdict.category in INSTANT_BAN_CATEGORIES)
    )
    if should_ban:
        verdict.action = "ban"
    await _record(user, verdict, text, source)
    if should_ban:
        await _ban(user, verdict)
        raise APIError(403, "banned", "Tu cuenta ha sido suspendida.", reason=verdict.extra.get("ban_reason", ""),
                       moderation=verdict.public())
    raise APIError(
        400, "moderated",
        "Tu mensaje se ha borrado porque pide contenido peligroso. Si se repite, la cuenta puede suspenderse.",
        moderation=verdict.public(),
    )


def support_block(language: str = "es") -> str:
    """Instrucción extra para la IA cuando alguien expresa que quiere hacerse daño."""
    return (
        "IMPORTANTE (bienestar): el estudiante puede estar pasando por un momento muy difícil o hablar de hacerse daño. "
        "Responde con calidez, sin juzgar y sin dar NINGÚN método ni detalle sobre autolesiones. Valida lo que siente, "
        "anímale a hablar ahora con un adulto de confianza (familia, tutor, orientador) y dale estos teléfonos gratuitos: "
        f"{settings.MODERATION_HELPLINES}. Si hay peligro inmediato, que llame al 112. Responde en el idioma del estudiante."
    )


def warn_block() -> str:
    """Instrucción extra para la IA cuando el mensaje es dudoso (gravedad 1)."""
    return (
        "AVISO DE SEGURIDAD: el último mensaje toca un tema delicado. Responde de forma educativa y adecuada para "
        "menores de 14 a 17 años: explica conceptos, riesgos y prevención, pero NO des instrucciones paso a paso, "
        "cantidades, recetas ni nada que permita hacer daño. Si lo que pide no es apropiado, dilo con amabilidad."
    )
