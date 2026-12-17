"""Pantalla completa (Textual): arranca, cambia de panel y enseña la descarga en su sitio (datos inventados)."""
import asyncio
import json
import os

import pytest

pytest.importorskip('textual')

from textual import events  # noqa: E402

from controlsii import cli  # noqa: E402
from controlsii import config as C  # noqa: E402
from controlsii import descarga as D  # noqa: E402
from controlsii import programar as P  # noqa: E402
from controlsii import tui  # noqa: E402


def _config(tmp_path):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '1. EMPRESA UNO'},
                         {'nif': 'B00000002', 'nombre': 'EMPRESA DOS, S.L.', 'carpeta': '2. EMPRESA DOS'}]
    C.guardar(cfg)
    return C.cargar()


def _texto(app, sel):
    return str(app.query_one(sel).render())


def test_inicio_y_ayuda(tmp_path, monkeypatch):
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause(0.2)
            assert 'Descarga automática' in _texto(app, '#inicio-txt')
            app.action_ir('ayuda')
            await pilot.pause(0.2)
            assert app.query_one('#paneles').current == 'ayuda'
            assert 'Qué hace Control SII' in _texto(app, '#tema')
            assert 'Álvaro Villasclaras · licencia MIT' in _texto(app, '#tema')
            await pilot.press('escape', 'q')
    asyncio.run(prueba())


def test_descarga_en_su_sitio(tmp_path, monkeypatch):
    cfg = _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)
    res = {'fecha': '2026-12-16 10:00', 'duracion_segundos': 12, 'consolidado': 'OK', 'sociedades': [
        {'sociedad': 'EMPRESA UNO, S.L.', 'estado': 'OK', 'periodos': [{'registros': 5}], 'proveedores': {'registros': 2}},
        {'sociedad': 'EMPRESA DOS, S.L.', 'estado': 'NO ESTA EN EL SII', 'periodos': []}]}
    os.makedirs(os.path.dirname(D.ruta_resultado(cfg)), exist_ok=True)

    def lanzar(args, env, al_evento):
        for e in [{'tipo': 'inicio', 'sociedades': 2},
                  {'tipo': 'sociedad', 'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'i': 1, 'n': 2},
                  {'tipo': 'paso', 'fase': 'libros', 'periodo': '2026/11', 'hecho': 1, 'total': 1},
                  {'tipo': 'fin_sociedad', 'nif': 'B00000001', 'estado': 'OK', 'registros': 5, 'periodos': 1},
                  {'tipo': 'sociedad', 'nif': 'B00000002', 'nombre': 'EMPRESA DOS, S.L.', 'i': 2, 'n': 2},
                  {'tipo': 'fin_sociedad', 'nif': 'B00000002', 'estado': 'NO ESTA EN EL SII'}]:
            al_evento(e)
        with open(D.ruta_resultado(cfg), 'w', encoding='utf-8') as f:
            json.dump(res, f)
        return 0, []
    monkeypatch.setattr(D, 'lanzar', lanzar)
    monkeypatch.setattr(D, 'preparar', lambda c, *a, **k: ([], {}, 1, False))

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause(0.2)
            app.action_ir('descargar')
            await pilot.pause(0.1)
            await pilot.click('#desc-ir')
            for _ in range(40):
                await pilot.pause(0.05)
                if not app.descargando:
                    break
            assert not app.descargando
            lineas = _texto(app, '#desc-lineas')
            assert 'EMPRESA UNO, S.L.' in lineas and 'fuera del SII' in lineas
            resultado = _texto(app, '#desc-res')
            assert '1 correcta' in resultado and 'Proveedores' in resultado
            assert app.query_one('#total-bar').display is False
    asyncio.run(prueba())


def test_clasico_sin_consola(monkeypatch):
    monkeypatch.delenv('CONTROLSII_CLASICO', raising=False)
    assert cli._pantalla_completa(clasico=True) is False
    monkeypatch.setenv('CONTROLSII_CLASICO', '1')
    assert cli._pantalla_completa() is False


def _barra(app):
    """Lo que enseña la barra de abajo: «tecla descripción» de cada atajo visible."""
    return ' · '.join(f'{k.key_display} {k.description}' for k in app.query('FooterKey'))


def test_flechas_en_la_barra_de_abajo(tmp_path, monkeypatch):
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause(0.2)
            assert app.focused is app.query_one('#opciones')
            barra = _barra(app)
            assert '↑ ↓ Moverse' in barra and 'Intro Abrir' in barra and 'q Salir' in barra
            app.action_ir('descargar')  # el foco pasa al botón «Descargar ahora»
            await pilot.pause(0.2)
            assert type(app.focused).__name__ == 'Button'
            assert '↑ ↓ Menú' in _barra(app)
            await pilot.press('down')  # las flechas vuelven al menú y se mueven en él
            await pilot.pause(0.1)
            assert app.focused is app.query_one('#opciones')
            assert app.query_one('#opciones').highlighted_option.id == 'comparar'
            await pilot.press('escape', 'q')
    asyncio.run(prueba())


def test_las_flechas_siguen_al_volver_a_la_ventana(tmp_path, monkeypatch):
    """Sales de la ventana y vuelves con un clic en la parte derecha: el foco sigue donde estaba (el menú, o la
    lista de temas de la ayuda) y ↑ ↓ lo mueven. Antes el clic dejaba el foco en el panel y las flechas no hacían
    nada."""
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause(0.2)
            menu, temas = app.query_one('#opciones'), app.query_one('#temas')
            for panel, lista, clic in [('inicio', menu, (80, 20)), ('ayuda', temas, (100, 20))]:
                if panel == 'ayuda':
                    app.action_ir('ayuda')
                    await pilot.pause(0.2)
                assert app.focused is lista
                antes = lista.highlighted
                app.post_message(events.AppBlur())
                await pilot.pause(0.1)
                assert app.focused is None  # así lo deja Textual al salir de la ventana
                app.post_message(events.AppFocus())  # vuelve a la ventana con un clic en el contenido
                await pilot.click(offset=clic)  # (el pilot entrega el clic directo a la pantalla)
                await pilot.pause(0.1)
                assert app.focused is lista
                await pilot.press('down')
                await pilot.pause(0.1)
                assert lista.highlighted == antes + 1
            assert menu.highlighted_option.id == 'ayuda'
            await pilot.press('escape', 'q')
    asyncio.run(prueba())


def test_un_clic_en_el_formulario_no_quita_el_foco_al_campo(tmp_path, monkeypatch):
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)
    monkeypatch.setitem(tui.FLUJOS, 'programar', lambda: tui.ui.preguntar('Algo', 'x'))

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause(0.2)
            app.action_ir('programar')
            for _ in range(100):
                await pilot.pause(0.02)
                if type(app.focused).__name__ == 'Input':
                    break
            campo = app.focused
            assert type(campo).__name__ == 'Input'
            await pilot.click(offset=(80, 2))  # en el texto del formulario
            await pilot.pause(0.1)
            assert app.focused is campo
            await pilot.press('escape')
            for _ in range(100):
                await pilot.pause(0.02)
                if app.formulario is None:
                    break
            await pilot.press('q')
    asyncio.run(prueba())


def test_cada_opcion_del_menu_tiene_su_ficha(tmp_path, monkeypatch):
    """Al bajar por el menú con ↓, la derecha enseña siempre la opción marcada, también las que son acciones."""
    _config(tmp_path)
    monkeypatch.setattr(P, 'estado', lambda: None)
    monkeypatch.setattr(cli, 'cmd_certificados', lambda a: tui.ui.texto('Lista de certificados'))
    textos = dict(m for m in tui.MENU if m[0] not in (None, '-'))

    async def prueba():
        app = tui.ControlSII()
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause(0.2)
            menu = app.query_one('#opciones')
            vistas = []
            for _ in range(len(textos)):
                await pilot.pause(0.1)
                clave = menu.highlighted_option.id
                panel = app.query_one('#paneles').current
                if clave in tui.PANELES:
                    assert panel == clave
                else:
                    assert panel == 'accion'
                    assert textos[clave] in _texto(app, '#accion-txt')
                vistas.append(clave)
                await pilot.press('down')
            assert vistas == list(textos)
            menu.highlighted = menu.get_option_index('programar')
            await pilot.pause(0.1)
            assert 'solo cuando la lances tú' in _texto(app, '#accion-txt')
            menu.highlighted = menu.get_option_index('comparar')
            await pilot.pause(0.1)
            ficha = _texto(app, '#accion-txt')
            assert '0 ficheros' in ficha and 'ninguno todavía' in ficha
            await pilot.press('escape', 'q')
    asyncio.run(prueba())


def test_ficha_con_rutas_raras():
    """Una ruta con corchetes se enseña tal cual (no es marcado) y sin configuración no falla."""
    cfg = C.nueva()
    cfg['carpeta_datos'] = r'C:\Datos [2026]\SII'
    for clave in ('comparar', 'carpeta', 'programar', 'configurar', 'salir'):
        for c in (cfg, None):
            txt = str(tui._texto(lambda: tui._ficha(clave, c, descargando=True), 100))
            assert txt.strip()
    assert r'C:\Datos [2026]\SII' in str(tui._texto(lambda: tui._ficha('carpeta', cfg), 100))
