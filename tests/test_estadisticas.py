"""Estadísticas según el SII con un consolidado inventado de dos sociedades (los importes esperados, calculados a mano)."""
import json
import os
import random
from datetime import date, timedelta

from conftest import cif
from controlsii import config as C
from controlsii import estadisticas as S
from controlsii.ventana import api as A
from sii_comun import dias_habiles, escribir_csv

SOC_A = cif('B', '0010002')
SOC_B = cif('B', '0010003')
NOMBRES = {SOC_A: 'Arbea Logística, S.L.', SOC_B: 'Arbea Distribución, S.L.'}
C1, C2, C3 = cif('A', '0020001'), cif('B', '0020002'), cif('B', '0020005')
P1, P2 = cif('A', '0020011'), 'DE123456789'
FEST = [date(2026, 12, 8)]  # la Inmaculada, martes


def _fila(cab, **v):
    return [str(v.get(c, '')) for c in cab]


def _consolidado(carpeta):
    from sii_consolidado import CAB_EMI, CAB_REC

    def emi(nif, per, num, fexp, pres, contra, base, cuota, recargo=0.0, estado='Correcta', cuadre=''):
        return _fila(CAB_EMI, NIF_Titular=nif, Sociedad=NOMBRES[nif], Ejercicio=per[:4], Periodo=per[5:], Num_Factura=num,
                     Fecha_Expedicion=fexp, Fecha_Presentacion=pres, Contraparte_ID=contra[0], Contraparte_Nombre=contra[1],
                     Base_Total=base, Cuota_Repercutida=cuota, Cuota_Recargo=recargo, Total_Factura=base + cuota + recargo,
                     Estado=estado, Estado_Cuadre=cuadre)

    def rec(nif, per, num, freg, pres, contra, base, cuota, isp=0.0, estado='Correcta', cuadre=''):
        return _fila(CAB_REC, NIF_Titular=nif, Sociedad=NOMBRES[nif], Ejercicio=per[:4], Periodo=per[5:], Num_Factura=num,
                     Fecha_Expedicion=freg, Fecha_Registro_Contable=freg, Fecha_Presentacion=pres, Contraparte_ID=contra[0],
                     Contraparte_Nombre=contra[1], Base_Total=base, Cuota_Soportada=cuota, Cuota_ISP=isp,
                     Cuota_Deducible=cuota + isp, Total_Factura=base + cuota, Estado=estado, Estado_Cuadre=cuadre)

    emitidas = [
        emi(SOC_A, '2026/11', 'E1', '2026-11-03', '2026-11-05', (C1, 'Hiper Ribera, S.A.'), 1000.0, 210.0,
            cuadre='Contrastada'),                                                     # 2 días hábiles: en plazo
        emi(SOC_A, '2026/11', 'E2', '2026-11-10', '2026-11-20', (C2, 'Comercial Valdivia, S.L.'), 2000.0, 420.0,
            cuadre='No contrastada'),                                                  # 8 días hábiles: fuera
        emi(SOC_A, '2026/12', 'E3', '2026-12-04', '2026-12-10', (C3, 'Ferretería Lozoya'), 400.0, 84.0, 20.8,
            estado='AceptadaConErrores'),                                              # 3 (el 8 es festivo): en plazo
        emi(SOC_A, '2026/12', 'E4', '2026-12-11', '2026-12-30', (C1, 'Hiper Ribera, S.A.'), 999.0, 209.79,
            estado='Anulada'),                                                         # anulada: no cuenta
        emi(SOC_B, '2026/11', 'B1', '2026-11-02', '2026-11-03', (SOC_A, 'Arbea Logística, S.L.'), 500.0, 105.0,
            cuadre='Contrastada'),                                                     # a otra del grupo
    ]
    recibidas = [
        rec(SOC_A, '2026/11', 'R1', '2026-11-04', '2026-11-06', (P1, 'Transportes Valdemar, S.A.'), 1500.0, 315.0,
            cuadre='Contrastada'),                                                     # 2 días hábiles: en plazo
        rec(SOC_A, '2026/11', 'R2', '2026-11-12', '2026-11-20', (P2, 'Kessler GmbH'), 5000.0, 0.0, isp=1050.0,
            cuadre='No contrastable'),                                                 # 6 días hábiles: fuera
        rec(SOC_A, '2026/11', 'R3', '2026-11-27', '2026-12-16', (P1, 'Transportes Valdemar, S.A.'), 300.0, 63.0,
            cuadre='No contrastada'),                                                  # 12 y tras el día 15: fuera
    ]
    escribir_csv(os.path.join(carpeta, 'SII_Emitidas_Facturas.csv'), CAB_EMI, emitidas)
    escribir_csv(os.path.join(carpeta, 'SII_Recibidas_Facturas.csv'), CAB_REC, recibidas)
    escribir_csv(os.path.join(carpeta, 'SII_Sociedades.csv'), C.CAB_SOCIEDADES,
                 [[SOC_A, NOMBRES[SOC_A], '1', '2026/12', '', '', '2026/12', '', ''],
                  [SOC_B, NOMBRES[SOC_B], '2', '2026/12', '', '', '2026/12', '', '']])
    return carpeta


def _calcular(tmp_path, nif=SOC_A):
    carpeta = _consolidado(str(tmp_path))
    return S.calcular(S.facturas(carpeta, 'emitidas'), S.facturas(carpeta, 'recibidas'), date(2026, 11, 1),
                      date(2026, 12, 31), nif=nif, sociedades=NOMBRES, festivos=FEST)


def test_iva_por_mes_segun_el_sii(tmp_path):
    iva = _calcular(tmp_path)['iva']
    nov, dic = iva['meses']
    assert nov == {'periodo': '2026/11', 'repercutido': 630.0, 'recargo': 0.0, 'autoliquidado': 1050.0,
                   'deducible': 1428.0, 'devengado': 1680.0, 'resultado': 252.0}
    assert (dic['repercutido'], dic['recargo'], dic['devengado'], dic['deducible'], dic['resultado']) == \
        (84.0, 20.8, 104.8, 0.0, 104.8)  # la anulada no suma
    assert (iva['total']['devengado'], iva['total']['deducible'], iva['total']['resultado']) == (1784.8, 1428.0, 356.8)
    assert iva['sociedades'] == []  # con una sociedad elegida no hace falta el desglose
    assert iva['grafico']['unidad'] == 'mes' and [p['etiqueta'] for p in iva['grafico']['puntos']] == ['nov', 'dic']


def test_iva_de_todas_las_sociedades(tmp_path):
    iva = _calcular(tmp_path, nif=None)['iva']
    assert iva['meses'][0]['repercutido'] == 735.0 and iva['total']['resultado'] == 461.8
    assert [(s['nombre'], s['resultado']) for s in iva['sociedades']] == [
        ('Arbea Distribución, S.L.', 105.0), ('Arbea Logística, S.L.', 356.8)]


def test_plazos_de_envio_y_posible_sancion(tmp_path):
    p = _calcular(tmp_path)['plazos']
    assert p['emitidas'] == {'facturas': 3, 'sin_fecha': 0, 'fuera': 1, 'en_plazo': 2, 'pct_en_plazo': 66.7,
                             'importe_fuera': 2420.0}
    assert p['recibidas'] == {'facturas': 3, 'sin_fecha': 0, 'fuera': 2, 'en_plazo': 1, 'pct_en_plazo': 33.3,
                              'importe_fuera': 5363.0}
    assert p['meses'][0] == {'periodo': '2026/11', 'emitidas': [2, 1], 'recibidas': [3, 2]}
    # 0,5 % de 7.783 € son 38,92 €: se aplica el mínimo trimestral de 300 €
    assert p['sancion'] == {'total': 300.0, 'trimestres': [
        {'nif': SOC_A, 'sociedad': 'Arbea Logística, S.L.', 'trimestre': '2026 4T', 'facturas': 3, 'importe': 7783.0,
         'sancion': 300.0}], 'sociedades': [
        {'nif': SOC_A, 'sociedad': 'Arbea Logística, S.L.', 'trimestres': ['2026 4T'], 'facturas': 3, 'importe': 7783.0,
         'sancion': 300.0}]}
    assert [(x['num'], x['dias'], x['motivo']) for x in p['peores']] == [
        ('R3', 12, 'desde el registro contable'), ('E2', 8, 'desde la expedición'), ('R2', 6, 'desde el registro contable')]
    assert p['peores'][0]['fecha'] == '27/11/2026' and p['peores'][0]['presentacion'] == '16/12/2026'
    assert p['sociedades'] == [{'nif': SOC_A, 'nombre': 'Arbea Logística, S.L.', 'facturas': 6, 'fuera': 3,
                                'pct_en_plazo': 50.0}]
    todas = _calcular(tmp_path, nif=None)['plazos']['sociedades']  # la que peor va, primero
    assert [(x['nombre'], x['pct_en_plazo']) for x in todas] == [('Arbea Logística, S.L.', 50.0),
                                                                ('Arbea Distribución, S.L.', 100.0)]


def test_plazo_de_2017_y_dia_15_del_mes_siguiente():
    r17 = {'presentacion': date(2017, 7, 11), 'registro': date(2017, 7, 3), 'periodo': date(2017, 7, 1)}
    assert S.retraso('recibidas', r17, []) == (False, 6, 'desde el registro contable')  # en 2017 eran 8 días
    tarde = {'presentacion': date(2026, 12, 16), 'registro': date(2026, 12, 14), 'periodo': date(2026, 11, 1)}
    assert S.retraso('recibidas', tarde, []) == (True, 2, 'después del día 15 del mes siguiente')
    sin_registro = {'presentacion': date(2026, 12, 10), 'registro': None, 'periodo': date(2026, 11, 1)}
    assert S.retraso('recibidas', sin_registro, []) == (False, None, 'desde el registro contable')
    assert S.retraso('emitidas', {'presentacion': None, 'expedicion': date(2026, 1, 1)}, []) is None


def test_dias_habiles_igual_que_el_motor():
    from controlsii import cruce
    fest = cruce.festivos_nacionales(range(2024, 2028))
    orden = sorted(f for f in fest if f.weekday() < 5)
    rnd = random.Random(7)
    for _ in range(300):
        a = date(2024, 1, 1) + timedelta(days=rnd.randint(0, 1000))
        b = a + timedelta(days=rnd.randint(-5, 120))
        assert S.habiles(a, b, orden) == dias_habiles(a, b, fest), (a, b)


def test_clientes_y_proveedores_principales(tmp_path):
    c = _calcular(tmp_path)['contrapartes']
    assert c['clientes']['total'] == 3400.0 and c['clientes']['contrapartes'] == 3
    assert [(x['nombre'], x['base'], x['pct']) for x in c['clientes']['filas']] == [
        ('Comercial Valdivia, S.L.', 2000.0, 58.8), ('Hiper Ribera, S.A.', 1000.0, 29.4), ('Ferretería Lozoya', 400.0, 11.8)]
    assert [(x['nombre'], x['facturas'], x['base'], x['pct']) for x in c['proveedores']['filas']] == [
        ('Kessler GmbH', 1, 5000.0, 73.5), ('Transportes Valdemar, S.A.', 2, 1800.0, 26.5)]
    todas = _calcular(tmp_path, nif=None)['contrapartes']['clientes']['filas']
    assert next(x for x in todas if x['nombre'] == 'Arbea Logística, S.L.')['grupo'] is True  # cliente del grupo


def test_estado_en_la_aeat_y_cuadre(tmp_path):
    e = _calcular(tmp_path)['estado']
    assert [(x['estado'], x['facturas']) for x in e['emitidas']] == [
        ('Correctas', 2), ('Aceptadas con errores', 1), ('Anuladas', 1)]
    assert [(x['estado'], x['facturas']) for x in e['recibidas']] == [
        ('Correctas', 3), ('Aceptadas con errores', 0), ('Anuladas', 0)]
    assert [(x['cuadre'], x['facturas']) for x in e['cuadre']['emitidas']] == [
        ('Contrastada', 1), ('Parcialmente contrastada', 0), ('No contrastada', 1), ('Sin dato', 1)]
    assert [(x['cuadre'], x['facturas']) for x in e['cuadre']['recibidas']] == [
        ('Contrastada', 1), ('Parcialmente contrastada', 0), ('No contrastada', 1), ('No contrastable', 1)]


def test_la_ventana_da_las_estadisticas(tmp_path):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': n, 'nombre': NOMBRES[n], 'carpeta': '%d. X' % i} for i, n in enumerate((SOC_A, SOC_B), 1)]
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    _consolidado(os.path.join(cfg['rutas']['descargas_aeat'], C.CONSOLIDADO))
    C.guardar(cfg)
    r = A.Api().estadisticas({'desde': '2026/11', 'hasta': '2026/12'})
    assert r['ok'] and (r['desde'], r['hasta']) == ('2026/11', '2026/12')
    assert r['facturas'] == {'emitidas': 5, 'recibidas': 3} and r['iva']['total']['resultado'] == 461.8
    json.dumps(r)  # pasa a la ventana como JSON
    assert A.Api().estadisticas({'nif': SOC_B, 'desde': '2026/11', 'hasta': '2026/12'})['facturas'] == {
        'emitidas': 1, 'recibidas': 0}
    assert A.Api().estadisticas({'desde': '2026/13', 'hasta': '2026'})['ok'] is False
