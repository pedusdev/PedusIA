# 🔌 Proveedores de IA gratis para PedusGPT (noviembre 2026)

Resumen de los proveedores **gratuitos** que puede usar PedusGPT: ventajas, desventajas, modelos y velocidad.
Los límites cambian a menudo: revisa la web de cada proveedor antes de depender de ellos.

## Resumen rápido

| Proveedor | ¿Tarjeta? | Límite gratis aprox. | Velocidad | Papel en PedusGPT | Veredicto |
|---|---|---|---|---|---|
| **Groq** | No | 30 RPM · 1.000 peticiones/día · 8K tokens/min por modelo | ⚡⚡⚡⚡ muy rápido (300–1.000 tok/s) | Principal (PedusGPT 2 y PRO) | ✅ Imprescindible |
| **NVIDIA NIM** | No | ~40 RPM por modelo | ⚡⚡ media (algunos modelos lentos al pensar) | Principal de PRO ULTRA y Labs | ✅ Muy recomendable |
| **Mistral** | No | Generoso, pero con dudas (ver abajo) | ⚡⚡⚡ rápida | Mixto: principal en ULTRA, respaldo en el resto | ⚠️ Útil, pero vigílalo |
| **Google Gemini (AI Studio)** | No | Flash-Lite 10–15 RPM / ~500 al día · Gemma 30 RPM / 14.400 al día · Flash 5 RPM / 20 al día · Pro: 0 | ⚡⚡⚡ rápida | Respaldo | ✅ Buen respaldo |
| **Cloudflare Workers AI** | No | 10.000 "neuronas"/día (≈ 150K tokens de salida con gpt-oss-120b) | ⚡⚡⚡ rápida | Respaldo | ✅ Buen respaldo |
| **OpenRouter** | No | 20 RPM · 50 peticiones/día en total (1.000 si recargas 10 $ una vez) | ⚡⚡ variable | Último respaldo | 🟡 Solo emergencia |
| **GitHub Models** | No | 50–150 peticiones/día según el modelo · 8K entrada / 4K salida | ⚡⚡ media | Último respaldo | 🟡 Solo emergencia |
| **Cerebras** | **Sí** | Solo prueba de 5 $ durante 30 días | ⚡⚡⚡⚡⚡ la más rápida (~3.000 tok/s) | No integrado | ❌ No recomendado |

## Detalle por proveedor

### ⚡ Groq — principal
- **Modelos**: `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-safeguard-20b` (clasificador de seguridad que usa la moderación automática).
- **Ventajas**: la más rápida de las gratis sin tarjeta, API estable, razonamiento con `reasoning_effort` (low/medium/high).
- **Desventajas**: el límite de **8K tokens por minuto** se agota con respuestas largas o muchos usuarios a la vez. Los modelos Llama se retiraron el 16-08-2026.
- **Consejo**: pon 2–3 claves (`GROQ_API_KEY_2`, `_3`…) de cuentas distintas para multiplicar el límite.

### 🟩 NVIDIA NIM — PRO ULTRA y Labs
- **Modelos**: `moonshotai/kimi-k3.1-pro`, `mistralai/mistral-large-4-1t`, `nvidia/nemotron-3-ultra`, `minimaxai/minimax-m3.1-flash`, `z-ai/glm-5.3-flash`, `nvidia/nemotron-3.5-super-vl` (visión), `google/gemma-3-12b`.
- **Ventajas**: modelos enormes y de primer nivel gratis, buenos para razonar y programar.
- **Desventajas**: más lento (los modelos que piensan pueden tardar 20–60 s), y algunas cuentas reciben 401/403 en modelos concretos (PedusGPT los salta solo).

### 🟧 Mistral — mixto
- **Modelos**: `mistral-large-4`, `mistral-medium-latest`, `mistral-small-latest`, `ministral-8b`. Moderation 2 gratis.
- **Ventajas**: muy buena calidad en español y otros idiomas europeos, rápido, con razonamiento en Small 4 / Medium / Large 4.
- **Desventajas**: ⚠️ **una fuente de noviembre de 2026 dice que el plan gratis ("Experiment") perdió el acceso a la API hacia el 05-11-2026**; otras fuentes no lo confirman. Si ves errores 401/403 de Mistral en los logs, es eso: PedusGPT seguirá funcionando con Groq y NVIDIA.

### 🔷 Google Gemini (AI Studio) — respaldo
- **Modelos**: `gemini-3.1-flash-lite` (el que usa PedusGPT por defecto), `gemini-3.1-flash`, Gemma 4.
- **Ventajas**: sin tarjeta, rápido, buena calidad, ventana de contexto enorme; Gemma tiene un límite diario muy alto.
- **Desventajas**: **en el plan gratis Google puede usar los mensajes para entrenar sus modelos** (importante con alumnos menores: por eso es solo de reserva). Gemini Pro no tiene cuota gratis.

### ☁️ Cloudflare Workers AI — respaldo
- **Modelos**: `@cf/openai/gpt-oss-120b`, `@cf/openai/gpt-oss-20b`, `@cf/qwen/qwen3.8-27b`, `@cf/google/gemma-4-26b`, `@cf/zai/glm-4.7-flash`, `@cf/meta/llama-3.3-70b`.
- **Ventajas**: sin tarjeta, rápido, no entrena con tus datos, los mismos modelos gpt-oss que Groq (respuestas parecidas).
- **Desventajas**: el cupo de 10.000 neuronas/día da para unas pocas decenas de conversaciones largas; necesita el token **y** el Account ID.

### 🔀 OpenRouter — último respaldo
- **Modelos**: todos los `:free` (por ejemplo `openrouter/free`, que elige uno libre automáticamente).
- **Ventajas**: una sola clave para muchos modelos.
- **Desventajas**: solo 50 peticiones/día **compartidas entre todos los modelos**, y las peticiones fallidas también cuentan. Algunos proveedores gratis guardan los prompts.

### 🐙 GitHub Models — último respaldo
- **Modelos**: `openai/gpt-4.1-mini`, `openai/gpt-4.1`, y otros del catálogo.
- **Ventajas**: modelos de OpenAI gratis con un token de GitHub.
- **Desventajas**: límites diarios bajos (50–150) y respuestas cortas (4K tokens de salida). Pensado para prototipos.

### 🚀 Cerebras — no recomendado
- La más rápida del mercado (~3.000 tokens/s), pero **ya no tiene plan gratis sin tarjeta**: solo una prueba de 5 $ que caduca a los 30 días. No encaja con "todo gratis".

## Orden recomendado (el que ya usa PedusGPT)

1. **Groq** (con 2–3 claves) → principal.
2. **NVIDIA NIM** → PRO ULTRA y Labs.
3. **Mistral** → mixto (si deja de funcionar, se salta solo).
4. **Gemini → Cloudflare → OpenRouter → GitHub** → respaldo automático (`BACKUP_MODELS`), solo si todo lo anterior falla.

Para activar un respaldo solo tienes que añadir su variable en Render (`GEMINI_API_KEY`, `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID`, `OPENROUTER_API_KEY`, `GITHUB_MODELS_TOKEN`). Sin clave, se ignora.

## Búsqueda web (gratis)

| Buscador | Límite gratis | Notas |
|---|---|---|
| LangSearch | Generoso | Clave gratis, buena calidad |
| Tavily | 1.000 búsquedas/mes | Muy buena para IA |
| Exa | Créditos iniciales | Búsqueda semántica |
| DuckDuckGo + Wikipedia | Sin clave | Siempre disponible como respaldo |
