"""El libro Excel de cada sociedad (SII_<X>_Libros_Registro.xlsx), con facturas inventadas en el formato de la AEAT."""
import os
import re
import zipfile
from datetime import date, datetime, timedelta

import openpyxl

import sii_excel as XL
from sii_comun import LIBRO_E, LIBRO_R, festivos_nacionales

ASSETS = os.path.join(os.path.dirname(os.path.abspath(XL.__file__)), 'assets')
NIF = 'B00100014'
FORMULA = '=HYPERLINK("http://ejemplo.invalid/x","Pulsa aquí")'
ORDEN = ['Conclusiones', 'Control descargas', 'IVA neto', 'Resumen Recibidas', 'Recibidas (con info)',
         'Análisis recibidas', 'Facturas UE', 'Resumen Emitidas', 'Emitidas (con info)', 'Análisis emitidas',
         'Incidencias', 'Festivos', 'Facturas Recibidas', 'Facturas Emitidas']
GRANDES = ('Facturas Recibidas', 'Facturas Emitidas', 'Recibidas (con info)', 'Emitidas (con info)')


def _cabecera(libro):
    with open(os.path.join(ASSETS, 'cabecera_%s.txt' % libro), encoding='utf-8') as f:
        return [x.rstrip('\n') for x in f if x.strip()]


def _fila(cab, datos):
    ix = {c: i for i, c in enumerate(cab)}
    f = [''] * len(cab)
    for k, v in datos.items():
        f[ix[k]] = str(v)
    return f


def _fechas(k):
    """Fechas de la factura k; una de cada cuatro se presenta tarde (para que haya incidencias)."""
    y, m = 2024 + k % 3, 1 + k % 12
    expedicion = date(y, m, 1 + k % 28)
    registro = expedicion + timedelta(days=k % 5)
    presentacion = datetime(registro.year, registro.month, registro.day, 10, 30) + timedelta(days=(0, 1, 2, 12)[k % 4])
    return y, m, expedicion, registro, presentacion


def _importe(x):
    return ('%.2f' % x).replace('.', ',')


def _recibida(cab, k):
    y, m, exp, reg, pres = _fechas(k)
    base = 100 + k * 3.5
    d = {'Nº Serie + Nº Factura': 'P%d/%04d' % (y, k), 'Ejercicio': y, 'Periodo': '%02d' % m,
         'Fecha Registro Contable': reg.strftime('%d-%m-%Y'), 'Fecha Expedición': exp.strftime('%d-%m-%Y'),
         'Fecha Presentación': pres.strftime('%d-%m-%Y %H:%M:%S'), 'NIF Titular': NIF,
         'Tipo de factura': 'R1' if k % 17 == 0 else 'F1', 'Estado': 'Correcta', 'Estado Cuadre': 'Cuadrada',
         'Clave de Régimen Especial': '01', 'Descripción Operación': 'Compra %d' % k}
    if k % 9 == 0:  # de otro país de la UE: inversión del sujeto pasivo
        d.update({'Tipo de Identificación Emisor': '02', 'Identificador Emisor': 'DE%09d' % (k % 5),
                  'Código País Emisor': 'DE', 'Nombre o Razón Social Factura Emisor': 'Lieferant %d GmbH' % (k % 5),
                  '(ISP) Tipo Impositivo(%) 1': 21, '(ISP) Base Imponible 1': _importe(base),
                  '(ISP) Cuota Soportada 1': _importe(base * 0.21), 'Cuota Deducible': _importe(base * 0.21),
                  'Clave de Régimen Especial': '09'})
    else:
        d.update({'NIF Emisor': 'B00%06d' % (k % 20), 'Nombre o Razón Social Factura Emisor': 'Proveedor %d, S.L.' % (k % 20),
                  '(NO ISP) Tipo Impositivo 1': 21, '(NO ISP) Base Imponible 1': _importe(base),
                  '(NO ISP) Cuota Soportada 1': _importe(base * 0.21), 'Cuota Deducible': _importe(base * 0.21)})
    return _fila(cab, d)


def _emitida(cab, k):
    y, m, exp, _, pres = _fechas(k + 1)
    base = 250 + k * 7.25
    return _fila(cab, {
        'Nº Serie + Nº Factura': 'F%d-%04d' % (y, k), 'Ejercicio': y, 'Periodo': '%02d' % m,
        'Fecha Expedición': exp.strftime('%d-%m-%Y'), 'Fecha Presentación': pres.strftime('%d-%m-%Y %H:%M:%S'),
        'NIF Destinatario': 'A00%06d' % (k % 15), 'Nombre o Razón Social Destinatario': 'Cliente %d, S.A.' % (k % 15),
        'NIF Emisor': NIF, 'Tipo de factura': 'F1', 'Estado': 'Correcta', 'Estado Cuadre': 'Cuadrada',
        'Clave de Régimen Especial': '01', '(Factura) Tipo No Exenta': 'S1', '(Factura) Tipo Impositivo 1': 21,
        '(Factura) Base Imponible 1': _importe(base), '(Factura) Cuota Repercutida 1': _importe(base * 0.21),
        'Descripción Operación': 'Venta %d' % k})


def _libro(nr, ne, retocar=None):
    cab_r, cab_e = _cabecera('recibidas'), _cabecera('emitidas')
    filas_r = [_recibida(cab_r, k) for k in range(nr)]
    filas_e = [_emitida(cab_e, k) for k in range(ne)]
    if retocar:
        retocar(cab_r, filas_r)
    control = [[libro, NIF, 'EMPRESA DE PRUEBA, S.L.', str(y), '%02d' % m, 'Descargado', '1', '16/12/2026', '']
               for libro in (LIBRO_R, LIBRO_E) for y in (2024, 2025, 2026) for m in range(1, 13)]
    return XL.libro_sociedad('EMPRESA DE PRUEBA, S.L.', NIF, cab_r, filas_r, cab_e, filas_e, control,
                             festivos_nacionales(range(2024, 2028)), None, [2024, 2025, 2026])


def test_libro_de_la_sociedad(tmp_path):
    def retocar(cab, filas):  # un nº de factura y un nombre elegidos por un tercero, que no deben ser fórmulas
        filas[3][cab.index('Nº Serie + Nº Factura')] = FORMULA
        filas[4][cab.index('Nombre o Razón Social Factura Emisor')] = FORMULA
    wb, met, inc = _libro(60, 40, retocar)
    assert wb.write_only  # se escribe en flujo: la memoria no crece con las facturas
    assert inc and met['nif'] == NIF
    ruta = tmp_path / 'libro.xlsx'
    wb.save(ruta)

    lb = openpyxl.load_workbook(ruta)
    assert lb.sheetnames == ORDEN
    assert lb['Facturas Recibidas'].max_row == 61 and lb['Facturas Emitidas'].max_row == 41
    assert lb['Recibidas (con info)'].max_row == 61 and lb['Emitidas (con info)'].max_row == 41
    for nombre in GRANDES:
        ws = lb[nombre]
        assert ws.freeze_panes == 'B2' and ws.auto_filter.ref.startswith('A1:')
        assert ws['A1'].font.bold and ws.column_dimensions['A'].width == 20
    fr = lb['Facturas Recibidas']
    num = [c.value for c in fr[1]].index('Nº Serie + Nº Factura') + 1
    assert fr.cell(row=5, column=num).value == FORMULA and fr.cell(row=5, column=num).data_type == 's'
    fecha = [c.value for c in fr[1]].index('Fecha Registro Contable') + 1
    assert isinstance(fr.cell(row=2, column=fecha).value, datetime)
    assert fr.cell(row=2, column=fecha).number_format == XL.FECHA

    rc = lb['Recibidas (con info)']
    cab = [c.value for c in rc[1]]
    total = rc.cell(row=2, column=cab.index('Proveedor (NIF/ID)') + 1)
    assert total.data_type == 'f' and total.value.startswith('=IF(')  # las columnas calculadas sí son fórmulas

    wi = lb['Incidencias']
    assert wi['A4'].value == 'Categoría' and wi.freeze_panes == 'A5' and wi.max_row == 4 + len(inc)
    assert wi['A1'].font.bold and wi['A4'].font.bold

    with zipfile.ZipFile(ruta) as z:
        xml = ''.join(z.read(n).decode('utf-8') for n in z.namelist() if n.startswith('xl/worksheets/sheet'))
    assert 'HYPERLINK' not in ''.join(re.findall(r'<f>(.*?)</f>', xml))
    assert lb['Conclusiones']['A1'].value and lb['Festivos'].max_row > 5


def test_libro_grande_sin_recorrer_la_hoja_en_cada_fila(monkeypatch, tmp_path):
    """Hacer el libro de una sociedad no puede recorrer una hoja entera en cada fila (ws.max_row, ws[n]): con miles de
    facturas, eso convertía el guardado de una sociedad en minutos. Las veces no dependen de cuántas facturas haya."""
    from openpyxl.worksheet.worksheet import Worksheet
    cuenta = {'n': 0}
    for nombre in ('max_row', 'max_column'):
        def contar(self, _original=getattr(Worksheet, nombre)):
            cuenta['n'] += 1
            return _original.fget(self)
        monkeypatch.setattr(Worksheet, nombre, property(contar))
    veces = []
    for nr, ne in ((300, 200), (1500, 1000)):
        cuenta['n'] = 0
        wb, _, _ = _libro(nr, ne)
        veces.append(cuenta['n'])
        wb.save(tmp_path / ('libro_%d.xlsx' % nr))  # un libro en flujo hay que guardarlo (o cerrarlo) siempre
    assert veces[0] == veces[1] and veces[1] < 1000, veces
