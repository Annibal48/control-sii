"""Comprueba en GitHub si hay una versión nueva y, si el usuario quiere, la instala."""
import json
import os
import re
import subprocess
import urllib.request

from controlsii import __version__
from controlsii import ui
from controlsii.sistema import POWERSHELL

REPO = 'alvarovillasclaras/control-sii'  # para los enlaces (ayuda, informe)
# Las versiones se buscan por el número fijo del repositorio en GitHub, no por su nombre: si la cuenta cambia de nombre
# y otra persona registra el nombre antiguo, el programa sigue yendo a este repositorio y nunca instala nada suyo.
REPO_ID = 1499190054
API = 'https://api.github.com/repositories/%d/releases/latest' % REPO_ID
INSTALADOR = 'https://github.com/%s/releases/latest/download/instalar.ps1' % REPO
_VERSION = r'\d+\.\d+\.\d+'
# Cada versión publica el instalador dos veces, con los mismos bytes: instalar.ps1, el del enlace del README, y
# actualizar.ps1, el que baja la actualización desde el programa. Así GitHub cuenta aparte las instalaciones nuevas y
# las actualizaciones, sin que el programa envíe nada. Las versiones anteriores a la 0.2.25 solo traen instalar.ps1.
FICHEROS = ('actualizar.ps1', 'instalar.ps1')  # por orden de preferencia
_URL_INSTALADOR = (r'https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+/releases/download/v(%s)/(?:actualizar|instalar)\.ps1'
                   % _VERSION)


def _tupla(v):
    return tuple(int(x) for x in re.findall(r'\d+', v or '')[:3])


def _instalador(d, version):
    """Dirección del instalador de esa versión tal como la da GitHub (con el nombre actual de la cuenta), o None: su
    actualizar.ps1 o, si no lo trae, su instalar.ps1."""
    urls = {}
    for a in d.get('assets') or []:
        url, nombre = str(a.get('browser_download_url') or ''), a.get('name')
        m = re.fullmatch(_URL_INSTALADOR, url)
        if nombre in FICHEROS and m and m.group(1) == version and url.endswith('/' + nombre):
            urls[nombre] = url
    return next((urls[f] for f in FICHEROS if f in urls), None)


def ultima(timeout=2.0):
    """(versión, notas, instalador) de la última release publicada, o None si no se puede saber (sin internet, etc.).
    instalador es la dirección de su actualizar.ps1 (o de su instalar.ps1), o None si la release no trae ninguno."""
    if os.environ.get('CONTROLSII_SIN_ACTUALIZAR'):
        return None
    try:
        req = urllib.request.Request(API, headers={'Accept': 'application/vnd.github+json',
                                                   'User-Agent': 'control-sii/%s' % __version__})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
        version = str(d.get('tag_name') or '').lstrip('v')
        if not re.fullmatch(_VERSION, version):
            return None
        return version, str(d.get('body') or ''), _instalador(d, version)
    except Exception:  # noqa: BLE001 - sin conexión, límite de la API…: no molestar
        return None


def hay_nueva(timeout=2.0):
    u = ultima(timeout)
    if u and _tupla(u[0]) > _tupla(__version__):
        return u
    return None


def _orden(version, instalador, consola):
    fija, url = '', INSTALADOR
    if version and re.fullmatch(_VERSION, str(version)):
        fija = "$env:CONTROLSII_VERSION='%s'; " % version
        m = re.fullmatch(_URL_INSTALADOR, str(instalador or ''))
        if m and m.group(1) == version:
            url = instalador
    if consola:
        # como hasta la 0.2.18: el instalador en una consola, que se cierra sola si todo va bien y si no se queda
        # abierta con el mensaje de lo que ha fallado
        return ("$env:CONTROLSII_SIN_ASISTENTE='1'; $env:CONTROLSII_SIN_VENTANA='1'; %sirm %s | iex; "
                "if ($env:CONTROLSII_ABIERTO) { Start-Sleep -Seconds 3 } else { Write-Host ''; "
                "Write-Host 'No se ha podido terminar: lee el mensaje de arriba. Puedes abrir Control SII desde el "
                "escritorio.'; pause }") % (fija, url)
    # el instalador abre su ventana de progreso, espera a que este programa (su número de proceso) se cierre y sale
    # con 0 en cuanto esa ventana se ve; sin ella, sale con otro número sin haber tocado nada
    return ("$env:CONTROLSII_SIN_ASISTENTE='1'; $env:CONTROLSII_DESDE_PROGRAMA='%d'; %sirm %s | iex; exit 1"
            % (os.getpid(), fija, url))


def _permitir_primer_plano():
    """La ventana de la actualización la abre otro proceso: Windows solo la pone delante si este lo permite."""
    try:
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
    except (AttributeError, OSError):
        pass


def instalar(version=None, instalador=None, consola=False):
    """Lanza la actualización a la versión que se ha enseñado al usuario (con su instalador si viene de ultima()).

    El programa en uso no puede sustituirse a sí mismo: el instalador enseña el progreso en su propia ventana, espera a
    que este se cierre y lo vuelve a abrir al terminar. Devuelve el proceso; esperar() dice si esa ventana se ha
    abierto. Con consola, el instalador va en una consola, como hasta la 0.2.18 (de reserva)."""
    _permitir_primer_plano()
    args = [POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', _orden(version, instalador, consola)]
    if consola:
        return subprocess.Popen(args, creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))
    return subprocess.Popen(args, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def esperar(proceso, limite=90):
    """True si se ha abierto la ventana de la actualización (entonces hay que cerrar el programa)."""
    try:
        return proceso.wait(timeout=limite) == 0
    except subprocess.TimeoutExpired:
        proceso.kill()
        return False


def actualizar_ahora(version, instalador):
    """Desde la consola: abre la ventana de la actualización y, si no se abre, el instalador en otra consola."""
    ui.texto('Abriendo la actualización…')
    if not esperar(instalar(version, instalador)):
        ui.aviso('No se ha podido abrir la ventana de la actualización: se hace en otra consola.')
        instalar(version, instalador, consola=True)


def ofrecer():
    """Al abrir el menú. Devuelve True si se ha lanzado la actualización (hay que salir)."""
    u = hay_nueva()
    if not u:
        return False
    version, notas, instalador = u
    ui.texto()
    ui.aviso('Hay una versión nueva de Control SII: [bold]%s[/] (tienes la %s).' % (version, __version__))
    lineas = [l.strip() for l in notas.splitlines() if l.strip().startswith(('-', '*'))][:6]
    for l in lineas:
        ui.info('  ' + ui.escape(l.lstrip('-* ').replace('**', '')))
    if ui.si_no('¿Actualizar ahora? (se cierra, se instala la nueva y se vuelve a abrir sola)', True):
        actualizar_ahora(version, instalador)
        return True
    return False
