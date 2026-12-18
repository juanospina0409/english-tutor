# Stops English Tutor's containers to free RAM (about 4-7 GB). Your data stays in the
# database volume; start it again with the "English Tutor" shortcut.
# Only this project's containers are stopped: other Docker containers and WSL keep running.
$ErrorActionPreference = 'Stop'

$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$shell = New-Object -ComObject WScript.Shell

# One quoted string: Start-Process joins an argument array without quoting.
$proc = Start-Process wsl.exe -ArgumentList "--cd `"$root`" -e bash -lc `"docker compose stop`"" `
    -WindowStyle Hidden -Wait -PassThru
if ($proc.ExitCode -eq 0) {
    [void]$shell.Popup('English Tutor se ha detenido.', 5, 'English Tutor', 64)
} else {
    [void]$shell.Popup("No se pudo detener English Tutor (codigo $($proc.ExitCode)).", 0, 'English Tutor', 16)
}
