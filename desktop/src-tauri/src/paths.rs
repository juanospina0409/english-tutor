//! Paths and Docker messages: plain functions, std only, so they can be tested without a window:
//! `cargo test`, or anywhere with `rustc --test src/paths.rs`.

use std::path::{Path, PathBuf};

/// The project's own compose file, not any folder with a docker-compose.yml.
pub fn is_project(path: &Path) -> bool {
    std::fs::read_to_string(path.join("docker-compose.yml"))
        .is_ok_and(|text| text.lines().any(|line| line.trim_end() == "name: english-tutor"))
}

/// /mnt/d/me/english-tutor -> D:\me\english-tutor; other paths unchanged.
pub fn to_windows(path: &Path) -> PathBuf {
    let text = path.to_string_lossy();
    if let Some(rest) = text.strip_prefix("/mnt/") {
        let (drive, tail) = rest.split_once('/').unwrap_or((rest, ""));
        if drive.len() == 1 {
            return PathBuf::from(format!("{}:\\{}", drive.to_uppercase(), tail.replace('/', "\\")));
        }
    }
    path.to_path_buf()
}

/// `\\?\D:\x` -> `D:\x` and `\\?\UNC\server\x` -> `\\server\x`: wsl.exe --cd and docker do not
/// accept the long form.
pub fn strip_verbatim(path: PathBuf) -> PathBuf {
    let text = path.to_string_lossy();
    if let Some(rest) = text.strip_prefix(r"\\?\UNC\") {
        return PathBuf::from(format!(r"\\{rest}"));
    }
    match text.strip_prefix(r"\\?\") {
        Some(rest) => PathBuf::from(rest),
        None => path,
    }
}

/// The folders in the ConfigFiles of `docker compose ls`: "/mnt/d/a/docker-compose.yml,...".
pub fn config_folders(config_files: &str) -> Vec<PathBuf> {
    config_files
        .split(',')
        .filter_map(|file| file.trim().rfind(['/', '\\']).map(|end| &file.trim()[..end]))
        .map(|folder| to_windows(Path::new(folder)))
        .collect()
}

/// Docker Desktop.exe from its docker.exe (<install>\resources\bin\docker.exe), on any drive.
pub fn docker_desktop_for(docker_exe: &Path) -> Option<PathBuf> {
    Some(docker_exe.parent()?.parent()?.parent()?.join("Docker Desktop.exe"))
}

/// What to do about a failed docker command. `windows`: docker.exe, not Docker inside WSL.
pub fn docker_hint(windows: bool, output: &str) -> &'static str {
    let output = output.to_lowercase(); // "Docker daemon" or "docker daemon", by version
    let has = |texts: &[&str]| texts.iter().any(|t| output.contains(&t.to_lowercase()));
    if has(&["port is already allocated", "address already in use", "ports are not available"]) {
        "Otro programa usa uno de los puertos del tutor (5173, 8000 o 5433). Ciérralo y pulsa Reintentar."
    } else if has(&["ERROR_PATH_NOT_FOUND", "no configuration file provided"]) {
        "Docker no puede leer la carpeta del proyecto. Si está en un disco externo, conéctalo, ejecuta \
         «wsl --shutdown» para que WSL lo detecte y pulsa Reintentar."
    } else if has(&["no space left on device"]) {
        "No queda espacio en el disco donde Docker guarda sus datos (normalmente C:)."
    } else if has(&["POSTGRES_PASSWORD"]) {
        "Falta POSTGRES_PASSWORD en el archivo .env del proyecto (README, Instalación, paso 3)."
    } else if has(&["docker daemon", "dockerDesktopLinuxEngine", "docker_engine"]) {
        if windows {
            "Docker Desktop no está en marcha. Ábrelo, espera a que termine de arrancar y pulsa Reintentar."
        } else {
            "Docker no está en marcha dentro de WSL. Arráncalo (sudo service docker start) y pulsa Reintentar."
        }
    } else if !windows && has(&["execvpe", "bash: not found"]) {
        "La distribución de WSL por defecto no tiene bash. Instala Docker Desktop, o pon en \
         config.json la distribución que tiene Docker (\"wsl_distro\": \"Ubuntu\")."
    } else if !windows && has(&["docker: command not found", "could not be found in this WSL", "Wsl/"]) {
        "No se encontró Docker. Instala Docker Desktop, o Docker dentro de WSL."
    } else {
        "Docker no pudo arrancar el tutor. Comprueba que Docker funciona y pulsa Reintentar."
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wsl_paths_become_windows_paths_on_any_drive() {
        assert_eq!(to_windows(Path::new("/mnt/c/a/b")), PathBuf::from(r"C:\a\b"));
        assert_eq!(to_windows(Path::new("/mnt/d/a")), PathBuf::from(r"D:\a"));
        assert_eq!(to_windows(Path::new("/mnt/e")), PathBuf::from(r"E:\"));
        assert_eq!(to_windows(Path::new(r"D:\a")), PathBuf::from(r"D:\a"));
        assert_eq!(to_windows(Path::new("/home/me")), PathBuf::from("/home/me"));
    }

    #[test]
    fn verbatim_prefixes_are_removed() {
        assert_eq!(strip_verbatim(r"\\?\D:\a".into()), PathBuf::from(r"D:\a"));
        assert_eq!(strip_verbatim(r"\\?\UNC\nas\a".into()), PathBuf::from(r"\\nas\a"));
        assert_eq!(strip_verbatim(r"D:\a".into()), PathBuf::from(r"D:\a"));
    }

    #[test]
    fn compose_ls_gives_the_project_folders() {
        assert_eq!(
            config_folders("/mnt/d/tutor/docker-compose.yml,/mnt/c/old/docker-compose.yml"),
            [PathBuf::from(r"D:\tutor"), PathBuf::from(r"C:\old")]
        );
        assert_eq!(config_folders(r"E:\my tutor\docker-compose.yml"), [PathBuf::from(r"E:\my tutor")]);
        assert!(config_folders("").is_empty());
    }

    #[test]
    fn only_the_tutor_folder_is_accepted() {
        let dir = std::env::temp_dir().join(format!("tutor-paths-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        assert!(!is_project(&dir));
        std::fs::write(dir.join("docker-compose.yml"), "name: other\r\n").unwrap();
        assert!(!is_project(&dir));
        std::fs::write(dir.join("docker-compose.yml"), "# x\r\nname: english-tutor\r\n").unwrap();
        assert!(is_project(&dir));
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn hints_name_the_real_problem() {
        let hint = |text| docker_hint(false, text);
        assert!(hint("no configuration file provided: not found").contains("carpeta del proyecto"));
        assert!(hint("Error code: Wsl/ERROR_PATH_NOT_FOUND").contains("disco externo"));
        assert!(hint("bash: line 1: docker: command not found").contains("No se encontró Docker"));
        assert!(hint("Bind for 127.0.0.1:5173 failed: port is already allocated").contains("puertos"));
        assert!(hint("failed to solve: not found").contains("no pudo arrancar"));
        assert!(docker_hint(true, "Cannot connect to the Docker daemon").contains("Docker Desktop"));
    }

    #[cfg(windows)]
    #[test]
    fn docker_desktop_is_found_on_any_drive() {
        assert_eq!(
            docker_desktop_for(Path::new(r"D:\Docker\resources\bin\docker.exe")),
            Some(PathBuf::from(r"D:\Docker\Docker Desktop.exe"))
        );
    }
}
