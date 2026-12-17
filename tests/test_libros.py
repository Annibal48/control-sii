"""Lector de libros de IVA con ficheros inventados que imitan exportaciones reales de programas contables."""
import csv
from datetime import date

import openpyxl
import pytest

from conftest import cif
from controlsii import libros as L

SOC_A = {'nif': cif('B', '1111111'), 'nombre': 'ENERGIAS DEL NORTE, S.L.'}
SOC_B = {'nif': cif('B', '2222222'), 'nombre': 'COMPAÑÍA ENERGÉTICA DEL SUR, S.L.'}
CLI = cif('A', '3333333')
PROV = cif('B', '4444444')


def _xlsx(ruta, filas, titulos_arriba=0, hoja='Listado'):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = hoja
    for i in range(titulos_arriba):
        ws.append(['LIBRO REGISTRO DE FACTURAS' if i == 0 else None])
    for f in filas:
        ws.append(f)
    wb.save(ruta)
    return str(ruta)


def _csv(ruta, filas, delim=';', enc='utf-8-sig'):
    with open(ruta, 'w', encoding=enc, newline='') as fh:
        csv.writer(fh, delimiter=delim).writerows(filas)
    return str(ruta)


def test_emitidas_xlsx_con_titulos_arriba_y_fila_de_totales(tmp_path):
    ruta = _xlsx(tmp_path / 'Libro emitidas 2026.xlsx', [
        ['Fecha', 'Nº Factura', 'NIF cliente', 'Cliente', 'Base imponible', '% IVA', 'Cuota IVA', 'Total'],
        [date(2026, 1, 7), 'FV-001', CLI, 'CLIENTE UNO', 1000, 21, 210, 1210],
        [date(2026, 1, 8), 'FV-002', CLI, 'CLIENTE UNO', 500, 10, 50, 550],
        [None, 'TOTAL', None, None, 1500, None, 260, 1760],
    ], titulos_arriba=3)
    fmt = L.Formato(ruta)
    assert fmt.ifila == 3 and not fmt.faltan()
    assert fmt.libro_detectado() == 'E'  # por el nombre del fichero
    facturas, avisos = L.extraer(fmt, 'E', SOC_A)
    assert [(f['numero'], f['base'], f['cuota'], f['total']) for f in facturas] == [
        ('FV-001', 1000, 210, 1210), ('FV-002', 500, 50, 550)]
    assert all(f['nif_tit'] == SOC_A['nif'] for f in facturas)


def test_recibidas_csv_espanol_con_columnas_por_tipo_y_retencion(tmp_path):
    ruta = _csv(tmp_path / 'compras.csv', [
        ['Num. Fra.', 'F. Expedición', 'Fecha registro', 'CIF/NIF', 'Proveedor', 'Base 21%', 'Cuota 21%',
         'Base 10%', 'Cuota 10%', 'Retención IRPF', 'Total factura'],
        ['A-1', '05/01/2026', '07/01/2026', 'ES' + PROV, 'PROVEEDOR', '1.000,00', '210,00', '100,00', '10,00', '150,00', '1.170,00'],
    ], enc='cp1252')
    fmt = L.Formato(ruta)
    assert fmt.nombre_columnas('base') == '«Base 21%» + «Base 10%»'
    assert 'Retención IRPF' not in fmt.nombre_columnas('cuota')
    (f,), _ = L.extraer(fmt, 'R', SOC_A)
    assert (f['base'], f['cuota'], f['total'], f['nif']) == (1100, 220, 1170, PROV)
    assert f['fecha'] == date(2026, 1, 5) and f['f_contab'] == date(2026, 1, 7)


def test_varias_lineas_de_iva_de_una_factura_se_agrupan(tmp_path):
    ruta = _xlsx(tmp_path / 'diario.xlsx', [
        ['Tipo', 'Número', 'Fecha factura', 'NIF', 'Nombre', 'Base', 'Tipo IVA', 'IVA', 'Importe'],
        ['Venta', 'V-1', '10/02/2026', CLI, 'CLIENTE', 100, 21, 21, 132],   # total repetido en cada línea
        ['Venta', 'V-1', '10/02/2026', CLI, 'CLIENTE', 10, 10, 1, 132],
        ['Compra', 'C-9', '11/02/2026', PROV, 'PROV', 50, 21, 10.5, 60.5],
    ])
    fmt = L.Formato(ruta)
    assert fmt.libro_detectado() == 'columna'  # «Tipo» con Venta/Compra
    facturas, _ = L.extraer(fmt, 'columna', SOC_A)
    v = next(f for f in facturas if f['libro'] == 'E')
    assert (v['base'], v['cuota'], v['total'], v['lineas']) == (110, 22, 132, 2)
    assert next(f for f in facturas if f['libro'] == 'R')['total'] == 60.5


def _libro_grupo(tmp_path):
    """Como el listado de IVA de un ERP: varias sociedades, tipos de transacción propios, compras en negativo,
    importe de cuota autoliquidada aparte, sin fecha de expedición y con fila de total."""
    cab = ['Tipo Transacción', 'Codigo IVA', 'Fecha Contable', 'Subsidiaria', 'Documento', 'Entidad', 'NIF',
           'Base Imponible', 'Cuota Impuesto', 'Total Transacción', 'Importe Cuota CE']
    filas = [['Factura de venta', '21 ES', '13/10/2026', 'ENERGIAS DEL NORTE, S.L.U.', 'N-1', 'CLIENTE', CLI,
              '€1 000,00', '€210,00', '€1 210,00', '€0,00'],
             ['Nota de crédito', '21 ES', '14/10/2026', 'ENERGIAS DEL NORTE, S.L.U.', 'R-N-1', 'CLIENTE', CLI,
              '-€100,00', '-€21,00', '-€121,00', '€0,00']]
    for i in range(25):  # compras en negativo, de las dos sociedades
        soc = 'ENERGIAS DEL NORTE, S.L.U.' if i % 2 else 'C.E. DEL SUR, S.L.U.'
        filas.append(['Factura', '21 ES', '15/10/2026', soc, 'P-%d' % i, 'PROV', PROV,
                      '-€100,00', '-€21,00', '-€121,00', '€0,00'])
    filas.append(['Crédito de factura', '21 ES ISP', '16/10/2026', 'C.E. DEL SUR, S.L.U.', 'ISP-1', 'PROV UE', PROV,
                  '€500,00', '€0,00', '€500,00', '-€105,00'])
    filas.append(['Total', '', '', '', '', '', '', '€0,00', '€0,00', '€0,00', '€0,00'])
    lineas = ['EMPRESA PRINCIPAL', 'LE Modelo 303', 'oct 2026', '', '', '']
    ruta = tmp_path / 'LE octubre.csv'
    with open(ruta, 'w', encoding='utf-8-sig', newline='') as fh:
        fh.write('\n'.join(lineas) + '\n')
        csv.writer(fh).writerows([cab] + filas)
    return str(ruta)


def test_libro_de_grupo_reparte_por_sociedad_y_corrige_signo(tmp_path):
    fmt = L.Formato(_libro_grupo(tmp_path))
    assert fmt.ifila == 6 and not fmt.faltan()
    assert 'fecha' not in fmt.columnas and 'fecha_contable' in fmt.columnas
    assert 'Importe Cuota CE' not in fmt.nombre_columnas('cuota')
    assert fmt.valores_libro() == {'Factura de venta': 'E', 'Nota de crédito': None, 'Factura': None,
                                   'Crédito de factura': None}
    fmt.mapa_libro.update({'nota de credito': 'E', 'factura': 'R', 'credito de factura': 'R'})
    asig = fmt.asignar_sociedades([SOC_A, SOC_B])
    assert asig['ENERGIAS DEL NORTE, S.L.U.'][0] == SOC_A['nif']
    assert asig['C.E. DEL SUR, S.L.U.'][0] == SOC_B['nif']  # abreviatura «C.E.» y «DEL»

    fa, avisos = L.extraer(fmt, 'columna', SOC_A)
    fb, _ = L.extraer(fmt, 'columna', SOC_B)
    assert len(fa) == 2 + 12 and len(fb) == 13 + 1
    compra = next(f for f in fa if f['numero'] == 'P-1')
    assert (compra['base'], compra['cuota'], compra['total']) == (100, 21, 121)  # signo corregido
    abono = next(f for f in fa if f['numero'] == 'R-N-1')
    assert abono['total'] == -121  # las emitidas no se tocan: el abono sigue en negativo
    isp = next(f for f in fb if f['numero'] == 'ISP-1')
    assert (isp['cuota'], isp['total']) == (0, -500)  # abono de compra: en negativo tras corregir el signo
    assert compra['fecha'] == date(2026, 10, 15) and not compra['fecha_real']
    assert any('negativo' in a for a in avisos)


def test_el_formato_se_recuerda(tmp_path):
    ruta = _libro_grupo(tmp_path)
    fmt = L.Formato(ruta)
    fmt.mapa_libro.update({'nota de credito': 'E', 'factura': 'R', 'credito de factura': 'R'})
    fmt.guardar()
    otra = L.Formato(ruta)
    assert otra.conocido and None not in otra.valores_libro().values()


def test_fichero_sin_titulos_reconocibles(tmp_path):
    ruta = _csv(tmp_path / 'raro.csv', [['hola', 'adios'], ['1', '2']])
    try:
        L.Formato(ruta)
    except ValueError as e:
        assert 'títulos' in str(e)
    else:
        raise AssertionError('debería fallar')


def test_parecido_de_nombres_de_sociedad():
    socs = [SOC_A, SOC_B, {'nif': cif('B', '5555555'), 'nombre': 'BIOMASAS DEL ESTE, S.L.'}]
    assert L.sociedad_probable('BIOMASA DEL ESTE, S.L.U.', socs) == socs[2]['nif']   # singular / plural
    assert L.sociedad_probable('CIA ENERGETICA DEL SUR SL', socs) == SOC_B['nif']    # «CIA»
    assert L.sociedad_probable(SOC_A['nif'], socs) == SOC_A['nif']                     # por NIF
    assert L.sociedad_probable('OTRA EMPRESA, S.A.', socs) is None


@pytest.mark.parametrize('titulo, esperado', [
    ('N.I.F.', 'nif'), ('NºFact.', 'n fact'), ('%IVA', '% iva'), ('Base I.V.A.', 'base iva'), ('Base 21%', 'base 21 %'),
    ('Fecha de expedición de la factura', 'fecha expedicion factura'), ('Fecha\nExpedición', 'fecha expedicion'),
])
def test_titulos_de_columna_normalizados(titulo, esperado):
    assert L.norm_cab(titulo) == esperado


@pytest.mark.parametrize('texto, libro', [
    ('Factura de venta', 'E'), ('IVA soportado', 'R'), ('Invoice', 'E'), ('Credit Memo', 'E'), ('Bill', 'R'),
    ('Bill Credit', 'R'), ('Purchase Invoice', 'R'), ('Sales Invoice Book', 'E'), ('EXPEDIDAS', 'E'),
    ('RECIBIDAS_GASTOS', 'R'), ('Book of Issued and Received Invoices', None), ('Factura', None), ('1', None),
])
def test_libro_segun_el_texto(texto, libro):
    assert L.libro_de_texto(texto) == libro


def test_fechas_sin_anio_y_mes_dia_anio():
    assert L.fecha('11/26/2026', us=True) == date(2026, 11, 26)
    assert L.fecha('03/11/2026', us=True) == date(2026, 3, 11)
    assert L.fecha('21/06', sin_anio=lambda d, m: date(2026, m, d)) == date(2026, 6, 21)
    assert L.fecha("'26/11/2026") == date(2026, 11, 26)


def test_numeros_e_importes_de_netsuite_y_sap():
    assert L.sin_tipo_documento('Invoice #FV26-0101') == 'FV26-0101'
    assert L.sin_tipo_documento('Bill Credit #TV-2026/4502-R') == 'TV-2026/4502-R'
    assert L.sin_tipo_documento('FV26-0101') == 'FV26-0101'
    assert L.importe("'-262.50") == -262.5 and L.importe('1.250,00-') == -1250.0


def test_autorrepercusion_en_emitidas_se_quita():
    comun = {'nif_tit': SOC_A['nif'], 'nif': 'DE123456789', 'base': 5000.0, 'cuota': 1050.0}
    rec = dict(comun, libro='R', norm='2026IE0077', numero_alt='5100000003')
    emi = dict(comun, libro='E', norm='5100000003', numero_alt='2026-IE-0077')
    venta = dict(comun, libro='E', norm='FV260101', numero_alt='', nif=CLI)
    quedan, quitadas = L.quitar_autorrepercutidas([rec, emi, venta])
    assert quedan == [rec, venta] and quitadas == {SOC_A['nif']: 1}
