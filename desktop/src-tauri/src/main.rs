//! English Tutor as a floating window: always on top, frameless and draggable, shown and
//! hidden from the tray icon or Ctrl+Shift+E. The app itself runs in Docker from the
//! project folder: this program starts it (`docker compose up -d`) with Docker Desktop, which
//! it opens if needed, or, without it, Docker inside WSL, and shows http://127.0.0.1:5173.
//! New versions come from GitHub Releases, signed (tauri-plugin-updater; see RELEASING.md).

// No console window in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod paths;

use std::path::{Path, PathBuf};
use std::process::{Command, Output};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager, State, Theme, WebviewWindow, WindowEvent};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_global_shortcut::{GlobalShortcutExt, ShortcutState};
use tauri_plugin_updater::{Update, UpdaterExt};
use tauri_plugin_window_state::StateFlags;

use paths::{config_folders, docker_desktop_for, docker_hint, is_project, strip_verbatim, to_windows};

const APP_ORIGIN: &str = "http://127.0.0.1:5173";
const SHORTCUT: &str = "ctrl+shift+e";
/// CREATE_NO_WINDOW: run docker / wsl.exe without flashing a console.
#[cfg(windows)]
const NO_WINDOW: u32 = 0x0800_0000;
/// How long Docker Desktop may take to start.
const DOCKER_START: Duration = Duration::from_secs(180);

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

/// The project folder the learner chose or the app found before, if it is still there.
fn saved_folder(app: &AppHandle) -> Option<PathBuf> {
    load_config(app).repo.as_deref().map(to_windows).filter(|r| is_project(r))
}

/// The project folder: the saved one, else the one its containers were created from (first
/// start, or the folder was moved). None: the learner chooses it.
fn project_folder(app: &AppHandle, docker: &Docker) -> Option<PathBuf> {
    if let Some(repo) = saved_folder(app) {
        return Some(repo);
    }
    #[cfg_attr(not(debug_assertions), allow(unused_mut))]
    let mut candidates = docker.project_folders();
    // Development builds only: a path baked into a release exists on no other computer, and
    // would make a local build work where the published one does not.
    #[cfg(debug_assertions)]
    candidates.push(Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join(".."));
    let found = candidates
        .into_iter()
        .map(|p| strip_verbatim(p.canonicalize().unwrap_or(p)))
        .find(|p| is_project(p))?;
    let mut config = load_config(app);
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

/// Where Docker runs on this computer.
enum Docker {
    /// docker.exe (Docker Desktop).
    Windows(PathBuf),
    /// Docker Engine inside WSL: this distribution, or the default one.
    Wsl(Option<String>),
}

impl Docker {
    fn find(app: &AppHandle) -> Self {
        match docker_exe() {
            Some(exe) => Self::Windows(exe),
            None => Self::Wsl(load_config(app).wsl_distro),
        }
    }

    fn is_windows(&self) -> bool {
        matches!(self, Self::Windows(_))
    }

    /// Runs `docker <args>`, from a folder if given. The args are fixed words: no quoting.
    fn run(&self, folder: Option<&Path>, args: &[&str]) -> std::io::Result<Output> {
        let mut command = match self {
            Self::Windows(exe) => {
                let mut c = Command::new(exe);
                c.args(args);
                if let Some(folder) = folder {
                    c.current_dir(folder);
                }
                c
            }
            Self::Wsl(distro) => {
                let mut c = Command::new("wsl.exe");
                if let Some(distro) = distro {
                    c.args(["-d", distro]);
                }
                if let Some(folder) = folder {
                    c.arg("--cd").arg(folder);
                }
                c.args(["-e", "bash", "-lc", &format!("docker {}", args.join(" "))]);
                c
            }
        };
        hide_console(&mut command);
        command.output()
    }

    fn answers(&self) -> bool {
        self.run(None, &["info"]).is_ok_and(|o| o.status.success())
    }

    /// Opens Docker Desktop if it is closed and waits for it. Docker inside WSL starts with WSL.
    fn ensure_running(&self) -> Result<(), String> {
        let Self::Windows(exe) = self else { return Ok(()) };
        if self.answers() {
            return Ok(());
        }
        let closed = || docker_hint(true, "docker daemon").to_string();
        let desktop = docker_desktop_for(exe).filter(|d| d.is_file()).ok_or_else(closed)?;
        Command::new(desktop).spawn().map_err(|e| format!("No se pudo abrir Docker Desktop: {e}"))?;
        let start = Instant::now();
        while start.elapsed() < DOCKER_START {
            std::thread::sleep(Duration::from_secs(3));
            if self.answers() {
                return Ok(());
            }
        }
        Err(closed())
    }

    /// The folders the project's containers were created from.
    fn project_folders(&self) -> Vec<PathBuf> {
        #[derive(Deserialize)]
        #[serde(rename_all = "PascalCase")]
        struct Project {
            name: String,
            config_files: String,
        }
        let Ok(output) = self.run(None, &["compose", "ls", "-a", "--format", "json"]) else {
            return Vec::new();
        };
        serde_json::from_slice::<Vec<Project>>(&output.stdout)
            .unwrap_or_default()
            .iter()
            .filter(|p| p.name == "english-tutor")
            .flat_map(|p| config_folders(&p.config_files))
            .collect()
    }
}

/// docker.exe from the PATH or, if this session predates its installation, from its folder.
fn docker_exe() -> Option<PathBuf> {
    let path = std::env::var_os("PATH").unwrap_or_default();
    let installed = [("ProgramFiles", r"Docker\Docker"), ("LOCALAPPDATA", r"Programs\DockerDesktop")]
        .into_iter()
        .filter_map(|(var, dir)| Some(PathBuf::from(std::env::var_os(var)?).join(dir).join(r"resources\bin")));
    std::env::split_paths(&path)
        .filter(|dir| dir.is_absolute())
        .chain(installed)
        .map(|dir| dir.join("docker.exe"))
        .find(|exe| exe.is_file())
}

/// wsl.exe writes its own errors in UTF-16.
fn decode(raw: &[u8]) -> String {
    if raw.len() > 1 && raw[1] == 0 {
        let wide: Vec<u16> = raw.chunks_exact(2).map(|c| u16::from_le_bytes([c[0], c[1]])).collect();
        String::from_utf16_lossy(&wide)
    } else {
        String::from_utf8_lossy(raw).into_owned()
    }
}

/// `docker compose <args>` from the project folder. Err: what went wrong and what to do; the
/// whole output stays in start.log, next to config.json.
fn compose(app: &AppHandle, docker: &Docker, repo: &Path, args: &[&str]) -> Result<(), String> {
    let args = [&["compose"], args].concat();
    let output = docker.run(Some(repo), &args).map_err(|e| format!("No se pudo ejecutar Docker: {e}"))?;
    if output.status.success() {
        return Ok(());
    }
    // wsl.exe writes some of its errors to stdout.
    let text = format!("{}\n{}", decode(&output.stdout), decode(&output.stderr));
    let lines: Vec<&str> = text.lines().filter(|l| !l.trim().is_empty()).collect();
    let tail = lines[lines.len().saturating_sub(3)..].join("\n");
    let mut message = format!("{}\n\n{tail}", docker_hint(docker.is_windows(), &text));
    if let Some(log) = config_path(app).map(|p| p.with_file_name("start.log")) {
        let place = if docker.is_windows() { "Docker Desktop" } else { "WSL" };
        let report = format!(
            "English Tutor {} | {place} | {}\ndocker {}: {}\n\n{text}",
            app.package_info().version,
            repo.display(),
            args.join(" "),
            output.status
        );
        let _ = std::fs::create_dir_all(log.parent().unwrap_or(Path::new(".")));
        if std::fs::write(&log, report).is_ok() {
            message.push_str(&format!("\n\nDetalle completo: {}", log.display()));
        }
    }
    Err(message)
}

/// Called by the startup page: start whatever is stopped (idempotent). The page waits for
/// the app on its own; the first start on a new PC downloads ~6 GB and takes 15-30 min.
#[tauri::command]
async fn start_backend(app: AppHandle) -> Result<(), StartError> {
    tauri::async_runtime::spawn_blocking(move || {
        let docker = Docker::find(&app);
        docker.ensure_running().map_err(|detail| StartError::new("docker", detail))?;
        let repo = project_folder(&app, &docker).ok_or_else(|| {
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
        compose(&app, &docker, &repo, &["up", "-d"]).map_err(|detail| StartError::new("docker", detail))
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
                format!("{} no es la carpeta de english-tutor. Elige la que contiene su docker-compose.yml.", picked.display()),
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
        if let Some(repo) = saved_folder(&handle) {
            let _ = compose(&handle, &Docker::find(&handle), &repo, &["stop"]);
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
            // Another program may own the shortcut: the app still opens, and the tray icon works.
            let _ = handle.global_shortcut().register(SHORTCUT);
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
