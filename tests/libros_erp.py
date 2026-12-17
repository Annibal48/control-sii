"""Facturas inventadas de una sociedad y su SII, y cómo se vuelcan en un libro de IVA con el formato de un programa.

Las mismas facturas se vuelcan con el formato de cada programa contable (formatos_erp.py); el cruce con el SII tiene
que dar siempre el mismo resultado (ESPERADO). También lo usa herramientas/capturas.py para la captura de «Comparar».
Todos los datos son inventados: NIF con dígito de control correcto, pero de nadie.
"""
import csv
import os
import re
import zlib
from datetime import date, timedelta

import openpyxl

HOY = date(2026, 12, 16)


def cif(letra, siete):
    """CIF inventado con el dígito de control correcto (como conftest.cif, sin tocar el entorno al importarlo)."""
    pares = sum(int(siete[i]) for i in (1, 3, 5))
    impares = sum(sum(divmod(int(siete[i]) * 2, 10)) for i in (0, 2, 4, 6))
    return '%s%s%d' % (letra, siete, (10 - (pares + impares) % 10) % 10)


def dni(n):
    return '%08d%s' % (n, 'TRWAGMYFPDXBNJZSQVHLCKE'[n % 23])


SOC = {'nif': cif('B', '0010002'), 'nombre': 'Arbea Logística, S.L.', 'carpeta': '02. ARBEA LOGISTICA'}

# clientes
HIPER = ('Hiper Ribera, S.A.', cif('A', '0020001'), 'ES')
VALDIVIA = ('Comercial Valdivia, S.L.', cif('B', '0020002'), 'ES')
LOZOYA = ('Ferretería Lozoya', dni(99999999), 'ES')  # minorista en recargo; el NIF de ejemplo de la AEAT (99999999R)
GIRONDE = ('Transports Gironde SARL', 'FR40123456789', 'FR')  # entrega intracomunitaria
# proveedores
VALDEMAR = ('Transportes Valdemar, S.A.', cif('A', '0020011'), 'ES')
CASTELL = ('Asesores Castell, S.L.P.', cif('B', '0020014'), 'ES')  # profesional: retención de IRPF
KESSLER = ('Kessler Fördertechnik GmbH', 'DE123456789', 'DE')  # adquisición intracomunitaria
ALBARRACIN = ('Construcciones Albarracín, S.A.', cif('A', '0020019'), 'ES')  # obra con inversión del sujeto pasivo
EBRO = ('Suministros Industriales Ebro, S.L.', cif('B', '0020012'), 'ES')
MONCAYO = ('Combustibles Moncayo, S.L.', cif('B', '0020020'), 'ES')

AUTOLIQUIDADAS = ('intracomunitaria', 'isp')  # en recibidas: la cuota se autoliquida y no se paga al proveedor


def factura(id_, libro, serie, numero, fexp, contra, lineas, fcont=None, irpf=None, clase='normal', sii='igual'):
    """lineas: [(tipo de IVA %, base, cuota, tipo de recargo %, cuota de recargo)].
    clase: normal · exenta (entrega intracomunitaria) · intracomunitaria · isp (inversión del sujeto pasivo) · abono.
    sii: igual · otra_cuota (la AEAT tiene otra cuota) · no (no está en el SII) · solo (solo está en el SII)."""
    nombre, nif, pais = contra
    lineas = [tuple(l) + (0, 0.0) if len(l) == 3 else tuple(l) for l in lineas]  # sin recargo
    base = round(sum(l[1] for l in lineas), 2)
    cuota = round(sum(l[2] for l in lineas), 2)
    recargo = round(sum(l[4] for l in lineas), 2)
    retencion = round(base * irpf / 100, 2) if irpf else 0.0
    pagado = round(base + recargo + (0 if clase in AUTOLIQUIDADAS else cuota), 2)  # lo que se paga o se cobra
    return {'id': id_, 'libro': libro, 'serie': serie, 'numero': numero, 'num': serie + numero, 'fexp': fexp,
            'fcont': fcont or fexp, 'nombre': nombre, 'nif': nif, 'pais': pais, 'lineas': lineas, 'base': base,
            'cuota': cuota, 'recargo': recargo, 'irpf': irpf or 0, 'retencion': retencion, 'clase': clase, 'sii': sii,
            'total': pagado, 'liquido': round(pagado - retencion, 2)}


D = date
FACTURAS = [
    factura('E1', 'E', 'FV26-', '0101', D(2026, 11, 3), HIPER, [(21, 1250.00, 262.50)]),
    factura('E2', 'E', 'FV26-', '0102', D(2026, 11, 5), VALDIVIA, [(21, 800.00, 168.00), (10, 300.00, 30.00)]),
    factura('E3', 'E', 'FV26-', '0103', D(2026, 11, 10), LOZOYA, [(21, 400.00, 84.00, 5.2, 20.80)]),
    factura('E4', 'E', 'FV26-', '0104', D(2026, 11, 12), GIRONDE, [(0, 3000.00, 0.00)], clase='exenta'),
    factura('E5', 'E', 'AB26-', '0005', D(2026, 11, 20), HIPER, [(21, -200.00, -42.00)], clase='abono'),
    factura('E6', 'E', 'FV26-', '0106', D(2026, 11, 24), VALDIVIA, [(21, 950.00, 199.50)], sii='otra_cuota'),
    factura('E7', 'E', 'FV26-', '0107', D(2026, 11, 26), HIPER, [(21, 600.00, 126.00)], sii='no'),
    factura('E8', 'E', 'FV26-', '0108', D(2026, 12, 15), VALDIVIA, [(21, 100.00, 21.00)], sii='no'),
    factura('E9', 'E', 'FV26-', '0109', D(2026, 11, 27), HIPER, [(21, 500.00, 105.00)], sii='solo'),
    factura('R1', 'R', '', 'TV-2026/4471', D(2026, 11, 2), VALDEMAR, [(21, 2000.00, 420.00)], fcont=D(2026, 11, 4)),
    factura('R2', 'R', '', 'M-0981', D(2026, 11, 6), CASTELL, [(21, 1500.00, 315.00)], fcont=D(2026, 11, 9), irpf=15),
    factura('R3', 'R', '', '2026-IE-0077', D(2026, 11, 9), KESSLER, [(21, 5000.00, 1050.00)], fcont=D(2026, 11, 13),
            clase='intracomunitaria'),
    factura('R4', 'R', '', 'A-26/118', D(2026, 11, 16), ALBARRACIN, [(21, 8000.00, 1680.00)], fcont=D(2026, 11, 17),
            clase='isp'),
    factura('R5', 'R', '', 'SE-55120', D(2026, 11, 18), EBRO, [(21, 700.00, 147.00), (10, 250.00, 25.00)],
            fcont=D(2026, 11, 19)),
    factura('R6', 'R', '', 'TV-2026/4502-R', D(2026, 11, 23), VALDEMAR, [(21, -300.00, -63.00)], fcont=D(2026, 11, 24),
            clase='abono'),
    factura('R7', 'R', '', 'F-778', D(2026, 11, 12), MONCAYO, [(21, 420.00, 88.20)], fcont=D(2026, 11, 13), sii='no'),
    factura('R8', 'R', '', 'SE-55333', D(2026, 12, 10), EBRO, [(21, 180.00, 37.80)], fcont=D(2026, 12, 14), sii='no'),
    factura('R9', 'R', '', 'TV-2026/4519', D(2026, 11, 28), VALDEMAR, [(21, 640.00, 134.40)], fcont=D(2026, 11, 30),
            sii='solo'),
]

# resultado del cruce de cada factura del libro (las «solo» no están en el libro: salen en «Solo en el SII»)
ESPERADO = {'E1': 'OK', 'E2': 'OK', 'E3': 'OK', 'E4': 'OK', 'E5': 'OK', 'E6': 'Importe distinto',
            'E7': 'FUERA DE PLAZO', 'E8': 'Pendiente (en plazo)',
            'R1': 'OK', 'R2': 'OK', 'R3': 'OK', 'R4': 'OK', 'R5': 'OK', 'R6': 'OK',
            'R7': 'FUERA DE PLAZO', 'R8': 'Pendiente (en plazo)'}
SOLO_SII = {'E9', 'R9'}


def del_libro(libro=None):
    """Las facturas que están en la contabilidad (de un libro o de los dos)."""
    return [f for f in FACTURAS if f['sii'] != 'solo' and (libro is None or f['libro'] == libro)]


def fecha_libro(f, libro):
    """La fecha por la que va cada libro: la de expedición en emitidas y la contable en recibidas."""
    return f['fexp'] if libro == 'E' else f['fcont']


# ------------------------------------------------------------------ el SII de esas facturas
def filas_sii():
    """(emitidas, recibidas) como las deja el consolidado (sii_consolidado): en recibidas, la cuota autoliquidada
    (intracomunitarias e inversión del sujeto pasivo) va en Cuota_ISP y no suma en Total_Factura."""
    from sii_comun import num_factura_norm
    from sii_consolidado import CAB_EMI, CAB_REC
    emi, rec = [], []
    for f in FACTURAS:
        if f['sii'] == 'no':
            continue
        cuota = round(f['cuota'] / 2, 2) if f['sii'] == 'otra_cuota' else f['cuota']
        auto = f['clase'] in AUTOLIQUIDADAS
        comun = dict(ID=f['id'], Sociedad=SOC['nombre'], NIF_Titular=SOC['nif'], Ejercicio=str(f['fexp'].year),
                     Periodo='%02d' % fecha_libro(f, f['libro']).month, Num_Factura=f['num'],
                     Num_Factura_Norm=num_factura_norm(f['num']), Fecha_Expedicion=f['fexp'].isoformat(),
                     Fecha_Presentacion=(f['fexp'] + timedelta(days=2)).isoformat(), Contraparte_ID=f['nif'],
                     Contraparte_Tipo_ID='' if f['pais'] == 'ES' else '02', Contraparte_Pais=f['pais'],
                     Contraparte_Nombre=f['nombre'], Tipo_Factura='R1' if f['clase'] == 'abono' else 'F1',
                     Base_Total='%.2f' % f['base'], Cuota_Recargo='%.2f' % f['recargo'], Estado='Correcta')
        if f['libro'] == 'E':
            exenta = f['clase'] == 'exenta'
            emi.append(_fila(CAB_EMI, comun, {
                'Base_S1': '' if exenta else '%.2f' % f['base'], 'Base_Exenta': '%.2f' % f['base'] if exenta else '',
                'Causas_Exencion': 'E5' if exenta else '', 'Cuota_Repercutida': '%.2f' % cuota,
                'Total_Factura': '%.2f' % (f['base'] + cuota + f['recargo'])}))
        else:
            rec.append(_fila(CAB_REC, comun, {
                'Fecha_Registro_Contable': f['fcont'].isoformat(), 'ISP': 'S' if auto else 'N',
                'Clave_Regimen': '09' if f['clase'] == 'intracomunitaria' else '01',
                'Cuota_Soportada': '%.2f' % (0 if auto else cuota), 'Cuota_ISP': '%.2f' % (cuota if auto else 0),
                'Cuota_Deducible': '%.2f' % cuota,
                'Total_Factura': '%.2f' % (f['base'] + f['recargo'] + (0 if auto else cuota))}))
    return emi, rec


def _fila(cab, comun, propios):
    d = dict(comun, **propios)
    return [str(d.get(c, '')) for c in cab]


def escribir_sii(descargas):
    """Deja el consolidado del SII de estas facturas en la carpeta de descargas."""
    from controlsii import config as C
    from sii_comun import escribir_csv
    from sii_consolidado import CAB_EMI, CAB_REC
    emi, rec = filas_sii()
    cons = os.path.join(descargas, C.CONSOLIDADO)
    escribir_csv(os.path.join(cons, 'SII_Emitidas_Facturas.csv'), CAB_EMI, emi)
    escribir_csv(os.path.join(cons, 'SII_Recibidas_Facturas.csv'), CAB_REC, rec)
    escribir_csv(os.path.join(cons, 'SII_Sociedades.csv'), C.CAB_SOCIEDADES,
                 [[SOC['nif'], SOC['nombre'], '1', '2026/11', '', '', '2026/11', '', '']])
    return cons


# ------------------------------------------------------------------ el libro, con el formato de un programa
def importe_txt(x, estilo):
    """Un importe como lo escribe el programa: 'num' (número), 'es' (1.234,56), 'es_sin_miles' (1234,56),
    'en' (1,234.56), 'en_sin_miles' (1234.56), 'sap' (1.234,56-) o 'es_eur' (1.234,56 €)."""
    if x is None or x == '':
        return None
    x = round(x + 0.0, 2)
    if estilo == 'num':
        return x
    t = '{:,.2f}'.format(abs(x))
    if estilo in ('es', 'sap', 'es_eur'):
        t = t.replace(',', ' ').replace('.', ',').replace(' ', '.')
    elif estilo == 'es_sin_miles':
        t = t.replace(',', '').replace('.', ',')
    elif estilo == 'en_sin_miles':
        t = t.replace(',', '')
    if estilo == 'sap':
        return t + ('-' if x < 0 else '')
    if estilo == 'es_eur':
        t += ' €'
    return ('-' if x < 0 else '') + t


def fecha_txt(d, estilo):
    if estilo == 'date':
        return d
    if estilo == 'serial':
        return (d - date(1899, 12, 30)).days
    return d.strftime(estilo)


def _linea_k(f, k):
    return f['lineas'][k - 1] if 0 < k <= len(f['lineas']) else None


def valor(campo, f, linea, fmt, libro, extra=None):
    """Valor de la columna «campo» para la factura f (y su línea de IVA, si el libro va por tipo)."""
    if campo is None:
        return None
    if campo.startswith('='):
        return campo[1:]
    extra = extra or {'asiento': 1}
    signo = fmt.get('signo', {}).get(libro, 1)
    imp = lambda x: importe_txt(None if x is None else signo * x, fmt.get('importe', 'num'))  # noqa: E731
    porlinea = linea is not None
    l = linea or (f['lineas'][0] if len(f['lineas']) == 1 else None)
    primera = not porlinea or linea is f['lineas'][0]
    auto = libro == 'R' and f['clase'] in AUTOLIQUIDADAS
    fl = fecha_libro(f, libro)
    m = re.fullmatch(r'(base|tipo|cuota|re_tipo|re)(\d)', campo)
    if m:  # un tipo de IVA por columna: base1, cuota1, base2…
        lk = _linea_k(f, int(m.group(2)))
        if lk is None:
            return None
        return {'base': lambda: imp(lk[1]), 'tipo': lambda: lk[0], 'cuota': lambda: imp(lk[2]),
                're_tipo': lambda: lk[3] or None, 're': lambda: imp(lk[4]) if lk[3] else None}[m.group(1)]()
    valores = {
        'fexp': lambda: fecha_txt(f['fexp'], fmt.get('fecha', 'date')),
        'fcont': lambda: fecha_txt(f['fcont'], fmt.get('fecha', 'date')),
        'num': lambda: f['num'], 'serie': lambda: f['serie'] or None, 'numero': lambda: f['numero'],
        'nif': lambda: f['nif'], 'nif_es': lambda: 'ES' + f['nif'] if f['pais'] == 'ES' else f['nif'],
        'nif_sin_pais': lambda: f['nif'][2:] if f['pais'] != 'ES' and f['nif'].startswith(f['pais']) else f['nif'],
        'pais': lambda: f['pais'], 'pais_ext': lambda: None if f['pais'] == 'ES' else f['pais'],
        'nif_tipo': lambda: None if f['pais'] == 'ES' else '02',  # 02 = NIF-IVA (otro país de la UE)
        'nombre': lambda: f['nombre'],
        'base': lambda: imp(linea[1] if porlinea else f['base']),
        'cuota': lambda: imp(linea[2] if porlinea else f['cuota']),
        'tipo': lambda: None if f['clase'] == 'exenta' and not fmt.get('tipo_cero') else (l[0] if l else None),
        're_tipo': lambda: (l[3] or None) if l else None,
        're': lambda: imp((linea[4] if porlinea else f['recargo']) or None),
        'irpf_tipo': lambda: (fmt.get('signo_irpf', 1) * f['irpf'] or None) if primera else None,
        'retencion': lambda: imp(fmt.get('signo_irpf', 1) * f['retencion'] or None) if primera else None,
        'total': lambda: _total(f, linea, fmt, imp, auto),
        'liquido': lambda: imp(f['liquido']) if primera or fmt.get('total_linea') == 'repetido' else None,
        'libro': lambda: fmt['valores_libro'][libro],
        'asiento': lambda: extra['asiento'], 'orden': lambda: extra['asiento'],
        'interno': lambda: 'FACTU/2026/%04d' % extra['asiento'], 'su_fra': lambda: 'Su Fra.Nº.' + f['num'],
        'ejercicio': lambda: fl.year, 'ejercicio_txt': lambda: str(fl.year), 'periodo': lambda: '%02d' % fl.month,
        'trimestre': lambda: '%dT' % ((fl.month - 1) // 3 + 1),
        'tipo_factura': lambda: 'R1' if f['clase'] == 'abono' else 'F1',
        'clave_op': lambda: '09' if libro == 'R' and f['clase'] == 'intracomunitaria' else '01',
        'calificacion': lambda: None if f['clase'] == 'exenta' else 'S1',
        'exenta': lambda: 'E5' if f['clase'] == 'exenta' else None,
        'isp': lambda: 'S' if f['clase'] == 'isp' else 'N',
        'cuenta': lambda: ('430%05d' if libro == 'E' else '400%05d') % (zlib.crc32(f['nif'].encode()) % 100000),
        'tipo_operacion': lambda: (1 if libro == 'E' else 2) if f['clase'] in ('exenta', 'intracomunitaria') else 0,
    }
    return valores[campo]()


def _total(f, linea, fmt, imp, auto):
    """Total de la factura; si el libro va por tipo de IVA, según el programa: en la primera línea, repetido en cada
    línea o el de cada línea (base + cuota + recargo; sin la cuota autoliquidada, que no se paga)."""
    if linea is None:
        return imp(f['total'])
    modo = fmt.get('total_linea', 'primera')
    if modo == 'linea':
        return imp(round(linea[1] + linea[4] + (0 if auto else linea[2]), 2))
    return imp(f['total']) if modo == 'repetido' or linea is f['lineas'][0] else None


def por_libro(fmt, clave, libro, defecto=None):
    v = fmt.get(clave, defecto)
    return v.get(libro, defecto) if isinstance(v, dict) else v


def cabeceras(cols):
    """Las filas de títulos: una, o dos si el programa agrupa columnas («Factura: Serie | Número»). Devuelve también
    los rangos que van combinados en Excel: [(fila, col_desde, fila_hasta, col_hasta)] (desde 1)."""
    if all(len(c) == 2 for c in cols):
        return [[c[0] for c in cols]], []
    arriba, abajo, combinar = [], [], []
    j = 0
    while j < len(cols):
        c = cols[j]
        if len(c) == 3:
            k = j
            while k + 1 < len(cols) and len(cols[k + 1]) == 3 and cols[k + 1][0] == c[0]:
                k += 1
            for x in range(j, k + 1):
                arriba.append(c[0] if x == j else None)
                abajo.append(cols[x][1])
            if k > j:
                combinar.append((1, j + 1, 1, k + 1))
            j = k + 1
        else:
            arriba.append(c[0])
            abajo.append(None)
            combinar.append((1, j + 1, 2, j + 1))
            j += 1
    return [arriba, abajo], combinar


TIPOS_DATO = {'fexp': 'Fecha(dd/mm/yyyy)', 'fcont': 'Fecha(dd/mm/yyyy)', 'ejercicio': 'Decimal (4,0)',
              'tipo': 'Decimal (3,2)', 're_tipo': 'Decimal (3,2)', 'irpf_tipo': 'Decimal (3,2)'}


def fila_tipos(campos):
    """La fila de la plantilla de la AEAT que dice el tipo de dato de cada columna."""
    importes = ('base', 'cuota', 'cuota_deducible', 're', 'retencion', 'total')
    return [TIPOS_DATO.get(c) or ('Decimal (12,2)' if c in importes else 'Alfanumérico (40)') for c in campos]


def filas(fmt, libro, facturas):
    """Las filas de datos de un libro: una por factura o por tipo de IVA, con subtotales y totales si los lleva."""
    if fmt.get('generar'):
        return fmt['generar'](fmt, libro, facturas)
    cols = por_libro(fmt, 'columnas', libro)
    campos = [c[-1] for c in cols]
    out, extra = [], {'asiento': 0}
    signo = fmt.get('signo', {}).get(libro, 1)

    def fila_total(etiqueta, fs):
        f = [None] * len(cols)
        f[fmt.get('col_etiqueta', 0)] = etiqueta
        for k in ('base', 'cuota', 'total', 're', 'retencion'):
            if k in campos:
                f[campos.index(k)] = importe_txt(signo * round(sum(x[{'re': 'recargo'}.get(k, k)] for x in fs), 2),
                                                 fmt.get('importe', 'num'))
        return f

    facturas = sorted(facturas, key=lambda x: (fecha_libro(x, libro), x['num']))
    del_mes = lambda m: [x for x in facturas if fecha_libro(x, libro).strftime('%m/%Y') == m]  # noqa: E731
    mes = None
    for f in facturas:
        m = fecha_libro(f, libro).strftime('%m/%Y')
        if fmt.get('subtotal') and mes and m != mes:
            out.append(fila_total(fmt['subtotal'] % mes, del_mes(mes)))
        mes = m
        extra['asiento'] += 1
        for linea in (f['lineas'] if fmt.get('por') == 'linea' else [None]):
            out.append([valor(c, f, linea, fmt, libro, extra) for c in campos])
    if fmt.get('subtotal') and mes:
        out.append(fila_total(fmt['subtotal'] % mes, del_mes(mes)))
    if fmt.get('total_final'):
        out.append(fila_total(fmt['total_final'], facturas))
    if fmt.get('final'):
        out += fmt['final'](fmt, libro, facturas, campos)
    return out


def arriba(fmt, libro):
    """Las filas de título que van encima de la cabecera."""
    soc = fmt.get('_sociedad', SOC)
    txt = {'sociedad': soc['nombre'], 'nif': soc['nif'], 'desde': '01/11/2026', 'hasta': '31/12/2026',
           'libro': {'E': 'expedidas', 'R': 'recibidas'}[libro], 'Libro': {'E': 'Expedidas', 'R': 'Recibidas'}[libro],
           'LIBRO': {'E': 'EXPEDIDAS', 'R': 'RECIBIDAS'}[libro]}
    return [[(c.format(**txt) if isinstance(c, str) else c) for c in (f if isinstance(f, list) else [f])]
            for f in por_libro(fmt, 'arriba', libro, [])]


def hoja(fmt, libro, facturas):
    """(filas, rangos combinados) de la hoja de un libro: títulos de arriba, cabecera, tipos de dato y facturas.
    facturas None: solo la cabecera (una hoja vacía de la plantilla)."""
    encima = arriba(fmt, libro)
    cols = por_libro(fmt, 'columnas', libro)
    cab, combinar = cabeceras(cols)
    out = encima + cab
    if fmt.get('fila_tipos'):
        out.append(fila_tipos([c[-1] for c in cols]))
    if facturas is not None:
        out += filas(fmt, libro, facturas)
    n = len(encima)
    combinar = [(a + n, b, c + n, d) for a, b, c, d in combinar] if fmt.get('combinar') else []
    return out, combinar + por_libro(fmt, 'combinar_arriba', libro, [])


def escribir(ruta, hojas, fmt):
    """hojas: [(nombre, filas, rangos combinados)]. CSV o Excel según la extensión."""
    if ruta.endswith('.csv') or ruta.endswith('.txt'):
        (_, out, _), = hojas
        with open(ruta, 'w', encoding=fmt.get('codificacion', 'utf-8-sig'), newline='') as fh:
            w = csv.writer(fh, delimiter=fmt.get('separador', ';'), lineterminator='\r\n',
                           quoting=fmt.get('comillas', csv.QUOTE_MINIMAL))
            w.writerows([['' if v is None else ('%.2f' % v).replace('.', ',') if isinstance(v, float)
                          and fmt.get('decimal') == ',' else v for v in f] for f in out])
        return
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nombre, out, combinar in hojas:
        ws = wb.create_sheet(nombre[:31])
        for f in out:
            ws.append(f)
        for a, b, c, d in combinar:
            ws.merge_cells(start_row=a, start_column=b, end_row=c, end_column=d)
    wb.save(ruta)


def volcar(fmt, carpeta, facturas=None):
    """Escribe en «carpeta» el libro (o los libros) de IVA con el formato del programa.
    Devuelve [(ruta, hoja o None, libro que debe detectar: 'E', 'R' o 'columna')]."""
    facturas = del_libro() if facturas is None else facturas
    de = lambda lb: [f for f in facturas if f['libro'] == lb]  # noqa: E731
    if fmt.get('libros') == 'juntos':  # un fichero, con una columna que dice el libro
        out, combinar = hoja(fmt, 'E', de('E'))
        out += filas(fmt, 'R', de('R'))
        ruta = os.path.join(carpeta, fmt['fichero'])
        escribir(ruta, [(fmt.get('hoja', 'Hoja1'), out, combinar)], fmt)
        return [(ruta, None, 'columna')]
    if fmt.get('libros') == 'hojas':  # un fichero, una hoja por libro
        ruta = os.path.join(carpeta, fmt['fichero'])
        hojas = [(fmt['hoja'][lb],) + hoja(fmt, lb, de(lb)) for lb in 'ER']
        hojas += [(h,) + hoja(fmt, 'R', None) for h in fmt.get('hojas_vacias', [])]
        escribir(ruta, hojas, fmt)
        return [(ruta, fmt['hoja'][lb], lb) for lb in 'ER']
    hechos = []
    for lb in 'ER':
        ruta = os.path.join(carpeta, fmt['fichero'][lb])
        escribir(ruta, [(por_libro(fmt, 'hoja', lb, 'Hoja1'),) + hoja(fmt, lb, de(lb))], fmt)
        hechos.append((ruta, None, fmt.get('libro_esperado', lb)))
    return hechos
