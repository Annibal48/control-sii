"""Excel por periodos: filtra lo descargado (CSV del consolidado) y escribe el Excel con su procedencia. Datos inventados."""
import os
from datetime import date

import pytest
from openpyxl import load_workbook

from controlsii import cli
from controlsii import config as C
from controlsii import extraer as X
from sii_comun import escribir_csv
from sii_consolidado import CAB_EMI, CAB_EMI_IVA, CAB_REC, CAB_REC_IVA

UNO, DOS = 'B00000001', 'B00000002'


def _fila(cab, **v):
    return [str(v.get(c, '')) for c in cab]


def _datos(tmp_path, cerrado='2026/03'):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': UNO, 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '1. EMPRESA UNO'},
                         {'nif': DOS, 'nombre': 'EMPRESA DOS, S.L.', 'carpeta': '2. EMPRESA DOS'}]
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    cons = os.path.join(cfg['rutas']['descargas_aeat'], C.CONSOLIDADO)
    escribir_csv(os.path.join(cons, 'SII_Sociedades.csv'), C.CAB_SOCIEDADES, [
        [UNO, 'EMPRESA UNO, S.L.', '1. EMPRESA UNO', cerrado, '2026/04', '10/04/2026', cerrado, '2026/04', '10/04/2026'],
        [DOS, 'EMPRESA DOS, S.L.', '2. EMPRESA DOS', '2026/03', '2026/04', '10/04/2026', '2026/03', '2026/04', '10/04/2026']])
    emi = [
        _fila(CAB_EMI, ID=UNO + '-E-1', Sociedad='EMPRESA UNO, S.L.', NIF_Titular=UNO, Ejercicio='2026', Periodo='01',
              Num_Factura='F-1', Fecha_Expedicion='2026-01-10', Fecha_Presentacion='2026-01-12 10:00:00',
              Contraparte_ID='A10000022', Contraparte_Nombre='Suministros Ruiz S.A.', Base_Total='100.0',
              Cuota_Repercutida='21.0', Total_Factura='121.0', Estado='Correcta', Descripcion='=HYPERLINK("x")'),
        _fila(CAB_EMI, ID=UNO + '-E-2', Sociedad='EMPRESA UNO, S.L.', NIF_Titular=UNO, Ejercicio='2026', Periodo='03',
              Num_Factura='F-2', Fecha_Expedicion='2026-02-27', Fecha_Presentacion='2026-03-05 09:00:00',
              Contraparte_ID='B10000033', Contraparte_Nombre='Asesoría Lumen S.L.P.', Base_Total='200.0',
              Cuota_Repercutida='42.0', Total_Factura='242.0', Estado='Correcta'),
        _fila(CAB_EMI, ID=UNO + '-E-3', Sociedad='EMPRESA UNO, S.L.', NIF_Titular=UNO, Ejercicio='2026', Periodo='04',
              Num_Factura='F-3', Fecha_Expedicion='2026-04-02', Fecha_Presentacion='2026-04-03 09:00:00',
              Contraparte_ID='A10000022', Contraparte_Nombre='Suministros Ruiz S.A.', Base_Total='50.0',
              Cuota_Repercutida='10.5', Total_Factura='60.5', Estado='Correcta'),
        _fila(CAB_EMI, ID=DOS + '-E-1', Sociedad='EMPRESA DOS, S.L.', NIF_Titular=DOS, Ejercicio='2025', Periodo='0A',
              Num_Factura='D-9', Fecha_Expedicion='2025-12-20', Fecha_Presentacion='2026-01-20 09:00:00',
              Contraparte_ID='B10000044', Contraparte_Nombre='Talleres Olivar S.L.', Base_Total='300.0',
              Cuota_Repercutida='63.0', Total_Factura='363.0', Estado='Correcta'),
    ]
    rec = [
        _fila(CAB_REC, ID=DOS + '-R-1', Sociedad='EMPRESA DOS, S.L.', NIF_Titular=DOS, Ejercicio='2026', Periodo='02',
              Num_Factura='A/1', Fecha_Expedicion='2026-02-01', Fecha_Registro_Contable='2026-02-03',
              Fecha_Presentacion='2026-02-10 09:00:00', Contraparte_ID='A10000022',
              Contraparte_Nombre='SUMINISTROS RUIZ, S.A.', Base_Total='1000.0', Cuota_Soportada='210.0',
              Cuota_Deducible='210.0', Total_Factura='1210.0', Estado='Correcta'),
    ]
    escribir_csv(os.path.join(cons, 'SII_Emitidas_Facturas.csv'), CAB_EMI, emi)
    escribir_csv(os.path.join(cons, 'SII_Recibidas_Facturas.csv'), CAB_REC, rec)
    escribir_csv(os.path.join(cons, 'SII_Emitidas_Lineas_IVA.csv'), CAB_EMI_IVA, [
        _fila(CAB_EMI_IVA, ID=UNO + '-E-1', Sociedad='EMPRESA UNO, S.L.', Num_Factura='F-1', Tipo_IVA='21.0',
              Base='100.0', Cuota='21.0'),
        _fila(CAB_EMI_IVA, ID=UNO + '-E-3', Sociedad='EMPRESA UNO, S.L.', Num_Factura='F-3', Tipo_IVA='21.0',
              Base='50.0', Cuota='10.5')])
    escribir_csv(os.path.join(cons, 'SII_Recibidas_Lineas_IVA.csv'), CAB_REC_IVA, [])
    C.guardar(cfg)
    return C.cargar()


def _op(**k):
    op = {'nifs': None, 'libros': 'ambos', 'por': 'periodo', 'desde': date(2026, 1, 1), 'hasta': date(2026, 3, 31),
          'texto_desde': '2026/01', 'texto_hasta': '2026/03', 'contraparte': '', 'desglose': False}
    op.update(k)
    return op


def test_limites():
    assert X.limite('2026/03') == date(2026, 3, 1) and X.limite('2026/3', True) == date(2026, 3, 31)
    assert X.limite('2026-02', True) == date(2026, 2, 28)
    assert X.limite('15/03/2026') == date(2026, 3, 15)
    assert X.limite('2026') == date(2026, 1, 1) and X.limite('2026', True) == date(2026, 12, 31)
    for malo in ('2026/13', '31/02/2026', 'marzo', '', '26/03'):
        with pytest.raises(ValueError):
            X.limite(malo)


def test_excel_por_periodo(tmp_path):
    cfg = _datos(tmp_path, cerrado='2026/02')
    ruta, res, avs = X.extraer(cfg, _op())
    assert res['emitidas']['n'] == 2 and res['recibidas']['n'] == 1  # abril y el periodo anual de 2025 quedan fuera
    assert res['emitidas']['base'] == 300.0
    assert os.path.basename(ruta) == 'Facturas SII 2026-01 a 2026-03 (periodo).xlsx'
    assert any('EMPRESA UNO' in a and 'cerradas hasta 2026/02' in a for a in avs)  # marzo aún sin cerrar
    wb = load_workbook(ruta)
    assert wb.sheetnames == ['Procedencia', 'Resumen', 'Emitidas', 'Recibidas']
    proc = '\n'.join(str(c.value) for fila in wb['Procedencia'].iter_rows() for c in fila if c.value is not None)
    assert 'Periodo de liquidación' in proc and 'cerradas hasta 2026/02' in proc and '10/04/2026' in proc
    ws = wb['Emitidas']
    cab = [c.value for c in ws[6]]
    fila = {cab[i]: c for i, c in enumerate(ws[7])}
    assert fila['Nº factura'].value == 'F-1'
    assert fila['Fecha expedición'].value.date() == date(2026, 1, 10)
    assert fila['Base imponible'].value == 100.0
    assert fila['Descripción'].value == '=HYPERLINK("x")' and fila['Descripción'].data_type == 's'  # texto, no fórmula
    assert str(ws.cell(9, cab.index('Base imponible') + 1).value).startswith('=SUBTOTAL(9,')  # fila de total
    assert ws.max_row == 9


def test_filtros(tmp_path):
    cfg = _datos(tmp_path)
    # por fecha de expedición: F-2 (expedida en febrero, declarada en marzo) entra en enero-febrero
    _, res, avs = X.extraer(cfg, _op(por='expedicion', hasta=date(2026, 2, 28), texto_hasta='2026/02',
                                     libros='emitidas'))
    assert res == {'emitidas': {'n': 2, 'base': 300.0, 'cuota': 63.0, 'total': 363.0}}
    assert any('periodo posterior' in a for a in avs)
    assert any('EMPRESA DOS' in a and 'ninguna factura en lo pedido' in a for a in avs)
    # el periodo anual (0A) cuenta como diciembre
    _, res, _ = X.extraer(cfg, _op(desde=date(2025, 12, 1), hasta=date(2025, 12, 31), libros='emitidas'))
    assert res['emitidas']['n'] == 1
    # un proveedor por parte del nombre, sin mayúsculas ni acentos ni signos
    _, res, _ = X.extraer(cfg, _op(contraparte='suministros ruiz'))
    assert res['emitidas']['n'] == 1 and res['recibidas']['n'] == 1
    _, res, _ = X.extraer(cfg, _op(contraparte='A10000022', nifs=[DOS]))
    assert res['emitidas']['n'] == 0 and res['recibidas']['n'] == 1


def test_desglose_solo_de_las_facturas_elegidas(tmp_path):
    cfg = _datos(tmp_path)
    ruta, _, _ = X.extraer(cfg, _op(libros='emitidas', desglose=True))
    wb = load_workbook(ruta)
    assert wb.sheetnames == ['Procedencia', 'Resumen', 'Emitidas', 'Emitidas IVA']
    ws = wb['Emitidas IVA']
    assert ws.cell(7, 3).value == 'F-1' and ws.max_row == 8  # F-3 (abril) no; una línea y el total


def test_si_el_excel_esta_abierto_se_guarda_con_la_hora(tmp_path, monkeypatch):
    cfg = _datos(tmp_path)
    destino = X.ruta_por_defecto(cfg, _op())
    real = os.replace

    def abierto(a, b):  # el Excel de ese nombre está abierto: Windows no deja sustituirlo
        if os.path.normcase(b) == os.path.normcase(destino):
            raise PermissionError('abierto en Excel')
        return real(a, b)
    monkeypatch.setattr(os, 'replace', abierto)
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    ruta, _, _ = X.extraer(cfg, _op())  # el libro se escribe en flujo y solo se puede guardar una vez
    assert ruta != destino and os.path.basename(ruta).startswith('Facturas SII 2026-01 a 2026-03 (periodo) ')
    assert load_workbook(ruta).sheetnames == ['Procedencia', 'Resumen', 'Emitidas', 'Recibidas']
    assert not [n for n in os.listdir(os.path.dirname(ruta)) if n.startswith('~$')]  # no queda el temporal


def test_si_los_datos_cambian_mientras_se_hace_no_deja_excel(tmp_path, monkeypatch):
    cfg = _datos(tmp_path)
    vistas = []

    def firma(ruta):  # las dos primeras miradas (antes de leer) y las de después no coinciden
        vistas.append(ruta)
        return len(vistas) > 2
    monkeypatch.setattr(X, 'firma', firma)
    with pytest.raises(ValueError, match='han cambiado'):
        X.extraer(cfg, _op())
    assert not os.listdir(cfg['rutas']['informes'])


def test_sin_facturas_no_escribe_nada(tmp_path):
    cfg = _datos(tmp_path)
    ruta, res, _ = X.extraer(cfg, _op(desde=date(2020, 1, 1), hasta=date(2020, 1, 31)))
    assert ruta is None and all(v['n'] == 0 for v in res.values())
    assert not os.listdir(cfg['rutas']['informes'])


def test_sin_descargas(tmp_path):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'vacia')
    cfg['rutas']['descargas_aeat'] = str(tmp_path / 'vacia')
    with pytest.raises(X.SinDatos):
        X.extraer(cfg, _op())


def test_comando_sin_preguntas(tmp_path):
    _datos(tmp_path)
    salida = str(tmp_path / 'auditoria.xlsx')
    with pytest.raises(SystemExit) as e:
        cli.main(['extraer', '--desde', '2026/01', '--hasta', '2026/03', '--por', 'presentacion', '--libros',
                  'recibidas', '--salida', salida])
    assert e.value.code == 0 and load_workbook(salida).sheetnames == ['Procedencia', 'Resumen', 'Recibidas']
    with pytest.raises(SystemExit) as e:
        cli.main(['extraer', '--desde', '2026/01', '--nif', 'B99999999'])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        cli.main(['extraer', '--desde', '2026/03', '--hasta', '2026/01'])
    assert e.value.code == 2


def test_preguntas(tmp_path, monkeypatch):
    cfg = _datos(tmp_path)
    respuestas = iter(['2026/13', '2026/02', '2026/01', '2026/03', 'lumen'])  # un mes mal, hasta < desde
    monkeypatch.setattr(X.ui, 'elegir_varios', lambda *a, **k: [0])
    monkeypatch.setattr(X.ui, 'elegir', lambda pregunta, opciones, defecto=1, **k: 0 if 'libros' in pregunta else 1)
    monkeypatch.setattr(X.ui, 'preguntar', lambda pregunta, defecto=None: next(respuestas))
    monkeypatch.setattr(X.ui, 'si_no', lambda pregunta, defecto=True: False)
    op = X.preguntar(cfg)
    assert op['nifs'] == [UNO] and op['libros'] == 'ambos' and op['por'] == 'expedicion'
    assert op['desde'] == date(2026, 2, 1) and op['hasta'] == date(2026, 3, 31) and op['contraparte'] == 'lumen'
    assert op['texto_desde'] == '2026/02'


def test_aviso_de_datos_sin_meses_cerrados(tmp_path):
    """Una sociedad con facturas descargadas pero sin ningún mes cerrado en el control: no se dice que no hay datos."""
    cfg = _datos(tmp_path, cerrado='')
    _, _, avs = X.extraer(cfg, _op(nifs=[UNO], libros='emitidas'))
    assert any('EMPRESA UNO' in a and 'ningún mes consta como cerrado' in a for a in avs)
    assert not any('no hay emitidas descargadas' in a for a in avs)


def test_importes_en_la_consola():
    assert cli._eur(236904894.02) == '236.904.894,02 €' and cli._eur(0) == '0,00 €'
