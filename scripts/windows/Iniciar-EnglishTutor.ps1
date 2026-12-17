# Starts English Tutor (Docker Compose inside WSL) and opens it in its own Edge window.
# The window shows "Iniciando..." at once and switches to the app when it answers; the app
# itself shows "Cargando los modelos de voz..." until it can listen and speak.
# Kept ASCII-only: Windows PowerShell 5.1 misreads UTF-8 files without a BOM.
$ErrorActionPreference = 'Stop'

$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$wslRoot = '/mnt/' + $root.Substring(0, 1).ToLower() + ($root.Substring(2) -replace '\\', '/')
$appUrl = 'http://127.0.0.1:5173/'
$starting = ([Uri](Join-Path $PSScriptRoot 'starting.html')).AbsoluteUri + '?app=' + [Uri]::EscapeDataString($appUrl)

function Show-Problem([string]$text) {
    $shell = New-Object -ComObject WScript.Shell
    [void]$shell.Popup($text, 0, 'English Tutor', 16)
}

try {
    Start-Process msedge -ArgumentList "--app=$starting", '--window-size=900,1000'

    # Idempotent: starts whatever is stopped, leaves running containers alone.
    $log = Join-Path $env:TEMP 'english-tutor-start.log'
    # One quoted string: Start-Process joins an argument array without quoting, and bash
    # would get only "cd" as its command.
    $proc = Start-Process wsl.exe -ArgumentList "-e bash -lc `"cd '$wslRoot' && docker compose up -d`"" `
        -WindowStyle Hidden -Wait -PassThru -RedirectStandardError $log
    if ($proc.ExitCode -ne 0) {
        $detail = (Get-Content $log -Tail 5 -ErrorAction SilentlyContinue) -join "`n"
        Show-Problem "No se pudo iniciar Docker en WSL (codigo $($proc.ExitCode)).`n`n$detail"
    }
} catch {
    Show-Problem "No se pudo iniciar English Tutor:`n$($_.Exception.Message)"
}
