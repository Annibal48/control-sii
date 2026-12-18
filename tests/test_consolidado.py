"""El consolidado del motor: SII_Consolidado.xlsx, que se escribe en flujo, y sus CSV. Datos inventados."""
import os

from openpyxl import load_workbook

import sii_consolidado as CONS
import sii_excel as XL
from sii_actualizar import CAB_CTL, CAB_SOC
from sii_comun import LIBRO_E, LIBRO_R, escribir_csv

A, B = 'B00000001', 'B00000002'
NOMBRES = {A: 'EMPRESA UNO, S.L.', B: 'EMPRESA DOS, S.L.'}
HOJAS = ['Léeme', 'Resumen IVA', 'Sociedades', 'Recibidas', 'Recibidas_IVA', 'Emitidas', 'Emitidas_IVA',
         'Control descargas']


def _fila(cab, **v):
    return [str(v.get(c, '')) for c in cab]


def _csvs(carpeta):
    """Los 4 CSV del consolidado: dos recibidas de A y una emitida de B, todas de 2026."""
    rec = [_fila(CONS.CAB_REC, ID=A + '-R-1', Sociedad=NOMBRES[A], NIF_Titular=A, Ejercicio='2026', Periodo='01',
                 Num_Factura='P-1', Fecha_Expedicion='2026-01-05', Fecha_Presentacion='2026-01-08 10:00:00',
                 Contraparte_ID='A10000022', Contraparte_Nombre='Suministros Ruiz S.A.', Base_Total='100.0',
                 Cuota_Soportada='21.0', Cuota_ISP='0.0', Cuota_Deducible='21.0', Total_Factura='121.0',
                 Estado='Correcta', Descripcion='=HYPERLINK("x")'),
           _fila(CONS.CAB_REC, ID=A + '-R-2', Sociedad=NOMBRES[A], NIF_Titular=A, Ejercicio='2026', Periodo='01',
                 Num_Factura='P-2', Fecha_Expedicion='2026-01-20', Contraparte_ID='DE123456789',
                 Contraparte_Nombre='Kessler GmbH', Base_Total='50.0', Cuota_Soportada='0.0', Cuota_ISP='10.5',
                 Cuota_Deducible='10.5', Total_Factura='50.0', Estado='Correcta')]
    emi = [_fila(CONS.CAB_EMI, ID=B + '-E-1', Sociedad=NOMBRES[B], NIF_Titular=B, Ejercicio='2026', Periodo='01',
                 Num_Factura='F-1', Fecha_Expedicion='2026-01-10', Contraparte_ID=A, Contraparte_Nombre=NOMBRES[A],
                 Base_Total='200.0', Cuota_Repercutida='42.0', Total_Factura='242.0', Estado='Correcta')]
    escribir_csv(os.path.join(carpeta, CONS.FICHEROS['rec']), CONS.CAB_REC, rec)
    escribir_csv(os.path.join(carpeta, CONS.FICHEROS['emi']), CONS.CAB_EMI, emi)
    escribir_csv(os.path.join(carpeta, CONS.FICHEROS['rec_iva']), CONS.CAB_REC_IVA,
                 [_fila(CONS.CAB_REC_IVA, ID=A + '-R-1', NIF_Titular=A, Tipo_IVA='21.0', Base='100.0', Cuota='21.0')])
    escribir_csv(os.path.join(carpeta, CONS.FICHEROS['emi_iva']), CONS.CAB_EMI_IVA,
                 [_fila(CONS.CAB_EMI_IVA, ID=B + '-E-1', NIF_Titular=B, Tipo_IVA='21.0', Base='200.0', Cuota='42.0')])


def _libro(tmp_path):
    carpeta = str(tmp_path / 'CONSOLIDADO')
    _csvs(carpeta)
    datos = {k: (os.path.join(carpeta, fn), CONS.CABECERAS[k]) for k, fn in CONS.FICHEROS.items()}
    socs = [[n, NOMBRES[n], '%d. X' % i, '2026/01', '', '16/02/2026', '2026/01', '', '16/02/2026']
            for i, n in enumerate((A, B), 1)]
    ctl = [[LIBRO_R, A, NOMBRES[A], '2026', '01', 'Descargado', '2', '16/02/2026', ''],
           [LIBRO_E, B, NOMBRES[B], '2026', '01', 'Descargado', '1', '16/02/2026', '']]
    ruta = str(tmp_path / 'SII_Consolidado.xlsx')
    XL.consolidado(socs, CAB_SOC, ctl, CAB_CTL, datos, '18/12/2026', 'prueba').save(ruta)
    return load_workbook(ruta)


def test_excel_consolidado_escrito_en_flujo(tmp_path):
    wb = _libro(tmp_path)
    assert wb.sheetnames == HOJAS
    assert 'Recibidas: 2 facturas / 1 líneas de IVA. Emitidas: 1 facturas' in wb['Léeme']['A2'].value
    res = wb['Resumen IVA']
    assert (res['A5'].value, res['C5'].value, res['A7'].value) == (A, '2026', 'TOTAL')
    assert res['D5'].value == '=COUNTIFS(Recibidas!$C$2:$C$3,$A5,Recibidas!$D$2:$D$3,$C5)'
    assert res['D5'].number_format == XL.ENT and res['E5'].number_format == XL.EUR and res['A7'].font.b
    ws = wb['Recibidas']
    t = ws.tables['tRecibidas']  # en un libro write_only los nombres de las columnas se ponen a mano
    assert t.ref == 'A1:AM3' and [c.name for c in t.tableColumns] == CONS.CAB_REC
    assert ws['A1'].font.b and ws['A1'].font.color.rgb == '00FFFFFF' and ws.freeze_panes == 'B2'
    cab = [c.value for c in ws[1]]
    fila = {cab[i]: c for i, c in enumerate(ws[2])}
    assert fila['ID'].value == A + '-R-1' and fila['Ejercicio'].value == 2026
    assert fila['Fecha_Expedicion'].value.day == 5 and fila['Fecha_Expedicion'].number_format == XL.FECHA
    assert fila['Base_Total'].value == 100.0 and fila['Base_Total'].number_format == XL.EUR
    assert fila['Descripcion'].value == '=HYPERLINK("x")' and fila['Descripcion'].data_type == 's'  # texto, no fórmula
    assert wb['Sociedades']['J2'].value == '=COUNTIFS(Recibidas!$C$2:$C$3,A2)'
    assert [c.name for c in wb['Control descargas'].tables['tControl'].tableColumns] == CAB_CTL


def test_si_las_facturas_no_caben_en_excel_queda_un_aviso_y_el_resumen_con_importes(tmp_path, monkeypatch):
    monkeypatch.setattr(XL, 'MAX_FILAS_EXCEL', 1)  # con 1, las dos recibidas «no caben»
    wb = _libro(tmp_path)
    assert wb.sheetnames == HOJAS
    rec = wb['Recibidas']
    assert 'no caben' in rec['A1'].value and not rec.tables and 'SII_Recibidas_Facturas.csv' in rec['A3'].value
    assert wb['Emitidas'].tables and wb['Emitidas']['A2'].value == B + '-E-1'  # la emitida sí cabe
    res = wb['Resumen IVA']
    assert 'calculados' in res['A2'].value and res['L5'].value == '=K5+G5-H5'
    assert [res.cell(5, j).value for j in range(4, 12)] == [2, 150.0, 21.0, 10.5, 31.5, 0, 0.0, 0.0]  # A, 2026
    assert [res.cell(6, j).value for j in range(4, 12)] == [0, 0.0, 0.0, 0.0, 0.0, 1, 200.0, 42.0]    # B, 2026
    assert (wb['Sociedades']['J2'].value, wb['Sociedades']['K3'].value) == (2, 1)
    leeme = [c.value for c in wb['Léeme']['A']]
    assert 'Hojas sin datos por volumen' in leeme and any(v and 'Recibidas (2 filas)' in v for v in leeme)


# ------------------------------------------------------------------ una sola reescritura al final de la descarga
def _reg(cab, nif, i, **v):
    return _fila(cab, ID='%s-%s' % (nif, i), NIF_Titular=nif, Sociedad=nif, **v)


def _base(carpeta, filas_rec, cab=None):
    """Un consolidado con esas recibidas (y los otros tres CSV vacíos)."""
    for k, fn in CONS.FICHEROS.items():
        escribir_csv(os.path.join(carpeta, fn), cab or CONS.CABECERAS[k], filas_rec if k == 'rec' else [])


def _ids(ruta):
    from sii_comun import leer_csv
    cab, filas = leer_csv(ruta)
    return cab, [f[0] for f in filas]


def _pendiente(out, nif, ids_rec):
    nuevos = {k: [] for k in CONS.FICHEROS}
    nuevos['rec'] = [_reg(CONS.CAB_REC, nif, i, Base_Total='1.0') for i in ids_rec]
    CONS.guardar_pendiente(out, nif, nuevos)


C_, D_ = 'B00000003', 'B00000004'


def test_fusionar_sustituye_cada_sociedad_en_su_sitio_y_las_nuevas_van_al_final(tmp_path):
    base, out = str(tmp_path / 'base'), str(tmp_path / 'out')
    _base(base, [_reg(CONS.CAB_REC, A, 1), _reg(CONS.CAB_REC, A, 2), _reg(CONS.CAB_REC, B, 1), _reg(CONS.CAB_REC, B, 2),
                 _reg(CONS.CAB_REC, C_, 1)])
    _pendiente(out, D_, [1])       # una sociedad que aún no estaba
    _pendiente(out, B, [3, 1])     # B vuelve con sus filas regeneradas (se ordenan por ID)
    pend = CONS.pendientes(out)
    assert list(pend) == [D_, B]
    res = CONS.fusionar(base, pend, str(tmp_path / 'nuevo'))
    cab, ids = _ids(str(tmp_path / 'nuevo' / CONS.FICHEROS['rec']))
    assert cab == CONS.CAB_REC
    assert ids == [A + '-1', A + '-2', B + '-1', B + '-3', C_ + '-1', D_ + '-1']
    assert res['rec'] == (5, 6) and res['emi'] == (0, 0)


def test_fusionar_un_consolidado_desordenado_lo_hace_en_memoria(tmp_path):
    base, out = str(tmp_path / 'base'), str(tmp_path / 'out')
    _base(base, [_reg(CONS.CAB_REC, A, 1), _reg(CONS.CAB_REC, B, 1), _reg(CONS.CAB_REC, A, 2)])  # A no va seguida
    _pendiente(out, B, [9])
    CONS.fusionar(base, CONS.pendientes(out), str(tmp_path / 'nuevo'))
    assert _ids(str(tmp_path / 'nuevo' / CONS.FICHEROS['rec']))[1] == [A + '-1', A + '-2', B + '-9']


def test_fusionar_un_consolidado_de_otra_version_lo_pasa_a_las_columnas_de_ahora(tmp_path):
    base, out = str(tmp_path / 'base'), str(tmp_path / 'out')
    antigua = [c for c in CONS.CAB_REC if c != 'Posible_Duplicado'][::-1]  # sin una columna y en otro orden
    _base(base, [_fila(antigua, ID=A + '-1', NIF_Titular=A, Num_Factura='P-1')], cab=antigua)
    _pendiente(out, B, [1])
    CONS.fusionar(base, CONS.pendientes(out), str(tmp_path / 'nuevo'))
    from sii_comun import leer_csv
    cab, filas = leer_csv(str(tmp_path / 'nuevo' / CONS.FICHEROS['rec']))
    assert cab == CONS.CAB_REC and [f[0] for f in filas] == [A + '-1', B + '-1']
    fila = dict(zip(cab, filas[0]))
    assert fila['Num_Factura'] == 'P-1' and fila['Posible_Duplicado'] == ''


def test_consolidar_reescribe_los_csv_una_vez_y_hace_el_excel(tmp_path, monkeypatch, capsys):
    import json
    from argparse import Namespace
    import sii_actualizar as SA
    base, out = str(tmp_path / 'Descargas AEAT'), str(tmp_path / 'out')
    cons = os.path.join(base, '00. CONSOLIDADO')
    _base(cons, [_reg(CONS.CAB_REC, A, 1), _reg(CONS.CAB_REC, B, 1)])
    escribir_csv(os.path.join(cons, 'SII_Sociedades.csv'), CAB_SOC,
                 [[n, NOMBRES[n], '%d. X' % i, '', '', '', '', '', ''] for i, n in enumerate((A, B), 1)])
    escribir_csv(os.path.join(base, 'SII_control_descargas.csv'), CAB_CTL,
                 [[LIBRO_R, A, NOMBRES[A], '2026', '01', 'Descargado', '1', '16/02/2026', '']])
    _pendiente(out, A, [1, 2])
    monkeypatch.setattr(SA, 'CD', SA.carpeta_consolidado(base))
    SA.cmd_consolidar(Namespace(base=base, out=out, publicar=True, hoy='2026-12-18'))
    res = json.loads(capsys.readouterr().out)
    assert res['sociedades'] == [A] and res['no_copiados'] == [] and 'error_excel' not in res
    assert res['filas']['rec'] == {'antes': 2, 'despues': 3}
    assert _ids(os.path.join(cons, CONS.FICHEROS['rec']))[1] == [A + '-1', A + '-2', B + '-1']  # publicado
    wb = load_workbook(os.path.join(cons, 'SII_Consolidado.xlsx'))
    assert [c.value for c in wb['Recibidas']['A']][1:] == [A + '-1', A + '-2', B + '-1']  # de los CSV nuevos
    assert not [n for n in os.listdir(cons) if n.startswith('~$')]
