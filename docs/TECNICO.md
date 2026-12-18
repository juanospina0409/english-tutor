# Notas técnicas

Cómo funciona por dentro y por qué está hecho así. Para instalar y usar la app, ver el [README](../README.md).

Las mediciones se hicieron en Windows 11 + WSL2 (Ubuntu), con un procesador de 4 núcleos y 8 hilos, 15 GB de RAM y sin tarjeta gráfica. En `phase0/INFORME.md` están las pruebas que decidieron los modelos.

## Estructura
| Carpeta | Contenido |
|---|---|
| `backend/` | FastAPI + SQLAlchemy 2 (async) + Alembic. Proveedores de IA en `app/llm/`, voz en `app/speech/` y `app/voice/`, tarjetas en `app/feedback/`, progreso y memoria en `app/progress/` |
| `backend/scripts/download_models.py` | Descarga Whisper y Kokoro (servicio `models`) |
| `frontend/` | React 19 + Vite + TypeScript + Redux Toolkit |
| `scripts/export_phoneme_model.py`, `scripts/phonemes.Dockerfile` | Exportación del modelo de fonemas a ONNX (servicio `phonemes`) |
| `scripts/backup.sh` | Copia diaria de la base de datos (servicio `backup`) |
| `scripts/windows/` | Lanzador de escritorio para Windows |
| `phase0/` | Pruebas de modelos de la fase 0 (`INFORME.md`) |

## Servicios de Docker Compose
| Servicio | Qué hace |
|---|---|
| `db` | PostgreSQL 18. Publicado solo en `127.0.0.1:5433`, para `psql` |
| `backup` | Un `pg_dump` al día en `./backups`; guarda los `BACKUP_KEEP` más recientes |
| `ollama` | Modelo local. No se publica: solo lo usa el backend |
| `ollama-pull` | Se ejecuta una vez y descarga `OLLAMA_MODEL` si falta |
| `models` | Se ejecuta una vez y descarga Whisper (`STT_MODEL`, `STT_FINAL_MODEL`) y Kokoro, este último verificado con SHA-256 |
| `phonemes` | Se ejecuta una vez (perfil `pronunciation`) y exporta wav2vec2 a ONNX. Lleva torch en una imagen aparte, así el backend no lo necesita |
| `backend` | Aplica las migraciones y arranca la API en `127.0.0.1:8000` |
| `frontend` | Vite en `127.0.0.1:5173`; reenvía `/api` y el WebSocket de voz al backend |

## Proveedores de IA
El orden es **Groq → Gemini → Ollama (local)** (`app/llm/router.py`):
- Un proveedor de nube se salta si no tiene clave, o si está en pausa después de un error: cuota agotada (429), clave inválida, error del servidor, falta de red o timeout.
- La pausa dura lo que pida la API, o un valor por defecto según el error.
- Si la API pide esperar 5 s o menos, la app espera y reintenta una vez, en lugar de pasar a Ollama.
- Ollama nunca entra en pausa: siempre es el último intento.
- El historial se guarda en PostgreSQL y se envía completo al proveedor que responda. El modelo local recibe solo los turnos más recientes que caben en `LOCAL_HISTORY_CHARS`.
- Con una clave de nube, gemma3:4b no se precarga y sale de la RAM 10 minutos después de su última respuesta (`OLLAMA_KEEP_ALIVE_FALLBACK`). Sin claves, se precarga y se queda 30 minutos.
- **Memoria:** con el contexto lleno (8192), gemma3:4b ocupa 4,1 GiB; el backend, 2,9 GB en reposo y 3,9 GB de pico con audios de 30 s. De ahí los topes de 5 GB (`mem_limit`, sin swap extra). Ollama mantiene un solo modelo y atiende una petición a la vez (`OLLAMA_MAX_LOADED_MODELS`, `OLLAMA_NUM_PARALLEL`).

Modelos de Gemini probados en diciembre de 2026:
- `gemini-3.5-flash-lite` responde en unos 1 s.
- `gemini-2.5-flash` ya no se ofrece a usuarios nuevos.
- `gemini-3.5-flash` tardó más de 10 s.
- `gemini-3-flash-preview` gasta los tokens pensando y deja la respuesta cortada.

En la capa gratuita, flash-lite cortó a la petición 14 de una ráfaga de 10 s. Una conversación gasta unas 2 peticiones por turno.

La transcripción con Gemini se descartó por dos motivos:
- `gemini-3.5-transcribe` solo admite 3 peticiones por minuto en la capa gratuita.
- flash-lite con audio ganaba menos de 1 s sobre Whisper local.

## Voz
- **faster-whisper** transcribe: `base.en` para el texto en vivo y `small.en` para el final. En las pruebas con grabaciones reales, `small.en` acertó 10 de 13 frases y `base.en`, 7.
- **Silero VAD** (el ONNX que trae faster-whisper) detecta cuándo hablas.
- **Kokoro** (`af_heart`) pone la voz del tutor.
- El navegador envía el micrófono a 16 kHz por el WebSocket `/api/voice/{sesión}`.
- En manos libres, la transcripción final empieza a los 0,4 s de pausa (`STT_GUESS_AFTER_MS`), sin esperar al silencio que cierra el turno. Si sigues hablando, se descarta. Durante una pausa no se lanzan transcripciones en vivo.
- **Interrumpir** cancela la síntesis de las frases que faltan (`{"type": "interrupt"}`) y libera el turno para que puedas hablar enseguida.
- **Groq (opcional):** con `GROQ_API_KEY`, el texto final lo transcribe `whisper-large-v3-turbo` en Groq, y si falla lo hace el modelo local. `STT_CLOUD_ENABLED=false` lo desactiva.
- El backend no se recarga al cambiar el código: cada recarga vuelve a cargar los modelos de voz. Para desarrollar con recarga, usa `DEV_RELOAD=1`.

Medido con grabaciones reales: el texto llega entre 1,1 y 2,4 s después del final del turno en manos libres, y entre 1,8 y 3 s después de soltar en push-to-talk. Gemini responde 1 s después.

## Tarjeta de correcciones
| Sección | De dónde sale |
|---|---|
| Pronunciación | El modelo de fonemas wav2vec2 compara lo que dijiste con la pronunciación de referencia de espeak. Marca hasta 2 palabras por frase, con una guía para leerlas en español, IPA y un consejo. Si Whisper entendió otra palabra, también lo indica |
| Gramática | El modelo reescribe la frase cambiando lo mínimo, y el código compara palabra por palabra. Por eso solo señala palabras que realmente dijiste |
| Más natural | La idea como la diría un nativo |
| Vocabulario | 1–2 palabras del siguiente nivel. Solo con modelos en la nube |

- La pronunciación llega primero; la tarjeta completa la reemplaza cuando termina el modelo de lenguaje.
- Con un tutor en la nube, la tarjeta se prepara mientras el tutor habla. Con el modelo local, espera a que termine de hablar.
- Con gemma3:4b la tarjeta es más corta (sin explicaciones ni vocabulario) y a veces corrige algo que estaba bien.

El modelo de fonemas se exporta en fp32: en int8 corría 2–3 veces más rápido, pero alteraba justo las vocales que importan. Ocupa ~1,3 GB de RAM, se carga al arrancar y se queda cargado, porque cargarlo tarda entre 9 y 22 s y analizar una frase menos de 3 s. `PHONEME_IDLE_UNLOAD_S=600` lo libera tras 10 minutos sin uso. Usa la mitad de los núcleos, así Whisper siempre tiene CPU. Analiza un audio a la vez y sin la arena de memoria de onnxruntime, que tras una frase de 30 s retenía 0,8 GB.

## Puntuaciones, progreso y memoria
| Puntuación (0–100) | Cómo se calcula |
|---|---|
| Fluidez | Palabras por minuto contra 110 (60%) y largo de las frases contra 12 palabras (40%). Solo frases habladas |
| Pronunciación | Porcentaje de palabras de contenido sin problema marcado |
| Gramática | Errores por palabra: un error cada 20 palabras resta 25 puntos |
| Vocabulario | Variedad de palabras (MATTR, ventana de 25) y proporción de palabras largas. Necesita al menos 10 palabras de contenido |

Son estimaciones para comparar sesiones, no una nota oficial.

Al terminar una sesión, el modelo anota en segundo plano datos que contaste. Se descartan las notas que no repiten algo que dijiste, las que copian tus frases tal cual y las que hablan de otra persona, porque gemma3:4b inventaba datos. El tutor recibe esas notas y tus 3 errores de gramática más frecuentes al empezar cada sesión.

**Perfil y apertura.** Antes de la primera sesión la app pide tu perfil: nombre, a qué te dedicas, para qué quieres mejorar tu inglés y, opcionalmente, dónde lo usas, tus aficiones y lo que más te cuesta. Se guarda en la tabla `learner_profile` y se edita desde «Editar perfil». Cada sesión copia el perfil al empezar (`sessions.profile_prompt`), igual que la memoria. Junto al escenario puedes escribir qué quieres practicar hoy (`sessions.focus`, opcional): el tutor abre con eso y orienta la conversación hacia ello. Al conectar el WebSocket de una sesión sin turnos, el servidor envía `{"type": "opening"}` y el tutor abre con una pregunta sobre ti ligada al escenario. Después llegan `reply` y el audio, como en cualquier turno, y el micrófono espera a que termine. La petición de apertura (`OPENING` en `app/conversation/prompts.py`) no se guarda: se repone al principio del historial, porque los proveedores esperan que la conversación empiece con el usuario.

## App de escritorio (`desktop/`)
- **Compilación:** el servicio `desktop-build` de `docker-compose.yml` (perfil del mismo nombre) compila desde Linux para `x86_64-pc-windows-msvc` con `cargo-xwin` (SDK y CRT de Windows descargados, clang/lld) y genera el instalador con NSIS. El binario no lleva ninguna ruta del proyecto: el compilado en local arranca igual que el de Releases.
- **Tauri 2** sobre WebView2. No empaqueta el backend. La página local `desktop/ui/index.html` («Iniciando…») llama al comando `start_backend`, que busca la carpeta del proyecto (la guardada en `config.json`, o la de los contenedores que ya existan, según `docker compose ls`; si no, `choose_repo` abre un selector de carpeta), comprueba que hay `.env` y ejecuta `docker compose up -d` sin consola: con `docker.exe` si existe (Docker Desktop: si está cerrado, lo abre y espera hasta 3 minutos) y si no con `wsl.exe [-d <wsl_distro>] --cd <carpeta> -e bash -lc ...`. Cuando responde `http://127.0.0.1:5173`, navega a esa URL. Los errores llegan a esa página con una indicación de qué hacer, y la salida completa queda en `start.log`, junto a `config.json`. Rutas e indicaciones están en `src/paths.rs`, con pruebas.
- **Ventana:** sin marco, transparente, siempre encima y fuera de la barra de tareas. `tauri-plugin-window-state` recuerda posición y tamaño. `tauri-plugin-single-instance` evita abrirla dos veces. Alt+F4 la oculta en lugar de cerrarla. Apagar (botón ⏻ o la bandeja) ejecuta `docker compose stop` y cierra la app: es el comando `shutdown`, que la capacidad `app` permite (`allow-shutdown`).
- **Frontend:** detecta Tauri por `window.__TAURI_INTERNALS__` (`frontend/src/desktop/`). En escritorio, `TitleBar` sustituye a la cabecera (zona de arrastre `data-tauri-drag-region`, vista compacta/completa con `setSize`, ocultar). La vista compacta se guarda en `localStorage` y oculta el progreso. En el navegador nada de esto se activa.
- **Permisos:** la capacidad `app` deja que solo el origen remoto `http://127.0.0.1:5173` arrastre, redimensione, oculte y muestre la ventana. El micrófono se concede desde Rust (evento `PermissionRequested` de WebView2) solo a ese origen, así que no aparece el diálogo de permiso.

## Desarrollo
```bash
docker compose exec backend sh -c "python -m pytest && ruff check . && mypy app"
docker compose exec frontend sh -c "npx vitest run && npx tsc -b && npx eslint ."
docker compose restart backend          # aplica cambios del backend
```
- Los tests del backend usan la base de datos desechable `english_tutor_test`, en el mismo Postgres.
- Archivos de máximo 200 líneas y funciones de máximo 40 (ESLint lo valida en el frontend).
- La lógica de negocio va en el backend.
- Commits en inglés con Conventional Commits.
- Si cambias dependencias (`pyproject.toml` o `package.json`): `docker compose up -d --build -V`.
