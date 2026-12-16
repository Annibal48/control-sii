"""Pantalla completa (Textual): arranca, cambia de panel y enseña la descarga en su sitio (datos inventados)."""
import asyncio
import json
import os

import pytest

pytest.importorskip('textual')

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
