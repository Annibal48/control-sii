"""Formularios de la pantalla completa: las preguntas de los flujos (configurar, programación, comparar) se
contestan dentro de la pantalla. Datos inventados; no se crea ninguna tarea de Windows."""
import asyncio
import os
import threading

import pytest

pytest.importorskip('textual')

from controlsii import config as C  # noqa: E402
from controlsii import descarga as D  # noqa: E402
from controlsii import programar as P  # noqa: E402
from controlsii import tui  # noqa: E402
from controlsii import ui  # noqa: E402


def _config(tmp_path, **extra):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '1. EMPRESA UNO'}]
    cfg.update(extra)
    C.guardar(cfg)
    return C.cargar()


def _texto(app, sel):
    return str(app.query_one(sel).render())


async def _esperar(pilot, cond, veces=200):
    for _ in range(veces):
        await pilot.pause(0.02)
        if cond():
            return
    raise AssertionError('la pantalla no ha llegado al estado esperado')


def _pregunta(app, tipo):
    return lambda: app.formulario is not None and app.formulario.esperando and app.formulario.tipo == tipo


def test_cada_tipo_de_pregunta(tmp_path, monkeypatch):
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)
    resultado = []

    def flujo():
        ui.titulo('Prueba de formulario', 'Subtítulo')
        ui.texto('Texto de contexto')
        resultado.append(ui.preguntar('Nombre', 'X'))
        resultado.append(ui.si_no('¿Seguro?', True))
        resultado.append(ui.elegir('Elige una', ['a', 'b', 'c'], 2))
        resultado.append(ui.elegir_varios('¿Cuáles?', ['Dato'], [['uno'], ['dos'], ['tres']], [0, 2]))
        ui.ok('Hecho')
    monkeypatch.setitem(tui.FLUJOS, 'programar', flujo)

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(0.2)
            app.action_ir('programar')
            await _esperar(pilot, _pregunta(app, 'texto'))
            # el flujo marca la pregunta antes de que la pantalla la pinte: se espera a ver el texto
            await _esperar(pilot, lambda: 'Texto de contexto' in _texto(app, '#form-texto'))
            pagina = _texto(app, '#form-texto')
            assert 'Prueba de formulario' in pagina and 'Texto de contexto' in pagina
            assert 'Nombre' in _texto(app, '#form-pregunta')
            assert app.query_one('#opciones').disabled  # el menú no se toca mientras hay un formulario
            await _esperar(pilot, lambda: type(app.focused).__name__ == 'Input')
            await pilot.press('n', 'o', 's', 'q', 'enter')  # s, n y q se escriben, no son atajos
            await _esperar(pilot, _pregunta(app, 'si_no'))
            await _esperar(pilot, lambda: 'Prueba de formulario' in _texto(app, '#form-texto'))  # el título sigue
            await _esperar(pilot, lambda: type(app.focused).__name__ == 'Button')
            await pilot.press('enter')
            await _esperar(pilot, _pregunta(app, 'elegir'))
            await _esperar(pilot, lambda: isinstance(app.focused, tui.OptionList))
            await pilot.press('down', 'enter')
            await _esperar(pilot, _pregunta(app, 'varios'))
            await _esperar(pilot, lambda: bool(app.query('.r-aceptar')))
            await pilot.click('.r-aceptar')
            await _esperar(pilot, lambda: app.formulario is None)
            assert 'Hecho' in _texto(app, '#form-texto')
            assert not app.query_one('#opciones').disabled
    asyncio.run(prueba())
    assert resultado == ['nosq', True, 2, [0, 2]]


def test_esc_cancela(tmp_path, monkeypatch):
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)
    resultado = []

    def flujo():
        ui.titulo('Cancelable')
        resultado.append(ui.preguntar('Algo', ''))
        resultado.append('no debería llegar')
    monkeypatch.setitem(tui.FLUJOS, 'comparar', flujo)

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(0.2)
            app.action_ir('comparar')
            await _esperar(pilot, _pregunta(app, 'texto'))
            await pilot.press('escape')
            await _esperar(pilot, lambda: app.formulario is None)
            assert 'Cancelado' in _texto(app, '#form-pie')
            assert 'Cancelable' in _texto(app, '#form-texto')
    asyncio.run(prueba())
    assert resultado == []


def test_descarga_automatica_manual(tmp_path, monkeypatch):
    """El flujo real de «Descarga automática»: elegir «Solo cuando yo lo lance» quita la tarea y lo guarda."""
    _config(tmp_path, programacion={'frecuencia': 'diaria', 'hora': '09:00'})
    llamadas = []
    monkeypatch.setattr(P, 'borrar', lambda: llamadas.append('borrar') or (True, 'borrada'))
    monkeypatch.setattr(P, 'crear', lambda prog: pytest.fail('no debe crear ninguna tarea'))
    monkeypatch.setattr(P, 'estado', lambda: None)

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(0.2)
            app.action_ir('programar')
            await _esperar(pilot, _pregunta(app, 'elegir'))
            await _esperar(pilot, lambda: 'Descarga automática' in _texto(app, '#form-texto'))
            await _esperar(pilot, lambda: isinstance(app.focused, tui.OptionList))
            await pilot.press('down', 'down', 'enter')  # de «Cada día» a «Solo cuando yo lo lance»
            await _esperar(pilot, lambda: app.formulario is None)
            assert 'Sin programación' in _texto(app, '#form-texto')
    asyncio.run(prueba())
    assert llamadas == ['borrar']
    assert C.cargar()['programacion'] == {'frecuencia': 'manual'}


def test_primera_vez_abre_el_asistente(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'cargar', lambda: None)
    abiertos = []
    monkeypatch.setitem(tui.FLUJOS, 'configurar', lambda: abiertos.append('configurar'))

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 40)) as pilot:
            await _esperar(pilot, lambda: bool(abiertos) and app.formulario is None)
            assert 'Aún no está configurado' in _texto(app, '#inicio-txt')
    asyncio.run(prueba())
    assert abiertos == ['configurar']


def test_cerrar_con_una_pregunta_abierta(tmp_path, monkeypatch):
    """Si la pantalla se cierra (o falla) con una pregunta sin contestar, el hilo del formulario termina solo:
    si se quedara esperando, el programa no llegaría a cerrarse."""
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)
    hilo = {}

    def flujo():
        hilo['t'] = threading.current_thread()
        ui.preguntar('Algo', '')
    monkeypatch.setitem(tui.FLUJOS, 'comparar', flujo)

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(0.2)
            app.action_ir('comparar')
            await _esperar(pilot, _pregunta(app, 'texto'))
        # run_test cierra la aplicación sin pasar por exit(): como un fallo
    asyncio.run(prueba())
    hilo['t'].join(timeout=5)
    assert not hilo['t'].is_alive()


def test_capturar_es_por_hilo():
    """Dos hilos capturando a la vez no se mezclan (un panel se pinta mientras un formulario corre)."""
    res, barrera = {}, threading.Barrier(2)

    def hilo(nombre):
        with ui.capturar(80) as buf:
            barrera.wait()
            for _ in range(40):
                ui.texto(nombre)
        res[nombre] = buf.getvalue()
    hilos = [threading.Thread(target=hilo, args=(n,)) for n in ('AAAA', 'BBBB')]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert res['AAAA'].count('AAAA') == 40 and 'BBBB' not in res['AAAA']
    assert res['BBBB'].count('BBBB') == 40 and 'AAAA' not in res['BBBB']


def test_progreso_con_la_consola_de_ui():
    """La barra de progreso de la consola funciona con la consola de ui (que delega en la de cada hilo)."""
    with ui.capturar(100) as buf:
        with D.Progreso(ui.consola) as p:
            p.evento({'tipo': 'inicio', 'sociedades': 1})
            p.evento({'tipo': 'sociedad', 'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'i': 1, 'n': 1})
            p.evento({'tipo': 'fin_sociedad', 'nif': 'B00000001', 'estado': 'OK', 'registros': 3, 'periodos': 1})
    assert 'EMPRESA UNO, S.L.' in buf.getvalue() and '1 mes' in buf.getvalue()


def test_ventana_de_carpeta_en_otro_proceso(monkeypatch):
    """La ventana de elegir carpeta se abre en un proceso aparte (aislado, -I) y se lee la ruta que devuelve."""
    import subprocess
    llamadas = []

    def run(args, **k):
        llamadas.append(args)
        return subprocess.CompletedProcess(args, 0, stdout='C:/Datos/SII'.encode('utf-8'), stderr=b'')
    monkeypatch.delenv('CONTROLSII_SIN_VENTANAS', raising=False)
    monkeypatch.setattr(ui.subprocess, 'run', run)
    assert ui.elegir_carpeta('Elige', 'C:/') == os.path.normpath('C:/Datos/SII')
    assert llamadas[0][1] == '-I' and llamadas[0][4:] == ['Elige', 'C:/']
    compile(ui._DIALOGO_CARPETA, 'dialogo', 'exec')
    monkeypatch.setattr(ui.subprocess, 'run', lambda args, **k: subprocess.CompletedProcess(args, 0, b'', b''))
    assert ui.elegir_carpeta('Elige') is None  # cancelada


def test_elegir_varios_en_consola(monkeypatch):
    respuestas = iter(['9', '1,3'])
    monkeypatch.setattr(ui, 'preguntar', lambda *a, **k: next(respuestas))
    with ui.capturar(100) as buf:
        assert ui.elegir_varios('¿Cuáles?', ['Dato'], [['uno'], ['dos'], ['tres']], [0]) == [0, 2]
    assert 'entre 1 y 3' in buf.getvalue() and '• 1' in buf.getvalue()
    assert ui.leer_numeros('todos', 3) == [0, 1, 2] and ui.leer_numeros('2-3', 3) == [1, 2]
    with pytest.raises(ValueError):
        ui.leer_numeros('uno', 3)


def test_la_pagina_final_no_la_tapa_la_ficha(tmp_path, monkeypatch):
    """Un formulario que termina enseguida: su página final se queda a la vista (la ficha de la opción no la tapa)."""
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)
    monkeypatch.setitem(tui.FLUJOS, 'programar', lambda: ui.ok('Hecho en un momento'))

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(0.2)
            app.action_ir('programar')
            await _esperar(pilot, lambda: app.formulario is None)
            await pilot.pause(0.3)
            assert app.query_one('#paneles').current == 'formulario'
            assert 'Hecho en un momento' in _texto(app, '#form-texto')
            await pilot.press('escape', 'q')
    asyncio.run(prueba())
