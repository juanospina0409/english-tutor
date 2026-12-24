// Only for `tauri dev` on a computer; the phone starts from lib.rs.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    english_tutor_android_lib::run()
}
