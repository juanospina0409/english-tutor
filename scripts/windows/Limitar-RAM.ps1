# Caps the RAM of WSL (and so of Docker) in %USERPROFILE%\.wslconfig: without a cap Windows
# gives it half of the computer's RAM and it keeps the disk cache (process "VmmemWSL").
# It applies to every WSL distribution, not only to English Tutor. Settings already there
# are kept, and the previous file is copied to .wslconfig.bak-<date>.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\windows\Limitar-RAM.ps1 [-GB 10]
param(
    [ValidateRange(4, 256)][int]$GB = 10,
    [string]$Path = (Join-Path $env:USERPROFILE '.wslconfig')
)
$ErrorActionPreference = 'Stop'

$lines = [System.Collections.Generic.List[string]]::new()
if (Test-Path -LiteralPath $Path) { [IO.File]::ReadAllLines($Path) | ForEach-Object { $lines.Add($_) } }

# Adds key=value to [section] unless the key is already set there. True: something changed.
function Add-Setting([string]$section, [string]$key, [string]$value) {
    $current = ''
    $header = -1
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^\s*\[(.+?)\]') {
            $current = $Matches[1]
            if ($current -eq $section -and $header -lt 0) { $header = $i }
        } elseif ($current -eq $section -and $lines[$i] -match "^\s*$key\s*=") {
            Write-Host "Ya estaba, no se cambia: $($lines[$i].Trim())"
            return $false
        }
    }
    if ($header -lt 0) {
        $lines.Add("[$section]")
        $header = $lines.Count - 1
    }
    $lines.Insert($header + 1, "$key=$value")
    Write-Host "Nuevo: $key=$value"
    return $true
}

$memory = Add-Setting 'wsl2' 'memory' "${GB}GB"
$reclaim = Add-Setting 'experimental' 'autoMemoryReclaim' 'dropCache'
if (-not ($memory -or $reclaim)) { return }

if (Test-Path -LiteralPath $Path) {
    Copy-Item -LiteralPath $Path "$Path.bak-$(Get-Date -Format yyyyMMdd-HHmmss)"
}
[IO.File]::WriteAllLines($Path, $lines)  # UTF-8 without BOM
Write-Host "Guardado en $Path. Afecta a todo WSL, no solo a English Tutor."
Write-Host 'Para aplicarlo, guarda tu trabajo, ejecuta "wsl --shutdown" y abre de nuevo Docker.'
