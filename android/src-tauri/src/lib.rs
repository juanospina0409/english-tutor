//! English Tutor for Android. The app is a WebView: its bundled start page (android/ui)
//! asks for the learner's server and then loads the interface from it, like the desktop
//! app does with Docker. No custom commands: the opener plugin only opens the APK of a new
//! version in the browser.

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .run(tauri::generate_context!())
        .expect("error while running English Tutor");
}
