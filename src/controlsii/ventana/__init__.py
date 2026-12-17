"""Ventana de escritorio de Control SII (pywebview, con el motor de Edge que trae Windows).

Es la misma lógica que la consola con otra pantalla: el HTML de web/ y la API de api.py. Se abre con
«control-sii ventana»; la pantalla de consola sigue siendo la de siempre mientras la ventana se completa.
"""
import os
from pathlib import Path

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')


def ejecutar():
    try:
        import webview
    except ImportError:
        from controlsii import ui
        ui.error('Falta la librería de la ventana (pywebview). Actualiza Control SII: control-sii actualizar')
        return 2
    from controlsii.ventana.api import Api
    api = Api()
    ventana = webview.create_window('Control SII', url=Path(WEB, 'index.html').as_uri(), js_api=api, width=1280,
                                    height=820, min_size=(980, 640), background_color='#F5F6F8', text_select=True)
    api._ventana = ventana
    ventana.events.closing += api._cerrando
    webview.start(private_mode=True)
    return 0
