# English Tutor en la nube (Oracle Cloud Always Free)

Cómo dejar el tutor corriendo en un servidor gratuito de Oracle para usarlo desde el móvil o cualquier navegador, sin tener el PC encendido.

## Qué cambia respecto al PC
| | En tu PC (`docker-compose.yml`) | En la nube (`docker-compose.cloud.yml`) |
|---|---|---|
| Tutor | Gemini/Groq, con Ollama de respaldo | **Solo Gemini/Groq**: no hay RAM para Ollama |
| Acceso | Solo desde el propio PC | Desde internet, **con clave** (`APP_TOKEN`) |
| HTTPS | No hace falta | Caddy saca el certificado solo |
| Voz y pronunciación | Local | Igual, local en el servidor |

**Sin el modelo local no hay respaldo.** Si se acaba la cuota gratuita de Gemini y de Groq, el tutor no responde hasta que se renueve. Pon **las dos claves**: así una cubre a la otra, y Groq además transcribe tu voz, que en 2 núcleos ARM va mucho más rápido que el Whisper local.

## Lo que necesitas
- Una cuenta de [Oracle Cloud](https://www.oracle.com/cloud/free/). Pide tarjeta para verificar tu identidad, pero los recursos *Always Free* no se cobran.
- Un nombre de dominio para el certificado HTTPS. Gratis en [DuckDNS](https://www.duckdns.org): entras con tu cuenta de Google o GitHub y creas, por ejemplo, `mitutor.duckdns.org`.
- Las claves de [Gemini](https://aistudio.google.com/apikey) y [Groq](https://console.groq.com/keys). Puedes escribirlas en la app la primera vez que la abras; no hace falta ponerlas en el servidor.

## 1. Crea la máquina virtual
1. En la consola de Oracle: **Compute → Instances → Create instance**.
2. **Image:** Canonical Ubuntu 24.04.
3. **Shape:** *Change shape* → **Ampere** → `VM.Standard.A1.Flex` con **2 OCPU y 12 GB** de memoria. Es lo máximo gratuito en cuentas nuevas; si tu cuenta todavía permite 4 OCPU y 24 GB, mejor.
4. **Networking:** deja que cree una VCN nueva con subred pública y marca *Assign a public IPv4 address*.
5. **SSH keys:** descarga la clave privada (o sube la tuya). La necesitas para entrar.
6. **Boot volume:** sube el tamaño a **100 GB** (el gratuito llega a 200 GB en total). El de por defecto, ~47 GB, se queda justo con las imágenes y los modelos.
7. **Create.** Si sale *Out of capacity*, prueba otro *Availability domain* o vuelve a intentarlo más tarde; a veces tarda días en haber hueco.

Apunta la **IP pública** de la instancia.

## 2. Abre los puertos 80 y 443
Hay que abrirlos en **dos sitios**:

**En Oracle:** en la instancia, entra en la subred → *Security Lists* → la lista por defecto → **Add Ingress Rules**:
- Source CIDR `0.0.0.0/0`, protocolo TCP, puerto de destino `80,443`.
- La misma regla con protocolo UDP y puerto `443` (HTTP/3, opcional).

**En la propia máquina:** las imágenes de Ubuntu de Oracle traen un cortafuegos que bloquea todo menos SSH. Entra por SSH (`ssh -i tu-clave.key ubuntu@IP`) y ejecuta:
```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p udp --dport 443 -j ACCEPT
sudo netfilter-persistent save
```

## 3. Apunta tu dominio a la máquina
En DuckDNS escribe la IP pública en tu subdominio y pulsa *update ip*. Comprueba desde tu PC que `ping mitutor.duckdns.org` responde con esa IP.

## 4. Instala Docker
En la máquina, por SSH:
```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
exit   # vuelve a entrar para que el grupo surta efecto
```

## 5. Instala el tutor
```bash
git clone https://github.com/juanospina0409/english-tutor.git
cd english-tutor
cp .env.example .env
nano .env
```
Rellena en `.env`:
- `POSTGRES_PASSWORD`: la salida de `openssl rand -hex 16`.
- `GEMINI_API_KEY` y `GROQ_API_KEY`: opcionales aquí. Si las dejas vacías, la app te las pedirá al abrirla.
- `APP_TOKEN`: la salida de `openssl rand -hex 24`. Es la clave que escribirás en cada dispositivo; guárdala en tu gestor de contraseñas.
- `DOMAIN`: tu dominio, por ejemplo `mitutor.duckdns.org`.
- Deja `COMPOSE_PROFILES=pronunciation` si quieres la evaluación de pronunciación (necesita ~2 GB más de disco y unos minutos la primera vez).

Arranca:
```bash
docker compose -f docker-compose.cloud.yml up -d --build
docker compose -f docker-compose.cloud.yml logs -f models phonemes backend web
```
La primera vez construye las imágenes y descarga los modelos: entre 20 y 40 minutos. Cuando `web` dice `certificate obtained successfully` y `backend` dice `Application startup complete`, está listo.

## 6. Ábrelo desde el móvil
**Con la app de Android (recomendado):** instálala desde GitHub Releases ([README, «App para Android»](../README.md#app-para-android)) y escribe tu dominio cuando la abras por primera vez.

**O desde el navegador:** Abre `https://mitutor.duckdns.org` en Chrome, escribe tu `APP_TOKEN` y acepta el permiso del micrófono. Si no pusiste claves en `.env`, la app te pide ahora al menos una (Gemini o Groq): se comprueba con el proveedor y se guarda cifrada en el servidor, así que sirve para todos tus dispositivos. El móvil recuerda la sesión durante un año. Para tenerlo como app: menú ⋮ → **Añadir a pantalla de inicio**.

## Mantenimiento
| Para | Comando (en `~/english-tutor`) |
|---|---|
| Actualizar tras un `git pull` | `docker compose -f docker-compose.cloud.yml up -d --build` |
| Ver errores | `docker compose -f docker-compose.cloud.yml logs backend` |
| Apagar | `docker compose -f docker-compose.cloud.yml stop` |
| Copias de la base de datos | se guardan solas cada día en `~/english-tutor/backups` |

Para no escribir `-f` cada vez: `echo 'COMPOSE_FILE=docker-compose.cloud.yml' >> .env`.

**Cambiar la clave:** edita `APP_TOKEN` en `.env` y ejecuta `docker compose -f docker-compose.cloud.yml up -d`. Todos los dispositivos tendrán que volver a escribirla.

## Seguridad
- Solo Caddy (puertos 80 y 443) es accesible desde internet. La base de datos y el backend solo se ven dentro de Docker.
- Sin la clave no se puede usar nada de la API, tampoco el WebSocket de voz. Un intento fallido tarda 1 s, y con una clave de 48 caracteres hexadecimales es imposible adivinarla.
- El móvil guarda una cookie `HttpOnly` y `Secure` derivada de la clave, no la clave misma.
- Las claves de IA escritas en la app se guardan cifradas en la base de datos y nunca se devuelven: la app solo muestra sus 4 últimos caracteres.
- Oracle puede **recuperar instancias Always Free inactivas** (CPU muy baja durante 7 días). Si la usas poco y desaparece, vuelve a crearla; tus datos están en `backups/`, así que cópialos a tu PC de vez en cuando:
  ```bash
  scp -i tu-clave.key -r ubuntu@IP:english-tutor/backups ./backups-nube
  ```
