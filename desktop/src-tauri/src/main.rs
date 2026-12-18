//! English Tutor as a floating window: always on top, frameless and draggable, shown and
//! hidden from the tray icon or Ctrl+Shift+E. The app itself still runs in Docker inside
//! WSL: this program starts it (`docker compose up -d`) and shows http://127.0.0.1:5173.

// No console window in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::{Path, PathBuf};
use std::process::Command;

use serde::{Deserialize, Serialize};
use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager, WebviewWindow, WindowEvent};
use tauri_plugin_global_shortcut::ShortcutState;
use tauri_plugin_window_state::StateFlags;

const APP_ORIGIN: &str = "http://127.0.0.1:5173";
const SHORTCUT: &str = "ctrl+shift+e";
/// CREATE_NO_WINDOW: run wsl.exe without flashing a console.
#[cfg(windows)]
const NO_WINDOW: u32 = 0x0800_0000;

/// %APPDATA%\local.englishtutor.desktop\config.json; written on the first run.
#[derive(Serialize, Deserialize)]
struct Config {
    /// The english-tutor folder (the one with docker-compose.yml).
    repo: PathBuf,
}

fn default_repo() -> PathBuf {
    // Built in Docker (desktop-build in docker-compose.yml): the repository's WSL path,
    // e.g. /mnt/c/Users/me/english-tutor, which `wsl.exe --cd` accepts as it is.
    if let Some(repo) = option_env!("ENGLISH_TUTOR_REPO").filter(|r| !r.is_empty()) {
        return PathBuf::from(repo);
    }
    // Built on Windows: desktop/src-tauri -> the repository.
    let here = Path::new(env!("CARGO_MANIFEST_DIR")).join("..").join("..");
    strip_verbatim(here.canonicalize().unwrap_or(here))
}

fn load_config(app: &AppHandle) -> Config {
    let path = app.path().app_config_dir().map(|dir| dir.join("config.json"));
    if let Ok(path) = &path {
        if let Some(config) = std::fs::read(path).ok().and_then(|b| serde_json::from_slice(&b).ok()) {
            return config;
        }
    }
    let config = Config { repo: default_repo() };
    if let Ok(path) = path {
        let _ = std::fs::create_dir_all(path.parent().unwrap_or(Path::new(".")));
        let _ = std::fs::write(&path, serde_json::to_vec_pretty(&config).unwrap_or_default());
    }
    config
}

/// canonicalize() gives \\?\C:\..., which wsl.exe --cd does not accept.
fn strip_verbatim(path: PathBuf) -> PathBuf {
    let text = path.to_string_lossy();
    match text.strip_prefix(r"\\?\") {
        Some(rest) => PathBuf::from(rest),
        None => path,
    }
}

/// `docker compose <args>` in WSL, from the repository folder. Err: what went wrong.
fn compose(repo: &Path, args: &str) -> Result<(), String> {
    let mut command = Command::new("wsl.exe");
    command
        .arg("--cd")
        .arg(repo)
        .args(["-e", "bash", "-lc", &format!("docker compose {args}")]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(NO_WINDOW);
    }
    let output = command.output().map_err(|e| format!("wsl.exe: {e}"))?;
    if output.status.success() {
        return Ok(());
    }
    let stderr = String::from_utf8_lossy(&output.stderr);
    let tail: Vec<&str> = stderr.lines().rev().take(4).collect();
    Err(tail.into_iter().rev().collect::<Vec<_>>().join("\n"))
}

/// Starts whatever is stopped (idempotent); the startup page waits for the app.
fn start_backend(app: &AppHandle) {
    let repo = load_config(app).repo;
    let handle = app.clone();
    std::thread::spawn(move || {
        if let Err(detail) = compose(&repo, "up -d") {
            if let Some(window) = handle.get_webview_window("main") {
                let detail = serde_json::to_string(&detail).unwrap_or_default();
                let _ = window.eval(&format!("window.showStartError?.({detail})"));
                let _ = window.show();
            }
        }
    });
}

/// "Apagar": hide the window at once, stop the containers (frees the RAM), then quit.
fn shut_down(app: &AppHandle) {
    if let Some(window) = main_window(app) {
        let _ = window.hide();
    }
    let repo = load_config(app).repo;
    let handle = app.clone();
    std::thread::spawn(move || {
        let _ = compose(&repo, "stop");
        handle.exit(0);
    });
}

/// The "⏻" button of the app's title bar (frontend/src/desktop/window.ts).
#[tauri::command]
fn shutdown(app: AppHandle) {
    shut_down(&app);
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
        .invoke_handler(tauri::generate_handler![shutdown])
        .setup(|app| {
            let handle = app.handle();
            build_tray(handle)?;
            if let Some(window) = main_window(handle) {
                allow_microphone(&window);
            }
            start_backend(handle);
            Ok(())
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
