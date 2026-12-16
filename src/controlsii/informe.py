"""Excel del cruce SII ↔ contabilidad y resumen en JSON."""
import json
import os
from collections import Counter, OrderedDict, defaultdict
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = '1F3A5F'
GRIS = '5F6B7A'
LINEA = Side(style='thin', color='D0D5DD')
FMT_EUR = '#,##0.00;[Red]-#,##0.00'
FMT_FECHA = 'dd/mm/yyyy'
COLORES = {'OK': 'E8F1EA', 'Importe distinto': 'FBEBDD', 'FUERA DE PLAZO': 'F6D5D1', 'Pendiente (en plazo)': 'FFF4D6',
           'En el SII solo anulada': 'F6D5D1', 'NO LA TENEMOS': 'F6D5D1', 'No está en nuestro SII': 'F6D5D1',
           'En contabilidad, no enviada al SII': 'FBEBDD'}
LIBRO = {'E': 'Emitidas', 'R': 'Recibidas'}
ORDEN = ['OK', 'Importe distinto', 'Pendiente (en plazo)', 'FUERA DE PLAZO', 'En el SII solo anulada']


def _hoja(wb, titulo, cab, filas, anchos, formatos=None, col_estado=None, nota=None):
    ws = wb.create_sheet(titulo)
    r0 = 1
    if nota:
        ws.cell(1, 1, nota).font = Font(italic=True, color=GRIS, size=9)
        r0 = 3
    for j, c in enumerate(cab, 1):
        cel = ws.cell(r0, j, c)
        cel.font = Font(bold=True, color=NAVY)
        cel.border = Border(bottom=Side(style='medium', color=NAVY))
        cel.alignment = Alignment(vertical='bottom', wrap_text=True)
    for i, f in enumerate(filas, r0 + 1):
        for j, v in enumerate(f, 1):
            cel = ws.cell(i, j, v)
            cel.border = Border(bottom=LINEA)
            fm = (formatos or {}).get(j - 1)
            if fm:
                cel.number_format = fm
        if col_estado is not None:
            color = COLORES.get(f[col_estado])
            if color:
                ws.cell(i, col_estado + 1).fill = PatternFill('solid', fgColor=color)
    for j, a in enumerate(anchos, 1):
        ws.column_dimensions[get_column_letter(j)].width = a
    ws.freeze_panes = ws.cell(r0 + 1, 1)
    if filas:
        ws.auto_filter.ref = '%s:%s' % (ws.cell(r0, 1).coordinate, ws.cell(r0 + len(filas), len(cab)).coordinate)
    ws.sheet_view.showGridLines = False
    return ws


def escribir(ruta, res, solo_sii, prov, sociedades, ficheros, cobertura, hoy):
    nom = {s['nif']: s['nombre'] for s in sociedades}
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
          filas, [34, 12, 11, 18, 13, 11, 11, 12, 11, 11, 14, 15], {11: FMT_EUR},
          nota='Cruce del %s entre lo que la AEAT tiene en el SII y el libro de IVA de la contabilidad.' % hoy.strftime('%d/%m/%Y'))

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
          nota='Facturas de la contabilidad que no están en el SII. Plazo: 4 días hábiles.')
    _hoja(wb, 'Importe distinto', cab, sel('Importe distinto'), an, fm, 10,
          nota='Están en el SII pero la cuota o el total no coinciden (tolerancia 0,02 €).')
    _hoja(wb, 'Solo en el SII', ['Sociedad', 'Libro', 'Periodo', 'Nº factura', 'Fecha', 'NIF', 'Nombre', 'Base', 'Cuota',
                                 'Total', 'Estado AEAT', 'Estado cuadre'],
          [[nom.get(r['NIF_Titular'], r['NIF_Titular']), LIBRO[r['libro']], r['periodo'], r['Num_Factura'], r['fexp'],
            r['Contraparte_ID'], r['Contraparte_Nombre'], r['base'], r['cuota'], r['total'], r['Estado'], r['Estado_Cuadre']]
           for r in sorted(solo_sii, key=lambda r: (r['NIF_Titular'], r['libro'], r['periodo'], r['Num_Factura']))],
          [28, 10, 9, 18, 11, 12, 30, 12, 12, 12, 12, 16], {4: FMT_FECHA, 7: FMT_EUR, 8: FMT_EUR, 9: FMT_EUR},
          nota='Registros del SII de los meses que cubre el libro contable que no se han encontrado en la contabilidad.')
    _hoja(wb, 'Proveedores', ['Sociedad', 'Proveedor', 'NIF proveedor', 'Nº factura', 'Fecha', 'Total', 'Días',
                              'Resultado', 'Nuestro nº', 'Nuestro total', 'Periodo', 'Estado de cuadre AEAT'],
          [[nom.get(p['nif_t'], p['nif_t']), p['Proveedor'], p['nif_p'], p['num'], p['fexp'], p['total'], p['dias'],
            p['resultado'], p.get('nuestro_num', ''), p.get('nuestro_total'),
            '%s/%s' % (p['Ejercicio_Imputacion'], p['Periodo_Imputacion']), p['Estado_Cuadre']]
           for p in sorted(prov, key=lambda p: (p['resultado'] not in ('NO LA TENEMOS', 'No está en nuestro SII'),
                                                p['nif_t'], p['fexp'] or date.min))],
          [28, 30, 13, 18, 11, 12, 7, 26, 18, 12, 9, 20], {4: FMT_FECHA, 5: FMT_EUR, 9: FMT_EUR}, col_estado=7,
          nota='Facturas que los proveedores han declarado a nombre de tus sociedades y que la AEAT aún no ha podido casar.')
    _hoja(wb, 'Todas', cab, [linea(r) for r in res], an, fm, 10)
    _hoja(wb, 'Libros leídos', ['Sociedad', 'Fichero', 'Libro', 'Facturas', 'Formato', 'Avisos'],
          [[nom.get(f['nif'], f['nif']), f['fichero'], f['libro'], f['facturas'], f['formato'], ' | '.join(f['avisos'])]
           for f in ficheros], [28, 40, 12, 10, 16, 80])
    ws = wb.create_sheet('Léeme')
    for i, t in enumerate([
            'Cómo leer este informe', '',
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
            'Los días hábiles descuentan los fines de semana y las fiestas nacionales (no las autonómicas ni locales).',
            'Generado por Control SII (https://github.com/Annibal48/control-sii).'], 1):
        c = ws.cell(i, 1, t)
        c.font = Font(bold=True, color=NAVY, size=13) if i == 1 else Font(color='333333')
    ws.column_dimensions['A'].width = 130
    ws.sheet_view.showGridLines = False
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    wb.save(ruta)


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
        ficheros=[{k: v for k, v in f.items()} for f in ficheros])
    with open(ruta, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1, default=str)
    return d
