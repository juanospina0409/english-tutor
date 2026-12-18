//! English Tutor as a floating window: always on top, frameless and draggable, shown and
//! hidden from the tray icon or Ctrl+Shift+E. The app itself runs in Docker from the
//! project folder: this program starts it (`docker compose up -d`) with Docker Desktop or,
//! without it, Docker inside WSL, and shows http://127.0.0.1:5173.
//! New versions come from GitHub Releases, signed (tauri-plugin-updater; see RELEASING.md).

// No console window in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::Mutex;

use serde::{Deserialize, Serialize};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager, State, Theme, WebviewWindow, WindowEvent};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_global_shortcut::ShortcutState;
use tauri_plugin_updater::{Update, UpdaterExt};
use tauri_plugin_window_state::StateFlags;

const APP_ORIGIN: &str = "http://127.0.0.1:5173";
const SHORTCUT: &str = "ctrl+shift+e";
/// CREATE_NO_WINDOW: run docker / wsl.exe without flashing a console.
#[cfg(windows)]
const NO_WINDOW: u32 = 0x0800_0000;

/// %APPDATA%\local.englishtutor.desktop\config.json
#[derive(Serialize, Deserialize, Default)]
struct Config {
    /// The english-tutor folder (the one with docker-compose.yml), as a Windows path.
    #[serde(default)]
    repo: Option<PathBuf>,
    /// WSL distribution with Docker, when Docker Desktop is not installed. None: the default.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    wsl_distro: Option<String>,
    /// "light" or "dark", as chosen in the app. None: the system's.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    theme: Option<String>,
}

/// What the startup page shows when the app cannot start (desktop/ui/index.html).
#[derive(Serialize)]
struct StartError {
    /// no_repo | no_env | docker | cancelled
    kind: &'static str,
    detail: String,
}

impl StartError {
    fn new(kind: &'static str, detail: impl Into<String>) -> Self {
        Self { kind, detail: detail.into() }
    }
}

fn config_path(app: &AppHandle) -> Option<PathBuf> {
    app.path().app_config_dir().ok().map(|dir| dir.join("config.json"))
}

fn load_config(app: &AppHandle) -> Config {
    config_path(app)
        .and_then(|path| std::fs::read(path).ok())
        .and_then(|bytes| serde_json::from_slice(&bytes).ok())
        .unwrap_or_default()
}

fn save_config(app: &AppHandle, config: &Config) {
    if let Some(path) = config_path(app) {
        let _ = std::fs::create_dir_all(path.parent().unwrap_or(Path::new(".")));
        let _ = std::fs::write(&path, serde_json::to_vec_pretty(config).unwrap_or_default());
    }
}

fn is_project(path: &Path) -> bool {
    path.join("docker-compose.yml").is_file()
}

/// /mnt/c/Users/me/english-tutor -> C:\Users\me\english-tutor; other paths unchanged.
fn to_windows(path: &Path) -> PathBuf {
    let text = path.to_string_lossy();
    if let Some(rest) = text.strip_prefix("/mnt/") {
        let (drive, tail) = rest.split_once('/').unwrap_or((rest, ""));
        if drive.len() == 1 {
            return PathBuf::from(format!("{}:\\{}", drive.to_uppercase(), tail.replace('/', "\\")));
        }
    }
    path.to_path_buf()
}

/// canonicalize() gives \\?\C:\..., which wsl.exe --cd does not accept.
fn strip_verbatim(path: PathBuf) -> PathBuf {
    let text = path.to_string_lossy();
    match text.strip_prefix(r"\\?\") {
        Some(rest) => PathBuf::from(rest),
        None => path,
    }
}

/// The project folder: the one saved, else the one this was built from if it exists on
/// this PC (it does not on another PC: then the learner chooses it).
fn project_folder(app: &AppHandle) -> Option<PathBuf> {
    let mut config = load_config(app);
    if let Some(repo) = config.repo.as_deref().map(to_windows).filter(|r| is_project(r)) {
        return Some(repo);
    }
    let built_from = [
        option_env!("ENGLISH_TUTOR_REPO").filter(|r| !r.is_empty()).map(PathBuf::from),
        Some(Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join("..")),
    ];
    let found = built_from
        .into_iter()
        .flatten()
        .map(|p| to_windows(&p))
        .map(|p| strip_verbatim(p.canonicalize().unwrap_or(p)))
        .find(|p| is_project(p))?;
    config.repo = Some(found.clone());
    save_config(app, &config);
    Some(found)
}

fn hide_console(command: &mut Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(NO_WINDOW);
    }
    #[cfg(not(windows))]
    let _ = command;
}

/// Docker Desktop puts docker.exe on the Windows PATH; Docker Engine inside WSL does not.
fn docker_on_windows() -> bool {
    let mut command = Command::new("docker");
    command.arg("--version");
    hide_console(&mut command);
    command.output().map(|o| o.status.success()).unwrap_or(false)
}

/// `docker compose <args>` from the project folder. Err: what went wrong and what to do.
fn compose(app: &AppHandle, repo: &Path, args: &[&str]) -> Result<(), String> {
    let windows = docker_on_windows();
    let mut command = if windows {
        let mut c = Command::new("docker");
        c.arg("compose").args(args).current_dir(repo);
        c
    } else {
        let mut c = Command::new("wsl.exe");
        if let Some(distro) = load_config(app).wsl_distro {
            c.args(["-d", &distro]);
        }
        c.arg("--cd").arg(repo);
        c.args(["-e", "bash", "-lc", &format!("docker compose {}", args.join(" "))]);
        c
    };
    hide_console(&mut command);
    let output = command.output().map_err(|e| format!("No se pudo ejecutar Docker: {e}"))?;
    if output.status.success() {
        return Ok(());
    }
    // wsl.exe writes its own errors in UTF-16.
    let raw = &output.stderr;
    let stderr = if raw.len() > 1 && raw[1] == 0 {
        let wide: Vec<u16> = raw.chunks(2).map(|c| u16::from_le_bytes([c[0], *c.get(1).unwrap_or(&0)])).collect();
        String::from_utf16_lossy(&wide)
    } else {
        String::from_utf8_lossy(raw).into_owned()
    };
    let tail: Vec<&str> = stderr.lines().filter(|l| !l.trim().is_empty()).rev().take(3).collect();
    let tail = tail.into_iter().rev().collect::<Vec<_>>().join("\n");
    Err(format!("{}\n\n{tail}", docker_hint(windows, &stderr)))
}

fn docker_hint(windows: bool, stderr: &str) -> &'static str {
    if windows {
        "Abre Docker Desktop, espera a que diga que está en marcha y pulsa Reintentar."
    } else if stderr.contains("execvpe") || stderr.contains("bash") {
        "La distribución de WSL por defecto no tiene bash. Instala Docker Desktop, o pon en \
         config.json la distribución que tiene Docker (\"wsl_distro\": \"Ubuntu\")."
    } else if stderr.contains("not found") || stderr.contains("command") {
        "No se encontró Docker. Instala Docker Desktop, o Docker dentro de WSL."
    } else {
        "Docker no pudo arrancar el tutor. Comprueba que Docker funciona y pulsa Reintentar."
    }
}

/// Called by the startup page: start whatever is stopped (idempotent). The page waits for
/// the app on its own; the first start on a new PC downloads ~6 GB and takes 15-30 min.
#[tauri::command]
async fn start_backend(app: AppHandle) -> Result<(), StartError> {
    tauri::async_runtime::spawn_blocking(move || {
        let repo = project_folder(&app).ok_or_else(|| {
            StartError::new(
                "no_repo",
                "Elige la carpeta del proyecto english-tutor (la que tiene docker-compose.yml). \
                 Si no la tienes en este equipo, clónala y configúrala antes (README, Instalación).",
            )
        })?;
        if !repo.join(".env").is_file() {
            return Err(StartError::new(
                "no_env",
                format!(
                    "Falta el archivo .env en {}. Cópialo de .env.example y pon POSTGRES_PASSWORD \
                     (README, Instalación, pasos 2 y 3).",
                    repo.display()
                ),
            ));
        }
        compose(&app, &repo, &["up", "-d"]).map_err(|detail| StartError::new("docker", detail))
    })
    .await
    .map_err(|e| StartError::new("docker", e.to_string()))?
}

/// Called by the startup page: the learner picks the project folder; it is remembered.
#[tauri::command]
async fn choose_repo(app: AppHandle) -> Result<String, StartError> {
    tauri::async_runtime::spawn_blocking(move || {
        let picked = app
            .dialog()
            .file()
            .set_title("Elige la carpeta english-tutor (la que tiene docker-compose.yml)")
            .blocking_pick_folder()
            .and_then(|p| p.into_path().ok())
            .ok_or_else(|| StartError::new("cancelled", ""))?;
        if !is_project(&picked) {
            return Err(StartError::new(
                "no_repo",
                format!("{} no tiene docker-compose.yml. Elige la carpeta raíz del proyecto.", picked.display()),
            ));
        }
        let mut config = load_config(&app);
        config.repo = Some(picked.clone());
        save_config(&app, &config);
        Ok(picked.display().to_string())
    })
    .await
    .map_err(|e| StartError::new("docker", e.to_string()))?
}

/// "Apagar": hide the window at once, stop the containers (frees the RAM), then quit.
fn shut_down(app: &AppHandle) {
    if let Some(window) = main_window(app) {
        let _ = window.hide();
    }
    let handle = app.clone();
    std::thread::spawn(move || {
        if let Some(repo) = project_folder(&handle) {
            let _ = compose(&handle, &repo, &["stop"]);
        }
        handle.exit(0);
    });
}

/// The "⏻" button of the app's title bar (frontend/src/desktop/window.ts).
#[tauri::command]
fn shutdown(app: AppHandle) {
    shut_down(&app);
}

/// The window's theme: the startup page and native dialogs follow it, and so does the page's
/// prefers-color-scheme. None: the system's.
fn apply_theme(app: &AppHandle, theme: Option<&str>) {
    let theme = match theme {
        Some("dark") => Some(Theme::Dark),
        Some("light") => Some(Theme::Light),
        _ => None,
    };
    if let Some(window) = main_window(app) {
        let _ = window.set_theme(theme);
    }
}

/// The app's theme toggle (frontend/src/theme.ts): remembered for the next start.
#[tauri::command]
fn set_theme(app: AppHandle, theme: String) {
    let mut config = load_config(&app);
    config.theme = matches!(theme.as_str(), "light" | "dark").then_some(theme);
    save_config(&app, &config);
    apply_theme(&app, config.theme.as_deref());
}

/// The update found by check_update, kept for install_update.
#[derive(Default)]
struct PendingUpdate(Mutex<Option<Update>>);

/// What the app shows of a new version.
#[derive(Serialize)]
struct UpdateInfo {
    version: String,
    notes: Option<String>,
}

/// Asks GitHub Releases (plugins.updater in tauri.conf.json) for a newer, signed version.
#[tauri::command]
async fn check_update(app: AppHandle, pending: State<'_, PendingUpdate>) -> Result<Option<UpdateInfo>, String> {
    let update = app
        .updater()
        .map_err(|e| e.to_string())?
        .check()
        .await
        .map_err(|e| format!("No se pudo buscar actualizaciones: {e}"))?;
    let info = update.as_ref().map(|u| UpdateInfo { version: u.version.clone(), notes: u.body.clone() });
    *pending.0.lock().unwrap_or_else(|e| e.into_inner()) = update;
    Ok(info)
}

/// Downloads the update, checks its signature, installs it and restarts the app. The
/// containers keep running: the restarted app finds them up.
#[tauri::command]
async fn install_update(app: AppHandle, pending: State<'_, PendingUpdate>) -> Result<(), String> {
    let update = pending
        .0
        .lock()
        .unwrap_or_else(|e| e.into_inner())
        .take()
        .ok_or("No hay ninguna actualización pendiente.")?;
    update
        .download_and_install(|_, _| {}, || {})
        .await
        .map_err(|e| format!("No se pudo instalar la actualización: {e}"))?;
    app.restart()
}

fn toggle(window: &WebviewWindow) {
    if window.is_visible().unwrap_or(false) && !window.is_minimized().unwrap_or(false) {
        let _ = window.hide();
    } else {
        show(window);
    }
}

fn show(window: &WebviewWindow) {
    let _ = window.show();
    let _ = window.unminimize();
    let _ = window.set_focus();
}

fn main_window(app: &AppHandle) -> Option<WebviewWindow> {
    app.get_webview_window("main")
}

fn build_tray(app: &AppHandle) -> tauri::Result<()> {
    let toggle_item = MenuItem::with_id(app, "toggle", "Mostrar / ocultar (Ctrl+Shift+E)", true, None::<&str>)?;
    let stop_item = MenuItem::with_id(app, "stop", "Apagar English Tutor", true, None::<&str>)?;
    let separator = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(app, &[&toggle_item, &separator, &stop_item])?;

    TrayIconBuilder::with_id("main")
        .icon(app.default_window_icon().cloned().expect("bundle icon"))
        .tooltip("English Tutor")
        .menu(&menu)
        .show_menu_on_left_click(false) // left click toggles, right click opens the menu
        .on_menu_event(|app, event| match event.id().as_ref() {
            "toggle" => main_window(app).iter().for_each(toggle),
            "stop" => shut_down(app),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                main_window(tray.app_handle()).iter().for_each(toggle);
            }
        })
        .build(app)?;
    Ok(())
}

/// Grant the microphone to the app (and only to it) without WebView2's prompt.
#[cfg(windows)]
fn allow_microphone(window: &WebviewWindow) {
    use webview2_com::Microsoft::Web::WebView2::Win32::{
        ICoreWebView2PermissionRequestedEventArgs, COREWEBVIEW2_PERMISSION_KIND,
        COREWEBVIEW2_PERMISSION_KIND_MICROPHONE, COREWEBVIEW2_PERMISSION_STATE_ALLOW,
    };
    use webview2_com::PermissionRequestedEventHandler;

    let _ = window.with_webview(|webview| unsafe {
        let Ok(core) = webview.controller().CoreWebView2() else {
            return;
        };
        let handler = PermissionRequestedEventHandler::create(Box::new(
            |_, args: Option<ICoreWebView2PermissionRequestedEventArgs>| {
                let Some(args) = args else { return Ok(()) };
                let mut kind = COREWEBVIEW2_PERMISSION_KIND::default();
                args.PermissionKind(&mut kind)?;
                let mut uri = windows_core::PWSTR::null();
                args.Uri(&mut uri)?;
                let uri = webview2_com::take_pwstr(uri);
                if kind == COREWEBVIEW2_PERMISSION_KIND_MICROPHONE && uri.starts_with(APP_ORIGIN) {
                    args.SetState(COREWEBVIEW2_PERMISSION_STATE_ALLOW)?;
                }
                Ok(())
            },
        ));
        let mut token = Default::default();
        let _ = core.add_PermissionRequested(&handler, &mut token);
    });
}

#[cfg(not(windows))]
fn allow_microphone(_window: &WebviewWindow) {}

fn main() {
    tauri::Builder::default()
        // First: a second launch only brings the existing window back.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            main_window(app).iter().for_each(show);
        }))
        .plugin(
            tauri_plugin_window_state::Builder::default()
                .with_state_flags(StateFlags::POSITION | StateFlags::SIZE)
                .build(),
        )
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_shortcuts([SHORTCUT])
                .expect("valid shortcut")
                .with_handler(|app, _shortcut, event| {
                    if event.state == ShortcutState::Pressed {
                        main_window(app).iter().for_each(toggle);
                    }
                })
                .build(),
        )
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(PendingUpdate::default())
        .invoke_handler(tauri::generate_handler![
            shutdown,
            start_backend,
            choose_repo,
            set_theme,
            check_update,
            install_update
        ])
        .setup(|app| {
            let handle = app.handle();
            build_tray(handle)?;
            apply_theme(handle, load_config(handle).theme.as_deref());
            if let Some(window) = main_window(handle) {
                allow_microphone(&window);
            }
            Ok(()) // the startup page calls start_backend
        })
        .on_window_event(|window, event| {
            // Alt+F4 hides it like the "–" button; "Apagar" (title bar or tray) quits.
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running English Tutor");
}
