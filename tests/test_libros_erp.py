"""El libro de IVA tal como lo exportan los programas contables más usados en España, con facturas inventadas.

Las facturas y su SII son los de libros_erp.py; los formatos, los de formatos_erp.py (cada uno con su fuente). El cruce
tiene que dar siempre el mismo resultado, venga del programa que venga, y sin preguntar nada que el programa no pueda
saber solo.
"""
import os

import pytest

import libros_erp as B
from controlsii import comparar as CMP
from controlsii import config as C
from controlsii import cruce as X
from controlsii import libros as L
from controlsii import ui
from formatos_erp import FORMATOS

DATOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'datos')


def _leer(ruta, hoja, libro_esperado):
    fmt = L.Formato(ruta, hoja)
    assert not fmt.faltan(), 'faltan columnas: %s (cabecera %s)' % (fmt.faltan(), fmt.cabecera)
    libro = fmt.libro_detectado()
    assert libro == libro_esperado, 'libro detectado %r, esperado %r' % (libro, libro_esperado)
    if libro == 'columna':
        valores = fmt.valores_libro()
        assert None not in valores.values(), 'valores sin libro: %s' % valores
    return fmt, libro


def _cruzar(facturas, tmp_path):
    descargas = tmp_path / 'descargas'
    B.escribir_sii(str(descargas))
    emi, rec = X.cargar_sii(str(descargas))
    return X.cruzar(facturas, emi, rec, B.HOY, X.festivos_nacionales([2026, 2027]), B.D(2026, 1, 1))


def _volcar(clave, carpeta):
    formato = dict(FORMATOS[clave], _compras=B.del_libro('R'))  # SAP: las autorrepercusiones van en el repercutido
    return B.volcar(formato, str(carpeta))


@pytest.mark.parametrize('clave', sorted(FORMATOS))
def test_el_libro_se_reconoce_y_cruza_como_se_espera(clave, tmp_path):
    carpeta = tmp_path / clave
    carpeta.mkdir()
    hechos = _volcar(clave, carpeta)
    hojas = {ruta: L.hojas_con_libros(ruta) for ruta, _, _ in hechos}
    facturas = []
    for ruta, hoja, libro_esperado in hechos:
        assert hoja in hojas[ruta], 'hojas con libro de %s: %s' % (os.path.basename(ruta), hojas[ruta])
        fmt, libro = _leer(ruta, hoja, libro_esperado)
        fs, _ = L.extraer(fmt, libro, B.SOC)
        facturas += fs
    _comprobar(facturas, tmp_path)


def _comprobar(facturas, tmp_path):
    """El cruce con el SII da exactamente lo esperado, factura a factura (libros_erp.ESPERADO y SOLO_SII)."""
    facturas, _ = L.quitar_autorrepercutidas(facturas)
    res, solo, _ = _cruzar(facturas, tmp_path)
    ids = {f['num']: f['id'] for f in B.FACTURAS}
    obtenido = {ids.get(r['numero'], r['numero']): r['resultado'] for r in res}
    assert obtenido == B.ESPERADO, '\n'.join('%s: %s (esperado %s) %s' % (
        k, obtenido.get(k), B.ESPERADO.get(k), next((r['detalle'] for r in res if ids.get(r['numero'], r['numero']) == k),
                                                     '')) for k in sorted(set(obtenido) | set(B.ESPERADO))
        if obtenido.get(k) != B.ESPERADO.get(k))
    assert {ids.get(s['Num_Factura']) for s in solo} == B.SOLO_SII


def test_contasol_en_xls_antiguo(tmp_path):
    """ContaSol guarda el libro como .xls (Excel 97-2003) y se lee tal cual (con xlrd). Los dos de tests/datos son los
    del formato «contasol» guardados así con Excel."""
    import shutil
    facturas = []
    for nombre, libro in (('XD1 2026 I.V.A. Repercutido.xls', 'E'), ('XD1 2026 I.V.A. Soportado.xls', 'R')):
        ruta = str(tmp_path / nombre)
        shutil.copy(os.path.join(DATOS, nombre), ruta)
        assert L.leer_tabla(ruta)[0][1][0][4] == 'Factura'  # de verdad es un .xls: lo lee xlrd, no openpyxl
        fmt, lb = _leer(ruta, None, libro)
        fs, _ = L.extraer(fmt, lb, B.SOC)
        facturas += fs
    _comprobar(facturas, tmp_path)


@pytest.mark.parametrize('clave', sorted(FORMATOS))
def test_comparar_con_el_libro_sin_corregir_nada(clave, tmp_path, monkeypatch):
    """«Comparar con mi contabilidad» de principio a fin: la primera vez se acepta lo que propone el programa (sin
    corregir columnas ni decir qué libro es) y la siguiente, programada, se lee sin preguntar."""
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'Control SII')
    cfg['sociedades'] = [dict(B.SOC)]
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    cfg['rutas']['logs'] = str(tmp_path / 'logs')
    B.escribir_sii(cfg['rutas']['descargas_aeat'])
    carpeta = os.path.join(cfg['rutas']['libros_contables'], B.SOC['carpeta'])
    os.makedirs(carpeta)
    _volcar(clave, carpeta)

    preguntas = []

    def si_no(pregunta, defecto=True):
        preguntas.append(pregunta)
        return False if pregunta.startswith('¿Abro') else defecto

    def elegir(pregunta, opciones, defecto=1, grupos=None):
        preguntas.append(pregunta)
        return defecto - 1

    def corregir(fmt):
        raise AssertionError('ha hecho falta corregir columnas: %s' % fmt.columnas)

    monkeypatch.setattr(ui, 'si_no', si_no)
    monkeypatch.setattr(ui, 'elegir', elegir)
    monkeypatch.setattr(ui, 'preguntar', lambda *a, **k: pytest.fail('no debería pedir texto'))
    monkeypatch.setattr(CMP, '_corregir_columnas', corregir)
    monkeypatch.setattr(os, 'startfile', lambda *a, **k: None, raising=False)
    esperado = {'facturas': 16, 'ok': 11, 'importe_distinto': 1, 'pendientes_en_plazo': 2, 'fuera_de_plazo': 2,
                'solo_en_sii': 2}

    assert CMP.ejecutar(cfg, hoy=B.HOY) == 0
    assert {k: CMP.ultimo['totales'][k] for k in esperado} == esperado
    assert os.path.isfile(CMP.ultimo['excel'])
    # solo se confirma lo que propone (columnas, libro, sociedad); nada que haya que corregir
    assert set(preguntas) <= {'¿Están bien las columnas?', '¿Qué libro es?', '¿Es correcto?', '¿Abro el informe?'}, preguntas

    preguntas.clear()
    assert CMP.ejecutar(cfg, programada=True, hoy=B.HOY) == 0
    assert {k: CMP.ultimo['totales'][k] for k in esperado} == esperado
    assert preguntas == []
