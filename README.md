# English Tutor

[![Release](https://img.shields.io/github/v/release/juanospina0409/english-tutor?label=release)](https://github.com/juanospina0409/english-tutor/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232A?logo=react&logoColor=61DAFB)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Tauri](https://img.shields.io/badge/Tauri-2-24C8D8?logo=tauri&logoColor=white)

> **EN —** Voice English conversation tutor for Spanish speakers (A2–C1). It runs on your own computer with Docker (FastAPI + React + PostgreSQL), falls back across LLM providers (Groq → Gemini → local Ollama) and does speech fully locally (faster-whisper, Kokoro, wav2vec2). It also ships as a Windows desktop app built with Tauri 2.

Tutor de inglés conversacional por voz para hispanohablantes, del nivel A2 al C1. Hablas en inglés con un tutor que te responde con voz. Mientras tanto, la app anota tus errores de pronunciación y gramática sin interrumpir la conversación.

![Tarjeta de correcciones durante una conversación: pronunciación, versión más natural y vocabulario](docs/screenshot-correcciones.png)

Corre en tu propio ordenador con Docker: sin cuentas, sin suscripciones y sin límite de minutos. Funciona sin ninguna clave de pago. Si añades una clave gratuita de Gemini o Groq, el tutor responde más rápido y mejor; cuando su cuota gratuita se acaba, la conversación sigue sola con un modelo local.

## Qué hace
- **El tutor empieza la conversación** con una pregunta sobre ti: antes de la primera sesión la app te pregunta a qué te dedicas, para qué quieres mejorar tu inglés y qué te gusta, y en cada sesión puedes decirle qué quieres practicar ese día.
- **Conversación por voz** en escenarios: charla libre, entrevista técnica, conversación casual, viajes, reunión de trabajo o un tema propio.
- **Pulsar para hablar** o **manos libres**, con la transcripción en vivo de lo que dices.
- **Controles del tutor:** repetir su respuesta (también a 0.75x), interrumpirlo para hablar y traducir al español solo cuando lo pides.
- **Una tarjeta de correcciones por frase:**
  - palabras mal pronunciadas, con guía de lectura y audio;
  - gramática: lo que dijiste y la forma correcta;
  - una versión más natural de tu frase;
  - vocabulario nuevo.
- **Resumen al terminar:** puntuaciones de 0 a 100 en fluidez, pronunciación, gramática y vocabulario, tus 3 errores principales y un glosario.
- **Progreso entre sesiones:** gráfica, errores que se repiten y glosario completo. El tutor recuerda lo que le contaste para sacar temas.
- **Nube con respaldo local:** Groq → Gemini → Ollama. Si un proveedor falla o se queda sin cuota, responde el siguiente.

## Cómo funciona
| Parte | Tecnología |
|---|---|
| Interfaz | React 19 + TypeScript (Vite) |
| API y WebSocket de voz | FastAPI (Python 3.12) |
| Base de datos | PostgreSQL 18 |
| Tutor | Gemini o Groq (opcionales), con gemma3:4b en Ollama como respaldo local |
| Voz a texto | faster-whisper (local), o Whisper en Groq si das la clave |
| Texto a voz | Kokoro (local) |
| Pronunciación | wav2vec2 de fonemas (local) comparado con la referencia de espeak |
| App de escritorio (Windows, opcional) | Tauri 2 sobre WebView2 |

Todo arranca con Docker Compose. Los detalles internos están en [docs/TECNICO.md](docs/TECNICO.md).

**En la nube (opcional):** para usarlo desde el móvil sin tener el PC encendido, se puede instalar en un servidor gratuito de Oracle Cloud, con HTTPS y clave de acceso: [docs/CLOUD.md](docs/CLOUD.md).

## Requisitos
- **Docker** con Docker Compose 2.20 o superior:
  - Linux: Docker Engine.
  - Windows: Docker Desktop, o Docker dentro de WSL2.
  - macOS: Docker Desktop.
- **RAM:** 16 GB recomendados. Los modelos de voz ocupan entre 3 y 4 GB y el modelo local otros 4 GB mientras se usa. Docker necesita unos 10 GB disponibles; cómo ponerle un tope: [Limitar la RAM](#limitar-la-ram).
- **Disco:** unos 25 GB libres. Las imágenes de Docker ocupan ~13 GB (solo la de Ollama, 8,5 GB) y los modelos ~6 GB. El proyecto y la app pueden estar en cualquier disco; las imágenes y los modelos van al disco de datos de Docker: [Instalar en otro disco](#instalar-en-otro-disco).
- **No hace falta tarjeta gráfica:** todo corre en el procesador.
- **Navegador:** Edge o Chrome. En Firefox el micrófono a 16 kHz no funciona igual. En Windows también puedes usar la [app de escritorio](#app-de-escritorio-en-windows-recomendada), sin navegador.
- **Micrófono:** con audífonos funciona mejor el modo manos libres.
- **Internet** para la primera instalación. Después la app funciona sin conexión con el modelo local.

## Instalación
1. **Clona el repositorio:**
   ```bash
   git clone https://github.com/juanospina0409/english-tutor.git
   cd english-tutor
   ```
2. **Crea tu archivo de configuración** a partir de la plantilla:
   ```bash
   cp .env.example .env
   ```
   En PowerShell: `Copy-Item .env.example .env`.
3. **Edita `.env`:**
   - **`POSTGRES_PASSWORD` (obligatoria):** pon una contraseña larga y aleatoria, por ejemplo la salida de `openssl rand -hex 16`. Sin ella, Docker Compose no arranca.
   - **Claves de IA (opcionales):** puedes ponerlas aquí o, más cómodo, escribirlas en la propia app la primera vez que la abras (y cambiarlas después en *Claves de IA*). Las que guardes en la app se guardan cifradas y mandan sobre las del `.env`.
   - **`GEMINI_API_KEY` (opcional, recomendada):** consíguela gratis en [Google AI Studio](https://aistudio.google.com/apikey). Hace que el tutor responda en ~1 s y que las tarjetas traigan explicaciones en español y vocabulario.
   - **`GROQ_API_KEY` (opcional):** en [console.groq.com](https://console.groq.com/keys). Además del tutor, transcribe tu voz en la nube, que es más rápido que el modelo local.
4. **Arranca:**
   ```bash
   docker compose up -d --build
   ```
5. **Espera a la primera puesta en marcha.** Además de las imágenes de Docker, se descargan unos 6 GB de modelos. Según tu conexión tarda entre 15 y 30 minutos; en una instalación de prueba desde cero tardó unos 15. Estos son los modelos:

   | Qué se descarga | Tamaño |
   |---|---|
   | gemma3:4b, el modelo local | 3,3 GB |
   | wav2vec2, exportado a ONNX para la pronunciación | 1,2 GB, más una imagen de ~1 GB con torch |
   | Whisper `base.en` y `small.en` | ~0,6 GB |
   | Kokoro | 0,35 GB |

   Sigue el avance con:
   ```bash
   docker compose logs -f models phonemes ollama-pull backend
   ```
   Los siguientes arranques no descargan nada y tardan alrededor de 1 minuto.
6. **Abre http://127.0.0.1:5173** (o la [app de escritorio](#app-de-escritorio-en-windows-recomendada)) y acepta el permiso del micrófono. Hasta que los modelos de voz terminan de cargar, la app muestra «Cargando los modelos de voz…».

**Sin evaluación de pronunciación:** si no la quieres (te ahorras ~2 GB y unos minutos), borra la línea `COMPOSE_PROFILES=pronunciation` de `.env` antes del paso 4. La tarjeta saldrá sin esa sección. Puedes activarla después volviendo a poner la línea y ejecutando `docker compose up -d`.

### Comandos útiles
| Para | Comando |
|---|---|
| Apagar (los datos se conservan) | `docker compose stop` |
| Volver a encender | `docker compose up -d` |
| Ver qué está corriendo | `docker compose ps` |
| Ver errores del backend | `docker compose logs backend` |
| Aplicar cambios del backend | `docker compose restart backend` |
| Actualizar tras un `git pull`, o con dependencias o migraciones nuevas | `docker compose up -d --build` |
| Borrar todo, incluidas tus sesiones | `docker compose down -v` |

### App de escritorio en Windows (recomendada)
Una ventana flotante sin navegador, siempre encima de las demás, que se arrastra desde su barra de título:
- **Botones de la barra:** ☾/☀ cambia entre modo oscuro y claro, ⤢/⤡ entre la vista compacta (solo la conversación) y la completa (con tu progreso), **–** oculta la ventana y **⏻** apaga: detiene el tutor, libera la memoria y cierra la app.
- **Icono en la bandeja:** un clic muestra u oculta la ventana; con el botón derecho, *Apagar English Tutor* hace lo mismo que ⏻. **Ctrl+Shift+E** también la muestra u oculta.
- **Arranca Docker sola** al abrirse y muestra «Iniciando…» hasta que la app responde. Usa Docker Desktop si está instalado (si está cerrado, lo abre) y, si no, Docker dentro de WSL2.
- **Se actualiza sola:** al abrirse busca versiones nuevas en [GitHub Releases](https://github.com/juanospina0409/english-tutor/releases) y, si hay una, muestra un aviso con el botón *Actualizar*. Las versiones van firmadas: la app no instala nada que no venga firmado por el proyecto.
- **Es solo la ventana:** el tutor sigue corriendo en Docker desde la carpeta del proyecto. Por eso, en cada equipo donde la uses hace falta haber hecho antes la [instalación](#instalación) (Docker, el proyecto clonado y su `.env`).

**Instalarla.** Descarga el instalador (`…_x64-setup.exe`) de la [última versión](https://github.com/juanospina0409/english-tutor/releases/latest), ábrelo con doble clic y después abre la app desde el menú Inicio. Se instala para tu usuario, sin permisos de administrador.

**Compilarla tú (desarrollo).** El instalador también se compila en Docker, sin instalar nada en Windows. Desde la carpeta del proyecto, en WSL:
```bash
docker compose --profile desktop-build run --build --rm desktop-build
```
El instalador queda en `desktop/dist/`. La primera compilación tarda unos 15 minutos y la imagen ocupa unos 3 GB; las siguientes reutilizan la caché. Tauri considera experimental compilar para Windows desde Linux: si falla, la alternativa es compilar en Windows con Rust y Visual Studio Build Tools (`cd desktop && npm install && npx tauri build --config src-tauri/tauri.local.conf.json`). Cómo publicar una versión nueva para todos: [RELEASING.md](RELEASING.md).

**Cómo le llegan tus cambios.** La app instalada es solo la ventana: la interfaz y el backend salen de Docker, que lee el código de esta carpeta.

| Si cambias | Qué hacer |
|---|---|
| La interfaz (`frontend/`) | Nada: el cambio aparece solo en la ventana abierta |
| El backend (`backend/`) | `docker compose restart backend` |
| Dependencias o migraciones | `docker compose up -d --build` |
| La app de escritorio (`desktop/`: ventana, bandeja, atajo, icono) | Publica una versión ([RELEASING.md](RELEASING.md)): las apps instaladas la ofrecen solas. Para probarla antes, genera el instalador y ejecútalo: se instala encima y conserva tu configuración |

**En otro equipo.** Haz allí la instalación (pasos 1 a 3, y `docker compose up -d --build` la primera vez si quieres seguir el avance), instala la app desde Releases y ábrela. Si ya arrancaste el tutor en ese equipo, la app encuentra sola la carpeta del proyecto; si no, te pedirá **elegirla** y la recordará en `%APPDATA%\local.englishtutor.desktop\config.json`. Si Docker está dentro de una distribución de WSL que no es la predeterminada, añade ahí `"wsl_distro": "Ubuntu"` (o el nombre de la tuya).

### App para Android
Para usar el tutor en el móvil hace falta que corra en un servidor con HTTPS: el de la nube de [docs/CLOUD.md](docs/CLOUD.md) (funciona con el PC apagado) o tu PC a través de Tailscale. La app es solo la pantalla: la voz, la IA y tus datos están en ese servidor.

1. **Descárgala** desde el móvil: en la [última versión](https://github.com/juanospina0409/english-tutor/releases/latest), el archivo `english-tutor-….apk` (en *Assets*).
2. **Ábrela.** La primera vez Android pide permitir instalar apps desde el navegador: acéptalo. Play Protect puede avisar de que no viene de Play Store; es normal en apps instaladas fuera de la tienda.
3. **Ábrela y escribe la dirección de tu servidor** (por ejemplo `mitutor.duckdns.org`). La recuerda. Después pide permiso para el micrófono, tu clave de acceso (`APP_TOKEN`) y, si el servidor no tiene, las claves de IA.
- **Cambiar de servidor:** *Servidor* en la cabecera.
- **Actualizaciones:** la interfaz se actualiza sola desde tu servidor. Cuando hay una app nueva, al abrirla te ofrece descargarla; se instala encima sin perder nada.

### Acceso directo con Edge (alternativa)
Si no quieres instalar la app de escritorio, hay un lanzador que abre la app en una ventana de Edge sin barra de direcciones (Windows con Docker dentro de WSL2):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\Crear-Accesos.ps1
```
Crea dos accesos directos en el escritorio: **English Tutor** (arranca los contenedores y abre la app) y **Apagar English Tutor** (detiene los contenedores y libera la RAM). Con Docker Desktop no hace falta: basta con `docker compose up -d` y abrir la URL.

## Uso
1. **La primera vez, responde las preguntas sobre ti** (a qué te dedicas, para qué quieres el inglés, qué te gusta). Puedes cambiarlas cuando quieras con **Editar perfil**.
2. **Elige un escenario y tu nivel**, escribe qué quieres practicar hoy si quieres, y pulsa **Empezar**. El tutor abre la conversación con una pregunta sobre ti.
3. **Habla:**
   - **Pulsar para hablar:** mantén pulsado el botón (o la barra espaciadora) mientras hablas; al soltar se envía.
   - **Manos libres:** activa el micrófono y habla. Tras 1,2 s de silencio tu frase se envía sola. Mientras el tutor habla, el micrófono se ignora para que no se escuche a sí mismo.
4. **Escucha la respuesta.** Puedes usar:
   - **Repetir** y **Repetir a 0.75x**;
   - **✋ Interrumpir**, para cortar al tutor y hablar enseguida (pulsar para hablar también lo corta);
   - **Traducir**, en cada mensaje: selecciona una frase para traducir solo esa parte.
5. **Revisa la tarjeta** que aparece bajo cada frase tuya. La pronunciación llega primero y la gramática unos segundos después. Pulsa 🔊 para oír una palabra o la versión natural.
6. **Pulsa Terminar** para ver el resumen de la sesión.
   - **Descartar** borra la sesión entera, sin que cuente en tu progreso. Úsalo para pruebas o arranques en falso.
7. En la pantalla de inicio, **Tu progreso** muestra:
   - la gráfica de tus puntuaciones (con tabla, desde donde también puedes borrar sesiones con 🗑);
   - los errores que se repiten;
   - lo que el tutor recuerda de ti;
   - el glosario completo.

Las puntuaciones son estimaciones para comparar tus sesiones entre sí, no una nota oficial. En [docs/TECNICO.md](docs/TECNICO.md) se explica cómo se calculan.

## Configuración
Todo se ajusta en `.env`. Tras cambiarlo, ejecuta `docker compose up -d`.

| Variable | Por defecto | Para qué |
|---|---|---|
| `POSTGRES_PASSWORD` | — (obligatoria) | Contraseña de la base de datos |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | vacía, `gemini-3.5-flash-lite` | Tutor en la nube con Gemini |
| `GROQ_API_KEY`, `GROQ_MODEL` | vacía, `llama-3.3-70b-versatile` | Tutor y transcripción en la nube con Groq |
| `STT_CLOUD_ENABLED` | `true` | Con `false`, Groq solo hace de tutor y tu voz se transcribe en local |
| `OLLAMA_MODEL` | `gemma3:4b` | Modelo local de respaldo |
| `OLLAMA_MEM_LIMIT` | `5g` | RAM máxima del modelo local. Súbela si eliges un modelo más grande |
| `BACKEND_MEM_LIMIT` | `5g` | RAM máxima del backend y los modelos de voz |
| `COMPOSE_PROFILES` | `pronunciation` | Quítala para no instalar la evaluación de pronunciación |
| `STT_FINAL_MODEL` | `small.en` | Whisper para el texto final. `base.en` es más rápido y menos preciso |
| `STT_MODEL` | `base.en` | Whisper para el texto en vivo |
| `VAD_SILENCE_MS` | `1200` | Silencio que cierra tu turno en manos libres. Súbelo si te corta al pensar |
| `TTS_VOICE` | `af_heart` | Voz del tutor (voces de Kokoro) |
| `MODELS_PATH` | volumen de Docker | Carpeta del ordenador donde guardar los modelos de voz |
| `BACKUP_KEEP` | `14` | Copias diarias de la base de datos que se conservan en `backups/` |
| `PGDATA_VOLUME` | `english-tutor_pgdata` | Volumen de la base de datos, por si quieres reutilizar uno existente |

Los nombres de los modelos de la nube cambian con el tiempo: revísalos en la consola de cada proveedor.

### Limitar la RAM
Los contenedores ya tienen tope: 5 GB el modelo local, 5 GB el backend y menos de 2 GB el resto. Si en el Administrador de tareas **VmmemWSL** (o Vmmem) ocupa mucho más, es la máquina virtual de WSL: sin límite, Windows le da hasta la mitad de la RAM del equipo, la comparten todos tus proyectos de Docker y parte se queda como caché de disco. Para limitarla, desde la carpeta del proyecto:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\Limitar-RAM.ps1
```
Pone `memory=10GB` (otro valor: `-GB 12`) y la devolución de memoria sin uso en `%USERPROFILE%\.wslconfig`. Respeta lo que ya tengas y guarda una copia. Afecta a todo WSL. Para aplicarlo, guarda tu trabajo, ejecuta `wsl --shutdown` y vuelve a abrir Docker. Con menos de 10 GB, usa una clave de nube o quita la pronunciación.

Si instalaste Ollama aparte (en Windows o en WSL), es otro servidor con sus propios modelos: English Tutor no lo usa y, si otro programa carga un modelo en él, su memoria se suma.

### Instalar en otro disco
| Qué | Dónde queda | Cómo cambiarlo |
|---|---|---|
| El proyecto | Donde lo clones, en cualquier disco | Mueve la carpeta y elígela en la app si te la pide |
| La app de escritorio | `%LOCALAPPDATA%\English Tutor` | Elige otra carpeta en el instalador |
| Configuración de la app | `%APPDATA%\local.englishtutor.desktop` (unos KB) | Siempre en tu perfil de Windows |
| Imágenes, modelos y base de datos (~20 GB) | El disco de datos de Docker, normalmente `C:` | Docker Desktop: *Settings → Resources → Advanced → Disk image location*. Docker en WSL: `wsl --manage <distro> --move D:\wsl` |

Con Docker dentro de WSL, un disco externo conectado después de arrancar WSL no se ve hasta ejecutar `wsl --shutdown`.

## Privacidad y seguridad
- **No tiene usuarios ni contraseña de acceso.** Por eso todos los puertos se publican solo en `127.0.0.1` y nadie más en tu red puede abrirla. No cambies los puertos a `0.0.0.0` ni la expongas a internet.
- **Tus claves viven solo en `.env`.** Ese archivo está en `.gitignore`: no lo subas ni lo compartas. Si se te escapa una clave, revócala en la consola del proveedor y crea otra.
- **Los proveedores de nube reciben lo que dices:**
  - Con Gemini o Groq configurados, el texto de tu conversación va a su API.
  - Con Groq, también el audio de tu voz para transcribirlo.
  - En sus planes gratuitos, estos proveedores pueden usar esos datos para mejorar sus productos.
  - Sin claves, nada sale de tu ordenador.
- **El audio nunca se guarda:** se transcribe en memoria y se descarta. En PostgreSQL quedan tu perfil, el texto de la conversación, las tarjetas, las puntuaciones y las notas de memoria.
- **Las copias de `backups/` contienen tus conversaciones.** También están en `.gitignore`.
- **Los modelos de Kokoro se verifican con SHA-256** al descargarlos. Las imágenes de Docker usan versiones fijas.

## Copias de seguridad
El servicio `backup` guarda una copia diaria de la base de datos en `backups/`. Para restaurar una:
```bash
docker compose exec -T db sh -c 'pg_restore --clean --if-exists -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < backups/english_tutor_AAAA-MM-DD.dump
```

## Solución de problemas
| Síntoma | Qué hacer |
|---|---|
| `Set POSTGRES_PASSWORD in .env` al arrancar | Falta `.env` o la contraseña: repite los pasos 2 y 3 de la instalación |
| La app se queda en «Cargando los modelos de voz…» | La primera vez tarda por las descargas. Mira `docker compose logs models phonemes backend` |
| El tutor no oye nada | En el navegador, revisa el permiso del micrófono (icono del candado) y usa Edge o Chrome. En la app de escritorio, revisa en Windows *Configuración → Privacidad → Micrófono* que las apps de escritorio puedan usarlo |
| En manos libres te corta al pensar | Sube `VAD_SILENCE_MS`, por ejemplo a `1800` |
| El indicador de arriba dice «💻 Local» y las respuestas tardan | La nube no está configurada o agotó su cuota. `docker compose logs backend` dice por qué (`gemini unavailable (quota, …)`) |
| La tarjeta no trae pronunciación | El perfil `pronunciation` no está activo, o la exportación falló: `docker compose logs phonemes` |
| Windows avisa «Windows protegió su PC» al instalar la app de escritorio | El instalador no lleva firma de código de Windows (es de pago): pulsa *Más información* → *Ejecutar de todas formas*. Descárgalo solo de la página de Releases del proyecto |
| La app de escritorio no ofrece la versión nueva | Busca al abrirse: ciérrala con ⏻ y vuelve a abrirla. Necesita internet; si sigue sin ofrecerla, descarga el instalador de Releases y ejecútalo encima |
| La app de escritorio dice «No se pudo iniciar Docker» | El mensaje dice qué hacer, y la salida completa queda en `%APPDATA%\local.englishtutor.desktop\start.log`. Con Docker Desktop, ábrelo y espera a que esté en marcha. Con Docker en WSL, comprueba `docker compose ps` dentro de WSL; si tu distribución con Docker no es la predeterminada, ponla en `config.json` (`"wsl_distro"`) |
| La app de escritorio pide elegir la carpeta, o dice que falta `.env` | Elige la carpeta raíz del proyecto (la que tiene `docker-compose.yml`). Si es un equipo nuevo, haz antes los pasos 1 a 3 de la instalación |
| VmmemWSL ocupa demasiada RAM | [Limitar la RAM](#limitar-la-ram) |
| El modelo local falla tras cambiar `OLLAMA_MODEL` | No cabe en su tope: sube `OLLAMA_MEM_LIMIT` |
| Todo va lento | Comprueba la RAM libre. Con poca memoria, quita `COMPOSE_PROFILES=pronunciation` o usa una clave de nube, que evita cargar el modelo local |

## Desarrollo
Las pruebas y las reglas del código están en [docs/TECNICO.md](docs/TECNICO.md#desarrollo). En resumen:
```bash
docker compose exec backend sh -c "python -m pytest && ruff check . && mypy app"
docker compose exec frontend sh -c "npx vitest run && npx tsc -b && npx eslint ."
```

## Modelos de terceros
La app descarga estos modelos durante la instalación; cada uno tiene su propia licencia:
- [Whisper](https://github.com/openai/whisper) vía [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) vía [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx)
- [wav2vec2-lv-60-espeak-cv-ft](https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft)
- [Silero VAD](https://github.com/snakers4/silero-vad)
- [Gemma](https://ai.google.dev/gemma/terms) vía [Ollama](https://ollama.com)

## Licencia
El código de este repositorio se publica bajo la [licencia MIT](LICENSE). Los modelos de arriba no forman parte del repositorio y siguen sus propias licencias.
