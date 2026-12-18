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
        self.titulos = []

    def evaluate_js(self, s):
        self.js.append(s)

    def set_title(self, titulo):
        self.titulos.append(titulo)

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
        if m['spec']['tipo'] == 'texto':  # el título no se repite: la ventana ya lo pone en su cabecera
            assert 'Prueba de ventana' not in m['html'] and 'Texto de contexto' in m['html']
        assert a.responder(respuestas[m['spec']['tipo']])
    assert m['estado'] == 'ok' and 'Hecho' in m['html']
    assert resultado == ['Ana', False, 1, [1, 2]]
    assert a._puente is None


def test_pregunta_de_texto_largo(monkeypatch):
    """«Enviar un problema» pide la descripción en un cuadro grande: la ventana lo sabe por 'largo', y la respuesta
    conserva los saltos de línea."""
    resultado = []
    monkeypatch.setattr(A, '_flujos', lambda: {'problema': lambda: resultado.append(ui.preguntar('¿Qué ha pasado?', '', largo=True))})
    a = _api()
    assert a.flujo('problema') == {'ok': True}
    m = _esperar(lambda: [x for x in a._ventana.mensajes('cs.flujo') if x['tipo'] == 'pregunta'])[0]
    assert m['spec']['tipo'] == 'texto' and m['spec']['largo'] is True
    assert a.responder('  Primera línea\nSegunda línea  ')
    _esperar(lambda: resultado)
    assert resultado == ['Primera línea\nSegunda línea']


def test_el_titulo_del_flujo_no_se_repite(monkeypatch):
    """La ventana ya enseña el título del flujo en su cabecera: el primero no se repite en la página, los siguientes sí
    (como «Esto es lo que se enviará») y un paso («Paso 1 de 3») nunca se quita."""
    def flujo():
        ui.titulo('Enviar un problema', 'Subtítulo')
        ui.texto('Contexto')
        ui.preguntar('Uno', '')
        ui.titulo('Esto es lo que se enviará')
        ui.texto('Informe')
        ui.preguntar('Dos', '')

    def con_paso():
        ui.paso(1, 3, 'La carpeta')
        ui.preguntar('Tres', '')
    preguntas = lambda a: [x for x in a._ventana.mensajes('cs.flujo') if x['tipo'] == 'pregunta']  # noqa: E731
    monkeypatch.setattr(A, '_flujos', lambda: {'problema': flujo, 'programar': con_paso})
    a = _api()
    a.flujo('problema')
    m = _esperar(lambda: preguntas(a))[0]
    assert 'Enviar un problema' not in m['html'] and 'Subtítulo' not in m['html'] and 'Contexto' in m['html']
    a.responder('x')
    m = _esperar(lambda: preguntas(a)[1:])[0]
    assert 'Esto es lo que se enviará' in m['html'] and 'Informe' in m['html']
    a.responder('y')
    b = _api()
    b.flujo('programar')
    assert 'Paso 1 de 3' in _esperar(lambda: preguntas(b))[0]['html']
    b.responder('z')


def test_irse_de_una_pregunta_la_cancela_y_deja_abrir_otra(monkeypatch):
    """Al irse a otra pantalla con una pregunta sin contestar, la ventana cancela el flujo y espera a que se cierre
    (cancelar(True)): justo después se puede abrir otro, sin «Ya hay algo abierto»."""
    monkeypatch.setattr(A, '_flujos', lambda: {'problema': lambda: ui.preguntar('Uno', ''),
                                               'programar': lambda: ui.preguntar('Dos', '')})
    a = _api()
    assert a.flujo('problema') == {'ok': True}
    _esperar(lambda: a._puente and a._puente.esperando)
    assert a.cancelar(True) and a._puente is None
    assert a.flujo('programar') == {'ok': True}
    _esperar(lambda: a._puente and a._puente.esperando)
    assert a.cancelar(True) and a._puente is None


def test_la_ayuda_de_la_ventana():
    """La ayuda llega por grupos y temas en bloques que la ventana sabe pintar; cada botón lleva a una pantalla que existe."""
    d = A.Api().ayuda()
    json.dumps(d)
    temas = [t for g in d['grupos'] for t in g['temas']]
    assert len(temas) >= 15 and len({t['clave'] for t in temas}) == len(temas) and temas[0]['titulo'] == 'Qué hace Control SII'
    js = open(os.path.join(WEB, 'app.js'), encoding='utf-8').read()
    for t in temas:
        assert t['titulo'] and t['resumen'] and t['bloques'], t['clave']
        if t['ir']:
            assert t['ir'][0] == 'carpeta' or re.search(r'\n  %s: \[' % t['ir'][0], js), t['ir']  # está en TITULOS
        for tipo, c in t['bloques']:
            assert tipo in {'p', 'h', 'nota', 'lista', 'pasos', 'tabla'}, tipo
            textos = [c] if isinstance(c, str) else c if isinstance(c, list) else [x for f in c['filas'] for x in f]
            for s in textos:
                assert s.count('**') % 2 == 0 and s.count('`') % 2 == 0 and s.count('[[') == s.count(']]'), s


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
    _esperar(lambda: a._ventana.titulos[-1:] == ['Descargando 1 de 1 · Control SII'])  # también en la barra de tareas
    assert a.inicio()['descargando'] == {'ventana': True}  # el Inicio sabe que descarga esta ventana
    seguir.append(1)
    fin = _esperar(lambda: [e for e in a._ventana.mensajes('cs.evento') if e['tipo'] == 'fin_descarga'])[0]
    assert fin['ok'] and 'Resumen de prueba' in fin['html']
    eventos = a._ventana.mensajes('cs.evento')
    assert [e['tipo'] for e in eventos] == ['inicio', 'sociedad', 'fin_sociedad', 'fin_descarga']
    assert eventos[1]['ahora'] == 'Empezando' and eventos[2]['avance'] == 1.0  # contados por api.Avance
    assert a._ventana.titulos == ['Preparando la descarga · Control SII', 'Descargando 1 de 1 · Control SII', 'Control SII']
    assert a._cerrando() is True and a._cerrada


def test_la_descarga_contada_para_la_ventana():
    """Lo que la ventana enseña de cada evento del motor: qué hace ahora la sociedad, cuánto va del total (sin volver
    nunca atrás) y el título de la ventana."""
    av = A.Avance(12)
    vistos = []

    def ev(**e):
        r = av.evento(e)
        if r['avance'] is not None:
            vistos.append(r['avance'])
        return r
    e = ev(tipo='inicio', sociedades=2)
    assert e['avance'] is None and e['titulo'] == 'Preparando la descarga · Control SII'
    e = ev(tipo='espera', minutos=10, hasta='09:40')  # sin certificados en Windows: texto llano, sin marcas de Rich
    assert e['texto'] == ('No hay ningún certificado en Windows (¿gestor de certificados cerrado?). '
                          'Vuelvo a mirar cada 10 min, hasta las 09:40.')
    assert e['avance'] is None and e['titulo'] == 'Esperando los certificados · Control SII'
    e = ev(tipo='sociedad', i=1, n=2, nif='B00000001', nombre='EMPRESA UNO, S.L.', periodos=4)
    assert (e['ahora'], e['avance'], e['titulo']) == ('Empezando', 0.0, 'Descargando 1 de 2 · Control SII')
    assert ev(tipo='fase', fase='censo')['ahora'] == 'Comprobando que está en el SII'
    e = ev(tipo='paso', fase='proveedores', hecho=0, total=12, periodo='2026/01')
    assert e['ahora'] == 'Facturas de proveedores · 2026/01 · 1 de 12'  # el motor avisa antes de pedir cada mes
    for j in range(1, 12):
        ev(tipo='paso', fase='proveedores', hecho=j, total=12, periodo='2026/%02d' % (j + 1))
    e = ev(tipo='paso', fase='libros', hecho=1, total=4, periodo='2026/11', libro='R')
    assert e['ahora'] == 'Recibidas · 2026/11 · 2 de 4'
    assert e['avance'] == round(14 / 23 / 2, 4)  # censo, 12 meses y un libro, de 1 + 12 + 4 + 6 (guardar); y son dos
    assert ev(tipo='paso', fase='libros', hecho=2, total=4, periodo='2026/10', libro='E')['ahora'] == 'Emitidas · 2026/10 · 3 de 4'
    assert ev(tipo='fase', fase='guardando')['ahora'] == 'Guardando los ficheros'
    assert ev(tipo='fin_sociedad', nif='B00000001', estado='OK', registros=5)['avance'] == 0.5
    # la segunda no está en el censo pero tiene meses descargados: el motor se salta los proveedores
    ev(tipo='sociedad', i=2, n=2, nif='B00000002', nombre='EMPRESA DOS, S.L.', periodos=2)
    ev(tipo='fase', fase='censo')
    e = ev(tipo='paso', fase='libros', hecho=0, total=2, periodo='2026/11', libro='E')
    assert e['avance'] == round((1 + 1 / 9) / 2, 4) and e['titulo'] == 'Descargando 2 de 2 · Control SII'
    ev(tipo='fin_sociedad', nif='B00000002', estado='CON ERRORES', registros=1)
    assert vistos == sorted(vistos) and vistos[-1] == 1.0  # nunca hacia atrás
    e = ev(tipo='consolidado')  # el consolidado (CSV y Excel) no se puede medir: la barra va y viene
    assert e['avance'] is None and e['titulo'] == 'Creando el consolidado · Control SII' and 'ahora' not in e
    json.dumps(e)


def test_un_evento_raro_no_para_la_descarga():
    e = A.Avance().evento({'tipo': 'paso', 'fase': 'libros', 'hecho': 'x'})  # lo que no sabe contar, lo deja
    assert e['tipo'] == 'paso' and e['avance'] is None and 'ahora' not in e


def test_descargar_solo_las_sociedades_elegidas(tmp_path, monkeypatch):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': 'B0000000%d' % i, 'nombre': 'EMPRESA %d, S.L.' % i, 'carpeta': '%d. EMPRESA' % i}
                         for i in (1, 2, 3)]
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    C.guardar(cfg)
    pedidas = []
    monkeypatch.setattr(D, 'preparar', lambda c, nifs=None, *a, **k: pedidas.append(('preparar', nifs)) or ([], {}, 1, False))
    monkeypatch.setattr(D, 'lanzar', lambda args, env, al_evento: (0, []))
    monkeypatch.setattr(D, 'cerrar', lambda c, p, nifs=None: pedidas.append(('cerrar', nifs)) or {'sociedades': []})
    monkeypatch.setattr(D, 'resumen', lambda res, c: None)

    def descargar(nifs):
        a = _api()
        r = a.descargar(nifs)
        if r['ok']:
            _esperar(lambda: [e for e in a._ventana.mensajes('cs.evento') if e['tipo'] == 'fin_descarga'])
        return r
    assert descargar([]) == {'ok': False, 'mensaje': 'Marca al menos una sociedad.'}
    assert descargar(['B00099999'])['ok'] is False and pedidas == []  # una que no está configurada no se pide
    assert descargar(['B00000002', 'B00000002', 'B00000003']) == {'ok': True}
    assert pedidas == [('preparar', ['B00000002', 'B00000003']), ('cerrar', ['B00000002', 'B00000003'])]
    pedidas.clear()
    assert descargar(['B00000003', 'B00000001', 'B00000002']) == {'ok': True}  # todas: la descarga de siempre, que
    assert pedidas == [('preparar', None), ('cerrar', None)]  # también cuenta como la revisión profunda del mes


def test_la_pantalla_no_mete_html_propio():
    """El JavaScript pone el texto con textContent; el único innerHTML es el del HTML que genera Rich."""
    js = open(os.path.join(WEB, 'app.js'), encoding='utf-8').read()
    assert len(re.findall(r'\.innerHTML\s*=', js)) == 1 and 'function html(cadena)' in js
    assert 'eval(' not in js
    pagina = open(os.path.join(WEB, 'index.html'), encoding='utf-8').read()
    assert 'app.js' in pagina and 'app.css' in pagina and 'http' not in pagina.replace('http-equiv', '')
    for f in ('index.html', 'app.css', 'app.js'):
        assert os.path.isfile(os.path.join(WEB, f))


# ------------------------------------------------------------------ fase 2: datos, cruces y sociedades
def _consolidado(tmp_path):
    """Configuración con dos sociedades y su consolidado (emitidas y recibidas) inventado."""
    from sii_consolidado import CAB_EMI, CAB_REC
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '1. EMPRESA UNO'},
                         {'nif': 'B00000002', 'nombre': 'EMPRESA DOS, S.L.', 'carpeta': '2. EMPRESA DOS'}]
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    cfg['rutas']['logs'] = str(tmp_path / 'logs')
    cons = os.path.join(cfg['rutas']['descargas_aeat'], C.CONSOLIDADO)
    escribir_csv(os.path.join(cons, 'SII_Sociedades.csv'), C.CAB_SOCIEDADES, [
        ['B00000001', 'EMPRESA UNO, S.L.', '1', '2026/03', '', '01/04/2026', '2026/03', '', '01/04/2026'],
        ['B00000002', 'EMPRESA DOS, S.L.', '2', '2026/03', '', '01/04/2026', '2026/03', '', '01/04/2026']])

    def fila(cab, **v):
        return [str(v.get(c, '')) for c in cab]
    emi = [fila(CAB_EMI, ID='E1', Sociedad='EMPRESA UNO, S.L.', NIF_Titular='B00000001', Ejercicio='2026', Periodo='01',
                Num_Factura='F-1', Num_Factura_Norm='F1', Fecha_Expedicion='2026-01-10', Contraparte_ID='B00000002',
                Contraparte_Nombre='EMPRESA DOS, S.L.', Tipo_Factura='F1', Base_Total='100.0', Cuota_Repercutida='21.0',
                Total_Factura='121.0', Estado='Correcta'),
           fila(CAB_EMI, ID='E2', Sociedad='EMPRESA UNO, S.L.', NIF_Titular='B00000001', Ejercicio='2026', Periodo='02',
                Num_Factura='F-2', Num_Factura_Norm='F2', Fecha_Expedicion='2026-02-10', Contraparte_ID='A10000022',
                Contraparte_Nombre='Suministros Ruiz S.A.', Tipo_Factura='F1', Base_Total='50.0', Cuota_Repercutida='10.5',
                Total_Factura='60.5', Estado='Anulada')]
    rec = [fila(CAB_REC, ID='R1', Sociedad='EMPRESA DOS, S.L.', NIF_Titular='B00000002', Ejercicio='2026', Periodo='01',
                Num_Factura='F-1', Num_Factura_Norm='F1', Fecha_Expedicion='2026-01-10', Contraparte_ID='B00000001',
                Contraparte_Nombre='EMPRESA UNO, S.L.', Tipo_Factura='F1', ISP='N', Base_Total='100.0',
                Cuota_Soportada='19.0', Total_Factura='119.0', Estado='Correcta')]
    escribir_csv(os.path.join(cons, 'SII_Emitidas_Facturas.csv'), CAB_EMI, emi)
    escribir_csv(os.path.join(cons, 'SII_Recibidas_Facturas.csv'), CAB_REC, rec)
    C.guardar(cfg)
    return C.cargar()


def test_datos_descargados_con_filtros(tmp_path):
    _consolidado(tmp_path)
    a = A.Api()
    o = a.opciones_datos()
    assert o['ok'] and [s['nif'] for s in o['sociedades']] == ['B00000001', 'B00000002'] and o['hasta'] == '2026/03'
    r = a.facturas({'libro': 'emitidas', 'desde': '2026/01', 'hasta': '2026/03'})
    assert r['ok'] and r['total'] == 2 and r['anuladas'] == 1
    assert r['suma'] == {'base': 100.0, 'cuota': 21.0, 'total': 121.0}  # la anulada no suma
    f = r['filas'][0]
    assert (f['fecha'], f['num'], f['nombre'], f['estado'], f['clase']) == ('10/01/2026', 'F-1', 'EMPRESA DOS, S.L.', 'Correcta', 'p-ok')
    assert r['filas'][1]['estado'] == 'Anulada'
    assert a.facturas({'libro': 'ambos', 'desde': '2026', 'hasta': '2026', 'busca': 'ruiz'})['total'] == 1
    assert a.facturas({'libro': 'ambos', 'desde': '2026', 'hasta': '2026', 'busca': 'F-1'})['total'] == 2  # nº de factura
    assert a.facturas({'libro': 'recibidas', 'nif': 'B00000001', 'desde': '2026', 'hasta': '2026'})['total'] == 0
    assert a.facturas({'libro': 'emitidas', 'desde': '2026/02', 'hasta': '2026/02', 'por': 'expedicion'})['total'] == 1
    assert a.facturas({'libro': 'emitidas', 'desde': '2026/13', 'hasta': '2026'})['ok'] is False
    assert a.facturas({'libro': 'otro', 'desde': '2026', 'hasta': '2026'})['ok'] is False
    assert len(a.facturas({'libro': 'ambos', 'desde': '2026', 'hasta': '2026'}, limite=1)['filas']) == 1


def test_exportar_lo_que_se_ve(tmp_path):
    from openpyxl import load_workbook
    cfg = _consolidado(tmp_path)
    a = A.Api()
    r = a.exportar({'libro': 'ambos', 'desde': '2026/01', 'hasta': '2026/03', 'busca': 'F-1'}, desglose=False)
    assert r['ok'] and r['facturas'] == 2 and os.path.isfile(r['ruta'])
    wb = load_workbook(r['ruta'])
    assert wb.sheetnames == ['Procedencia', 'Resumen', 'Emitidas', 'Recibidas']
    proc = ' '.join(str(c.value) for f in wb['Procedencia'].iter_rows() for c in f if c.value)
    assert 'Búsqueda' in proc and 'F-1' in proc
    assert a.exportar({'libro': 'emitidas', 'desde': '2020', 'hasta': '2020'})['ok'] is False
    # abrir: solo Excel de las carpetas del programa
    assert a.abrir(r['ruta']) is True
    otro = tmp_path / 'fuera.xlsx'
    otro.write_bytes(b'x')
    assert a.abrir(str(otro)) is False and a.abrir(r'C:\Windows\notepad.exe') is False and a.abrir(None) is False
    assert os.path.dirname(r['ruta']) == cfg['rutas']['informes']


def test_cruce_intragrupo_en_la_ventana(tmp_path):
    _consolidado(tmp_path)
    a = A.Api()
    r = a.intragrupo('2026/01', '2026/03')
    json.dumps(r)
    assert r['ok'] and r['total'] == 1 and r['cuenta']['Importe distinto'] == 1 and os.path.isfile(r['ruta'])
    x = r['revisar'][0]
    assert (x['resultado'], x['num_e'], x['num_r'], x['fecha_e'], x['dif']) == ('Importe distinto', 'F-1', 'F-1', '10/01/2026', 2.0)
    assert r['parejas'][0]['emisor'] == 'EMPRESA UNO, S.L.' and r['parejas'][0]['dif_cuota'] == 2.0
    assert a.intragrupo('2020', '2020') == {'ok': True, 'total': 0, 'avisos': a.intragrupo('2020', '2020')['avisos']}
    assert 'No entiendo las fechas' in a.intragrupo('2026/13', '2026')['mensaje']
    assert 'anterior' in a.intragrupo('2026/03', '2026/01')['mensaje']


def test_ultima_comparacion(tmp_path):
    cfg = _consolidado(tmp_path)
    a = A.Api()
    assert a.comparacion() == {'hay': False}
    os.makedirs(cfg['rutas']['logs'], exist_ok=True)
    ruta = os.path.join(cfg['rutas']['logs'], 'ultimo_cruce.json')
    with open(ruta, 'w', encoding='utf-8') as f:  # resumen de una versión anterior, sin «incidencias»
        json.dump({'fecha': '2026-12-01', 'excel': 'x.xlsx', 'totales': {'facturas': 5, 'ok': 3, 'fuera_de_plazo': 1,
                   'importe_distinto': 1}, 'fuera_de_plazo': [['EMPRESA UNO, S.L.', 'Emitidas', 'N1', '2026-11-03', 121.0]],
                   'importe_distinto': [['EMPRESA UNO, S.L.', 'Recibidas', 'N2', 'cuota distinta']]}, f)
    c = a.comparacion()
    assert c['hay'] and c['fecha'] == '01/12/2026' and [x['tipo'] for x in c['incidencias']] == ['fuera_de_plazo', 'importe_distinto']
    assert c['incidencias'][0]['fecha'] == '03/11/2026'


def test_el_resumen_de_la_comparacion_lleva_todas_las_incidencias(tmp_path):
    from controlsii import informe as INF
    soc = [{'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.'}]
    base = dict(nif_tit='B00000001', libro='R', fecha=date(2026, 11, 3), nombre='Proveedor', total=121.0, detalle='d')
    res = [dict(base, numero='N1', resultado='Pendiente (en plazo)'), dict(base, numero='N2', resultado='OK'),
           dict(base, numero='N3', resultado='FUERA DE PLAZO')]
    solo = [{'NIF_Titular': 'B00000001', 'libro': 'E', 'Num_Factura': 'S1', 'fexp': date(2026, 11, 5), 'total': 50.0,
             'Contraparte_Nombre': 'Cliente'}]
    prov = [{'nif_t': 'B00000001', 'Proveedor': 'Otro', 'num': 'P1', 'fexp': date(2026, 11, 6), 'total': 10.0,
             'dias': 3, 'resultado': 'NO LA TENEMOS'}]
    d = INF.resumen_json(str(tmp_path / 'r.json'), res, solo, prov, soc, [], date(2026, 12, 16), 'x.xlsx')
    tipos = [(x['tipo'], x['numero']) for x in d['incidencias']]
    assert tipos == [('pendientes_en_plazo', 'N1'), ('fuera_de_plazo', 'N3'), ('solo_en_sii', 'S1'),
                     ('proveedores_no_tenemos', 'P1')]
    assert d['incidencias'][0]['sociedad'] == 'EMPRESA UNO, S.L.' and d['incidencias'][2]['libro'] == 'Emitidas'


def test_sociedades_y_certificados(tmp_path, monkeypatch):
    from controlsii import certificados as CERT
    _consolidado(tmp_path)
    hoy = date.today()
    certs = [{'nif': 'B00000001', 'nombre': 'EMPRESA UNO', 'titular': '', 'hasta': date(hoy.year + 1, 3, 1),
              'desde': date(hoy.year - 1, 1, 1), 'dias': 400, 'vigente': True, 'huella': 'h1', 'subject': 'x'},
             {'nif': 'B00000009', 'nombre': 'OTRA SOCIEDAD', 'titular': '', 'hasta': date(hoy.year + 1, 6, 1),
              'desde': date(hoy.year - 1, 1, 1), 'dias': 500, 'vigente': True, 'huella': 'h9', 'subject': 'y'}]
    monkeypatch.setattr(CERT, 'listar', lambda: (certs, None))
    r = A.Api().sociedades()
    json.dumps(r)
    uno, dos = r['filas']
    assert uno['cert']['estado'] == 'ok' and uno['rec'] == '2026/03' and dos['cert']['estado'] == 'sin'
    assert uno['sii']['texto'] == 'Sin descargar'
    assert [o['nif'] for o in r['otros']] == ['B00000009']


# ------------------------------------------------------------------ fase 3: el asistente en la ventana
from conftest import cif  # noqa: E402

N1, N2, N3 = cif('B', '0000001'), cif('B', '0000002'), cif('B', '0000003')  # NIF inventados con dígito de control
def _certs(*nifs):
    hoy = date.today()
    return [{'nif': n, 'nombre': 'EMPRESA %s, S.L.' % n[-1], 'titular': '', 'hasta': date(hoy.year + 1, 3, 1),
             'desde': date(hoy.year - 1, 1, 1), 'dias': 400, 'vigente': True, 'huella': n, 'subject': 'x'} for n in nifs]


@pytest.fixture
def sin_tareas(monkeypatch):
    """Ningún test toca el Programador de tareas de Windows."""
    from controlsii import programar as P
    hechas = []
    monkeypatch.setattr(P, 'borrar', lambda: hechas.append(('borrar',)) or (True, 'no había ninguna'))
    monkeypatch.setattr(P, 'crear', lambda prog: hechas.append(('crear', prog)) or (True, '22/12/2026 9:00'))
    return hechas


def test_normalizar_lo_que_escribe_la_persona():
    from controlsii import asistente as AS
    assert AS.normalizar_desde('2017-03') == '2017-07' and AS.normalizar_desde('2021/5') == '2021-05'
    assert AS.normalizar_hora('9') == '09:00' and AS.normalizar_hora('21.30') == '21:30'
    assert AS.normalizar_programacion({'frecuencia': 'mensual', 'dia': '17', 'hora': '8'}) == {'frecuencia': 'mensual', 'dia': 17, 'hora': '08:00'}
    assert AS.normalizar_programacion({'frecuencia': 'manual', 'hora': 'basura'}) == {'frecuencia': 'manual'}
    for f, args in ((AS.normalizar_desde, '2016'), (AS.normalizar_hora, '25:00'), (AS.normalizar_carpeta, 'relativa'),
                    (AS.normalizar_programacion, {'frecuencia': 'mensual', 'dia': 30, 'hora': '09:00'}),
                    (AS.normalizar_programacion, {'frecuencia': 'cada hora'})):
        with pytest.raises(ValueError):
            f(args)


def test_asistente_en_la_ventana_primera_vez(tmp_path, monkeypatch, sin_tareas):
    from controlsii import certificados as CERT
    monkeypatch.setattr(C, 'cargar', lambda: None)  # aún sin configurar
    monkeypatch.setattr(CERT, 'listar', lambda: (_certs(N1, N2), None))
    a = A.Api()
    c = a.config_actual()
    assert not c['configurado'] and c['desde'] == '2017/07' and c['programacion']['frecuencia'] == 'manual' and len(c['dias']) == 7
    carpeta = str(tmp_path / 'Control SII')
    r = a.revisar_carpeta(carpeta)
    assert r['ok'] and not r['existia'] and not os.path.exists(carpeta)  # comprobar no crea nada
    k = a.candidatos(carpeta)
    assert sorted(x['nif'] for x in k['sociedades']) == sorted([N1, N2]) and all(x['marcada'] for x in k['sociedades'])
    assert a.buscar_nif('B1234')['ok'] is False
    sin = a.buscar_nif(N3)
    assert sin['ok'] and sin['cert']['estado'] == 'sin' and sin['nombre'] == ''


def test_guardar_configuracion_desde_la_ventana(tmp_path, monkeypatch, sin_tareas):
    from controlsii import certificados as CERT
    monkeypatch.setattr(CERT, 'listar', lambda: (_certs(N1), None))
    a = A.Api()
    carpeta = str(tmp_path / 'Control SII')
    datos = {'carpeta': carpeta, 'desde': '2019', 'aviso': 'incidencias',
             'programacion': {'frecuencia': 'semanal', 'dia': 2, 'hora': '8:30'},
             'sociedades': [{'nif': N1.lower(), 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': None},
                            {'nif': N3, 'nombre': 'EMPRESA TRES, S.A.', 'carpeta': '..\\fuera'}]}
    r = a.guardar_configuracion(datos)
    assert r['ok'], r
    cfg = C.cargar()
    assert cfg['carpeta_datos'] == carpeta and cfg['desde'] == '2019-01' and cfg['aviso'] == 'incidencias'
    assert [s['nif'] for s in cfg['sociedades']] == [N1, N3]
    assert [s['carpeta'] for s in cfg['sociedades']] == ['01. EMPRESA UNO, S.L', '02. EMPRESA TRES, S.A']  # «..\fuera» no vale
    assert cfg['programacion'] == {'frecuencia': 'semanal', 'dia': 2, 'hora': '08:30'}
    assert sin_tareas == [('crear', {'frecuencia': 'semanal', 'dia': 2, 'hora': '08:30'})] and 'Programado' in r['avisos'][0]
    for sub in (C.SUB_DESCARGAS, C.SUB_LIBROS, C.SUB_INFORMES):
        assert os.path.isdir(os.path.join(carpeta, sub))
    control = open(os.path.join(carpeta, C.SUB_DESCARGAS, C.CONSOLIDADO, 'SII_Sociedades.csv'), encoding='utf-8-sig').read()
    assert N1 in control and '02. EMPRESA TRES, S.A' in control
    assert r['resumen']['sociedades'] == 2 and 'miércoles' in r['resumen']['programa']  # día 2: lunes es el 0
    # volver a guardar sin cambiar nada conserva las carpetas; pasar a manual quita la tarea
    k = a.candidatos(carpeta)
    socs = [{'nif': x['nif'], 'nombre': x['nombre'], 'carpeta': x['carpeta']} for x in k['sociedades'] if x['marcada']]
    r = a.guardar_configuracion(dict(datos, sociedades=socs, programacion={'frecuencia': 'manual'}))
    assert r['ok'] and [s['carpeta'] for s in C.cargar()['sociedades']] == ['01. EMPRESA UNO, S.L', '02. EMPRESA TRES, S.A']
    assert sin_tareas[-1] == ('borrar',) and C.cargar()['programacion'] == {'frecuencia': 'manual'}


def test_no_se_guarda_nada_si_algo_no_vale(tmp_path, monkeypatch, sin_tareas):
    a = A.Api()
    antes = C.cargar()
    for datos in ({'carpeta': 'relativa', 'desde': '2019'}, {'carpeta': str(tmp_path / 'x'), 'desde': '2016'},
                  {'carpeta': str(tmp_path / 'x'), 'desde': '2019', 'sociedades': [{'nif': 'B1', 'nombre': 'MAL'}]},
                  {'carpeta': str(tmp_path / 'x'), 'desde': '2019', 'programacion': {'frecuencia': 'semanal', 'dia': 9, 'hora': '09:00'}}):
        r = a.guardar_configuracion(datos)
        assert r['ok'] is False and r['mensaje']
    assert C.cargar() == antes and not os.path.exists(tmp_path / 'x') and sin_tareas == []


def test_una_carpeta_con_descargas_trae_sus_sociedades(tmp_path, monkeypatch, sin_tareas):
    from controlsii import certificados as CERT
    _consolidado(tmp_path)  # deja una carpeta con descargas de dos sociedades
    carpeta = C.cargar()['carpeta_datos']
    monkeypatch.setattr(C, 'cargar', lambda: None)  # como en otro ordenador: sin configurar
    monkeypatch.setattr(CERT, 'listar', lambda: ([], None))
    a = A.Api()
    r = a.revisar_carpeta(carpeta)
    assert r['existia'] and [s['nif'] for s in r['sociedades']] == ['B00000001', 'B00000002']
    k = a.candidatos(carpeta)
    assert [(x['nif'], x['origen'], x['carpeta'], x['marcada']) for x in k['sociedades']] == [
        ('B00000001', 'carpeta', '1', True), ('B00000002', 'carpeta', '2', True)]
    assert all(x['cert']['estado'] == 'sin' for x in k['sociedades'])


# ------------------------------------------------------------------ fase 4: lanzador, instalador y actualizaciones
def test_el_paquete_trae_el_lanzador_de_la_ventana():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    texto = open(os.path.join(raiz, 'pyproject.toml'), encoding='utf-8').read()  # sin tomllib: también Python 3.10
    gui = texto[texto.index('[project.gui-scripts]'):]
    assert re.search(r'^control-sii-ventana = "controlsii\.ventana:ejecutar"', gui, re.M)
    assert re.search(r'^control-sii = "controlsii\.cli:main"', texto, re.M)  # la consola sigue


def test_la_ventana_arranca_sin_consola(tmp_path, monkeypatch):
    """Con el lanzador sin consola sys.stdout y sys.stderr son None: se redirigen antes de nada."""
    import sys
    import types
    import controlsii.ventana as V
    from controlsii import problema
    creadas = []

    class Evento:  # como el de pywebview: se le añaden manejadores con +=
        def __init__(self):
            self.manejadores = []

        def __iadd__(self, f):
            self.manejadores.append(f)
            return self

    class Eventos:
        def __init__(self):
            self.closing = Evento()

    class Ventana:
        def __init__(self, titulo, **k):
            self.titulo, self.k, self.events = titulo, k, Eventos()
            creadas.append(self)
    arranques = []
    falso = types.SimpleNamespace(create_window=lambda titulo, **k: Ventana(titulo, **k), start=lambda **k: arranques.append(k))
    monkeypatch.setitem(sys.modules, 'webview', falso)
    monkeypatch.setattr(problema, 'carpeta_logs', lambda cfg=None: str(tmp_path / 'logs'))
    monkeypatch.setattr(sys, 'stdout', None)
    monkeypatch.setattr(sys, 'stderr', None)
    try:
        assert V.ejecutar() == 0
        assert sys.stdout is not None and sys.stderr is not None
        print('esto no rompe nada')
        sys.stderr.write('un error va al registro\n')
        sys.stderr.flush()
    finally:
        for f in (sys.stdout, sys.stderr):
            f.close()
    assert 'un error va al registro' in open(tmp_path / 'logs' / 'ventana.log', encoding='utf-8').read()
    v = creadas[0]
    assert v.titulo == 'Control SII' and v.k['url'].startswith('file:///') and v.k['url'].endswith('/web/index.html')
    assert isinstance(v.k['js_api'], A.Api) and v.k['js_api']._ventana is v
    # primero, el que impide cerrar con una descarga en marcha; después, el que apunta el tamaño (test_geometria)
    assert v.events.closing.manejadores[0] == v.k['js_api']._cerrando and len(v.events.closing.manejadores) == 2
    assert v.k['maximized'] and v.k['width'] == 1280  # sin lista de pantallas: maximizada, para que quepa seguro
    assert arranques == [{'private_mode': True, 'icon': V.ICONO}] and os.path.isfile(V.ICONO)


def test_si_la_ventana_no_llega_a_verse_se_cierra_el_proceso(monkeypatch):
    """WebView2 puede quedarse colgado al arrancar: el proceso no se queda invisible (y frenando las actualizaciones)."""
    import io
    import sys
    import threading
    import types
    import controlsii.ventana as V
    salidas = []
    monkeypatch.setattr(sys, 'stderr', io.StringIO())
    nunca = types.SimpleNamespace(events=types.SimpleNamespace(shown=threading.Event()))
    V._vigilar(nunca, espera=0.05, salir=salidas.append).join(5)
    assert salidas == [3] and 'no ha llegado a abrirse en 0 s' in sys.stderr.getvalue()
    vista = threading.Event()
    vista.set()  # se ha visto a tiempo: no hace nada
    V._vigilar(types.SimpleNamespace(events=types.SimpleNamespace(shown=vista)), espera=0.05, salir=salidas.append).join(5)
    assert salidas == [3]
    assert V._vigilar(types.SimpleNamespace(events=types.SimpleNamespace())) is None  # sin ese aviso, no vigila
    assert V.ESPERA_VENTANA == 120


def test_actualizar_desde_la_ventana(monkeypatch):
    from controlsii import actualizar as ACT
    a = _api()
    monkeypatch.setattr(ACT, 'hay_nueva', lambda timeout=2.0: None)
    assert a.actualizacion() == {'hay': False}
    assert a.actualizar()['ok'] is False
    nueva = ('9.9.9', '- **Novedad:** algo útil\n- Otra cosa\nTexto suelto', 'https://github.com/x/y/releases/download/v9.9.9/instalar.ps1')
    monkeypatch.setattr(ACT, 'hay_nueva', lambda timeout=2.0: nueva)
    r = a.actualizacion()
    assert r['hay'] and r['version'] == '9.9.9' and r['notas'] == ['Novedad: algo útil', 'Otra cosa']
    lanzadas, cerradas, abre = [], [], [True]
    monkeypatch.setattr(ACT, 'instalar', lambda version=None, instalador=None, consola=False: lanzadas.append((version, instalador, consola)))
    monkeypatch.setattr(ACT, 'esperar', lambda proceso, limite=90: abre[0])
    a._ventana.destroy = lambda: cerradas.append(1)
    a._descargando = True
    assert a.actualizar()['ok'] is False and lanzadas == []  # con una descarga en marcha, no
    a._descargando = False
    # si la ventana de la actualización no se abre, esta sigue abierta y ofrece hacerlo en una consola
    abre[0] = False
    r = a.actualizar()
    assert r['ok'] is False and r['consola'] and lanzadas == [('9.9.9', nueva[2], False)] and not cerradas
    assert a.actualizar_consola() == {'ok': True} and lanzadas[-1] == ('9.9.9', nueva[2], True)
    _esperar(lambda: cerradas)
    cerradas.clear()
    a._cerrada = False
    abre[0] = True
    assert a.actualizar() == {'ok': True} and lanzadas[-1] == ('9.9.9', nueva[2], False)
    _esperar(lambda: cerradas)  # en cuanto se ve la ventana de la actualización, esta se cierra para dejarse sustituir
    assert a._cerrada


def test_el_instalador_abre_la_ventana():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ps1 = open(os.path.join(raiz, 'instalar.ps1'), encoding='utf-8').read()
    assert "'control-sii-ventana.exe'" in ps1 and '$abrir = if (Test-Path $ventana) { $ventana } else { $exe }' in ps1
    accesos = ps1[ps1.index('# 4. accesos directos'):ps1.index('# 5.')]
    assert accesos.count("'Control SII.lnk') $abrir") == 2 and "'Control SII (consola).lnk') $exe" in accesos
    asistente = ps1[ps1.index('# 6. asistente'):]
    assert 'Start-Process -FilePath $abrir' in asistente and '& $exe configurar' in asistente  # la consola, de reserva


def test_el_icono():
    """Un .ico de verdad con los tamaños que usa Windows y el PNG del README (herramientas/hacer_icono.py)."""
    import struct
    import controlsii.ventana as V
    d = open(V.ICONO, 'rb').read()
    assert struct.unpack_from('<HH', d, 0) == (0, 1)
    tamanos = []
    for i in range(struct.unpack_from('<H', d, 4)[0]):
        ancho, _, _, _, _, bits, largo, desde = struct.unpack_from('<BBBBHHII', d, 6 + 16 * i)
        assert bits == 32 and desde + largo <= len(d)
        tamanos.append(ancho or 256)
    assert {16, 24, 32, 48, 256} <= set(tamanos)
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert open(os.path.join(raiz, 'docs', 'icono.png'), 'rb').read().startswith(b'\x89PNG')


def test_el_instalador_ensena_la_actualizacion_en_una_ventana():
    import base64
    import struct
    import controlsii.ventana as V
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ps1 = open(os.path.join(raiz, 'instalar.ps1'), encoding='utf-8').read()
    # el mismo identificador que la ventana: la barra de tareas la agrupa con su acceso directo
    assert "$IdAplicacion = '%s'" % V.ID_APLICACION in ps1
    # la copia con la ventana se lanza sin consola y con -Command (como «irm | iex», sin directiva de scripts)
    lanza = ps1[ps1.index('function Start-Ventana'):]
    assert '$psi.CreateNoWindow = $true' in lanza
    assert '-Command "iex ([IO.File]::ReadAllText($env:CONTROLSII_GUION))"' in lanza
    # al final: la copia con la ventana; si no, abrirla; y sin ella no se instala con el programa abierto
    fin = ps1[ps1.rindex('if ($env:CONTROLSII_EN_VENTANA'):]
    orden = ['Show-Actualizacion', 'if (Start-Ventana) { exit 0 }', 'if ($env:CONTROLSII_DESDE_PROGRAMA) { exit 1 }',
             'Install-ControlSII']
    assert [fin.index(x) for x in orden] == sorted(fin.index(x) for x in orden)
    # en la ventana no se pregunta nada (no hay consola donde contestar) y uv espera a que el programa se cierre
    assert 'if ($script:Ventana) { return $true }' in ps1[ps1.index('function Confirm-Paso'):ps1.index('function Stop-Instalacion')]
    assert 'Wait-Cerrado $uv' in ps1[ps1.index('function Show-Actualizacion'):ps1.index('function Install-ControlSII')]
    # los accesos directos, con el icono del programa
    assert '"$icono,0"' in ps1 and 'controlsii\\ventana\\icono.ico' in ps1
    m = re.search(r"\$IconoPng = '([A-Za-z0-9+/=]+)'", ps1)
    png = base64.b64decode(m.group(1))
    assert png.startswith(b'\x89PNG') and struct.unpack('>II', png[16:24]) == (64, 64)
