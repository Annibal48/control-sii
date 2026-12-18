"""Enviar un problema: un informe con los datos tapados, que la persona ve antes de mandarlo desde su propio correo.

Nada se envía solo. El informe se guarda en un fichero, se enseña entero y, si la persona quiere, se abre su correo
(Outlook con el informe adjunto o, si no hay Outlook, el correo predeterminado) para que lo revise y pulse Enviar.
Los NIF, los nombres y carpetas de las sociedades, los correos y el usuario de Windows van tapados.
"""
import glob
import json
import os
import platform
import re
import subprocess
import sys
import traceback
from datetime import datetime
from importlib import metadata
from urllib.parse import quote

from controlsii import __version__
from controlsii import config as C
from controlsii import ui
from controlsii.sistema import POWERSHELL

SOPORTE = 'alvice89@gmail.com'  # destinatario por defecto; «soporte» en la configuración manda
LINEAS_REGISTRO = 150
_CORREO = re.compile(r'[\w.+-]+@[\w-]+(\.[\w-]+)+')
_NIF = re.compile(r'\b(?:ES)?(?:[A-HJNP-SUVW]\d{7}[0-9A-J]|\d{8}[A-HJ-NP-TV-Z]|[XYZ]\d{7}[A-HJ-NP-TV-Z])\b')
_CERT = re.compile(r'\b(CN|SERIALNUMBER|GIVENNAME|SURNAME|G|SN|O|OU|E)=[^,;\n\]()|·"\']+', re.I)


def carpeta_app():
    return os.path.dirname(C.ruta_config())


def carpeta_logs(cfg=None):
    logs = ((cfg or {}).get('rutas') or {}).get('logs') or 'logs'
    return logs if os.path.isabs(logs) else os.path.join(carpeta_app(), logs)


def destino(cfg):
    return ((cfg or {}).get('soporte') or '').strip() or SOPORTE


def correo_valido(s):
    return bool(_CORREO.fullmatch((s or '').strip()))


# ------------------------------------------------------------------ errores inesperados
def registrar_error(exc=None):
    """Guarda el detalle del último error inesperado (para el informe). Nunca falla."""
    try:
        os.makedirs(carpeta_logs(), exist_ok=True)
        texto = ''.join(traceback.format_exception(exc)) if exc is not None else traceback.format_exc()
        with open(os.path.join(carpeta_logs(), 'ultimo_error.txt'), 'w', encoding='utf-8') as f:
            f.write('%s · Control SII %s\n%s' % (datetime.now().strftime('%d/%m/%Y %H:%M:%S'), __version__, texto))
    except Exception:  # noqa: BLE001 - registrar un error no puede provocar otro
        pass


# ------------------------------------------------------------------ tapar datos
def tapar(texto, cfg=None):
    """El texto sin datos que identifiquen a nadie: sociedades, NIF, correos, certificados y usuario de Windows."""
    socs = (cfg or {}).get('sociedades') or []
    reemplazos = []
    for i, s in enumerate(socs, 1):
        for valor, marca in ((s.get('nombre'), 'Sociedad %d' % i), (s.get('carpeta'), 'Carpeta %d' % i),
                             (s.get('nif'), 'NIF-sociedad-%d' % i)):
            if valor and len(str(valor).strip()) >= 3:
                reemplazos.append((str(valor).strip(), marca))
    for valor, marca in sorted(reemplazos, key=lambda x: -len(x[0])):  # los nombres largos antes que sus trozos
        texto = re.sub(re.escape(valor), marca, texto, flags=re.I)
    vistos = {}
    texto = _NIF.sub(lambda m: vistos.setdefault(m.group(0).upper().removeprefix('ES'), 'NIF-%d' % (len(vistos) + 1)),
                     texto)
    texto = _CORREO.sub('<correo>', texto)
    texto = _CERT.sub(lambda m: '%s=<oculto>' % m.group(1), texto)
    casa = os.path.expanduser('~')
    if casa and len(casa) > 3:
        texto = re.sub(re.escape(casa), '%USERPROFILE%', texto, flags=re.I)
    texto = re.sub(r'OneDrive - [^\\/\n"\']+', 'OneDrive - <empresa>', texto)
    usuario = os.environ.get('USERNAME') or ''
    if len(usuario) >= 3:
        texto = re.sub(r'\b%s\b' % re.escape(usuario), '<usuario>', texto, flags=re.I)
    return texto


# ------------------------------------------------------------------ informe
def _leer(ruta, ultimas=None):
    try:
        with open(ruta, encoding='utf-8-sig', errors='replace') as f:
            lineas = f.read().splitlines()
    except OSError:
        return None
    return lineas[-ultimas:] if ultimas else lineas


def _version(p):
    try:
        return metadata.version(p)
    except metadata.PackageNotFoundError:
        return '-'


def _json(ruta):
    try:
        with open(ruta, encoding='utf-8-sig') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def informe(cfg, descripcion):
    """El texto del informe, ya tapado."""
    from controlsii import programar as P
    logs = carpeta_logs(cfg)
    out = ['Informe de problema · Control SII %s' % __version__,
           'Fecha: %s' % datetime.now().strftime('%d/%m/%Y %H:%M'), '',
           'Qué ha pasado (lo ha escrito la persona):', (descripcion or '').strip() or '(sin descripción)', '',
           'Ordenador',
           '  Windows: %s %s (%s)' % (platform.system(), platform.release(), platform.version()),
           '  Python: %s' % platform.python_version(),
           '  Librerías: ' + ', '.join('%s %s' % (p, _version(p)) for p in ('textual', 'rich', 'openpyxl')),
           '  Pantalla completa: %s' % ('no (menú clásico)' if os.environ.get('CONTROLSII_CLASICO') else 'sí'), '']
    if cfg is None:
        out += ['Configuración: aún no está configurado', '']
    else:
        out += ['Configuración',
                '  Sociedades: %d · desde %s' % (len(cfg.get('sociedades') or []), cfg.get('desde', '')),
                '  Descarga automática: %s' % P.describir(cfg.get('programacion')),
                '  Aviso al terminar: %s' % cfg.get('aviso', ''),
                '  Carpeta de datos: %s' % (cfg.get('carpeta_datos') or '(sin configurar)'), '']
    res = _json(os.path.join(logs, 'ultimo_resultado.json'))
    if res:
        estados = {}
        for s in res.get('sociedades') or []:
            estados[s.get('estado', '?')] = estados.get(s.get('estado', '?'), 0) + 1
        out += ['Última descarga',
                '  Fecha: %s · duración: %s s' % (res.get('fecha', ''), res.get('duracion_segundos', '')),
                '  Estados: %s' % ', '.join('%s %d' % kv for kv in sorted(estados.items())) or '-']
        if res.get('error_general'):
            out.append('  Error general: %s' % res['error_general'])
        out.append('')
    cruce = _json(os.path.join(logs, 'ultimo_cruce.json'))
    if cruce:
        out += ['Última comparación con la contabilidad', '  Fecha: %s' % cruce.get('fecha', cruce.get('hoy', '')), '']
    err = _leer(os.path.join(logs, 'ultimo_error.txt'))
    if err:
        out += ['Último error inesperado del programa'] + ['  ' + l for l in err] + ['']
    registros = sorted(glob.glob(os.path.join(logs, 'sii_*.log')), key=os.path.getmtime)
    if registros:
        lineas = _leer(registros[-1], LINEAS_REGISTRO) or []
        out += ['Registro de la última descarga (%s, últimas %d líneas)' % (os.path.basename(registros[-1]), len(lineas))]
        out += ['  ' + l for l in lineas]
    return tapar('\n'.join(out), cfg) + '\n'


def guardar(texto):
    d = os.path.join(carpeta_app(), 'problemas')
    os.makedirs(d, exist_ok=True)
    ruta = os.path.join(d, 'Problema Control SII %s.txt' % datetime.now().strftime('%Y-%m-%d %H%M%S'))
    with open(ruta, 'w', encoding='utf-8-sig') as f:
        f.write(texto)
    return ruta


# ------------------------------------------------------------------ correo
_OUTLOOK = r'''
$ErrorActionPreference = 'Stop'
$o = New-Object -ComObject Outlook.Application
$m = $o.CreateItem(0)
$m.To = $env:CONTROLSII_PARA
$m.Subject = $env:CONTROLSII_ASUNTO
$m.Body = $env:CONTROLSII_CUERPO
[void]$m.Attachments.Add($env:CONTROLSII_ADJUNTO)
$m.Display()
'''


def abrir_correo(para, asunto, cuerpo, adjunto):
    """Abre el correo de la persona con el mensaje preparado; no envía nada. Devuelve 'outlook', 'correo' o None."""
    if os.environ.get('CONTROLSII_SIN_VENTANAS'):
        return None
    env = dict(os.environ, CONTROLSII_PARA=para, CONTROLSII_ASUNTO=asunto, CONTROLSII_CUERPO=cuerpo,
               CONTROLSII_ADJUNTO=adjunto)
    try:
        r = subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command',
                            _OUTLOOK], env=env, capture_output=True, timeout=90,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if r.returncode == 0:
            return 'outlook'
    except (OSError, subprocess.SubprocessError):
        pass
    try:  # sin Outlook: el correo predeterminado (no admite adjuntos) y la carpeta con el informe marcado
        os.startfile('mailto:%s?subject=%s&body=%s' % (quote(para), quote(asunto), quote(cuerpo)))
        subprocess.Popen(['explorer', '/select,', adjunto])
        return 'correo'
    except OSError:
        return None


def enviar(cfg):
    """El flujo de la opción del menú."""
    ui.titulo('Enviar un problema', 'Prepara un correo con un informe del fallo, para que lo envíes tú')
    ui.texto()
    ui.info('Escribe qué ha pasado. Control SII le añade los datos técnicos (la versión, el Windows y el registro de '
            'la última descarga) y te enseña el informe entero antes de abrir tu correo. Los NIF, los nombres de las '
            'sociedades, las direcciones de correo y tu usuario de Windows salen tapados. Nada sale de tu ordenador '
            'hasta que pulses «Enviar» en tu correo.')
    ui.texto()
    desc = ui.preguntar('¿Qué ha pasado? Cuenta qué estabas haciendo y qué ha salido en pantalla', '', largo=True)
    texto = informe(cfg, desc)
    ruta = guardar(texto)
    ui.titulo('Esto es lo que se enviará')
    ui.texto()
    for l in texto.splitlines():
        ui.texto(ui.escape(l))
    ui.texto()
    ui.campos([('Guardado en', ui.escape(ruta))])
    ui.texto()
    if not ui.si_no('¿Lo abro en tu correo para enviarlo?', True):
        ui.info('No se ha enviado nada. El informe queda guardado por si lo quieres mandar tú.')
        return 0
    while True:
        para = ui.preguntar('¿A qué correo?', destino(cfg))
        if correo_valido(para):
            break
        ui.error('Eso no parece una dirección de correo.')
    if cfg is not None and para != destino(cfg):
        cfg['soporte'] = para
        C.guardar(cfg)
        ui.info('Lo recordaré para la próxima vez.')
    asunto = 'Problema con Control SII %s' % __version__
    cuerpo = ('Hola:\n\nTe escribo por un problema con Control SII %s.\n\n%s\n\nVa adjunto el informe (%s). Los NIF, los '
              'nombres de las sociedades, los correos y el usuario de Windows van tapados.\n'
              % (__version__, (desc or '').strip() or '(sin descripción)', os.path.basename(ruta)))
    como = abrir_correo(para, asunto, cuerpo, ruta)
    if como == 'outlook':
        ui.ok('Abierto en Outlook con el informe adjunto: revísalo y pulsa Enviar.')
    elif como == 'correo':
        ui.ok('Abierto tu correo con el mensaje preparado.')
        ui.info('Adjunta el informe: te he abierto la carpeta con el fichero marcado.')
    else:
        ui.aviso('No he podido abrir tu correo. Envía tú el fichero a %s.' % ui.escape(para))
    return 0
