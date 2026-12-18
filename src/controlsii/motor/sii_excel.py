# -*- coding: utf-8 -*-
"""Genera los Excel: libro de cada sociedad (SII_<X>_Libros_Registro_2022-AAAA.xlsx) y el consolidado."""
import csv
import os
import re
import warnings
from collections import Counter, defaultdict
from copy import copy
from datetime import datetime
from dateutil.relativedelta import relativedelta
from openpyxl import Workbook
from openpyxl.cell import Cell
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.filters import AutoFilter
from openpyxl.worksheet.table import Table, TableColumn, TableStyleInfo
from sii_comun import num, fnum, fecha, dias_habiles, LIBRO_R, LIBRO_E, config

AZUL, VERDE, NARANJA, MORADO, GRIS = '1F4E78', '375623', 'C65911', '7030A0', '7F7F7F'
EUR = '#,##0.00;\\-#,##0.00;\\-'
ENT = '#,##0'
PCT = '0.0%'
FECHA = 'dd/mm/yyyy'
FECHAH = 'dd/mm/yyyy hh:mm'
ESTADOS_CUADRE = ['Contrastada', 'Parcialmente contrastada', 'No contrastada', 'No contrastable',
                  'En proceso de contraste']


def _hdr(ws, row, color, ncols=None, c0=1):
    ncols = ncols or ws.max_column
    for c in range(c0, c0 + ncols):
        cell = ws.cell(row, c)
        if cell.value is None:
            continue
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor=color)
        cell.alignment = Alignment(wrap_text=True, vertical='center')


def _titulo(ws, texto, sub=None):
    ws['A1'] = texto
    ws['A1'].font = Font(bold=True, size=13, color=AZUL)
    if sub:
        ws['A2'] = sub
        ws['A2'].font = Font(italic=True, color='595959')


def _anchos(ws, d):
    for k, v in d.items():
        ws.column_dimensions[k].width = v


class Hoja:
    """Índice de columnas de una hoja de datos (por nombre de cabecera)."""

    def __init__(self, nombre, cab, nfilas):
        self.nombre, self.cab, self.n = nombre, cab, nfilas
        self.col = {}
        for i, c in enumerate(cab, 1):
            self.col.setdefault(re.sub(r'\s+', '', c), L(i))

    def tiene(self, name):
        return re.sub(r'\s+', '', name) in self.col

    def r(self, name):
        c = self.col[re.sub(r'\s+', '', name)]
        last = max(self.n + 1, 2)
        return "'%s'!$%s$2:$%s$%d" % (self.nombre, c, c, last)


TIPOS_NUM = re.compile(r'(Tipo|Base|Cuota|Importe|Porcentaje|Compensacion|Contraparte Suma|Cuota Deducible)', re.I)
NO_NUM = re.compile(r'(Tipo de factura|Tipo No Exenta|Tipo de Identificaci|Tipo Identificaci|Tipo de Factura Rectificativa|Tipo Deglose|Tipo Desglose)', re.I)


def _literal(celdas):
    """Texto que viene de la AEAT o de un proveedor y empieza por «=»: se guarda como texto, nunca como fórmula.
    openpyxl convierte en fórmula cualquier texto que empiece por «=», y un nº de factura o un nombre elegidos por un
    tercero (p. ej. =HYPERLINK(…)) no deben ejecutarse al abrir el Excel."""
    for c in celdas:
        if isinstance(c.value, str) and c.value.startswith('='):
            c.data_type = 's'


def _anadir(ws, fila, hasta=None):
    """ws.append(fila), con el texto que empieza por «=» de las primeras `hasta` columnas (todas si es None) guardado
    como texto (ver _literal); las columnas siguientes pueden ser fórmulas de verdad. Se mira la lista y no la hoja:
    ws.max_row y ws[n] recorren todas las celdas, y hacerlo en cada fila convierte guardar un libro grande en minutos."""
    fila = list(fila)
    ws.append(fila)
    r = getattr(ws, '_current_row', None) or ws.max_row  # la fila que acaba de escribir append
    for j, v in enumerate(fila if hasta is None else fila[:hasta], 1):
        if isinstance(v, str) and v.startswith('='):
            ws.cell(row=r, column=j).data_type = 's'


def _valor(cabname, s):
    s = (s or '').strip()
    if s == '':
        return None
    if cabname.startswith('Fecha'):
        d = fecha(s)
        return d if d else s
    if NO_NUM.search(cabname):
        return s
    if TIPOS_NUM.search(cabname) and not cabname.startswith('Nombre'):
        v = num(s)
        return v if v is not None else s
    return s


def _plan_datos(nombre, cab, filas, color, ej_int=False, columnas=None, extra=None):
    """Una hoja de datos, para escribirla al final con _escribir_datos, y ya desde ahora su índice de columnas (Hoja),
    que usan las fórmulas de las otras hojas. columnas = índices de cab a incluir (None = todas).
    extra = lista de (cabecera, funcion(fila_excel, Hoja)->formula, formato)."""
    idx = list(range(len(cab))) if columnas is None else columnas
    ex = extra or []
    H = Hoja(nombre, [cab[i] for i in idx] + [e[0] for e in ex], len(filas))
    return {'cab': cab, 'filas': filas, 'color': color, 'ej_int': ej_int, 'idx': idx, 'extra': ex, 'H': H}, H


def _formato_datos(nombre):
    if nombre.startswith('Fecha'):
        return FECHAH if ('Presentación' in nombre or 'Modificación' in nombre) else FECHA
    if re.search(r'(Base|Cuota|Importe|Total)', nombre) and not NO_NUM.search(nombre):
        return EUR
    return None


def _cabecera_color(ws, textos, color):
    """La fila de títulos de una hoja de datos (como _hdr), para un libro que se escribe en flujo."""
    st = _estilo(ws, font=Font(bold=True, color='FFFFFF'), fill=PatternFill('solid', fgColor=color),
                 alignment=Alignment(wrap_text=True, vertical='center'))
    ws.append([_celda(ws, t, st) if t is not None else None for t in textos])


def _escribir_datos(ws, plan):
    """Una hoja de datos (ver _plan_datos) fila a fila, en un libro write_only: la memoria no crece con las facturas."""
    cab, filas, idx, ex, H = plan['cab'], plan['filas'], plan['idx'], plan['extra'], plan['H']
    for j, nombre in enumerate(H.cab, 1):
        ws.column_dimensions[L(j)].width = 20 if j == 1 else (13 if nombre not in ('Descripción Operación',) else 40)
    ws.freeze_panes = 'B2'
    ws.auto_filter.ref = 'A1:%s%d' % (L(len(H.cab)), max(len(filas) + 1, 2))
    ws.sheet_properties.tabColor = plan['color']
    _cabecera_color(ws, H.cab, plan['color'])
    estilos = [_estilo(ws, number_format=f) if f else None for f in map(_formato_datos, H.cab)]
    fijas = len(idx)  # las columnas extra son fórmulas de verdad; en las demás, lo que empieza por «=» es texto
    for n, r in enumerate(filas, 2):
        vals = []
        for i in idx:
            v = _valor(cab[i], r[i] if i < len(r) else '')
            if cab[i] == 'Ejercicio' and v is not None:
                v = int(v) if plan['ej_int'] else str(v)
            if cab[i] == 'Periodo' and v is not None:
                v = str(r[i]).strip()
            vals.append(v)
        vals += [e[1](n, H) for e in ex]
        fila = []
        for j, v in enumerate(vals):
            literal = j < fijas and isinstance(v, str) and v.startswith('=')
            fila.append(_celda(ws, v, estilos[j], texto=literal) if estilos[j] is not None or literal else v)
        ws.append(fila)


CAB_INCIDENCIAS = ['Categoría', 'Libro', 'NIF / ID', 'Nombre (AEAT)', 'Nº factura', 'Ejercicio', 'Periodo',
                   'F. expedición', 'F. registro contable', 'F. presentación', 'Base total', 'Cuota', 'Detalle']


def _escribir_incidencias(ws, inc):
    """La hoja de incidencias, fila a fila: con muchas facturas también puede ser grande."""
    ws.freeze_panes = 'A5'
    ws.auto_filter.ref = 'A4:M%d' % max(4 + len(inc), 5)
    _anchos(ws, {'A': 50, 'B': 9, 'C': 15, 'D': 14, 'E': 22, 'F': 9, 'G': 8, 'H': 12, 'I': 12, 'J': 16, 'K': 12, 'L': 11, 'M': 45})
    ws.sheet_properties.tabColor = NARANJA
    ws.append([_celda(ws, 'Incidencias y puntos a revisar', _estilo(ws, font=Font(bold=True, size=13, color=AZUL)))])
    ws.append([_celda(ws, 'Plazos: recibidas 4 días hábiles desde registro contable; emitidas 4 días hábiles desde '
                          'expedición; excluidos sábados, domingos y festivos nacionales (pestaña Festivos). Límite: antes '
                          'del día 16 del mes siguiente.', _estilo(ws, font=Font(italic=True, color='595959')))])
    ws.append([])
    _cabecera_color(ws, CAB_INCIDENCIAS, NARANJA)
    estilos = {7: _estilo(ws, number_format=FECHA), 8: _estilo(ws, number_format=FECHA),
               9: _estilo(ws, number_format=FECHAH), 10: _estilo(ws, number_format=EUR), 11: _estilo(ws, number_format=EUR)}
    for x in inc:
        fila = []
        for j in range(max(len(x), len(CAB_INCIDENCIAS))):
            v = x[j] if j < len(x) else None
            st = estilos.get(j)
            literal = isinstance(v, str) and v.startswith('=')
            fila.append(_celda(ws, v, st) if st is not None or literal else v)
        ws.append(fila)


def _copiar_hoja(o, d):
    """Copia una hoja hecha en memoria (en un libro normal) a una del libro que se escribe en flujo: valores, estilos,
    anchos, alturas, paneles, filtro y color de pestaña. Para las hojas pequeñas, que se montan con acceso libre."""
    for k, dim in o.column_dimensions.items():
        if dim.width:
            d.column_dimensions[k].width = dim.width
    for k, dim in o.row_dimensions.items():
        if dim.height:
            d.row_dimensions[k].height = dim.height
    if o.freeze_panes:
        d.freeze_panes = o.freeze_panes
    if o.auto_filter.ref:
        d.auto_filter.ref = o.auto_filter.ref
    if o.sheet_properties.tabColor is not None:
        d.sheet_properties.tabColor = copy(o.sheet_properties.tabColor)
    celdas = o._cells
    for r in range(1, o.max_row + 1):
        fila = []
        for c in range(1, o.max_column + 1):
            x = celdas.get((r, c))
            if x is None or (x.value is None and not x.has_style):
                fila.append(None)
                continue
            y = Cell(d, row=1, column=1)
            if x.has_style:
                y.font, y.fill, y.border = copy(x.font), copy(x.fill), copy(x.border)
                y.alignment, y.protection, y.number_format = copy(x.alignment), copy(x.protection), x.number_format
            y.value = x.value
            if x.data_type == 's' and isinstance(x.value, str) and x.value.startswith('='):
                y.data_type = 's'  # texto de la AEAT o de un proveedor, no fórmula (ver _literal)
            fila.append(y)
        d.append(fila)


def _con_info(cab, filas, obligatorias):
    """Índices de columnas con algún dato (más las obligatorias)."""
    out = []
    for i, c in enumerate(cab):
        if c in obligatorias or any((r[i] if i < len(r) else '').strip() for r in filas):
            out.append(i)
    return out


def _sum_cols(H, n, nombres):
    parts = ['N(%s%d)' % (H.col[re.sub(r'\s+', '', x)], n) for x in nombres if H.tiene(x)]
    return '=' + ('+'.join(parts) if parts else '0')


# ------------------------------------------------------------------ libro de una sociedad
def libro_sociedad(soc, nif, cab_r, filas_r, cab_e, filas_e, control, festivos, conclusiones, anios):
    """Devuelve (Workbook, métricas, incidencias). El libro se escribe en flujo (write_only), así que solo se puede
    guardar una vez y la memoria no crece con las facturas: las hojas de datos y la de incidencias se escriben fila a
    fila al final; las pequeñas (resúmenes, análisis…) se montan como siempre en un libro auxiliar y se copian."""
    wb = Workbook()  # el auxiliar, para las hojas pequeñas
    wb.remove(wb.active)
    met = {'sociedad': soc, 'nif': nif}
    years = list(anios)
    planes = {}  # las hojas de datos, que se escriben al final

    # --- hojas de datos completas (al final del libro)
    planes['Facturas Recibidas'], HR_full = _plan_datos('Facturas Recibidas', cab_r, filas_r, AZUL)
    planes['Facturas Emitidas'], HE_full = _plan_datos('Facturas Emitidas', cab_e, filas_e, VERDE)

    # --- con info
    ob_r = ['Nº Serie + Nº Factura', 'Ejercicio', 'Periodo', 'Fecha Registro Contable', 'NIF Emisor',
            'Nombre o Razón Social Factura Emisor', 'Cuota Deducible', 'Estado Cuadre', 'Fecha Expedición',
            'Identificador Emisor', 'Tipo de factura', 'Fecha Presentación']
    ci_r = _con_info(cab_r, filas_r, ob_r)
    sub_r = [cab_r[i] for i in ci_r]
    bases_r = [c for c in sub_r if re.match(r'\((NO )?ISP\) Base Imponible', c)]
    cuotas_r = [c for c in sub_r if re.match(r'\(NO ISP\) Cuota Soportada', c) or re.match(r'\(ISP\) Cuota Soportada', c)]
    extra_r = [('Base Total', lambda n, H: _sum_cols(H, n, bases_r), EUR),
               ('Cuota Soportada Total', lambda n, H: _sum_cols(H, n, cuotas_r), EUR),
               ('Proveedor (NIF/ID)', lambda n, H: '=IF(%s%d<>"",%s%d,%s%d)' % (
                   H.col['NIFEmisor'], n, H.col['NIFEmisor'], n, H.col['IdentificadorEmisor'], n), None)]
    planes['Recibidas (con info)'], HR = _plan_datos('Recibidas (con info)', cab_r, filas_r, AZUL, ej_int=True,
                                                     columnas=ci_r, extra=extra_r)

    ob_e = ['Nº Serie + Nº Factura', 'Ejercicio', 'Periodo', 'Fecha Expedición', 'NIF Destinatario',
            'Nombre o Razón Social Destinatario', 'Tipo de factura', '(Factura) Tipo No Exenta', 'Estado Cuadre',
            'Fecha Presentación', 'Identificador Destinatario']
    ci_e = _con_info(cab_e, filas_e, ob_e)
    sub_e = [cab_e[i] for i in ci_e]
    bases_e = [c for c in sub_e if re.search(r'\) Base Imponible( Sujeta / Exenta)? \d+$', c) or 'Importe no sujeto' in c]
    cuotas_e = [c for c in sub_e if re.search(r'\) Cuota Repercutida \d+$', c)]
    extra_e = [('Base Total', lambda n, H: _sum_cols(H, n, bases_e), EUR),
               ('Cuota Repercutida Total', lambda n, H: _sum_cols(H, n, cuotas_e), EUR),
               ('Cliente (NIF/ID)', lambda n, H: '=IF(%s%d<>"",%s%d,%s%d)' % (
                   H.col['NIFDestinatario'], n, H.col['NIFDestinatario'], n, H.col['IdentificadorDestinatario'], n), None)]
    planes['Emitidas (con info)'], HE = _plan_datos('Emitidas (con info)', cab_e, filas_e, VERDE, ej_int=True,
                                                    columnas=ci_e, extra=extra_e)

    # ---------- cálculos en Python (para valores estáticos, incidencias y métricas)
    XR = {c: i for i, c in enumerate(cab_r)}
    XE = {c: i for i, c in enumerate(cab_e)}
    g = lambda X, r, c: (r[X[c]].strip() if c in X and X[c] < len(r) else '')

    def base_r(r):
        return sum(fnum(g(XR, r, c)) for c in bases_r)

    def cuota_r(r):
        return sum(fnum(g(XR, r, c)) for c in cuotas_r if c.startswith('(NO ISP)'))

    def cisp_r(r):
        return sum(fnum(g(XR, r, c)) for c in cuotas_r if c.startswith('(ISP)'))

    def prov(r):
        return g(XR, r, 'NIF Emisor') or g(XR, r, 'Identificador Emisor')

    def base_e(r):
        return sum(fnum(g(XE, r, c)) for c in bases_e)

    def cuota_e(r):
        return sum(fnum(g(XE, r, c)) for c in cuotas_e)

    def cli(r):
        return g(XE, r, 'NIF Destinatario') or g(XE, r, 'Identificador Destinatario')

    # ---------- Control descargas
    wsC = wb.create_sheet('Control descargas', 0)
    _titulo(wsC, 'Control de descargas SII - %s (%s)' % (soc, nif),
            'Descargado = periodo cerrado · Parcial = descargado con el periodo abierto (repetir) · Sin datos = '
            'cerrado sin registros · Pendiente = no cerrado. Próxima vez: empezar por Parciales y Pendientes.')
    cabC = ['Libro', 'NIF', 'Sociedad', 'Ejercicio', 'Periodo', 'Estado', 'Nº registros', 'Fecha descarga', 'Observaciones']
    wsC.append([])
    wsC.append(cabC)
    for c in control:
        fd = fecha(c[7])
        _anadir(wsC, [c[0], c[1], c[2], int(c[3]), c[4].zfill(2), c[5], int(c[6]) if c[6].strip() else None,
                      fd if fd else (c[7] or None), c[8] or None])
    for row in wsC.iter_rows(min_row=5, min_col=8, max_col=8):
        row[0].number_format = FECHA
    _hdr(wsC, 4, MORADO)
    wsC.freeze_panes = 'A5'
    wsC.auto_filter.ref = 'A4:I%d' % (wsC.max_row)
    _anchos(wsC, {'A': 18, 'B': 11, 'C': 30, 'D': 9, 'E': 8, 'F': 12, 'G': 12, 'H': 14, 'I': 50})
    wsC.sheet_properties.tabColor = MORADO

    # ---------- Resumen Recibidas / Emitidas
    periodos = sorted({(int(c[3]), c[4].zfill(2)) for c in control})
    wsRR = wb.create_sheet('Resumen Recibidas')
    wsRR.append(['Ejercicio', 'Periodo', 'Nº facturas', 'Base imponible', 'Cuota soportada', 'Cuota deducible'])
    for i, (y, p) in enumerate(periodos, 2):
        wsRR.append([y, p, '=COUNTIFS(%s,A%d,%s,B%d)' % (HR.r('Ejercicio'), i, HR.r('Periodo'), i),
                     '=SUMIFS(%s,%s,A%d,%s,B%d)' % (HR.r('Base Total'), HR.r('Ejercicio'), i, HR.r('Periodo'), i),
                     '=SUMIFS(%s,%s,A%d,%s,B%d)' % (HR.r('Cuota Soportada Total'), HR.r('Ejercicio'), i, HR.r('Periodo'), i),
                     '=SUMIFS(%s,%s,A%d,%s,B%d)' % (HR.r('Cuota Deducible'), HR.r('Ejercicio'), i, HR.r('Periodo'), i)])
    wsRE = wb.create_sheet('Resumen Emitidas')
    wsRE.append(['Ejercicio', 'Periodo', 'Nº facturas', 'Base', 'Cuota repercutida'])
    for i, (y, p) in enumerate(periodos, 2):
        wsRE.append([y, p, '=COUNTIFS(%s,A%d,%s,B%d)' % (HE.r('Ejercicio'), i, HE.r('Periodo'), i),
                     '=SUMIFS(%s,%s,A%d,%s,B%d)' % (HE.r('Base Total'), HE.r('Ejercicio'), i, HE.r('Periodo'), i),
                     '=SUMIFS(%s,%s,A%d,%s,B%d)' % (HE.r('Cuota Repercutida Total'), HE.r('Ejercicio'), i, HE.r('Periodo'), i)])
    for ws, color in ((wsRR, AZUL), (wsRE, VERDE)):
        _hdr(ws, 1, color)
        ws.freeze_panes = 'A2'
        for row in ws.iter_rows(min_row=2, min_col=4, max_col=6):
            for c in row:
                c.number_format = EUR
        _anchos(ws, {'A': 10, 'B': 9, 'C': 11, 'D': 17, 'E': 17, 'F': 17})
        ws.sheet_properties.tabColor = color

    # ---------- Análisis recibidas
    wsAR = wb.create_sheet('Análisis recibidas')
    ult = periodos[-1] if periodos else (years[-1], '12')
    _titulo(wsAR, '%s - Facturas recibidas (SII)' % soc,
            'Fuente: AEAT SII, NIF %s. %d hasta P%s. Fórmulas sobre "Recibidas (con info)".' % (nif, ult[0], ult[1]))
    wsAR.append([])
    wsAR.append(['Ejercicio', 'Nº facturas', 'Base imponible', 'Cuota soportada', 'Cuota deducible', 'Cuota ISP',
                 'Nº R1', 'Base R1', 'Nº proveedores'])
    cisp_cols = [c for c in cuotas_r if c.startswith('(ISP)')]
    provs_y = defaultdict(set)
    for r in filas_r:
        provs_y[g(XR, r, 'Ejercicio')].add(prov(r))
    y0 = 5
    for i, y in enumerate(years):
        n = y0 + i
        isp_f = '+'.join('SUMIFS(%s,%s,A%d)' % (HR.r(c), HR.r('Ejercicio'), n) for c in cisp_cols) or '0'
        wsAR.append([y, '=COUNTIFS(%s,A%d)' % (HR.r('Ejercicio'), n),
                     '=SUMIFS(%s,%s,A%d)' % (HR.r('Base Total'), HR.r('Ejercicio'), n),
                     '=SUMIFS(%s,%s,A%d)' % (HR.r('Cuota Soportada Total'), HR.r('Ejercicio'), n),
                     '=SUMIFS(%s,%s,A%d)' % (HR.r('Cuota Deducible'), HR.r('Ejercicio'), n),
                     '=' + isp_f,
                     '=COUNTIFS(%s,A%d,%s,"R1")' % (HR.r('Ejercicio'), n, HR.r('Tipo de factura')),
                     '=SUMIFS(%s,%s,A%d,%s,"R1")' % (HR.r('Base Total'), HR.r('Ejercicio'), n, HR.r('Tipo de factura')),
                     len(provs_y.get(str(y), set()))])
    nt = y0 + len(years)
    wsAR.append(['Total'] + ['=SUM(%s%d:%s%d)' % (L(c), y0, L(c), nt - 1) for c in range(2, 9)]
                + [len({prov(r) for r in filas_r})])
    _hdr(wsAR, 4, AZUL)
    wsAR.cell(nt, 1).font = Font(bold=True)
    # top 20 proveedores
    tot_prov = Counter()
    nom_prov = {}
    for r in filas_r:
        tot_prov[prov(r)] += base_r(r)
        nom_prov.setdefault(prov(r), g(XR, r, 'Nombre o Razón Social Factura Emisor'))
    top = [p for p, _ in tot_prov.most_common(20)]
    t0 = nt + 2
    wsAR.cell(t0, 1, 'Top 20 proveedores por base acumulada').font = Font(bold=True, color=AZUL)
    hdr = ['NIF / ID', 'Nombre (AEAT)', 'Nº facturas', 'Base total', 'Cuota soportada', '% base'] + ['Base %d' % y for y in years]
    for j, h in enumerate(hdr, 1):
        wsAR.cell(t0 + 1, j, h)
    _hdr(wsAR, t0 + 1, AZUL)
    for i, p in enumerate(top):
        n = t0 + 2 + i
        row = [p, nom_prov[p], '=COUNTIFS(%s,A%d)' % (HR.r('Proveedor (NIF/ID)'), n),
               '=SUMIFS(%s,%s,A%d)' % (HR.r('Base Total'), HR.r('Proveedor (NIF/ID)'), n),
               '=SUMIFS(%s,%s,A%d)' % (HR.r('Cuota Soportada Total'), HR.r('Proveedor (NIF/ID)'), n),
               '=IFERROR(D%d/$C$%d,0)' % (n, nt)]
        row += ['=SUMIFS(%s,%s,$A%d,%s,%d)' % (HR.r('Base Total'), HR.r('Proveedor (NIF/ID)'), n, HR.r('Ejercicio'), y) for y in years]
        for j, v in enumerate(row, 1):
            c = wsAR.cell(n, j, v)
            if j <= 2:  # NIF y nombre del proveedor; el resto son fórmulas
                _literal([c])
        wsAR.cell(n, 6).number_format = PCT
    # desglose por tipo
    d0 = t0 + 2 + len(top) + 2
    wsAR.cell(d0, 1, 'Desglose por tipo').font = Font(bold=True, color=AZUL)
    for j, h in enumerate(['Tipo', 'Base', 'Cuota', '% base'], 1):
        wsAR.cell(d0 + 1, j, h)
    _hdr(wsAR, d0 + 1, AZUL)
    ks = sorted({int(m.group(1)) for c in sub_r for m in [re.match(r'\(NO ISP\) Tipo Impositivo (\d+)', c)] if m})
    rates = Counter()
    for r in filas_r:
        for k in ks:
            t = num(g(XR, r, '(NO ISP) Tipo Impositivo %d' % k))
            if t is not None:
                rates[t] += 1
    rlist = sorted(rates, reverse=True)
    n = d0 + 2
    first = n
    for t in rlist + ['']:
        crit = '""' if t == '' else repr(t).rstrip('0').rstrip('.') if isinstance(t, float) else str(t)
        bf = '+'.join('SUMIFS(%s,%s,%s)' % (HR.r('(NO ISP) Base Imponible %d' % k), HR.r('(NO ISP) Tipo Impositivo %d' % k), crit)
                      for k in ks if HR.tiene('(NO ISP) Base Imponible %d' % k)) or '0'
        cf = '+'.join('SUMIFS(%s,%s,%s)' % (HR.r('(NO ISP) Cuota Soportada %d' % k), HR.r('(NO ISP) Tipo Impositivo %d' % k), crit)
                      for k in ks if HR.tiene('(NO ISP) Cuota Soportada %d' % k)) or '0'
        wsAR.cell(n, 1, 'Sin tipo (exenta/no sujeta)' if t == '' else '%s%%' % crit)
        wsAR.cell(n, 2, '=' + bf)
        wsAR.cell(n, 3, '=' + cf if t != '' else 0)
        n += 1
    isp_b = [c for c in sub_r if c.startswith('(ISP) Base Imponible')]
    wsAR.cell(n, 1, 'ISP')
    wsAR.cell(n, 2, '=' + ('+'.join('SUM(%s)' % HR.r(c) for c in isp_b) or '0'))
    wsAR.cell(n, 3, '=' + ('+'.join('SUM(%s)' % HR.r(c) for c in cisp_cols) or '0'))
    n += 1
    tot_row = n
    wsAR.cell(n, 1, 'Total').font = Font(bold=True)
    wsAR.cell(n, 2, '=SUM(B%d:B%d)' % (first, n - 1))
    wsAR.cell(n, 3, '=SUM(C%d:C%d)' % (first, n - 1))
    for rr in range(first, n + 1):
        wsAR.cell(rr, 4, '=IFERROR(B%d/$B$%d,0)' % (rr, tot_row)).number_format = PCT
    wsAR.cell(n + 1, 1, 'Control vs base total (0):')
    wsAR.cell(n + 1, 2, '=B%d-C%d' % (tot_row, nt))
    # estado de cuadre
    e0 = n + 4
    wsAR.cell(e0, 1, 'Estado de cuadre').font = Font(bold=True, color=AZUL)
    for j, h in enumerate(['Estado'] + [str(y) for y in years] + ['Total', 'Cuota soportada'], 1):
        wsAR.cell(e0 + 1, j, h)
    _hdr(wsAR, e0 + 1, AZUL)
    for i, est in enumerate(ESTADOS_CUADRE):
        rr = e0 + 2 + i
        wsAR.cell(rr, 1, est)
        for j, y in enumerate(years, 2):
            wsAR.cell(rr, j, '=COUNTIFS(%s,$A%d,%s,%d)' % (HR.r('Estado Cuadre'), rr, HR.r('Ejercicio'), y))
        wsAR.cell(rr, len(years) + 2, '=SUM(B%d:%s%d)' % (rr, L(len(years) + 1), rr))
        wsAR.cell(rr, len(years) + 3, '=SUMIFS(%s,%s,$A%d)' % (HR.r('Cuota Soportada Total'), HR.r('Estado Cuadre'), rr)).number_format = EUR
    # base mensual
    m0 = e0 + 2 + len(ESTADOS_CUADRE) + 2
    _mensual(wsAR, m0, 'Base imponible mensual', years, HR, 'Base Total', AZUL)
    for row in wsAR.iter_rows(min_row=5, max_row=wsAR.max_row, min_col=3, max_col=8):
        for c in row:
            if c.number_format == 'General':
                c.number_format = EUR
    for rr in range(t0 + 2, t0 + 2 + len(top)):
        wsAR.cell(rr, 4).number_format = EUR
        wsAR.cell(rr, 5).number_format = EUR
        wsAR.cell(rr, 3).number_format = ENT
        for j in range(7, 7 + len(years)):
            wsAR.cell(rr, j).number_format = EUR
    for rr in range(first, tot_row + 2):
        wsAR.cell(rr, 2).number_format = EUR
        wsAR.cell(rr, 3).number_format = EUR
    for rr in range(y0, nt + 1):
        wsAR.cell(rr, 2).number_format = ENT
        wsAR.cell(rr, 7).number_format = ENT
        wsAR.cell(rr, 9).number_format = ENT
    _anchos(wsAR, {'A': 26, 'B': 16, 'C': 14, 'D': 15, 'E': 15, 'F': 13, 'G': 13, 'H': 13, 'I': 14, 'J': 13, 'K': 13, 'L': 13, 'M': 13})
    wsAR.sheet_properties.tabColor = AZUL

    # ---------- Facturas UE / extranjeras con NIF-IVA
    wsUE = wb.create_sheet('Facturas UE')
    ue = [r for r in filas_r if g(XR, r, 'Tipo de Identificación Emisor') == 'NIF-IVA']
    claves = Counter(g(XR, r, 'Clave de Régimen Especial') for r in ue)
    nota = ('Todas con clave %s. ' % list(claves)[0] if len(claves) == 1 else
            'Claves: %s. ' % ', '.join('%s (%d)' % kv for kv in claves.most_common())) if ue else 'Sin facturas de proveedores con NIF-IVA. '
    _titulo(wsUE, 'Facturas recibidas de proveedores extranjeros con NIF-IVA',
            nota + 'Según FAQ AEAT, las adquisiciones intracomunitarias de bienes y servicios llevan clave 09 y sin marcar ISP. Cotejar con el modelo 349.')
    wsUE.append([])
    wsUE.append(['NIF-IVA', 'Nombre (AEAT)', 'País', 'Nº factura', 'Ejercicio', 'Periodo', 'Trimestre', 'F. expedición',
                 'Base total', 'Cuota ISP', 'IVA español', 'Clave', 'Registrada como', 'Descripción', None,
                 'Base por ejercicio y trimestre (cotejo 349)'])
    ue.sort(key=lambda r: (g(XR, r, 'Ejercicio'), g(XR, r, 'Periodo')))
    for r in ue:
        per = int(g(XR, r, 'Periodo') or 1)
        b, ci, cs = base_r(r), cisp_r(r), cuota_r(r)
        reg = ('ISP (clave %s)' % g(XR, r, 'Clave de Régimen Especial')) if ci or any(fnum(g(XR, r, c)) for c in isp_b) else (
            'IVA español' if cs else 'Sin IVA ni ISP')
        wsUE.append([g(XR, r, 'Identificador Emisor'), g(XR, r, 'Nombre o Razón Social Factura Emisor'),
                     g(XR, r, 'Código País Emisor'), g(XR, r, 'Nº Serie + Nº Factura'), int(g(XR, r, 'Ejercicio')),
                     g(XR, r, 'Periodo'), '%dT' % ((per - 1) // 3 + 1), fecha(g(XR, r, 'Fecha Expedición')),
                     round(b, 2), round(ci, 2), round(cs, 2), g(XR, r, 'Clave de Régimen Especial'), reg,
                     g(XR, r, 'Descripción Operación')])
    last = 4 + len(ue)
    wsUE.append(['Total'] + [None] * 7 + ['=SUM(%s5:%s%d)' % (c, c, max(last, 5)) for c in 'IJK'])
    wsUE.cell(last + 1, 1).font = Font(bold=True)
    _hdr(wsUE, 4, AZUL)
    for row in wsUE.iter_rows(min_row=5, max_row=last + 1):
        row[7].number_format = FECHA
        for j in (8, 9, 10):
            row[j].number_format = EUR
    # pivote
    for j, h in enumerate(['Ejercicio', '1T', '2T', '3T', '4T', 'Total'], 16):
        wsUE.cell(5, j, h)
    _hdr(wsUE, 5, AZUL, 6, 16)
    rng = lambda c: '$%s$5:$%s$%d' % (c, c, max(last, 5))
    for i, y in enumerate(years):
        rr = 6 + i
        wsUE.cell(rr, 16, y)
        for j, q in enumerate(['1T', '2T', '3T', '4T'], 17):
            wsUE.cell(rr, j, '=SUMIFS(%s,%s,P%d,%s,"%s")' % (rng('I'), rng('E'), rr, rng('G'), q)).number_format = EUR
        wsUE.cell(rr, 21, '=SUM(Q%d:T%d)' % (rr, rr)).number_format = EUR
    _anchos(wsUE, {'A': 16, 'B': 14, 'C': 18, 'D': 22, 'E': 9, 'F': 8, 'G': 9, 'H': 12, 'I': 13, 'J': 12, 'K': 12,
                   'L': 7, 'M': 16, 'N': 50, 'P': 10, 'Q': 12, 'R': 12, 'S': 12, 'T': 12, 'U': 13})
    wsUE.sheet_properties.tabColor = AZUL

    # ---------- Análisis emitidas
    wsAE = wb.create_sheet('Análisis emitidas')
    _titulo(wsAE, '%s - Facturas emitidas (SII)' % soc,
            'Fuente: AEAT SII, NIF %s. %d hasta P%s. Fórmulas sobre "Emitidas (con info)".' % (nif, ult[0], ult[1]))
    wsAE.append([])
    wsAE.append(['Ejercicio', 'Nº facturas', 'Base total', 'Cuota repercutida', 'Base sujeta (S1)', 'Base ISP (S2)',
                 'Base exenta', 'Nº R1', 'Base R1', 'Nº clientes'])
    tne_b = []  # (col tipo no exenta, col base)
    for pref in ('(Factura)', '(Servicio)', '(Bienes)'):
        for c in sub_e:
            if re.match(re.escape(pref) + r' Base Imponible \d+$', c):
                tne_b.append(('%s Tipo No Exenta' % pref, c))
    ex_cols = [c for c in sub_e if 'Base Imponible Sujeta / Exenta' in c]
    clis_y = defaultdict(set)
    for r in filas_e:
        clis_y[g(XE, r, 'Ejercicio')].add(cli(r))

    def sfs(tipo, n):
        parts = ['SUMIFS(%s,%s,A%d,%s,"%s")' % (HE.r(b), HE.r('Ejercicio'), n, HE.r(t), tipo) for t, b in tne_b if HE.tiene(t)]
        return '=' + ('+'.join(parts) or '0')

    for i, y in enumerate(years):
        n = y0 + i
        wsAE.append([y, '=COUNTIFS(%s,A%d)' % (HE.r('Ejercicio'), n),
                     '=SUMIFS(%s,%s,A%d)' % (HE.r('Base Total'), HE.r('Ejercicio'), n),
                     '=SUMIFS(%s,%s,A%d)' % (HE.r('Cuota Repercutida Total'), HE.r('Ejercicio'), n),
                     sfs('S1', n), sfs('S2', n),
                     '=' + ('+'.join('SUMIFS(%s,%s,A%d)' % (HE.r(c), HE.r('Ejercicio'), n) for c in ex_cols) or '0'),
                     '=COUNTIFS(%s,A%d,%s,"R1")' % (HE.r('Ejercicio'), n, HE.r('Tipo de factura')),
                     '=SUMIFS(%s,%s,A%d,%s,"R1")' % (HE.r('Base Total'), HE.r('Ejercicio'), n, HE.r('Tipo de factura')),
                     len(clis_y.get(str(y), set()))])
    wsAE.append(['Total'] + ['=SUM(%s%d:%s%d)' % (L(c), y0, L(c), nt - 1) for c in range(2, 10)]
                + [len({cli(r) for r in filas_e})])
    wsAE.cell(nt, 1).font = Font(bold=True)
    _hdr(wsAE, 4, VERDE)
    wsAE.cell(nt + 1, 1, 'Base total = bases sujetas + exentas + no sujetas. S2 = inversión del sujeto pasivo (el cliente autoliquida).')
    # clientes
    tot_cli = Counter()
    nom_cli = {}
    for r in filas_e:
        tot_cli[cli(r)] += base_e(r)
        nom_cli.setdefault(cli(r), g(XE, r, 'Nombre o Razón Social Destinatario'))
    clis = [c for c, _ in tot_cli.most_common(40)]
    c0 = nt + 3
    wsAE.cell(c0, 1, 'Clientes').font = Font(bold=True, color=VERDE)
    for j, h in enumerate(['NIF / ID', 'Nombre (AEAT)', 'Nº facturas', 'Base total', 'Cuota', '% base'], 1):
        wsAE.cell(c0 + 1, j, h)
    _hdr(wsAE, c0 + 1, VERDE)
    for i, c in enumerate(clis):
        n = c0 + 2 + i
        for j, v in enumerate([c, nom_cli[c], '=COUNTIFS(%s,A%d)' % (HE.r('Cliente (NIF/ID)'), n),
                               '=SUMIFS(%s,%s,A%d)' % (HE.r('Base Total'), HE.r('Cliente (NIF/ID)'), n),
                               '=SUMIFS(%s,%s,A%d)' % (HE.r('Cuota Repercutida Total'), HE.r('Cliente (NIF/ID)'), n),
                               '=IFERROR(D%d/$C$%d,0)' % (n, nt)], 1):
            wsAE.cell(n, j, v)
        wsAE.cell(n, 4).number_format = EUR
        wsAE.cell(n, 5).number_format = EUR
        wsAE.cell(n, 6).number_format = PCT
    tr = c0 + 2 + len(clis)
    wsAE.cell(tr, 2, 'Total').font = Font(bold=True)
    for j in (3, 4, 5, 6):
        wsAE.cell(tr, j, '=SUM(%s%d:%s%d)' % (L(j), c0 + 2, L(j), max(tr - 1, c0 + 2)))
    _mensual(wsAE, tr + 3, 'Base total mensual', years, HE, 'Base Total', VERDE)
    for row in wsAE.iter_rows(min_row=y0, max_row=nt, min_col=3, max_col=9):
        for c in row:
            c.number_format = EUR
    _anchos(wsAE, {'A': 14, 'B': 16, 'C': 15, 'D': 15, 'E': 15, 'F': 14, 'G': 14, 'H': 9, 'I': 13, 'J': 11, 'K': 13, 'L': 13, 'M': 13})
    wsAE.sheet_properties.tabColor = VERDE

    # ---------- IVA neto
    wsIV = wb.create_sheet('IVA neto')
    _titulo(wsIV, 'IVA neto según SII: devengado - deducible',
            'Repercutido (emitidas) + autoliquidado por ISP en compras (recibidas) - deducible (recibidas). No recoge '
            'prorrata, regularizaciones ni compensaciones. Las ventas S2 (ISP) no generan IVA repercutido.')
    wsIV.append([])
    wsIV.append(['Ejercicio', 'IVA repercutido', 'IVA autoliquidado ISP', 'Total devengado', 'IVA deducible',
                 'Resultado', '% deducible s/ devengado'])
    for i, y in enumerate(years):
        n = y0 + i
        isp_f = '+'.join('SUMIFS(%s,%s,A%d)' % (HR.r(c), HR.r('Ejercicio'), n) for c in cisp_cols) or '0'
        wsIV.append([y, '=SUMIFS(%s,%s,A%d)' % (HE.r('Cuota Repercutida Total'), HE.r('Ejercicio'), n), '=' + isp_f,
                     '=B%d+C%d' % (n, n), '=SUMIFS(%s,%s,A%d)' % (HR.r('Cuota Deducible'), HR.r('Ejercicio'), n),
                     '=D%d-E%d' % (n, n), '=IFERROR(E%d/D%d,0)' % (n, n)])
    wsIV.append(['Total'] + ['=SUM(%s%d:%s%d)' % (L(c), y0, L(c), nt - 1) for c in range(2, 7)] + ['=IFERROR(E%d/D%d,0)' % (nt, nt)])
    wsIV.cell(nt, 1).font = Font(bold=True)
    wsIV.cell(nt + 1, 1, 'Resultado negativo = a compensar / devolver.')
    _hdr(wsIV, 4, NARANJA)
    m0 = nt + 3
    wsIV.cell(m0, 1, 'Resultado mensual').font = Font(bold=True, color=NARANJA)
    for j, h in enumerate(['Ejercicio'] + ['P%02d' % m for m in range(1, 13)] + ['Total'], 1):
        wsIV.cell(m0 + 1, j, h)
    _hdr(wsIV, m0 + 1, NARANJA)
    for i, y in enumerate(years):
        rr = m0 + 2 + i
        wsIV.cell(rr, 1, y)
        for m in range(1, 13):
            p = '"%02d"' % m
            isp = '+'.join('SUMIFS(%s,%s,$A%d,%s,%s)' % (HR.r(c), HR.r('Ejercicio'), rr, HR.r('Periodo'), p) for c in cisp_cols) or '0'
            f = '=SUMIFS(%s,%s,$A%d,%s,%s)+%s-SUMIFS(%s,%s,$A%d,%s,%s)' % (
                HE.r('Cuota Repercutida Total'), HE.r('Ejercicio'), rr, HE.r('Periodo'), p, isp,
                HR.r('Cuota Deducible'), HR.r('Ejercicio'), rr, HR.r('Periodo'), p)
            wsIV.cell(rr, m + 1, f).number_format = EUR
        wsIV.cell(rr, 14, '=SUM(B%d:M%d)' % (rr, rr)).number_format = EUR
    rr = m0 + 2 + len(years)
    wsIV.cell(rr, 1, 'Total').font = Font(bold=True)
    for j in range(2, 15):
        wsIV.cell(rr, j, '=SUM(%s%d:%s%d)' % (L(j), m0 + 2, L(j), rr - 1)).number_format = EUR
    for row in wsIV.iter_rows(min_row=y0, max_row=nt, min_col=2, max_col=6):
        for c in row:
            c.number_format = EUR
    for rr2 in range(y0, nt + 1):
        wsIV.cell(rr2, 7).number_format = PCT
    _anchos(wsIV, {'A': 12, 'B': 15, 'C': 15, 'D': 15, 'E': 15, 'F': 15, 'G': 15, 'H': 13, 'I': 13, 'J': 13, 'K': 13, 'L': 13, 'M': 13, 'N': 14})
    wsIV.sheet_properties.tabColor = NARANJA

    # ---------- Incidencias
    inc = incidencias(cab_r, filas_r, cab_e, filas_e, festivos, base_r, cuota_r, prov, base_e, cuota_e, cli)
    # (la hoja se escribe al final, fila a fila: _escribir_incidencias)

    # ---------- Festivos
    wsF = wb.create_sheet('Festivos')
    _titulo(wsF, 'Festivos nacionales usados en los plazos', 'Fuente: resoluciones anuales de la Dirección General de Trabajo (BOE).')
    wsF.append([])
    wsF.append(['Fecha', 'Ejercicio'])
    for d in sorted(festivos):
        wsF.append([datetime(d.year, d.month, d.day), d.year])
    for row in wsF.iter_rows(min_row=5, max_col=1):
        row[0].number_format = FECHA
    _hdr(wsF, 4, GRIS)
    _anchos(wsF, {'A': 12, 'B': 10})

    # ---------- Conclusiones
    wsCo = wb.create_sheet('Conclusiones', 0)
    _anchos(wsCo, {'A': 150})
    for i, line in enumerate(conclusiones or ['%s (%s) – Conclusiones pendientes de redactar' % (soc, nif)], 1):
        c = wsCo.cell(i, 1, line if line else None)
        _literal([c])
        c.alignment = Alignment(wrap_text=True, vertical='top')
        if i == 1:
            c.font = Font(bold=True, size=13, color=AZUL)
        elif re.match(r'^\d+\.\s', line or '') or line in ('Pendiente', 'Pendientes'):
            c.font = Font(bold=True, color=NARANJA)
        elif i == 2:
            c.font = Font(italic=True, color='595959')
    wsCo.sheet_properties.tabColor = NARANJA

    # orden de pestañas
    orden = ['Conclusiones', 'Control descargas', 'IVA neto', 'Resumen Recibidas', 'Recibidas (con info)',
             'Análisis recibidas', 'Facturas UE', 'Resumen Emitidas', 'Emitidas (con info)', 'Análisis emitidas',
             'Incidencias', 'Festivos', 'Facturas Recibidas', 'Facturas Emitidas']
    libro = Workbook(write_only=True)  # el que se guarda: en este orden, cada hoja de una vez
    for nombre in orden:
        ws = libro.create_sheet(nombre)
        if nombre in planes:
            _escribir_datos(ws, planes[nombre])
        elif nombre == 'Incidencias':
            _escribir_incidencias(ws, inc)
        else:
            _copiar_hoja(wb[nombre], ws)

    # ---------- métricas para redactar conclusiones
    def por_anio(filas, X, fb, fc):
        d = defaultdict(lambda: [0, 0.0, 0.0])
        for r in filas:
            y = g(X, r, 'Ejercicio')
            d[y][0] += 1
            d[y][1] += fb(r)
            d[y][2] += fc(r)
        return {k: [v[0], round(v[1], 2), round(v[2], 2)] for k, v in sorted(d.items())}

    met['recibidas_por_anio [n, base, cuota]'] = por_anio(filas_r, XR, base_r, cuota_r)
    met['recibidas_cuota_deducible_por_anio'] = {k: round(sum(fnum(g(XR, r, 'Cuota Deducible')) for r in filas_r if g(XR, r, 'Ejercicio') == k), 2)
                                                 for k in sorted({g(XR, r, 'Ejercicio') for r in filas_r})}
    met['recibidas_cuota_isp_por_anio'] = {k: round(sum(cisp_r(r) for r in filas_r if g(XR, r, 'Ejercicio') == k), 2)
                                           for k in sorted({g(XR, r, 'Ejercicio') for r in filas_r})}
    met['emitidas_por_anio [n, base, cuota]'] = por_anio(filas_e, XE, base_e, cuota_e)
    met['n_proveedores'] = len({prov(r) for r in filas_r})
    met['top_proveedores [id, nombre, base]'] = [[p, nom_prov[p], round(tot_prov[p], 2)] for p in top[:10]]
    met['top_clientes [id, nombre, base]'] = [[c, nom_cli[c], round(tot_cli[c], 2)] for c in clis[:10]]
    met['incidencias_por_categoria'] = dict(Counter(x[0] for x in inc))
    met['facturas_nif_iva'] = len(ue)
    met['claves_regimen_nif_iva'] = dict(claves)
    met['rectificativas_recibidas'] = sum(1 for r in filas_r if g(XR, r, 'Tipo de factura').startswith('R'))
    met['rectificativas_emitidas'] = sum(1 for r in filas_e if g(XE, r, 'Tipo de factura').startswith('R'))
    return libro, met, inc


def _mensual(ws, r0, titulo, years, H, col, color):
    ws.cell(r0, 1, titulo).font = Font(bold=True, color=color)
    for j, h in enumerate(['Ejercicio'] + ['P%02d' % m for m in range(1, 13)] + ['Total'], 1):
        ws.cell(r0 + 1, j, h)
    _hdr(ws, r0 + 1, color)
    for i, y in enumerate(years):
        rr = r0 + 2 + i
        ws.cell(rr, 1, y)
        for m in range(1, 13):
            ws.cell(rr, m + 1, '=SUMIFS(%s,%s,$A%d,%s,"%02d")' % (H.r(col), H.r('Ejercicio'), rr, H.r('Periodo'), m)).number_format = EUR
        ws.cell(rr, 14, '=SUM(B%d:M%d)' % (rr, rr)).number_format = EUR


def incidencias(cab_r, filas_r, cab_e, filas_e, festivos, base_r, cuota_r, prov, base_e, cuota_e, cli):
    XR = {c: i for i, c in enumerate(cab_r)}
    XE = {c: i for i, c in enumerate(cab_e)}
    g = lambda X, r, c: (r[X[c]].strip() if c in X and X[c] < len(r) else '')
    out = []

    def fila(cat, libro, X, r, idf, nomf, fb, fc, detalle, freg=True):
        return [cat, libro, idf(r), g(X, r, nomf), g(X, r, 'Nº Serie + Nº Factura'), int(g(X, r, 'Ejercicio') or 0),
                g(X, r, 'Periodo'), fecha(g(X, r, 'Fecha Expedición')),
                fecha(g(X, r, 'Fecha Registro Contable')) if freg else None, fecha(g(X, r, 'Fecha Presentación')),
                round(fb(r), 2), round(fc(r), 2), detalle]

    NR = 'Nombre o Razón Social Factura Emisor'
    for r in filas_r:
        ej, per = g(XR, r, 'Ejercicio'), g(XR, r, 'Periodo')
        fp, frc, fex = fecha(g(XR, r, 'Fecha Presentación')), fecha(g(XR, r, 'Fecha Registro Contable')), fecha(g(XR, r, 'Fecha Expedición'))
        if ej and per and fp:
            y, m = (int(ej) + 1, 1) if int(per) == 12 else (int(ej), int(per) + 1)
            lim = datetime(y, m, 15, 23, 59, 59)
            if fp > lim:
                out.append(fila('1. Presentada tras el día 15 del mes siguiente', 'Recibida', XR, r, prov, NR, base_r, cuota_r,
                                'Límite: %s' % lim.strftime('%d/%m/%Y')))
        if frc and fp:
            n = dias_habiles(frc, fp, festivos)
            if n and n > 4:
                out.append(fila('2. Más de 4 días hábiles entre registro contable y presentación', 'Recibida', XR, r, prov, NR,
                                base_r, cuota_r, '%d días hábiles' % n))
        if fex and frc and frc > fex + relativedelta(months=4):
            out.append(fila('3. Registrada más de 4 meses después de su expedición', 'Recibida', XR, r, prov, NR, base_r,
                            cuota_r, '%d días' % (frc - fex).days))
    grupos = defaultdict(list)
    for r in filas_r:
        grupos[(prov(r), g(XR, r, 'Nº Serie + Nº Factura'))].append(r)
    for (p, nf), rs in grupos.items():
        if len(rs) < 2:
            continue
        anios = Counter((fecha(g(XR, r, 'Fecha Expedición')) or datetime(1900, 1, 1)).year for r in rs)
        for r in rs:
            a = (fecha(g(XR, r, 'Fecha Expedición')) or datetime(1900, 1, 1)).year
            if anios[a] > 1:
                out.append(fila('4. Mismo nº de factura repetido para el mismo proveedor (mismo año)', 'Recibida', XR, r, prov,
                                NR, base_r, cuota_r, 'Revisar posible duplicado'))
            else:
                out.append(fila('4b. Nº de factura reutilizado por el proveedor en otro año (informativo)', 'Recibida', XR, r,
                                prov, NR, base_r, cuota_r, 'Mismo número en distinto año de expedición: normal si el proveedor reinicia la numeración'))
    for r in filas_r:
        if g(XR, r, 'Factura Modificada') == 'Si':
            fu = fecha(g(XR, r, 'Fecha Última Modificación'))
            out.append(fila('5. Factura modificada tras su presentación', 'Recibida', XR, r, prov, NR, base_r, cuota_r,
                            'Últ. modificación: %s' % (fu.strftime('%d/%m/%Y') if fu else '')))
    NE = 'Nombre o Razón Social Destinatario'
    for r in filas_e:
        fex, fp = fecha(g(XE, r, 'Fecha Expedición')), fecha(g(XE, r, 'Fecha Presentación'))
        if fex and fp:
            n = dias_habiles(fex, fp, festivos)
            if n and n > 4:
                out.append(fila('6. Emitida presentada con más de 4 días hábiles desde su expedición', 'Emitida', XE, r, cli,
                                NE, base_e, cuota_e, '%d días hábiles' % n, freg=False))
        if g(XE, r, 'Factura Modificada') == 'Si':
            fu = fecha(g(XE, r, 'Fecha Última Modificación'))
            out.append(fila('7. Emitida modificada tras su presentación', 'Emitida', XE, r, cli, NE, base_e, cuota_e,
                            'Últ. modificación: %s' % (fu.strftime('%d/%m/%Y') if fu else ''), freg=False))
        if g(XE, r, 'Estado Cuadre') == 'No contrastada':
            out.append(fila('8. Emitida no contrastada por el cliente', 'Emitida', XE, r, cli, NE, base_e, cuota_e, None, freg=False))
    out.sort(key=lambda x: (x[0].split('.')[0].zfill(3), x[5], x[6], x[4]))
    return out


# ------------------------------------------------------------------ consolidado
MAX_FILAS_EXCEL = 1_000_000  # filas de datos por hoja: en una hoja de Excel caben 1.048.576, con margen
SECCIONES_LEEME = ('Pestañas', 'Campos clave para el cruce con la contabilidad', 'Lógica de cruce prevista',
                   'Formato de los CSV (carpeta CONSOLIDADO)', 'Hojas sin datos por volumen')
# lo que suma el resumen de cada libro (las mismas columnas que sus fórmulas SUMIFS)
SUMAS = {'rec': ('Base_Total', 'Cuota_Soportada', 'Cuota_ISP', 'Cuota_Deducible'), 'emi': ('Base_Total', 'Cuota_Repercutida')}
HOJAS = [('Recibidas', 'rec', 'tRecibidas', '2E75B6', 'facturas recibidas'),
         ('Recibidas_IVA', 'rec_iva', 'tRecibidasIVA', '9DC3E6', 'líneas de IVA de las recibidas'),
         ('Emitidas', 'emi', 'tEmitidas', '548235', 'facturas emitidas'),
         ('Emitidas_IVA', 'emi_iva', 'tEmitidasIVA', 'A9D08E', 'líneas de IVA de las emitidas')]
IMPORTES = ('Base_Total', 'Cuota_Soportada', 'Cuota_ISP', 'Cuota_Recargo', 'Compensacion_REAGYP', 'Cuota_Deducible',
            'Total_Factura', 'Importe_Total', 'Base_S1', 'Base_S2_ISP', 'Base_Exenta', 'Base_No_Sujeta',
            'Cuota_Repercutida', 'Base', 'Cuota', 'Tipo_IVA', 'Tipo_Recargo', 'Pct_REAGYP')
TIPOS = ('Tipo_IVA', 'Tipo_Recargo', 'Pct_REAGYP')  # números sin formato de euros


def _csv(ruta):
    """Las filas de un CSV del consolidado (';', UTF-8 con BOM), cabecera incluida, leídas en flujo."""
    if not ruta or not os.path.isfile(ruta):
        return
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        yield from csv.reader(f, delimiter=';')


def _miles(n):
    return f'{n:,}'.replace(',', '.')


def _estilo(ws, **atributos):
    """Un estilo ya registrado en el libro, para dárselo a muchas celdas (_celda) sin repetir el trabajo en cada una."""
    c = Cell(ws, row=1, column=1)
    for k, v in atributos.items():
        setattr(c, k, v)
    return c._style


class _Celda(Cell):
    """Una celda con estilo para ws.append. Al añadir la fila en un libro write_only, openpyxl intenta primero tomarla
    como valor y, al no poder, compone un mensaje de error con su repr (que calcula la coordenada) y lo descarta: con
    un millón de facturas, eso eran millones de repr. Este es barato; lo demás, igual que una celda normal."""
    __slots__ = ()

    def __repr__(self):
        return '<Celda>'


def _celda(ws, valor, estilo=None, texto=True):
    """Celda para ws.append en un libro que se escribe en flujo (write_only). Con texto=True, lo que empieza por «=» se
    guarda como texto (ver _literal). El estilo no se copia aquí: openpyxl ya hace su propia copia al crear la celda."""
    c = _Celda(ws, row=1, column=1, value=valor, style_array=estilo)
    if texto and isinstance(valor, str) and valor.startswith('='):
        c.data_type = 's'
    return c


def _recuento(datos):
    """Primera lectura de los CSV: cuántas filas tiene cada uno y, de las facturas, el número y las sumas por sociedad y
    ejercicio y el número por sociedad (lo que hace falta si las facturas no caben en el libro)."""
    n, por_anio, por_soc = {}, {}, {}
    for k, (ruta, cab_def) in datos.items():
        filas = _csv(ruta)
        cab = next(filas, None) or cab_def
        if k not in SUMAS:
            n[k] = sum(1 for _ in filas)
            continue
        ix = {c: i for i, c in enumerate(cab)}
        i_nif, i_ej = ix['NIF_Titular'], ix['Ejercicio']
        cols = [ix[c] for c in SUMAS[k]]
        acc, socs, cuenta = {}, Counter(), 0
        for f in filas:
            cuenta += 1
            nif = f[i_nif] if i_nif < len(f) else ''
            clave = (nif, f[i_ej].strip() if i_ej < len(f) else '')
            a = acc.get(clave)
            if a is None:
                a = acc[clave] = [0] + [0.0] * len(cols)
            a[0] += 1
            for j, i in enumerate(cols, 1):
                if i < len(f):
                    a[j] += num(f[i]) or 0.0
            socs[nif] += 1
        n[k], por_anio[k], por_soc[k] = cuenta, acc, socs
    return n, por_anio, por_soc


def _tabla(ws, nombre, cab, nrows):
    """Tabla de Excel sobre la cabecera (fila 1) y los datos. En un libro write_only openpyxl no puede leer la cabecera
    de la hoja, así que los nombres de las columnas se ponen aquí: si no, Excel daría el libro por dañado."""
    ref = 'A1:%s%d' % (L(len(cab)), max(nrows, 2))
    t = Table(displayName=nombre, ref=ref, autoFilter=AutoFilter(ref=ref),
              tableColumns=[TableColumn(id=i, name=str(c)) for i, c in enumerate(cab, 1)])
    t.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
    with warnings.catch_warnings():  # avisa de que en write_only hay que poner las columnas a mano: ya están
        warnings.simplefilter('ignore')
        ws.add_table(t)


def _cabecera_tabla(ws, cab, ncols=None):
    """La fila 1 de una hoja con tabla: el texto en blanco y negrita (el fondo lo pone el estilo de la tabla)."""
    blanco = _estilo(ws, font=Font(bold=True, color='FFFFFF'))
    ncols = len(cab) if ncols is None else ncols
    ws.append([_celda(ws, h, blanco if j < ncols else None) for j, h in enumerate(cab)])


def _aviso_volumen(ws, nombre, n, fichero, que):
    """En lugar de una hoja de datos que no cabe en Excel, un aviso de dónde están esos datos."""
    ws.column_dimensions['A'].width = 120
    ws.append([_celda(ws, '%s: no caben en esta hoja' % nombre, _estilo(ws, font=Font(bold=True, size=13, color=AZUL)))])
    for t in ('Hay %s filas de %s y en una hoja de Excel caben 1.048.576.' % (_miles(n), que),
              'Están completas en %s, en la misma carpeta que este libro (se abre con Power Query, Power BI o cualquier '
              'base de datos).' % fichero,
              'Para un Excel de unas sociedades o unos meses: Control SII, «Datos descargados», «Exportar a Excel».'):
        ws.append([t])


def _valor_dato(t, v):
    """El valor de un campo del CSV en la hoja de datos, según su tipo de columna (ver consolidado)."""
    if v == '':
        return None
    if t == 'int':
        return int(v)
    if t == 'f':
        return float(v)
    if t == 'd':
        return _fecha_dato(v[:10], 10, '%Y-%m-%d')
    if t == 'dt':
        return _fecha_dato(v, 19, '%Y-%m-%d %H:%M:%S') if len(v) > 10 else _fecha_dato(v, 10, '%Y-%m-%d')
    return v


def _fecha_dato(v, largo, formato):
    """Como datetime.strptime(v, formato), pero mucho más rápido con lo que escribe el programa (aaaa-mm-dd y
    aaaa-mm-dd hh:mm:ss): con un millón de facturas, strptime se llevaba una parte apreciable del consolidado."""
    if len(v) == largo and v[4] == '-' and v[7] == '-':
        try:
            return datetime.fromisoformat(v)
        except ValueError:
            pass
    return datetime.strptime(v, formato)


def _tipo_columna(h):
    if h in ('Ejercicio', 'Linea'):
        return 'int'
    if h.startswith('Fecha_Presentacion') or h.startswith('Fecha_Ult'):
        return 'dt'
    if h.startswith('Fecha_'):
        return 'd'
    return 'f' if h in IMPORTES else 's'


def _hoja_datos_flujo(ws, cab, filas, nombre_tabla, n):
    """Una hoja de datos del consolidado: la cabecera, una fila por registro del CSV (leído en flujo) y su tabla."""
    tipos = [_tipo_columna(h) for h in cab]
    estilos = []
    for h, t in zip(cab, tipos):
        fmt = {'d': FECHA, 'dt': FECHAH}.get(t) or (EUR if t == 'f' and h not in TIPOS else None)
        estilos.append(_estilo(ws, number_format=fmt) if fmt else None)
    _cabecera_tabla(ws, cab)
    for f in filas:
        fila = []
        for t, v, st in zip(tipos, f, estilos):
            x = _valor_dato(t, v)
            fila.append(_celda(ws, x, st) if st is not None or (isinstance(x, str) and x.startswith('=')) else x)
        ws.append(fila)
    _tabla(ws, nombre_tabla, cab, n + 1)


def consolidado(sociedades, cab_soc, control, cab_ctl, datos, fecha_txt, cobertura):
    """SII_Consolidado.xlsx. datos = {'rec': (ruta del CSV, su cabecera si no existe), 'rec_iva': ..., 'emi': ...,
    'emi_iva': ...}. Los CSV se leen en flujo dos veces (una para contar y otra para escribir) y el libro se escribe
    fila a fila (write_only): la memoria no crece con las facturas. Una hoja de datos que no cabe en Excel se sustituye
    por un aviso que remite a su CSV; entonces el resumen y las sociedades llevan los importes calculados en lugar de
    fórmulas sobre esas hojas."""
    n, por_anio, por_soc = _recuento(datos)
    cabe = {k: n[k] <= MAX_FILAS_EXCEL for k in n}
    formulas = cabe['rec'] and cabe['emi']
    wb = Workbook(write_only=True)
    nombres = ['Léeme', 'Resumen IVA', 'Sociedades'] + [h[0] for h in HOJAS] + ['Control descargas']
    hojas = {nombre: wb.create_sheet(nombre) for nombre in nombres}  # el orden de las pestañas; se llenan después
    fuera = [(nombre, k) for nombre, k, _, _, _ in HOJAS if not cabe[k]]

    # Léeme
    ws = hojas['Léeme']
    ws.column_dimensions['A'].width = 150
    ws.sheet_properties.tabColor = 'C55A11'
    lines = [
        'Base consolidada SII – %s (%d sociedades, %s–%s)' % (config().get('grupo', 'Grupo'), len(sociedades), min(c[3] for c in control) if control else '', max(c[3] for c in control) if control else ''),
        'Generado el %s a partir de los CSV de cada sociedad en <descargas AEAT>\\<SOCIEDAD>. '
        'Recibidas: %s facturas / %s líneas de IVA. Emitidas: %s facturas / %s líneas de IVA.' % (
            fecha_txt, _miles(n['rec']), _miles(n['rec_iva']), _miles(n['emi']), _miles(n['emi_iva'])),
        None, 'Pestañas',
        '• Resumen IVA: totales por sociedad y ejercicio (fórmulas).',
        '• Sociedades: NIF, nombre, carpeta, hasta qué periodo está cerrada la descarga y qué periodos hay que repetir.',
        '• Recibidas / Emitidas: una fila por factura (registro SII), con fechas, contraparte, tipo de factura, clave de régimen y totales. Tablas Excel tRecibidas / tEmitidas (listas para Power Query).',
        '• Recibidas_IVA / Emitidas_IVA: una fila por factura y tramo de IVA (Grupo NO ISP/ISP en recibidas; Factura/Servicio/Bienes en emitidas, con tipo de operación S1, S2, Exenta E1–E6, No sujeta). Es el nivel para cruzar con el libro de IVA de la contabilidad por código de impuesto.',
        '• Control descargas: copia del SII_control_descargas.csv.',
        'Campos clave para el cruce con la contabilidad',
        '• ID: identificador único del registro (NIF titular - R/E - correlativo). Une cada factura con sus líneas de IVA. Se regenera en cada actualización de la sociedad: no usarlo como clave estable entre versiones (usar Clave_Cruce_Fecha).',
        '• Contraparte_ID: NIF español, o NIF-IVA / identificador si es extranjera (Contraparte_Tipo_ID, Contraparte_Pais).',
        '• Num_Factura_Norm: nº de factura en mayúsculas, sin espacios ni símbolos y sin ceros a la izquierda (p. ej. "F-2024/001" → "F2024001").',
        '• Clave_Cruce = NIF_Titular|Contraparte_ID|Num_Factura_Norm. Clave_Cruce_Fecha añade la fecha de expedición (AAAAMMDD) para desempatar numeraciones reutilizadas en años distintos.',
        '• Posible_Duplicado = S cuando dos registros comparten Clave_Cruce_Fecha (mismo proveedor, mismo nº normalizado y misma fecha, p. ej. "A/ 2" y "A/2"). Revisar.',
        '• Total_Factura = base + cuota (+ recargo y compensación REAGYP); en recibidas no incluye la cuota ISP autoliquidada. Importe_Total es el que informa la AEAT (casi siempre vacío).',
        'Lógica de cruce prevista',
        '• 1) Cruce exacto por Clave_Cruce (y fecha si hay varias). 2) Sin pareja: NIF + importe (±0,05) + fecha cercana. 3) Clasificar: Cuadra / Diferencia de importe / Distinto periodo / Solo en SII / Solo en la contabilidad.',
        '• De la contabilidad hará falta por sociedad: NIF de la contraparte, nº de factura del proveedor (o nº documento en ventas), fecha de factura, periodo contable, código de impuesto, base y cuota.',
        'Formato de los CSV (carpeta CONSOLIDADO)',
        '• UTF-8, separador ";", decimales con punto y fechas AAAA-MM-DD para importar en Power Query, Power BI o SQL sin problemas de configuración regional. Para consultar a mano, usar este Excel.',
        '• Cobertura: ' + cobertura]
    if fuera:
        lines += ['Hojas sin datos por volumen',
                  '• %s: no caben en una hoja de Excel (1.048.576 filas como máximo) y están completas en los CSV de esta '
                  'carpeta.%s' % ('; '.join('%s (%s filas)' % (nombre, _miles(n[k])) for nombre, k in fuera),
                                  '' if formulas else ' El resumen IVA y las sociedades llevan los importes calculados al '
                                                      'generar este libro, en lugar de fórmulas.')]
    alineado = Alignment(wrap_text=True, vertical='top')
    st_titulo = _estilo(ws, font=Font(bold=True, size=13, color=AZUL), alignment=alineado)
    st_seccion = _estilo(ws, font=Font(bold=True, color=NARANJA), alignment=alineado)
    st_texto = _estilo(ws, alignment=alineado)
    for i, t in enumerate(lines, 1):
        ws.append([_celda(ws, t, st_titulo if i == 1 else st_seccion if t in SECCIONES_LEEME else st_texto)])

    nR, nE = n['rec'] + 1, n['emi'] + 1
    # Resumen IVA
    ws = hojas['Resumen IVA']
    ws.freeze_panes = 'D5'
    _anchos(ws, {'A': 12, 'B': 40, 'C': 10, 'D': 11, 'E': 16, 'F': 15, 'G': 14, 'H': 15, 'I': 11, 'J': 16, 'K': 16, 'L': 15})
    ws.sheet_properties.tabColor = 'C00000'
    ws.append([_celda(ws, 'Resumen IVA por sociedad y ejercicio (según SII)', _estilo(ws, font=Font(bold=True, size=13, color=AZUL)))])
    ws.append([_celda(ws, ('Fórmulas SUMIFS sobre las pestañas Recibidas y Emitidas.' if formulas else
                           'Importes calculados al generar este libro: las facturas no caben en una hoja de Excel (ver Léeme).') +
                      ' Resultado = repercutido + ISP autoliquidado - deducible (negativo = a compensar/devolver).',
                      _estilo(ws, font=Font(italic=True, color='595959')))])
    ws.append([])
    st_cab = _estilo(ws, font=Font(bold=True, color='FFFFFF'), fill=PatternFill('solid', fgColor=AZUL),
                     alignment=Alignment(wrap_text=True, vertical='center'))
    ws.append([_celda(ws, c, st_cab) for c in ['NIF', 'Sociedad', 'Ejercicio', 'Nº recibidas', 'Base recibidas',
                                                'Cuota soportada', 'Cuota ISP', 'Cuota deducible', 'Nº emitidas',
                                                'Base emitidas', 'Cuota repercutida', 'Resultado IVA']])
    st_num = {j: _estilo(ws, number_format=ENT if j in (3, 8) else EUR) for j in range(3, 12)}
    years = sorted({c[3] for c in control})
    rr = 5
    R = lambda col: 'Recibidas!$%s$2:$%s$%d' % (col, col, nR)  # noqa: E731
    E = lambda col: 'Emitidas!$%s$2:$%s$%d' % (col, col, nE)  # noqa: E731
    for s in sociedades:
        for y in years:
            if formulas:
                calc = ['=COUNTIFS(%s,$A%d,%s,$C%d)' % (R('C'), rr, R('D'), rr),
                        '=SUMIFS(%s,%s,$A%d,%s,$C%d)' % (R('W'), R('C'), rr, R('D'), rr),
                        '=SUMIFS(%s,%s,$A%d,%s,$C%d)' % (R('X'), R('C'), rr, R('D'), rr),
                        '=SUMIFS(%s,%s,$A%d,%s,$C%d)' % (R('Y'), R('C'), rr, R('D'), rr),
                        '=SUMIFS(%s,%s,$A%d,%s,$C%d)' % (R('AB'), R('C'), rr, R('D'), rr),
                        '=COUNTIFS(%s,$A%d,%s,$C%d)' % (E('C'), rr, E('D'), rr),
                        '=SUMIFS(%s,%s,$A%d,%s,$C%d)' % (E('U'), E('C'), rr, E('D'), rr),
                        '=SUMIFS(%s,%s,$A%d,%s,$C%d)' % (E('AA'), E('C'), rr, E('D'), rr)]
            else:
                r = por_anio['rec'].get((s[0], y)) or [0, 0.0, 0.0, 0.0, 0.0]
                e = por_anio['emi'].get((s[0], y)) or [0, 0.0, 0.0]
                calc = [r[0]] + [round(v, 2) for v in r[1:]] + [e[0]] + [round(v, 2) for v in e[1:]]
            calc.append('=K%d+G%d-H%d' % (rr, rr, rr))
            ws.append([_celda(ws, s[0]), _celda(ws, s[1]), y] + [_celda(ws, v, st_num[j], texto=False)
                                                                 for j, v in enumerate(calc, 3)])
            rr += 1
    negrita = Font(bold=True)
    st_tot = _estilo(ws, font=negrita)
    st_tot_num = {j: _estilo(ws, font=negrita, number_format=ENT if j in (3, 8) else EUR) for j in range(3, 12)}
    ws.append([_celda(ws, 'TOTAL', st_tot), _celda(ws, None, st_tot), _celda(ws, None, st_tot)] +
              [_celda(ws, '=SUM(%s5:%s%d)' % (L(j + 1), L(j + 1), rr - 1), st_tot_num[j], texto=False) for j in range(3, 12)])

    # Sociedades
    ws = hojas['Sociedades']
    ws.freeze_panes = 'B2'
    ws.sheet_properties.tabColor = '7030A0'
    _anchos(ws, {'A': 10, 'B': 32, 'C': 10, 'D': 19, 'E': 15, 'F': 20, 'G': 19, 'H': 15, 'I': 20, 'J': 13, 'K': 13})
    _cabecera_tabla(ws, cab_soc + ['Nº recibidas', 'Nº emitidas'], len(cab_soc))
    for i, s in enumerate(sociedades, 2):
        cuentas = (['=COUNTIFS(Recibidas!$C$2:$C$%d,A%d)' % (nR, i), '=COUNTIFS(Emitidas!$C$2:$C$%d,A%d)' % (nE, i)]
                   if formulas else [por_soc['rec'].get(s[0], 0), por_soc['emi'].get(s[0], 0)])
        ws.append([_celda(ws, v) for v in s] + [_celda(ws, v, texto=False) for v in cuentas])
    _tabla(ws, 'tSociedades', cab_soc, len(sociedades) + 1)

    # una hoja por CSV, o su aviso si no cabe
    for nombre, k, tname, color, que in HOJAS:
        ws = hojas[nombre]
        ws.sheet_properties.tabColor = color
        ruta, cab_def = datos[k]
        if not cabe[k]:
            _aviso_volumen(ws, nombre, n[k], os.path.basename(ruta), que)
            continue
        ws.freeze_panes = 'B2'
        _anchos(ws, {'A': 20, 'B': 32, 'C': 13, 'D': 11, 'E': 10, 'F': 18, 'G': 18})
        filas = _csv(ruta)
        cab = next(filas, None) or cab_def
        _hoja_datos_flujo(ws, cab, filas, tname, n[k])

    ws = hojas['Control descargas']
    ws.freeze_panes = 'B2'
    ws.sheet_properties.tabColor = GRIS
    _anchos(ws, {'A': 18, 'B': 11, 'C': 32, 'D': 11, 'E': 10, 'F': 12, 'G': 14, 'H': 16, 'I': 50})
    _cabecera_tabla(ws, cab_ctl)
    for c in control:
        ws.append([_celda(ws, v) if isinstance(v, str) and v.startswith('=') else v for v in c])
    _tabla(ws, 'tControl', cab_ctl, len(control) + 1)
    return wb
