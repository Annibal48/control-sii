"""Cruce intragrupo: empareja lo emitido entre sociedades del grupo con lo recibido. Datos inventados."""
import os
from collections import Counter
from datetime import date

import pytest
from openpyxl import load_workbook

from controlsii import cli
from controlsii import config as C
from controlsii import intragrupo as G
from sii_comun import escribir_csv, num_factura_norm
from sii_consolidado import CAB_EMI, CAB_REC

UNO, DOS, TRES, FUERA = 'B00000001', 'B00000002', 'B00000003', 'A10000022'
NOMBRES = {UNO: 'EMPRESA UNO, S.L.', DOS: 'EMPRESA DOS, S.L.', TRES: 'EMPRESA TRES, S.A.'}


def _e(tit, otra, num, fecha, base, cuota, estado='Correcta', periodo=None):
    p = periodo or fecha[:7]
    return [str(v) for v in [dict(
        ID='%s-E-%s' % (tit, num), Sociedad=NOMBRES[tit], NIF_Titular=tit, Ejercicio=p[:4], Periodo=p[5:7],
        Num_Factura=num, Num_Factura_Norm=num_factura_norm(num), Fecha_Expedicion=fecha, Contraparte_ID=otra,
        Contraparte_Nombre='x', Tipo_Factura='F1', Base_Total=base, Cuota_Repercutida=cuota,
        Total_Factura=base + cuota, Estado=estado).get(c, '') for c in CAB_EMI]]


def _r(tit, otra, num, fecha, base, cuota, isp='N', estado='Correcta'):
    return [str(v) for v in [dict(
        ID='%s-R-%s' % (tit, num), Sociedad=NOMBRES[tit], NIF_Titular=tit, Ejercicio=fecha[:4], Periodo=fecha[5:7],
        Num_Factura=num, Num_Factura_Norm=num_factura_norm(num), Fecha_Expedicion=fecha, Contraparte_ID=otra,
        Contraparte_Nombre='x', Tipo_Factura='F1', ISP=isp, Base_Total=base, Cuota_Soportada=cuota,
        Total_Factura=base + (0 if isp == 'S' else cuota), Estado=estado).get(c, '') for c in CAB_REC]]


def _datos(tmp_path, emi_extra=(), rec_extra=(), anteriores=None):
    cfg = C.nueva()
    if anteriores is not None:
        cfg['nif_anteriores'] = anteriores
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': n, 'nombre': NOMBRES[n], 'carpeta': '%d. EMPRESA' % i}
                         for i, n in enumerate((UNO, DOS, TRES), 1)]
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    cons = os.path.join(cfg['rutas']['descargas_aeat'], C.CONSOLIDADO)
    escribir_csv(os.path.join(cons, 'SII_Sociedades.csv'), C.CAB_SOCIEDADES, [
        [UNO, NOMBRES[UNO], '1', '2026/03', '', '10/04/2026', '2026/03', '', '10/04/2026'],
        [DOS, NOMBRES[DOS], '2', '2026/03', '', '10/04/2026', '2026/03', '', '10/04/2026'],
        [TRES, NOMBRES[TRES], '3', '2026/01', '', '10/04/2026', '2026/01', '', '10/04/2026']])
    emi = [
        _e(UNO, DOS, 'F-1', '2026-01-10', 100.0, 21.0),             # cuadra
        _e(UNO, DOS, 'F-2', '2026-01-15', 200.0, 42.0),             # otra cuota en la recibida
        _e(UNO, DOS, 'F-3', '2026-01-20', 50.0, 10.5),              # otra fecha en la recibida
        _e(DOS, UNO, 'A-10', '2026-02-01', 100.0, 21.0),            # la recibida lo escribe «A/0010»
        _e(UNO, TRES, 'F-4', '2026-02-10', 80.0, 16.8),             # TRES no la tiene (sus recibidas: hasta 2026/01)
        _e(UNO, DOS, 'F-5', '2026-03-01', 300.0, 0.0),              # inversión del sujeto pasivo: cuadra
        _e(UNO, DOS, 'F-6', '2026-03-02', 10.0, 2.1, estado='Anulada'),
        _e(UNO, FUERA, 'F-7', '2026-03-03', 999.0, 209.79),         # a un tercero: no entra
        _e(UNO, DOS, 'F-8', '2025-12-31', 40.0, 8.4),               # emitida en diciembre, registrada en enero
        _e(UNO, DOS, 'F-9', '2025-06-01', 1.0, 0.21),               # fuera de las fechas
    ]
    rec = [
        _r(DOS, UNO, 'F-1', '2026-01-10', 100.0, 21.0),
        _r(DOS, UNO, 'F-2', '2026-01-15', 200.0, 40.0),
        _r(DOS, UNO, 'F 3', '2026-01-21', 50.0, 10.5),
        _r(UNO, DOS, 'A/0010', '2026-02-01', 100.0, 21.0),
        _r(TRES, DOS, 'X-1', '2026-03-05', 70.0, 14.7),             # DOS no la tiene emitida
        _r(DOS, UNO, 'F-5', '2026-03-01', 300.0, 63.0, isp='S'),
        _r(DOS, UNO, 'F-8', '2026-01-02', 40.0, 8.4),
        _r(DOS, UNO, 'F-9', '2025-06-01', 1.0, 0.21),
    ]
    escribir_csv(os.path.join(cons, 'SII_Emitidas_Facturas.csv'), CAB_EMI, emi + list(emi_extra))
    escribir_csv(os.path.join(cons, 'SII_Recibidas_Facturas.csv'), CAB_REC, rec + list(rec_extra))
    C.guardar(cfg)
    return C.cargar()


OP = {'desde': date(2026, 1, 1), 'hasta': date(2026, 3, 31), 'texto_desde': '2026/01', 'texto_hasta': '2026/03'}


def test_clasifica_cada_caso(tmp_path):
    cfg = _datos(tmp_path)
    ruta, cuenta, parejas, avs = G.ejecutar_cruce(cfg, OP)
    assert cuenta == Counter({G.CUADRA: 2, G.IMPORTE: 1, G.FECHA: 2, G.NUMERO: 1, G.SOLO_E: 1, G.SOLO_R: 1})
    assert os.path.basename(ruta) == 'Cruce intragrupo 2026-01 a 2026-03.xlsx'
    wb = load_workbook(ruta)
    assert wb.sheetnames == ['Procedencia', 'Por pareja', 'Para revisar', 'Cuadran']
    ws = wb['Para revisar']
    filas = [[c.value for c in f][1:] for f in ws.iter_rows(min_row=7, max_row=ws.max_row)]
    por_num = {(f[3] or f[4]): f for f in filas}
    assert por_num['F-2'][0] == G.IMPORTE and por_num['F-2'][13] == 2.0  # 242 emitido − 240 recibido
    assert por_num['A-10'][0] == G.NUMERO and por_num['A-10'][4] == 'A/0010'
    assert por_num['F-3'][0] == G.FECHA and por_num['F-3'][4] == 'F 3'
    assert por_num['F-8'][0] == G.FECHA  # cruza de diciembre a enero y se empareja igual
    assert por_num['F-4'][0] == G.SOLO_E and 'cerradas hasta 2026/01' in por_num['F-4'][14]
    assert por_num['X-1'][0] == G.SOLO_R and 'EMPRESA DOS' in por_num['X-1'][14]
    assert 'F-6' not in por_num and 'F-7' not in por_num and 'F-9' not in por_num  # anulada, tercero, fuera de fechas
    assert ws['B7'].fill.fgColor.rgb.endswith(G.COLORES[G.IMPORTE])  # el resultado lleva su color
    cuadran = [ws_f[4].value for ws_f in wb['Cuadran'].iter_rows(min_row=7) if ws_f[1].value == G.CUADRA]
    assert sorted(cuadran) == ['F-1', 'F-5']
    proc = ' '.join(str(c.value) for f in wb['Procedencia'].iter_rows() for c in f if c.value)
    assert '1 facturas anuladas' in proc
    # por pareja: UNO → DOS lleva la diferencia de F-2 (2 € de base no; la base es igual: 0) y la de cuota
    uno_dos = next(f for f in parejas if f[0] == NOMBRES[UNO] and f[1] == NOMBRES[DOS])
    assert uno_dos[6] == 0.0 and uno_dos[9] == pytest.approx(42.0 + 21.0 + 10.5 + 0.0 + 8.4 - (21 + 40 + 10.5 + 63 + 8.4))


def test_nif_anterior_de_una_sociedad(tmp_path):
    """Una sociedad que cambió de NIF (de S.L. a S.A.): lo que otra del grupo registró con el NIF anterior es suyo."""
    viejo = 'B00000009'
    emi = [_e(UNO, DOS, 'V-1', '2026-01-12', 60.0, 12.6)]
    rec = [_r(DOS, viejo, 'V-1', '2026-01-12', 60.0, 12.6),  # DOS la registró con el NIF anterior de UNO
           _r(UNO, viejo, 'Y-1', '2026-01-13', 5.0, 1.05)]   # de su NIF anterior a sí misma: no es intragrupo
    num = lambda p: (p[1] or p[2])['num']  # noqa: E731
    sin = G.calcular(_datos(tmp_path / 'sin', emi, rec), OP)
    assert [p[0] for p in sin['pares'] if num(p) == 'V-1'] == [G.SOLO_E]  # sin saberlo, la recibida no es del grupo
    con = G.calcular(_datos(tmp_path / 'con', emi, rec, anteriores={UNO: [viejo], '_nota': 'de S.L. a S.A.'}), OP)
    assert [p[0] for p in con['pares'] if num(p) == 'V-1'] == [G.CUADRA]
    assert not any(num(p) == 'Y-1' for p in con['pares'])
    assert con['cuenta'][G.CUADRA] == sin['cuenta'][G.CUADRA] + 1 and G.SOLO_E not in con['cuenta'] - sin['cuenta']


def test_nif_anteriores_de_la_configuracion():
    assert C.nif_anteriores({}) == {} and C.nif_anteriores(None) == {}
    assert C.nif_anteriores({'nif_anteriores': {'a00000001': ['b00000001', ' B00000002 '], '_nota': ['x']}}) == {
        'B00000001': 'A00000001', 'B00000002': 'A00000001'}
    assert C.nif_anteriores({'nif_anteriores': {'A00000001': 'B00000001'}}) == {'B00000001': 'A00000001'}  # sin lista
    assert C.nif_anteriores({'nif_anteriores': ['B00000001']}) == {}  # mal escrito: no se tiene en cuenta


def test_sin_facturas_en_las_fechas(tmp_path):
    cfg = _datos(tmp_path)
    ruta, cuenta, _, _ = G.ejecutar_cruce(cfg, dict(OP, desde=date(2020, 1, 1), hasta=date(2020, 12, 31)))
    assert ruta is None and not cuenta


def test_hace_falta_mas_de_una_sociedad(tmp_path):
    cfg = _datos(tmp_path)
    cfg['sociedades'] = cfg['sociedades'][:1]
    with pytest.raises(ValueError):
        G.ejecutar_cruce(cfg, OP)


def test_comando_sin_preguntas(tmp_path):
    _datos(tmp_path)
    salida = str(tmp_path / 'intragrupo.xlsx')
    with pytest.raises(SystemExit) as e:
        cli.main(['intragrupo', '--desde', '2026', '--salida', salida])
    assert e.value.code == 0 and os.path.isfile(salida)
    with pytest.raises(SystemExit) as e:
        cli.main(['intragrupo', '--desde', '2026/13'])
    assert e.value.code == 2


def test_preguntas(tmp_path, monkeypatch):
    cfg = _datos(tmp_path)
    respuestas = iter(['2026/02', '2026/01', '2026/03'])  # hasta anterior a desde: lo vuelve a pedir
    monkeypatch.setattr(G.ui, 'preguntar', lambda pregunta, defecto=None: next(respuestas))
    op = G.preguntar(cfg)
    assert op['desde'] == date(2026, 2, 1) and op['hasta'] == date(2026, 3, 31) and op['texto_hasta'] == '2026/03'
