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
# Este fichero no lleva tildes a proposito: se descarga y ejecuta con "irm | iex", que no siempre las lee bien. Los
# textos de la ventana de progreso las escriben con ~ (Get-Texto).
# Origen del programa: la carpeta de este script si tiene pyproject.toml (ZIP descargado + instalar.bat),
# la variable de entorno CONTROLSII_ORIGEN si existe, o la version publicada en GitHub (la ultima, o la que diga
# CONTROLSII_VERSION, que es la que pone la actualizacion desde el programa).
# Las librerias de Python se instalan en la version que existia cuando se publico esa version de Control SII (las
# que se probaron con ella): una version nueva de una libreria, publicada despues, no entra sin una version nueva.
#
# Actualizacion desde el programa (CONTROLSII_SIN_ASISTENTE): el progreso se ve en una ventana de Control SII y no en
# una consola. Este instalador se vuelve a lanzar sin consola (CONTROLSII_EN_VENTANA): esa copia ensena la ventana,
# espera a que el programa se cierre, lo actualiza y abre la version nueva. El que la lanza termina en cuanto la
# ventana se ve. CONTROLSII_SIN_VENTANA lo hace todo en la consola, como antes. CONTROLSII_SIN_ACCESOS no toca los
# accesos directos (para probar el instalador sin cambiar los del ordenador).

# 'Continue' y no 'Stop': en PowerShell 5.1, con 'Stop', cualquier aviso que un programa escriba en stderr
# (uv lo hace) cortaria la instalacion. Los errores se comprueban uno a uno con $LASTEXITCODE.
$ErrorActionPreference = 'Continue'
# Numero fijo del repositorio en GitHub. Se pregunta por el y no por el nombre: si la cuenta cambia de nombre y otra
# persona registra el antiguo, se sigue instalando desde este repositorio y nunca desde el de esa persona.
$RepoId = 1499190054
$PythonVersion = '3.12'
# Identificador de Control SII para Windows, el mismo que pone la ventana (src/controlsii/ventana/__init__.py): con
# el, la barra de tareas ensena su icono y agrupa la ventana con su acceso directo.
$IdAplicacion = 'ControlSII.App'
$script:Ventana = $null                                                 # la ventana de progreso, si la hay
$script:Registro = New-Object System.Collections.Generic.List[string]  # lo escrito, por si hay que ensenarlo
$script:Motivo = ''
$script:SalidaUv = @()                                                  # lo ultimo que ha dicho uv
# Icono de la ventana de progreso: el PNG de 64 px de herramientas/hacer_icono.py
$IconoPng = 'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAEbUlEQVR42u2be0gUQRzHD4KiIJD+MUHykZppBkGQZRhFVvRHmpnn2cNHPvOwfKZWlBxlZaY9iDgJ/EMqfCSU9LCHYlpiaZFphSKKYr5Q1MQKY7rfwl47t+vt3t3qzd3twPefu+Fuvp+d+c1vZmdkMgFlsZ3DRjtPf5X9ZsULxwBln9O+bESioG3QRmgrtFlmalm20iPIYVv0R1IN8wnaDh4MNr5o6XJH+y2Hai3VuK7AC3gSZH7JCsetjruTf1iLee3w0HgCb7zmV+1Nm7I287TA25wQoItY45Pn6gmcw8GaxryQmMCK9rZinhY2O1jyVGfKFKlNcmzNPC0qWYKsyVYBgHcZpI58FdVV9aj8VQt63tSOPnf1o56B0QVRV98w+vC1Bz2sbaX+P+TUHXGDoca7TEhu3zc0hkgoaUXloq8dZEIqjoxPEQEg40al6MNAEICZX3+IAKCuemMeALOzf4kA8KDmvQRAAiABMAOAobFJbSPauweQPEeN6WLJU+pzWpk3K1l1jFFucTUG4HzxY/MAYOYB79q6Wd/D/Mws0HgxGge/M595gARAAiABkABIACQAEgD+SpPTM9pGDGuSIticYKq5owdraF3Ld1YdYwS/wyy3ymptMxWGnaEnjW0oIa/UdgCAaUiFfaMuzeu+IHEAIN4o8+8v2MYo0UGQlnNwBnI7koQ8YmKRR1wMJffoeLRacQI5BWZZLwC3o0nIK1WB1p8NnFM+p/cjz6QI5HIwzXoAuMpTkHdamF7jLJ0JQmsSogzuEcQBgK4OZgwyz5B3upwaMhYJwFTztNZlhgqGIAjAt95BrbmJnzOo8N5LTPDGiFkgidGtw6VdyiKs24thnpZXSrh4AEqq387LPM/8D4PHvAC5RyWIAwCSkWHGvqAYBZIcZrQ3xeieglikritD2RXX8Bki+wBvUJQJHZ/+8VdRw6dO0QAwMzy+qU6fAvKj0cjU/xilLFXhvSAyURwAtHwUucgv5gqmnUmF1JtbWtsTC1h1mNoUlYclOcaa33E5EnWP9GNgVY9uY3XWJh8WF4DYoiK/Eeb9LoSzzLf2diBflRwfBjnBZAOA9FbXHJi4W1+BypqfUU+Z63swyyydQ70s87ScgzMJBqDJ63UbDObpAk+ZCYHLvG4dXbmEpFsWgJKGKk6DG84Fo5ovjdh3gxOjes0TDwBWdUK6OEB43dGEfQbRP/D6cd54oW8qNDsAWNJyNZoLArOMT08IMu+dEUp2EISnA0taQyBM/55BEcVZgmYLaoVINACNYD0/lwFdCIaYB7mGnSQfAGxm6FsIAQQIfjDV6WZ6pi6IZKRcgYGuKupiSAPUNTSV/5ickIOSCxULYDNDLAAex+KEHZQk6agsrAtgM8NU83yBDzsqS9phaYAAY9fYbi/kyWOHpUk9Lg+bGbCeNyTg8Y15zuPyRF+Y0MQFWM/DkhZWdVxJDnR3vqmO98KEpVyZgVUd5PVUbm/CCxHWlRnp0pR0bU66OCldnZUuT9vo9fl/nkWlvlQUSdYAAAAASUVORK5CYII='

function Add-Registro([string]$t) { if ($t.Trim()) { [void]$script:Registro.Add($t.Trim()) } }
function Write-Titulo([string]$t) { Add-Registro $t; Write-Host ''; Write-Host "  $t" -ForegroundColor Cyan; Write-Host ('  ' + ('-' * $t.Length)) -ForegroundColor DarkCyan }
function Write-Ok([string]$t) { Add-Registro $t; Write-Host '  [OK] ' -ForegroundColor Green -NoNewline; Write-Host $t }
function Write-Falta([string]$t) { Add-Registro $t; Write-Host '  [ ] ' -ForegroundColor Yellow -NoNewline; Write-Host $t }
function Write-Mal([string]$t) { Add-Registro $t; Write-Host '  [X] ' -ForegroundColor Red -NoNewline; Write-Host $t }
function Write-Nota([string]$t) { Add-Registro $t; Write-Host "      $t" -ForegroundColor DarkGray }

function Confirm-Paso([string]$pregunta) {
  # En la ventana de progreso no hay a quien preguntar: la actualizacion ya se ha aceptado en el programa
  if ($script:Ventana) { return $true }
  while ($true) {
    $r = (Read-Host "      $pregunta [S/n]").Trim().ToLower()
    if ($r -eq '' -or $r -in @('s', 'si', 'y')) { return $true }
    if ($r -in @('n', 'no')) { return $false }
  }
}

function Stop-Instalacion([string]$motivo) {
  $script:Motivo = $motivo
  Write-Host ''
  Write-Mal $motivo
  if (-not $script:Ventana) { Write-Nota 'No se ha cambiado nada mas. Puedes volver a pegar la linea de instalacion cuando quieras.' }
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

function Get-RutaIcono([string]$uv) {
  # El icono que trae el programa instalado, o $null si esta version no lo trae
  try {
    $r = Join-Path ((& $uv tool dir) -join '') 'control-sii\Lib\site-packages\controlsii\ventana\icono.ico'
    if (Test-Path -LiteralPath $r) { return $r }
  } catch { }
  return $null
}

function Get-VersionInstalada([string]$uv) {
  # La version instalada, por el nombre de su carpeta de datos (sin abrir el programa)
  try {
    $d = Join-Path ((& $uv tool dir) -join '') 'control-sii\Lib\site-packages'
    foreach ($c in Get-ChildItem -LiteralPath $d -Directory -Filter 'control_sii-*.dist-info' -ErrorAction Stop) {
      if ($c.Name -match '^control_sii-(\d+\.\d+\.\d+)\.dist-info$') { return $Matches[1] }
    }
  } catch { }
  return ''
}

function Set-IdAcceso([string]$ruta) {
  # Pone al acceso directo el identificador de Control SII: Windows agrupa con el la ventana abierta y, al anclarla a
  # la barra de tareas, ancla el acceso directo (y no el Python que hay detras)
  if (-not ('ControlSII.Acceso' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace ControlSII {
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IPropertyStore {
    void GetCount(out uint n);
    void GetAt(uint i, out ClaveProp k);
    void GetValue(ref ClaveProp k, IntPtr v);
    void SetValue(ref ClaveProp k, ref ValorProp v);
    void Commit();
  }
  [ComImport, Guid("0000010B-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IPersistFile {
    void GetClassID(out Guid g);
    [PreserveSig] int IsDirty();
    void Load([MarshalAs(UnmanagedType.LPWStr)] string f, int modo);
    void Save([MarshalAs(UnmanagedType.LPWStr)] string f, [MarshalAs(UnmanagedType.Bool)] bool recordar);
    void SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string f);
    void GetCurFile([MarshalAs(UnmanagedType.LPWStr)] out string f);
  }
  [StructLayout(LayoutKind.Sequential, Pack = 4)]
  public struct ClaveProp { public Guid fmtid; public uint pid; }
  [StructLayout(LayoutKind.Sequential)]
  public struct ValorProp { public ushort vt; public ushort r1; public ushort r2; public ushort r3; public IntPtr p; public IntPtr p2; }
  [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
  class EnlaceShell { }
  public static class Acceso {
    public static void PonerId(string ruta, string id) {
      object enlace = new EnlaceShell();
      IntPtr texto = Marshal.StringToCoTaskMemUni(id);
      try {
        ((IPersistFile)enlace).Load(ruta, 2);
        ClaveProp k = new ClaveProp();
        k.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
        k.pid = 5;
        ValorProp v = new ValorProp();
        v.vt = 31;
        v.p = texto;
        IPropertyStore ps = (IPropertyStore)enlace;
        ps.SetValue(ref k, ref v);
        ps.Commit();
        ((IPersistFile)enlace).Save(ruta, true);
      } finally {
        Marshal.FreeCoTaskMem(texto);
        Marshal.ReleaseComObject(enlace);
      }
    }
  }
}
'@
  }
  [ControlSII.Acceso]::PonerId($ruta, $IdAplicacion)
}

function New-AccesoDirecto([string]$ruta, [string]$exe, [string]$icono) {
  $sh = New-Object -ComObject WScript.Shell
  $l = $sh.CreateShortcut($ruta)
  $l.TargetPath = $exe
  $l.WorkingDirectory = $env:USERPROFILE
  $l.Description = 'Control SII: descarga de los libros del SII de la AEAT'
  $l.IconLocation = if ($icono) { "$icono,0" } else { "$env:SystemRoot\System32\imageres.dll,-1003" }
  $l.Save()
}

# ------------------------------------------------------------------ ventana de progreso (actualizacion)
function Get-Texto([string]$t) {
  # Las tildes de la ventana, escritas con ~ para que este fichero siga siendo ASCII: ~a = a con tilde, ~n = enie,
  # ~< y ~> = comillas angulares
  foreach ($c in @(@('~a', 0xE1), @('~e', 0xE9), @('~i', 0xED), @('~o', 0xF3), @('~u', 0xFA), @('~n', 0xF1), @('~<', 0xAB), @('~>', 0xBB))) {
    $t = $t.Replace([string]$c[0], [string][char]$c[1])
  }
  return $t
}
function Get-Color([string]$h) { return [Drawing.ColorTranslator]::FromHtml($h) }
function P([double]$n) { return [int][Math]::Round($n * $script:Ventana.K) }  # pixeles, con el zoom de la pantalla

function Wait-UnRato([int]$ms) {
  # Espera sin congelar la ventana de progreso
  if (-not $script:Ventana) { Start-Sleep -Milliseconds $ms; return }
  $fin = [DateTime]::Now.AddMilliseconds($ms)
  do { [Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 15 } while ([DateTime]::Now -lt $fin)
}

function Invoke-Uv([string]$uv, [string[]]$a) {
  # Devuelve el codigo de salida de uv. Con la ventana de progreso, uv va en otro hilo para que la ventana siga viva.
  if (-not $script:Ventana) { & $uv @a | Out-Host; return $LASTEXITCODE }
  $ps = [PowerShell]::Create()
  try {
    [void]$ps.AddScript('param($uv, $a) $s = & $uv @a 2>&1 | ForEach-Object { [string]$_ }; [pscustomobject]@{ Codigo = $LASTEXITCODE; Salida = @($s) }')
    [void]$ps.AddArgument($uv)
    [void]$ps.AddArgument($a)
    $h = $ps.BeginInvoke()
    while (-not $h.IsCompleted) { Wait-UnRato 30 }
    $r = @($ps.EndInvoke($h))[0]
    $script:SalidaUv = @($r.Salida | Where-Object { $_.Trim() } | ForEach-Object { $_.Trim() })
    foreach ($l in $script:SalidaUv) { Add-Registro $l }
    return [int]$r.Codigo
  } finally { $ps.Dispose() }
}

function Get-ProcesosControlSII([string]$carpeta, [string[]]$lanzadores, [int]$quien) {
  # Los Id de los procesos de Control SII, que impiden actualizarlo: el que ha pedido la actualizacion, los de su
  # carpeta, sus lanzadores, el Python que ejecuta un lanzador (esta en otra carpeta, pero lleva el lanzador en su
  # linea de ordenes) y todo lo que han abierto ellos (WebView2...). Nunca este instalador ni quien lo ha lanzado.
  $todos = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
  $porId = @{}
  foreach ($p in $todos) { $porId[[int]$p.ProcessId] = $p }
  $fuera = New-Object 'System.Collections.Generic.HashSet[int]'
  $i = [int]$PID
  while ($i -and $porId.ContainsKey($i) -and $fuera.Add($i)) { $i = [int]$porId[$i].ParentProcessId }
  $ids = New-Object 'System.Collections.Generic.HashSet[int]'
  foreach ($p in $todos) {
    $id = [int]$p.ProcessId
    if ($fuera.Contains($id)) { continue }
    $r = [string]$p.ExecutablePath
    $l = [string]$p.CommandLine
    $es = (($quien -and $id -eq $quien -and $p.Name -match '^(pythonw?|control-sii)') -or
           ($r -and $carpeta -and $r.StartsWith($carpeta, [StringComparison]::OrdinalIgnoreCase)) -or
           ($r -and $lanzadores -contains $r))
    if (-not $es -and $l) {
      foreach ($x in $lanzadores) { if ($x -and $l.IndexOf($x, [StringComparison]::OrdinalIgnoreCase) -ge 0) { $es = $true; break } }
    }
    if ($es) { [void]$ids.Add($id) }
  }
  do {  # y sus hijos, nietos...: los que no son mas antiguos que su padre (Windows reutiliza los Id)
    $mas = $false
    foreach ($p in $todos) {
      $id = [int]$p.ProcessId
      $padre = [int]$p.ParentProcessId
      if ($ids.Contains($id) -or $fuera.Contains($id) -or -not $ids.Contains($padre)) { continue }
      if ($p.CreationDate -ge $porId[$padre].CreationDate) { [void]$ids.Add($id); $mas = $true }
    }
  } while ($mas)
  return @($ids)
}

function Test-ConVentana([int[]]$ids) {
  # Si alguno de esos procesos tiene una ventana a la vista (Control SII abierto de verdad)
  foreach ($id in $ids) {
    $g = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($g -and $g.MainWindowHandle -ne [IntPtr]::Zero) { return $true }
  }
  return $false
}

function Stop-ProcesosControlSII([int[]]$ids) {
  Add-Registro ('Cerrado Control SII, que se habia quedado abierto sin ventana (procesos ' + ($ids -join ', ') + ')')
  foreach ($id in $ids) { try { Stop-Process -Id $id -Force -ErrorAction Stop } catch { } }
}

function Wait-Cerrado([string]$uv) {
  # Al actualizar desde el programa: uv no puede sustituirlo mientras siga abierto (ver Get-ProcesosControlSII). Si
  # tarda y ninguno tiene ventana (se ha quedado colgado, por ejemplo al arrancar el navegador de Windows), la ventana
  # de progreso ofrece cerrarlo con un boton.
  $carpeta = $null
  $lanzadores = @()
  try { $carpeta = (Join-Path ((& $uv tool dir) -join '') 'control-sii') + '\' } catch { }
  try {
    $bin = (& $uv tool dir --bin) -join ''
    $lanzadores = @((Join-Path $bin 'control-sii.exe'), (Join-Path $bin 'control-sii-ventana.exe'))
  } catch { }
  $quien = 0
  [void][int]::TryParse([string]$env:CONTROLSII_DESDE_PROGRAMA, [ref]$quien)
  $inicio = Get-Date
  $avisado = $false
  $colgado = $false
  while ($true) {
    $ids = @(Get-ProcesosControlSII $carpeta $lanzadores $quien)
    if ($ids.Count -eq 0) { break }
    if ($script:Ventana -and $script:Ventana.CerrarPedido) {
      $script:Ventana.CerrarPedido = $false
      Stop-ProcesosControlSII $ids
      Wait-UnRato 1000
      continue
    }
    $seg = ((Get-Date) - $inicio).TotalSeconds
    if (-not $avisado -and $seg -gt 8) {
      $avisado = $true
      if ($script:Ventana) { Show-Espera $false }
      else { Write-Nota 'Esperando a que se cierre Control SII (si lo tienes abierto en otra ventana, cierralo)...' }
    }
    if ($script:Ventana -and $avisado -and $seg -gt 15) {
      $sinVentana = -not (Test-ConVentana $ids)
      if ($sinVentana -ne $colgado) { $colgado = $sinVentana; Show-Espera $colgado }
    }
    if ($script:Ventana -and $script:Ventana.Cancelado) { return }
    if (-not $script:Ventana -and $seg -gt 60) { return }  # en la consola se intenta igualmente: uv dira si no puede
    Wait-UnRato 700
  }
  if ($avisado -and $script:Ventana) { Hide-Espera }
}

function New-Etiqueta($padre, [string]$texto, [int]$x, [int]$y, [int]$ancho, [int]$alto, [string]$color, $fuente) {
  $l = New-Object Windows.Forms.Label
  $l.AutoSize = $false
  $l.UseMnemonic = $false
  $l.Text = $texto
  $l.Location = New-Object Drawing.Point((P $x), (P $y))
  $l.Size = New-Object Drawing.Size((P $ancho), (P $alto))
  $l.ForeColor = Get-Color $color
  if ($fuente) { $l.Font = $fuente }
  $padre.Controls.Add($l)
  return $l
}

function New-Boton($padre, [bool]$principal) {
  $b = New-Object Windows.Forms.Button
  $b.FlatStyle = 'Flat'
  $b.UseMnemonic = $false
  $b.Cursor = [Windows.Forms.Cursors]::Hand
  $b.Visible = $false
  if ($principal) {
    $b.BackColor = Get-Color '#1F4E79'; $b.ForeColor = [Drawing.Color]::White; $b.FlatAppearance.BorderSize = 0
  } else {
    $b.BackColor = [Drawing.Color]::White; $b.ForeColor = Get-Color '#141A23'; $b.FlatAppearance.BorderColor = Get-Color '#C9CED6'
  }
  $padre.Controls.Add($b)
  return $b
}

function New-VentanaProgreso([string]$desde, [string]$hasta, [string]$uv) {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  try {
    # nitida con el zoom de la pantalla y, en la barra de tareas, con el icono de Control SII y no el de PowerShell
    if (-not ('ControlSII.Nativo' -as [type])) {
      Add-Type -Namespace ControlSII -Name Nativo -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[DllImport("shell32.dll", CharSet = CharSet.Unicode)] public static extern int SetCurrentProcessExplicitAppUserModelID(string id);
'@
    }
    [void][ControlSII.Nativo]::SetProcessDPIAware()
    [void][ControlSII.Nativo]::SetCurrentProcessExplicitAppUserModelID($IdAplicacion)
  } catch { }
  [Windows.Forms.Application]::EnableVisualStyles()
  $g = [Drawing.Graphics]::FromHwnd([IntPtr]::Zero)
  $script:Ventana = @{ K = $g.DpiX / 96.0; Cancelado = $false; Ocupado = $false; Terminado = $false; Paso = 0; Pasos = @()
                       Esperando = $false; CerrarPedido = $false }
  $g.Dispose()
  $v = $script:Ventana
  $f = New-Object Windows.Forms.Form
  $f.Text = 'Control SII'
  $f.AutoScaleMode = 'None'
  $f.FormBorderStyle = 'FixedSingle'
  $f.MaximizeBox = $false
  $f.StartPosition = 'CenterScreen'
  $f.BackColor = [Drawing.Color]::White
  $f.Font = New-Object Drawing.Font('Segoe UI', 9)
  $f.ClientSize = New-Object Drawing.Size((P 460), (P 252))
  $v.Form = $f
  # el icono: el del programa instalado si lo trae (con todos sus tamanos); si no, el de este fichero
  $v.Flujo = New-Object IO.MemoryStream(, [Convert]::FromBase64String($IconoPng))
  $v.Marca = New-Object Drawing.Bitmap($v.Flujo)
  $icono = $null
  $ruta = Get-RutaIcono $uv
  if ($ruta) {
    try { $datos = New-Object IO.MemoryStream(, [IO.File]::ReadAllBytes($ruta)); $icono = New-Object Drawing.Icon($datos) } catch { $icono = $null }
  }
  if (-not $icono) { $icono = [Drawing.Icon]::FromHandle($v.Marca.GetHicon()) }
  $f.Icon = $icono
  $dibujo = New-Object Windows.Forms.PictureBox
  $dibujo.Image = $v.Marca
  $dibujo.SizeMode = 'Zoom'
  $dibujo.Location = New-Object Drawing.Point((P 24), (P 24))
  $dibujo.Size = New-Object Drawing.Size((P 40), (P 40))
  $f.Controls.Add($dibujo)
  $fTitulo = New-Object Drawing.Font('Segoe UI Semibold', 12)
  $fNota = New-Object Drawing.Font('Segoe UI', 9)
  $v.Fuentes = @{ Texto = (New-Object Drawing.Font('Segoe UI', 9.75)); Activo = (New-Object Drawing.Font('Segoe UI Semibold', 9.75)) }
  $fMarca = New-Object Drawing.Font('Segoe UI Symbol', 10)
  $v.Titulo = New-Etiqueta $f (Get-Texto 'Actualizando Control SII') 80 22 356 26 '#141A23' $fTitulo
  $sub = if ($desde -and $hasta) { "De la versi~on $desde a la $hasta" } elseif ($hasta) { "Versi~on $hasta" } else { 'Versi~on nueva' }
  $v.Sub = New-Etiqueta $f (Get-Texto $sub) 80 48 356 20 '#6B7485' $fNota
  $instalar = if ($hasta) { "Descargar e instalar la versi~on $hasta" } else { 'Descargar e instalar la versi~on nueva' }
  $y = 88
  foreach ($n in @('Cerrar la versi~on abierta', $instalar, 'Abrir Control SII')) {
    $marca = New-Etiqueta $f ([string][char]0x25CB) 24 $y 20 22 '#9AA3B0' $fMarca
    $texto = New-Etiqueta $f (Get-Texto $n) 48 ($y + 1) 388 22 '#6B7485' $v.Fuentes.Texto
    $v.Pasos += @{ Marca = $marca; Texto = $texto }
    $y += 26
  }
  # barra que se mueve mientras se trabaja
  $v.Pista = New-Object Windows.Forms.Panel
  $v.Pista.Location = New-Object Drawing.Point((P 24), (P 182))
  $v.Pista.Size = New-Object Drawing.Size((P 412), [Math]::Max(3, (P 4)))
  $v.Pista.BackColor = Get-Color '#E4E7EB'
  $v.Barra = New-Object Windows.Forms.Panel
  $v.Barra.Size = New-Object Drawing.Size((P 120), $v.Pista.Height)
  $v.Barra.Location = New-Object Drawing.Point((-(P 120)), 0)
  $v.Barra.BackColor = Get-Color '#1F4E79'
  $v.Pista.Controls.Add($v.Barra)
  $f.Controls.Add($v.Pista)
  $v.PasoBarra = [Math]::Max(2, (P 5))
  $v.NotaNormal = Get-Texto 'Suele tardar menos de un minuto. No hace falta que hagas nada.'
  $v.Nota = New-Etiqueta $f $v.NotaNormal 24 196 412 36 '#6B7485' $fNota
  # si algo falla: lo que ha pasado
  $v.Detalle = New-Object Windows.Forms.TextBox
  $v.Detalle.Multiline = $true
  $v.Detalle.ReadOnly = $true
  $v.Detalle.ScrollBars = 'Vertical'
  $v.Detalle.BorderStyle = 'FixedSingle'
  $v.Detalle.BackColor = Get-Color '#F5F6F8'
  $v.Detalle.ForeColor = Get-Color '#4A5565'
  $v.Detalle.Font = New-Object Drawing.Font('Consolas', 8.5)
  $v.Detalle.Location = New-Object Drawing.Point((P 24), (P 180))
  $v.Detalle.Size = New-Object Drawing.Size((P 412), (P 84))
  $v.Detalle.Visible = $false
  $f.Controls.Add($v.Detalle)
  $v.Principal = New-Boton $f $true
  $v.Secundario = New-Boton $f $false
  $v.Principal.Add_Click({
    $w = $script:Ventana
    if ($w.Esperando) { $w.CerrarPedido = $true; return }  # ~<Cerrar Control SII~>: lo hace Wait-Cerrado
    if ($w.Abrir) { try { Start-Process -FilePath $w.Abrir -WorkingDirectory $env:USERPROFILE } catch { } }
    $w.Form.Close()
  })
  $v.Secundario.Add_Click({ $script:Ventana.Form.Close() })
  $f.Add_FormClosing({
    param($s, $e)
    $w = $script:Ventana
    if ($w.Ocupado) {
      # a medias, uv podria dejar el programa sin instalar
      $e.Cancel = $true
      $w.Nota.ForeColor = Get-Color '#8A5300'
      $w.Nota.Text = Get-Texto 'Espera a que termine: si se corta a medias, Control SII podr~ia quedarse sin instalar.'
    } elseif (-not $w.Terminado) { $w.Cancelado = $true }
  })
  $v.Reloj = New-Object Windows.Forms.Timer
  $v.Reloj.Interval = 15
  $v.Reloj.Add_Tick({
    $w = $script:Ventana
    $x = $w.Barra.Left + $w.PasoBarra
    if ($x -gt $w.Pista.Width) { $x = -$w.Barra.Width }
    $w.Barra.Left = $x
  })
  $v.Reloj.Start()
  $f.Show()
  # delante de todo (la ha abierto un proceso sin ventana), sin quedarse siempre encima
  $f.TopMost = $true
  [Windows.Forms.Application]::DoEvents()
  $f.TopMost = $false
  $f.Activate()
  [Windows.Forms.Application]::DoEvents()
}

function Set-Paso([int]$n) {
  # Los pasos anteriores a n, hechos; n, en marcha; el resto, pendientes
  $v = $script:Ventana
  if (-not $v) { return }
  for ($i = 0; $i -lt $v.Pasos.Count; $i++) {
    $p = $v.Pasos[$i]
    if ($i -lt $n - 1) {
      $p.Marca.Text = [string][char]0x2713; $p.Marca.ForeColor = Get-Color '#2E7D4F'
      $p.Texto.ForeColor = Get-Color '#4A5565'; $p.Texto.Font = $v.Fuentes.Texto
    } elseif ($i -eq $n - 1) {
      $p.Marca.Text = [string][char]0x25CF; $p.Marca.ForeColor = Get-Color '#1F4E79'
      $p.Texto.ForeColor = Get-Color '#141A23'; $p.Texto.Font = $v.Fuentes.Activo
    } else {
      $p.Marca.Text = [string][char]0x25CB; $p.Marca.ForeColor = Get-Color '#9AA3B0'
      $p.Texto.ForeColor = Get-Color '#6B7485'; $p.Texto.Font = $v.Fuentes.Texto
    }
  }
  $v.Paso = $n
  [Windows.Forms.Application]::DoEvents()
}

function Set-Botones([string]$principal, [string]$secundario, [int]$arriba) {
  # Botones abajo a la derecha, a la altura $arriba (sin botones, la ventana vuelve a su alto normal)
  $v = $script:Ventana
  $derecha = P 436
  foreach ($par in @(@($v.Principal, $principal), @($v.Secundario, $secundario))) {
    $b = $par[0]
    if (-not $par[1]) { $b.Visible = $false; continue }
    $b.Text = Get-Texto $par[1]
    $ancho = [Math]::Max((P 96), [Windows.Forms.TextRenderer]::MeasureText($b.Text, $b.Font).Width + (P 32))
    $b.Size = New-Object Drawing.Size($ancho, (P 32))
    $b.Location = New-Object Drawing.Point(($derecha - $ancho), (P $arriba))
    $b.Visible = $true
    $derecha -= $ancho + (P 8)
  }
  $alto = if ($principal -or $secundario) { $arriba + 56 } else { 252 }
  $v.Form.ClientSize = New-Object Drawing.Size((P 460), (P $alto))
  if ($principal) { $v.Form.AcceptButton = $v.Principal }
  if ($secundario) { $v.Form.CancelButton = $v.Secundario }
}

function Show-Espera([bool]$colgado) {
  # Esperando a que se cierre Control SII: si sigue abierto sin ventana (colgado), con el boton para cerrarlo
  $v = $script:Ventana
  $v.Esperando = $true
  $v.Nota.ForeColor = Get-Color '#8A5300'
  if ($colgado) {
    $v.Nota.Text = Get-Texto 'Control SII se ha quedado abierto sin ventana. Pulsa ~<Cerrar Control SII~> para seguir.'
    Set-Botones 'Cerrar Control SII' 'Cancelar' 240
  } else {
    $v.Nota.Text = Get-Texto 'Si tienes Control SII abierto en otra ventana, ci~erralo para seguir.'
    Set-Botones '' 'Cancelar' 240
  }
}

function Hide-Espera {
  $v = $script:Ventana
  $v.Esperando = $false
  $v.Nota.ForeColor = Get-Color '#6B7485'
  $v.Nota.Text = $v.NotaNormal
  Set-Botones '' '' 0
}

function Show-Terminado {
  $v = $script:Ventana
  $v.Terminado = $true
  Set-Paso ($v.Pasos.Count + 1)
  $v.Reloj.Stop()
  $v.Barra.Left = 0
  $v.Barra.Width = $v.Pista.Width
  $v.Titulo.Text = Get-Texto 'Control SII est~a actualizado'
  $v.Nota.Text = Get-Texto 'Se est~a abriendo la versi~on nueva.'
  [Windows.Forms.Application]::DoEvents()
  # se cierra cuando ya se ve la ventana de la version nueva (como mucho, 20 segundos)
  $fin = (Get-Date).AddSeconds(20)
  while ((Get-Date) -lt $fin) {
    $nueva = Get-Process | Where-Object { $_.Id -ne $PID -and $_.MainWindowTitle -eq 'Control SII' } | Select-Object -First 1
    if ($nueva) { break }
    Wait-UnRato 300
  }
  Wait-UnRato 500
  $v.Form.Close()
}

function Show-Fallo([string]$motivo, [string]$uv) {
  $v = $script:Ventana
  $v.Terminado = $true
  $v.Reloj.Stop()
  if ($v.Paso -ge 1 -and $v.Paso -le $v.Pasos.Count) {
    $p = $v.Pasos[$v.Paso - 1]
    $p.Marca.Text = [string][char]0x2715; $p.Marca.ForeColor = Get-Color '#B42318'; $p.Texto.ForeColor = Get-Color '#B42318'
  }
  $v.Titulo.Text = Get-Texto 'No se ha podido actualizar'
  $v.Sub.Text = Get-Texto 'Tu configuraci~on y tus datos no han cambiado.'
  $v.Pista.Visible = $false
  # el motivo y, si ha sido uv, lo que ha dicho (lo que sirve para saber que ha pasado)
  $v.Detalle.Text = (@($motivo) + @($script:SalidaUv | Select-Object -Last 6)) -join "`r`n"
  $v.Detalle.Visible = $true
  $v.Nota.Location = New-Object Drawing.Point((P 24), (P 272))
  $v.Nota.ForeColor = Get-Color '#4A5565'
  $v.Nota.Text = Get-Texto 'Abre Control SII y vuelve a intentarlo. Si no se abre, inst~alalo otra vez como la primera vez.'
  $v.Abrir = $null
  if ($uv) {
    try {
      $bin = (& $uv tool dir --bin) -join ''
      foreach ($n in @('control-sii-ventana.exe', 'control-sii.exe')) {
        $r = Join-Path $bin $n
        if (Test-Path -LiteralPath $r) { $v.Abrir = $r; break }
      }
    } catch { }
  }
  Set-Botones $(if ($v.Abrir) { 'Abrir Control SII' } else { '' }) 'Cerrar' 316
  $v.Form.Activate()
  while ($v.Form.Visible) { Wait-UnRato 50 }
}

function Show-Actualizacion {
  # La copia sin consola (CONTROLSII_EN_VENTANA): actualiza ensenando el progreso en su ventana. Devuelve el codigo
  # de salida: 0 si se ha actualizado.
  if ($env:CONTROLSII_GUION) { Remove-Item -LiteralPath $env:CONTROLSII_GUION -ErrorAction SilentlyContinue }
  $hasta = if ($env:CONTROLSII_VERSION -match '^\d+\.\d+\.\d+$') { $env:CONTROLSII_VERSION } else { '' }
  $uv = Find-Uv
  $desde = if ($uv) { Get-VersionInstalada $uv } else { '' }
  try { New-VentanaProgreso $desde $hasta $uv } catch { return 1 }
  # avisa al que la ha lanzado de que ya se ve (para que se cierre)
  if ($env:CONTROLSII_LISTO) {
    try { $ev = [Threading.EventWaitHandle]::OpenExisting($env:CONTROLSII_LISTO); [void]$ev.Set(); $ev.Close() } catch { }
  }
  $v = $script:Ventana
  $motivo = $null
  try {
    Set-Paso 1
    if ($uv) { Wait-Cerrado $uv }
    if ($v.Cancelado) { return 1 }
    Set-Paso 2
    $v.Ocupado = $true
    Install-ControlSII
  } catch {
    $motivo = if ($_.Exception.Message -eq 'Instalacion cancelada') { $script:Motivo } else { $_.Exception.Message }
    if (-not $motivo) { $motivo = 'No se ha podido terminar la instalacion.' }
  } finally {
    $v.Ocupado = $false
  }
  if ($null -eq $motivo) { Show-Terminado; return 0 }
  Show-Fallo $motivo $uv
  return 1
}

# ------------------------------------------------------------------ instalacion
function Install-ControlSII {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
  if (-not $script:Ventana) { Clear-Host }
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
    if ((Invoke-Uv $uv @('python', 'install', $PythonVersion, '--quiet')) -ne 0) { Stop-Instalacion 'No se ha podido instalar Python.' }
    Write-Ok "Python $PythonVersion instalado"
  }

  # 3. Control SII (desde el programa, cuando este ya se ha cerrado: abierto no se puede sustituir)
  if ($env:CONTROLSII_SIN_ASISTENTE -and -not $script:Ventana) { Wait-Cerrado $uv }
  $o = Get-Origen
  $exe = Join-Path (& $uv tool dir --bin) 'control-sii.exe'
  $habia = Test-Path $exe
  Write-Nota $(if ($habia) { 'Actualizando Control SII...' } else { 'Instalando Control SII...' })
  $fijar = @()
  if ($o.Fecha) { $fijar = @('--exclude-newer', $o.Fecha) }  # librerias publicadas antes que esta version
  $codigo = Invoke-Uv $uv (@('tool', 'install', '--python', $PythonVersion, '--force', '--quiet') + $fijar + @($o.Origen))
  if ($codigo -ne 0 -or -not (Test-Path $exe)) { Stop-Instalacion 'No se ha podido instalar Control SII.' }
  & $uv tool update-shell *> $null
  # la ventana (sin consola detras); si una version antigua no la trae, la consola
  $ventana = Join-Path (& $uv tool dir --bin) 'control-sii-ventana.exe'
  $abrir = if (Test-Path $ventana) { $ventana } else { $exe }
  $ver = (& $exe --version) -join ' '
  Write-Ok $(if ($habia) { "Control SII actualizado ($ver)" } else { "Control SII instalado ($ver)" })

  # 4. accesos directos, con el icono de Control SII si esta version lo trae
  if (-not $env:CONTROLSII_SIN_ACCESOS) {
    try {
      $icono = Get-RutaIcono $uv
      $programas = [Environment]::GetFolderPath('Programs')
      New-AccesoDirecto (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Control SII.lnk') $abrir $icono
      New-AccesoDirecto (Join-Path $programas 'Control SII.lnk') $abrir $icono
      if ($abrir -ne $exe) {
        New-AccesoDirecto (Join-Path $programas 'Control SII (consola).lnk') $exe $icono
        # la ventana abierta se agrupa con el acceso del menu Inicio (si no se puede, se sigue igual)
        try { Set-IdAcceso (Join-Path $programas 'Control SII.lnk') } catch { }
      }
      Write-Ok 'Acceso directo "Control SII" en el escritorio y en el menu Inicio'
    } catch {
      Write-Mal "No he podido crear el acceso directo: $($_.Exception.Message)"
      Write-Nota "Puedes abrir el programa escribiendo control-sii en PowerShell."
    }
  }

  # 5. actualizacion desde el programa (CONTROLSII_SIN_ASISTENTE): el programa se ha cerrado para dejarse
  # sustituir; se abre la version nueva en su ventana y esta ventana sabe que todo ha ido bien.
  if ($env:CONTROLSII_SIN_ASISTENTE) {
    if ($habia) {
      if ($script:Ventana) { Set-Paso 3 }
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

function Start-Ventana {
  # Actualizacion pedida desde el programa: vuelve a lanzar este mismo instalador sin consola, con su ventana de
  # progreso, y espera a verla. Devuelve $true si se ha abierto (la actualizacion sigue en ella).
  if (-not $env:CONTROLSII_SIN_ASISTENTE -or $env:CONTROLSII_SIN_VENTANA -or $env:CONTROLSII_EN_VENTANA) { return $false }
  $guion = $null
  try {
    Write-Host ''
    Write-Host '  Abriendo la ventana de la actualizacion...'
    # el texto entero de este instalador, tal como se ha descargado
    $a = ${function:Start-Ventana}.Ast
    while ($a.Parent) { $a = $a.Parent }
    $guion = Join-Path ([IO.Path]::GetTempPath()) ('control-sii-actualizar-' + [guid]::NewGuid().ToString('N') + '.ps1')
    [IO.File]::WriteAllText($guion, $a.Extent.Text)
    # una copia local (ZIP + instalar.bat) se instala desde su carpeta tambien en la ventana
    if (-not $env:CONTROLSII_ORIGEN -and $PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot 'pyproject.toml'))) { $env:CONTROLSII_ORIGEN = $PSScriptRoot }
    $nombre = 'Local\ControlSII-' + [guid]::NewGuid().ToString('N')
    $listo = New-Object Threading.EventWaitHandle -ArgumentList $false, ([Threading.EventResetMode]::ManualReset), $nombre
    $psi = New-Object Diagnostics.ProcessStartInfo (Join-Path $PSHOME 'powershell.exe')
    # con -Command y no -File: la directiva de ejecucion de scripts no se aplica, igual que a "irm | iex"
    $psi.Arguments = '-NoProfile -ExecutionPolicy Bypass -STA -Command "iex ([IO.File]::ReadAllText($env:CONTROLSII_GUION))"'
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $env:CONTROLSII_EN_VENTANA = '1'; $env:CONTROLSII_LISTO = $nombre; $env:CONTROLSII_GUION = $guion
    try { $hijo = [Diagnostics.Process]::Start($psi) }
    finally { $env:CONTROLSII_EN_VENTANA = $null; $env:CONTROLSII_LISTO = $null; $env:CONTROLSII_GUION = $null }
    $fin = (Get-Date).AddSeconds(45)
    while (-not $listo.WaitOne(100)) {
      if ($hijo.HasExited -or (Get-Date) -gt $fin) {
        if (-not $hijo.HasExited) { $hijo.Kill() }
        Remove-Item -LiteralPath $guion -ErrorAction SilentlyContinue
        return $false
      }
    }
    return $true
  } catch {
    if ($guion) { Remove-Item -LiteralPath $guion -ErrorAction SilentlyContinue }
    return $false
  }
}

if ($env:CONTROLSII_EN_VENTANA -eq '1') { $c = Show-Actualizacion; exit ([int](@($c)[-1])) }  # la copia con la ventana
if (Start-Ventana) { exit 0 }                       # la actualizacion sigue en su ventana
if ($env:CONTROLSII_DESDE_PROGRAMA) { exit 1 }      # sin esa ventana no se instala con el programa abierto: lo dice el
try { Install-ControlSII } catch { if ($_.Exception.Message -ne 'Instalacion cancelada') { Write-Mal $_.Exception.Message } }
