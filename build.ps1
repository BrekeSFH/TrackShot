# Compila Trackshot: ejecutable con PyInstaller + instalador con Inno Setup.
#
#   .\build.ps1              -> compila todo
#   .\build.ps1 -SoloExe     -> solo el ejecutable, sin instalador
#   .\build.ps1 -Limpiar     -> borra build/ y dist/ antes de compilar

param(
    [switch]$SoloExe,
    [switch]$Limpiar
)

$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $raiz

$python = Join-Path $raiz '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw "Falta el entorno. Ejecuta primero Trackshot.bat para crearlo."
}

function Paso($texto) { Write-Host "`n=== $texto ===" -ForegroundColor Cyan }

if ($Limpiar) {
    Paso 'Limpiando'
    Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
}

Paso 'Dependencias'
& $python -m pip install --quiet --upgrade -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw 'Fallo instalando dependencias.' }

Paso 'FFmpeg'
if (-not (Test-Path 'vendor\ffmpeg\ffmpeg.exe')) {
    & $python tools\fetch_ffmpeg.py
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo obtener ffmpeg.' }
} else {
    Write-Host '  ya presente en vendor\ffmpeg'
}

Paso 'Icono'
& $python tools\make_icon.py
if ($LASTEXITCODE -ne 0) { throw 'Fallo generando el icono.' }

Paso 'Ejecutable'
& $python -m PyInstaller trackshot.spec --noconfirm --log-level WARN
if ($LASTEXITCODE -ne 0) { throw 'Fallo PyInstaller.' }

$exe = 'dist\Trackshot\Trackshot.exe'
if (-not (Test-Path $exe)) { throw "PyInstaller no genero $exe" }
$peso = (Get-ChildItem 'dist\Trackshot' -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("  dist\Trackshot -> {0:N0} MB" -f $peso)

if ($SoloExe) {
    Paso 'Listo (sin instalador)'
    return
}

Paso 'Instalador'
$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $iscc) {
    throw "No se encontro Inno Setup. Instalalo con:  winget install JRSoftware.InnoSetup"
}

& $iscc /Q 'packaging\installer.iss'
if ($LASTEXITCODE -ne 0) { throw 'Fallo Inno Setup.' }

$setup = Get-ChildItem 'dist\installer\*.exe' | Sort-Object LastWriteTime | Select-Object -Last 1
Paso 'Listo'
Write-Host ("  {0}  ({1:N0} MB)" -f $setup.FullName, ($setup.Length / 1MB)) -ForegroundColor Green
