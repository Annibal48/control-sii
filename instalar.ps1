# Instalador de Control SII.
#
#   irm https://github.com/alvarovillasclaras/control-sii/releases/latest/download/instalar.ps1 | iex
#
# Que hace (pregunta antes de instalar nada; no necesita permisos de administrador):
#   1. Instala uv (gestor de Python de Astral) en tu perfil de usuario, si no lo tienes.
#   2. Instala Python 3.12 con uv, si no lo tienes.
#   3. Instala Control SII como herramienta de tu usuario (uv tool install).
#   4. Crea el acceso directo "Control SII" en el escritorio y en el menu Inicio.
#   5. Abre el asistente de configuracion.
#
# Este fichero no lleva tildes a proposito: se descarga y ejecuta con "irm | iex", que no siempre las lee bien.
# Origen del programa: la carpeta de este script si tiene pyproject.toml (ZIP descargado + instalar.bat),
# la variable de entorno CONTROLSII_ORIGEN si existe, o la version publicada en GitHub (la ultima, o la que diga
# CONTROLSII_VERSION, que es la que pone la actualizacion desde el programa).
# Las librerias de Python se instalan en la version que existia cuando se publico esa version de Control SII (las
# que se probaron con ella): una version nueva de una libreria, publicada despues, no entra sin una version nueva.

# 'Continue' y no 'Stop': en PowerShell 5.1, con 'Stop', cualquier aviso que un programa escriba en stderr
# (uv lo hace) cortaria la instalacion. Los errores se comprueban uno a uno con $LASTEXITCODE.
$ErrorActionPreference = 'Continue'
# Numero fijo del repositorio en GitHub. Se pregunta por el y no por el nombre: si la cuenta cambia de nombre y otra
# persona registra el antiguo, se sigue instalando desde este repositorio y nunca desde el de esa persona.
$RepoId = 1499190054
$PythonVersion = '3.12'

function Write-Titulo([string]$t) { Write-Host ''; Write-Host "  $t" -ForegroundColor Cyan; Write-Host ('  ' + ('-' * $t.Length)) -ForegroundColor DarkCyan }
function Write-Ok([string]$t) { Write-Host '  [OK] ' -ForegroundColor Green -NoNewline; Write-Host $t }
function Write-Falta([string]$t) { Write-Host '  [ ] ' -ForegroundColor Yellow -NoNewline; Write-Host $t }
function Write-Mal([string]$t) { Write-Host '  [X] ' -ForegroundColor Red -NoNewline; Write-Host $t }
function Write-Nota([string]$t) { Write-Host "      $t" -ForegroundColor DarkGray }

function Confirm-Paso([string]$pregunta) {
  while ($true) {
    $r = (Read-Host "      $pregunta [S/n]").Trim().ToLower()
    if ($r -eq '' -or $r -in @('s', 'si', 'y')) { return $true }
    if ($r -in @('n', 'no')) { return $false }
  }
}

function Stop-Instalacion([string]$motivo) {
  Write-Host ''
  Write-Mal $motivo
  Write-Nota 'No se ha cambiado nada mas. Puedes volver a pegar la linea de instalacion cuando quieras.'
  throw 'Instalacion cancelada'
}

function Find-Uv {
  $c = Get-Command uv -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  foreach ($p in @("$env:USERPROFILE\.local\bin\uv.exe", "$env:USERPROFILE\.cargo\bin\uv.exe", "$env:LOCALAPPDATA\Programs\uv\uv.exe")) {
    if (Test-Path $p) { return $p }
  }
  return $null
}

function Get-Origen {
  # Devuelve el origen a instalar y la fecha de publicacion (para fijar las librerias), o $null si es una copia local.
  if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'pyproject.toml'))) { return @{ Origen = $PSScriptRoot; Fecha = $null } }
  if ($env:CONTROLSII_ORIGEN) { return @{ Origen = $env:CONTROLSII_ORIGEN; Fecha = $null } }
  $api = "https://api.github.com/repositories/$RepoId/releases/latest"
  if ($env:CONTROLSII_VERSION -match '^\d+\.\d+\.\d+$') { $api = "https://api.github.com/repositories/$RepoId/releases/tags/v$($env:CONTROLSII_VERSION)" }
  try {
    $rel = Invoke-RestMethod $api -UseBasicParsing
  } catch {
    Stop-Instalacion "No puedo consultar la version publicada en GitHub ($($_.Exception.Message)). Revisa la conexion a Internet."
  }
  $tag = [string]$rel.tag_name
  if ($tag -notmatch '^v\d+\.\d+\.\d+$') { Stop-Instalacion "La version publicada en GitHub no tiene un nombre valido ($tag)." }
  # El nombre actual del repositorio sale de la propia respuesta de GitHub
  $m = [regex]::Match([string]$rel.html_url, '^https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/releases/tag/' + [regex]::Escape($tag) + '$')
  if (-not $m.Success) { Stop-Instalacion "GitHub ha devuelto una direccion inesperada para la version $tag." }
  $fecha = $rel.published_at
  if ($fecha -is [datetime]) { $fecha = $fecha.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ') }
  return @{ Origen = "https://github.com/$($m.Groups[1].Value)/archive/refs/tags/$tag.zip"; Fecha = [string]$fecha }
}

function New-AccesoDirecto([string]$ruta, [string]$exe) {
  $sh = New-Object -ComObject WScript.Shell
  $l = $sh.CreateShortcut($ruta)
  $l.TargetPath = $exe
  $l.WorkingDirectory = $env:USERPROFILE
  $l.Description = 'Control SII: descarga de los libros del SII de la AEAT'
  $l.IconLocation = "$env:SystemRoot\System32\imageres.dll,-1003"
  $l.Save()
}

function Install-ControlSII {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
  Clear-Host
  Write-Host ''
  Write-Host '  ==========================================' -ForegroundColor Blue
  Write-Host '     Control SII  -  Instalacion' -ForegroundColor White
  Write-Host '  ==========================================' -ForegroundColor Blue
  Write-Nota 'Descarga de Hacienda los libros del SII de tus sociedades.'
  Write-Nota 'No necesita permisos de administrador. Te preguntare antes de instalar nada.'

  Write-Titulo 'Comprobando tu ordenador'
  if ([Environment]::OSVersion.Platform -ne 'Win32NT') { Stop-Instalacion 'Control SII solo funciona en Windows.' }
  $v = [Environment]::OSVersion.Version
  Write-Ok $(if ($v.Major -eq 10 -and $v.Build -ge 22000) { 'Windows 11' } else { "Windows $($v.Major)" })

  # 1. uv
  $uv = Find-Uv
  if ($uv) { Write-Ok 'Gestor de Python (uv)' }
  else {
    Write-Falta 'Falta el gestor de Python (uv, de Astral). Sirve para instalar Python sin tocar el resto del ordenador.'
    if (-not (Confirm-Paso 'Lo instalo ahora?')) { Stop-Instalacion 'Sin uv no puedo continuar.' }
    Write-Nota 'Instalando uv...'
    $env:UV_PRINT_QUIET = '1'
    & powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" | Out-Null
    $uv = Find-Uv
    if (-not $uv) { Stop-Instalacion 'No se ha podido instalar uv. Puede que el antivirus o la red de la empresa lo bloqueen.' }
    Write-Ok 'Gestor de Python (uv) instalado'
  }

  # 2. Python
  & $uv python find $PythonVersion *> $null
  if ($LASTEXITCODE -eq 0) { Write-Ok "Python $PythonVersion" }
  else {
    Write-Falta "Falta Python $PythonVersion."
    if (-not (Confirm-Paso 'Lo instalo ahora? (solo para tu usuario)')) { Stop-Instalacion 'Sin Python no puedo continuar.' }
    Write-Nota 'Instalando Python (puede tardar un minuto)...'
    & $uv python install $PythonVersion --quiet
    if ($LASTEXITCODE -ne 0) { Stop-Instalacion 'No se ha podido instalar Python.' }
    Write-Ok "Python $PythonVersion instalado"
  }

  # 3. Control SII
  $o = Get-Origen
  $exe = Join-Path (& $uv tool dir --bin) 'control-sii.exe'
  $habia = Test-Path $exe
  Write-Nota $(if ($habia) { 'Actualizando Control SII...' } else { 'Instalando Control SII...' })
  $fijar = @()
  if ($o.Fecha) { $fijar = @('--exclude-newer', $o.Fecha) }  # librerias publicadas antes que esta version
  & $uv tool install --python $PythonVersion --force --quiet @fijar $o.Origen
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path $exe)) { Stop-Instalacion 'No se ha podido instalar Control SII.' }
  & $uv tool update-shell *> $null
  # la ventana (sin consola detras); si una version antigua no la trae, la consola
  $ventana = Join-Path (& $uv tool dir --bin) 'control-sii-ventana.exe'
  $abrir = if (Test-Path $ventana) { $ventana } else { $exe }
  $ver = (& $exe --version) -join ' '
  Write-Ok $(if ($habia) { "Control SII actualizado ($ver)" } else { "Control SII instalado ($ver)" })

  # 4. accesos directos
  try {
    New-AccesoDirecto (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Control SII.lnk') $abrir
    New-AccesoDirecto (Join-Path ([Environment]::GetFolderPath('Programs')) 'Control SII.lnk') $abrir
    if ($abrir -ne $exe) {
      New-AccesoDirecto (Join-Path ([Environment]::GetFolderPath('Programs')) 'Control SII (consola).lnk') $exe
    }
    Write-Ok 'Acceso directo "Control SII" en el escritorio y en el menu Inicio'
  } catch {
    Write-Mal "No he podido crear el acceso directo: $($_.Exception.Message)"
    Write-Nota "Puedes abrir el programa escribiendo control-sii en PowerShell."
  }

  # 5. actualizacion desde el programa (CONTROLSII_SIN_ASISTENTE): el programa se ha cerrado para dejarse
  # sustituir; se abre la version nueva en su ventana y esta ventana sabe que todo ha ido bien.
  if ($env:CONTROLSII_SIN_ASISTENTE) {
    if ($habia) {
      Write-Nota 'Abriendo la version nueva...'
      Start-Process -FilePath $abrir -WorkingDirectory $env:USERPROFILE
      $env:CONTROLSII_ABIERTO = '1'
    }
    return
  }

  # 6. asistente
  Write-Host ''
  if ($habia -and (Test-Path "$env:APPDATA\ControlSII\config.json")) {
    Write-Ok 'Ya estaba configurado: se mantiene tu configuracion.'
    Write-Nota 'Para cambiarla, abre "Control SII" y elige "Volver a configurar".'
  } elseif ($abrir -ne $exe) {
    Write-Nota 'Se abre Control SII: configuralo en la ventana (2 minutos).'
    Start-Process -FilePath $abrir -WorkingDirectory $env:USERPROFILE
  } else {
    Write-Nota 'Ahora vamos a configurarlo (2 minutos).'
    Start-Sleep -Seconds 1
    & $exe configurar
  }
}

try { Install-ControlSII } catch { if ($_.Exception.Message -ne 'Instalacion cancelada') { Write-Mal $_.Exception.Message } }
