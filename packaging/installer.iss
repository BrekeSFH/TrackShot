; Instalador de Trackshot (Inno Setup 6).
; Se compila desde build.ps1; no hace falta invocarlo a mano.
;
; Instala por usuario, sin pedir permisos de administrador: así no aparece el
; cartel de UAC y cualquiera puede instalarlo en una máquina corporativa.

#define AppName        "Trackshot"
; La versión se puede pasar desde afuera:  ISCC /DAppVersion=1.2.3 installer.iss
#ifndef AppVersion
  #define AppVersion   "1.1.0"
#endif
#define AppPublisher   "BrekeSFH"
#define AppExe         "Trackshot.exe"
#define AppUrl         "https://github.com/BrekeSFH/TrackShot"

[Setup]
; GUID propio de Trackshot: identifica la app para actualizar y desinstalar.
; No cambiarlo entre versiones, o Windows las tomaría como apps distintas.
AppId={{75AD339F-21A5-4130-A4DA-18B39B91CB95}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppSupportURL={#AppUrl}
VersionInfoVersion={#AppVersion}

; Instalación por usuario: sin UAC.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes

LicenseFile=..\LICENSE
InfoAfterFile=..\packaging\post-install.txt
OutputDir=..\dist\installer
OutputBaseFilename=Trackshot-{#AppVersion}-setup
SetupIconFile=..\assets\trackshot.ico
UninstallDisplayIcon={app}\{#AppExe}
WizardStyle=modern

; ffmpeg comprime bien; con lzma2/max el instalador queda bastante menos que el contenido.
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startup"; Description: "Iniciar Trackshot junto con Windows"; GroupDescription: "Inicio:"

[Files]
Source: "..\dist\Trackshot\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\Trackshot\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Manual de {#AppName}"; Filename: "{app}\_internal\README.md"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Iniciar {#AppName} ahora"; Flags: nowait postinstall skipifsilent
; La actualización desde la app instala en silencio (/SILENT) y cierra Trackshot:
; esta entrada lo vuelve a abrir al terminar. Solo corre en modo silencioso.
Filename: "{app}\{#AppExe}"; Flags: nowait postinstall skipifnotsilent

[UninstallDelete]
; La configuración del usuario no se toca al desinstalar; solo los restos del log.
Type: files; Name: "{userappdata}\Trackshot\trackshot.log"

[Code]
// Si Trackshot está corriendo, hay que cerrarlo antes de tocar los archivos.
function InitializeSetup(): Boolean;
begin
  Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  if CurStep = ssInstall then
    Exec('taskkill.exe', '/F /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
begin
  if CurUninstallStep = usUninstall then
    Exec('taskkill.exe', '/F /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;
