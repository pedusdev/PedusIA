# 📘 Tutorial completo de PedusGPT

### De cero a tener tu propia IA en internet, gratis y paso a paso

> **Para quién es esta guía:** para cualquiera, aunque nunca hayas publicado una web. Cada paso explica **qué** hay que hacer, **dónde** hacer clic y **por qué**.
>
> **Tiempo estimado:** 1–2 horas la primera vez.
> **Coste:** 0 €. No hace falta tarjeta de crédito en ningún servicio.

---

## 📑 Índice

0. [Cómo funciona PedusGPT (en 2 minutos)](#0-cómo-funciona-pedusgpt-en-2-minutos)
1. [Lo que necesitas antes de empezar](#1-lo-que-necesitas-antes-de-empezar)
2. [Descargar el proyecto](#2-descargar-el-proyecto)
3. [Instalar las herramientas en tu ordenador](#3-instalar-las-herramientas-en-tu-ordenador)
4. [Groq: la clave de la IA](#4-groq-la-clave-de-la-ia)
    - [4 bis. Mistral, NVIDIA y búsqueda web (opcional)](#4-bis-mistral-nvidia-y-búsqueda-web-opcional)
    - [4 ter. Varias claves de API (más límite gratis)](#4-ter-varias-claves-de-api-más-límite-gratis)
5. [Supabase: usuarios, base de datos y archivos](#5-supabase-usuarios-base-de-datos-y-archivos)
6. [Login con Google (opcional)](#6-login-con-google-opcional)
7. [Probar PedusGPT en tu ordenador](#7-probar-pedusgpt-en-tu-ordenador)
8. [Subir el código a GitHub](#8-subir-el-código-a-github)
9. [Publicar en internet con Render](#9-publicar-en-internet-con-render)
10. [Conectar Supabase con tu web publicada](#10-conectar-supabase-con-tu-web-publicada)
11. [UptimeRobot: que tu web no se duerma](#11-uptimerobot-que-tu-web-no-se-duerma)
12. [Guía de uso para los usuarios](#12-guía-de-uso-para-los-usuarios)
    - [12 bis. PedusCode: el agente de programación](#12-bis-peduscode-el-agente-de-programación)
    - [12 ter. Modo pensar, esfuerzo y skills](#12-ter-modo-pensar-esfuerzo-y-skills)
    - [12 quater. Búsqueda web](#12-quater-búsqueda-web)
    - [12 quinquies. Sugerencias y bugs](#12-quinquies-sugerencias-y-bugs)
13. [Guía del administrador (roles, Plan MAX, baneos)](#13-guía-del-administrador)
14. [Personalizar PedusGPT](#14-personalizar-pedusgpt)
15. [Actualizar la web después de hacer cambios](#15-actualizar-la-web-después-de-hacer-cambios)
16. [Límites de los planes gratuitos](#16-límites-de-los-planes-gratuitos)
17. [Solución de problemas](#17-solución-de-problemas)
18. [Seguridad y buenas prácticas](#18-seguridad-y-buenas-prácticas)
19. [Glosario](#19-glosario)
20. [Lista de comprobación final](#20-lista-de-comprobación-final)

---

## 0. Cómo funciona PedusGPT (en 2 minutos)

Antes de tocar nada, conviene entender las piezas. PedusGPT usa **5 servicios gratuitos** que trabajan juntos:

```
   👤 Usuario (navegador)
          │
          ▼
 ┌─────────────────────┐        ┌──────────────────────┐
 │  RENDER (hosting)   │ ─────▶ │  GROQ (la IA)        │
 │  Tu servidor FastAPI│        │  Genera las respuestas│
 │  + la web (HTML/JS) │        └──────────────────────┘
 └─────────────────────┘
          │
          ▼
 ┌─────────────────────────────────────────────┐
 │  SUPABASE                                   │
 │  • Auth: registro, login, Google            │
 │  • Base de datos: perfiles, chats, mensajes │
 │  • Storage: fotos de perfil y archivos      │
 └─────────────────────────────────────────────┘

 ⏰ UPTIMEROBOT: visita tu web cada 5 min para que Render no la apague.
 🐙 GITHUB: guarda tu código; Render lo coge de ahí.
```

| Servicio | Qué hace en PedusGPT | Analogía |
|---|---|---|
| **Groq** | Es el "cerebro": la IA que responde | El profesor que contesta |
| **Supabase** | Guarda usuarios, chats y archivos | El archivador del instituto |
| **Render** | Mantiene tu web encendida en internet | El edificio donde está la clase |
| **GitHub** | Guarda tu código en la nube | La mochila con tus apuntes |
| **UptimeRobot** | Visita la web cada 5 min para que no se duerma | El despertador |

**Lo más importante de la seguridad:** las claves secretas (Groq y la *secret key* de Supabase) **solo** las conoce tu servidor. El navegador del usuario nunca las ve. Por eso PedusGPT tiene un backend en Python y no solo una página web.

---

## 1. Lo que necesitas antes de empezar

### Cuentas (todas gratuitas)

Te recomiendo usar **el mismo email** en todas para no liarte:

| Servicio | Enlace | ¿Obligatorio? |
|---|---|---|
| GitHub | <https://github.com/signup> | ✅ |
| Groq | <https://console.groq.com> | ✅ |
| Supabase | <https://supabase.com/dashboard> (puedes entrar con GitHub) | ✅ |
| Render | <https://render.com> (puedes entrar con GitHub) | ✅ |
| UptimeRobot | <https://uptimerobot.com> | ✅ (para que no se duerma) |
| Google Cloud | <https://console.cloud.google.com> | Solo si quieres "Continuar con Google" |

### Programas para tu ordenador

| Programa | Para qué |
|---|---|
| **Python 3.12** | Ejecutar el servidor en tu ordenador |
| **Git** | Subir el código a GitHub |
| **Visual Studio Code** (recomendado) | Editar archivos cómodamente |

> 💡 **¿Te saltas la prueba en local?** Se puede: si solo quieres publicar la web, puedes saltar los pasos 3 y 7 y subir los archivos a GitHub desde el navegador (te explico cómo en el paso 8, opción B). Aun así, probar en local te ayuda mucho a detectar errores.

---

## 2. Descargar el proyecto

1. En el panel de archivos de esta conversación, descarga **`pedusia.zip`**.
2. Descomprímelo en un sitio fácil de encontrar, por ejemplo:
   - Windows: `C:\Users\TuNombre\Documentos\pedusia`
   - Mac/Linux: `~/Documentos/pedusia`
3. Comprueba que dentro ves esto:

```
pedusia/
├── backend/        ← el servidor (Python)
├── frontend/       ← la web (HTML, CSS, JavaScript)
├── supabase/       ← schema.sql (la base de datos)
├── render.yaml     ← instrucciones para Render
├── README.md
└── TUTORIAL.md     ← este archivo
```

> ⚠️ El archivo `backend/.env` **no** viene en el zip a propósito: es donde irán tus claves secretas y lo crearás tú en el paso 7.

---

## 3. Instalar las herramientas en tu ordenador

### 3.1 Python 3.12

**Windows**
1. Ve a <https://www.python.org/downloads/> y descarga Python **3.12.x**.
2. Al abrir el instalador, **marca la casilla "Add python.exe to PATH"** (¡muy importante!) y pulsa *Install Now*.
3. Abre **PowerShell** (botón Inicio → escribe "PowerShell") y comprueba:
   ```powershell
   python --version
   ```
   Debe decir `Python 3.12.x`.

**Mac**
1. Descarga el instalador de macOS desde <https://www.python.org/downloads/> e instálalo.
2. Abre **Terminal** y comprueba:
   ```bash
   python3 --version
   ```

**Linux (Ubuntu/Debian)**
```bash
sudo apt update && sudo apt install python3 python3-venv python3-pip -y
python3 --version
```

> En Mac y Linux el comando es `python3`; en Windows suele ser `python`. En esta guía escribo `python`: cámbialo por `python3` si estás en Mac/Linux.

### 3.2 Git

- **Windows:** descarga desde <https://git-scm.com/download/win> e instala con las opciones por defecto.
- **Mac:** en Terminal escribe `git --version`; si no lo tienes, macOS te ofrecerá instalarlo.
- **Linux:** `sudo apt install git -y`

Configúralo una vez con tu nombre y email (los de GitHub):
```bash
git config --global user.name "Tu Nombre"
git config --global user.email "tu-email@ejemplo.com"
```

### 3.3 Visual Studio Code (opcional pero recomendado)

Descárgalo en <https://code.visualstudio.com>, ábrelo y ve a **File → Open Folder** → elige la carpeta `pedusia`. Con **Terminal → New Terminal** tendrás una terminal ya colocada en la carpeta del proyecto.

---

## 4. Groq: la clave de la IA

Groq es quien ejecuta los modelos de IA. Su nivel gratuito es muy generoso.

1. Entra en <https://console.groq.com> y regístrate (con Google o con email).
2. En el menú, ve a **API Keys** → **Create API Key**.
3. Ponle un nombre, por ejemplo `pedusia`, y pulsa *Submit*.
4. **Copia la clave** (empieza por `gsk_...`) y guárdala en un bloc de notas temporal.
   > ⚠️ Groq solo te la enseña **una vez**. Si la pierdes, borra esa clave y crea otra.

### ¿Qué modelos usa PedusGPT?

| En la app | Primero intenta… | Si falla, usa… |
|---|---|---|
| ⚡ PedusGPT 2 | `openai/gpt-oss-20b` (Groq) | `qwen/qwen3.8-27b` → `mistral-small-latest` |
| 🚀 PedusGPT 2 PRO | `openai/gpt-oss-120b` (Groq) | `mistral-medium-latest` → `qwen/qwen3.8-27b` |
| 👑 PedusGPT 2 PRO ULTRA | `moonshotai/kimi-k3.1-pro` (NVIDIA) | `mistral-large-4` (NVIDIA) → `mistral-large-4` (Mistral) → `mistral-medium-latest` → `openai/gpt-oss-120b` → `qwen/qwen3.8-27b` |
| 🖼️ Imágenes adjuntas | `qwen/qwen3.8-27b` (con visión) | Responde solo con el texto |

**Por qué hay "plan B":** si un modelo no existe, está saturado o su proveedor no responde, PedusGPT pasa al siguiente de la lista sin que el usuario note nada. Los modelos de Mistral y de NVIDIA solo se usan si añades sus claves (apartado 4 bis); si no, todo funciona solo con Groq.

> ℹ️ Groq apagó los modelos `llama-3.1-8b-instant` y `llama-3.3-70b-versatile` en agosto de 2026. Si los tenías en alguna variable de Render, PedusGPT los cambia solo por los nuevos.

Puedes ver los modelos disponibles para tu cuenta en <https://console.groq.com/docs/models> y tus límites en **Settings → Limits** dentro de la consola.

---

## 4 bis. Mistral, NVIDIA y búsqueda web (opcional)

Todas las claves de este apartado son **opcionales y gratuitas** (ninguna pide tarjeta). Puedes hacerlo ahora o más tarde: solo hay que añadir la variable en Render.

| Clave | Para qué sirve | ¿Recomendada? |
|---|---|---|
| `NVIDIA_API_KEY` | Modelos ultra potentes (Kimi K3.1 Pro, Mistral Large 4…) para **PRO ULTRA** y los esfuerzos Ultra/UltraMAX | ⭐⭐⭐ Sí |
| `LANGSEARCH_API_KEY` | Buscador web gratuito con mucho cupo diario | ⭐⭐⭐ Sí |
| `MISTRAL_API_KEY` | Segundo proveedor de IA (respaldo de Groq) | ⭐⭐ Sí |
| `TAVILY_API_KEY` / `EXA_API_KEY` | Buscadores premium (mejores resultados, cupo pequeño) | ⭐ Opcional |

### NVIDIA NIM: los modelos más potentes, gratis

NVIDIA ofrece gratis (para desarrollo y pruebas) decenas de modelos enormes en <https://build.nvidia.com>, con una API compatible con la de OpenAI. PedusGPT los usa como **primera opción de PRO ULTRA**.

1. Entra en <https://build.nvidia.com> y pulsa **Login** (puedes usar Google). Si te lo pide, crea tu *NVIDIA Developer account* y verifica tu email.
2. Arriba a la derecha, en tu perfil, entra en **API Keys** (o ve directamente a <https://build.nvidia.com/settings/api-keys>).
3. Pulsa **Generate API Key** → nombre `pedusgpt` → caducidad **6 meses** (la máxima gratuita) → **Generate Key**.
4. Copia la clave: empieza por `nvapi-`. Será la variable `NVIDIA_API_KEY`.

> 📅 Apunta en el calendario cuándo caduca: el día que caduque, PRO ULTRA pasará solo a Mistral/Groq (no se rompe nada) y en `/diagnostico` verás el aviso. Genera otra y cámbiala en Render.

**Modelos que usa PedusGPT de NVIDIA** (los que ya no estén en el catálogo de NVIDIA se saltan solos):

| Modelo | Por qué |
|---|---|
| `moonshotai/kimi-k3.1-pro` | Uno de los modelos abiertos más inteligentes: razona siempre, 1 millón de tokens de contexto |
| `mistralai/mistral-large-4-1t-a52b` | Mistral Large 4 completo, muy bueno en idiomas europeos |

Puedes cambiarlos con `GROQ_MODEL_ULTRA` / `GROQ_MODEL_DEEP` usando el prefijo `nvidia:` (por ejemplo `nvidia:z-ai/glm-5.3-flash`). La lista completa está en <https://build.nvidia.com/models>.

> ⚠️ **Condiciones de NVIDIA:** el acceso gratuito es para *desarrollo y pruebas*, NVIDIA guarda las peticiones y hay un límite de unas **40 peticiones por minuto por modelo**. Para una web de clase o un proyecto pequeño va sobrado. Si tu web crece mucho, mira las alternativas del apartado 16.

### Mistral: segundo proveedor de IA

Hace de **respaldo** cuando Groq o NVIDIA están saturados.

1. Entra en <https://console.mistral.ai> y crea una cuenta.
2. Te pedirá elegir plan: escoge el gratuito **Experiment** (no pide tarjeta, sí verificar un número de teléfono).
3. Menú **API Keys** → **Create new key** → ponle un nombre (`pedusgpt`) → **Create**.
4. Copia la clave y guárdala: será la variable `MISTRAL_API_KEY`.

> ⚠️ En el plan gratuito Mistral puede usar las conversaciones para mejorar sus modelos y el límite es de ~1 petición por segundo. Como tus usuarios son menores, explícalo en tu política de privacidad.

### LangSearch: buscador web gratuito (el principal)

1. Entra en <https://langsearch.com> y pulsa **Sign in / Get started** (con Google o email).
2. En el panel, ve a **API Keys** → **Create API Key**.
3. Copia la clave: será `LANGSEARCH_API_KEY`.
4. Es gratis, sin tarjeta, con un cupo diario generoso que se reinicia cada día.

### DuckDuckGo y Wikipedia: sin clave

No tienes que hacer nada: si no hay ninguna clave de buscador (o se agotan todas), PedusGPT busca en **DuckDuckGo** y en **Wikipedia**, que no necesitan clave. Por eso la búsqueda web **funciona siempre**, aunque con LangSearch los resultados son mejores y más estables.

### Tavily y Exa: buscadores premium (opcionales)

Dan resultados algo mejores, pero con poco cupo gratis, así que PedusGPT solo los usa en las primeras **30 búsquedas del día** de cada persona (`WEB_SEARCH_DAILY_LIMIT`); después sigue buscando con los gratuitos.

- **Tavily:** <https://app.tavily.com> → copia tu **API Key** (`tvly-...`) → `TAVILY_API_KEY`. 1.000 búsquedas al mes.
- **Exa:** <https://dashboard.exa.ai> → **API Keys** → `EXA_API_KEY`. Pequeño crédito mensual.

Orden en el que se prueban los buscadores (variable `WEB_SEARCH_ENGINES`): `langsearch, tavily, exa, duckduckgo, wikipedia`. Si uno falla o se queda sin cupo, se pasa al siguiente sin que el usuario lo note.

---

## 4 ter. Varias claves de API (más límite gratis)

Cada proveedor admite **hasta 5 claves** (por ejemplo, de cuentas distintas de miembros de tu equipo). Si la primera falla, no es válida o está saturada (*rate limit*), PedusGPT **pasa al instante a la siguiente**, y además reparte el trabajo entre todas. En la práctica, cada clave extra suma su límite gratuito.

Hay dos formas de ponerlas (elige una):

```env
# Forma 1: una variable por clave
GROQ_API_KEY=gsk_clave_1
GROQ_API_KEY_2=gsk_clave_2
GROQ_API_KEY_3=gsk_clave_3

# Forma 2: todas en una variable, separadas por comas
GROQ_API_KEYS=gsk_clave_1,gsk_clave_2,gsk_clave_3
```

Funciona igual con `MISTRAL_API_KEY_2`, `NVIDIA_API_KEY_2`, `LANGSEARCH_API_KEY_2`, `TAVILY_API_KEY_2` y `EXA_API_KEY_2` (o sus versiones `..._KEYS`).

**Qué hace PedusGPT con cada error:**

| Error de la clave | Qué pasa |
|---|---|
| Saturada (429, *rate limit*) | Descansa el tiempo que diga el proveedor (o 30 s) y se usa la siguiente al momento |
| No válida / sin saldo (401, 402) | Se aparta 10 minutos y se usa la siguiente |
| Modelo inexistente (404) | Se salta ese modelo con todas las claves y se pasa al siguiente modelo |

> ⚠️ Las condiciones de algunos proveedores no permiten crear varias cuentas **de la misma persona** para saltarse los límites. Usa claves de cuentas de personas distintas de tu equipo (cada una con su propia cuenta) o claves de varios proyectos de la misma cuenta cuando el proveedor lo permita.

En `/diagnostico` verás cuántas claves tiene cada proveedor y si las extra funcionan.

---

## 5. Supabase: usuarios, base de datos y archivos

### 5.1 Crear el proyecto

1. Entra en <https://supabase.com/dashboard> (puedes usar *Continue with GitHub*).
2. Pulsa **New project**.
3. Rellena:
   - **Name:** `pedusia`
   - **Database Password:** pulsa *Generate a password* y **guárdala** (no la usa la app, pero es tu llave maestra de la base de datos).
   - **Region:** elige la más cercana a tus usuarios. Desde España: **West EU (Paris)** o **Central EU (Frankfurt)**.
4. Pulsa **Create new project** y espera 1–2 minutos a que termine de prepararse.

### 5.2 Crear las tablas (ejecutar `schema.sql`)

Este paso crea toda la estructura de datos de golpe.

1. En el menú izquierdo, abre **SQL Editor** (icono `>_`).
2. Pulsa **New query** (o el `+`).
3. Abre en tu ordenador el archivo `pedusia/supabase/schema.sql` con VS Code o el Bloc de notas, **selecciona todo** (Ctrl+A / Cmd+A) y **cópialo**.
4. Pégalo en el editor de Supabase y pulsa **Run** (o Ctrl+Enter).
5. Abajo debe aparecer **"Success. No rows returned"**.

> 💡 Si Supabase te avisa de que la consulta contiene operaciones "destructivas" (por los `drop ... if exists`), es normal: confírmalo. El script es **idempotente**, es decir, puedes ejecutarlo todas las veces que quieras sin perder datos.

**Comprueba que ha funcionado:**
- **Table Editor:** deben aparecer las tablas `profiles`, `conversations`, `messages` y `uploaded_files`, todas con la etiqueta de RLS activado.
- **Storage:** deben aparecer los buckets `avatars` y `uploads`.

**¿Qué ha creado exactamente?**

| Elemento | Para qué sirve |
|---|---|
| `profiles` | Nombre, bio, intereses, animal favorito, rol, baneo, contador de PRO ULTRA |
| `conversations` | Cada chat, con su título y modelo |
| `messages` | Cada mensaje (tuyo o de la IA) |
| `uploaded_files` | Archivos subidos y su texto extraído |
| **RLS** (Row Level Security) | Cada usuario solo puede ver **sus** datos |
| Trigger `protect_profile_columns` | Impide que alguien se ponga a sí mismo "admin" o se quite un baneo desde el navegador |
| Trigger `handle_new_user` | Crea el perfil automáticamente al registrarse |
| Funciones `consume/refund_405b_request` | Cuentan los mensajes de PRO ULTRA sin trampas |
| `skills` y `feedback` | Skills del Plan MAX y el buzón de sugerencias y bugs |
| Buckets `avatars` (5 MB) y `uploads` (10 MB) | Fotos de perfil y archivos del chat |

### 5.3 Copiar las claves (API Keys)

1. Ve a **Project Settings** (el engranaje ⚙️ de abajo a la izquierda).
2. En **Data API** (o en el botón **Connect** de arriba) copia la **Project URL**, algo como `https://abcdefghijk.supabase.co`.
3. En **API Keys** copia:
   - **Publishable key** → empieza por `sb_publishable_...` (esta es **pública**, puede ir al navegador).
   - **Secret key** → empieza por `sb_secret_...` (pulsa el ojo 👁️ para verla). **Es secretísima.**

> 🧓 **¿Tu proyecto es antiguo?** Si en vez de esas ves claves largas que empiezan por `eyJ...` (llamadas `anon` y `service_role`, en la pestaña *Legacy API Keys*), también funcionan. PedusGPT acepta los dos tipos. Aun así, Supabase va a retirar las antiguas a finales de 2026, así que mejor usa las nuevas si las tienes.

Apunta en tu bloc de notas:
```
SUPABASE_URL          = https://abcdefghijk.supabase.co
SUPABASE_ANON_KEY     = sb_publishable_...   (la publishable)
SUPABASE_SERVICE_KEY  = sb_secret_...        (la secret)
```

> El nombre de la variable sigue siendo `SUPABASE_ANON_KEY` por costumbre, pero ahí va la **publishable**.
>
> `SUPABASE_JWT_SECRET` es opcional y **en proyectos nuevos debe quedarse vacío**: PedusGPT verifica las sesiones preguntando directamente a Supabase.

### 5.4 Configurar el registro por email

Ve a **Authentication → Sign In / Providers** (en algunas versiones, *Providers → Email*):

- **Enable Email provider:** activado ✅
- **Allow new users to sign up:** activado ✅

**¿Y la confirmación por correo?** PedusGPT tiene dos modos (variable `REGISTER_MODE`):

| Modo | Cómo funciona | Cuándo usarlo |
|---|---|---|
| `direct` **(por defecto, recomendado)** | El servidor crea la cuenta **ya confirmada** y la persona entra al instante. No se envía ningún correo, así que **no hay límite de registros por hora**. | Siempre, salvo que necesites verificar emails |
| `email` | Registro clásico de Supabase: llega un correo con un enlace que hay que pulsar | Solo si configuras un SMTP propio (abajo) |

> 🐛 **Por qué fallaba el registro de la segunda persona:** el servidor de correo que trae Supabase de serie solo envía **unos 2 emails por hora**. Con *Confirm email* activado, el primer registro gastaba el cupo y el segundo, minutos después, fallaba con *"Ups! Ha ocurrido un error"*. Con `REGISTER_MODE=direct` ya no se envía ningún correo y el problema desaparece. Si alguien intenta crear muchas cuentas seguidas, PedusGPT lo frena (`REGISTER_IP_HOURLY_LIMIT=30` por IP y `REGISTER_GLOBAL_HOURLY_LIMIT=300` en total por hora).

En modo `direct` da igual cómo tengas *Confirm email* en Supabase. El correo de **"¿Olvidaste tu contraseña?"** sí se sigue enviando con el servidor de Supabase (con el mismo límite de ~2 por hora).

**Si quieres usar `REGISTER_MODE=email` o enviar muchos correos de recuperación**, configura un SMTP gratuito:

1. Crea una cuenta gratis en <https://www.brevo.com> (300 emails al día) o <https://resend.com> (100 al día).
2. En Brevo: **SMTP & API → SMTP** → copia *servidor* (`smtp-relay.brevo.com`), *puerto* (`587`), *login* y genera una *SMTP key*.
3. En Supabase: **Authentication → Emails → SMTP Settings** → **Enable Custom SMTP** y pega esos datos. Como remitente usa un email que hayas verificado en Brevo.
4. En **Authentication → Rate Limits** sube *Rate limit for sending emails* (por ejemplo a 100 por hora).

**Opcional: traducir los emails.** En **Authentication → Emails → Templates** puedes cambiar el texto de los correos de confirmación y recuperación (vienen en inglés). Por ejemplo, en *Reset password*:

```html
<h2>Restablecer tu contraseña de PedusGPT 🐾</h2>
<p>Pulsa el botón para elegir una contraseña nueva:</p>
<p><a href="{{ .ConfirmationURL }}">Cambiar mi contraseña</a></p>
```

### 5.5 URLs permitidas (de momento, local)

En **Authentication → URL Configuration**:
- **Site URL:** `http://localhost:8000` (de momento; en el paso 10 la cambiarás por la de Render).
- **Redirect URLs** → *Add URL*: `http://localhost:8000/**`

Esto le dice a Supabase a qué direcciones puede devolver al usuario después de confirmar el email o de entrar con Google.

---

## 6. Login con Google (opcional)

El botón **"Continuar con Google"** solo aparece cuando Google está activado en Supabase: PedusGPT lo comprueba solo cada 5 minutos. Mientras no lo actives, el botón está oculto (y nadie ve errores). Tardarás unos 15 minutos.

Necesitas tener a mano tu **Project URL** de Supabase (paso 5.3), del tipo `https://abcdefghijk.supabase.co`.

### 6.1 Crear el proyecto en Google Cloud

1. Entra en <https://console.cloud.google.com> con tu cuenta de Google (acepta las condiciones si es la primera vez; **no** hace falta activar la prueba gratuita ni poner tarjeta).
2. Arriba a la izquierda, pulsa el **selector de proyectos** → **New Project** (Proyecto nuevo).
3. **Project name:** `PedusGPT` → **Create**. Espera unos segundos y asegúrate de que está seleccionado arriba.

### 6.2 Configurar la pantalla de consentimiento (Google Auth Platform)

Es la ventana que ve el usuario al pulsar "Continuar con Google".

1. En el buscador de arriba escribe **Google Auth Platform** (o ve a **APIs & Services → OAuth consent screen**) y pulsa **Get started**.
2. **App Information:**
   - **App name:** `PedusGPT`
   - **User support email:** tu email
   → **Next**
3. **Audience:** elige **External** → **Next**.
4. **Contact Information:** tu email → **Next**.
5. Marca que aceptas la política de datos de usuario de Google → **Continue** → **Create**.
6. En el menú izquierdo, **Branding**:
   - Sube el logo (`frontend/assets/logo.png`) — opcional.
   - **Application home page:** `https://TU-APP.onrender.com` (si aún no la tienes, vuelve después).
   - **Authorized domains:** pulsa **Add domain** y añade `supabase.co` y `onrender.com` (y tu dominio propio si tienes).
   - **Save**.
7. En **Data Access** → **Add or remove scopes**: marca solo `.../auth/userinfo.email`, `.../auth/userinfo.profile` y `openid` → **Update** → **Save**.

### 6.3 Crear el cliente OAuth (las credenciales)

1. En el menú izquierdo, **Clients** → **Create client**.
2. **Application type:** **Web application**. **Name:** `PedusGPT Web`.
3. **Authorized JavaScript origins** → **Add URI**:
   - `http://localhost:8000`
   - `https://TU-APP.onrender.com` (cuando la tengas)
4. **Authorized redirect URIs** → **Add URI** y pega **exactamente**:
   ```
   https://TU-PROYECTO.supabase.co/auth/v1/callback
   ```
   (Cambia `TU-PROYECTO` por el tuyo. En Supabase, en la pantalla del proveedor Google, aparece esta URL con un botón de copiar: **Callback URL (for OAuth)**.)
5. **Create**. Se abre una ventana con el **Client ID** (termina en `.apps.googleusercontent.com`) y el **Client secret** (empieza por `GOCSPX-`). Cópialos los dos.
   > Si cierras la ventana, puedes volver a verlos en **Clients** → tu cliente. El secreto solo se puede descargar al crearlo: si lo pierdes, crea otro secreto ahí mismo.

### 6.4 Activarlo en Supabase

1. En Supabase: **Authentication → Sign In / Providers** → **Google**.
2. Activa **Enable Sign in with Google**.
3. Pega el **Client ID** y el **Client Secret**. Deja *Skip nonce checks* y *Allow users without an email* **desactivados**.
4. **Save**.
5. En **Authentication → URL Configuration** comprueba que **Site URL** y **Redirect URLs** tienen tu web (pasos 5.5 y 10). Si no, Google te devolverá a la página equivocada.

### 6.5 Publicar la app de Google

Mientras la app esté en modo **Testing**, solo pueden entrar con Google los emails que añadas en **Audience → Test users** (máximo 100). Cuando todo funcione:

1. **Google Auth Platform → Audience** → **Publish app** → **Confirm**.
2. Como solo pides email y perfil (permisos "no sensibles"), **no hace falta** pasar la verificación de Google: la app queda en producción al momento. Puede que la pantalla diga "Google no ha verificado esta aplicación" durante un tiempo si no subes logo; si subes logo, Google puede pedir verificar la marca (es gratis y tarda unos días). Sin logo funciona igual.

### 6.6 Comprobar

1. Recarga tu web (Ctrl + F5): debe aparecer **"Continuar con Google"**. (Si no, espera 5 minutos o reinicia el servicio: PedusGPT guarda la comprobación ese tiempo.)
2. En `/diagnostico`, el apartado **registro_y_google** debe decir *"activado ✅"*.
3. Pulsa el botón, elige tu cuenta y deberías entrar en PedusGPT con tu nombre y tu foto de Google.

| Problema | Solución |
|---|---|
| `Error 400: redirect_uri_mismatch` | La *redirect URI* de Google Cloud no es exactamente `https://TU-PROYECTO.supabase.co/auth/v1/callback` (sin barra final) |
| *"Access blocked: app not completed verification"* | La app está en *Testing*: añádete como *Test user* o pulsa **Publish app** |
| Tras elegir la cuenta vuelves a `localhost` | Cambia la **Site URL** de Supabase por la de Render (paso 10) |
| *"Unsupported provider: provider is not enabled"* | No guardaste el proveedor Google en Supabase (paso 6.4) |

---

## 7. Probar PedusGPT en tu ordenador

### 7.1 Abrir una terminal en la carpeta `backend`

```bash
cd ruta/a/pedusia/backend
```
Ejemplo en Windows: `cd C:\Users\TuNombre\Documentos\pedusia\backend`

### 7.2 Crear un entorno virtual

Un entorno virtual es una "cajita" donde se instalan las librerías del proyecto sin ensuciar el resto de tu ordenador.

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```
> Si PowerShell dice que la ejecución de scripts está deshabilitada, ejecuta una vez
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y vuelve a intentarlo.

**Mac / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

Sabrás que está activo porque al principio de la línea aparece `(.venv)`.

### 7.3 Instalar las dependencias

```bash
pip install -r requirements.txt
```

Instala FastAPI, Uvicorn, httpx, PyJWT, pypdf y algunas más. Tarda un minuto.

### 7.4 Crear el archivo `.env`

1. Copia `.env.example` y renombra la copia a `.env`:
   - Windows: `copy .env.example .env`
   - Mac/Linux: `cp .env.example .env`
2. Ábrelo con VS Code y rellena tus datos:

```env
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxx

SUPABASE_URL=https://abcdefghijk.supabase.co
SUPABASE_ANON_KEY=sb_publishable_xxxxxxxx
SUPABASE_SERVICE_KEY=sb_secret_xxxxxxxx
SUPABASE_JWT_SECRET=

OWNER_EMAIL=tu-email@ejemplo.com
CONTACT_EMAIL=tu-email@ejemplo.com
ULTRA_DAILY_LIMIT=30

ENVIRONMENT=development

# Opcionales (apartado 4 bis), muy recomendadas:
NVIDIA_API_KEY=nvapi-xxxxxxxx
LANGSEARCH_API_KEY=sk-xxxxxxxx
MISTRAL_API_KEY=
```

| Variable | Qué poner |
|---|---|
| `OWNER_EMAIL` | **Tu** email. Quien se registre con él será **owner** (el jefe supremo). |
| `CONTACT_EMAIL` | El email al que llegarán las solicitudes del Plan MAX. |
| `ENVIRONMENT` | `development` en tu ordenador (en Render ya viene `production`). |

El resto de variables (modelos, tokens…) puedes dejarlas como vienen.

> ⚠️ Sin espacios alrededor del `=` y sin comillas.

### 7.5 Arrancar el servidor

Con el entorno virtual activo y dentro de `backend`:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Si todo va bien verás:
```
INFO pedusia: PedusGPT 1.0.0 arrancando. Frontend: .../frontend
INFO:     Uvicorn running on http://0.0.0.0:8000
```

> Si aparece `⚠️ Faltan variables de entorno: ...`, revisa tu `.env`: falta alguna de las que nombra.

`--reload` hace que el servidor se reinicie solo cada vez que guardas un cambio en el código Python. Para pararlo: **Ctrl + C**.

### 7.6 Probar

1. Abre <http://localhost:8000> en el navegador.
2. Pulsa **Registrarse** y crea una cuenta **con el email de `OWNER_EMAIL`**.
3. Si tienes "Confirm email" activado, confirma desde tu correo y vuelve a entrar.
4. Comprueba que en la barra lateral, debajo de tu nombre, pone **Owner ⚡**.

**Prueba rápida (5 minutos):**

- [ ] Envía "Hola" y mira cómo la respuesta aparece palabra a palabra.
- [ ] Mira que la conversación aparece en la barra lateral con un título automático.
- [ ] Cambia el modelo a 👑 PRO ULTRA y envía algo.
- [ ] Adjunta una imagen (📎) y pregunta qué hay en ella.
- [ ] Adjunta un PDF y pide un resumen.
- [ ] Pulsa 🎤 y dicta un mensaje (en Chrome o Edge).
- [ ] Pulsa 🔊 en una respuesta para que la lea en voz alta.
- [ ] Exporta la conversación a PDF.
- [ ] Cambia a tema oscuro (🌙) y prueba otro idioma en Configuración.
- [ ] Abre el **Panel de administración** (escudo 🛡️).
- [ ] Haz la ventana pequeña (o ábrela en el móvil) y comprueba el menú lateral desplegable.

**Comprueba también:** <http://localhost:8000/health> debe mostrar `{"status":"ok","version":"1.0.0"}`.

### 🩺 Página de diagnóstico (si algo no va)
Con `ENVIRONMENT=development`, abre **<http://localhost:8000/api/v1/diagnostico>**. Comprueba una por una tus claves de Supabase y Groq, si existen las tablas y los buckets, si Google está activado y qué modelo usará cada opción. Si algo falla, te dice la solución. Nunca muestra tus claves, y en Render (producción) está desactivada.

> 📱 **Probar desde el móvil en tu misma wifi:** busca la IP local de tu ordenador (por ejemplo `192.168.1.40`) y abre `http://192.168.1.40:8000` en el móvil. El micrófono no funcionará así porque los navegadores exigen HTTPS; en Render sí funcionará.

---

## 8. Subir el código a GitHub

### Antes de nada: ¡que no se suba el `.env`!

El proyecto trae un `.gitignore` que ya excluye `.env`, `.venv` y `__pycache__`. No lo borres.

### Opción A — Con la terminal (recomendada)

1. En GitHub pulsa **+ → New repository**.
   - **Repository name:** `pedusia`
   - **Private** ✅ (recomendado)
   - **No** marques "Add a README" (ya tienes uno).
   - Pulsa **Create repository**.
2. En la terminal, en la carpeta **raíz** `pedusia` (no en `backend`):

```bash
cd ruta/a/pedusia
git init
git add .
git status
```

3. **Revisa la lista de `git status`:** NO debe aparecer `backend/.env`. Si aparece, para y revisa el `.gitignore`.
4. Continúa:

```bash
git commit -m "Primera versión de PedusGPT"
git branch -M main
git remote add origin https://github.com/TU-USUARIO/pedusia.git
git push -u origin main
```

La primera vez, GitHub te pedirá iniciar sesión (se abrirá el navegador, o te pedirá un *Personal Access Token* en lugar de la contraseña).

### Opción B — Desde el navegador (sin instalar Git)

1. Crea el repositorio igual que antes.
2. En la página del repositorio vacío pulsa **uploading an existing file**.
3. Arrastra **el contenido** de la carpeta `pedusia` (las carpetas `backend`, `frontend`, `supabase` y los archivos `render.yaml`, `README.md`, `TUTORIAL.md` y `.gitignore`).
   - ⚠️ **No subas** `backend/.env` ni la carpeta `.venv`.
   - Los archivos que empiezan por punto pueden estar ocultos: en Windows actívalos en el Explorador con *Vista → Mostrar → Elementos ocultos*; en Mac, con **Cmd + Shift + .** en el Finder.
4. Pulsa **Commit changes**.

---

## 9. Publicar en internet con Render

### 9.1 Crear el servicio con el Blueprint

El archivo `render.yaml` ya le dice a Render todo lo que tiene que hacer.

1. Entra en <https://dashboard.render.com> (con *GitHub* es lo más fácil).
2. Pulsa **New + → Blueprint**.
3. Conecta tu cuenta de GitHub si te lo pide y da acceso al repositorio `pedusia`.
4. Elige el repositorio. Render detectará `render.yaml` y mostrará un servicio llamado **pedusia** (plan *Free*).
5. Te pedirá las variables marcadas como secretas. Rellénalas con tus datos:

| Variable | Valor |
|---|---|
| `GROQ_API_KEY` | `gsk_...` |
| `SUPABASE_URL` | `https://xxxx.supabase.co` |
| `SUPABASE_ANON_KEY` | `sb_publishable_...` |
| `SUPABASE_SERVICE_KEY` | `sb_secret_...` |
| `SUPABASE_JWT_SECRET` | **déjala vacía** (en proyectos nuevos) |
| `OWNER_EMAIL` | tu email |
| `CONTACT_EMAIL` | email para solicitudes del Plan MAX |

6. Pulsa **Apply** (o *Deploy Blueprint*).

> 💡 **¿El nombre `pedusia` está cogido?** Render te dará una URL tipo `pedusia-ab12.onrender.com`. Puedes cambiar `name: pedusia` en `render.yaml` antes de subirlo a GitHub.

### 9.2 Ver el despliegue

1. Entra en el servicio **pedusia** → pestaña **Logs** (o *Events*).
2. Verás cómo instala las dependencias (`pip install ...`) y después:
   ```
   INFO:     Uvicorn running on http://0.0.0.0:10000
   ==> Your service is live 🎉
   ```
3. Arriba aparece tu URL: `https://pedusia.onrender.com` (o parecida). **Cópiala.**
4. Abre `https://TU-APP.onrender.com/health` → debe responder `{"status":"ok",...}`.

### 9.3 Si prefieres hacerlo sin Blueprint (manual)

**New + → Web Service** → elige el repositorio y configura:

| Campo | Valor |
|---|---|
| Runtime | Python 3 |
| Build Command | `pip install -r backend/requirements.txt` |
| Start Command | `cd backend && uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Instance Type | Free |
| Health Check Path | `/health` |

En **Environment** añade todas las variables del `.env` **más** `PYTHON_VERSION=3.12.7` y `ENVIRONMENT=production`.

---

## 10. Conectar Supabase con tu web publicada

Ahora que tienes la URL de Render, hay que decírsela a Supabase y a Google. **Si te saltas esto, el login con Google y los enlaces de los emails te mandarán a `localhost`.**

### En Supabase
**Authentication → URL Configuration:**
- **Site URL:** `https://TU-APP.onrender.com`
- **Redirect URLs:** añade `https://TU-APP.onrender.com/**` y conserva `http://localhost:8000/**` para seguir probando en local.

### En Google Cloud (si usas Google)
En tu cliente OAuth, en **Authorized JavaScript origins**, añade `https://TU-APP.onrender.com`. La *redirect URI* de Supabase **no** cambia.

### Prueba final
Abre tu web publicada, entra con tu cuenta de owner y repite la prueba rápida del paso 7.6. 🎉

---

## 11. UptimeRobot: que tu web no se duerma

El plan gratuito de Render **apaga tu servicio tras 15 minutos sin visitas**. La siguiente visita tarda unos 50 segundos en despertarlo. Para evitarlo, UptimeRobot visitará tu web cada 5 minutos.

1. Regístrate en <https://uptimerobot.com>.
2. Pulsa **+ New monitor** (o *Add New Monitor*).
3. Configura:
   - **Monitor type:** HTTP(s)
   - **Friendly name:** `PedusGPT`
   - **URL:** `https://TU-APP.onrender.com/health`
   - **Monitoring interval:** **5 minutes** (es el único intervalo del plan gratuito y vale perfectamente: basta con que sea menor de 15 minutos)
4. Activa las alertas por email si quieres enterarte cuando la web se caiga.
5. Guarda (*Create monitor*).

**Bonus incluido:** cada vez que UptimeRobot visita `/health`, PedusGPT hace (como mucho cada 6 horas) una consulta mínima a Supabase. Así tu proyecto gratuito de Supabase **tampoco se pausa** por inactividad (Supabase pausa los proyectos gratuitos tras una semana sin actividad).

> 💡 **Horas gratis de Render:** el plan gratuito incluye 750 horas al mes, suficiente para tener **un** servicio encendido 24/7. No crees otro servicio gratuito encendido a la vez o te quedarás sin horas antes de fin de mes.

---

## 11 bis. Aparecer en Google

PedusGPT ya trae preparado lo técnico: descripción para Google, `robots.txt`, `sitemap.xml`, datos estructurados y vista previa al compartir el enlace.

1. Entra en <https://search.google.com/search-console> → **Añadir propiedad** → **Prefijo de la URL** → `https://TU-APP.onrender.com`.
2. Elige el método **Etiqueta HTML** y copia el código del `content="..."`.
3. En Render → tu servicio → **Environment** → añade `GOOGLE_SITE_VERIFICATION` con ese código → **Save Changes** (se vuelve a publicar sola).
4. Cuando termine, vuelve a Search Console y pulsa **Verificar**.
5. En **Sitemaps**, escribe `sitemap.xml` y pulsa **Enviar**.
6. En **Inspección de URLs**, pega tu URL y pulsa **Solicitar indexación**.

Google tarda entre unos días y unas semanas en mostrarla. Buscar "PedusGPT" es lo primero que funcionará; palabras genéricas como "IA para estudiar" necesitan visitas y enlaces desde otras webs.

---

## 12. Guía de uso para los usuarios

Puedes compartir esta sección con tus usuarios.

### Crear cuenta y entrar
- **Registrarse:** nombre, email y contraseña (mínimo 6 caracteres). Puede que tengas que confirmar el email.
- **Continuar con Google:** entra con un clic.
- **¿Olvidaste tu contraseña?** Escribe tu email y pulsa el enlace: recibirás un correo para crear una nueva.

### La pantalla principal
- **Barra lateral (izquierda):** botón *Nueva conversación*, buscador, tus chats agrupados por fecha (Hoy, Ayer, Últimos 7 días, Últimos 30 días, Más antiguas), selector de modelo, Plan MAX y tu perfil.
- **Zona de chat:** cuando está vacía te saluda por tu nombre y te propone 4 ideas (📚 💻 🌍 ✨). Pulsa una para usarla.

### Escribir y enviar
- **Enter** envía · **Shift + Enter** hace un salto de línea.
- El cuadro de texto crece hasta 5 líneas.
- Mientras la IA escribe, el botón de enviar se convierte en ⏹️ **Detener**.
- Si subes para leer algo anterior, la pantalla deja de bajar sola; pulsa la flecha ⬇️ para volver al final.

### Los tres modelos
| Modelo | Cuándo usarlo |
|---|---|
| ⚡ PedusGPT 2 | Preguntas rápidas, dudas sencillas |
| 🚀 PedusGPT 2 PRO | Deberes, explicaciones largas, código |
| 👑 PedusGPT 2 PRO ULTRA | Problemas difíciles y razonamiento profundo (Plan MAX) |

Si no tienes el Plan MAX, ULTRA aparece con un 🔒 y al pulsarlo se abre la información del plan.

### Acciones en los mensajes (pasa el ratón por encima)
- En las respuestas de la IA: 📋 copiar · 🔄 regenerar (solo la última) · 👍 / 👎 valorar · 🔊 escuchar.
- En tus mensajes: 📋 copiar · ✏️ **editar**. Al editar, se borra todo lo que venía después y la IA responde de nuevo.
- En los bloques de código: botón **Copiar código** y etiqueta con el lenguaje.

### Archivos
- Pulsa 📎, **arrastra** un archivo al chat o **pega** una imagen con Ctrl+V.
- Tipos permitidos: JPG, PNG, GIF, WEBP, PDF, TXT, MD y CSV. Máximo **10 MB**, un archivo por mensaje.
- La IA "ve" las imágenes y lee el texto de PDFs y documentos.

### Voz
- 🎤 **Dictar:** pulsa el micrófono, habla y vuelve a pulsarlo para parar. Funciona mejor en Chrome y Edge. En otros navegadores se graba el audio y se transcribe en el servidor.
- 🔊 **Escuchar:** lee la respuesta en voz alta; vuelve a pulsarlo para parar.

### Gestionar conversaciones
En los tres puntos (⋯) de cada chat de la barra lateral: **Renombrar**, **Exportar** (TXT, PDF o copiar) y **Eliminar**.

### Perfil y configuración
Pulsa tu nombre (abajo a la izquierda):
- **Perfil:** foto, nombre, bio (máx. 200 caracteres), intereses y animal favorito. **La IA usa estos datos para personalizar sus respuestas**: si pones que te gusta el fútbol, puede usar ejemplos de fútbol.
- **Preferencias:** idioma (12 disponibles), tema (Claro / Oscuro / Sistema) y modelo por defecto.
- **Tu plan:** tu plan actual y, si eres MAX, tu uso diario de ULTRA.

### Atajos de teclado
| Atajo | Acción |
|---|---|
| `Ctrl + Shift + N` | Nueva conversación |
| `Ctrl + Shift + S` | Mostrar/ocultar la barra lateral |
| `Ctrl + /` | Ir al cuadro de texto |
| `Esc` | Cerrar ventanas / cancelar edición |

(En Mac, `Cmd` en lugar de `Ctrl`.)

---

## 12 bis. PedusCode: el agente de programación

**PedusCode** es un equipo de hasta 10 IAs que programa por ti. Es exclusivo del **Plan MAX** (y de admin/owner): **3 ejecuciones al día** por persona (el owner no tiene límite). Se renuevan a las 00:00 UTC.

### Antes de usarlo por primera vez (solo el dueño de la web)

1. Vuelve a ejecutar **todo** `supabase/schema.sql` en Supabase → **SQL Editor** → *Run*. Es seguro repetirlo: añade las columnas `daily_code_runs` y `last_code_reset` y las funciones `consume_code_run` / `refund_code_run` sin borrar nada. Si no lo haces, PedusCode avisará con *«Falta actualizar la base de datos»*.
2. No hace falta ninguna variable nueva: los valores por defecto ya funcionan con el plan gratuito de Groq. Si quieres cambiar algo, mira el bloque **PedusCode** de `backend/.env.example` (por ejemplo `PEDUSCODE_DAILY_LIMIT`).

### Cómo se usa

PedusCode es una **terminal**: una ventana oscura donde escribes al lado del símbolo `>` y pulsas `Enter`. Lo que empieza por `/` es un **comando**; cualquier otra cosa es una **tarea** para las IAs.

1. En la barra lateral pulsa **💻 PedusCode**. Verás la bienvenida y tres botones rápidos: `/carpeta`, `/nuevo` y `/ayuda`.
2. **Abre tu carpeta:** escribe `/carpeta` (o pulsa el botón, o **arrastra la carpeta** desde el explorador de archivos hasta la terminal) y elige la carpeta de tu proyecto, por ejemplo `Documentos/mi-juego`. El navegador te pedirá permiso para **ver y editar** esa carpeta: acéptalo. Abajo a la derecha verás `📁 mi-juego · N archivos`. Si vas a empezar de cero, escribe `/nuevo`.
   - Solo funciona con **Chrome o Edge en un ordenador**. En móvil, Safari o Firefox recibirás los archivos en un ZIP.
   - Por seguridad, no se aceptan carpetas del sistema (`C:\Windows`, `Program Files`…), discos enteros ni tu carpeta de usuario completa.
   - Los archivos con contraseñas o claves (`.env`, `.pem`, `id_rsa`…) y carpetas como `node_modules` o `.git` **nunca** se envían a la IA. Con `/archivos` ves exactamente qué se va a leer.
3. **Escribe la tarea** (o pulsa el ejemplo de «Prueba:») y pulsa `Enter`. `Shift + Enter` hace un salto de línea. Si no habías abierto ninguna carpeta, PedusCode te preguntará dónde trabajar.
4. **El equipo trabaja:** aparece el plan del **organizador** y una línea por agente (🎨 diseño, 🧠 lógica, 📝 documentación…) con su estado: `○` en cola, `●` parpadeando mientras escribe, *Esperando turno* y `✓` listo, más los archivos que va entregando. Abajo verás *«Escribiendo código · 2/5 archivos (48 s · Esc para cancelar)»*. Con el plan gratuito de Groq suele tardar **1–3 minutos**. Para cancelar, pulsa `Esc` dos veces (o `Ctrl + C` dos veces).
5. **Revisa y guarda:** sale la lista de archivos con **Nuevo** o **Modificado** y las líneas `+`/`−`. Pulsa un archivo para ver los cambios en verde y rojo con números de línea, y `[x]` / `[ ]` para marcar o desmarcar. Después aparece la pregunta **«¿Guardar N archivo(s) en mi-juego?»**: muévete con `↑ ↓` (o pulsa `1`, `2`, `3`) y confirma con `Enter`.
   - **Sí, guardar en la carpeta:** se escriben directamente, sin descargar nada.
   - **Descargar ZIP:** te da los archivos marcados en un `.zip`.
   - **Ahora no:** podrás hacerlo luego con `/guardar` o `/zip`.
   - ⚠️ *Incompleto* o *Mucho más corto que el original*: vienen **desmarcados**; revísalos antes de guardarlos.
   - ⚠️ *Script*: revisa los `.sh`, `.bat` o `.ps1` antes de ejecutarlos.
   - Si mientras tanto has cambiado algún archivo, PedusCode te avisará antes de sobrescribirlo.
   - `/deshacer` devuelve los archivos a como estaban y borra los que creó PedusCode.

**Comandos y atajos:**

| Comando | Qué hace |
|---|---|
| `/carpeta` | Abrir una carpeta (o arrástrala) |
| `/nuevo` | Proyecto nuevo (ZIP) |
| `/archivos` | Ver los archivos que leerá la IA |
| `/releer` | Volver a leer la carpeta |
| `/cerrar` | Cerrar la carpeta |
| `/guardar` · `/zip` | Guardar en la carpeta · descargar ZIP |
| `/deshacer` | Deshacer el último guardado |
| `/uso` | Ver cuántas ejecuciones te quedan hoy |
| `/limpiar` | Limpiar la pantalla (`Ctrl + L`) |
| `/ayuda` | Ver todos los comandos |

Al escribir `/` aparece una lista de comandos: `↑ ↓` para elegir y `Tab` para completar. Con `↑ ↓` en el cuadro vacío recuperas lo que escribiste antes. Los comandos también aceptan nombres en inglés (`/open`, `/save`, `/undo`, `/help`…).

> 💡 **Consejos:** describe la tarea con detalle («un juego de la serpiente con récord guardado y botón de pausa»), elige la carpeta concreta del proyecto (no `Documentos` entero) y, si el resultado no te convence, escribe otra tarea pidiendo los ajustes: PedusCode vuelve a leer la carpeta antes de cada ejecución.

---

## 12 ter. Modo pensar, esfuerzo y skills

### Antes de usarlo por primera vez (solo el dueño de la web)

Vuelve a ejecutar **todo** `supabase/schema.sql` en Supabase → **SQL Editor** → *Run* (es seguro repetirlo, no borra nada). Añade la tabla `skills`, las columnas del razonamiento en `messages` y el contador diario de UltraMAX. Si no lo haces, el chat sigue funcionando pero las skills avisarán con *«Falta actualizar la base de datos»* y el razonamiento no se guardará.

### Modo pensar

Junto al micrófono verás el botón **🧠 Medio**:

- **Clic en el botón:** activa o desactiva el modo pensar. Desactivado pone **Pensar** y la IA contesta directamente.
- **Clic en la flecha ⌄:** abre el menú con el interruptor y los **5 niveles de esfuerzo**: **Bajo**, **Medio**, **Alto**, **Ultra** 👑 y **UltraMAX** 👑.

Cuando envías un mensaje con el modo pensar activado aparece un recuadro **«Pensando… 5 s»** donde ves en directo cómo razona la IA. Cuando empieza a escribir la respuesta, el recuadro se pliega y pone **«Pensó durante 12 s»**: pulsa encima para volver a verlo.

- **Ultra** usa el modelo más potente y le pide comprobar cada paso. Ideal para problemas de matemáticas, física o código.
- **UltraMAX** trabaja en tres fases que ves dentro del recuadro: 📝 **Borrador**, 🔍 **Revisión crítica** (otro modelo busca errores) y ✨ **Respuesta final** (la versión corregida). Tarda más (30 s – 2 min) y hay **10 al día** por persona con Plan MAX.

### Skills (Plan MAX)

Una **skill** es como darle a PedusGPT un «manual» para un tipo de tarea: por ejemplo *Profe de mates* («explica cada paso y propón un ejercicio al final») o *Corrector de redacción*.

1. Pulsa el botón **🧩** del cuadro de mensaje → **Gestionar skills** → **Nueva skill**.
2. Rellena el **nombre**, un **emoji**, **cuándo usarla** (la IA lee esto para decidir si la usa sola) y las **instrucciones**. Puedes añadir hasta 10 **archivos de referencia** de texto (apuntes, ejemplos…) o cargar un `SKILL.md` que ya tengas.
3. Guarda. A partir de ahí:
   - Con **«Elegir automáticamente»** activado (punto verde en 🧩), la IA usa las skills que encajan con cada mensaje.
   - También puedes elegirlas tú (hasta 3) en el menú 🧩 o escribiendo **`/`** y el nombre (por ejemplo `/profe-mates`) y pulsando `Enter`.
   - En la respuesta verás qué skills se han usado (🧩 📐 Profe de mates).

**Importar de GitHub:** en *Gestionar skills* → **Importar de GitHub**, pega `anthropics/skills` o el enlace de un repositorio o carpeta pública, pulsa **Buscar**, marca las que quieras e **Importar**. Si una ya existía, se actualiza. GitHub permite 60 búsquedas por hora sin token; si lo necesitas, crea un token sin permisos en GitHub → *Settings → Developer settings → Personal access tokens* y ponlo en la variable `GITHUB_TOKEN` de Render.

---

## 12 quater. Búsqueda web

### Antes de usarla por primera vez (solo el dueño de la web)

1. Vuelve a ejecutar **todo** `supabase/schema.sql` en Supabase → **SQL Editor** → *Run* (es seguro repetirlo).
2. (Recomendado) En Render → tu servicio → **Environment**, añade `LANGSEARCH_API_KEY` (apartado 4 bis). Sin ninguna clave también funciona, con DuckDuckGo y Wikipedia.
3. Abre `https://TU-APP.onrender.com/diagnostico`: el apartado **busqueda_web** te dice qué buscadores están activos y en qué orden.

### Cómo funciona para los usuarios

PedusGPT **busca en internet en todas las respuestas** (`WEB_SEARCH_MODE=always`), para que la información esté siempre actualizada y con fuentes. Solo no busca cuando:

- El mensaje es un saludo o un agradecimiento (*«¡Hola!»*, *«gracias»*, *«ok»*).
- El usuario pide que no busque: *«sin buscar»*, *«no busques en internet»*, *«don't search»*… (funciona en los 12 idiomas).
- El usuario apaga el botón **🌐 Web** del cuadro de escribir (se queda guardado en su navegador).
- La búsqueda sería sobre algo inapropiado para menores (se bloquea siempre, igual que las webs para adultos en los resultados).

Lo que ve el usuario:

- **🌐 Buscando en la web…** con lo que está buscando.
- Números **[1] [2]** en el texto: al pulsarlos se abre la fuente.
- Debajo, las **Fuentes** (web y título), que se abren en una pestaña nueva.

**Límites:** las búsquedas con buscadores gratuitos (LangSearch, DuckDuckGo, Wikipedia) son **ilimitadas**. Si además configuras Tavily o Exa, cada persona tiene **30 búsquedas "completas" al día** con ellos (se reinician a las 00:00 UTC); al acabarse, PedusGPT avisa una vez y sigue buscando con los gratuitos. El owner no tiene límite. Cada uno lo ve en **Ajustes → Tu plan**.

Si prefieres el comportamiento antiguo (buscar solo cuando la pregunta lo necesita), pon `WEB_SEARCH_MODE=auto`.

---

## 12 quinquies. Sugerencias y bugs

### Antes de usarlo por primera vez (solo el dueño de la web)

Vuelve a ejecutar **todo** `supabase/schema.sql` (crea la tabla `feedback`). En `/diagnostico`, el apartado **sugerencias** debe salir en verde.

### Para los usuarios

En la barra lateral, **💡 Sugerencias y bugs**:

1. Elige el tipo: **Sugerencia**, **Bug / fallo** u **Otro**.
2. Escribe un título y una descripción (para un bug: qué pasó, qué esperabas y cómo repetirlo).
3. Deja marcada la casilla de datos técnicos (navegador, idioma, tema, modelo; nada personal) para ayudar a arreglarlo.
4. **Enviar**. En **Mis envíos** se ve el estado (*Nuevo, En revisión, Planeado, Hecho, Descartado*) y la respuesta del equipo.

Cada persona puede enviar **5 al día** (`FEEDBACK_DAILY_LIMIT`), para evitar spam.

### Para admin y owner

En el **panel de administración 🛡️** pulsa **📥 Sugerencias** (el número rojo son las nuevas):

- Filtra por estado y por tipo.
- Cambia el estado con el desplegable.
- **Responder**: escribe una nota que verá quien lo envió (si estaba *Nuevo*, pasa a *En revisión*).
- **Eliminar** para borrar spam.

---

## 12 sexies. Novedades: varias imágenes, clave de respaldo, Labs y PedusCode v2

**Qué tienes que hacer tú (una sola vez):**

1. **Supabase → SQL Editor:** abre `supabase/schema.sql`, copia TODO, pégalo y pulsa **Run**. Añade la columna `files` para guardar varios adjuntos por mensaje (se puede ejecutar las veces que quieras, no borra nada).
2. **Clave de respaldo de Groq:** entra en <https://console.groq.com/keys> con **otra cuenta** (por ejemplo, otro correo), crea una clave y en **Render → tu servicio → Environment** añade:
   - `GROQ_API_KEY_2` = la clave nueva.
   Pulsa **Save changes**. Cuando la primera clave llegue al límite, PedusGPT pasará a la segunda sin que el usuario note nada. Puedes añadir hasta `GROQ_API_KEY_5`.
3. **Modelos Labs:** solo necesitan la `NVIDIA_API_KEY` que ya configuraste. Aparecen en el selector de modelos (sección 🧪 LABS) únicamente para admin y owner.
4. Render instala **Pillow** solo al desplegar (está en `requirements.txt`). En local: `pip install -r requirements.txt`.

**Cómo comprobarlo:**

- Envía un mensaje con 2 o 3 fotos: verás «Mirando las imágenes (3)…» y la respuesta hablará de todas.
- En local (`python main.py`), abre <http://localhost:8000/api/v1/diagnostico> y busca la línea «Claves de Groq» (en producción esta página está desactivada por seguridad).
- En PedusCode, elige **UltraMAX** debajo del prompt y pide una web pequeña: verás la búsqueda web, el equipo de agentes con barras de progreso y el revisor final.

---

## 12 septies. Novedades v3: terminal flotante, PedusNotes, moderación, vista previa y avisos

### ⚠️ Antes de nada: actualiza la base de datos

1. Entra en **Supabase → SQL Editor → New query**.
2. Copia **todo** el archivo `supabase/schema.sql`, pégalo y pulsa **Run**. Se puede ejecutar las veces que quieras: solo crea lo que falta (tablas de PedusNotes, avisos y moderación).
3. Si Supabase dice "Success. No rows returned", ya está.

> Si te saltas este paso, PedusNotes y los avisos mostrarán el error "Falta actualizar la base de datos".

### 🪟 PedusCode en ventana flotante

1. Abre **PedusCode** (barra lateral, Plan MAX).
2. Pulsa **⧉ Flotante** arriba a la derecha (o escribe `/flotante`).
3. Se abre una ventana aparte que **se queda siempre encima**, aunque cambies de programa. Puedes moverla y cambiar su tamaño. Para devolverla a la página, pulsa **Acoplar** o ciérrala.
4. Prueba los comandos: `ls`, `cd src`, `cat index.html`, `tree`, `pedusfetch`, `history`. Pulsa **Tab** para autocompletar y **Ctrl+R** para buscar en el historial. Cambia el aspecto con `/tema` o el botón 🎨 (Dracula, Matrix, Ámbar, CRT…).

> Funciona con ventana "siempre encima" en **Chrome y Edge** de ordenador. En Firefox y Safari se abre una ventana normal. Si no se abre nada, permite las ventanas emergentes para tu web.

### 📒 PedusNotes: tu profe particular

1. Pulsa **PedusNotes** en la barra lateral (debajo de PedusCode).
2. **Nuevo cuaderno** → ponle un título (por ejemplo "Biología — Tema 3").
3. **Añadir fuente**: sube un PDF o TXT, pega texto de tus apuntes, o pega la dirección de una página web.
4. Elige una pestaña: **Tutor** (preguntas), **Resumen**, **Test**, **Tarjetas** o **Preguntas** (abiertas con nota).
5. Arriba a la derecha ves cuántas acciones te quedan hoy (25 en el plan gratis; se reinician a las 00:00 UTC).

> Los PDF escaneados (fotos) no tienen texto: copia y pega el texto a mano.

### 🛡️ Moderación automática

No tienes que hacer nada: viene activada. Funciona así:

- Pregunta delicada → **aviso** al alumno.
- Pregunta peligrosa (armas, drogas, hackeo...) → **se borra el mensaje** y suma puntos.
- **3 puntos en 30 días** → la cuenta se suspende sola. El abuso de menores suspende al instante.
- Si alguien habla de hacerse daño **no se le castiga**: se le muestran el **024** y la **Fundación ANAR (900 20 20 10)**.

Como admin, abre **Admin → 🛡️ Moderación** para ver lo ocurrido, marcarlo como revisado y probar el filtro con cualquier frase. Si un baneo automático fue un error, quita la suspensión desde la lista de usuarios. Para desactivarlo todo: `MODERATION_ENABLED=false` en Render.

### 👀 Vista previa del código

Cuando la IA escribe código HTML, SVG, CSS o JavaScript, aparece el botón **Vista previa** encima del bloque. Se abre una ventana con la página funcionando, botones de ordenador/tablet/móvil, consola y descarga. El código se ejecuta aislado y no puede tocar la cuenta.

### 📣 Avisos y actualizaciones

1. **Admin → 📣 Avisos → + Nuevo**.
2. Elige **Aviso** (cualquier admin) o **Actualización** (solo el owner).
3. En una actualización escribe la versión (por ejemplo `3.0`) y añade **novedades**: emoji, título, texto y el botón "Probar" (abrir PedusNotes, PedusCode, un modelo, ajustes, un enlace…).
4. Deja marcada la casilla **Publicar ya** y pulsa **Publicar**. Todos los usuarios lo verán al entrar; cada uno solo lo ve una vez.

### 🔁 Proveedores de respaldo gratis (opcional)

Si Groq, Mistral y NVIDIA se saturan, PedusGPT puede usar estos de reserva. Añade en Render solo los que quieras:

| Proveedor | Cómo conseguir la clave | Variable en Render |
|---|---|---|
| **Google Gemini** | aistudio.google.com → **Get API key** → **Create API key** | `GEMINI_API_KEY` |
| **Cloudflare Workers AI** | dash.cloudflare.com → **AI → Workers AI → Use REST API** → crea un token. El **Account ID** sale en la misma página | `CLOUDFLARE_API_TOKEN` y `CLOUDFLARE_ACCOUNT_ID` |
| **OpenRouter** | openrouter.ai → **Keys → Create key** | `OPENROUTER_API_KEY` |
| **GitHub Models** | github.com → **Settings → Developer settings → Fine-grained tokens** → permiso **Models: read** | `GITHUB_MODELS_TOKEN` |

> No hace falta tarjeta en ninguno. Ojo: en el plan gratis de Gemini y en algunos modelos de OpenRouter tus mensajes pueden usarse para entrenar. Por eso solo se usan como último recurso.

## 13. Guía del administrador

### Los roles

| Rol | PRO ULTRA | Panel admin | Puede asignar | Quién lo da |
|---|---|---|---|---|
| **Usuario** | ❌ | ❌ | — | Rol por defecto al registrarse |
| **MAX 👑** | 30/día | ❌ | — | Admin u Owner |
| **Admin 🛡️** | 30/día | ✅ | Usuario, MAX | Solo el Owner |
| **Owner ⚡** | Ilimitado | ✅ | Usuario, MAX, Admin | Automático por `OWNER_EMAIL` |

**Reglas de seguridad** (se comprueban en el servidor, no solo en la pantalla):
- Nadie puede modificar al Owner ni asignar el rol Owner.
- Un Admin no puede tocar a otros Admins.
- Nadie puede modificarse a sí mismo desde el panel.
- El contador de PRO ULTRA se reinicia cada día a las **00:00 UTC** (las 01:00 en España en invierno y las 02:00 en verano).

### El panel de administración
Pulsa el escudo 🛡️ de la barra lateral:

- **Estadísticas:** usuarios totales, activos hoy, conversaciones, mensajes, usuarios MAX y baneados.
- **Buscador y filtros:** por nombre o email, por rol y por estado.
- **Cambiar rol:** con el desplegable de la columna *Rol* (te pedirá confirmación).
- **Banear ⛔:** puedes escribir un motivo (opcional). El usuario verá una pantalla de *"Tu cuenta ha sido suspendida"* con ese motivo y no podrá usar nada.
- **Desbanear ✅:** le devuelve el acceso.
- **Resetear límite 🔄:** pone a 0 su contador de PRO ULTRA del día.
- **Ver conversaciones 🕘:** muestra **solo los títulos**. El contenido nunca se muestra, por privacidad.

### Dar el Plan MAX a alguien (flujo típico)
1. El usuario pulsa **Solicitar acceso** en la tarjeta del Plan MAX → se abre su programa de correo con un email ya escrito dirigido a tu `CONTACT_EMAIL`.
2. Tú lo lees y decides.
3. En el panel, busca su email y cambia su rol a **MAX**.
4. La próxima vez que abra la app verá *"Ya tienes el Plan MAX 🎉"* y su barra de uso.

### Gestionar desde Supabase (plan B)
Si algún día no puedes entrar al panel, en Supabase → **SQL Editor** puedes ejecutar:

```sql
-- Ver todos los usuarios
select email, display_name, role, is_banned, created_at from profiles order by created_at desc;

-- Dar Plan MAX
update profiles set role = 'max' where email = 'alumno@ejemplo.com';

-- Nombrar admin
update profiles set role = 'admin' where email = 'profe@ejemplo.com';

-- Banear con motivo
update profiles set is_banned = true, ban_reason = 'Uso inadecuado' where email = 'alguien@ejemplo.com';

-- Desbanear
update profiles set is_banned = false, ban_reason = null where email = 'alguien@ejemplo.com';

-- Reiniciar el contador de ULTRA de todos
select reset_daily_405b_requests();
```

(Desde el SQL Editor sí se pueden cambiar las columnas protegidas, porque ahí entras como administrador de la base de datos.)

---

## 14. Personalizar PedusGPT

Después de cada cambio: si estás en local con `--reload`, recarga el navegador; para publicarlo, mira el paso 15.

### 🎨 Logo
Sustituye `frontend/assets/logo.png` por tu imagen (cuadrada, PNG, 512×512 recomendado). También se usa como favicon.

### 🌈 Colores
Están en `frontend/css/themes.css`, en variables al principio del archivo:
```css
:root {            /* Tema claro */
  --bg-main: #F5F5F0;
  --accent: #2D2D2D;
  ...
}
[data-theme="dark"] {   /* Tema oscuro */
  --bg-main: #1A1A1A;
  ...
}
```
Cambia los códigos de color y listo.

### 🧠 Personalidad de la IA (system prompt)
Está en `backend/utils/system_prompts.py`, en la función `build_system_prompt`. Ahí se define cómo habla PedusGPT (cercano, sin "bro" ni "crack", responde en el idioma del usuario, etc.) y cómo usa el perfil del usuario. Edítalo con cuidado y conserva las reglas de seguridad para menores.

### 🔢 Límite diario de ULTRA
Cambia la variable `ULTRA_DAILY_LIMIT` en Render (**Environment**) y guarda: el servicio se reinicia solo. No hace falta tocar código.

### 🤖 Cambiar los modelos
Variables `GROQ_MODEL_BASIC`, `GROQ_MODEL_PRO`, `GROQ_MODEL_ULTRA` y `GROQ_MODEL_TITLE`: son listas separadas por comas, y se usa el primer modelo que funcione. Un nombre sin prefijo es de Groq; con `mistral:` delante, de Mistral; con `nvidia:` delante, de NVIDIA NIM. Ejemplo (PRO ULTRA solo con Groq):
```
GROQ_MODEL_ULTRA=openai/gpt-oss-120b,qwen/qwen3.8-27b
```
Si no defines estas variables se usan las cadenas recomendadas (mixtas NVIDIA + Mistral + Groq).

### 🌐 Búsqueda web
- `WEB_SEARCH_MODE`: `always` (en todas las respuestas, por defecto) o `auto` (solo cuando hace falta).
- `WEB_SEARCH_ENGINES`: orden de los buscadores (`langsearch,tavily,exa,duckduckgo,wikipedia`).
- `WEB_SEARCH_DAILY_LIMIT`: búsquedas con Tavily/Exa por persona y día (30).
- Para apagarla del todo, `WEB_SEARCH_ENABLED=false`.
Para desactivar el análisis de imágenes, deja `GROQ_VISION_MODEL` vacío.

### 🌍 Textos e idiomas
Todos los textos de la interfaz están en `frontend/js/i18n.js`, agrupados por idioma (`es`, `en`, `fr`…). Si cambias un texto en español, cámbialo también en los demás idiomas.

### 💡 Las 4 sugerencias de la pantalla de inicio
Son las claves `sugg_*` en `i18n.js` (por ejemplo `sugg_explain_prompt`).

---

## 15. Actualizar la web después de hacer cambios

Con Git:
```bash
cd ruta/a/pedusia
git add .
git commit -m "Describe aquí tu cambio"
git push
```

Render detecta el `push` y **vuelve a desplegar solo** en 2–3 minutos (`autoDeploy: true` en `render.yaml`). Puedes seguirlo en la pestaña **Events** o **Logs**.

> 💡 Si cambias `supabase/schema.sql`, vuelve a ejecutarlo en el SQL Editor de Supabase: GitHub y Render no tocan la base de datos.

> 🧹 Si después de actualizar ves la versión vieja, fuerza la recarga con **Ctrl + F5** (Cmd + Shift + R en Mac).

---

## 16. Límites de los planes gratuitos

Son aproximados y pueden cambiar; consulta la web de cada servicio.

| Servicio | Límite gratuito | ¿Qué pasa si lo superas? |
|---|---|---|
| **Groq** | Límites por minuto y por día para cada modelo (míralos en *Settings → Limits*) | PedusGPT muestra *"Vas demasiado rápido"* y se recupera solo |
| **Supabase** | 500 MB de base de datos, 1 GB de archivos, 50.000 usuarios activos/mes, 2 proyectos | Te avisa; puedes borrar datos antiguos o pasar a pago |
| **Supabase** | Se pausa tras 7 días sin actividad | PedusGPT lo evita con el ping de `/health` |
| **Supabase (email)** | ~2 emails por hora con el servidor de serie | El registro ya no envía correos (`REGISTER_MODE=direct`); para recuperar contraseñas, configura un SMTP gratuito (paso 5.4) |
| **Render** | 750 h/mes, 512 MB de RAM, se duerme a los 15 min | UptimeRobot lo mantiene despierto |
| **UptimeRobot** | 50 monitores, intervalo mínimo de 5 min | Te sobra |
| **Mistral (Experiment)** | ~1 petición/s y ~20.000 tokens/min por modelo | PedusGPT pasa al siguiente modelo de la cadena |
| **NVIDIA NIM** | ~40 peticiones/min por modelo; clave válida 6 meses; solo desarrollo/pruebas | Se pasa a Mistral y Groq |
| **LangSearch** | Cupo diario gratuito (se reinicia cada día) | Se usa el siguiente buscador (Tavily, Exa, DuckDuckGo, Wikipedia) |
| **Tavily** | 1.000 búsquedas al mes | Se usa el siguiente buscador |
| **Exa** | Crédito gratuito al registrarte + crédito mensual | Se usa el siguiente buscador |
| **DuckDuckGo / Wikipedia** | Sin clave; uso razonable | Si todo falla, la IA responde con lo que sabe y avisa |
| **Groq (PedusCode)** | ~8.000 tokens por minuto y 200.000 por día en cada modelo | PedusCode espera su turno automáticamente (por eso tarda 1–3 min); si se agota el cupo diario, muestra un error y no gasta la ejecución si el organizador no llegó a trabajar |

**Para cuidar el espacio:** los archivos subidos ocupan Storage. Puedes revisarlos en Supabase → **Storage → uploads** y borrar los antiguos.

---

## 17. Solución de problemas

### En la pantalla de login

| Síntoma | Causa | Solución |
|---|---|---|
| *"El servidor aún no está configurado"* | Faltan variables de entorno | Revisa `.env` (local) o **Environment** (Render). Los logs dicen cuáles faltan. |
| *"Confirma tu email antes de iniciar sesión"* | No has pulsado el enlace del correo | Revisa la bandeja de spam, o desactiva *Confirm email* para probar |
| *"Ups, algo salió mal"* o *"No se pudo enviar el correo de confirmación"* al registrarse | El correo de serie de Supabase solo envía ~2 emails/hora | Usa `REGISTER_MODE=direct` (por defecto) y redespliega; o configura un SMTP propio (paso 5.4) |
| *"No se pudo crear la cuenta"* al registrarse | `SUPABASE_SERVICE_KEY` incorrecta o falta ejecutar `schema.sql` | Mira `/diagnostico` → *registro_y_google* y *supabase_auth* |
| *"Ahora mismo no se admiten registros nuevos"* | Registros desactivados en Supabase | **Authentication → Sign In / Providers → Allow new users to sign up** |
| No llegan los emails de recuperación | Límite del correo de serie de Supabase | Espera una hora o configura un SMTP propio (paso 5.4) |
| No aparece el botón de Google | Google no está activado en Supabase | Sigue el paso 6 completo; tras activarlo, espera 5 min y recarga |
| Google te devuelve a `localhost` | La *Site URL* sigue siendo la local | Paso 10 |
| Error `redirect_uri_mismatch` de Google | La URI en Google Cloud no coincide | Debe ser exactamente `https://TU-PROYECTO.supabase.co/auth/v1/callback` |
| Google dice *"Access blocked"* | La app está en modo Testing | Añádete como *Test user* o pulsa **Publish app** |

### En el chat

| Síntoma | Causa | Solución |
|---|---|---|
| *"Ups, algo salió mal"* al enviar | Clave de Groq incorrecta o modelo no disponible | Revisa `GROQ_API_KEY`; mira los logs (Render → Logs) |
| *"Vas demasiado rápido"* | Límite de Groq o de PedusGPT | Espera un minuto |
| *"Has alcanzado tu límite de 30 mensajes…"* | Límite diario de ULTRA | Usa PRO o espera a las 00:00 UTC (o un admin te lo resetea) |
| *"Necesitas el Plan MAX"* | Eres usuario normal | Solicita acceso o pide a un admin que te dé MAX |
| No se suben archivos | Faltan los buckets | Vuelve a ejecutar `schema.sql` y comprueba **Storage** |
| *"Error al cargar datos"* | No se ha ejecutado `schema.sql`, o la *secret key* es incorrecta | Paso 5.2 y revisa `SUPABASE_SERVICE_KEY` |
| `permission denied for table profiles` (o error 503 al entrar) | Desde 2026 Supabase ya no da permisos automáticos a las tablas nuevas | Ejecuta de nuevo el `schema.sql` actual, que ya incluye los `grant` necesarios |
| *"Invalid API key"* o *"Invalid JWT"* en los logs | Clave mal copiada (espacios, cortada) o de otro proyecto | Cópiala de nuevo desde **API Keys** |
| El micrófono no hace nada | Falta HTTPS o permiso | En Render ya hay HTTPS; acepta el permiso del navegador (icono 🔒 de la barra de direcciones) |
| La lectura en voz alta suena con acento raro | Tu sistema no tiene esa voz instalada | Instala voces en la configuración de idioma del sistema |
| La primera carga tarda casi un minuto | Render estaba dormido | Configura UptimeRobot (paso 11) |

### En PedusCode

| Problema | Solución |
|---|---|
| *«Falta actualizar la base de datos»* | Vuelve a ejecutar todo `supabase/schema.sql` en Supabase |
| `/carpeta` no hace nada o sale *«Tu navegador no permite abrir carpetas»* | Usa Chrome o Edge en un ordenador (y la web con `https://`). Mientras tanto, usa `/nuevo` (ZIP) |
| Tras actualizar la web, PedusCode se ve como antes o algún botón no responde | Recarga una vez con `Ctrl + Shift + R` (en Mac `Cmd + Shift + R`). A partir de ahora cada versión nueva se descarga sola |
| *«Carpeta no permitida»* | Has elegido una carpeta del sistema o tu carpeta de usuario entera. Elige la carpeta concreta del proyecto |
| *«La carpeta tiene demasiados archivos»* | Elige una subcarpeta más concreta (las dependencias como `node_modules` ya se ignoran solas) |
| Se queda mucho rato en *«Esperando turno»* | Es normal en el plan gratuito de Groq (8.000 tokens/min por modelo). Si pasas al plan Developer, sube `GROQ_TPM_LIMIT` en Render |
| Un archivo sale como *Incompleto* | El agente se quedó sin espacio. Pide una tarea más pequeña o divide el trabajo en varias ejecuciones |
| *«Has usado todas tus ejecuciones de hoy»* | Son 3 al día; se renuevan a las 00:00 UTC. El owner puede reiniciar el contador desde el panel de admin (*Resetear límite*) |

### En Render

| Síntoma | Solución |
|---|---|
| El *build* falla en `pip install` | Comprueba que `PYTHON_VERSION=3.12.7` está en Environment |
| `ModuleNotFoundError: No module named 'main'` | El *Start Command* debe empezar por `cd backend &&` |
| *"Deploy failed – health check"* | Mira los logs: casi siempre es una variable mal escrita |
| La web va bien pero ves cambios antiguos | Ctrl + F5, o comprueba en **Events** que el último deploy terminó |

### Avisos en la consola del navegador que puedes ignorar
- `Connecting to '...js.map' violates the following Content Security Policy...` o `DevTools failed to load source map`: son los *source maps*, unos archivos que solo pide la consola de desarrollador (F12) para depurar librerías. No afectan a la app. Desde la versión actual ya no aparece.

### Cómo leer los logs
- **Local:** en la terminal donde corre `uvicorn`.
- **Render:** servicio → **Logs**. Busca líneas con `ERROR` o `WARNING`.
- **Navegador:** pulsa **F12 → Console** para ver errores de la parte web.

---

## 18. Seguridad y buenas prácticas

- 🔒 **Nunca** compartas ni subas a GitHub `GROQ_API_KEY` ni `SUPABASE_SERVICE_KEY`. Si se filtran, crea claves nuevas (en Groq y en Supabase → API Keys) y borra las viejas.
- 🔒 La **publishable key** sí puede verse en el navegador: es normal y está protegida por las políticas RLS.
- 🔒 Mantén el repositorio de GitHub **privado** si puedes.
- 👤 Usa una contraseña fuerte y activa la verificación en dos pasos (2FA) en GitHub, Supabase, Render y Groq.
- 🧒 **Usuarios menores de edad:** PedusGPT está pensado para estudiantes de 14 a 17 años. En España, la edad mínima para dar consentimiento sobre tus propios datos es 14 años. Es muy recomendable publicar una **política de privacidad** sencilla que explique qué datos guardas (email, nombre, conversaciones, archivos), para qué y cómo pedir que se borren. Si la usas en un centro educativo, coordínalo con el centro. (Esto es orientativo, no asesoramiento legal.)
- 🗑️ Si un usuario pide borrar su cuenta: Supabase → **Authentication → Users** → busca su email → **Delete user**. Su perfil, conversaciones y mensajes se borran en cascada. Sus archivos de Storage no se borran solos: búscalos en **Storage → uploads** y **avatars**, en la carpeta con su ID de usuario.
- 💾 **Copias de seguridad:** el plan gratuito de Supabase no guarda copias que puedas descargar. Cada cierto tiempo, en **Table Editor** puedes exportar las tablas a CSV.

---

## 19. Glosario

| Término | Significado |
|---|---|
| **API** | Forma en que dos programas se hablan (tu web ↔ tu servidor ↔ Groq). |
| **API key / clave** | Contraseña que identifica a tu aplicación ante un servicio. |
| **Backend** | La parte que corre en el servidor (Python/FastAPI). |
| **Frontend** | La parte que ve el usuario en el navegador (HTML/CSS/JS). |
| **Deploy / desplegar** | Publicar una versión nueva en internet. |
| **Variable de entorno** | Configuración (como las claves) que se da al servidor sin escribirla en el código. |
| **`.env`** | Archivo con tus variables de entorno en local. Secreto. |
| **RLS** | Row Level Security: reglas de la base de datos para que cada usuario solo vea lo suyo. |
| **JWT / token** | "Pase" temporal que demuestra que has iniciado sesión. |
| **OAuth** | Sistema para entrar con otra cuenta (Google). |
| **SSE / streaming** | Técnica para que la respuesta llegue palabra a palabra. |
| **Bucket** | "Carpeta" de archivos en Supabase Storage. |
| **Repositorio (repo)** | Carpeta de tu proyecto guardada en GitHub. |
| **Commit / push** | Guardar un cambio con Git / subirlo a GitHub. |
| **Entorno virtual (venv)** | Carpeta aislada con las librerías de Python del proyecto. |
| **Cold start** | Lo que tarda Render en "despertar" un servicio dormido. |
| **UTC** | Hora universal; España va 1 hora por delante en invierno y 2 en verano. |

---

## 20. Lista de comprobación final

**Configuración**
- [ ] Clave de Groq creada y guardada
- [ ] (Opcional) Claves de Mistral, Tavily y Exa
- [ ] Proyecto de Supabase creado
- [ ] `schema.sql` ejecutado sin errores
- [ ] Tablas y buckets visibles en Supabase
- [ ] Publishable key y secret key copiadas
- [ ] (Opcional) Google OAuth configurado y app publicada
- [ ] (Recomendado) SMTP propio configurado

**Local**
- [ ] `.env` relleno
- [ ] `uvicorn` arranca sin avisos
- [ ] Me registro con `OWNER_EMAIL` y aparece **Owner ⚡**
- [ ] El chat responde en streaming

**Publicación**
- [ ] Código en GitHub **sin** el `.env`
- [ ] Servicio desplegado en Render con todas las variables
- [ ] `https://TU-APP.onrender.com/health` responde `ok`
- [ ] *Site URL* y *Redirect URLs* de Supabase actualizadas
- [ ] Origen de Render añadido en Google Cloud
- [ ] Monitor de UptimeRobot cada 5 minutos
- [ ] `/diagnostico` en verde (también Mistral y búsqueda web si las activaste)

**¡Listo!** 🎉 Comparte tu URL y empieza a invitar a gente.

---

<p align="center">Hecho con 💛 para PedusGPT · Si algo no funciona, revisa primero la <a href="#17-solución-de-problemas">sección 17</a> y los logs.</p>
