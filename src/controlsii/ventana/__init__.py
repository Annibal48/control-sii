"""Ventana de escritorio de Control SII (pywebview, con el motor de Edge que trae Windows).

Es la misma lógica que la consola con otra pantalla: el HTML de web/ y la API de api.py. Se abre con el acceso
directo «Control SII» (el lanzador control-sii-ventana, sin consola) o con «control-sii ventana».
"""
import os
import sys
from pathlib import Path

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')
ICONO = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icono.ico')  # herramientas/hacer_icono.py
# Identificador de Control SII para Windows, el mismo que el instalador pone al acceso directo del menú Inicio
# (instalar.ps1, $IdAplicacion): la barra de tareas enseña el icono de Control SII y no el de Python, y agrupa la
# ventana con su acceso directo (al anclarla, se ancla el acceso directo).
ID_APLICACION = 'ControlSII.App'
MAX_REGISTRO = 1_000_000  # bytes del registro de la ventana antes de empezarlo de nuevo


def _sin_consola():
    """Abierta con el lanzador sin consola, Python no tiene dónde escribir (sys.stdout es None) y cualquier mensaje
    suelto haría fallar lo que lo escribe. Lo normal se tira; los errores van al registro ventana.log, que «Enviar un
    problema» puede adjuntar."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w', encoding='utf-8')
    if sys.stderr is None:
        try:
            from controlsii import problema
            d = problema.carpeta_logs()
            os.makedirs(d, exist_ok=True)
            ruta = os.path.join(d, 'ventana.log')
            modo = 'w' if os.path.isfile(ruta) and os.path.getsize(ruta) > MAX_REGISTRO else 'a'
            sys.stderr = open(ruta, modo, encoding='utf-8', buffering=1)
        except OSError:
            sys.stderr = open(os.devnull, 'w', encoding='utf-8')


def _identidad():
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APLICACION)
    except (AttributeError, OSError):  # fuera de Windows
        pass


def ejecutar():
    _sin_consola()
    try:
        import webview
    except ImportError:
        from controlsii import ui
        ui.error('Falta la librería de la ventana (pywebview). Actualiza Control SII: control-sii actualizar')
        return 2
    from controlsii.ventana import geometria as G
    from controlsii.ventana.api import TITULO, Api
    _identidad()
    api = Api()
    sitio = G.inicial(G.areas(), G.cargar())  # a la medida de la pantalla, o como se dejó la última vez
    ventana = webview.create_window(TITULO, url=Path(WEB, 'index.html').as_uri(), js_api=api, min_size=G.MINIMO,
                                    background_color='#F5F6F8', text_select=True, **sitio)
    api._ventana = ventana
    ventana.events.closing += api._cerrando
    ventana.events.closing += G.al_cerrar(ventana)
    webview.start(private_mode=True, icon=ICONO)
    return 0
