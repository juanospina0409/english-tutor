# Publicar una versión de la app de escritorio

Las apps instaladas buscan versiones nuevas al abrirse en
`https://github.com/juanospina0409/english-tutor/releases/latest/download/latest.json` y solo instalan
lo que viene **firmado con la clave del proyecto**. Este documento es para quien publica versiones.

> Esto publica solo la **app de escritorio** (`desktop/`: la ventana, la bandeja, el actualizador).
> La interfaz y el backend corren en Docker desde la carpeta de cada persona: les llegan con
> `git pull` y `docker compose up -d --build`. Si una versión de la app necesita cambios en
> `frontend/` o `backend/`, dilo en las notas del release.

## Configuración (una sola vez)

1. **El repositorio debe ser público.** Las apps descargan `latest.json` y el instalador sin
   credenciales; en un repositorio privado la descarga falla y nadie recibe actualizaciones.

2. **La clave de firma.** Ya está generada:

   | Archivo | Qué es | Dónde va |
   |---|---|---|
   | `%USERPROFILE%\.tauri\english-tutor.key` | Clave privada | Secreto de GitHub. **Nunca en el repositorio** |
   | `%USERPROFILE%\.tauri\english-tutor.key.password` | Su contraseña | Secreto de GitHub |
   | `%USERPROFILE%\.tauri\english-tutor.key.pub` | Clave pública | Ya está en `desktop/src-tauri/tauri.conf.json` (`plugins.updater.pubkey`) |

   **Guarda la clave privada y la contraseña en un gestor de contraseñas.** Si se pierden, las apps
   ya instaladas no aceptarán ninguna versión nueva: habría que generar otra clave y que cada
   persona reinstale a mano. Si se filtran, cualquiera podría firmar una "actualización": genera
   otra clave, publica una versión con la nueva clave pública y borra los secretos viejos.

3. **Los secretos en GitHub.** En el repositorio: *Settings → Secrets and variables → Actions →
   New repository secret*:
   - `TAURI_SIGNING_PRIVATE_KEY`: el contenido completo de `english-tutor.key`.
   - `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`: el contenido de `english-tutor.key.password`.

   En PowerShell, para copiarlos al portapapeles:
   ```powershell
   Get-Content $HOME\.tauri\english-tutor.key -Raw | Set-Clipboard
   Get-Content $HOME\.tauri\english-tutor.key.password -Raw | Set-Clipboard
   ```

4. **Permisos de Actions.** *Settings → Actions → General → Workflow permissions*: el workflow
   pide `contents: write` por sí mismo; si la organización lo restringe, elige *Read and write*.

## Cada versión

**Antes de etiquetar,** prueba el instalador local como en un equipo ajeno: cierra la app con ⏻,
aparta `%APPDATA%\local.englishtutor.desktop\config.json` y ábrela. Pruébalo también en un equipo con
Docker Desktop cerrado.

1. Con los cambios ya en `main` y el árbol limpio, desde la raíz del proyecto (Git Bash o WSL):
   ```bash
   scripts/release.sh 0.2.0
   git push origin HEAD v0.2.0
   ```
   El script pone la versión en `tauri.conf.json`, `Cargo.toml`, `Cargo.lock` y `package.json`,
   hace el commit y crea la etiqueta. La versión debe ser **mayor** que la publicada: el
   actualizador ignora las iguales o menores.

2. La etiqueta lanza [Release desktop app](.github/workflows/release-desktop.yml) (unos 15-20
   minutos la primera vez). Pasa las pruebas, compila en Windows, firma y crea un **borrador** de release con:
   - `English.Tutor_0.2.0_x64-setup.exe`: el instalador.
   - `….exe.sig`: su firma.
   - `latest.json`: lo que consultan las apps instaladas.

3. En *Releases*, abre el borrador, escribe qué cambia y pulsa **Publish release**. Desde ese
   momento las apps abiertas por primera vez ven el aviso *Hay una versión nueva*.

Si el workflow falla en «Tag and app version agree», la etiqueta no coincide con
`tauri.conf.json`: bórrala (`git tag -d v0.2.0 && git push origin :v0.2.0`) y usa el script.

## Firma de Windows (opcional)

La firma del actualizador no es la firma de código de Windows: sin esta, SmartScreen avisa
«Windows protegió su PC» la primera vez que alguien instala. Quitar el aviso requiere un
certificado de firma de código (de pago, o Azure Trusted Signing) y configurarlo en
`bundle.windows` de `tauri.conf.json`.
