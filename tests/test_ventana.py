"""Ventana de escritorio: la parte de Python (API, puente de preguntas, datos del Inicio). Sin abrir ninguna ventana:
pywebview se sustituye por un objeto que recoge lo que se le manda. Datos inventados."""
import json
import os
import re
import time
from datetime import date

import pytest

from controlsii import config as C
from controlsii import descarga as D
from controlsii import ui
from controlsii.ventana import WEB
from controlsii.ventana import api as A
from sii_comun import escribir_csv


class VentanaFalsa:
    def __init__(self):
        self.js = []

    def evaluate_js(self, s):
        self.js.append(s)

    def mensajes(self, funcion):
        out = []
        for s in list(self.js):
            if s.startswith(funcion + '('):
                out.append(json.loads(s[len(funcion) + 1:-1]))
        return out


def _api():
    a = A.Api()
    a._ventana = VentanaFalsa()
    return a


def _esperar(cond, segundos=10):
    fin = time.time() + segundos
    while time.time() < fin:
        r = cond()
        if r:
            return r
        time.sleep(0.02)
    raise AssertionError('no ha llegado lo esperado')


def test_colores_legibles_sobre_blanco():
    for c in ('#9e9e9e', '#8fa9c4', '#ffff00', '#00ff00', '#ffffff'):
        r, g, b = (int(A.legible(c)[i:i + 2], 16) for i in (1, 3, 5))
        assert 1.05 / (A._luminancia(r, g, b) + 0.05) >= 4.5
    assert A.legible('#141a23') == '#141a23'  # lo que ya se lee no cambia


def test_el_html_va_escapado():
    h = A.pintado(lambda: ui.texto(ui.escape('<script>alert(1)</script> & <b>')))
    assert '<script>' not in h and '&lt;script&gt;' in h and '\x1b' not in h


def test_tira_de_meses():
    cfg = {'sociedades': [{'nif': n, 'nombre': 'EMPRESA %s' % n[-1], 'carpeta': n} for n in
                          ('B00000001', 'B00000002', 'B00000003', 'B00000004')]}
    ctl = {'B00000001': {'Rec_Cerrado_Hasta': '2026/11', 'Emi_Cerrado_Hasta': '2026/11'},
           'B00000002': {'Rec_Cerrado_Hasta': '2026/11', 'Emi_Cerrado_Hasta': '2026/09'},  # manda el más atrasado
           'B00000003': {'Rec_Cerrado_Hasta': '2026/11', 'Emi_Cerrado_Hasta': '2026/11'}}
    res = {'sociedades': [{'sociedad': 'EMPRESA 3', 'estado': 'NO ESTA EN EL SII'}]}
    uno, dos, tres, cuatro = A.tiras(cfg, ctl, res, hoy=date(2026, 12, 17))
    estados = lambda t: [c['estado'] for c in t['celdas']]  # noqa: E731
    assert estados(uno) == ['ok'] * 10 + ['ultimo', 'curso'] and (uno['texto'], uno['periodo']) == ('Al día hasta', '2026/11')
    assert estados(dos) == ['ok'] * 8 + ['ultimo', 'falta', 'falta', 'curso'] and dos['texto'] == 'Cerrado hasta'
    assert estados(tres) == ['fuera'] * 12 and tres['texto'] == 'No está en el SII'
    assert estados(cuatro) == ['falta'] * 11 + ['curso'] and cuatro['texto'] == 'Sin meses cerrados'
    assert [c['estado'] for c in A.tiras(cfg, ctl, res, hoy=date(2026, 3, 5))[0]['celdas']][3:] == ['futuro'] * 9


def test_datos_del_inicio(tmp_path):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '1. EMPRESA UNO'}]
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    cfg['rutas']['logs'] = str(tmp_path / 'logs')  # sin el resultado que dejan otros tests
    escribir_csv(os.path.join(cfg['rutas']['descargas_aeat'], C.CONSOLIDADO, 'SII_Sociedades.csv'), C.CAB_SOCIEDADES,
                 [['B00000001', 'EMPRESA UNO, S.L.', '1', '2026/11', '', '', '2026/11', '', '']])
    C.guardar(cfg)
    d = A.Api().inicio()
    json.dumps(d)  # todo lo que va a la ventana se puede mandar
    assert d['configurado'] and d['sociedades'] == 1 and d['tiras'][0]['nombre'] == 'EMPRESA UNO, S.L.'
    assert d['programa'] == 'solo cuando la lances tú' and d['ultima'] is None


def test_flujo_con_preguntas_de_ida_y_vuelta(monkeypatch):
    resultado = []

    def flujo():
        ui.titulo('Prueba de ventana', 'Subtítulo')
        ui.texto('Texto de contexto')
        resultado.append(ui.preguntar('Nombre', 'X'))
        resultado.append(ui.si_no('¿Seguro?', True))
        resultado.append(ui.elegir('Elige una', ['a', 'b', 'c'], 2))
        resultado.append(ui.elegir_varios('¿Cuáles?', ['Dato'], [['uno'], ['dos'], ['tres']], [0, 2]))
        ui.pausa()
        ui.ok('Hecho')
    monkeypatch.setattr(A, '_flujos', lambda: {'programar': flujo})
    a = _api()
    assert a.flujo('programar') == {'ok': True}
    assert a.flujo('programar')['ok'] is False  # solo uno a la vez
    respuestas = {'texto': 'Ana', 'si_no': False, 'elegir': 1, 'varios': [1, 2], 'pausa': None}
    vistas = 0
    while True:
        m = _esperar(lambda: [x for x in a._ventana.mensajes('cs.flujo') if x['tipo'] in ('pregunta', 'fin')][vistas:])[0]
        vistas += 1
        if m['tipo'] == 'fin':
            break
        if m['spec']['tipo'] == 'texto':
            assert 'Prueba de ventana' in m['html'] and 'Texto de contexto' in m['html']
        assert a.responder(respuestas[m['spec']['tipo']])
    assert m['estado'] == 'ok' and 'Hecho' in m['html']
    assert resultado == ['Ana', False, 1, [1, 2]]
    assert a._puente is None


def test_cancelar_un_flujo(monkeypatch):
    llego = []

    def flujo():
        ui.preguntar('Algo', '')
        llego.append('no debería')
    monkeypatch.setattr(A, '_flujos', lambda: {'comparar': flujo})
    a = _api()
    a.flujo('comparar')
    _esperar(lambda: a._puente and a._puente.esperando)
    assert a.cancelar()
    fin = _esperar(lambda: [x for x in a._ventana.mensajes('cs.flujo') if x['tipo'] == 'fin'])[0]
    assert fin['estado'] == 'cancelado' and llego == []


def test_un_fallo_en_un_flujo_no_cuelga_la_ventana(monkeypatch):
    from controlsii import problema
    monkeypatch.setattr(problema, 'registrar_error', lambda e=None: None)
    monkeypatch.setattr(A, '_flujos', lambda: {'extraer': lambda: 1 / 0})
    a = _api()
    a.flujo('extraer')
    fin = _esperar(lambda: [x for x in a._ventana.mensajes('cs.flujo') if x['tipo'] == 'fin'])[0]
    assert fin['estado'] == 'error' and 'Algo ha fallado' in fin['html'] and 'Enviar un problema' in fin['html']


def test_descarga_avisa_de_cada_paso_y_no_deja_cerrar(tmp_path, monkeypatch):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '1. EMPRESA UNO'}]
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    C.guardar(cfg)
    seguir = []

    def lanzar(args, env, al_evento):
        al_evento({'tipo': 'inicio', 'sociedades': 1})
        al_evento({'tipo': 'sociedad', 'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'i': 1, 'n': 1})
        _esperar(lambda: seguir)
        al_evento({'tipo': 'fin_sociedad', 'nif': 'B00000001', 'estado': 'OK', 'registros': 5})
        return 0, []
    monkeypatch.setattr(D, 'preparar', lambda c, *a, **k: ([], {}, 1, False))
    monkeypatch.setattr(D, 'lanzar', lanzar)
    monkeypatch.setattr(D, 'cerrar', lambda c, p, *a: {'sociedades': [{'sociedad': 'EMPRESA UNO, S.L.', 'estado': 'OK'}]})
    monkeypatch.setattr(D, 'resumen', lambda res, c: ui.ok('Resumen de prueba'))
    a = _api()
    assert a.descargar() == {'ok': True}
    _esperar(lambda: any(e['tipo'] == 'sociedad' for e in a._ventana.mensajes('cs.evento')))
    assert a.descargar()['ok'] is False and a.flujo('programar')['ok'] is False
    assert a._cerrando() is False and a._ventana.mensajes('cs.aviso')  # con la descarga en marcha no se cierra
    seguir.append(1)
    fin = _esperar(lambda: [e for e in a._ventana.mensajes('cs.evento') if e['tipo'] == 'fin_descarga'])[0]
    assert fin['ok'] and 'Resumen de prueba' in fin['html']
    assert [e['tipo'] for e in a._ventana.mensajes('cs.evento')] == ['inicio', 'sociedad', 'fin_sociedad', 'fin_descarga']
    assert a._cerrando() is True and a._cerrada


def test_la_pantalla_no_mete_html_propio():
    """El JavaScript pone el texto con textContent; el único innerHTML es el del HTML que genera Rich."""
    js = open(os.path.join(WEB, 'app.js'), encoding='utf-8').read()
    assert len(re.findall(r'\.innerHTML\s*=', js)) == 1 and 'function html(cadena)' in js
    assert 'eval(' not in js
    pagina = open(os.path.join(WEB, 'index.html'), encoding='utf-8').read()
    assert 'app.js' in pagina and 'app.css' in pagina and 'http' not in pagina.replace('http-equiv', '')
    for f in ('index.html', 'app.css', 'app.js'):
        assert os.path.isfile(os.path.join(WEB, f))
