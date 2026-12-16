"""Certificados electrónicos instalados en Windows (almacén personal del usuario)."""
import json
import re
import subprocess
from datetime import date, datetime

from controlsii.nif import normalizar
from controlsii.sistema import POWERSHELL

_PS = r'''
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$l = @(Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.HasPrivateKey } | ForEach-Object {
  [pscustomobject]@{ subject = $_.Subject; emisor = $_.Issuer; desde = $_.NotBefore.ToString('yyyy-MM-dd');
                     hasta = $_.NotAfter.ToString('yyyy-MM-dd'); huella = $_.Thumbprint } })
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
    """Certificados con clave privada. Devuelve (lista, error). Cada elemento: nif, nombre, titular, hasta (date), dias, huella."""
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
                    'subject': d['subject']})
    return res, None


def de_sociedades(certs):
    """Un certificado por NIF de sociedad (el vigente que más tarde caduca)."""
    mejor = {}
    for c in certs:
        if not c['nif'] or not c['vigente']:
            continue
        if c['nif'] not in mejor or c['hasta'] > mejor[c['nif']]['hasta']:
            mejor[c['nif']] = c
    return sorted(mejor.values(), key=lambda c: c['nombre'])


def buscar(certs, nif, patrones=None):
    """Certificado vigente para ese NIF, con los mismos criterios que la descarga (patrones de la configuración)."""
    nif = normalizar(nif)
    pats = [p.replace('{nif}', re.escape(nif)) for p in (patrones or ['VATES-{nif}', r'\(R:\s*{nif}\)'])]
    vale = [c for c in certs if c['vigente'] and (c['nif'] == nif or any(re.search(p, c['subject']) for p in pats))]
    return max(vale, key=lambda c: c['hasta']) if vale else None


def estado_texto(c):
    if c is None:
        return '[red]✗ sin certificado[/]'
    if c['dias'] < 0:
        return '[red]✗ caducado[/]'
    if c['dias'] <= 30:
        return f'[yellow]⚠ caduca en {c["dias"]} días[/]'
    return '[green]✓[/]'
