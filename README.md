# 🐾 PedusGPT — Tu asistente de IA

Plataforma de chat con IA para estudiantes de 14 a 17 años. Interfaz estilo macOS, respuestas en streaming, 3 modelos, roles con Plan MAX, **PedusCode** (agente de programación con 10 IAs), búsqueda web con fuentes en todas las respuestas, buzón de sugerencias y bugs, panel de administración, 12 idiomas, voz, archivos y exportación. **Todo el stack es gratuito.**

| Capa | Tecnología | Coste |
|---|---|---|
| Backend | FastAPI (Python 3.12) | Gratis |
| Frontend | HTML + CSS + JavaScript sin frameworks (lo sirve FastAPI) | Gratis |
| Auth + Base de datos + Archivos | Supabase (email/contraseña + Google, Postgres, Storage) | Plan gratuito |
| IA | Groq + NVIDIA NIM + Mistral (con varias claves por proveedor) | Niveles gratuitos |
| Búsqueda web | LangSearch + DuckDuckGo + Wikipedia (+ Tavily / Exa opcionales) | Gratis |
| Hosting | Render Web Service | Plan gratuito |
| Mantener despierto | UptimeRobot (ping cada 5 min) | Gratis |

---

## 📁 Estructura

```
pedusia/
├── backend/
│   ├── main.py                 # App FastAPI, seguridad, errores, archivos estáticos
│   ├── config.py               # Variables de entorno centralizadas
│   ├── requirements.txt
│   ├── .env.example            # Plantilla de variables (copiar a .env)
│   ├── routes/                 # auth (+ registro), users (perfil + admin), conversations, chat, files, code, skills, feedback
│   ├── services/               # groq_service (Groq/NVIDIA/Mistral + rotación de claves), search_service, supabase_service, peduscode_service…
│   ├── middleware/             # auth_middleware (JWT, roles, ban), rate_limiter
│   └── utils/                  # system_prompts, helpers
├── frontend/
│   ├── index.html
│   ├── css/                    # styles, themes, animations
│   ├── js/                     # app, auth, chat, sidebar, settings, themes, markdown,
│   │                           # files, export, voice, i18n, admin, icons, theme-boot, peduscode,
│   │                           # reasoning, skills, websearch, feedback
│   └── assets/logo.png
├── supabase/schema.sql         # Tablas, RLS, triggers, funciones y buckets
├── render.yaml                 # Blueprint de despliegue en Render
└── README.md
```

---

## 🤖 Modelos

PedusGPT usa tres proveedores gratuitos en **modo mixto**: **Groq** (muy rápido), **NVIDIA NIM** (modelos gigantes como Kimi K3.1 Pro y Mistral Large 4, opcional) y **Mistral** (opcional). Cada modelo de la app tiene una **cadena de respaldo**: si el primero falla (no existe, está saturado o el proveedor no responde) se pasa automáticamente al siguiente.

| En la app | Cadena (de primero a último) | Quién puede usarlo |
|---|---|---|
| ⚡ PedusGPT 2 | `openai/gpt-oss-20b` → `qwen/qwen3.8-27b` → `mistral:mistral-small-latest` | Todos, sin límite |
| 🚀 PedusGPT 2 PRO | `openai/gpt-oss-120b` → `mistral:mistral-medium-latest` → `qwen/qwen3.8-27b` | Todos, sin límite |
| 👑 PedusGPT 2 PRO ULTRA | `nvidia:moonshotai/kimi-k3.1-pro` → `nvidia:mistralai/mistral-large-4-1t-a52b` → `mistral:mistral-large-4` → `mistral:mistral-medium-latest` → `openai/gpt-oss-120b` → `qwen/qwen3.8-27b` | MAX y Admin (30/día), Owner ilimitado |

| Uso interno | Cadena |
|---|---|
| Títulos | `openai/gpt-oss-20b` → `mistral:ministral-8b-latest` → `qwen/qwen3.8-27b` |
| Selector de skills y de búsqueda web | `openai/gpt-oss-20b` → `mistral:ministral-8b-latest` → `qwen/qwen3.8-27b` |
| Esfuerzo Ultra / UltraMAX (`DEEP`) | `nvidia:moonshotai/kimi-k3.1-pro` → `mistral:mistral-large-4` → `nvidia:mistralai/mistral-large-4-1t-a52b` → `openai/gpt-oss-120b` → `mistral:mistral-medium-latest` → `qwen/qwen3.8-27b` |
| Revisor de UltraMAX (`REVIEW`) | `mistral:mistral-medium-latest` → `qwen/qwen3.8-27b` → `openai/gpt-oss-20b` |
| PedusCode (organizador / agentes) | Groq primero (`gpt-oss-120b`, `gpt-oss-20b`, `qwen3.8-27b`) y `mistral-medium-latest` de respaldo |
| Imágenes adjuntas | `GROQ_VISION_MODEL` (`qwen/qwen3.8-27b`, con visión) |

> - **Formato:** `modelo` o `groq:modelo` = Groq · `mistral:modelo` = Mistral · `nvidia:org/modelo` = NVIDIA NIM. Puedes cambiar las cadenas con las variables `GROQ_MODEL_*` / `PEDUSCODE_*_MODELS` sin tocar código (normalmente no hace falta).
> - **Sin `MISTRAL_API_KEY` / `NVIDIA_API_KEY`** sus modelos se saltan solos y todo funciona solo con Groq. Los modelos de NVIDIA que ya no estén en su catálogo (`GET /v1/models`, consultado cada 30 min) también se saltan.
> - **NVIDIA NIM:** clave gratis `nvapi-` en build.nvidia.com (caduca a los 6 meses), ~40 peticiones/min por modelo, condiciones de *desarrollo y pruebas* y NVIDIA registra las peticiones. Kimi K3.1 Pro razona siempre (`reasoning_effort` low/high/max según el esfuerzo) y su razonamiento se muestra en «Pensando…».
> - **Varias claves por proveedor:** `NOMBRE`, `NOMBRE_2` … `NOMBRE_5` o `NOMBRES=a,b` (Groq, Mistral, NVIDIA, LangSearch, Tavily, Exa). Si una clave está saturada (429) o no es válida (401/402), se pasa a la siguiente **al instante** y la clave descansa (lo que diga `retry-after`, o 30 s; 10 min si no es válida). PedusCode reparte los agentes entre todas las claves.
> - **Modelos retirados:** Groq apagó `llama-3.1-8b-instant` y `llama-3.3-70b-versatile` el 16/08/2026. Si alguna variable antigua los contiene, PedusGPT los sustituye automáticamente; y si una variable conserva **exactamente** el valor por defecto de una versión anterior (el que puso el Blueprint de Render), se usa la nueva cadena mixta.
> - **Modo pensar en Mistral:** `mistral-large-4`, `mistral-medium-latest` y `mistral-small-latest` razonan con `reasoning_effort: "high"` cuando el modo pensar está activado (o con esfuerzo Alto/Ultra/UltraMAX); su razonamiento aparece igual en el bloque «Pensando…».
> - El plan gratuito de Mistral (*Experiment*) permite ~1 petición/segundo y ~20.000 tokens/minuto por modelo, y puede usar las conversaciones para entrenar sus modelos. Valóralo antes de activarlo.

---

## 🚀 Puesta en marcha (paso a paso)

### 1. Supabase

1. Crea un proyecto gratis en [supabase.com](https://supabase.com).
2. Ve a **SQL Editor → New query**, pega el contenido de `supabase/schema.sql` y pulsa **Run**. Puedes ejecutarlo varias veces sin romper nada (es idempotente). Crea:
   - Tablas `profiles`, `conversations`, `messages`, `uploaded_files`
   - Row Level Security en todas las tablas
   - Trigger que crea el perfil al registrarse y protege las columnas sensibles (`role`, `is_banned`, contador de ULTRA) para que un usuario no pueda auto-ascenderse
   - Funciones atómicas para el contador diario de PRO ULTRA
   - Buckets de Storage `avatars` (5 MB) y `uploads` (10 MB)
3. En **Project Settings → API Keys** copia la **Publishable key** (`sb_publishable_...`) y la **Secret key** (`sb_secret_...`, ¡secreta!). Si tu proyecto es antiguo también valen las claves *legacy* `anon` y `service_role`.
4. `SUPABASE_JWT_SECRET` es opcional y solo sirve para proyectos con el *Legacy JWT secret*. En proyectos nuevos déjalo vacío.
5. En **Authentication → URL Configuration** pon como **Site URL** tu dominio de Render (p. ej. `https://pedusia.onrender.com`) y añádelo a **Redirect URLs**. Para desarrollo añade también `http://localhost:8000`.

### 2. Login con Google (opcional)

1. En [Google Cloud Console](https://console.cloud.google.com/) crea un proyecto y configura **Google Auth Platform** (pantalla de consentimiento, audiencia *External*, permisos `email`, `profile`, `openid`).
2. **Clients → Create client** (tipo *Web application*). Orígenes: `http://localhost:8000` y tu URL de Render. **Redirect URI:** `https://TU-PROYECTO.supabase.co/auth/v1/callback`
3. Copia el *Client ID* y el *Client Secret* en Supabase → **Authentication → Sign In / Providers → Google** y actívalo. Después, **Audience → Publish app**.
4. El botón «Continuar con Google» **solo aparece cuando Google está activado** en Supabase (se comprueba cada 5 min con `/auth/v1/settings`). Guía detallada, pantalla por pantalla, en el `TUTORIAL.md` (apartado 6).

### 3. Groq

Crea una API key gratis en [console.groq.com/keys](https://console.groq.com/keys).

### 4. Ejecutar en local

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # y rellena las variables
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Abre <http://localhost:8000>. Regístrate con el email que pusiste en `OWNER_EMAIL` para obtener el rol **owner**.

### 5. Desplegar en Render (gratis)

1. Sube el proyecto a un repositorio de GitHub (el `.gitignore` ya excluye el `.env`).
2. En [render.com](https://render.com) → **New → Blueprint** → elige el repositorio. Render leerá `render.yaml`.
3. Rellena las variables marcadas como secretas: `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`, `SUPABASE_JWT_SECRET`, `OWNER_EMAIL`, `CONTACT_EMAIL`.
4. Espera al despliegue y comprueba `https://TU-APP.onrender.com/health` → `{"status":"ok",...}`.
5. Vuelve a Supabase y actualiza **Site URL / Redirect URLs** con la URL definitiva.

### 6. UptimeRobot (evitar que Render se duerma)

El plan gratuito de Render apaga el servicio tras 15 min sin tráfico. Para evitarlo:

1. Crea una cuenta en [uptimerobot.com](https://uptimerobot.com).
2. **Add New Monitor → HTTP(s)** con URL `https://TU-APP.onrender.com/health` e intervalo **5 minutos** (el del plan gratuito) (el endpoint también acepta `HEAD`).

---

## 🔐 Variables de entorno

| Variable | Obligatoria | Descripción |
|---|---|---|
| `GROQ_API_KEY` | ✅ | Clave de Groq (solo backend) |
| `SUPABASE_URL` | ✅ | URL del proyecto |
| `SUPABASE_ANON_KEY` | ✅ | Publishable key `sb_publishable_...` (o anon). Se envía al navegador |
| `SUPABASE_SERVICE_KEY` | ✅ | Secret key `sb_secret_...` (o service_role). Solo backend |
| `SUPABASE_JWT_SECRET` | — | Solo proyectos con Legacy JWT secret; si no, vacío |
| `OWNER_EMAIL` | ✅ | Email que recibe el rol owner automáticamente |
| `CONTACT_EMAIL` | ✅ | Destino del botón "Solicitar acceso" del Plan MAX |
| `ULTRA_DAILY_LIMIT` | — | Mensajes diarios de PRO ULTRA para MAX/Admin (30) |
| `GROQ_MODEL_BASIC / PRO / ULTRA / TITLE` | — | Cadenas de modelos separadas por comas (`mistral:` para Mistral). Mejor sin definir |
| `GROQ_VISION_MODEL` | — | Modelo con visión para imágenes (vacío = desactivado) |
| `GROQ_STT_MODEL` | — | Whisper para dictado en navegadores sin Web Speech API |
| `GROQ_MAX_TOKENS` | — | Máximo de tokens por respuesta (4096) |
| `ALLOWED_ORIGINS` | — | Solo si sirves el frontend desde otro dominio |
| `ENABLE_CSP` | — | Content-Security-Policy (true) |
| `ENVIRONMENT` | — | `production` o `development` |
| `PEDUSCODE_DAILY_LIMIT` | — | Ejecuciones diarias de PedusCode para MAX/Admin (3) |
| `PEDUSCODE_PLANNER_MODELS` / `PEDUSCODE_WORKER_MODELS` | — | Modelos del organizador y de los agentes |
| `PEDUSCODE_MAX_AGENTS` | — | Agentes además del organizador (9 → 10 llamadas) |
| `PEDUSCODE_WORKER_MAX_TOKENS` | — | Tokens máximos por agente (4000) |
| `GROQ_TPM_LIMIT` | — | Tokens por minuto de tu cuenta por modelo (8000 en el plan gratuito) |
| `GROQ_MODEL_DEEP` / `GROQ_MODEL_REVIEW` / `GROQ_MODEL_ROUTER` | — | Modelos de Ultra/UltraMAX, del revisor de UltraMAX y del selector de skills |
| `ULTRAMAX_DAILY_LIMIT` | — | Respuestas UltraMAX diarias para MAX/Admin (10) |
| `GROQ_MAX_WAIT` | — | Segundos que se espera a un modelo saturado antes de cambiar (40) |
| `SKILLS_MAX_PER_USER` / `SKILLS_MAX_OWNER` | — | Skills máximas por usuario (20 / 100) |
| `SKILL_CONTEXT_CHARS` | — | Caracteres de skills por respuesta (12000) |
| `GITHUB_TOKEN` | — | Opcional: más peticiones al importar skills de GitHub |
| `GROQ_API_KEY_2…_5` / `GROQ_API_KEYS` | — | Claves extra de Groq (rotación automática). Igual para `MISTRAL_`, `NVIDIA_`, `LANGSEARCH_`, `TAVILY_`, `EXA_` |
| `GROQ_API_KEY_2` | — | **Clave de respaldo de Groq.** Si la primera llega al límite (429) se usa la segunda al instante; el aviso de «servidores ocupados» solo aparece si TODAS las claves y modelos están saturados |
| `MAX_ATTACHMENTS` | — | Archivos por mensaje (5, máx. 10) |
| `VISION_ENABLED` / `VISION_MAX_IMAGES` / `VISION_HISTORY_MESSAGES` / `VISION_MAX_SIDE` | — | Visión: activada (true), imágenes que ve la IA por respuesta (5), mensajes hacia atrás en los que busca imágenes (4) y lado máximo al reducirlas (1568 px) |
| `MODEL_CHAIN_VISION` / `MODEL_CHAIN_VISION_DEEP` | — | Cadenas de modelos con visión (normal y para Ultra/UltraMAX/Labs). Mejor sin definir |
| `LABS_ENABLED` / `MODEL_CHAIN_LABS` / `MODEL_CHAIN_LABS_REASON` / `MODEL_CHAIN_LABS_FLASH` | — | Modelos Labs solo para admin/owner (true) y sus cadenas. Mejor sin definir |
| `PEDUSCODE_WEB_SEARCH` | — | PedusCode puede buscar documentación en internet (true) |
| `NVIDIA_API_KEY` | — | Clave de NVIDIA NIM (`nvapi-…`) para PRO ULTRA y Ultra/UltraMAX |
| `NVIDIA_TIMEOUT` / `NVIDIA_TPM_LIMIT` / `NVIDIA_BASE_URL` | — | Espera máxima por modelo (60 s), tokens para calcular la respuesta (60000) y endpoint |
| `MISTRAL_API_KEY` | — | Clave de Mistral (respaldo). Vacía = se salta |
| `MISTRAL_TPM_LIMIT` | — | Tokens por minuto por modelo de Mistral (20000) |
| `MISTRAL_BASE_URL` | — | Endpoint de Mistral (`https://api.mistral.ai/v1`) |
| `LANGSEARCH_API_KEY` | — | Buscador principal gratuito (cupo diario) |
| `TAVILY_API_KEY` / `EXA_API_KEY` | — | Buscadores premium (solo en las búsquedas «completas» del día) |
| `WEB_SEARCH_ENABLED` | — | Activa la búsqueda web (true). Funciona incluso sin claves (DuckDuckGo + Wikipedia) |
| `WEB_SEARCH_MODE` | — | `always` (todas las respuestas, por defecto) o `auto` (solo si hace falta) |
| `WEB_SEARCH_ENGINES` | — | Orden de buscadores (`langsearch,tavily,exa,duckduckgo,wikipedia`) |
| `WEB_SEARCH_DAILY_LIMIT` | — | Búsquedas con Tavily/Exa al día por usuario (30; owner ilimitado); después, solo gratuitos |
| `WEB_SEARCH_CACHE_MINUTES` / `WEB_SEARCH_SKIP_SMALLTALK` | — | Caché de resultados (30 min) y no buscar en saludos (true) |
| `REGISTER_MODE` | — | `direct` (cuenta creada ya confirmada, sin correo; por defecto) o `email` |
| `REGISTER_IP_HOURLY_LIMIT` / `REGISTER_GLOBAL_HOURLY_LIMIT` | — | Registros por hora por IP (30) y en total (300) |
| `FEEDBACK_DAILY_LIMIT` | — | Sugerencias/bugs por usuario y día (5) |
| `WEB_SEARCH_MAX_QUERIES` / `WEB_SEARCH_RESULTS` | — | Consultas por mensaje (2) y resultados por consulta (5) |
| `WEB_SEARCH_CONTEXT_CHARS` | — | Caracteres de resultados que se pasan a la IA (6000) |

---

## 👥 Roles y permisos

| Rol | PRO ULTRA | Esfuerzo Ultra | UltraMAX | Skills | PedusCode | Panel admin | Puede asignar |
|---|---|---|---|---|---|---|---|
| `user` | ❌ (ve el Plan MAX) | ❌ | ❌ | ❌ | ❌ | ❌ | — |
| `max` | 30/día | ✅ | 10/día | 20 | 3/día | ❌ | — |
| `admin` | 30/día | ✅ | 10/día | 20 | 3/día | ✅ | `user`, `max` |
| `owner` | Ilimitado | ✅ | Ilimitado | 100 | Ilimitado | ✅ | `user`, `max`, `admin` |

Todos los usuarios pueden usar el **modo pensar** con los esfuerzos Bajo, Medio y Alto.

- El contador se reinicia cada día a las **00:00 UTC** (de forma perezosa al primer uso del día y con la función `reset_daily_405b_requests()` si quieres programarla con `pg_cron`).
- Un admin no puede modificar a otros admins ni al owner; nadie puede asignar el rol owner (se define por `OWNER_EMAIL`).
- Los usuarios baneados ven una pantalla de suspensión con el motivo y todas sus peticiones devuelven `403`.
- El panel solo muestra **títulos** de conversaciones, nunca su contenido.

---

## 🌐 API (`/api/v1`)

| Método | Ruta | Descripción |
|---|---|---|
| GET/HEAD | `/health` (y `/api/v1/health`) | Estado del servicio |
| GET | `/config` | Configuración pública del frontend |
| POST | `/auth/register` | Registro directo (cuenta ya confirmada). Errores: `email_taken`, `weak_password`, `invalid_email`, `too_many_requests` |
| GET | `/auth/me` | Usuario + perfil |
| POST | `/chat/stream` | Respuesta en streaming (SSE: `start`, `skills_routing`, `skills`, `phase`, `reasoning`, `waiting`, `thinking`, `token`, `done`, `error`). Cuerpo: `think`, `effort` (`low`·`medium`·`high`·`ultra`·`ultramax`), `skill_ids` (máx. 3), `auto_skills`, `web_search` (true/false). Eventos de búsqueda: `search`, `sources`, `search_limit`, `search_failed` |
| POST | `/chat/title` | Título automático (≤ 6 palabras) |
| GET / POST | `/conversations` | Listar / crear |
| PATCH / DELETE | `/conversations/{id}` | Renombrar / eliminar |
| GET | `/conversations/{id}/messages` | Mensajes |
| DELETE | `/conversations/{id}/messages?from_id=` | Borrar desde un mensaje (editar) |
| DELETE | `/messages/{id}` | Borrar mensaje |
| PATCH | `/messages/{id}/feedback` | Me gusta / no me gusta |
| GET / PATCH | `/profile` | Ver / editar perfil |
| POST | `/profile/avatar` | Subir foto |
| POST | `/files/upload` | Subir archivo (10 MB, validación real del tipo) |
| POST | `/voice/transcribe` | Dictado de respaldo con Whisper |
| GET | `/admin/users` | Usuarios (búsqueda, filtros, paginación) |
| PATCH | `/admin/users/{id}/role` · `/ban` · `/reset-limits` | Gestión |
| GET | `/admin/users/{id}/conversations` | Solo títulos |
| GET | `/admin/stats` | Estadísticas |
| POST | `/feedback` | Enviar sugerencia / bug / otro (`kind`, `title`, `message`, datos técnicos opcionales) |
| GET | `/feedback/mine` | Mis envíos con estado y respuesta del equipo |
| GET | `/admin/feedback?status=&kind=&page=` | Bandeja de sugerencias (admin/owner) con contadores por estado |
| PATCH / DELETE | `/admin/feedback/{id}` | Cambiar estado (`new`·`reviewing`·`planned`·`done`·`rejected`) y respuesta / borrar |
| GET / POST | `/skills` | Listar / crear skills (Plan MAX) |
| GET / PATCH / DELETE | `/skills/{id}` | Ver / editar / borrar una skill |
| POST | `/skills/github/preview` · `/skills/github/import` | Buscar e importar `SKILL.md` de un repositorio público |
| GET | `/code/usage` | Uso diario de PedusCode |
| POST | `/code/run` | Ejecuta PedusCode (SSE: `start`, `planner`, `plan`, `agent`, `file`, `done`, `error`, `refused`) |

Errores siempre en JSON plano, por ejemplo:

```json
{ "error": "rate_limit", "message": "Has alcanzado tu límite de 30 mensajes diarios con PedusGPT 2 PRO ULTRA. Se reinicia a las 00:00 UTC.", "remaining": 0, "resets_at": "2026-10-24T00:00:00+00:00" }
```

---

## 🛡️ Seguridad

- Las claves de Groq y `service_role` solo existen en el backend.
- JWT de Supabase verificado en **cada** petición + comprobación de baneo.
- RLS en todas las tablas y trigger que impide cambiar `role`/`is_banned` desde el cliente.
- Markdown sanitizado con DOMPurify; los mensajes del usuario se pintan como texto plano.
- Validación del tipo real de archivo por *magic bytes*, no solo por extensión.
- Rate limiting general por IP y por usuario, `max_tokens` 4096, cabeceras de seguridad y CSP.

## ⌨️ Atajos

| Atajo | Acción |
|---|---|
| `Ctrl/Cmd + Shift + N` | Nueva conversación |
| `Ctrl/Cmd + Shift + S` | Mostrar/ocultar barra lateral |
| `Ctrl/Cmd + /` | Ir al cuadro de mensaje |
| `Esc` | Cerrar modal / cancelar edición |
| `Enter` / `Shift + Enter` | Enviar / nueva línea |
| `/` · `Tab` · `↑ ↓` | PedusCode: comandos, autocompletar e historial |
| `Esc` ×2 o `Ctrl + C` ×2 | PedusCode: cancelar la ejecución en curso |
| `Ctrl + L` | PedusCode: limpiar la terminal |

## 💻 PedusCode (agente de código, Plan MAX)

Sección propia en la barra lateral. El usuario elige una carpeta de su ordenador, describe la tarea y un equipo de hasta **10 llamadas a la IA** trabaja a la vez:

**Interfaz de terminal** (estilo agentes de programación de línea de comandos): ventana oscura con barra macOS, prompt `>` y salida en directo con viñetas `●` y líneas `⎿` para el organizador, cada agente y cada archivo. Las preguntas («¿Guardar 3 archivos en mi-web?») son menús que se manejan con `↑ ↓`, números y `Enter`.

| Comando | Alias | Qué hace |
|---|---|---|
| `/carpeta` | `/cd`, `/open` | Abrir una carpeta del ordenador (también se puede **arrastrar** a la terminal) |
| `/nuevo` | `/new` | Proyecto nuevo desde cero (se descarga en ZIP) |
| `/archivos` | `/ls`, `/tree` | Ver los archivos que leerá la IA |
| `/releer` | `/rescan` | Volver a leer la carpeta |
| `/cerrar` | `/close` | Cerrar la carpeta actual |
| `/guardar` | `/save` | Guardar los cambios marcados |
| `/deshacer` | `/undo` | Deshacer el último guardado |
| `/zip` | `/download` | Descargar los cambios en un ZIP |
| `/uso` | `/usage` | Ejecuciones que quedan hoy |
| `/limpiar` | `/clear` | Limpiar la pantalla (`Ctrl + L`) |
| `/ayuda` | `/help`, `?` | Lista de comandos y atajos |

Cualquier texto que no empiece por `/` es una **tarea** para el equipo de IAs.


1. **Organizador (1 llamada):** lee el árbol del proyecto y los archivos clave, decide cuántos agentes hacen falta (máx. 9), qué archivos crea o edita cada uno y escribe un *contrato* común (nombres de funciones, IDs, rutas) para que todo encaje.
2. **Agentes (hasta 9 llamadas en paralelo):** cada uno recibe un prompt personalizado con su papel, sus archivos y el contrato, y devuelve los archivos completos.
3. **Planificador de tokens:** reparte las llamadas entre varios modelos y respeta los tokens por minuto de cada uno (`GROQ_TPM_LIMIT`); si Groq responde 429, espera lo que indica `retry-after` y muestra *«Esperando turno»* en la interfaz.
4. **Revisión:** el usuario ve las diferencias línea a línea (con números de línea), marca qué guardar y PedusCode escribe **directamente en su carpeta** (File System Access API de Chrome/Edge). Se puede **deshacer**. En otros navegadores o en *Proyecto nuevo* se descarga un ZIP.

**Seguridad de archivos (en el navegador y otra vez en el servidor):**

- Se rechazan carpetas del sistema, discos completos y la carpeta personal entera (`Windows`, `Program Files`, `Users`, `Library`, `/etc`…).
- Nunca se leen ni se escriben secretos (`.env`, `*.pem`, `*.key`, `id_rsa`, `.npmrc`…), ni `node_modules`, `.git`, `.venv`, `.ssh`…
- Rutas siempre relativas: sin `..`, sin rutas absolutas, sin nombres reservados de Windows y sin ejecutables (`.exe`, `.dll`, `.msi`, `.vbs`…).
- Los archivos incompletos o mucho más cortos que el original quedan **desmarcados** por defecto; los scripts (`.sh`, `.bat`, `.ps1`) muestran un aviso.
- Antes de guardar se comprueba si el archivo cambió desde que se leyó y se pide confirmación.
- Límites por ejecución: 600 archivos, 120.000 caracteres por archivo y 600.000 en total.
- Si el organizador falla o rechaza la tarea, **no se gasta** la ejecución del día.

> En el plan gratuito de Groq cada modelo admite unos 8.000 tokens por minuto, así que una ejecución suele tardar **1–3 minutos**. Con el plan Developer sube `GROQ_TPM_LIMIT` y será mucho más rápido.

---

### PedusCode v2: niveles de esfuerzo, búsqueda web y revisor

Debajo del prompt hay un selector de **esfuerzo** (también con `Shift + Tab` o `/esfuerzo alto`) y un botón **🌐 Web** (`/web on|off`). Ambos se recuerdan en el navegador.

| Nivel | Agentes | Modelos | Extra |
|---|---|---|---|
| **Bajo** | 3 | Rápidos (gpt-oss-20b…) | Lo más rápido |
| **Medio** | 6 | Normales | Equilibrado (por defecto) |
| **Alto** | 9 | Normales con más razonamiento | Más detalle |
| **Ultra** | 9 | Potentes (Kimi, Mistral Large, GLM, MiniMax en NVIDIA) | Razonamiento alto |
| **UltraMAX** | 8 | Potentes | **+ revisor final** que comprueba que todo encaja y corrige los archivos |

- Con **🌐 Web**, antes de planificar se busca documentación actual (APIs, versiones) y se comparte con el organizador y los agentes; las fuentes aparecen enlazadas en la terminal.
- Sin claves de NVIDIA/Mistral, Ultra y UltraMAX usan los modelos normales automáticamente.
- Si una ejecución termina sin archivos (o por tiempo), **no se gasta** del cupo diario.

| Comando nuevo | Alias | Qué hace |
|---|---|---|
| `/esfuerzo [nivel]` | `/effort`, `/e` | Cambiar el nivel (sin nivel abre un menú) |
| `/web [on/off]` | `/internet` | Activar o desactivar la búsqueda de documentación |

---

## 🖼️ Varias imágenes por mensaje

- Se pueden adjuntar hasta **5 archivos** por mensaje (imágenes, PDF o texto): botón 📎, arrastrar, o pegar con `Ctrl + V`.
- El servidor **descarga, gira (EXIF) y reduce** cada imagen y la envía en base64, así la IA la ve siempre (antes, a veces el proveedor no podía abrir la URL).
- Se prueban varios modelos con visión (Qwen en Groq → Nemotron VL → Kimi en NVIDIA → Mistral). Si ninguno responde, la IA lo dice claramente en vez de inventar.
- La IA sigue viendo las imágenes de los últimos mensajes, así que puedes preguntar por una foto enviada antes.
- En el chat, las imágenes se muestran en cuadrícula y se abren en un visor a pantalla completa (flechas ← →).
- Requiere **Pillow** (ya está en `requirements.txt`) y la columna `files` de `messages`: **vuelve a ejecutar `supabase/schema.sql`**. Sin ella, se guarda solo el primer adjunto.

---

## 🧪 Modelos Labs (solo admin y owner)

Categoría de prueba en el selector de modelos, visible solo para administradores. Usan **únicamente NVIDIA NIM** (nunca Groq, Mistral ni los respaldos): si un modelo de NVIDIA falla, se prueba otro de NVIDIA. También las imágenes y el revisor de UltraMAX usan solo NVIDIA.

| Modelo | Primer modelo de la cadena | Ideal para |
|---|---|---|
| 🧪 **PedusGPT 3 Preview** | Kimi K3.1 Pro | Lo más potente, ve imágenes |
| 🔬 **PedusGPT 3 Reasoning** | Nemotron 3 Ultra | Razonamiento profundo |
| ✨ **PedusGPT 3 Flash** | MiniMax M3.1 Flash | Rapidez con gran calidad |

Necesitan `NVIDIA_API_KEY`. Si un usuario normal intenta usarlos, el servidor responde `403 labs_only`. Sin `NVIDIA_API_KEY` no aparecen en el selector. Si en Render pones un modelo de otro proveedor en `MODEL_CHAIN_LABS*`, se ignora.

### UltraMAX resistente a cortes

UltraMAX hace tres fases (borrador → revisión → respuesta final). Ahora ningún modelo puede tumbarlo:

- Si un modelo de NVIDIA se queda en cola más de `ULTRAMAX_NVIDIA_WAIT` segundos (35) o se corta mientras piensa, se pasa **al siguiente de la cadena** en lugar de dar error.
- El borrador tiene un tiempo máximo (`ULTRAMAX_DRAFT_SECONDS`, 150 s): al pasarlo se sigue con lo escrito o pensado hasta entonces.
- La revisión es opcional y tiene su propio límite (`ULTRAMAX_REVIEW_SECONDS`, 60 s).
- La respuesta final ya no vuelve a razonar (tiene el borrador y la revisión), así que empieza a escribir enseguida.
- Kimi razona en modo `high` en Ultra/UltraMAX (`KIMI_DEEP_EFFORT`; `max` es más lento y provocaba cortes).

---

## 🧠 Modo pensar, niveles de esfuerzo y skills

**Modo pensar.** En el compositor, el botón **🧠 Pensar** activa o desactiva el razonamiento visible (clic) y la flecha abre el selector de esfuerzo. Mientras la IA piensa, su razonamiento aparece **en directo** en un bloque «Pensando… 4 s»; al empezar la respuesta se pliega solo y queda como **«Pensó durante X s»** (clic para desplegarlo). El razonamiento se guarda con el mensaje, pero **nunca** se vuelve a enviar a la IA en el historial (ahorra tokens).

| Esfuerzo | Qué hace | Quién |
|---|---|---|
| **Bajo** | `reasoning_effort: low`, respuestas rápidas | Todos |
| **Medio** | `medium` (por defecto) | Todos |
| **Alto** | `high`, más tokens para razonar | Todos |
| **Ultra** | Modelo más potente (`GROQ_MODEL_DEEP`) + instrucciones de verificación paso a paso | Plan MAX |
| **UltraMAX** | 3 fases: **borrador** → **revisión crítica** con otro modelo → **respuesta final** corregida. Las dos primeras se ven dentro del bloque de pensamiento | Plan MAX, 10/día |

Con el modo pensar desactivado la IA razona lo mínimo y solo se muestra la respuesta. Si un modelo está saturado (429), PedusGPT espera lo que indique Groq (máx. `GROQ_MAX_WAIT`) mostrando «Servidores ocupados, reintentando en X s» y luego prueba el siguiente modelo.

**Skills (Plan MAX).** Una skill es un conjunto de instrucciones especializadas (y, opcionalmente, archivos de referencia) que se añade al contexto cuando hace falta. Compatibles con el formato **Agent Skills** (`SKILL.md` con cabecera `name` / `description`).
- Botón **🧩** del compositor: elegir hasta 3 skills para la conversación o activar **«Elegir automáticamente»** (un modelo rápido lee las descripciones y elige como máximo 2).
- Escribe **`/`** en el cuadro de mensaje para buscar una skill por su identificador.
- **Gestionar skills**: crear, editar, activar/desactivar, marcar como automática, descargar `SKILL.md` o borrar.
- **Importar de GitHub**: pega `usuario/repo` o el enlace de una carpeta; PedusGPT busca los `SKILL.md`, enseña una vista previa y descarga los elegidos con sus archivos de texto. Volver a importar una skill existente la **actualiza**.
- Las skills nunca pueden saltarse las reglas de seguridad del system prompt.

---

## 🌐 Búsqueda web en todas las respuestas

Con `WEB_SEARCH_MODE=always` (por defecto) PedusGPT **busca en internet en cada respuesta** y cita las fuentes, salvo:

- saludos y agradecimientos sueltos («hola», «gracias», «ok»…),
- cuando el usuario pide que no («sin buscar», «no busques», «don't search»… en los 12 idiomas),
- cuando el usuario apaga el botón **🌐 Web** del compositor (se guarda en su navegador),
- búsquedas inapropiadas para menores (se bloquean, y los resultados de webs para adultos se filtran siempre).

**Cómo funciona:**

1. El modelo `ROUTER` escribe 1–2 consultas pensadas para un buscador (con la fecha de hoy y el idioma del usuario).
2. Se prueban los buscadores en orden (`WEB_SEARCH_ENGINES`): **LangSearch** (gratis, cupo diario) → **Tavily** → **Exa** → **DuckDuckGo** (sin clave) → **Wikipedia** (sin clave). Si uno falla o se queda sin cupo, se pasa al siguiente y, si tiene varias claves, a la siguiente clave. Los resultados se guardan 30 min en caché.
3. Los resultados se añaden al contexto y la IA cita con `[1]`, `[2]`…; en el chat aparecen «🌐 Buscando en la web…», las fuentes como fichas y las citas como enlaces. Se guardan con el mensaje y se exportan.

**Límites:** los buscadores gratuitos son ilimitados. Tavily y Exa (cupo mensual pequeño) solo se usan en las primeras **30 búsquedas del día** de cada usuario (owner ilimitado; si no hay resultados no cuenta); después se sigue buscando con los gratuitos y se avisa una vez. Si no configuras Tavily ni Exa, no hay ningún contador. Con `WEB_SEARCH_MODE=auto` se recupera el modo anterior (buscar solo cuando hace falta).

---

## 🪟 PedusCode v3: terminal flotante "siempre encima"

- El botón **⧉ Flotante** (o el comando `/flotante`) saca el terminal a una **ventana real del sistema que se queda encima de todas** (Document Picture-in-Picture; Chrome y Edge 116+). En navegadores sin soporte se abre una ventana emergente normal.
- Arranque realista con líneas de *boot*, prompt `usuario@pedusgpt ~/carpeta (main) $` y cursor de bloque parpadeante.
- Comandos de shell **de solo lectura** sobre la carpeta abierta: `ls`, `cd`, `cat`, `pwd`, `tree`, `whoami`, `echo`, `date`, `history`, `clear` y `pedusfetch`. Autocompletado con **Tab**, búsqueda en el historial con **Ctrl+R**.
- Temas: Pedus oscuro, Dracula, Matrix, Ámbar retro y CRT (`/tema` o botón 🎨).

## 📒 PedusNotes (plan gratis)

Cuadernos de estudio: el alumno añade **documentos (PDF, TXT, MD, CSV), texto pegado o páginas web** y la IA actúa de profesor particular usando **solo sus fuentes**:

| Herramienta | Qué hace |
|---|---|
| 💬 Tutor | Responde dudas paso a paso (streaming) |
| 📝 Resumen | Corto, medio o largo, con conceptos clave |
| ✅ Test | Tipo examen, 4 opciones, corrección y explicación |
| 🃏 Tarjetas | Flashcards para memorizar |
| ❓ Preguntas | Abiertas; la IA pone nota y dice qué falta |

Límites por defecto (moderados): **25 acciones de IA/día**, 10 cuadernos y 8 fuentes por cuaderno en el plan gratis (60/día, 30 y 15 en Plan MAX; owner ilimitado). Se cambian con `NOTES_*`. Las URLs pasan un filtro anti-SSRF (sin IPs privadas ni puertos raros).

## 🛡️ Moderación automática

Cada mensaje del chat, de PedusCode y del tutor de PedusNotes pasa por un filtro local rápido y, si hay riesgo, por un clasificador de IA (`gpt-oss-safeguard-20b` de Groq con respaldos).

| Gravedad | Acción |
|---|---|
| 0 | Se permite |
| 1 | Aviso al alumno (la IA responde con cuidado) |
| 2 | **Se borra el mensaje** (no se guarda ni llega a la IA) + 1 punto |
| 3 | Se borra + 2 puntos · abuso de menores = **baneo inmediato** |

Con **3 puntos en 30 días** la cuenta se suspende sola (los admins y el owner nunca se banean). Si alguien habla de **hacerse daño nunca se le castiga**: se le muestran teléfonos de ayuda (024 y Fundación ANAR 900 20 20 10). El panel **Admin → 🛡️ Moderación** muestra todos los eventos, contadores, filtros, y permite probar el filtro con un texto.

## 👀 Vista previa en vivo

Los bloques de código `html`, `svg`, `css` y `js` que genera la IA tienen un botón **Vista previa**: se ejecutan en `/preview`, un iframe aislado (sandbox sin acceso a la cuenta, CSP propia) con vistas de escritorio/tablet/móvil, consola, recarga, pantalla completa y descarga en `.html`.

## 📣 Avisos y actualizaciones

- **Avisos**: los crean los admins (nivel info, éxito, importante o crítico, fijado, caducidad).
- **Actualizaciones**: **solo el owner**. Llevan versión, lista de novedades (emoji, título, texto) y botones **"Probar"** que abren la función (PedusCode, PedusNotes, un modelo, ajustes, un enlace…).
- Los usuarios ven lo nuevo **nada más entrar**, en una ventana con **"Ver novedades"** y **"Probar ahora"**. Se gestionan en **Admin → 📣 Avisos**.

## 🔁 Proveedores de respaldo gratis

> 📄 Informe completo con ventajas, desventajas, modelos y velocidad: [`PROVEEDORES.md`](PROVEEDORES.md).

Opcionales: si los configuras, se añaden al final de todas las cadenas de modelos (`BACKUP_MODELS`) y solo se usan cuando Groq, Mistral y NVIDIA fallan o están saturados.

| Proveedor | Variable | Límite gratis aprox. | Notas |
|---|---|---|---|
| Google Gemini | `GEMINI_API_KEY` | Flash-Lite 15 RPM / 500 al día; Gemma 30 RPM | Sin tarjeta; en el plan gratis los datos se pueden usar para entrenar |
| Cloudflare Workers AI | `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` | 10.000 neuronas/día | gpt-oss-120b, Qwen, Gemma, Llama |
| OpenRouter | `OPENROUTER_API_KEY` | 20 RPM, 50 al día (1.000 si recargas 10 $) | Modelos `:free`; algunos guardan los prompts |
| GitHub Models | `GITHUB_MODELS_TOKEN` | 50–150 al día, 8K entrada / 4K salida | GPT-4.1 mini y otros |

> ⚠️ Después de esta actualización **vuelve a ejecutar `supabase/schema.sql`** (crea las tablas de PedusNotes, `announcements`, `moderation_events` y las columnas nuevas de `profiles`) y añade las variables nuevas en Render.

## 💡 Sugerencias y bugs

Botón **«Sugerencias y bugs»** en la barra lateral: el usuario elige *Sugerencia*, *Bug* u *Otro*, escribe título y descripción y puede adjuntar datos técnicos (página, modelo, idioma, tema, tamaño de pantalla, navegador). En **Mis envíos** ve el estado y la respuesta del equipo. Máximo `FEEDBACK_DAILY_LIMIT` (5) al día.

Admin y owner tienen la bandeja en el panel de administración (botón **Sugerencias**, con el número de nuevas): filtros por estado y tipo, cambio de estado, respuesta y borrado. Tabla `feedback` con RLS (solo accesible con la service key).

---

## 📝 Registro sin errores

Por defecto (`REGISTER_MODE=direct`) el registro pasa por `POST /api/v1/auth/register`: el backend crea la cuenta **ya confirmada** con la API de administración de Supabase y el navegador inicia sesión al momento. Así no se envía ningún correo y se evita el límite de ~2 emails/hora del servidor de correo de serie de Supabase (la causa del error *«Ups! Ha ocurrido un error»* cuando se registraban dos personas seguidas). Hay límites por IP y globales contra bots, y los errores se muestran con mensajes claros (email ya registrado, contraseña débil, demasiados intentos…).

---

## 🧩 Notas técnicas

- El backend usa `httpx` asíncrono contra la API REST de Supabase en lugar de `supabase-py`, y `PyJWT` en lugar de `python-jose`: menos dependencias, arranque más rápido en Render y sin bloquear el *event loop*.
- El modelo de visión, el razonamiento de `gpt-oss`/`qwen` (`include_reasoning` / `reasoning_format`) y las etiquetas `<think>` se gestionan automáticamente: el razonamiento va al bloque «Pensando…» y nunca se mezcla con la respuesta. `max_tokens` se ajusta solo al límite de tokens por minuto del plan gratuito para evitar errores 413.
- La exportación a PDF usa jsPDF; para idiomas con alfabetos no latinos (japonés, chino, coreano, ruso, árabe) se abre el diálogo de impresión del navegador ("Guardar como PDF") para que el texto se vea perfecto.
