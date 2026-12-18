"""Certificados electrónicos instalados en Windows (almacén personal del usuario)."""
import json
import re
import subprocess
from datetime import date, datetime

from controlsii.nif import normalizar
from controlsii.sistema import POWERSHELL

# valido: si Windows lo da por bueno, con el mismo criterio que la descarga (Test-CertificadoValido en
# motor/descargar.ps1): su cadena llega a una entidad raíz de confianza y, si limita sus usos, sirve para identificarse
_PS = r'''
[Console]::OutputEncoding = [Text.Encoding]::UTF8
function Test-CertificadoValido($c) {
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
$l = @(Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.HasPrivateKey } | ForEach-Object {
  [pscustomobject]@{ subject = $_.Subject; emisor = $_.Issuer; desde = $_.NotBefore.ToString('yyyy-MM-dd');
                     hasta = $_.NotAfter.ToString('yyyy-MM-dd'); huella = $_.Thumbprint;
                     valido = (Test-CertificadoValido $_) } })
ConvertTo-Json -InputObject $l -Compress -Depth 3
'''


def _campo(subject, clave):
    m = re.search(r'(?:^|,\s*)' + re.escape(clave) + r'=("(?:[^"]|"")*"|[^,]*)', subject)
    if not m:
        return ''
    v = m.group(1).strip()
    return v[1:-1].replace('""', '"') if v.startswith('"') else v


def interpretar(subject):
    """Saca del 'subject' del certificado el NIF de la entidad representada y su nombre.
    Certificado de representante: CN=... (R: B12345678), O=EMPRESA, OID.2.5.4.97=VATES-B12345678."""
    nif = ''
    m = re.search(r'VATES-([A-Z0-9]{9})\b', subject, re.I) or re.search(r'\(R:\s*([A-Z0-9]{9})\)', subject, re.I)
    if m:
        nif = normalizar(m.group(1))
    nombre = _campo(subject, 'O') or re.sub(r'\s*\(R:[^)]*\)', '', _campo(subject, 'CN'))
    titular = re.sub(r'\s*\(R:[^)]*\)', '', _campo(subject, 'CN'))
    return nif, nombre.strip(), titular.strip()


def listar():
    """Certificados con clave privada. Devuelve (lista, error). Cada elemento: nif, nombre, titular, hasta (date), dias,
    huella, emisor y valido (si Windows lo da por bueno)."""
    try:
        r = subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', _PS],
                           capture_output=True, timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        return [], 'No he podido consultar los certificados de Windows: %s' % e
    if r.returncode != 0:
        return [], 'No he podido consultar los certificados de Windows: %s' % r.stderr.decode('utf-8', 'replace')[:300]
    salida = r.stdout.decode('utf-8-sig', 'replace').strip() or '[]'
    datos = json.loads(salida)
    if isinstance(datos, dict):
        datos = [datos]
    hoy = date.today()
    res = []
    for d in datos:
        nif, nombre, titular = interpretar(d['subject'])
        hasta = datetime.strptime(d['hasta'], '%Y-%m-%d').date()
        desde = datetime.strptime(d['desde'], '%Y-%m-%d').date()
        res.append({'nif': nif, 'nombre': nombre, 'titular': titular, 'hasta': hasta, 'desde': desde,
                    'dias': (hasta - hoy).days, 'vigente': desde <= hoy <= hasta, 'huella': d['huella'],
                    'subject': d['subject'], 'emisor': d.get('emisor') or '', 'valido': bool(d.get('valido', True))})
    return res, None


def _preferencia(c):
    """Entre varios certificados de una sociedad, como la descarga: primero los que Windows da por buenos y, entre
    ellos, el que más tarde caduca (uno de prueba que dure más no gana al de verdad)."""
    return c.get('valido', True), c['hasta']


def de_sociedades(certs):
    """Un certificado por NIF de sociedad (el vigente que se usaría para descargar)."""
    mejor = {}
    for c in certs:
        if not c['nif'] or not c['vigente']:
            continue
        if c['nif'] not in mejor or _preferencia(c) > _preferencia(mejor[c['nif']]):
            mejor[c['nif']] = c
    return sorted(mejor.values(), key=lambda c: c['nombre'])


def buscar(certs, nif, patrones=None):
    """Certificado vigente para ese NIF, con los mismos criterios que la descarga (patrones de la configuración)."""
    nif = normalizar(nif)
    pats = [p.replace('{nif}', re.escape(nif)) for p in (patrones or ['VATES-{nif}', r'\(R:\s*{nif}\)'])]
    vale = [c for c in certs if c['vigente'] and (c['nif'] == nif or any(re.search(p, c['subject']) for p in pats))]
    return max(vale, key=_preferencia) if vale else None


def estado_texto(c):
    if c is None:
        return '[red]✗ sin certificado[/]'
    if c['dias'] < 0:
        return '[red]✗ caducado[/]'
    if not c.get('valido', True):
        return '[yellow]⚠ Windows no lo da por bueno[/]'
    if c['dias'] <= 30:
        return f'[yellow]⚠ caduca en {c["dias"]} días[/]'
    return '[green]✓[/]'
