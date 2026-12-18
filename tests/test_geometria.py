"""Dónde y de qué tamaño se abre la ventana, y cómo recuerda la última vez."""
import json
import os
import sys
import types

from controlsii import config as C
from controlsii.ventana import geometria as G


def _sitio(width, height, x, y, maximized=False):
    return {'width': width, 'height': height, 'x': x, 'y': y, 'maximized': maximized}


def test_la_primera_vez_a_la_medida_de_la_pantalla():
    # el área útil (sin la barra de tareas), en píxeles lógicos: lo que queda tras el zoom de Windows
    assert G.inicial([(0, 0, 3440, 1392)]) == _sitio(1440, 900, 1000, 246)   # panorámica al 100 %
    assert G.inicial([(0, 0, 1920, 1032)]) == _sitio(1440, 900, 240, 66)     # 1920 × 1080 al 100 %
    assert G.inicial([(0, 0, 1536, 816)]) == _sitio(1382, 734, 77, 41)       # 1920 × 1080 al 125 %: el 90 %
    # 1920 × 1080 al 150 % y 1366 × 768: maximizada (y, al dejar de estarlo, lo que quepa sin bajar del mínimo)
    assert G.inicial([(0, 0, 1280, 672)]) == _sitio(1152, 640, 64, 16, True)
    assert G.inicial([(0, 0, 1366, 720)]) == _sitio(1229, 648, 68, 36, True)


def test_la_pantalla_principal_y_sin_pantallas():
    assert G.inicial([(0, 0, 1920, 1032), (1920, 0, 2560, 1392)])['x'] == 240  # centrada en la principal
    assert G.inicial([]) == G.SIN_PANTALLAS and G.inicial([])['maximized']      # sin saber cómo es: maximizada


def test_recuerda_como_se_dejo():
    areas = [(0, 0, 3440, 1392)]
    g = {'ancho': 1700, 'alto': 1100, 'x': 120, 'y': 40, 'maximizada': False}
    assert G.inicial(areas, g) == _sitio(1700, 1100, 120, 40)
    assert G.inicial(areas, dict(g, maximizada=True)) == _sitio(1700, 1100, 120, 40, True)
    # en un monitor a la izquierda de la principal (x negativa), si sigue conectado
    dos = [(0, 0, 1920, 1032), (-2560, 0, 2560, 1392)]
    assert G.inicial(dos, dict(g, x=-2000))['x'] == -2000


def test_lo_guardado_se_encaja_en_la_pantalla_de_ahora():
    # se guardó en un monitor que ya no está (el portátil fuera de la oficina): como la primera vez
    assert G.inicial([(0, 0, 1536, 816)], {'ancho': 1700, 'alto': 1100, 'x': 3500, 'y': 40}) == _sitio(1382, 734, 77, 41)
    # más grande que la pantalla de ahora: se encoge y se mete dentro
    assert G.inicial([(0, 0, 1536, 816)], {'ancho': 1700, 'alto': 1100, 'x': 200, 'y': 40}) == _sitio(1536, 816, 0, 0)
    # nunca por debajo del mínimo del diseño
    assert G.inicial([(0, 0, 1920, 1032)], {'ancho': 300, 'alto': 200, 'x': 10, 'y': 10})['width'] == G.MINIMO[0]
    for malo in ({}, {'ancho': 'x', 'alto': 1, 'x': 1, 'y': 1}, {'ancho': None}):  # lo guardado no vale: por defecto
        assert G.inicial([(0, 0, 1920, 1032)], malo) == _sitio(1440, 900, 240, 66)


def test_guardar_y_cargar(tmp_path):
    assert G.cargar() is None
    G.guardar({'ancho': 1500, 'alto': 950, 'x': 10, 'y': 20, 'maximizada': True})
    assert G.cargar() == {'ancho': 1500, 'alto': 950, 'x': 10, 'y': 20, 'maximizada': True}
    assert os.path.dirname(G.ruta()) == C.DIR_APP
    with open(G.ruta(), 'w', encoding='utf-8') as f:
        f.write('{roto')
    assert G.cargar() is None


class _Rect:
    def __init__(self, x, y, w, h):
        self.X, self.Y, self.Width, self.Height = x, y, w, h


def test_al_cerrar_apunta_el_tamano_sin_maximizar(monkeypatch):
    # el zoom al 150 %: Windows da los píxeles físicos y se apuntan los lógicos
    nativa = types.SimpleNamespace(_scale=1.5, RestoreBounds=_Rect(150, 90, 2160, 1350), WindowState='Maximized')
    G.al_cerrar(types.SimpleNamespace(native=nativa))()
    assert G.cargar() == {'ancho': 1440, 'alto': 900, 'x': 100, 'y': 60, 'maximizada': True}
    # minimizada desde maximizada: se abre maximizada la próxima vez
    monkeypatch.setattr(G, '_vuelve_maximizada', lambda n: True)
    nativa.WindowState = 'Minimized'
    assert G.leer(types.SimpleNamespace(native=nativa))['maximizada'] is True
    nativa.WindowState = 'Normal'
    assert G.leer(types.SimpleNamespace(native=nativa))['maximizada'] is False


def test_al_cerrar_nunca_estorba():
    G.al_cerrar(types.SimpleNamespace(native=None))()       # sin ventana nativa: nada
    G.al_cerrar(types.SimpleNamespace(native=object()))()   # algo raro: tampoco falla
    assert G.al_cerrar(types.SimpleNamespace())() is None   # y no impide cerrar
    assert G.cargar() is None


def test_la_ventana_se_abre_con_ese_tamano_y_lo_guarda_al_cerrar(tmp_path, monkeypatch):
    import controlsii.ventana as V
    creadas = []

    class Evento:
        def __init__(self):
            self.manejadores = []

        def __iadd__(self, f):
            self.manejadores.append(f)
            return self

    class Ventana:
        def __init__(self, titulo, **k):
            self.k, self.events, self.native = k, types.SimpleNamespace(closing=Evento()), None
            creadas.append(self)
    pantalla = types.SimpleNamespace(x=0, y=0, frame=_Rect(0, 0, 1536, 816))
    falso = types.SimpleNamespace(create_window=lambda titulo, **k: Ventana(titulo, **k), start=lambda **k: None,
                                  screens=[types.SimpleNamespace(x=1536, y=0, frame=_Rect(1536, 0, 1920, 1032)), pantalla])
    monkeypatch.setitem(sys.modules, 'webview', falso)
    assert V.ejecutar() == 0
    v = creadas[0]
    assert {k: v.k[k] for k in ('width', 'height', 'x', 'y', 'maximized')} == _sitio(1382, 734, 77, 41)
    assert v.k['min_size'] == G.MINIMO and len(v.events.closing.manejadores) == 2
    v.native = types.SimpleNamespace(_scale=1.0, RestoreBounds=_Rect(30, 20, 1300, 700), WindowState='Normal')
    for f in v.events.closing.manejadores:  # como pywebview al cerrar
        f()
    assert json.load(open(G.ruta(), encoding='utf-8'))['ancho'] == 1300
    creadas.clear()
    assert V.ejecutar() == 0  # la próxima vez, como se dejó
    assert {k: creadas[0].k[k] for k in ('width', 'height', 'x', 'y')} == {'width': 1300, 'height': 700, 'x': 30, 'y': 20}
