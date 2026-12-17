# Creates the app icon and two desktop shortcuts: "English Tutor" (start and open) and
# "Apagar English Tutor" (stop the containers). Safe to run again: it overwrites them.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

$icon = Join-Path $PSScriptRoot 'english-tutor.ico'

function New-AppIcon([string]$path) {
    # 256 px PNG inside an .ico container (supported since Windows Vista).
    $size = 256
    $bmp = New-Object System.Drawing.Bitmap $size, $size
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = 'AntiAlias'
    $g.TextRenderingHint = 'AntiAliasGridFit'
    $g.Clear([System.Drawing.Color]::Transparent)

    $r = 56
    $rect = New-Object System.Drawing.Rectangle 8, 8, ($size - 16), ($size - 16)
    $shape = New-Object System.Drawing.Drawing2D.GraphicsPath
    $shape.AddArc($rect.X, $rect.Y, $r, $r, 180, 90)
    $shape.AddArc($rect.Right - $r, $rect.Y, $r, $r, 270, 90)
    $shape.AddArc($rect.Right - $r, $rect.Bottom - $r, $r, $r, 0, 90)
    $shape.AddArc($rect.X, $rect.Bottom - $r, $r, $r, 90, 90)
    $shape.CloseFigure()
    $g.FillPath((New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(47, 111, 235))), $shape)

    # A speech bubble with "EN".
    # Two separate fills: as one path, the overlap of tail and ellipse cancelled out.
    $g.FillEllipse([System.Drawing.Brushes]::White, 44, 52, 168, 128)
    $g.FillPolygon([System.Drawing.Brushes]::White, [System.Drawing.Point[]]@(
        (New-Object System.Drawing.Point 84, 160),
        (New-Object System.Drawing.Point 66, 212),
        (New-Object System.Drawing.Point 124, 174)))
    $font = New-Object System.Drawing.Font 'Segoe UI', 64, ([System.Drawing.FontStyle]::Bold), ([System.Drawing.GraphicsUnit]::Pixel)
    $format = New-Object System.Drawing.StringFormat
    $format.Alignment = 'Center'
    $format.LineAlignment = 'Center'
    $blue = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(47, 111, 235))
    $g.DrawString('EN', $font, $blue, (New-Object System.Drawing.RectangleF 44, 52, 168, 128), $format)
    $g.Dispose()

    $png = New-Object System.IO.MemoryStream
    $bmp.Save($png, [System.Drawing.Imaging.ImageFormat]::Png)
    $bmp.Dispose()
    $bytes = $png.ToArray()

    $out = New-Object System.IO.MemoryStream
    $w = New-Object System.IO.BinaryWriter $out
    $w.Write([uint16]0); $w.Write([uint16]1); $w.Write([uint16]1)          # header: icon, 1 image
    $w.Write([byte]0); $w.Write([byte]0); $w.Write([byte]0); $w.Write([byte]0)  # 256x256, no palette
    $w.Write([uint16]1); $w.Write([uint16]32)                              # planes, bits per pixel
    $w.Write([uint32]$bytes.Length); $w.Write([uint32]22)                  # size, offset
    $w.Write($bytes)
    $w.Flush()
    [System.IO.File]::WriteAllBytes($path, $out.ToArray())
}

function New-Shortcut([string]$name, [string]$script, [string]$description) {
    $desktop = [Environment]::GetFolderPath('Desktop')
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut((Join-Path $desktop "$name.lnk"))
    $link.TargetPath = Join-Path $PSHOME 'powershell.exe'
    $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$(Join-Path $PSScriptRoot $script)`""
    $link.WorkingDirectory = $PSScriptRoot
    $link.IconLocation = "$icon,0"
    $link.Description = $description
    $link.WindowStyle = 7  # minimized: no console flash
    $link.Save()
    Join-Path $desktop "$name.lnk"
}

New-AppIcon $icon
New-Shortcut 'English Tutor' 'Iniciar-EnglishTutor.ps1' 'Practicar ingles: inicia el tutor y lo abre en su propia ventana'
New-Shortcut 'Apagar English Tutor' 'Detener-EnglishTutor.ps1' 'Detiene el tutor y libera la RAM'
