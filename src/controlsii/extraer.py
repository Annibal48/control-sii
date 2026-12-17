"""Excel con las facturas del SII de unos periodos, para una auditoría o una inspección.

Lee lo ya descargado (los CSV de «00. CONSOLIDADO», todas las sociedades juntas), filtra por sociedad, libro, fecha y,
si se pide, un cliente o proveedor, y escribe un Excel con una hoja de procedencia (qué se pidió, de qué descarga sale
y qué puede faltar), un resumen por sociedad y las facturas. No consulta la AEAT: solo usa lo descargado.
"""
import csv
import os
import re
import unicodedata
from calendar import monthrange
from collections import OrderedDict
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment

from controlsii import __version__
from controlsii import config as C
from controlsii import informe as INF
from controlsii import ui

FICHEROS = {'emitidas': ('SII_Emitidas_Facturas.csv', 'SII_Emitidas_Lineas_IVA.csv'),
            'recibidas': ('SII_Recibidas_Facturas.csv', 'SII_Recibidas_Lineas_IVA.csv')}
POR = OrderedDict([
    ('periodo', 'Periodo de liquidación (ejercicio y mes del SII)'),
    ('expedicion', 'Fecha de expedición de la factura'),
    ('presentacion', 'Fecha de registro en el SII (para revisar plazos)'),
])
POR_CORTO = {'periodo': 'periodo', 'expedicion': 'fecha de expedición', 'presentacion': 'fecha de registro en el SII'}
LIBROS = OrderedDict([('ambos', 'Emitidas y recibidas'), ('emitidas', 'Solo emitidas'), ('recibidas', 'Solo recibidas')])
MESES_T = {'0A': 12, '1T': 3, '2T': 6, '3T': 9, '4T': 12}  # periodos no mensuales: el último mes que cubren
FMT_PCT = '0.00'
MAX_FILAS = 1_000_000  # lo que cabe en una hoja de Excel, con margen

# (columna del CSV, título en el Excel, tipo, ancho). Tipos: t texto, f fecha, e euros, p porcentaje
COLUMNAS = {
    'emitidas': [
        ('Sociedad', 'Sociedad', 't', 28), ('NIF_Titular', 'NIF sociedad', 't', 12),
        ('Ejercicio', 'Ejercicio', 't', 9), ('Periodo', 'Periodo', 't', 8),
        ('Num_Factura', 'Nº factura', 't', 18), ('Fecha_Expedicion', 'Fecha expedición', 'f', 11),
        ('Fecha_Operacion', 'Fecha operación', 'f', 11), ('Fecha_Presentacion', 'Registro en el SII', 'f', 11),
        ('Contraparte_ID', 'NIF / ID cliente', 't', 14), ('Contraparte_Pais', 'País', 't', 5),
        ('Contraparte_Nombre', 'Cliente', 't', 30), ('Tipo_Factura', 'Tipo', 't', 6),
        ('Tipo_Rectificativa', 'Rectif.', 't', 6), ('Clave_Regimen', 'Clave régimen', 't', 8),
        ('Base_Total', 'Base imponible', 'e', 14), ('Base_Exenta', 'Base exenta', 'e', 13),
        ('Base_No_Sujeta', 'No sujeta', 'e', 13), ('Cuota_Repercutida', 'Cuota repercutida', 'e', 14),
        ('Cuota_Recargo', 'Recargo equiv.', 'e', 12), ('Total_Factura', 'Total factura', 'e', 14),
        ('Estado', 'Estado SII', 't', 12), ('Descripcion', 'Descripción', 't', 40),
    ],
    'recibidas': [
        ('Sociedad', 'Sociedad', 't', 28), ('NIF_Titular', 'NIF sociedad', 't', 12),
        ('Ejercicio', 'Ejercicio', 't', 9), ('Periodo', 'Periodo', 't', 8),
        ('Num_Factura', 'Nº factura', 't', 18), ('Fecha_Expedicion', 'Fecha expedición', 'f', 11),
        ('Fecha_Operacion', 'Fecha operación', 'f', 11), ('Fecha_Registro_Contable', 'Registro contable', 'f', 11),
        ('Fecha_Presentacion', 'Registro en el SII', 'f', 11), ('Contraparte_ID', 'NIF / ID proveedor', 't', 14),
        ('Contraparte_Pais', 'País', 't', 5), ('Contraparte_Nombre', 'Proveedor', 't', 30),
        ('Tipo_Factura', 'Tipo', 't', 6), ('Tipo_Rectificativa', 'Rectif.', 't', 6),
        ('Clave_Regimen', 'Clave régimen', 't', 8), ('ISP', 'ISP', 't', 5),
        ('Base_Total', 'Base imponible', 'e', 14), ('Cuota_Soportada', 'Cuota soportada', 'e', 14),
        ('Cuota_ISP', 'Cuota ISP', 'e', 12), ('Cuota_Recargo', 'Recargo equiv.', 'e', 12),
        ('Cuota_Deducible', 'Cuota deducible', 'e', 14), ('Total_Factura', 'Total factura', 'e', 14),
        ('Estado', 'Estado SII', 't', 12), ('Descripcion', 'Descripción', 't', 40),
    ],
}
COLUMNAS_IVA = {
    'emitidas': [
        ('Sociedad', 'Sociedad', 't', 28), ('Num_Factura', 'Nº factura', 't', 18),
        ('Fecha_Expedicion', 'Fecha expedición', 'f', 11), ('Contraparte_ID', 'NIF / ID cliente', 't', 14),
        ('Contraparte_Nombre', 'Cliente', 't', 30), ('Grupo', 'Desglose', 't', 10),
        ('Tipo_Operacion', 'Operación', 't', 18), ('Causa_Exencion', 'Exención', 't', 9),
        ('Tipo_IVA', 'Tipo IVA %', 'p', 9), ('Base', 'Base', 'e', 14), ('Cuota', 'Cuota', 'e', 13),
        ('Tipo_Recargo', 'Recargo %', 'p', 9), ('Cuota_Recargo', 'Cuota recargo', 'e', 12),
    ],
    'recibidas': [
        ('Sociedad', 'Sociedad', 't', 28), ('Num_Factura', 'Nº factura', 't', 18),
        ('Fecha_Expedicion', 'Fecha expedición', 'f', 11), ('Contraparte_ID', 'NIF / ID proveedor', 't', 14),
        ('Contraparte_Nombre', 'Proveedor', 't', 30), ('Grupo', 'Desglose', 't', 8),
        ('Tipo_IVA', 'Tipo IVA %', 'p', 9), ('Base', 'Base', 'e', 14), ('Cuota', 'Cuota', 'e', 13),
        ('Tipo_Recargo', 'Recargo %', 'p', 9), ('Cuota_Recargo', 'Cuota recargo', 'e', 12),
        ('Bien_Inversion', 'Bien inversión', 't', 9),
    ],
}


class SinDatos(Exception):
    """No hay nada descargado que leer (falta la carpeta del consolidado)."""


# ------------------------------------------------------------------ fechas
def limite(texto, fin=False):
    """Fecha de un límite escrito por el usuario: «2026/03» (un mes), «15/03/2026» (un día) o «2026» (un año).
    fin=True da el último día del mes o del año. ValueError si no se entiende."""
    t = (texto or '').strip()
    m = re.fullmatch(r'(\d{4})[/-](\d{1,2})', t)
    if m:
        y, mes = int(m.group(1)), int(m.group(2))
        if not 1 <= mes <= 12:
            raise ValueError(texto)
        return date(y, mes, monthrange(y, mes)[1] if fin else 1)
    m = re.fullmatch(r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})', t)
    if m:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))  # ValueError si el día no existe
    m = re.fullmatch(r'(\d{4})', t)
    if m:
        return date(int(t), 12, 31) if fin else date(int(t), 1, 1)
    raise ValueError(texto)


def _mes(periodo):
    p = (periodo or '').strip().upper()
    if p.isdigit() and 1 <= int(p) <= 12:
        return int(p)
    return MESES_T.get(p)


def _fecha_iso(s):
    try:
        return date.fromisoformat((s or '').strip()[:10])
    except ValueError:
        return None


def fecha_de(fila, ix, por):
    """La fecha de una factura según el criterio elegido (None si no la tiene)."""
    if por == 'periodo':
        mes = _mes(fila[ix['Periodo']])
        ej = fila[ix['Ejercicio']].strip()
        return date(int(ej), mes, 1) if mes and ej.isdigit() else None
    return _fecha_iso(fila[ix['Fecha_Expedicion' if por == 'expedicion' else 'Fecha_Presentacion']])


def _plano(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]', '', s)


# ------------------------------------------------------------------ lectura
def carpeta_consolidado(cfg):
    base = (cfg.get('rutas') or {}).get('descargas_aeat') or ''
    for n in (C.CONSOLIDADO, 'CONSOLIDADO'):
        d = os.path.join(base, n)
        if os.path.isfile(os.path.join(d, 'SII_Sociedades.csv')):
            return d
    raise SinDatos('No hay nada descargado todavía: haz primero una descarga de Hacienda.')


def _leer(ruta):
    """(cabecera, índice por nombre, filas) de un CSV del consolidado; vacío si no existe."""
    if not os.path.isfile(ruta):
        return [], {}, []
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        filas = list(csv.reader(f, delimiter=';'))
    if not filas:
        return [], {}, []
    cab = filas[0]
    return cab, {c: i for i, c in enumerate(cab)}, filas[1:]


def control(dir_cons):
    """{NIF: fila de SII_Sociedades.csv como diccionario}: hasta qué mes está descargado cada libro."""
    cab, ix, filas = _leer(os.path.join(dir_cons, 'SII_Sociedades.csv'))
    return {f[ix['NIF']]: {c: (f[i] if i < len(f) else '') for c, i in ix.items()} for f in filas if f}


def filtrar(cab, ix, filas, op):
    """Las filas que cumplen los filtros de op (ver extraer)."""
    nifs = set(op['nifs']) if op.get('nifs') else None
    q = _plano(op.get('contraparte'))
    b = _plano(op.get('busca'))  # la búsqueda de la ventana: nº de factura, NIF o nombre
    out = []
    for f in filas:
        if len(f) < len(cab) or (nifs is not None and f[ix['NIF_Titular']] not in nifs):
            continue
        d = fecha_de(f, ix, op['por'])
        if d is None or not op['desde'] <= d <= op['hasta']:
            continue
        if q and q not in _plano(f[ix['Contraparte_ID']]) and q not in _plano(f[ix['Contraparte_Nombre']]):
            continue
        if b and b not in _plano(f[ix['Num_Factura']] + ' ' + f[ix['Contraparte_ID']] + ' ' + f[ix['Contraparte_Nombre']]):
            continue
        out.append(f)
    return out


def _valor(v, tipo):
    v = (v or '').strip()
    if tipo == 'f':
        return _fecha_iso(v)
    if tipo in ('e', 'p'):
        try:
            return float(v) if v else None
        except ValueError:
            return v
    return v


def _tabla(ix, filas, columnas):
    cols = [c for c in columnas if c[0] in ix]
    datos = [[_valor(f[ix[c[0]]], c[2]) for c in cols] for f in filas]
    return cols, datos


# ------------------------------------------------------------------ avisos de cobertura
def avisos(op, ctl, cfg, con_datos=None, con_facturas=None):
    """Lo que puede faltar en lo pedido: meses sin descargar o aún abiertos, sociedades sin datos.
    con_datos: {libro: NIF con alguna factura descargada}; con_facturas: NIF con alguna factura en lo pedido."""
    out = []
    desde_cfg = limite(str(cfg.get('desde') or C.DESDE_SII).replace('-', '/'))
    if op['desde'] < desde_cfg:
        out.append('Lo anterior a %s no está descargado (es el primer mes configurado; el SII empezó en 2017/07).'
                   % desde_cfg.strftime('%Y/%m'))
    hasta_mes = op['hasta'].strftime('%Y/%m')
    libros = ['emitidas', 'recibidas'] if op['libros'] == 'ambos' else [op['libros']]
    nombres = {s['nif']: s['nombre'] for s in cfg.get('sociedades') or []}
    for nif in op['nifs'] or list(nombres):
        fila = ctl.get(nif)
        nom = nombres.get(nif, nif)
        if not fila:
            out.append('%s: no hay nada descargado de esta sociedad.' % nom)
            continue
        for lib in libros:
            cerr = (fila.get('Rec_Cerrado_Hasta' if lib == 'recibidas' else 'Emi_Cerrado_Hasta') or '').strip()
            if not cerr and con_datos is not None and nif in con_datos.get(lib, ()):
                out.append('%s: hay %s descargadas, pero ningún mes consta como cerrado en el control de descargas '
                           '(sus descargas terminan con avisos): puede faltar algo.' % (nom, lib))
            elif not cerr:
                out.append('%s: no hay %s descargadas.' % (nom, lib))
            elif cerr < hasta_mes:
                out.append('%s: %s cerradas hasta %s; lo posterior puede estar incompleto (mes aún abierto o sin '
                           'descargar).' % (nom, lib, cerr))
    if con_facturas is not None:
        for nif in op['nifs'] or list(nombres):
            if nif in ctl and nif not in con_facturas:
                out.append('%s: ninguna factura en lo pedido.' % nombres.get(nif, nif))
    if op['por'] != 'periodo':
        out.append('Con %s, una factura puede estar declarada en un periodo posterior: si ese periodo no está '
                   'descargado, no aparece.' % POR_CORTO[op['por']])
    return out


# ------------------------------------------------------------------ Excel
def _formatos(cols):
    fm = {'f': INF.FMT_FECHA, 'e': INF.FMT_EUR, 'p': FMT_PCT}
    return {j: fm[c[2]] for j, c in enumerate(cols) if c[2] in fm}


def _procedencia(wb, op, resumen, avs, cfg, ctl):
    ws = wb.active
    ws.title = 'Procedencia'
    INF._titulo(ws, 'Facturas del SII · %s a %s' % (op['texto_desde'], op['texto_hasta']),
                'Extracción de lo descargado de la sede de la AEAT (libros registro del SII, solo consulta)',
                'Importes en euros')
    nombres = {s['nif']: s['nombre'] for s in cfg.get('sociedades') or []}
    socs = op['nifs'] or list(nombres)
    descargas = sorted({(ctl.get(n) or {}).get('Rec_Fecha_Descarga', '') for n in socs} - {''})
    filas = [
        ('Sociedades', '; '.join('%s (%s)' % (nombres.get(n, n), n) for n in socs) if op['nifs'] else
         'Todas (%d)' % len(socs)),
        ('Libros', LIBROS[op['libros']]),
        ('Filtrado por', POR[op['por']]),
        ('Desde', op['desde']),
        ('Hasta', op['hasta']),
        ('Cliente o proveedor', op.get('contraparte') or 'Todos'),
    ] + ([('Búsqueda', op['busca'])] if op.get('busca') else []) + [
        ('Facturas', ' · '.join('%s: %d' % (k.capitalize(), v['n']) for k, v in resumen.items())),
        ('Datos descargados de la AEAT', ', '.join(descargas) if descargas else 'sin fecha registrada'),
        ('Generado', datetime.now().strftime('%d/%m/%Y %H:%M')),
        ('Programa', 'Control SII %s' % __version__),
    ]
    r = 6
    for k, v in filas:
        ws.cell(r, 2, k).font = INF._f(color=INF.GRIS)
        c = ws.cell(r, 3, v)
        c.font = INF._f()
        c.alignment = Alignment(wrap_text=True, vertical='top', horizontal='left')
        if isinstance(v, date):
            c.number_format = INF.FMT_FECHA
        elif isinstance(v, str) and v.startswith('='):
            c.data_type = 's'
        r += 1
    r += 1
    ws.cell(r, 2, 'Qué puede faltar').font = INF._f(10, bold=True, color=INF.NAVY)
    r += 1
    for a in avs or ['Nada: todo lo pedido está descargado y cerrado.']:
        c = ws.cell(r, 2, a)
        c.font = INF._f()
        c.alignment = Alignment(wrap_text=False)
        r += 1
    r += 1
    ws.cell(r, 2, 'Las cifras son las registradas en el SII; no tienen por qué coincidir con lo declarado en los '
                  'modelos de IVA (prorratas, regularizaciones, operaciones no deducibles…).').font = INF._f(color=INF.GRIS)
    ws.column_dimensions['B'].width = 30
    ws.column_dimensions['C'].width = 90
    INF._impresion(ws, 3, 6)


def extraer(cfg, op, ruta=None, al_paso=None):
    """Escribe el Excel. op: nifs (lista o None = todas), libros (ambos|emitidas|recibidas), por
    (periodo|expedicion|presentacion), desde y hasta (date), texto_desde y texto_hasta (como los escribió el usuario),
    contraparte (texto o ''), desglose (bool). Devuelve (ruta del Excel o None si no hay facturas, resumen, avisos)."""
    dir_cons = carpeta_consolidado(cfg)
    ctl = control(dir_cons)
    libros = ['emitidas', 'recibidas'] if op['libros'] == 'ambos' else [op['libros']]
    datos, resumen, con_datos, con_facturas = {}, OrderedDict(), {}, set()
    for lib in libros:
        if al_paso:
            al_paso('Leyendo las facturas %s…' % lib)
        cab, ix, filas = _leer(os.path.join(dir_cons, FICHEROS[lib][0]))
        sel = filtrar(cab, ix, filas, op) if cab else []
        con_datos[lib] = {f[ix['NIF_Titular']] for f in filas if len(f) > ix.get('NIF_Titular', 0)} if cab else set()
        con_facturas |= {f[ix['NIF_Titular']] for f in sel}
        if len(sel) > MAX_FILAS:
            raise ValueError('Son %d facturas de %s: no caben en una hoja de Excel. Acota las fechas o las sociedades.'
                             % (len(sel), lib))
        datos[lib] = (ix, sel)
        bi = ix.get('Base_Total')
        ci = ix.get('Cuota_Repercutida' if lib == 'emitidas' else 'Cuota_Soportada')
        ti = ix.get('Total_Factura')
        suma = lambda i: sum(float(f[i] or 0) for f in sel) if i is not None else 0.0  # noqa: E731
        resumen[lib] = {'n': len(sel), 'base': suma(bi), 'cuota': suma(ci), 'total': suma(ti)}
    avs = avisos(op, ctl, cfg, con_datos, con_facturas)
    if not any(v['n'] for v in resumen.values()):
        return None, resumen, avs
    if al_paso:
        al_paso('Escribiendo el Excel (%s facturas)…' % format(sum(v['n'] for v in resumen.values()), ',').replace(',', '.'))

    wb = Workbook()
    _procedencia(wb, op, resumen, avs, cfg, ctl)
    # resumen por sociedad y libro
    filas_res = []
    for lib in libros:
        ix, sel = datos[lib]
        por_soc = OrderedDict()
        for f in sel:
            k = (f[ix['Sociedad']], f[ix['NIF_Titular']])
            a = por_soc.setdefault(k, [0, 0.0, 0.0, 0.0])
            a[0] += 1
            a[1] += float(f[ix['Base_Total']] or 0)
            a[2] += float(f[ix['Cuota_Repercutida' if lib == 'emitidas' else 'Cuota_Soportada']] or 0)
            a[3] += float(f[ix['Total_Factura']] or 0)
        for (soc, nif), a in por_soc.items():
            filas_res.append([soc, nif, lib.capitalize()] + a)
    INF._hoja(wb, 'Resumen', ['Sociedad', 'NIF', 'Libro', 'Facturas', 'Base imponible', 'Cuota IVA', 'Total'],
              filas_res, [34, 12, 11, 10, 16, 15, 16], {3: INF.FMT_NUM, 4: INF.FMT_EUR, 5: INF.FMT_EUR, 6: INF.FMT_EUR},
              nota='Por sociedad y libro', unidades='Importes en euros', total=[3, 4, 5, 6])
    for lib in libros:
        ix, sel = datos[lib]
        if not sel:
            continue
        cols, filas = _tabla(ix, sel, COLUMNAS[lib])
        tot = [j for j, c in enumerate(cols) if c[2] == 'e']
        INF._hoja(wb, lib.capitalize(), [c[1] for c in cols], filas, [c[3] for c in cols], _formatos(cols),
                  nota='Por %s, de %s a %s' % (POR_CORTO[op['por']], op['texto_desde'], op['texto_hasta']),
                  unidades='Importes en euros · una fila por factura', total=tot, rotulo='Facturas %s' % lib)
        if op.get('desglose'):
            cab_l, ix_l, lineas = _leer(os.path.join(dir_cons, FICHEROS[lib][1]))
            ids = {f[ix['ID']] for f in sel}
            lineas = [l for l in lineas if cab_l and len(l) >= len(cab_l) and l[ix_l['ID']] in ids]
            cols_l, filas_l = _tabla(ix_l, lineas, COLUMNAS_IVA[lib])
            INF._hoja(wb, '%s IVA' % lib.capitalize(), [c[1] for c in cols_l], filas_l, [c[3] for c in cols_l],
                      _formatos(cols_l), nota='Una fila por tipo de IVA de cada factura', unidades='Importes en euros',
                      total=[j for j, c in enumerate(cols_l) if c[2] == 'e'], rotulo='Desglose de IVA · %s' % lib)
    ruta = ruta or ruta_por_defecto(cfg, op)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    try:
        INF.guardar_libro(wb, ruta)
    except PermissionError:  # el de ese nombre está abierto en Excel: se guarda con la hora
        base, ext = os.path.splitext(ruta)
        ruta = '%s %s%s' % (base, datetime.now().strftime('%H%M%S'), ext)
        INF.guardar_libro(wb, ruta)
    return ruta, resumen, avs


def ruta_por_defecto(cfg, op):
    rutas = cfg.get('rutas') or {}
    d = rutas.get('informes') or os.path.join(cfg['carpeta_datos'], C.SUB_INFORMES)
    limpio = lambda s: re.sub(r'[\\/:*?"<>|]', '-', s)  # noqa: E731
    return os.path.join(d, 'Facturas SII %s a %s (%s).xlsx' % (limpio(op['texto_desde']), limpio(op['texto_hasta']),
                                                                POR_CORTO[op['por']]))


# ------------------------------------------------------------------ preguntas
def _hasta_propuesto(cfg):
    try:
        ctl = control(carpeta_consolidado(cfg))
    except SinDatos:
        ctl = {}
    meses = [v for f in ctl.values() for v in (f.get('Rec_Cerrado_Hasta'), f.get('Emi_Cerrado_Hasta')) if v]
    if meses:
        return max(meses)
    hoy = date.today()
    y, m = (hoy.year - 1, 12) if hoy.month == 1 else (hoy.year, hoy.month - 1)
    return '%d/%02d' % (y, m)


def _pedir_limite(texto, defecto, fin):
    while True:
        r = ui.preguntar(texto, defecto)
        try:
            return r, limite(r, fin)
        except ValueError:
            ui.error('No lo entiendo: escribe un mes (2026/03), un día (15/03/2026) o un año (2026).')


def preguntar(cfg):
    """Las preguntas del asistente. Devuelve op para extraer(), o None si no hay sociedades."""
    socs = cfg.get('sociedades') or []
    if not socs:
        ui.aviso('No hay sociedades configuradas.')
        return None
    ui.titulo('Excel por periodos', 'Las facturas del SII que te pidan (una auditoría, una inspección), en un Excel')
    ui.texto()
    ui.info('Usa lo ya descargado: no consulta a Hacienda. Si te piden meses sin descargar, descárgalos antes.')
    ui.texto()
    elegidas = ui.elegir_varios('¿De qué sociedades?', ['Sociedad', 'NIF'], [[s['nombre'], s['nif']] for s in socs])
    if not elegidas:
        ui.aviso('No has elegido ninguna sociedad.')
        return None
    libros = list(LIBROS)[ui.elegir('¿Qué libros?', list(LIBROS.values()), 1)]
    por = list(POR)[ui.elegir('¿Por qué fecha filtro?', list(POR.values()), 1)]
    hasta_def = _hasta_propuesto(cfg)
    td, d = _pedir_limite('Desde (un mes 2026/01, un día 15/01/2026 o un año)', hasta_def[:4] + '/01', False)
    while True:
        th, h = _pedir_limite('Hasta', hasta_def, True)
        if h >= d:
            break
        ui.error('«Hasta» es anterior a «Desde».')
    contra = ui.preguntar('Solo un cliente o proveedor (NIF o parte del nombre; deja vacío para todos)', '')
    desglose = ui.si_no('¿Añado el desglose por tipo de IVA (una fila por tipo de cada factura)?', False)
    return {'nifs': None if len(elegidas) == len(socs) else [socs[i]['nif'] for i in elegidas],
            'libros': libros, 'por': por, 'desde': d, 'hasta': h, 'texto_desde': td, 'texto_hasta': th,
            'contraparte': contra.strip(), 'desglose': desglose}


def abrir(ruta):
    if os.environ.get('CONTROLSII_SIN_VENTANAS'):
        return
    try:
        os.startfile(ruta)
    except OSError:
        pass
