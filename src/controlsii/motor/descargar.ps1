<#
.SYNOPSIS
  Descarga de la sede de la AEAT los libros registro SII (facturas emitidas y recibidas) de todas las
  sociedades y actualiza los ficheros de la carpeta rutas.descargas_aeat de la configuracion.
  Normalmente no se ejecuta a mano: lo lanza "control-sii descargar".

.DESCRIPTION
  Para cada sociedad de CONSOLIDADO\SII_Sociedades.csv:
    1. Busca su certificado en el almacen de Windows del usuario (por el NIF de la entidad).
    2. Pide a sii_actualizar.py los periodos a descargar (Parcial y Pendiente segun el control, mas los
       ultimos meses cerrados que indique -Revisar).
    3. Descarga de la AEAT el ZIP de cada periodo (las mismas direcciones que usa "Exportacion sin limite").
       Solo consulta: no envia, modifica ni presenta nada.
    4. Llama a sii_actualizar.py aplicar, que actualiza los CSV de la sociedad, su Excel Libros_Registro,
       el control de descargas y los CSV de CONSOLIDADO.
  Al final regenera CONSOLIDADO\SII_Consolidado.xlsx y deja un resumen en logs\ultimo_resultado.json.

  Este fichero no lleva tildes a proposito (Windows PowerShell 5.1 las lee mal sin BOM).

.EXAMPLE
  .\descargar.ps1                      # todas las sociedades, periodos pendientes + ultimo mes cerrado
  .\descargar.ps1 -Nif B00000001       # solo una sociedad
  .\descargar.ps1 -Revisar 12          # ademas vuelve a descargar los 12 ultimos meses cerrados
  .\descargar.ps1 -Todo -Nif B00000001 # todo el historico de una sociedad
#>
param(
  [string]$Base,
  [string[]]$Nif,
  [int]$Revisar = 1,
  [int]$MesesProveedores = -1,
  [int]$EsperaCertificadosMin = -1,
  [int]$IntervaloCertificadosMin = 10,
  [switch]$Todo,
  [string]$Python = 'python',
  [string]$Hoy,
  [switch]$Eventos
)

$ErrorActionPreference = 'Stop'
# Con -Eventos (lo usa control-sii) la consola no recibe el registro detallado, que va solo al fichero de log,
# sino una linea JSON por evento ('@@{...}') con la que el programa dibuja el progreso.
# -Nif admite 'B1,B2' (asi llega desde control-sii, porque con -File no se pueden pasar varios valores sueltos)
if ($Nif) { $Nif = @($Nif | ForEach-Object { $_ -split '[,;\s]+' } | Where-Object { $_ } | ForEach-Object { $_.ToUpper() }) }
if ($Eventos) { [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false) }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Web

$Aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$CfgRuta = if ($env:SII_CONFIG) { $env:SII_CONFIG } else { Join-Path $env:APPDATA 'ControlSII\config.json' }
if (-not (Test-Path -LiteralPath $CfgRuta)) { throw "No encuentro la configuracion ($CfgRuta). Ejecuta: control-sii configurar" }
$CfgDir = Split-Path -Parent $CfgRuta
$Cfg = [IO.File]::ReadAllText($CfgRuta, [Text.Encoding]::UTF8) | ConvertFrom-Json
$PatronesCert = @($Cfg.certificados.patrones_subject)
if (-not $PatronesCert) { $PatronesCert = @('VATES-{nif}', '\(R:\s*{nif}\)') }
if ($MesesProveedores -lt 0) { $MesesProveedores = if ($null -ne $Cfg.meses_proveedores) { [int]$Cfg.meses_proveedores } else { 12 } }
if ($EsperaCertificadosMin -lt 0) { $EsperaCertificadosMin = if ($null -ne $Cfg.espera_certificados_min) { [int]$Cfg.espera_certificados_min } else { 0 } }
function Resolve-RutaCfg([string]$r) { if ([IO.Path]::IsPathRooted($r)) { $r } else { Join-Path $CfgDir $r } }
if (-not $Base) { $Base = Resolve-RutaCfg $Cfg.rutas.descargas_aeat }
$Base = (Resolve-Path -LiteralPath $Base).Path
$Sede = 'https://www1.agenciatributaria.gob.es/wlpl/SSII-FACT/'
$SedeWs = 'https://www1.agenciatributaria.gob.es/wlpl/SSII-FACT/ws/fr/SiiFactFRV1SOAP'
$Sello = Get-Date -Format 'yyyy-MM-dd_HHmm'
$Raiz = Join-Path $env:LOCALAPPDATA 'ControlSII\trabajo'
$Work = Join-Path $Raiz $Sello
$Out = Join-Path $Work 'out'
$Logs = if ($Cfg.rutas.logs) { Resolve-RutaCfg $Cfg.rutas.logs } else { Join-Path $CfgDir 'logs' }
New-Item -ItemType Directory -Force -Path $Work, $Out, $Logs | Out-Null
$LogFile = Join-Path $Logs "sii_$Sello.log"
$Inicio = Get-Date

function Send-Evento([string]$tipo, $datos) {
  if (-not $Eventos) { return }
  $d = [ordered]@{ tipo = $tipo }
  foreach ($k in $datos.Keys) { $d[$k] = $datos[$k] }
  [Console]::Out.WriteLine('@@' + ($d | ConvertTo-Json -Compress -Depth 4))
  [Console]::Out.Flush()
}

function Write-Log([string]$t) {
  $l = '{0}  {1}' -f (Get-Date -Format 'HH:mm:ss'), $t
  if (-not $Eventos) { Write-Host $l }
  [IO.File]::AppendAllText($LogFile, $l + "`r`n", (New-Object Text.UTF8Encoding($true)))
}

function Invoke-Py([string[]]$Argumentos) { return Invoke-PyScript 'sii_actualizar.py' $Argumentos }

function Invoke-PyScript([string]$Script, [string[]]$Argumentos) {
  # Ejecuta un script de esta carpeta con python y devuelve codigo, salida y errores sin que stderr pare el script.
  $psi = New-Object Diagnostics.ProcessStartInfo
  $psi.FileName = $Python
  $todos = @((Join-Path $Aqui $Script)) + $Argumentos
  $psi.Arguments = ($todos | ForEach-Object { '"' + ($_ -replace '"', '') + '"' }) -join ' '
  $psi.UseShellExecute = $false
  $psi.RedirectStandardOutput = $true
  $psi.RedirectStandardError = $true
  $psi.CreateNoWindow = $true
  $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
  $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
  $psi.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
  $p = [Diagnostics.Process]::Start($psi)
  $o = $p.StandardOutput.ReadToEndAsync()
  $e = $p.StandardError.ReadToEndAsync()
  $p.WaitForExit()
  return [pscustomobject]@{ Codigo = $p.ExitCode; Salida = $o.Result; Error = $e.Result }
}

function Read-Json([string]$ruta) {
  return ([IO.File]::ReadAllText($ruta, [Text.Encoding]::UTF8) | ConvertFrom-Json)
}

function Test-CertificadoValido($c) {
  # Que Windows lo de por bueno: su cadena llega a una entidad raiz de confianza (no es uno de prueba ni hecho a mano)
  # y, si el certificado limita sus usos, uno de ellos es identificarse ante un servidor, que es lo que hace con la AEAT.
  # Sin consultar la revocacion: eso ya lo hace Windows al conectar, y aqui solo haria esperar.
  $eku = @($c.Extensions | Where-Object { $_ -is [Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension] })
  if ($eku.Count -gt 0) {
    $usos = @($eku[0].EnhancedKeyUsages | ForEach-Object { $_.Value })
    if (-not ($usos -contains '1.3.6.1.5.5.7.3.2' -or $usos -contains '2.5.29.37.0')) { return $false }
  }
  $cadena = New-Object Security.Cryptography.X509Certificates.X509Chain
  $cadena.ChainPolicy.RevocationMode = [Security.Cryptography.X509Certificates.X509RevocationMode]::NoCheck
  $cadena.ChainPolicy.UrlRetrievalTimeout = [TimeSpan]::FromSeconds(5)
  try { return [bool]$cadena.Build($c) } catch { return $false } finally { $cadena.Reset() }
}

function Get-Certificado([string]$n) {
  # Certificado vigente, con clave privada, cuyo titular es la entidad con ese NIF. Si hay varios, primero los que
  # Windows da por buenos y, entre ellos, el que mas tarde caduca: asi uno de prueba que dure mas no gana al de verdad.
  # Si ninguno lo es, se usa igual (como antes) y el registro lo avisa: la AEAT dira si lo acepta.
  $ahora = Get-Date
  Get-ChildItem Cert:\CurrentUser\My |
    Where-Object { $s = $_.Subject; (@($PatronesCert | Where-Object { $s -match $_.Replace('{nif}', [regex]::Escape($n)) }).Count -gt 0) -and $_.HasPrivateKey -and $_.NotAfter -gt $ahora -and $_.NotBefore -le $ahora } |
    Sort-Object @{ Expression = { Test-CertificadoValido $_ }; Descending = $true }, @{ Expression = 'NotAfter'; Descending = $true } |
    Select-Object -First 1
}

function Get-Url([string]$libro, [string]$n, [string]$ej, [string]$per) {
  if ($libro -eq 'E') {
    $p = [ordered]@{ FLFE_NIF_TITULAR = $n; FLFE_EJERCICIO = $ej; FLFE_PERIODO = $per; FLFE_NIF_TITULAR_CER = '';
      FLFE_RBTIPO_FACT_EMI = '1'; FLFE_NIF_CONTRAP = ''; FLFE_PAIS_CONTRAP = '00'; FLFE_TIPO_CONTRAP = '00';
      FLFE_ID_CONTRAP = ''; FLFE_NOMRAZ_CONTR = ''; FLFE_SERIENUM_FAC_EMI = ''; FLFE_FECHA_EXPEFAC_EMI = '';
      FLFE_TIMESTAMP_INI = ''; FLFE_TIMESTAMP_FIN = ''; FLE_ESTADO_CUADRE = '0'; FLFE_TIPOCOMUNICACION = '00';
      FLFE_FECH_CUADRE_INI = ''; FLFE_FECH_CUADRE_FIN = ''; ES_ANUAL = 'N' }
    $pag = 'ExportacionEmitidasZip'
  } else {
    $p = [ordered]@{ LFR_EJERCICIO = $ej; LFR_PERIODO = $per; LFR_NIF_TITULAR = $n; LFR_SERIENUM_FAC_EMI = '';
      LFR_FECHA_EXPEFAC_EMI = ''; LFR_NOMRAZ_CONTR = ''; LFR_NIFFACTURA_EMI = ''; LFR_PAIS_FACT_EMI = '00';
      LFR_TIPO_FACT_EMI = '00'; LFR_ID_FACT_EMI = ''; LFR_TIPOCOMUNICACION = '00'; LFR_ESTADO_CUADRE = '0';
      LFR_NIF_TITULAR_CER = ''; LFR_TIMESTAMP_INI = ''; LFR_TIMESTAMP_FIN = ''; LFR_RBTIPO_FACT_EMI = '1';
      LFR_FCUADRE_INI = ''; LFR_FCUADRE_FIN = '' }
    $pag = 'FRecibidasQueryExcel'
  }
  $q = ($p.GetEnumerator() | ForEach-Object { $_.Key + '=' + [uri]::EscapeDataString([string]$_.Value) }) -join '&'
  return $Sede + $pag + '?' + $q
}

function Get-Informadas($cert, [string]$n, [string]$nombre, [string]$ej, [string]$per, [string]$dir) {
  # Servicio web ConsultaLRFactInformadasProveedor (SiiFactFRV1SOAP): facturas que los proveedores han declarado
  # con la sociedad como destinataria, del mes de imputacion indicado. Solo consulta. Pagina de 10.000 en 10.000.
  # Guarda cada pagina como P_AAAA_MM_N.xml. Devuelve el texto del error o $null.
  $ns = 'https://www2.agenciatributaria.gob.es/static_files/common/internet/dep/aplicaciones/es/aeat/ssii/fact/ws/'
  $esc = { param($s) [Security.SecurityElement]::Escape([string]$s) }
  $clave = ''
  for ($pag = 1; $pag -le 50; $pag++) {
    $xml = '<?xml version="1.0" encoding="UTF-8"?>' +
      '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:siiLRC="' + $ns + 'ConsultaLR.xsd" xmlns:sii="' + $ns + 'SuministroInformacion.xsd">' +
      '<soapenv:Header/><soapenv:Body><siiLRC:ConsultaLRFactInformadasProveedor>' +
      '<sii:Cabecera><sii:IDVersionSii>1.1</sii:IDVersionSii><sii:TitularLRFR><sii:NombreRazon>' + (& $esc $nombre) + '</sii:NombreRazon><sii:NIF>' + (& $esc $n) + '</sii:NIF></sii:TitularLRFR></sii:Cabecera>' +
      '<siiLRC:FiltroConsulta><sii:PeriodoImputacion><sii:EjercicioImputacion>' + $ej + '</sii:EjercicioImputacion><sii:PeriodoImputacion>' + $per + '</sii:PeriodoImputacion></sii:PeriodoImputacion>' +
      $clave + '</siiLRC:FiltroConsulta></siiLRC:ConsultaLRFactInformadasProveedor></soapenv:Body></soapenv:Envelope>'
    $destino = Join-Path $dir ("P_{0}_{1}_{2}.xml" -f $ej, $per, $pag)
    try {
      $req = [Net.HttpWebRequest][Net.WebRequest]::Create($SedeWs)
      $req.Method = 'POST'
      $req.ContentType = 'text/xml; charset=UTF-8'
      $req.Headers.Add('SOAPAction', '""')
      [void]$req.ClientCertificates.Add($cert)
      $req.ConnectionGroupName = "SII-$n"
      $req.Timeout = 180000
      $req.ReadWriteTimeout = 600000
      $cuerpo = [Text.Encoding]::UTF8.GetBytes($xml)
      $req.ContentLength = $cuerpo.Length
      $s = $req.GetRequestStream(); $s.Write($cuerpo, 0, $cuerpo.Length); $s.Close()
      $resp = $null
      try { $resp = $req.GetResponse() }
      catch { $we = $_.Exception.GetBaseException(); if ($we -is [Net.WebException] -and $we.Response) { $resp = $we.Response } else { throw } }
      $ms = New-Object IO.MemoryStream
      $rs = $resp.GetResponseStream(); $rs.CopyTo($ms); $rs.Close(); $resp.Close()
      [IO.File]::WriteAllBytes($destino, $ms.ToArray())
      $doc = New-Object Xml.XmlDocument
      $doc.Load($destino)
      if ($doc.SelectSingleNode("//*[local-name()='Fault']")) {
        return ("{0}/{1}: {2}" -f $ej, $per, $doc.SelectSingleNode("//*[local-name()='faultstring']").InnerText)
      }
      $ind = $doc.SelectSingleNode("//*[local-name()='IndicadorPaginacion']")
      if (-not $ind -or $ind.InnerText -ne 'S') { return $null }
      # siguiente pagina: a partir de la ultima factura recibida
      $ult = @($doc.SelectNodes("//*[local-name()='RegistroRespuestaConsultaLRFactInformadasProveedor']"))[-1]
      $idf = $ult.SelectSingleNode("*[local-name()='IDFactura']")
      $em = $idf.SelectSingleNode("*[local-name()='IDEmisorFactura']")
      $clave = '<sii:ClavePaginacion><sii:IDEmisorFactura><sii:NombreRazon>' + (& $esc $em.SelectSingleNode("*[local-name()='NombreRazon']").InnerText) +
        '</sii:NombreRazon><sii:NIF>' + (& $esc $em.SelectSingleNode("*[local-name()='NIF']").InnerText) + '</sii:NIF></sii:IDEmisorFactura>' +
        '<sii:NumSerieFacturaEmisor>' + (& $esc $idf.SelectSingleNode("*[local-name()='NumSerieFacturaEmisor']").InnerText) + '</sii:NumSerieFacturaEmisor>' +
        '<sii:FechaExpedicionFacturaEmisor>' + (& $esc $idf.SelectSingleNode("*[local-name()='FechaExpedicionFacturaEmisor']").InnerText) + '</sii:FechaExpedicionFacturaEmisor></sii:ClavePaginacion>'
    } catch {
      if (Test-Path $destino) { Remove-Item $destino -Force -ErrorAction SilentlyContinue }
      return ("{0}/{1}: {2}" -f $ej, $per, $_.Exception.GetBaseException().Message)
    }
  }
  return ("{0}/{1}: mas de 50 paginas, se corta" -f $ej, $per)
}

function Test-CensoSii($cert, [string]$n, [string]$nombre, [string]$dir) {
  # Una sola consulta (facturas de proveedores del mes actual) para saber si la sociedad esta en el censo
  # del SII. La AEAT contesta con el codigo 4133 si no lo esta. Devuelve $true, $false o $null (no se sabe).
  $m = if ($Hoy) { [datetime]::ParseExact($Hoy, 'yyyy-MM-dd', $null) } else { Get-Date }
  $e = Get-Informadas $cert $n $nombre $m.ToString('yyyy') $m.ToString('MM') $dir
  Get-ChildItem -Path $dir -Filter 'P_*.xml' -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
  if (-not $e) { return $true }
  if ($e -match '4133|Censo SII') { return $false }
  return $null
}

function Test-ConHistorico([string]$n) {
  # La sociedad ya tiene meses descargados con facturas (pudo estar en el SII y darse de baja despues).
  $f = Join-Path $Base 'SII_control_descargas.csv'
  if (-not (Test-Path -LiteralPath $f)) { return $false }
  foreach ($l in [IO.File]::ReadAllLines($f, [Text.Encoding]::UTF8)) {
    $c = $l.Split(';')
    if ($c.Count -ge 7 -and $c[1] -eq $n -and $c[5] -eq 'Descargado' -and $c[6] -match '^[1-9]') { return $true }
  }
  return $false
}

function Get-Libro($cert, [string]$n, [string]$libro, [string]$ej, [string]$per, [string]$destino) {
  # Una peticion GET con el certificado de la sociedad. Cada NIF usa su propio grupo de conexiones para
  # que nunca se reutilice una conexion abierta con el certificado de otra sociedad.
  $res = @{ libro = $libro; ej = $ej; per = $per; ok = $false; status = 0; msg = '' }
  try {
    $req = [Net.HttpWebRequest][Net.WebRequest]::Create((Get-Url $libro $n $ej $per))
    $req.Method = 'GET'
    [void]$req.ClientCertificates.Add($cert)
    $req.ConnectionGroupName = "SII-$n"
    $req.UserAgent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) sii_descargar_aeat'
    $req.Timeout = 180000
    $req.ReadWriteTimeout = 600000
    $req.AutomaticDecompression = [Net.DecompressionMethods]::GZip -bor [Net.DecompressionMethods]::Deflate
    $resp = $null
    try { $resp = $req.GetResponse() }
    catch {
      $we = $_.Exception.GetBaseException()
      if ($we -is [Net.WebException] -and $we.Response) { $resp = $we.Response } else { throw }
    }
    $res.status = [int]$resp.StatusCode
    $ms = New-Object IO.MemoryStream
    $s = $resp.GetResponseStream(); $s.CopyTo($ms); $s.Close(); $resp.Close()
    $bytes = $ms.ToArray()
    if ($res.status -eq 200 -and $bytes.Length -ge 4 -and $bytes[0] -eq 0x50 -and $bytes[1] -eq 0x4B) {
      [IO.File]::WriteAllBytes($destino, $bytes)
      $res.ok = $true
      $res.fichero = [IO.Path]::GetFileName($destino)
    } else {
      $t = [Text.Encoding]::GetEncoding(1252).GetString($bytes)
      $t = ($t -replace '(?s)<script.*?</script>', ' ' -replace '(?s)<style.*?</style>', ' ' -replace '<[^>]+>', ' ' -replace '\s+', ' ').Trim()
      if ($t.Length -gt 400) { $t = $t.Substring(0, 400) }
      $res.msg = $t
    }
  } catch {
    $res.msg = $_.Exception.GetBaseException().Message
  }
  return $res
}

# ---------------------------------------------------------------------------------------------------
$resumen = [ordered]@{ fecha = (Get-Date -Format 'yyyy-MM-dd HH:mm'); base = $Base; log = $LogFile; sociedades = @(); consolidado = $null; errores = 0 }
$salida = 0
try {
  Write-Log "Descarga de libros SII de la AEAT. Carpeta: $Base"

  # no lanzar dos ejecuciones a la vez
  $candado = Join-Path $Raiz 'en_curso.lock'
  # El candado guarda el PID del proceso. Si ese proceso ya no existe (descarga cortada a medias), se ignora.
  if (Test-Path $candado) {
    $pidCandado = 0
    [void][int]::TryParse(((Get-Content $candado -ErrorAction SilentlyContinue | Select-Object -First 1) -split ';')[0], [ref]$pidCandado)
    $vivo = $pidCandado -gt 0 -and (Get-Process -Id $pidCandado -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match 'powershell|pwsh' })
    if ($vivo -and $pidCandado -ne $PID) {
      $candado = $null
      throw "Ya hay otra descarga en curso (proceso $pidCandado)."
    }
    Write-Log "Se ignora un candado de una descarga anterior que no termino."
  }
  Set-Content -Path $candado -Value ("{0};{1}" -f $PID, $Sello)

  $v = Invoke-Py @('--help')
  if ($v.Codigo -ne 0) { throw "Python no arranca o falta openpyxl ($Python): $($v.Error)" }

  # 1. periodos por sociedad
  $fper = Join-Path $Work 'periodos.json'
  $a = @('periodos', '--base', $Base, '--revisar', [string]$Revisar, '--salida', $fper)
  if ($Todo) { $a += '--todo' }
  if ($Hoy) { $a += @('--hoy', $Hoy) }
  $r = Invoke-Py $a
  if ($r.Codigo -ne 0) { throw "No se han podido calcular los periodos: $($r.Error) $($r.Salida)" }
  $socs = @(Read-Json $fper)
  # NIF de 9 letras o cifras y carpeta de un solo nivel: el NIF va a la consulta y la carpeta se une a la de descargas
  $malas = @($socs | Where-Object { -not ($_.nif -cmatch '^[A-Z0-9]{9}$') -or ([string]$_.carpeta) -match '[\\/:*?"<>|]|^\s|\s$|^[.\s]*$' })
  foreach ($m in $malas) { Write-Log ("Se ignora una sociedad con NIF o carpeta no valida: {0}" -f $m.nif) }
  $socs = @($socs | Where-Object { $malas -notcontains $_ })
  if ($Nif) { $socs = @($socs | Where-Object { $Nif -contains $_.nif }) }
  Write-Log ("Sociedades: {0}. Periodos a pedir: {1}" -f $socs.Count, (($socs | ForEach-Object { @($_.periodos).Count } | Measure-Object -Sum).Sum))
  Send-Evento 'inicio' @{ sociedades = $socs.Count; log = $LogFile }

  # Si los certificados los publica un gestor centralizado (solo mientras esta abierto), puede que aun no esten en Windows.
  # Si no hay ninguno, se espera a que se abra: reintento cada $IntervaloCertificadosMin minutos durante $EsperaCertificadosMin.
  $limite = (Get-Date).AddMinutes($EsperaCertificadosMin)
  while ($true) {
    $con = @($socs | Where-Object { Get-Certificado $_.nif }).Count
    if ($con -gt 0 -or (Get-Date) -ge $limite) { break }
    Write-Log ("No hay ningun certificado de las sociedades en Windows (gestor de certificados cerrado?). Nuevo intento en {0} min, hasta las {1:HH:mm}" -f $IntervaloCertificadosMin, $limite)
    Send-Evento 'espera' @{ minutos = $IntervaloCertificadosMin; hasta = $limite.ToString('HH:mm') }
    Start-Sleep -Seconds (60 * $IntervaloCertificadosMin)
  }
  if ($con -eq 0) {
    $resumen.error_general = "Sin certificados en Windows (esperados $EsperaCertificadosMin min)"
    Write-Log $resumen.error_general
  } else {
    Write-Log ("Certificados disponibles: {0} de {1} sociedades" -f $con, $socs.Count)
  }

  $iSoc = 0
  foreach ($soc in $socs) {
    $iSoc++
    Send-Evento 'sociedad' @{ i = $iSoc; n = $socs.Count; nif = $soc.nif; nombre = $soc.sociedad; periodos = @($soc.periodos).Count }
    $item = [ordered]@{ nif = $soc.nif; carpeta = $soc.carpeta; sociedad = $soc.sociedad; estado = 'OK'; periodos = @(); errores = @(); no_copiados = @(); proveedores = $null }
    $pers = @($soc.periodos)
    $cert = Get-Certificado $soc.nif
    if (-not $cert) {
      $item.estado = 'SIN CERTIFICADO'
      $item.errores += "No hay certificado vigente con clave privada para $($soc.nif) en el almacen de Windows"
      Write-Log ("{0}: SIN CERTIFICADO vigente para {1}" -f $soc.carpeta, $soc.nif)
      Send-Evento 'fin_sociedad' @{ nif = $soc.nif; estado = $item.estado; registros = 0; errores = 1 }
      $resumen.errores++; $resumen.sociedades += $item; continue
    }
    Write-Log ("{0} ({1}): {2} periodos. Certificado valido hasta {3:dd/MM/yyyy}" -f $soc.carpeta, $soc.nif, $pers.Count, $cert.NotAfter)
    if (-not (Test-CertificadoValido $cert)) {
      Write-Log ("   AVISO: Windows no da por bueno el certificado de {0} (su emisor no es de confianza o no sirve para identificarse). La AEAT puede rechazarlo." -f $soc.nif)
    }
    $dsoc = Join-Path $Work ($soc.carpeta -replace '[^A-Za-z0-9]+', '_')
    New-Item -ItemType Directory -Force -Path $dsoc | Out-Null

    # 1a. antes de nada, una consulta para saber si la sociedad esta en el censo del SII
    Send-Evento 'fase' @{ nif = $soc.nif; fase = 'censo' }
    $censo = Test-CensoSii $cert $soc.nif $soc.sociedad $dsoc
    [void][Net.ServicePointManager]::FindServicePoint([uri]$SedeWs).CloseConnectionGroup("SII-$($soc.nif)")
    if ($censo -eq $false) {
      if (Test-ConHistorico $soc.nif) {
        Write-Log ("{0}: la AEAT dice que no esta en el censo del SII (baja?). Tiene meses ya descargados: se revisan los pendientes" -f $soc.carpeta)
        $item.errores += 'La AEAT dice que no está en el censo del SII (¿se ha dado de baja?)'
        $MesesProvSoc = 0
      } else {
        $item.estado = 'NO ESTA EN EL SII'
        Write-Log ("{0}: no esta en el censo del SII (codigo 4133). No se descarga." -f $soc.carpeta)
        Send-Evento 'fin_sociedad' @{ nif = $soc.nif; estado = $item.estado; registros = 0; errores = 0 }
        $resumen.sociedades += $item; continue
      }
    } else { $MesesProvSoc = $MesesProveedores }

    # 1b. facturas que los proveedores han declarado a nombre de la sociedad (ultimos $MesesProveedores meses)
    if ($MesesProvSoc -gt 0) {
      $dprov = Join-Path $dsoc 'proveedores'
      New-Item -ItemType Directory -Force -Path $dprov | Out-Null
      $hoyP = if ($Hoy) { [datetime]::ParseExact($Hoy, 'yyyy-MM-dd', $null) } else { Get-Date }
      $errP = @()
      for ($k = $MesesProvSoc - 1; $k -ge 0; $k--) {
        $m = $hoyP.AddMonths(-$k)
        Send-Evento 'paso' @{ nif = $soc.nif; fase = 'proveedores'; hecho = $MesesProvSoc - 1 - $k; total = $MesesProvSoc; periodo = $m.ToString('yyyy/MM') }
        $e = Get-Informadas $cert $soc.nif $soc.sociedad $m.ToString('yyyy') $m.ToString('MM') $dprov
        if ($e) { $errP += $e }
        Start-Sleep -Milliseconds 300
      }
      [void][Net.ServicePointManager]::FindServicePoint([uri]$SedeWs).CloseConnectionGroup("SII-$($soc.nif)")
      $r = Invoke-PyScript 'sii_proveedores.py' @('importar', '--base', $Base, '--dir', $dprov, '--nif', $soc.nif)
      if ($r.Codigo -ne 0) { $errP += "sii_proveedores.py importar ha fallado: $($r.Error)" }
      else {
        $ip = $r.Salida | ConvertFrom-Json
        $errP += @($ip.errores)
        $item.proveedores = [ordered]@{ registros = $ip.registros; no_contrastadas = $ip.no_contrastadas; meses = @($ip.meses).Count }
        Write-Log ("   Facturas informadas por proveedores: {0} en {1} meses ({2} no contrastadas)" -f $ip.registros, @($ip.meses).Count, $ip.no_contrastadas)
      }
      foreach ($e in $errP) { Write-Log "   ERROR proveedores: $e"; $item.errores += "Proveedores: $e" }
      if ($errP.Count -gt 0) { $item.estado = 'CON ERRORES'; $resumen.errores++ }
    }

    if ($pers.Count -eq 0) {
      Write-Log ("{0}: ningun periodo de los libros pendiente" -f $soc.carpeta)
      Send-Evento 'fin_sociedad' @{ nif = $soc.nif; estado = $item.estado; registros = 0; errores = $item.errores.Count }
      $resumen.sociedades += $item; continue
    }

    # 2. descargas
    $resultados = @()
    $hechos = 0
    foreach ($q in $pers) {
      Send-Evento 'paso' @{ nif = $soc.nif; fase = 'libros'; hecho = $hechos; total = $pers.Count; periodo = ('{0}/{1}' -f $q.ej, $q.per); libro = $q.libro }
      $hechos++
      $dest = Join-Path $dsoc ("{0}_{1}_{2}.zip" -f $q.libro, $q.ej, $q.per)
      $x = Get-Libro $cert $soc.nif $q.libro $q.ej $q.per $dest
      if (-not $x.ok) { Start-Sleep -Seconds 3; $x = Get-Libro $cert $soc.nif $q.libro $q.ej $q.per $dest }
      if (-not $x.ok) { Write-Log ("   {0} {1}/{2}: ERROR {3} {4}" -f $q.libro, $q.ej, $q.per, $x.status, $x.msg) }
      $resultados += $x
      Start-Sleep -Milliseconds 400
    }
    $sp = [Net.ServicePointManager]::FindServicePoint([uri]$Sede)
    [void]$sp.CloseConnectionGroup("SII-$($soc.nif)")

    Send-Evento 'fase' @{ nif = $soc.nif; fase = 'guardando' }
    $fdesc = Join-Path $dsoc 'descarga.json'
    $payload = [ordered]@{ nif = $soc.nif; sociedad = $soc.sociedad; carpeta = $soc.carpeta; fecha = (Get-Date).ToString('s'); resultados = $resultados }
    [IO.File]::WriteAllText($fdesc, ($payload | ConvertTo-Json -Depth 5), (New-Object Text.UTF8Encoding($false)))

    # 3. aplicar
    # el consolidado no se toca aqui: se reescribe una sola vez al final, con todas las sociedades (consolidar)
    $a = @('aplicar', '--base', $Base, '--descarga', $fdesc, '--out', $Out, '--consolidado-al-final', '--publicar', '--silencioso')
    if ($Hoy) { $a += @('--hoy', $Hoy) }
    $r = Invoke-Py $a
    if ($r.Codigo -ne 0) {
      $item.estado = 'ERROR'
      $item.errores += "sii_actualizar.py aplicar ha fallado: $($r.Error)"
      Write-Log ("   ERROR al aplicar: {0}" -f $r.Error)
      Send-Evento 'fin_sociedad' @{ nif = $soc.nif; estado = $item.estado; registros = 0; errores = 1 }
      $resumen.errores++; $resumen.sociedades += $item; continue
    }
    # igual que nombre_pref() de sii_actualizar.py: la carpeta lleva numero ('12. EJEMPLO'), los ficheros no
    $pref = 'SII_' + ((($soc.carpeta -replace '^\s*\d+\.\s*', '') -replace '[^A-Za-z0-9]+', '_').Trim('_'))
    $inf = Read-Json (Join-Path $Out "informe_$pref.json")
    $item.periodos = @($inf.periodos)
    $item.errores = @($inf.errores | ForEach-Object { "{0} {1}: {2}" -f $_.libro, $_.periodo, $_.error })
    $item.no_copiados = @($inf.no_copiados | ForEach-Object { "{0} ({1})" -f $_.fichero, $_.error })
    foreach ($p in $item.periodos) {
      $cambio = ''
      if ([string]$p.registros_antes -ne '' -and [string]$p.registros_antes -ne [string]$p.registros) { $cambio = " (antes $($p.registros_antes))" }
      Write-Log ("   {0} {1}: {2}, {3} registros{4}" -f $p.libro, $p.periodo, $p.estado, $p.registros, $cambio)
    }
    foreach ($e in $item.errores) { Write-Log "   ERROR $e" }
    foreach ($e in $item.no_copiados) { Write-Log "   NO COPIADO (fichero abierto?): $e" }
    if ($item.errores.Count -gt 0 -or $item.no_copiados.Count -gt 0) { $item.estado = 'CON ERRORES'; $resumen.errores++ }
    $nReg = 0; foreach ($p in $item.periodos) { $nReg += [int]('0' + [string]$p.registros) }
    Send-Evento 'fin_sociedad' @{ nif = $soc.nif; estado = $item.estado; registros = $nReg; errores = $item.errores.Count + $item.no_copiados.Count; periodos = @($item.periodos).Count }
    $resumen.sociedades += $item
  }

  # 4. Consolidado, una sola vez para todas las sociedades descargadas: sus 4 CSV y el Excel
  Send-Evento 'consolidado' @{}
  if (@($resumen.sociedades | Where-Object { @($_.periodos).Count -gt 0 }).Count -gt 0) {
    $a = @('consolidar', '--base', $Base, '--out', $Out, '--publicar')
    if ($Hoy) { $a += @('--hoy', $Hoy) }
    $r = Invoke-Py $a
    if ($r.Codigo -ne 0) {
      $resumen.consolidado = "ERROR: $($r.Error)"; $resumen.errores++
      Write-Log "CONSOLIDADO: ERROR $($r.Error)"
    } else {
      $c = $r.Salida | ConvertFrom-Json
      $noCopiados = @($c.no_copiados | ForEach-Object { Split-Path $_.fichero -Leaf })
      if ($c.error_excel) {
        $resumen.consolidado = "Los CSV estan al dia, pero SII_Consolidado.xlsx ha fallado: $($c.error_excel)"; $resumen.errores++
        Write-Log "CONSOLIDADO: ERROR en el Excel $($c.error_excel)"
      } elseif ($noCopiados.Count -gt 0) {
        $resumen.consolidado = "No se ha podido copiar $($noCopiados -join ', ') (abierto?). Queda en $Out"; $resumen.errores++
        Write-Log ("CONSOLIDADO: no se ha podido copiar (abierto en Excel?): {0}" -f ($noCopiados -join ', '))
      } else {
        $resumen.consolidado = 'OK'
        Write-Log ("CONSOLIDADO: CSV y SII_Consolidado.xlsx al dia ({0} sociedades)" -f @($c.sociedades).Count)
      }
    }
  } else { $resumen.consolidado = 'Sin cambios' }
}
catch {
  $resumen.errores++
  $resumen.error_general = $_.Exception.Message
  Write-Log "ERROR GENERAL: $($_.Exception.Message)"
}
finally {
  if ($candado -and (Test-Path $candado)) { Remove-Item $candado -Force -ErrorAction SilentlyContinue }
  $resumen.duracion_segundos = [int]((Get-Date) - $Inicio).TotalSeconds
  [IO.File]::WriteAllText((Join-Path $Logs 'ultimo_resultado.json'), ($resumen | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding($false)))
  Write-Log ("Fin. Errores: {0}. Duracion: {1} s. Resumen: logs\ultimo_resultado.json" -f $resumen.errores, $resumen.duracion_segundos)
  # limpieza: descargas de trabajo de mas de 30 dias y logs de mas de 180
  Get-ChildItem $Raiz -Directory -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-30) } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
  Get-ChildItem $Logs -Filter 'sii_*.log' -ErrorAction SilentlyContinue | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-180) } | Remove-Item -Force -ErrorAction SilentlyContinue
}
if ($resumen.errores -gt 0) { $salida = 1 }
exit $salida
