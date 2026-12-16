"""Comprueba en GitHub si hay una versión nueva y, si el usuario quiere, la instala."""
import json
import os
import re
import subprocess
import urllib.request

from controlsii import __version__
from controlsii import ui
from controlsii.sistema import POWERSHELL

REPO = 'alvarovillasclaras/control-sii'
API = 'https://api.github.com/repos/%s/releases/latest' % REPO
INSTALADOR = 'https://github.com/%s/releases/latest/download/instalar.ps1' % REPO
INSTALADOR_DE = 'https://github.com/' + REPO + '/releases/download/v%s/instalar.ps1'


def _tupla(v):
    return tuple(int(x) for x in re.findall(r'\d+', v or '')[:3])


def ultima(timeout=2.0):
    """(versión, notas) de la última release publicada, o None si no se puede saber (sin internet, etc.)."""
    if os.environ.get('CONTROLSII_SIN_ACTUALIZAR'):
        return None
    try:
        req = urllib.request.Request(API, headers={'Accept': 'application/vnd.github+json',
                                                   'User-Agent': 'control-sii/%s' % __version__})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
        version = str(d.get('tag_name') or '').lstrip('v')
        if not re.fullmatch(r'\d+\.\d+\.\d+', version):
            return None
        return version, str(d.get('body') or '')
    except Exception:  # noqa: BLE001 - sin conexión, límite de la API…: no molestar
        return None


def hay_nueva(timeout=2.0):
    u = ultima(timeout)
    if u and _tupla(u[0]) > _tupla(__version__):
        return u
    return None


def instalar(version=None):
    """Lanza el instalador en una ventana nueva (el programa en uso no puede sustituirse a sí mismo). Con version,
    el instalador de esa versión instala esa misma versión (la que se ha enseñado al usuario)."""
    fija, url = '', INSTALADOR
    if version and re.fullmatch(r'\d+\.\d+\.\d+', str(version)):
        fija, url = "$env:CONTROLSII_VERSION='%s'; " % version, INSTALADOR_DE % version
    cmd = ("$env:CONTROLSII_SIN_ASISTENTE='1'; %sirm %s | iex; "
           "Write-Host ''; Write-Host 'Listo. Ya puedes abrir Control SII de nuevo.'; pause") % (fija, url)
    subprocess.Popen([POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', cmd],
                     creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))


def ofrecer():
    """Al abrir el menú. Devuelve True si se ha lanzado la actualización (hay que salir)."""
    u = hay_nueva()
    if not u:
        return False
    version, notas = u
    ui.texto()
    ui.aviso('Hay una versión nueva de Control SII: [bold]%s[/] (tienes la %s).' % (version, __version__))
    lineas = [l.strip() for l in notas.splitlines() if l.strip().startswith(('-', '*'))][:6]
    for l in lineas:
        ui.info('  ' + ui.escape(l.lstrip('-* ').replace('**', '')))
    if ui.si_no('¿Actualizar ahora? (se cierra el programa y se abre el instalador)', True):
        instalar(version)
        return True
    return False
