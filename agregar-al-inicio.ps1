# Crea (o quita) el acceso directo de Trackshot en el inicio de Windows.
#   .\agregar-al-inicio.ps1          -> lo agrega
#   .\agregar-al-inicio.ps1 -Quitar  -> lo saca

param([switch]$Quitar)

$base = Split-Path -Parent $MyInvocation.MyCommand.Path
$startup = [Environment]::GetFolderPath('Startup')
$link = Join-Path $startup 'Trackshot.lnk'

if ($Quitar) {
    if (Test-Path $link) {
        Remove-Item $link -Force
        "Trackshot ya no arranca con Windows."
    } else {
        "No estaba configurado para arrancar con Windows."
    }
    return
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($link)
$shortcut.TargetPath = Join-Path $base 'Trackshot.vbs'
$shortcut.WorkingDirectory = $base
$shortcut.Description = 'Grabador de pantalla que sigue al puntero'
$shortcut.Save()

"Listo: Trackshot arranca con Windows."
"Acceso directo: $link"
