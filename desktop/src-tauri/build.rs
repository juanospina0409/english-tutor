fn main() {
    // Baked into the binary as the default repository path (see default_repo in main.rs).
    println!("cargo:rerun-if-env-changed=ENGLISH_TUTOR_REPO");
    // Declares the app's own commands, so a capability can allow them ("allow-shutdown").
    let manifest = tauri_build::AppManifest::new().commands(&[
        "shutdown",
        "start_backend",
        "choose_repo",
        "set_theme",
        "check_update",
        "install_update",
    ]);
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(manifest))
        .expect("tauri build script")
}
