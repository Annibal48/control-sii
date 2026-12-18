"""Progreso de la descarga y ayuda: se pintan sin errores y dicen lo que tienen que decir."""
import io

from rich.console import Console

from controlsii import ayuda
from controlsii import cli
from controlsii import descarga as D

EVENTOS = [
    {'tipo': 'inicio', 'sociedades': 3},
    {'tipo': 'sociedad', 'i': 1, 'n': 3, 'nif': 'B1', 'nombre': 'EMPRESA UNO, S.L.', 'periodos': 4},
    {'tipo': 'fase', 'nif': 'B1', 'fase': 'censo'},
    {'tipo': 'paso', 'nif': 'B1', 'fase': 'proveedores', 'hecho': 0, 'total': 12, 'periodo': '2026/01'},
    {'tipo': 'paso', 'nif': 'B1', 'fase': 'libros', 'hecho': 2, 'total': 4, 'periodo': '2026/11', 'libro': 'E'},
    {'tipo': 'fase', 'nif': 'B1', 'fase': 'guardando'},
    {'tipo': 'fin_sociedad', 'nif': 'B1', 'estado': 'OK', 'registros': 1234, 'errores': 0, 'periodos': 4},
    {'tipo': 'sociedad', 'i': 2, 'n': 3, 'nif': 'B2', 'nombre': 'EMPRESA DOS, S.L.', 'periodos': 228},
    {'tipo': 'fase', 'nif': 'B2', 'fase': 'censo'},
    {'tipo': 'fin_sociedad', 'nif': 'B2', 'estado': 'NO ESTA EN EL SII', 'registros': 0, 'errores': 0},
    {'tipo': 'sociedad', 'i': 3, 'n': 3, 'nif': 'B3', 'nombre': 'EMPRESA TRES, S.L.', 'periodos': 2},
    {'tipo': 'fin_sociedad', 'nif': 'B3', 'estado': 'SIN CERTIFICADO', 'registros': 0, 'errores': 1},
    {'tipo': 'consolidado'},
    {'tipo': 'evento_desconocido'},
]


def _consola():
    buf = io.StringIO()
    return Console(file=buf, width=120, force_terminal=False, color_system=None), buf


def test_progreso_de_la_descarga():
    c, buf = _consola()
    with D.Progreso(c) as p:
        for e in EVENTOS:
            p.evento(e)
    texto = buf.getvalue()
    assert '✓ EMPRESA UNO, S.L.' in texto and '  4 meses · 1.234 facturas' in texto
    assert 'fuera del SII: no se descarga' in texto
    assert '✗ EMPRESA TRES, S.L.' in texto and 'sin certificado' in texto


def test_resumen_con_totales(monkeypatch):
    c, buf = _consola()
    monkeypatch.setattr(D.ui, 'consola', c)
    res = {'sociedades': [
        {'sociedad': 'UNO', 'estado': 'OK', 'periodos': [{'registros': 10}, {'registros': 5}]},
        {'sociedad': 'DOS', 'estado': 'NO ESTA EN EL SII', 'periodos': []},
        {'sociedad': 'TRES', 'estado': 'SIN CERTIFICADO', 'periodos': []}], 'duracion_segundos': 75}
    D.resumen(res, {'rutas': {'descargas_aeat': 'X'}})
    texto = buf.getvalue()
    assert '3 sociedades  ·  1 correcta  ·  1 fuera del SII  ·  1 sin certificado  ·  15 facturas' in texto
    assert 'quítala en «Volver a configurar»' in ' '.join(texto.split())


def test_ayuda_todos_los_temas(monkeypatch):
    c, buf = _consola()
    monkeypatch.setattr(ayuda.ui, 'consola', c)
    lista = ayuda.temas({'rutas': {'libros_contables': r'C:\Datos\Libros'}, 'carpeta_datos': r'C:\Datos'})
    assert len(lista) >= 7 and lista[-1][1] is None
    respuestas = iter([str(i) for i in range(1, len(lista))] + ['9x', '0'])
    monkeypatch.setattr(ayuda.ui, 'preguntar', lambda *a, **k: next(respuestas))
    assert ayuda.mostrar({'rutas': {}}) == 0
    texto = buf.getvalue()
    assert 'Solo consulta' in texto and 'fuera del SII' in texto and 'Escribe un número del 0' in texto
    assert '**' not in texto and '[[' not in texto and '`' not in texto  # las marcas de la ventana, convertidas


def test_la_ayuda_de_la_consola_sale_del_mismo_contenido():
    """Un solo contenido (ayuda.guia) para la ventana y la consola: mismos temas, en el mismo orden, con las carpetas
    de este ordenador."""
    cfg = {'rutas': {'libros_contables': r'C:\Datos\Libros'}, 'carpeta_datos': r'C:\Datos'}
    lista = ayuda.temas(cfg)
    assert [t for t, _ in lista[:-1]] == [t['titulo'] for g in ayuda.guia(cfg) for t in g['temas']]
    assert any(r'C:\Datos\Libros' in (c or '') for _, c in lista)


def test_comando_ayuda_registrado(monkeypatch):
    monkeypatch.setattr('controlsii.ayuda.mostrar', lambda cfg=None: 0)
    import pytest
    with pytest.raises(SystemExit) as e:
        cli.main(['ayuda'])
    assert e.value.code == 0
