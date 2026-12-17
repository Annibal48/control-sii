"""Excel del cruce SII ↔ contabilidad y resumen en JSON."""
import json
import os
from collections import Counter, OrderedDict, defaultdict
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from controlsii import config as C

# Estilo sobrio: Arial, banda de cabecera gris azulado, sin rejilla ni bordes en cada celda,
# negativos entre paréntesis y ceros como guion. Los colores de la columna de resultado son marcas
# de estado suaves (tienen significado y el texto lo dice también).
FUENTE = 'Arial'
NAVY = '1F3A5F'
TINTA = '262626'
GRIS = '6B7280'
BANDA = PatternFill('solid', fgColor='DCE4ED')
ARENA = PatternFill('solid', fgColor='EFE7D6')
REGLA = Side(style='thin', color=NAVY)
FMT_EUR = '#,##0.00;(#,##0.00);"–"'
FMT_NUM = '#,##0;(#,##0);"–"'
FMT_FECHA = 'dd/mm/yyyy'
COLORES = {'OK': 'E8F1EA', 'Importe distinto': 'FBEBDD', 'FUERA DE PLAZO': 'F6D5D1', 'Pendiente (en plazo)': 'FFF4D6',
           'En el SII solo anulada': 'F6D5D1', 'NO LA TENEMOS': 'F6D5D1', 'No está en nuestro SII': 'F6D5D1',
           'En contabilidad, no enviada al SII': 'FBEBDD'}
LIBRO = {'E': 'Emitidas', 'R': 'Recibidas'}
ORDEN = ['OK', 'Importe distinto', 'Pendiente (en plazo)', 'FUERA DE PLAZO', 'En el SII solo anulada']
FILA_CAB = 6
_TIPO = {'Importe distinto': 'importe_distinto', 'Pendiente (en plazo)': 'pendientes_en_plazo',
         'FUERA DE PLAZO': 'fuera_de_plazo', 'En el SII solo anulada': 'fuera_de_plazo'}


def _f(size=9, bold=False, italic=False, color=TINTA):
    return Font(name=FUENTE, size=size, bold=bold, italic=italic, color=color)


def _titulo(ws, titulo, subtitulo, unidades):
    """Bloque de título en B2:B4, columna A y fila 1 de margen, sin rejilla."""
    ws.sheet_view.showGridLines = False
    ws.column_dimensions['A'].width = 2
    ws.row_dimensions[1].height = 8
    ws['B2'] = titulo
    ws['B2'].font = _f(14, bold=True, color=NAVY)
    if subtitulo:
        ws['B3'] = subtitulo
        ws['B3'].font = _f(10, color=GRIS)
    if unidades:
        ws['B4'] = unidades
        ws['B4'].font = _f(9, color=GRIS)


def _impresion(ws, ultima_col, fila_cab):
    ws.page_setup.orientation = 'landscape' if ultima_col > 8 else 'portrait'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.5
    ws.page_margins.top = ws.page_margins.bottom = 0.6
    ws.print_title_rows = '%d:%d' % (fila_cab, fila_cab)
    ws.oddFooter.left.text = '&A'
    ws.oddFooter.right.text = 'Página &P de &N'
    for p in (ws.oddFooter.left, ws.oddFooter.right):
        p.size, p.font = 8, FUENTE


def _hoja(wb, titulo, cab, filas, anchos, formatos=None, col_estado=None, nota=None, unidades=None, total=None,
          rotulo=None, colores=None):
    """Tabla con cabecera en la fila 6 y datos desde la columna B. total: columnas (desde 0) que se suman en una
    fila final de total, con fórmula."""
    ws = wb.create_sheet(titulo)
    _titulo(ws, rotulo or titulo, nota, unidades)
    formatos = formatos or {}
    c0, r0 = 2, FILA_CAB
    for j, c in enumerate(cab):
        cel = ws.cell(r0, c0 + j, c)
        cel.font = _f(bold=True, color=NAVY)
        cel.fill = BANDA
        cel.border = Border(bottom=REGLA)
        cel.alignment = Alignment(vertical='bottom', wrap_text=True,
                                  horizontal='right' if j in formatos and formatos[j] != FMT_FECHA else 'left')
    ws.row_dimensions[r0].height = 26
    cuerpo = _f()
    for i, f in enumerate(filas, r0 + 1):
        for j, v in enumerate(f):
            cel = ws.cell(i, c0 + j, v)
            if isinstance(v, str) and v.startswith('='):
                cel.data_type = 's'  # dato de la AEAT, de un proveedor o del libro: texto, nunca fórmula
            cel.font = cuerpo
            fm = formatos.get(j)
            if fm:
                cel.number_format = fm
                cel.alignment = Alignment(horizontal='right' if fm != FMT_FECHA else 'left')
        if col_estado is not None:
            color = (colores or COLORES).get(f[col_estado])
            if color:
                ws.cell(i, c0 + col_estado).fill = PatternFill('solid', fgColor=color)
    ult = r0 + len(filas)
    if total and filas:
        rt = ult + 1
        for j in range(len(cab)):
            cel = ws.cell(rt, c0 + j)
            cel.font = _f(bold=True, color=NAVY)
            cel.fill = ARENA
            cel.border = Border(top=REGLA, bottom=Side(style='double', color=NAVY))
            if j in total:
                col = get_column_letter(c0 + j)
                cel.value = '=SUBTOTAL(9,%s%d:%s%d)' % (col, r0 + 1, col, ult)
                cel.number_format = formatos.get(j, FMT_NUM)
                cel.alignment = Alignment(horizontal='right')
        ws.cell(rt, c0, 'Total')
    for j, a in enumerate(anchos):
        ws.column_dimensions[get_column_letter(c0 + j)].width = a
    ws.freeze_panes = ws.cell(r0 + 1, c0 + 1)
    if filas:
        ws.auto_filter.ref = '%s:%s' % (ws.cell(r0, c0).coordinate, ws.cell(ult, c0 + len(cab) - 1).coordinate)
    _impresion(ws, len(cab) + 1, r0)
    return ws


def escribir(ruta, res, solo_sii, prov, sociedades, ficheros, cobertura, hoy):
    nom = {s['nif']: s['nombre'] for s in sociedades}
    uds = 'EUR · Cruce del %s' % hoy.strftime('%d/%m/%Y')
    wb = Workbook()
    wb.remove(wb.active)

    # ---- Resumen
    cnt = defaultdict(Counter)
    for r in res:
        cnt[(r['nif_tit'], r['libro'])][r['resultado']] += 1
    for r in solo_sii:
        cnt[(r['NIF_Titular'], r['libro'])]['Solo en el SII'] += 1
    prov_falta = defaultdict(lambda: [0, 0.0])
    for p in prov:
        if p['resultado'] in ('NO LA TENEMOS', 'No está en nuestro SII'):
            prov_falta[p['nif_t']][0] += 1
            prov_falta[p['nif_t']][1] += p['total'] or 0
    filas = []
    for s in sociedades:
        for lb in ('E', 'R'):
            c = cnt.get((s['nif'], lb))
            if not c:
                continue
            cub = cobertura.get((s['nif'], lb)) or []
            filas.append([s['nombre'], s['nif'], LIBRO[lb], '%s – %s' % (cub[0], cub[-1]) if cub else '',
                          sum(v for k, v in c.items() if k != 'Solo en el SII'), c['OK'], c['Importe distinto'],
                          c['Pendiente (en plazo)'], c['FUERA DE PLAZO'] + c['En el SII solo anulada'], c['Solo en el SII'],
                          prov_falta[s['nif']][0] if lb == 'R' else None, round(prov_falta[s['nif']][1], 2) if lb == 'R' else None])
    _hoja(wb, 'Resumen', ['Sociedad', 'NIF', 'Libro', 'Meses revisados', 'Facturas en contabilidad', 'Correctas',
                          'Importe distinto', 'Pendientes (en plazo)', 'Fuera de plazo', 'Solo en el SII',
                          'De proveedores que no tenemos', 'Importe de esas facturas'],
          filas, [34, 12, 11, 18, 13, 11, 11, 12, 11, 11, 14, 15],
          {4: FMT_NUM, 5: FMT_NUM, 6: FMT_NUM, 7: FMT_NUM, 8: FMT_NUM, 9: FMT_NUM, 10: FMT_NUM, 11: FMT_EUR},
          nota='Lo que la AEAT tiene en el SII comparado con el libro de IVA de la contabilidad.', unidades=uds,
          total=range(4, 12), rotulo='Cruce SII y contabilidad')

    cab = ['Sociedad', 'Libro', 'Nº factura', 'Fecha', 'Fecha contable', 'NIF', 'Nombre', 'Base', 'Cuota', 'Total',
           'Resultado', 'Detalle', 'Periodo SII', 'Base SII', 'Cuota SII', 'Total SII', 'Estado AEAT', 'Origen']
    fm = {3: FMT_FECHA, 4: FMT_FECHA, 7: FMT_EUR, 8: FMT_EUR, 9: FMT_EUR, 13: FMT_EUR, 14: FMT_EUR, 15: FMT_EUR}
    an = [28, 10, 18, 11, 11, 12, 30, 12, 12, 12, 20, 50, 10, 12, 12, 12, 12, 30]

    def linea(r):
        return [nom.get(r['nif_tit'], r['nif_tit']), LIBRO[r['libro']], r['numero'], r['fecha'], r['f_contab'], r['nif'],
                r['nombre'], r['base'], r['cuota'], r['total'], r['resultado'], r['detalle'], r['periodo_sii'],
                r['base_sii'], r['cuota_sii'], r['total_sii'], r['estado_sii'], r['origen']]

    def sel(*estados):
        return [linea(r) for r in res if r['resultado'] in estados]

    _hoja(wb, 'Sin enviar', cab, sel('FUERA DE PLAZO', 'En el SII solo anulada', 'Pendiente (en plazo)'), an, fm, 10,
          nota='Facturas de la contabilidad que no están en el SII. Plazo: 4 días hábiles.', unidades=uds,
          rotulo='Facturas sin enviar al SII')
    _hoja(wb, 'Importe distinto', cab, sel('Importe distinto'), an, fm, 10,
          nota='Están en el SII pero la cuota o el total no coinciden (tolerancia 0,02 €).', unidades=uds,
          rotulo='Facturas con importe distinto')
    _hoja(wb, 'Solo en el SII', ['Sociedad', 'Libro', 'Periodo', 'Nº factura', 'Fecha', 'NIF', 'Nombre', 'Base', 'Cuota',
                                 'Total', 'Estado AEAT', 'Estado cuadre'],
          [[nom.get(r['NIF_Titular'], r['NIF_Titular']), LIBRO[r['libro']], r['periodo'], r['Num_Factura'], r['fexp'],
            r['Contraparte_ID'], r['Contraparte_Nombre'], r['base'], r['cuota'], r['total'], r['Estado'], r['Estado_Cuadre']]
           for r in sorted(solo_sii, key=lambda r: (r['NIF_Titular'], r['libro'], r['periodo'], r['Num_Factura']))],
          [28, 10, 9, 18, 11, 12, 30, 12, 12, 12, 12, 16], {4: FMT_FECHA, 7: FMT_EUR, 8: FMT_EUR, 9: FMT_EUR},
          nota='Registros del SII de los meses que cubre el libro contable que no se han encontrado en la contabilidad.',
          unidades=uds, rotulo='Facturas que solo están en el SII')
    _hoja(wb, 'Proveedores', ['Sociedad', 'Proveedor', 'NIF proveedor', 'Nº factura', 'Fecha', 'Total', 'Días',
                              'Resultado', 'Nuestro nº', 'Nuestro total', 'Periodo', 'Estado de cuadre AEAT'],
          [[nom.get(p['nif_t'], p['nif_t']), p['Proveedor'], p['nif_p'], p['num'], p['fexp'], p['total'], p['dias'],
            p['resultado'], p.get('nuestro_num', ''), p.get('nuestro_total'),
            '%s/%s' % (p['Ejercicio_Imputacion'], p['Periodo_Imputacion']), p['Estado_Cuadre']]
           for p in sorted(prov, key=lambda p: (p['resultado'] not in ('NO LA TENEMOS', 'No está en nuestro SII'),
                                                p['nif_t'], p['fexp'] or date.min))],
          [28, 30, 13, 18, 11, 12, 7, 26, 18, 12, 9, 20], {4: FMT_FECHA, 5: FMT_EUR, 9: FMT_EUR}, col_estado=7,
          nota='Facturas que los proveedores han declarado a nombre de tus sociedades y que la AEAT aún no ha podido casar.',
          unidades=uds, rotulo='Facturas declaradas por los proveedores')
    _hoja(wb, 'Todas', cab, [linea(r) for r in res], an, fm, 10, nota='Todas las facturas del libro contable revisadas.',
          unidades=uds, rotulo='Todas las facturas')
    _hoja(wb, 'Libros leídos', ['Sociedad', 'Fichero', 'Libro', 'Facturas', 'Formato', 'Avisos'],
          [[nom.get(f['nif'], f['nif']), f['fichero'], f['libro'], f['facturas'], f['formato'], ' | '.join(f['avisos'])]
           for f in ficheros], [28, 40, 12, 10, 16, 80], {3: FMT_NUM},
          nota='Ficheros de la carpeta de libros contables y cómo se han leído.', unidades=uds, rotulo='Libros leídos')
    ws = wb.create_sheet('Léeme')
    _titulo(ws, 'Cómo leer este informe', 'Control SII · https://github.com/alvarovillasclaras/control-sii', uds)
    textos = [
        'Correctas: la factura de la contabilidad está en el SII con los mismos importes (tolerancia 0,02 €).',
        'Importe distinto: está en el SII, pero la cuota o el total no coinciden.',
        'Pendientes (en plazo): no están en el SII, pero aún no han pasado 4 días hábiles desde la fecha de la factura '
        '(emitidas) o desde la fecha contable (recibidas; si el libro no la trae, desde la fecha de la factura).',
        'Fuera de plazo: no están en el SII y ya han pasado más de 4 días hábiles.',
        'Solo en el SII: registros del SII, de los meses que cubre el libro contable, que no se han encontrado en él.',
        'Proveedores: facturas que tus proveedores han declarado a nombre de tus sociedades. «NO LA TENEMOS» = no está '
        'ni en el SII ni en el libro de recibidas.', '',
        'Emparejamiento: por sociedad, nº de factura (sin espacios ni signos) y, en recibidas, NIF del proveedor.',
        'Se detectan retenciones de IRPF (total neto) e IVA autoliquidado (la contabilidad sin cuota y el SII con ella).',
        'Los días hábiles descuentan los fines de semana, las fiestas nacionales y las que hayas añadido en '
        'festivos_adicionales.txt.', '',
        'La columna Resultado lleva un fondo suave según el caso: verde, correcta; amarillo, pendiente en plazo; '
        'naranja, importe distinto; rojo, fuera de plazo o que no tenemos. El texto dice lo mismo, por si se imprime '
        'en blanco y negro.',
        'Importes en euros; los negativos van entre paréntesis y los ceros como guion.']
    for i, t in enumerate(textos, FILA_CAB):
        c = ws.cell(i, 2, t)
        c.font = _f()
        c.alignment = Alignment(wrap_text=True, vertical='top')
    ws.column_dimensions['B'].width = 120
    _impresion(ws, 2, FILA_CAB)
    ws.print_title_rows = None
    guardar_libro(wb, ruta)


def guardar_libro(wb, ruta):
    """Guarda el Excel de una vez: primero en un temporal que OneDrive no sube y luego en su sitio. En una carpeta
    compartida nadie ve un informe a medias. Si el de ese nombre está abierto en Excel, PermissionError."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = C.tmp_junto(ruta)
    wb.save(tmp)
    C.reemplazar(tmp, ruta, intentos=3)


def resumen_json(ruta, res, solo_sii, prov, sociedades, ficheros, hoy, excel):
    nom = {s['nif']: s['nombre'] for s in sociedades}
    tot = Counter(r['resultado'] for r in res)
    faltan = [p for p in prov if p['resultado'] in ('NO LA TENEMOS', 'No está en nuestro SII')]
    d = OrderedDict(
        fecha=hoy.isoformat(), excel=excel,
        totales=OrderedDict(facturas=len(res), ok=tot['OK'], importe_distinto=tot['Importe distinto'],
                            pendientes_en_plazo=tot['Pendiente (en plazo)'],
                            fuera_de_plazo=tot['FUERA DE PLAZO'] + tot['En el SII solo anulada'], solo_en_sii=len(solo_sii),
                            proveedores_no_tenemos=len(faltan), importe_proveedores_no_tenemos=round(sum(p['total'] or 0 for p in faltan), 2)),
        fuera_de_plazo=[[nom.get(r['nif_tit']), LIBRO[r['libro']], r['numero'], str(r['fecha']), r['total']]
                        for r in res if r['resultado'] in ('FUERA DE PLAZO', 'En el SII solo anulada')][:200],
        importe_distinto=[[nom.get(r['nif_tit']), LIBRO[r['libro']], r['numero'], r['detalle']]
                          for r in res if r['resultado'] == 'Importe distinto'][:200],
        proveedores_no_tenemos=[[nom.get(p['nif_t']), p['Proveedor'], p['num'], str(p['fexp']), p['total'], p['dias']]
                                for p in faltan][:300],
        ficheros=[{k: v for k, v in f.items()} for f in ficheros],
        # para la ventana: todas las incidencias con los mismos campos
        incidencias=[OrderedDict(tipo=_TIPO.get(r['resultado'], r['resultado']), sociedad=nom.get(r['nif_tit']),
                                 libro=LIBRO[r['libro']], numero=r['numero'], fecha=str(r['fecha'] or ''),
                                 contraparte=r.get('nombre') or '', total=r['total'], detalle=r.get('detalle') or '')
                     for r in res if r['resultado'] != 'OK'][:1000]
        + [OrderedDict(tipo='solo_en_sii', sociedad=nom.get(r['NIF_Titular']), libro=LIBRO[r['libro']],
                       numero=r['Num_Factura'], fecha=str(r['fexp'] or ''), contraparte=r.get('Contraparte_Nombre') or '',
                       total=r['total'], detalle='Está en el SII y no en el libro de esos meses') for r in solo_sii][:500]
        + [OrderedDict(tipo='proveedores_no_tenemos', sociedad=nom.get(p['nif_t']), libro='Recibidas',
                       numero=p['num'], fecha=str(p['fexp'] or ''), contraparte=p['Proveedor'], total=p['total'],
                       detalle='El proveedor la ha declarado y no está ni en el SII ni en el libro') for p in faltan][:500])
    with open(ruta, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1, default=str)
    return d
