"""El libro de IVA tal como lo exporta cada programa contable, con las facturas inventadas de libros_erp.py.

Cada formato reproduce lo que publica el fabricante (o, si no lo publica, lo que se deduce de sus manuales): ficheros y
hojas, filas de título, títulos de columna literales y en su orden, una fila por factura, por tipo de IVA o por línea,
subtotales, signos y formato de fechas e importes. 'fuente' dice de dónde sale y 'confianza' si está documentado o
deducido. Lo que el programa deja vacío va vacío.

Claves de un formato: fichero(s), libros ('separados' · 'hojas' · 'juntos'), hoja(s), arriba (filas de título),
columnas [(título, dato) o (grupo, título, dato)] (o una lista por libro), combinar (celdas combinadas de la cabecera),
fila_tipos (la fila de la AEAT con el tipo de dato), por ('factura' · 'linea'), total_linea ('primera' · 'repetido' ·
'linea'), fecha, importe, signo, subtotal, total_final, final o generar (filas a medida). Los datos de cada columna
están en libros_erp.valor().
"""
import csv

from libros_erp import AUTOLIQUIDADAS, SOC, fecha_libro, fecha_txt, importe_txt


# ------------------------------------------------------------------ AEAT (formato electrónico de los libros registro)
_COBRO = 'Cobro (Operación Criterio de Caja de IVA y/o artículo 7.2.1º de Reglamento del IRPF)'
_PAGO = 'Pago (Operación Criterio de Caja de IVA y/o artículo 7.2.1º de Reglamento del IRPF)'
AEAT_E = [('Autoliquidación', 'Ejercicio', 'ejercicio'), ('Autoliquidación', 'Periodo', 'periodo'),
          ('Actividad', 'Código', '=A'), ('Actividad', 'Tipo', '=01'), ('Actividad', 'Grupo o Epígrafe del IAE', '=722'),
          ('Tipo de Factura', 'tipo_factura'), ('Concepto de Ingreso', None), ('Ingreso Computable', None),
          ('Fecha\nExpedición', 'fexp'), ('Fecha\nOperación', None),
          ('Identificación de la Factura', 'Serie', 'serie'), ('Identificación de la Factura', 'Número', 'numero'),
          ('Identificación de la Factura', 'Número-Final', None),
          ('NIF Destinatario', 'Tipo', 'nif_tipo'), ('NIF Destinatario', 'Código País', 'pais_ext'),
          ('NIF Destinatario', 'Identificación', 'nif'), ('Nombre Destinatario', 'nombre'),
          ('Clave de Operación', 'clave_op'), ('Calificación de la Operación', 'calificacion'),
          ('Operación Exenta', 'exenta'), ('Total Factura', 'total'), ('Base\nImponible', 'base'),
          ('Tipo\nde IVA', 'tipo'), ('Cuota IVA\nRepercutida', 'cuota'), ('Tipo de\nRecargo Eq.', 're_tipo'),
          ('Cuota Recargo Eq.', 're'),
          (_COBRO, 'Fecha', None), (_COBRO, 'Importe', None), (_COBRO, 'Medio Utilizado', None),
          (_COBRO, 'Identificación Medio Utilizado', None), ('Tipo Retención del IRPF', None),
          ('Importe Retenido del IRPF', None), ('Registro Acuerdo Facturación', None),
          ('Inmueble', 'Situación', None), ('Inmueble', 'Referencia Catastral', None),
          ('Refrencia Externa', None)]  # sic: así viene en la plantilla
AEAT_R = [('Autoliquidación', 'Ejercicio', 'ejercicio'), ('Autoliquidación', 'Periodo', 'periodo'),
          ('Actividad', 'Código', '=A'), ('Actividad', 'Tipo', '=01'), ('Actividad', 'Grupo o Epígrafe del IAE', '=722'),
          ('Tipo de Factura', 'tipo_factura'), ('Concepto de Gasto', None), ('Gasto Deducible', None),
          ('Fecha\nExpedición', 'fexp'), ('Fecha\nOperación', None),
          ('Identificación Factura del Expedidor', '(Serie-Número)', 'num'),
          ('Identificación Factura del Expedidor', 'Número-Final', None), ('Fecha Recepción', 'fcont'),
          ('Número Recepción', 'asiento'), ('Número Recepción Final', None),
          ('NIF Expedidor', 'Tipo', 'nif_tipo'), ('NIF Expedidor', 'Código País', 'pais_ext'),
          ('NIF Expedidor', 'Identificación', 'nif'), ('Nombre Expedidor', 'nombre'),
          ('Clave de Operación', 'clave_op'), ('Bien de Inversión', '=N'), ('Inversión del Sujeto Pasivo', 'isp'),
          ('Deducible en Periodo Posterior', '=N'), ('Periodo Deducción', 'Ejercicio', 'ejercicio'),
          ('Periodo Deducción', 'Periodo', 'periodo'), ('Total Factura', 'total'), ('Base\nImponible', 'base'),
          ('Tipo\nde IVA', 'tipo'), ('Cuota IVA\nSoportado', 'cuota'), ('Cuota Deducible', 'cuota'),
          ('Tipo de\nRecargo Eq.', 're_tipo'), ('Cuota Recargo Eq.', 're'),
          (_PAGO, 'Fecha', None), (_PAGO, 'Importe', None), (_PAGO, 'Medio Utilizado', None),
          (_PAGO, 'Identificación Medio Utilizado', None), ('Tipo Retención del IRPF', None),
          ('Importe Retenido del IRPF', None), ('Registro Acuerdo Facturación', None),
          ('Inmueble', 'Situación', None), ('Inmueble', 'Referencia Catastral', None),
          ('RefErencia Externa', None)]  # sic


def _con_irpf(cols):
    """Libros unificados con IRPF: se rellenan el tipo y el importe de la retención (una vez por factura)."""
    dato = {'Tipo Retención del IRPF': 'irpf_tipo', 'Importe Retenido del IRPF': 'retencion'}
    return [(c[0], dato[c[0]]) if c[0] in dato else c for c in cols]


# ------------------------------------------------------------------ Odoo (OCA l10n_es_vat_book, versiones 16 a 19)
_CAJA = 'Cobro (Operación Criterio de Caja)'
ODOO_E = [('Autoliquidación', 'Ejercicio', 'ejercicio_txt'), ('Autoliquidación', 'Periodo', 'trimestre'),
          ('Actividad', 'Código', None), ('Actividad', 'Tipo', None), ('Actividad', 'Grupo o Epígrafe del IAE', None),
          ('Tipo de factura', None), ('Concepto de Ingreso', None), ('Ingreso Computable', None),
          ('Fecha Expedición', 'fexp'), ('Fecha Operación', None),
          ('Identificación de la Factura', 'Serie', None), ('Identificación de la Factura', 'Número', 'num'),
          ('Identificación de la Factura', 'Número-Final', None),
          ('NIF Destinatario', 'Tipo', 'nif_tipo'), ('NIF Destinatario', 'Código País', 'pais_ext'),
          ('NIF Destinatario', 'Identificación', 'nif_sin_pais'), ('Nombre Destinatario', 'nombre'),
          ('Clave de Operación', None), ('Calificación de la operación', None), ('Operación Exenta', None),
          ('Total Factura', 'liquido'), ('Base Imponible', 'base'), ('Tipo de IVA', 'tipo'),
          ('Cuota IVA Repercutida', 'cuota'), ('Tipo de Recargo Eq.', 're_tipo'), ('Cuota Recargo Eq.', 're'),
          (_CAJA, 'Fecha', None), (_CAJA, 'Importe', None), (_CAJA, 'Medio Utilizado', None),
          (_CAJA, 'Identificación Medio Utilizado', None), ('Tipo de Retención del IRPF', 'irpf_tipo'),
          ('Importe Retenido del IRPF', 'retencion')]
_CAJA_R = 'Pago (Operación Criterio de Caja)'
ODOO_R = [('Autoliquidación', 'Ejercicio', 'ejercicio_txt'), ('Autoliquidación', 'Periodo', 'trimestre'),
          ('Actividad', 'Código', None), ('Actividad', 'Tipo', None), ('Actividad', 'Grupo o Epígrafe del IAE', None),
          ('Tipo de factura', None), ('Concepto de Gasto', None), ('Gasto Deducible', None),
          ('Fecha Expedición', 'fexp'), ('Fecha Operación', 'fcont'),
          ('Identificación Factura del Expedidor', '(Serie-Número)', 'num'),
          ('Identificación Factura del Expedidor', 'Número-Final', None),
          ('Fecha Recepción', None), ('Número Recepción', 'interno'), ('Número Recepción Final', None),
          ('NIF Expedidor', 'Tipo', 'nif_tipo'), ('NIF Expedidor', 'Código País', 'pais_ext'),
          ('NIF Expedidor', 'Identificación', 'nif_sin_pais'), ('Nombre Expedidor', 'nombre'),
          ('Clave de Operación', None), ('Bien de Inversión', None), ('Inversión del Sujeto Pasivo', None),
          ('Deducible en Periodo Posterior', None), ('Periodo Deducción', 'Ejercicio', 'ejercicio'),
          ('Periodo Deducción', 'Periodo', 'trimestre'), ('Total Factura', 'liquido'), ('Base Imponible', 'base'),
          ('Tipo de IVA', 'tipo'), ('Cuota IVA Soportado', 'cuota'), ('Cuota Deducible', 'cuota'),
          ('Tipo de Recargo Eq.', 're_tipo'), ('Cuota Recargo Eq.', 're'),
          (_CAJA_R, 'Fecha', None), (_CAJA_R, 'Importe', None), (_CAJA_R, 'Medio Utilizado', None),
          (_CAJA_R, 'Identificación Medio Utilizado', None), ('Tipo de Retención del IRPF', 'irpf_tipo'),
          ('Importe Retenido del IRPF', 'retencion'), ('Registro Acuerdo Facturación', None)]


# ------------------------------------------------------------------ a3ASESOR (Listado de Facturas)
def _final_a3(fmt, libro, facturas, campos):
    """Al final: una fila en blanco, «Total Período» con una fila por tipo de IVA, otra en blanco y «Total Facturas»."""
    n, ib, it, ic = len(campos), campos.index('base'), campos.index('tipo'), campos.index('cuota')
    por_tipo = {}
    for f in facturas:
        for l in f['lineas']:
            b, c = por_tipo.get(l[0], (0.0, 0.0))
            por_tipo[l[0]] = (round(b + l[1], 2), round(c + l[2], 2))
    out = [[None] * n]
    for k, (t, (b, c)) in enumerate(sorted(por_tipo.items())):
        f = [None] * n
        f[0] = 'Total Período' if k == 0 else None
        f[ib], f[it], f[ic] = b, ('%.1f' % t).replace('.', ','), c  # el % de los totales va como texto
        out.append(f)
    f = [None] * n
    f[0], f[ib], f[ic] = ('Total Facturas', round(sum(b for b, _ in por_tipo.values()), 2),
                          round(sum(c for _, c in por_tipo.values()), 2))
    return out + [[None] * n, f]


_A3_E = [('NºOrden', 'orden'), ('N.Referencia', 'asiento'), ('Núm.Fact.', 'num'), ('Fecha', 'fexp'), ('Concepto', None),
         ('N.I.F.', 'nif'), ('Destinatario', 'nombre'), ('Base Imponible', 'base'), ('%IVA', 'tipo'), ('Cuota', 'cuota')]
_A3_R = [('NºOrd', 'orden'), ('NºFact.', 'num'), ('Fecha', 'fexp'), ('Concepto', 'su_fra'), ('N.I.F.', 'nif'),
         ('Expedidor', 'nombre'), ('Base Imponible', 'base'), ('%IVA', 'tipo'), ('%Rec', 're_tipo'), ('Cuota', 'cuota')]


# ------------------------------------------------------------------ Holded
HOLDED_E = [('Núm', 'orden'), ('Ejercicio', 'ejercicio'), ('Periodo', 'trimestre'), ('Código*', None), ('Tipo*', None),
            ('Grupo o epígrafe del IAE*', None), ('Fecha expedición', 'fexp'), ('Fecha operación', 'fexp'),
            ('Serie', 'serie'), ('Número', 'numero'), ('Cuenta', 'cuenta'), ('Contacto', 'nombre'),
            ('Clave de operación', 'clave_op'), ('NIF*', None), ('Código país', 'pais'), ('Identificación', 'nif'),
            ('Forma de pago', '=Transferencia'), ('Base imponible', 'base'), ('IVA', 'cuota'), ('Retención', 'retencion'),
            ('Rec. de eq.', 're'), ('Total', 'liquido'), ('Pagado', 'liquido')]
HOLDED_R = [('Núm', 'orden'), ('Número de recepción*', None), ('Número de recepción final*', None),
            ('Ejercicio', 'ejercicio'), ('Periodo', 'trimestre'), ('Código*', None), ('Tipo*', None),
            ('Grupo o epígrafe del IAE*', None), ('Fecha emisión', 'fexp'), ('Fecha operación', 'fexp'),
            ('Fecha contable', 'fcont'), ('Tipo', 'tipo_factura'), ('Serie', 'serie'), ('Número', 'numero'),
            ('Cuenta', 'cuenta'), ('Contacto', 'nombre'), ('Clave de operación', 'clave_op'), ('Bien de inversión', '=N'),
            ('Inversión del sujeto pasivo', 'isp'), ('Deducible del periodo posterior', '=N'),
            ('Ejercicio deducción', 'ejercicio'), ('Periodo deducción', 'trimestre'), ('Tipo*', None),
            ('Código país', 'pais'), ('Identificación', 'nif'), ('Forma de pago', '=Transferencia'),
            ('Base imponible', 'base'), ('Prorrata', None), ('IVA soportado', 'cuota'), ('IVA deducible', 'cuota'),
            ('Retención', 'retencion'), ('Rec. de eq.', 're'), ('Total', 'liquido'), ('Cobrado', 'liquido')]

# ------------------------------------------------------------------ ContaSol (formato Excel de IVR / IVS)
CONTASOL = ([('Código', 'orden'), ('Libro de IVA', '=1'), ('Fecha', 'fcont'), ('Cuenta', 'cuenta'), ('Factura', 'num'),
             ('Nombre', 'nombre'), ('C.I.F.', 'nif'), ('Tipo de operación', 'tipo_operacion')]
            + [('Base %d' % k, 'base%d' % k) for k in (1, 2, 3)] + [('%% de IVA %d' % k, 'tipo%d' % k) for k in (1, 2, 3)]
            + [('%% de recargo %d' % k, 're_tipo%d' % k) for k in (1, 2, 3)]
            + [('Importe de IVA %d' % k, 'cuota%d' % k) for k in (1, 2, 3)]
            + [('Importe de recargo %d' % k, 're%d' % k) for k in (1, 2, 3)]
            + [('Total', 'total'), ('Porcentaje de retención', 'irpf_tipo'), ('Importe de retención', 'retencion'),
               ('Fecha de expedición de la factura', 'fexp'), ('Clave de operación', 'clave_op')])


# ------------------------------------------------------------------ Business Central (localización española)
def _bc_documento(f, libro, n):
    """Nº de documento de BC: en ventas, el de la factura; en compras, el número interno (el del proveedor va en
    «External Document No.»)."""
    return f['num'] if libro == 'E' else 'FR26-%04d' % n


def _bc(fmt, libro, facturas):
    """Sales / Purchases Invoice Book: bloques por serie con su fila «Total», total general, bloque «No Taxable VAT»
    (solo base) y, con la opción de autofacturas, las de las compras con inversión del sujeto pasivo (con el nombre y
    el CIF de la propia empresa, también en ventas)."""
    ventas = libro == 'E'
    n_cols = len(fmt['columnas'][libro])
    fecha = lambda d: fecha_txt(d, fmt['fecha'])  # noqa: E731

    def fila(tipo_doc, doc, f, base, tipo, ec, cuota, ext=None, nombre=None, nif=None):
        r = [tipo_doc, doc, fecha(fecha_libro(f, libro))]
        r += [fecha(f['fexp'])] if ventas else [fecha(f['fexp']), fecha(f['fexp'])]
        r += [ext, nombre or f['nombre']] + [None] * (2 if ventas else 1)  # «Name» ocupa 3 celdas (2 en compras)
        r += [nif or f['nif'], base]
        if ventas:
            r += [tipo or None, ec or None, round(cuota, 2) or None]
        else:
            r += [None, tipo or None, None, ec or None, None, round(cuota, 2) or None]
        return r + [round(base + cuota, 2)]

    def total(etiqueta, rs):  # base (columna 9), «Amount» y «Total»
        r = [etiqueta] + [None] * (n_cols - 1)
        for i in (9, -2, -1):
            r[i] = round(sum(x[i] or 0 for x in rs), 2)
        return r

    facturas = sorted(facturas, key=lambda x: (fecha_libro(x, libro), x['num']))
    exentas = [f for f in facturas if f['clase'] == 'exenta']
    bloques, autos = {}, []
    for n, f in enumerate(facturas, 1):
        if f['clase'] == 'exenta':
            continue
        serie = f['serie'] if ventas else 'FR26-'
        tipo_doc = 'Corrective Invoice' if f['clase'] == 'abono' else 'Invoice'
        auto = not ventas and f['clase'] in AUTOLIQUIDADAS and fmt.get('autofacturas')
        for l in f['lineas']:
            if auto:  # la del proveedor, a cero; la autofactura, aparte
                bloques.setdefault(serie, []).append(fila(tipo_doc, _bc_documento(f, libro, n), f, l[1], 0, 0, 0,
                                                          ext=f['num']))
            else:
                cuota = l[2] + l[4]  # el recargo va sumado en «Amount» (EC% solo da el tipo)
                bloques.setdefault(serie, []).append(fila(tipo_doc, _bc_documento(f, libro, n), f, l[1], l[0], l[3],
                                                          cuota, ext=('PED-%04d' % n) if ventas else f['num']))
        if auto:
            autos.append(f)
    if ventas and fmt.get('autofacturas'):  # las autofacturas salen también en el libro de ventas
        autos = [f for f in fmt.get('_compras', []) if f['clase'] in AUTOLIQUIDADAS]
    out = []
    for serie, rs in bloques.items():
        out += [[serie] + [None] * (n_cols - 1)] + rs + [total('Total', rs)]
    if autos and fmt.get('autofacturas'):  # autofacturas (en los dos libros, con los datos de la propia empresa)
        soc = fmt.get('_sociedad', SOC)
        rs = [fila('Invoice', 'AF26-%04d' % k, f, l[1], l[0], 0, l[2], ext=f['num'], nombre=soc['nombre'], nif=soc['nif'])
              for k, f in enumerate(autos, 1) for l in f['lineas']]
        out += [['AF26-'] + [None] * (n_cols - 1)] + rs + [total('Total', rs)]
    todas = [r for r in out if r[1] and r[0] not in ('Total',)]
    out.append(total('Total', todas))
    if exentas:
        out.append(['No Taxable VAT'] + [None] * (n_cols - 1))
        for f in exentas:
            r = fila('Invoice', _bc_documento(f, libro, 0), f, f['base'], 0, 0, 0)
            out.append(r[:10] + [None] * (n_cols - 10))
    return out


BC_E = [('', None), ('Document No.', None), ('VAT Date', None), ('Expedition Date', None),
        ('External Document No.', None), ('Name', None), ('', None), ('', None), ('VAT Registration', None),
        ('Base', None), ('VAT%', None), ('EC%', None), ('Amount', None), ('Total', None)]
BC_R = [('', None), ('Document No.', None), ('VAT Date', None), ('Document Date', None), ('Expedition Date', None),
        ('External Document No.', None), ('Name', None), ('', None), ('VAT Registration', None), ('Base', None),
        ('Non-Ded. VAT%', None), ('VAT%', None), ('Non-Ded. VAT Base', None), ('EC%', None),
        ('Non-Ded. VAT Amount', None), ('Amount', None), ('Total', None)]

BC_ES = [('', 'tipo_doc'), ('Nº documento', 'doc'), ('Fecha registro', 'fcont'), ('Fecha expe.', 'fexp'),
         ('Nº documento externo', 'ext'), ('Nombre', 'nombre'), ('CIF/NIF', 'nif'), ('Base', 'base'), ('% IVA', 'tipo'),
         ('% RE', 're_tipo'), ('Importe', 'cuota_re'), ('Total', 'total_linea'), ('No.Serie', 'serie_bc')]


def _bc_es(fmt, libro, facturas):
    """La versión en español (copia de un partner): una fila por tipo, sin bloques; el recargo, sumado en «Importe»."""
    out = []
    for n, f in enumerate(sorted(facturas, key=lambda x: (fecha_libro(x, libro), x['num'])), 1):
        for l in f['lineas']:
            cuota = l[2] + l[4]
            out.append(['Abono' if f['clase'] == 'abono' else 'Factura', _bc_documento(f, libro, n),
                        fecha_txt(fecha_libro(f, libro), fmt['fecha']), fecha_txt(f['fexp'], fmt['fecha']),
                        ('PED-%04d' % n) if libro == 'E' else f['num'], f['nombre'], f['nif'], l[1],
                        None if f['clase'] == 'exenta' else l[0], l[3] or None, round(cuota, 2) or None,
                        round(l[1] + cuota, 2),
                        ('VABO' if f['clase'] == 'abono' else 'VFAC') if libro == 'E' else 'CFAC'])
    return out


# ------------------------------------------------------------------ NetSuite (SuiteTax, workbook de España)
_NS_CODIGO = {21: 'S-ES', 10: 'R-ES', 4: 'R2-ES', 0: 'Z-ES'}


def _netsuite(fmt, libro, facturas):
    """Book of Issued / Received Invoices for Spain: una fila por línea de la transacción (artículo) y código de
    impuesto; el total y el impuesto total, repetidos en cada fila; el recargo con su propio código (y la base
    repetida); en emitidas, la cuota en negativo."""
    out = []
    for f in sorted(facturas, key=lambda x: (fecha_libro(x, libro), x['num'])):
        abono = f['clase'] == 'abono'
        tipo = ('Credit Memo' if abono else 'Invoice') if libro == 'E' else ('Bill Credit' if abono else 'Bill')
        signo_cuota = -1 if libro == 'E' else 1
        nif = 'ES' + f['nif'] if f['pais'] == 'ES' else f['nif']
        detalles = []
        for l in f['lineas']:
            partes = [0.6, 0.4] if abs(l[1]) >= 1000 else [1.0]  # dos artículos en las facturas grandes
            for p in partes:
                b = round(l[1] * p, 2)
                if f['clase'] == 'intracomunitaria':
                    codigo = 'ES-ES'
                elif f['clase'] == 'isp':
                    codigo = 'RC-ES'
                elif f['clase'] == 'exenta':
                    codigo = 'EZ-ES'
                else:
                    codigo = _NS_CODIGO[l[0]]
                detalles.append((codigo, l[0], b, round(l[2] * p, 2)))
                if l[3]:  # recargo de equivalencia: otro código, con la misma base
                    detalles.append(('SC3-ES', l[3], b, round(l[4] * p, 2)))
        impuesto_total = round(sum(d[3] for d in detalles), 2)
        for codigo, tipo_iva, b, c in detalles:
            out.append([tipo, '%s #%s' % (tipo, f['num']), f['nombre'], fmt.get('_sociedad', SOC)['nombre'], nif,
                        'VAT_ES:' + codigo,
                        '%.2f%%' % tipo_iva, b, signo_cuota * c, f['total'], signo_cuota * impuesto_total,
                        fecha_txt(fecha_libro(f, libro), fmt['fecha']), fecha_txt(fecha_libro(f, libro), fmt['fecha']),
                        'Servicios de transporte' if libro == 'E' else None, 'Primary Accounting Book'])
    # los valores que empiezan por «-» llevan un apóstrofo delante (para que Excel no los tome por fórmulas)
    return [[("'%.2f" % v) if isinstance(v, float) and v < 0 else v for v in r] for r in out]


NETSUITE = [('Transaction Type', None), ('Transaction', None), ('Entity', None), ('Tax Detail: Subsidiary', None),
            ('Entity Tax Reg. Number', None), ('Tax Code', None), ('Tax Rate', None),
            ('Tax Base (Foreign Currency)', None), ('Tax Amount', None), ('Total Amount (Transaction Currency)', None),
            ('Tax Total', None), ('Date', None), ('Tax Point Date', None), ('Memo', None), ('Accounting Book', None)]


# ------------------------------------------------------------------ SAP ECC / S/4HANA (RFUMSV00, lista ALV)
def _sap(fmt, libro, facturas):
    """Output / Input Tax: Line Items. Una fila por documento y código de impuesto; el recargo, partida propia con la
    base repetida; el repercutido en negativo; los negativos con el menos detrás. En la lista de repercutido van
    también las autorrepercusiones (ESA) de las compras con inversión del sujeto pasivo. Al final, un resumen por
    código que no son facturas."""
    imp = lambda x: importe_txt(x, 'sap')  # noqa: E731
    signo = -1 if libro == 'E' else 1
    fecha = lambda d: fecha_txt(d, '%d.%m.%Y')  # noqa: E731
    out, codigos = [], {}
    docs = sorted(facturas, key=lambda x: (fecha_libro(x, libro), x['num']))
    if libro == 'E':
        docs += [dict(f, _esa=True) for f in fmt['_compras'] if f['clase'] in AUTOLIQUIDADAS]
    for n, f in enumerate(docs, 1):
        esa = f.get('_esa')
        doc = f['num'] if libro == 'E' and not esa else '51%08d' % (FAC_R.index(f['id']) + 1)
        cuenta = '' if esa else ('1%05d' if libro == 'E' else '2%05d') % (n + 40)
        for l in f['lineas']:
            partidas = [('ES' if esa else 'A1' if l[0] == 21 else 'A2' if l[0] == 10 else 'A0', l[1], l[2])]
            if libro == 'R' and f['clase'] in AUTOLIQUIDADAS:
                partidas = [('ESE', l[1], l[2])]
            elif esa:
                partidas = [('ESA', l[1], l[2])]
            if l[3]:
                partidas.append(('R1', l[1], l[4]))  # recargo: misma base
            for codigo, b, c in partidas:
                codigos.setdefault(codigo, [0.0, 0.0])
                codigos[codigo][0] += signo * b
                codigos[codigo][1] += signo * c
                out.append([doc, fecha(fecha_libro(f, 'R' if esa else libro)), fecha(f['fexp']), f['num'], codigo,
                            cuenta, f['nombre'], ('ES' + f['nif']) if f['pais'] == 'ES' else f['nif'], imp(signo * b),
                            imp(signo * c)])
    n_cols = len(out[0]) if out else 10
    out.append([None] * n_cols)
    out.append(['%s Tax: Summary by Tax Code' % ('Output' if libro == 'E' else 'Input')] + [None] * (n_cols - 1))
    out.append(['Tax Code', 'Name for value-added tax', 'Tax Base Amount',
                '%s Tax Amount' % ('Output' if libro == 'E' else 'Input')] + [None] * (n_cols - 4))
    for codigo, (b, c) in sorted(codigos.items()):
        out.append([codigo, 'IVA %s' % codigo, imp(b), imp(c)] + [None] * (n_cols - 4))
    return out


FAC_R = ['R1', 'R2', 'R3', 'R4', 'R5', 'R6', 'R7', 'R8', 'R9']
SAP_E = [('Document Number', None), ('Posting Date', None), ('Document Date', None), ('Reference', None),
         ('Tax Code', None), ('Customer', None), ('Name', None), ('VAT Registration No.', None),
         ('Tax Base Amount', None), ('Output Tax Amount', None)]
SAP_R = SAP_E[:5] + [('Vendor', None)] + SAP_E[6:9] + [('Input Tax Amount', None)]


# ------------------------------------------------------------------ los formatos
FORMATOS = {
    'generico': {
        'programa': 'Hoja de cálculo genérica: títulos en español, una fila por factura', 'confianza': 'referencia',
        'fichero': {'E': 'Libro emitidas.xlsx', 'R': 'Libro recibidas.xlsx'},
        'columnas': [('Fecha factura', 'fexp'), ('Fecha registro', 'fcont'), ('Nº factura', 'num'), ('NIF', 'nif'),
                     ('Nombre', 'nombre'), ('Base imponible', 'base'), ('Cuota IVA', 'cuota'), ('Total', 'total')],
    },
    'aeat': {
        'programa': 'AEAT · Libros registro de IVA en formato electrónico (plantilla de personas jurídicas). '
                    'También lo exportan A3ERP («formato normalizado», agrupado) y a3ASESOR («Formato 3.11»)',
        'fuente': 'sede.agenciatributaria.gob.es: Formato_Electronico_Comun_Libros_Registro_IVA_IRPF.pdf (18-02-2026), '
                  'LSI.xlsx (01-01-2026) y PLANTILLA_LIBROS_Pers_Juridicas.xlsx (09-09-2026). Wolters Kluwer (a3responde)',
        'confianza': 'documentado',
        'libros': 'hojas', 'fichero': '2026%sCArbea Logistica SL.xlsx' % SOC['nif'],
        'hoja': {'E': 'EXPEDIDAS', 'R': 'RECIBIDAS'}, 'hojas_vacias': ['BIENES-INVERSIÓN'],
        'columnas': {'E': AEAT_E, 'R': AEAT_R}, 'combinar': True, 'fila_tipos': True,
        'por': 'linea', 'total_linea': 'linea',
    },
    'aeat_irpf': {
        'programa': 'AEAT · Libros registro unificados de IVA e IRPF (hojas EXPEDIDAS_INGRESOS y RECIBIDAS_GASTOS)',
        'fuente': 'Como «aeat»: PLANTILLA_LIBROS_UNIFICADOS.xlsx', 'confianza': 'documentado',
        'libros': 'hojas', 'fichero': '2026%sTArbea Logistica SL.xlsx' % SOC['nif'],
        'hoja': {'E': 'EXPEDIDAS_INGRESOS', 'R': 'RECIBIDAS_GASTOS'},
        'columnas': {'E': _con_irpf(AEAT_E), 'R': _con_irpf(AEAT_R)}, 'combinar': True, 'fila_tipos': True,
        'por': 'linea', 'total_linea': 'linea',
    },
    'odoo': {
        'programa': 'Odoo con la localización OCA · Contabilidad > Declaraciones AEAT > Libro de IVA (XLSX)',
        'fuente': 'github.com/OCA/l10n-spain, 18.0: l10n_es_vat_book/report/vat_book_xlsx.py',
        'confianza': 'documentado (código)',
        'libros': 'hojas', 'fichero': '2026%sCArbeaLogisticaSL.xlsx' % SOC['nif'],
        'hoja': {'E': 'EXPEDIDAS', 'R': 'RECIBIDAS'},
        'arriba': [[None, 'LIBRO REGISTRO FACTURAS {LIBRO}'], ['Ejercicio: 2026'], ['NIF: {nif}'],
                   ['NOMBRE/RAZÓN SOCIAL: {sociedad}'], [None]],
        'combinar_arriba': {'E': [(1, 2, 1, 17)], 'R': [(1, 2, 1, 19)]},
        'columnas': {'E': ODOO_E, 'R': ODOO_R}, 'combinar': True,
        'por': 'linea', 'total_linea': 'primera', 'tipo_cero': True, 'signo_irpf': -1,
    },
    'a3asesor': {
        'programa': 'a3ASESOR | eco / con · Listados > Oficiales > Libros de registros > Listado de Facturas (Excel)',
        'fuente': 'a3responde y Wolters Kluwer: captura de un Excel real del listado de expedidas y del listado de '
                  'recibidas por pantalla (columnas). Las filas de título del Excel de recibidas, deducidas',
        'confianza': 'documentado',
        'fichero': {'E': 'Listado de Facturas Expedidas.xlsx', 'R': 'Listado de Facturas Recibidas.xlsx'},
        'arriba': ['Facturas {Libro}', None, 'Empresa: ARBEA LOGISTICA SL',
                   'Actividad: 722 - TRANSPORTE DE MERCANCIAS POR CARRETERA', 'Período De 01 Nov a 31 Dic 2026',
                   'Fecha: 16/12/2026', None],
        'columnas': {'E': _A3_E, 'R': _A3_R},
        'por': 'linea', 'fecha': '%d/%m', 'final': _final_a3,
    },
    'holded': {
        'programa': 'Holded · Analítica > Informes > Ventas / Compras > Libro facturas emitidas / recibidas (Excel)',
        'fuente': 'help.holded.com: «Consultar el libro de facturas emitidas» y «… recibidas» (columnas literales). '
                  'Sin documentar: filas de título, formatos y si el total descuenta la retención',
        'confianza': 'documentado (columnas) / deducido (lo demás)',
        'fichero': {'E': 'Libro facturas emitidas.xlsx', 'R': 'Libro facturas recibidas.xlsx'},
        'columnas': {'E': HOLDED_E, 'R': HOLDED_R},
    },
    'contasol': {
        'programa': 'ContaSol · Impresión oficial > Modelos > I.V.A. > IVA Repercutido / IVA Soportado',
        'fuente': 'sdelsol.com: «CONTASOL - Importación Excel» (IVR / IVS, revisión 9, 06-11-2023) y curso ContaSol 2014. '
                  'Las columnas del listado exportado no están publicadas: se usan las de importación. Sale como .xls '
                  '(los dos de tests/datos son así)',
        'confianza': 'deducido',
        'fichero': {'E': 'XD1 2026 I.V.A. Repercutido.xlsx', 'R': 'XD1 2026 I.V.A. Soportado.xlsx'},
        'columnas': {'E': CONTASOL, 'R': CONTASOL + [('Fecha de registro contable', 'fcont'), ('Serie', 'serie')]},
        'fecha': '%d/%m/%Y',
    },
    'bc': {
        'programa': 'Dynamics 365 Business Central (España) · Sales Invoice Book / Purchases Invoice Book, a Excel',
        'fuente': 'learn.microsoft.com (how-to-print-sales-and-purchase-invoice-books) y el código de los informes 10704 '
                  'y 10705 (github.com/microsoft/BCApps, capa ES)',
        'confianza': 'documentado (código) / deducido (formato de fecha)',
        'fichero': {'E': 'Sales Invoice Book.xlsx', 'R': 'Purchases Invoice Book.xlsx'},
        'arriba': {'E': ['Arbea Logística, S.L.', 'Sales Invoice Book', '16/12/2026',
                         'VAT Entry: Posting Date: 01/11/26..31/12/26', None],
                   'R': ['Arbea Logística, S.L.', 'Purchases Invoice Book', '16/12/2026',
                         'VAT Entry: Posting Date: 01/11/26..31/12/26', None]},
        'columnas': {'E': BC_E, 'R': BC_R}, 'generar': _bc, 'fecha': '%d/%m/%y', 'autofacturas': True,
    },
    'bc_es': {
        'programa': 'Dynamics 365 Business Central (España) en español · Libro facturas emitidas / recibidas',
        'fuente': 'Títulos en español de la copia de los informes que publica un partner en GitHub; Microsoft no los '
                  'publica',
        'confianza': 'deducido',
        'fichero': {'E': 'Libro facturas emitidas.xlsx', 'R': 'Libro facturas recibidas.xlsx'},
        'arriba': ['Arbea Logística, S.L.', 'Libro facturas {libro}', '16/12/2026', None],
        'columnas': BC_ES, 'generar': _bc_es, 'fecha': '%d/%m/%Y',
    },
    'netsuite': {
        'programa': 'NetSuite (SuiteTax, Spain Localization) · Book of Issued and Received Invoices for Spain (CSV)',
        'fuente': 'docs.oracle.com/en/cloud/saas/netsuite (article_0510013648 y relacionados): campos, una fila por línea, '
                  'signos y CSV en UTF-8 sin BOM con apóstrofo delante de lo que empieza por «-». Deducido: el separador '
                  'y las fechas (preferencia del usuario, aquí mes/día/año)',
        'confianza': 'documentado (campos y signos) / deducido (formato)',
        'fichero': {'E': 'Book of Issued Invoices.csv', 'R': 'Book of Received Invoices.csv'},
        'columnas': NETSUITE, 'generar': _netsuite, 'fecha': '%m/%d/%Y', 'libro_esperado': 'columna',
        'separador': ',', 'codificacion': 'utf-8', 'comillas': csv.QUOTE_NONNUMERIC,
    },
    'sap': {
        'programa': 'SAP ECC / S/4HANA · RFUMSV00 (S_ALR_87012357), lista «Output / Input Tax: Line Items» a Excel',
        'fuente': 'Notas de SAP 2107456, 2235915, 3525508 (vista previa), vatcalc y LeanX. SAP no publica las columnas: '
                  'cada cliente define el diseño',
        'confianza': 'deducido',
        'fichero': {'E': 'Output Tax Line Items.xlsx', 'R': 'Input Tax Line Items.xlsx'},
        'arriba': {'E': [['Company Code', '1000'], ['Fiscal Year', '2026'], ['Posting Period', '11 to 12'], None,
                         ['Output Tax: Line Items'], None],
                   'R': [['Company Code', '1000'], ['Fiscal Year', '2026'], ['Posting Period', '11 to 12'], None,
                         ['Input Tax: Line Items'], None]},
        'columnas': {'E': SAP_E, 'R': SAP_R}, 'generar': _sap,
    },
}


# ------------------------------------------------------------------ Sage 50 (libro «Estándar»)
_SAGE_CODIGO = {21: '03', 10: '02', 4: '01', 0: '24'}  # «Tipo IVA» es un código interno, no el porcentaje


def _sage50(fmt, libro, facturas):
    """IVA repercutido / soportado, listado «Estándar»: una fila por línea de IVA; en la segunda y siguientes de una
    factura quedan en blanco el número, las fechas, el nombre y el NIF; el «TOTAL» se va acumulando; al final, un
    subtotal por tipo de IVA y los totales. Con «Incluir IVA facturas internas autorepercutidas», en el repercutido
    van también las de las compras con inversión del sujeto pasivo."""
    fecha = lambda d: fecha_txt(d, '%d/%m/%Y')  # noqa: E731
    docs = sorted(facturas, key=lambda x: (fecha_libro(x, libro), x['num']))
    if libro == 'E':
        docs += [f for f in fmt.get('_compras', []) if f['clase'] in AUTOLIQUIDADAS]
    out, por_tipo = [], {}
    for n, f in enumerate(docs, 1):
        acumulado = 0.0
        for k, l in enumerate(f['lineas']):
            uno = k == 0
            codigo = _SAGE_CODIGO.get(l[0], '05')
            b, t = por_tipo.get((codigo, l[0]), (0.0, 0.0))
            por_tipo[(codigo, l[0])] = (round(b + l[1], 2), round(t + l[2], 2))
            acumulado = round(acumulado + l[1] + l[2] + l[4], 2)
            datos = (lambda v: v if uno else None)
            if libro == 'E':
                fila = [datos(f['num']), datos(f['num']), datos(300 + n), datos(fecha(f['fcont'])), datos(fecha(f['fexp'])),
                        datos(fecha(f['fexp'])), datos(f['nombre']), datos(f['nif'])]
            else:
                fila = [datos(f['num']), None, datos(300 + n), datos(fecha(f['fcont'])), datos(fecha(f['fcont'])),
                        datos(fecha(f['fexp'])), datos(fecha(f['fexp'])), datos('400%05d' % n), datos(f['nombre']),
                        datos(f['nif'])]
            out.append(fila + [codigo, l[1], None if f['clase'] == 'exenta' else l[0], l[2], l[1] if l[3] else None,
                               l[3] or None, l[4] or None, acumulado])
    n_cols = len(out[0]) if out else 18
    ib = n_cols - 7  # base; el % va detrás y la cuota después
    libro_txt = ('VENTAS', 'REPERCUTIDO') if libro == 'E' else ('COMPRAS', 'SOPORTADO')
    for (codigo, tipo), (b, t) in sorted(por_tipo.items()):
        fila = [None] * n_cols
        fila[0] = 'IVA %s%% %s (NACIONAL) - CRITERIO DEVENGO' % (('%.2f' % tipo).replace('.', ','), libro_txt[0])
        fila[ib - 1], fila[ib], fila[ib + 2] = codigo, b, t
        out.append(fila)
    for etiqueta in ('TOTAL %s CRITERIO DEVENGO' % libro_txt[1], 'TOTAL %s DEVENGADO' % libro_txt[1]):
        fila = [None] * n_cols
        fila[0] = etiqueta
        fila[ib] = round(sum(b for b, _ in por_tipo.values()), 2)
        fila[ib + 2] = round(sum(t for _, t in por_tipo.values()), 2)
        out.append(fila)
    return out


_SAGE_FIN = [('TIPO IVA', None), ('BASE IMP.', None), ('% IVA', None), ('IVA', None), ('B.REC.', None), ('%', None),
             ('REC', None), ('TOTAL', None)]
SAGE50_E = [('NUMERO FACTURA', None), ('NUMERO FACTURA EXPEDICION', None), ('ASIENTO', None), ('FECHA ASIEN.', None),
            ('FECHA FACT.', None), ('FECHA OPER.', None), ('NOMBRE', None), ('CIF/NIF', None)] + _SAGE_FIN
SAGE50_R = [('Factura', None), ('Orden', None), ('Asiento', None), ('Fecha asiento', None), ('Fecha registro', None),
            ('Fecha operación', None), ('Fecha factura', None), ('Cuenta', None), ('Nombre', None), ('CIF', None),
            ('Tipo IVA', None), ('Base imponible', None), ('% IVA', None), ('IVA', None), ('Base rec.', None),
            ('% rec.', None), ('Rec.', None), ('Total', None)]

# ------------------------------------------------------------------ Sage 50 (libro «Oficial», a CSV)
SAGE50_OFICIAL_E = [('Fecha Expedición', 'fexp'), ('Fecha Operación', None), ('Serie', 'serie'), ('Número Fra', 'numero'),
                    ('Número- Final', None), ('Tipo', 'nif_tipo'), ('Código País', 'pais_ext'), ('Identificación', 'nif'),
                    ('Nombre destinatario', 'nombre'), ('Factura sustitutiva', None), ('Clave Operación', 'clave_op'),
                    ('Total Factura', 'total'), ('Base imponible', 'base'), ('Tipo de IVA', 'tipo'),
                    ('Cuota IVA Repercutida', 'cuota'), ('Tipo de Recargo Eq', 're_tipo'), ('Cuota Recargo Eq', 're'),
                    ('Fecha', None), ('Importe', None), ('Medio utilizado', None), ('Identificación medio utilizado', None)]
SAGE50_OFICIAL_R = [('Fecha Expedición', 'fexp'), ('Fecha Operación', None), ('Serie-Número', 'num'),
                    ('Número- Final', None), ('Número Recepción', 'asiento'), ('Número Recepción Final', None),
                    ('Tipo', 'nif_tipo'), ('Código País', 'pais_ext'), ('Identificación', 'nif'),
                    ('Nombre expedidor', 'nombre'), ('Factura sustitutiva', None), ('Clave Operación', 'clave_op'),
                    ('Total Factura', 'total'), ('Base imponible', 'base'), ('Tipo de IVA', 'tipo'),
                    ('Cuota IVA Soportado', 'cuota'), ('Cuota Deducible', 'cuota'), ('Tipo de Recargo Eq', 're_tipo'),
                    ('Cuota Recargo Eq', 're'), ('Fecha', None), ('Importe', None), ('Medio utilizado', None),
                    ('Identificación medio utilizado', None)]


# ------------------------------------------------------------------ Sage 200 (Libro registro de IVA, a Excel)
def _sage200(fmt, libro, facturas):
    """Con los campos que elige el usuario («Configuración campos de Excel»): en la segunda y siguientes líneas de una
    factura se quedan en blanco sus datos; en recibidas, «Factura» es el número interno y «SuFactura» el del
    proveedor."""
    out = []
    for n, f in enumerate(sorted(facturas, key=lambda x: (fecha_libro(x, libro), x['num'])), 1):
        for k, l in enumerate(f['lineas']):
            uno = k == 0
            datos = (lambda v: v if uno else None)
            ue = f['pais'] != 'ES'
            if libro == 'E':
                ident = [datos(f['serie']), datos(f['numero']), None]
            else:
                ident = [datos('R'), datos('%06d' % (700 + n)), datos(f['num'])]
            codigo = '20' if f['clase'] == 'intracomunitaria' else '01'
            out.append(ident + [datos(fecha_libro(f, libro)), datos(codigo), datos(None if ue else f['nif']),
                                datos(f['nif'] if ue else None), datos(f['nombre']), l[1],
                                None if f['clase'] == 'exenta' else l[0], l[2], l[3] or None, l[4] or None,
                                datos(f['total'])])
    return out


SAGE200 = [('Serie', None), ('Factura', None), ('SuFactura', None), ('Fecha', None), ('Cód. transacción', None),
           ('CIF/DNI', None), ('CIF europeo', None), ('Razón social', None), ('Base I.V.A.', None), ('%I.V.A.', None),
           ('Cuota I.V.A.', None), ('%Recargo', None), ('Cuota recargo', None), ('Total', None)]

FORMATOS.update({
    'sage50': {
        'programa': 'Sage 50 · Contabilidad > Fiscal > IVA repercutido / soportado, listado «Estándar», a Excel',
        'fuente': 'Base de conocimiento y foros de Sage: capturas del repercutido impreso (2022) y del soportado en '
                  'pantalla (2024). Las últimas columnas del soportado, deducidas',
        'confianza': 'documentado (columnas y estructura) / deducido (final del soportado)',
        'fichero': {'E': 'IVA repercutido.xlsx', 'R': 'IVA soportado.xlsx'},
        'arriba': {'E': ['IVA repercutido - Libro facturas emitidas', 'Periodos: 11 a 12', None],
                   'R': ['IVA soportado - Libro facturas recibidas', 'Periodos: 11 a 12', None]},
        'columnas': {'E': SAGE50_E, 'R': SAGE50_R}, 'generar': _sage50,
    },
    'sage50_oficial': {
        'programa': 'Sage 50 · IVA repercutido / soportado, listado «Oficial» (formato AEAT), exportado a CSV',
        'fuente': 'Base de conocimiento de Sage (columnas de emitidas; «Total Factura» por línea). Las de recibidas, '
                  'deducidas del formato de la AEAT',
        'confianza': 'documentado (emitidas) / deducido (recibidas)',
        'fichero': {'E': '2026%sEArbea Logistica SL.csv' % SOC['nif'], 'R': '2026%sRArbea Logistica SL.csv' % SOC['nif']},
        'columnas': {'E': SAGE50_OFICIAL_E, 'R': SAGE50_OFICIAL_R}, 'por': 'linea', 'total_linea': 'linea',
        'importe': 'es_sin_miles', 'fecha': '%d/%m/%Y', 'separador': ';', 'codificacion': 'cp1252',
    },
    'sage200': {
        'programa': 'Sage 200 · Contabilidad y Finanzas > Libro registro de IVA > Enviar a Excel (campos elegidos)',
        'fuente': 'Base de conocimiento de Sage 200: filas de título y nombres de campo de un Excel real; foros (líneas '
                  'siguientes en blanco, «Presentar SuFactura como identificación»). La selección de campos, deducida',
        'confianza': 'deducido',
        'fichero': {'E': 'Libro registro IVA emitidas.xlsx', 'R': 'Libro registro IVA recibidas.xlsx'},
        'arriba': [['Diario de Iva'], ['NIF: {nif}', None, None, 'Ejercicio: 2026'], ['Empresa: {sociedad}', None, None, 'EUR'],
                   None, None],
        'columnas': SAGE200, 'generar': _sage200,
    },
})
