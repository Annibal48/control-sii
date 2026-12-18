# -*- coding: utf-8 -*-
"""Modelo normalizado de la carpeta CONSOLIDADO (una fila por factura + una fila por tramo de IVA)."""
import csv, os, re
from collections import Counter, OrderedDict
from sii_comun import (leer_csv, escribir_csv, num, fnum, fecha, iso, num_factura_norm, r2)

CAB_REC = ['ID', 'Sociedad', 'NIF_Titular', 'Ejercicio', 'Periodo', 'Num_Factura', 'Num_Factura_Norm',
           'Fecha_Expedicion', 'Fecha_Operacion', 'Fecha_Registro_Contable', 'Fecha_Presentacion',
           'Fecha_Ult_Modificacion', 'Contraparte_ID', 'Contraparte_Tipo_ID', 'Contraparte_Pais',
           'Contraparte_Nombre', 'Tipo_Factura', 'Tipo_Rectificativa', 'Clave_Regimen', 'Clave_Regimen_Adic',
           'ISP', 'Bien_Inversion', 'Base_Total', 'Cuota_Soportada', 'Cuota_ISP', 'Cuota_Recargo',
           'Compensacion_REAGYP', 'Cuota_Deducible', 'Total_Factura', 'Importe_Total', 'Ejercicio_Deduccion',
           'Periodo_Deduccion', 'Estado', 'Estado_Cuadre', 'Factura_Modificada', 'Descripcion', 'Clave_Cruce',
           'Clave_Cruce_Fecha', 'Posible_Duplicado']
CAB_REC_IVA = ['ID', 'Sociedad', 'NIF_Titular', 'Ejercicio', 'Periodo', 'Num_Factura', 'Num_Factura_Norm',
               'Contraparte_ID', 'Contraparte_Nombre', 'Fecha_Expedicion', 'Tipo_Factura', 'Grupo', 'Linea',
               'Tipo_IVA', 'Base', 'Cuota', 'Tipo_Recargo', 'Cuota_Recargo', 'Bien_Inversion', 'Pct_REAGYP',
               'Compensacion_REAGYP', 'Clave_Cruce']
CAB_EMI = ['ID', 'Sociedad', 'NIF_Titular', 'Ejercicio', 'Periodo', 'Num_Factura', 'Num_Factura_Norm',
           'Fecha_Expedicion', 'Fecha_Operacion', 'Fecha_Presentacion', 'Fecha_Ult_Modificacion', 'Contraparte_ID',
           'Contraparte_Tipo_ID', 'Contraparte_Pais', 'Contraparte_Nombre', 'Tipo_Factura', 'Tipo_Rectificativa',
           'Clave_Regimen', 'Clave_Regimen_Adic', 'Tipo_Desglose', 'Base_Total', 'Base_S1', 'Base_S2_ISP',
           'Base_Exenta', 'Causas_Exencion', 'Base_No_Sujeta', 'Cuota_Repercutida', 'Cuota_Recargo',
           'Total_Factura', 'Importe_Total', 'Estado', 'Estado_Cuadre', 'Factura_Modificada', 'Descripcion',
           'Clave_Cruce', 'Clave_Cruce_Fecha', 'Posible_Duplicado']
CAB_EMI_IVA = ['ID', 'Sociedad', 'NIF_Titular', 'Ejercicio', 'Periodo', 'Num_Factura', 'Num_Factura_Norm',
               'Contraparte_ID', 'Contraparte_Nombre', 'Fecha_Expedicion', 'Tipo_Factura', 'Grupo', 'Linea',
               'Tipo_Operacion', 'Causa_Exencion', 'Tipo_IVA', 'Base', 'Cuota', 'Tipo_Recargo', 'Cuota_Recargo',
               'Clave_Cruce']

FICHEROS = {'rec': 'SII_Recibidas_Facturas.csv', 'rec_iva': 'SII_Recibidas_Lineas_IVA.csv',
            'emi': 'SII_Emitidas_Facturas.csv', 'emi_iva': 'SII_Emitidas_Lineas_IVA.csv'}
CABECERAS = {'rec': CAB_REC, 'rec_iva': CAB_REC_IVA, 'emi': CAB_EMI, 'emi_iva': CAB_EMI_IVA}


def _fmt(v):
    """Formato de los CSV consolidados: punto decimal, vacío si None."""
    if v is None:
        return ''
    if isinstance(v, float):
        return repr(round(v, 2))
    return str(v)


def _rate(s):
    v = num(s)
    return '' if v is None else repr(float(v))


class _Idx:
    def __init__(self, cab):
        self.ix = {}
        for i, c in enumerate(cab):
            self.ix.setdefault(re.sub(r'\s+', '', c), i)

    def g(self, row, name):
        i = self.ix.get(re.sub(r'\s+', '', name))
        return row[i].strip() if i is not None and i < len(row) else ''


def recibidas(nif, sociedad, cab, filas):
    X = _Idx(cab)
    filas = ordenar(X, filas)
    fact, lin = [], []
    for seq, r in enumerate(filas, 1):
        g = lambda n: X.g(r, n)
        _id = '%s-R-%06d' % (nif, seq)
        numf = g('Nº Serie + Nº Factura')
        norm = num_factura_norm(numf)
        nif_e = g('NIF Emisor')
        cid = nif_e or g('Identificador Emisor')
        ctipo = 'NIF' if nif_e else g('Tipo de Identificación Emisor')
        cpais = 'ES' if nif_e else g('Código País Emisor')
        fexp = fecha(g('Fecha Expedición'))
        base = cuota = cisp = crec = reag = 0.0
        isp = bien = False
        lineas = []
        for k in range(1, 13):
            t, b, c = g('(NO ISP) Tipo Impositivo %d' % k), g('(NO ISP) Base Imponible %d' % k), g('(NO ISP) Cuota Soportada %d' % k)
            tr, cr = g('(NO ISP) Tipo de Recargo de Equivalencia %d' % k), g('(NO ISP) Cuota Recargo Equivalencia %d' % k)
            pr, ir, bi = g('(NO ISP) Porcentaje Compensacion REAGYP(%%) %d' % k), g('(NO ISP) Importe Compensacion REAGYP %d' % k), g('(NO ISP) Bien Inversión %d' % k)
            if any([t, b, c, tr, cr, pr, ir]):
                base += fnum(b); cuota += fnum(c); crec += fnum(cr); reag += fnum(ir)
                bien = bien or bi == 'S'
                lineas.append(('NO ISP', k, _rate(t), fnum(b), fnum(c), _rate(tr), fnum(cr), bi, _rate(pr), fnum(ir)))
        for k in range(1, 13):
            t, b, c = g('(ISP) Tipo Impositivo(%%) %d' % k), g('(ISP) Base Imponible %d' % k), g('(ISP) Cuota Soportada %d' % k)
            tr, cr, bi = g('(ISP) Tipo Recargo Equivalencia(%%) %d' % k), g('(ISP) Cuota Recargo Equivalencia %d' % k), g('(ISP) Bien Inversión %d' % k)
            if any([t, b, c, tr, cr]):
                isp = True
                base += fnum(b); cisp += fnum(c); crec += fnum(cr)
                bien = bien or bi == 'S'
                lineas.append(('ISP', k, _rate(t), fnum(b), fnum(c), _rate(tr), fnum(cr), bi, '', 0.0))
        cded = fnum(g('Cuota Deducible'))
        total = base + cuota + crec + reag
        adic = ','.join(x for x in [g('Clave de Régimen Especial Adicional 1'), g('Clave de Régimen Especial Adicional 2')] if x)
        clave = '%s|%s|%s' % (nif, cid, norm)
        clave_f = clave + '|' + (fexp.strftime('%Y%m%d') if fexp else '')
        fact.append([_id, sociedad, nif, g('Ejercicio'), g('Periodo'), numf, norm, iso(fexp),
                     iso(fecha(g('Fecha Operacion'))), iso(fecha(g('Fecha Registro Contable'))),
                     iso(fecha(g('Fecha Presentación')), True), iso(fecha(g('Fecha Última Modificación')), True),
                     cid, ctipo, cpais, g('Nombre o Razón Social Factura Emisor'), g('Tipo de factura'),
                     g('Tipo de Factura Rectificativa'), g('Clave de Régimen Especial'), adic,
                     'S' if isp else 'N', 'S' if bien else 'N', r2(base), r2(cuota), r2(cisp), r2(crec), r2(reag),
                     r2(cded), r2(total), _fmt(num(g('Importe Total'))), g('Ejercicio de deducción'),
                     g('Periodo de deducción'), g('Estado'), g('Estado Cuadre'), g('Factura Modificada'),
                     g('Descripción Operación'), clave, clave_f, 'N'])
        for (grp, k, t, b, c, tr, cr, bi, pr, ir) in lineas:
            lin.append([_id, sociedad, nif, g('Ejercicio'), g('Periodo'), numf, norm, cid,
                        g('Nombre o Razón Social Factura Emisor'), iso(fexp), g('Tipo de factura'), grp, k, t,
                        r2(b), r2(c), tr, r2(cr), bi, pr, r2(ir), clave])
    _duplicados(fact, CAB_REC)
    return [[_fmt(v) for v in f] for f in fact], [[_fmt(v) for v in l] for l in lin]


def emitidas(nif, sociedad, cab, filas):
    X = _Idx(cab)
    filas = ordenar(X, filas)
    fact, lin = [], []
    for seq, r in enumerate(filas, 1):
        g = lambda n: X.g(r, n)
        _id = '%s-E-%06d' % (nif, seq)
        numf = g('Nº Serie + Nº Factura')
        norm = num_factura_norm(numf)
        nif_d = g('NIF Destinatario')
        cid = nif_d or g('Identificador Destinatario')
        ctipo = 'NIF' if nif_d else g('Tipo Identificación Destinatario')
        cpais = 'ES' if nif_d else g('Código Pais Destinatario')
        fexp = fecha(g('Fecha Expedición'))
        b_s1 = b_s2 = b_ex = b_ns = cuota = crec = 0.0
        causas, lineas = [], []
        for grp, pref, tipo_imp in (('Factura', '(Factura)', 'Tipo Impositivo'),
                                    ('Servicio', '(Servicio)', 'Tipo Impositivo(%)'),
                                    ('Bienes', '(Bienes)', 'Tipo Impositivo(%)')):
            tne = g('%s Tipo No Exenta' % pref)
            for lab, top in (('Importe no sujeto por artículo 7, 14, otros', 'No sujeta art. 7, 14, otros'),
                             ('Importe no sujeto por reglas de localización', 'No sujeta localización')):
                b = g('%s %s' % (pref, lab))
                if b:
                    b_ns += fnum(b)
                    lineas.append((grp, 0, top, '', 0.0, fnum(b), 0.0, '', 0.0))
            for k in range(1, 13):
                t = g('%s %s %d' % (pref, tipo_imp, k))
                b, c = g('%s Base Imponible %d' % (pref, k)), g('%s Cuota Repercutida %d' % (pref, k))
                tr, cr = g('%s Tipo de Recargo de Equivalencia %d' % (pref, k)), g('%s Cuota Recargo Equivalencia %d' % (pref, k))
                if any([t, b, c, tr, cr]):
                    if tne == 'S2':
                        b_s2 += fnum(b)
                    else:
                        b_s1 += fnum(b)
                    cuota += fnum(c); crec += fnum(cr)
                    lineas.append((grp, k, tne, '', fnum(t), fnum(b), fnum(c), _rate(tr), fnum(cr)))
            for k in range(1, 8):
                b, ca = g('%s Base Imponible Sujeta / Exenta %d' % (pref, k)), g('%s Causa Exenta %d' % (pref, k))
                if b or ca:
                    b_ex += fnum(b)
                    if ca and ca not in causas:
                        causas.append(ca)
                    lineas.append((grp, k, 'Exenta ' + ca, ca, 0.0, fnum(b), 0.0, '', 0.0))
        base = b_s1 + b_s2 + b_ex + b_ns
        total = base + cuota + crec
        adic = ','.join(x for x in [g('Clave de Régimen Especial Adicional 1'), g('Clave de Régimen Especial Adicional 2')] if x)
        clave = '%s|%s|%s' % (nif, cid, norm)
        clave_f = clave + '|' + (fexp.strftime('%Y%m%d') if fexp else '')
        fact.append([_id, sociedad, nif, g('Ejercicio'), g('Periodo'), numf, norm, iso(fexp),
                     iso(fecha(g('Fecha Operacion'))), iso(fecha(g('Fecha Presentación')), True),
                     iso(fecha(g('Fecha Última Modificación')), True), cid, ctipo, cpais,
                     g('Nombre o Razón Social Destinatario'), g('Tipo de factura'), g('Tipo de Factura Rectificativa'),
                     g('Clave de Régimen Especial'), adic, g('Tipo Deglose'), r2(base), r2(b_s1), r2(b_s2), r2(b_ex),
                     ','.join(causas), r2(b_ns), r2(cuota), r2(crec), r2(total), _fmt(num(g('Importe Total'))),
                     g('Estado'), g('Estado Cuadre'), g('Factura Modificada'), g('Descripción Operación'),
                     clave, clave_f, 'N'])
        for (grp, k, top, ca, t, b, c, tr, cr) in lineas:
            lin.append([_id, sociedad, nif, g('Ejercicio'), g('Periodo'), numf, norm, cid,
                        g('Nombre o Razón Social Destinatario'), iso(fexp), g('Tipo de factura'), grp, k, top, ca,
                        float(t), r2(b), r2(c), tr, r2(cr), clave])
    _duplicados(fact, CAB_EMI)
    return [[_fmt(v) for v in f] for f in fact], [[_fmt(v) for v in l] for l in lin]


def ordenar(X, filas):
    """Orden del consolidado: ejercicio, periodo, fecha de expedición, nº de factura."""
    def k(r):
        f = fecha(X.g(r, 'Fecha Expedición'))
        return (X.g(r, 'Ejercicio'), X.g(r, 'Periodo'), f or fecha('01-01-1900'), X.g(r, 'Nº Serie + Nº Factura'))
    return sorted(filas, key=k)


def _duplicados(fact, cab):
    i_cf, i_pd = cab.index('Clave_Cruce_Fecha'), cab.index('Posible_Duplicado')
    cnt = Counter(f[i_cf] for f in fact)
    for f in fact:
        f[i_pd] = 'S' if cnt[f[i_cf]] > 1 else 'N'


def nuevas_filas(nif, sociedad, cab_r, filas_r, cab_e, filas_e):
    """Las filas de los 4 CSV consolidados de una sociedad, regeneradas a partir de sus propios CSV."""
    nuevos = {}
    nuevos['rec'], nuevos['rec_iva'] = recibidas(nif, sociedad, cab_r, filas_r) if cab_r else ([], [])
    nuevos['emi'], nuevos['emi_iva'] = emitidas(nif, sociedad, cab_e, filas_e) if cab_e else ([], [])
    return nuevos


def actualizar_csvs(dir_cons, nif, sociedad, cab_r, filas_r, cab_e, filas_e, dir_out):
    """Sustituye en los 4 CSV consolidados las filas del NIF por las regeneradas y los escribe en dir_out.
    (La descarga ya no lo hace sociedad a sociedad: deja las filas pendientes y las fusiona al final, ver fusionar.)"""
    nuevos = nuevas_filas(nif, sociedad, cab_r, filas_r, cab_e, filas_e)
    cabs = CABECERAS
    res = {}
    for k, fn in FICHEROS.items():
        cab, filas = leer_csv(os.path.join(dir_cons, fn))
        cab = cab or cabs[k]
        i_nif = cab.index('NIF_Titular')
        resto = [f for f in filas if f[i_nif] != nif]
        todas = resto + nuevos[k]
        # orden: por NIF según aparición previa, luego ID
        orden_nif = []
        for f in filas:
            if f[i_nif] not in orden_nif:
                orden_nif.append(f[i_nif])
        if nif not in orden_nif:
            orden_nif.append(nif)
        pos = {n: i for i, n in enumerate(orden_nif)}
        todas.sort(key=lambda f: (pos.get(f[i_nif], 999), f[0]))
        escribir_csv(os.path.join(dir_out, fn), cab, todas)
        res[k] = (len(filas), len(todas), len([f for f in filas if f[i_nif] == nif]), len(nuevos[k]))
    return res


# ------------------------------------------------------------------ una sola reescritura al final de la descarga
PENDIENTE = 'consolidado_pendiente'  # en la carpeta de salida: las filas nuevas de cada sociedad, hasta fusionarlas


def guardar_pendiente(dir_out, nif, nuevos):
    """Deja en dir_out/consolidado_pendiente/<NIF>/ las filas nuevas de una sociedad, ordenadas por ID, para que la
    descarga reescriba los CSV consolidados una sola vez al terminar (fusionar) y no una vez por sociedad."""
    d = os.path.join(dir_out, PENDIENTE)
    for k, fn in FICHEROS.items():
        escribir_csv(os.path.join(d, nif, fn), CABECERAS[k], sorted(nuevos[k], key=lambda f: f[0]))
    with open(os.path.join(d, 'orden.txt'), 'a', encoding='utf-8') as f:  # las sociedades nuevas van al final, por orden
        f.write(nif + '\n')


def pendientes(dir_out):
    """{NIF: carpeta con sus filas nuevas} de las sociedades que ha dejado la descarga, en el orden en que llegaron."""
    d = os.path.join(dir_out, PENDIENTE)
    try:
        with open(os.path.join(d, 'orden.txt'), encoding='utf-8') as f:
            orden = [x.strip() for x in f if x.strip()]
    except OSError:
        return OrderedDict()
    return OrderedDict((nif, os.path.join(d, nif)) for nif in orden if os.path.isdir(os.path.join(d, nif)))


def _flujo(ruta):
    """Las filas de un CSV (';', UTF-8 con BOM), cabecera incluida, leídas en flujo: sin cargar el fichero en memoria."""
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding='utf-8-sig', newline='') as f:
        yield from csv.reader(f, delimiter=';')


class _Desordenado(Exception):
    """Las filas de una sociedad no están seguidas en el CSV consolidado: no se puede fusionar en una pasada."""


def fusionar(dir_cons, pend, dir_out):
    """Escribe en dir_out los 4 CSV consolidados con las filas de las sociedades de pend ({NIF: carpeta de
    guardar_pendiente}) en lugar de las que tenían, en una sola pasada y sin cargar los ficheros en memoria. Deja el
    orden de actualizar_csvs: las sociedades según aparecen (las nuevas al final, por orden de llegada) y cada una por
    ID. Si el consolidado no tiene las filas de cada sociedad seguidas, lo hace en memoria. Devuelve
    {clave: (filas antes, filas después)}."""
    res = {}
    for k, fn in FICHEROS.items():
        args = (os.path.join(dir_cons, fn), pend, fn, CABECERAS[k], os.path.join(dir_out, fn))
        try:
            res[k] = _fusionar_flujo(*args)
        except _Desordenado:
            res[k] = _fusionar_en_memoria(*args)
    return res


def _nif(fila, i):
    return fila[i] if i < len(fila) else ''


def _ajustar(cab_base, cab):
    """Función que pasa una fila con las columnas de cab_base (un consolidado de una versión anterior) a las de cab."""
    if cab_base == cab:
        return lambda f: f
    ix = [cab_base.index(c) if c in cab_base else None for c in cab]
    return lambda f: [f[i] if i is not None and i < len(f) else '' for i in ix]


def _copiar_pendiente(ruta, w):
    """Escribe con w las filas (sin la cabecera) del CSV pendiente de una sociedad; devuelve cuántas."""
    filas = _flujo(ruta)
    next(filas, None)
    n = 0
    for f in filas:
        w.writerow(f)
        n += 1
    return n


def _fusionar_flujo(ruta, pend, fn, cab, salida):
    filas = _flujo(ruta)
    cab_base = next(filas, None) or cab
    i_nif, ajustar = cab_base.index('NIF_Titular'), _ajustar(cab_base, cab)
    vistas, actual, antes, despues = set(), None, 0, 0
    os.makedirs(os.path.dirname(salida), exist_ok=True)
    with open(salida, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, delimiter=';', lineterminator='\r\n')
        w.writerow(cab)
        for fila in filas:
            antes += 1
            nif = _nif(fila, i_nif)
            if nif != actual:
                if nif in vistas:
                    raise _Desordenado(nif)
                vistas.add(nif)
                actual = nif
                if nif in pend:  # donde empezaba la sociedad van sus filas nuevas
                    despues += _copiar_pendiente(os.path.join(pend[nif], fn), w)
            if nif not in pend:
                w.writerow(ajustar(fila))
                despues += 1
        for nif, d in pend.items():
            if nif not in vistas:
                despues += _copiar_pendiente(os.path.join(d, fn), w)
    return antes, despues


def _fusionar_en_memoria(ruta, pend, fn, cab, salida):
    cab_base, filas = leer_csv(ruta)
    cab_base = cab_base or cab
    i_nif, ajustar = cab_base.index('NIF_Titular'), _ajustar(cab_base, cab)
    pos = OrderedDict()
    for nif in [_nif(f, i_nif) for f in filas] + list(pend):
        pos.setdefault(nif, len(pos))
    todas = [ajustar(f) for f in filas if _nif(f, i_nif) not in pend]
    for d in pend.values():
        todas += leer_csv(os.path.join(d, fn))[1]
    i = cab.index('NIF_Titular')
    todas.sort(key=lambda f: (pos.get(_nif(f, i), len(pos)), f[0]))
    escribir_csv(salida, cab, todas)
    return len(filas), len(todas)
