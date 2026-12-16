# -*- coding: utf-8 -*-
"""Facturas que los PROVEEDORES han declarado al SII a nombre de nuestras sociedades
(servicio ConsultaLRFactInformadasProveedor de la AEAT) y su comparación con lo que tenemos.

  python sii_proveedores.py importar --base <rutas.descargas_aeat> --dir <carpeta con las respuestas XML> --nif B00000001
  python sii_proveedores.py consulta --base <rutas.descargas_aeat> --salida consulta_proveedores.sql

importar  Lee las respuestas XML que guarda sii_descargar_aeat.ps1 (una por mes y página: P_AAAA_MM_N.xml) y sustituye,
          en CONSOLIDADO/SII_Informadas_Proveedores.csv, las filas de esa sociedad y de esos meses.
consulta  Escribe la consulta SuiteQL (CONSULTA_PROVEEDORES de netsuite_consultas.md) con los NIF de los proveedores
          cuyas facturas no hemos encontrado en nuestro libro de recibidas, para buscarlas en NetSuite.

La comparación (clasificar) la usa sii_cruce_netsuite.py.
"""
import argparse, glob, json, os, re, sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sii_comun import leer_csv, escribir_csv, num_factura_norm
from sii_comun import carpeta_consolidado, subsidiarias, nif_contabilizadas_agrupadas

FICHERO = 'SII_Informadas_Proveedores.csv'
CAB = ['NIF_Titular', 'Sociedad', 'Ejercicio_Imputacion', 'Periodo_Imputacion', 'Ejercicio_Liquidacion', 'Periodo_Liquidacion',
       'NIF_Proveedor', 'Proveedor', 'Num_Factura', 'Num_Factura_Norm', 'Fecha_Expedicion', 'Fecha_Operacion', 'Tipo_Factura',
       'Clave_Regimen', 'Base', 'Cuota', 'Total', 'Importe_Total', 'Descripcion', 'Estado_Cuadre', 'Fecha_Estado_Cuadre',
       'Fecha_Descarga']
ESTADOS = {'3': 'No contrastada', '4': 'Parcialmente contrastada', '5': 'Contrastada'}
TOL = 0.02
# Proveedores cuyas facturas se contabilizan en NetSuite agrupadas en una nota (no se pueden casar factura a factura).
# Lo que salga como «NO LA TENEMOS» de estos NIF no se reclama (config.json: proveedores_contabilizados_agrupados).
NIF_CONTABILIZADAS_AGRUPADAS = nif_contabilizadas_agrupadas()


# ------------------------------------------------------------------ lectura de las respuestas de la AEAT
def _loc(e):
    return e.tag.split('}')[-1]


def _hijo(e, ruta):
    for p in ruta.split('/'):
        if e is None:
            return None
        e = next((c for c in e if _loc(c) == p), None)
    return e


def _t(e, ruta):
    x = _hijo(e, ruta)
    return (x.text or '').strip() if x is not None else ''


def _iso(s):
    """dd-mm-aaaa[ hh:mm:ss] -> aaaa-mm-dd[ hh:mm:ss]"""
    m = re.match(r'^(\d{2})-(\d{2})-(\d{4})(.*)$', s or '')
    return '%s-%s-%s%s' % (m.group(3), m.group(2), m.group(1), m.group(4)) if m else (s or '')


def _f(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return 0.0


def importes(datos):
    """Base, cuota y total de una factura informada (suma de todos los tramos del desglose)."""
    base = cuota = rec = 0.0
    if datos is None:
        return 0.0, 0.0, 0.0
    for e in datos.iter():
        n = _loc(e)
        if n in ('BaseImponible', 'ImportePorArticulos7_14_Otros', 'ImporteTAIReglasLocalizacion'):
            base += _f(e.text)
        elif n == 'CuotaRepercutida':
            cuota += _f(e.text)
        elif n == 'CuotaRecargoEquivalencia':
            rec += _f(e.text)
    return round(base, 2), round(cuota, 2), round(base + cuota + rec, 2)


def leer_respuesta(path):
    """Devuelve (ejercicio, periodo de imputación, filas) de un fichero P_AAAA_MM_N.xml."""
    m = re.search(r'P_(\d{4})_(\d{2})_\d+\.xml$', path)
    ej, per = m.group(1), m.group(2)
    root = ET.parse(path).getroot()
    falta = next((e for e in root.iter() if _loc(e) == 'Fault'), None)
    if falta is not None:
        raise ValueError('La AEAT devuelve un error: %s' % ' '.join((x.text or '').strip() for x in falta.iter())[:300])
    filas = []
    for r in root.iter():
        if _loc(r) != 'RegistroRespuestaConsultaLRFactInformadasProveedor':
            continue
        datos = _hijo(r, 'DatosFacturaInformadaProveedor')
        base, cuota, total = importes(datos)
        num = _t(r, 'IDFactura/NumSerieFacturaEmisor')
        filas.append({
            'Ejercicio_Imputacion': ej, 'Periodo_Imputacion': per,
            'Ejercicio_Liquidacion': _t(r, 'PeriodoLiquidacion/Ejercicio'), 'Periodo_Liquidacion': _t(r, 'PeriodoLiquidacion/Periodo'),
            'NIF_Proveedor': _t(r, 'IDFactura/IDEmisorFactura/NIF') or _t(r, 'Proveedor/NIF'),
            'Proveedor': _t(r, 'Proveedor/NombreRazon') or _t(r, 'IDFactura/IDEmisorFactura/NombreRazon'),
            'Num_Factura': num, 'Num_Factura_Norm': num_factura_norm(num),
            'Fecha_Expedicion': _iso(_t(r, 'IDFactura/FechaExpedicionFacturaEmisor')),
            'Fecha_Operacion': _iso(_t(datos, 'FechaOperacion')) if datos is not None else '',
            'Tipo_Factura': _t(datos, 'TipoFactura') if datos is not None else '',
            'Clave_Regimen': _t(datos, 'ClaveRegimenEspecialOTrascendencia') if datos is not None else '',
            'Base': repr(base), 'Cuota': repr(cuota), 'Total': repr(total),
            'Importe_Total': _t(datos, 'ImporteTotal') if datos is not None else '',
            'Descripcion': (_t(datos, 'DescripcionOperacion') if datos is not None else '')[:200],
            'Estado_Cuadre': ESTADOS.get(_t(r, 'EstadoFactura/EstadoCuadre'), _t(r, 'EstadoFactura/EstadoCuadre')),
            'Fecha_Estado_Cuadre': _iso(_t(r, 'EstadoFactura/TimestampEstadoCuadre')),
        })
    return ej, per, filas


def cmd_importar(a):
    hoy = date.today().strftime('%Y-%m-%d')
    CD = carpeta_consolidado(a.base)
    path = os.path.join(a.base, CD, FICHERO)
    cab, filas = leer_csv(path)
    cab = cab or CAB
    _, socs = leer_csv(os.path.join(a.base, CD, 'SII_Sociedades.csv'))
    nombre = next((s[1] for s in socs if s[0] == a.nif), a.nif)
    nuevos, meses, errores = [], set(), []
    for p in sorted(glob.glob(os.path.join(a.dir, 'P_*.xml'))):
        try:
            ej, per, fs = leer_respuesta(p)
        except Exception as e:
            errores.append('%s: %s' % (os.path.basename(p), e))
            continue
        meses.add((ej, per))
        for f in fs:
            f.update(NIF_Titular=a.nif, Sociedad=nombre, Fecha_Descarga=hoy)
            nuevos.append([f.get(c, '') for c in cab])
    # los meses con algún error no se sustituyen (se conservan los datos anteriores)
    malos = {tuple(re.search(r'P_(\d{4})_(\d{2})_', e).groups()) for e in errores if re.search(r'P_(\d{4})_(\d{2})_', e)}
    meses -= malos
    nuevos = [n for n in nuevos if (n[2], n[3]) in meses]
    resto = [f for f in filas if not (f[0] == a.nif and (f[2], f[3]) in meses)]
    todas = resto + nuevos
    todas.sort(key=lambda f: (f[0], f[2], f[3], f[10], f[6], f[8]))
    escribir_csv(path, cab, todas)
    res = {'nif': a.nif, 'meses': sorted('%s/%s' % m for m in meses), 'registros': len(nuevos),
           'no_contrastadas': sum(1 for n in nuevos if n[19] == 'No contrastada'), 'errores': errores}
    print(json.dumps(res, ensure_ascii=True))


# ------------------------------------------------------------------ comparación
def nif_norm(s):
    t = re.sub(r'[^A-Z0-9]', '', (s or '').upper())
    return t[2:] if len(t) > 9 and t.startswith('ES') else t


def _digitos(s):
    return re.sub(r'\D', '', s or '').lstrip('0')


def _lcs_digitos(a, b):
    """Longitud de la mayor secuencia de dígitos consecutivos común a los dos números de factura."""
    a, b = _digitos(a), _digitos(b)
    best = 0
    for i in range(len(a)):
        for j in range(i + best + 1, len(a) + 1):
            if a[i:j] in b:
                best = j - i
            else:
                break
    return best


def parecido(num_a, num_b):
    """Mismo número escrito de otra forma (prefijos, barras, sufijos)."""
    na, nb = num_factura_norm(num_a), num_factura_norm(num_b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    corto, largo = sorted((na, nb), key=len)
    if len(corto) >= 4 and (largo.endswith(corto) or largo.startswith(corto)):
        return True
    return _lcs_digitos(num_a, num_b) >= 6


def _fecha(s):
    s = (s or '')[:10]
    try:
        return datetime.strptime(s, '%Y-%m-%d').date()
    except ValueError:
        return None


def buscar(inf, candidatos):
    """Busca la factura informada entre las nuestras (misma sociedad y proveedor).
    Cada registro nuestro solo puede casar con una factura informada (se marca 'usado'), y los que la AEAT ya tiene
    como contrastados no cuentan (ya casaron con otra factura del proveedor).
    Devuelve (tipo, registro): tipo 'igual' (mismo número), 'numero' (otro número) o None.
    Un número distinto solo se acepta si además coincide el importe (0,02 €) o la fecha de expedición."""
    libres = [c for c in candidatos if not c.get('usado') and c.get('cuadre', '') != 'Contrastada']
    mismo_importe = lambda c: abs(c['total'] - inf['total']) <= TOL
    misma_fecha = lambda c: inf['fexp'] is not None and c['fexp'] == inf['fexp']
    cerca = lambda c: inf['fexp'] is not None and c['fexp'] is not None and abs((c['fexp'] - inf['fexp']).days) <= 5
    elegido, tipo = None, None
    exactas = [c for c in libres if c['norm'] == inf['norm']]
    if exactas:
        elegido, tipo = exactas[0], 'igual'
    if elegido is None:
        parecidas = [c for c in libres if parecido(inf['num'], c['num']) and (mismo_importe(c) or misma_fecha(c))]
        parecidas.sort(key=lambda c: (not mismo_importe(c), not misma_fecha(c)))
        if parecidas:
            elegido, tipo = parecidas[0], 'numero'
    if elegido is None:
        mismas = [c for c in libres if mismo_importe(c) and cerca(c)]
        if mismas:
            elegido, tipo = mismas[0], 'numero'
    if elegido is not None:
        elegido['usado'] = True
    return tipo, elegido


def cargar_informadas(base):
    CD = carpeta_consolidado(base)
    cab, filas = leer_csv(os.path.join(base, CD, FICHERO))
    if not cab:
        return []
    out = []
    for f in filas:
        d = dict(zip(cab, f))
        d.update(nif_t=d['NIF_Titular'], nif_p=nif_norm(d['NIF_Proveedor']), num=d['Num_Factura'], norm=d['Num_Factura_Norm'],
                 fexp=_fecha(d['Fecha_Expedicion']), total=_f(d['Total']), cuota=_f(d['Cuota']))
        out.append(d)
    return out


def cargar_nuestras_sii(base):
    """Nuestro libro de facturas recibidas (todas las de CONSOLIDADO, sin las anuladas) por (titular, proveedor)."""
    CD = carpeta_consolidado(base)
    cab, filas = leer_csv(os.path.join(base, CD, 'SII_Recibidas_Facturas.csv'))
    ix = defaultdict(list)
    for f in filas:
        d = dict(zip(cab, f))
        if d['Estado'].strip().lower().startswith('anulad'):
            continue
        ix[(d['NIF_Titular'], nif_norm(d['Contraparte_ID']))].append(
            {'num': d['Num_Factura'], 'norm': d['Num_Factura_Norm'], 'fexp': _fecha(d['Fecha_Expedicion']),
             'total': _f(d['Total_Factura']), 'periodo': '%s/%s' % (d['Ejercicio'], d['Periodo']),
             'cuadre': d['Estado_Cuadre']})
    return ix


def pendientes_de_sii(base):
    """Informadas no contrastadas que no están en nuestro libro de recibidas del SII."""
    nuestras = cargar_nuestras_sii(base)
    out = []
    for inf in cargar_informadas(base):
        if inf['Estado_Cuadre'] != 'No contrastada':
            continue
        tipo, _ = buscar(inf, nuestras.get((inf['nif_t'], inf['nif_p']), []))
        if tipo is None:
            out.append(inf)
    return out


def clasificar(base, netsuite, hoy):
    """Compara las facturas informadas por los proveedores con nuestro libro del SII y con NetSuite.
    netsuite: lista de dicts {nif_t, nif, num, fexp(date), total, id, origen} (facturas de compra y abonos de proveedor).
    Devuelve la lista de informadas no contrastadas o parcialmente contrastadas con su resultado."""
    nuestras = cargar_nuestras_sii(base)
    en_sii = {(k[0], k[1], c['norm']) for k, cs in nuestras.items() for c in cs}
    ns_ix = defaultdict(list)
    vistos = set()
    for n in netsuite:
        k = (n['nif_t'], nif_norm(n['nif']), num_factura_norm(n['num']))
        if k in en_sii or (k, n.get('id')) in vistos:
            continue  # ya está en nuestro libro del SII (casada o no con el proveedor): no puede ser «no enviada»
        vistos.add((k, n.get('id')))
        ns_ix[(n['nif_t'], nif_norm(n['nif']))].append({'num': n['num'], 'norm': num_factura_norm(n['num']), 'fexp': n['fexp'],
                                                         'total': n['total'], 'id': n.get('id', '')})
    res = []
    for inf in cargar_informadas(base):
        est = inf['Estado_Cuadre']
        if est == 'Contrastada':
            continue
        fila = dict(inf, resultado='', nuestro_num='', nuestro_total=None, nuestro_periodo='', id_ns='', dias=None)
        if inf['fexp']:
            fila['dias'] = (hoy - inf['fexp']).days
        tipo, c = buscar(inf, nuestras.get((inf['nif_t'], inf['nif_p']), []))
        if est == 'Parcialmente contrastada':
            fila['resultado'] = 'Datos distintos del proveedor'
            if c:
                fila.update(nuestro_num=c['num'], nuestro_total=c['total'], nuestro_periodo=c['periodo'])
        elif tipo == 'igual':
            fila['resultado'] = 'En nuestro SII (otra fecha de expedición)' if c['fexp'] != inf['fexp'] else 'En nuestro SII (pendiente de cuadrar)'
            fila.update(nuestro_num=c['num'], nuestro_total=c['total'], nuestro_periodo=c['periodo'])
        elif tipo == 'numero':
            fila['resultado'] = 'En nuestro SII con otro número'
            fila.update(nuestro_num=c['num'], nuestro_total=c['total'], nuestro_periodo=c['periodo'])
        else:
            t2, n = buscar(inf, ns_ix.get((inf['nif_t'], inf['nif_p']), []))
            if t2:
                fila['resultado'] = 'En NetSuite, no enviada al SII'
                fila.update(nuestro_num=n['num'], nuestro_total=n['total'], id_ns=n['id'])
            else:
                fila['resultado'] = 'NO LA TENEMOS'
        res.append(fila)
    # ruido que no hace falta reclamar: facturas a cero y parejas factura/abono del mismo proveedor que se anulan
    faltan = [f for f in res if f['resultado'] == 'NO LA TENEMOS']
    for f in faltan:
        if f['nif_p'] in NIF_CONTABILIZADAS_AGRUPADAS:
            f['resultado'] = 'Contabilizada agrupada en NetSuite'
        elif abs(f['total']) <= TOL:
            f['resultado'] = 'Importe cero'
        elif f['Tipo_Factura'] == 'F2':
            # tickets (facturas simplificadas), p. ej. repostajes que luego se recogen en una factura mensual (F3)
            f['resultado'] = 'Ticket (factura simplificada)'
    libres = defaultdict(list)
    for f in faltan:
        if f['resultado'] == 'NO LA TENEMOS':
            libres[(f['nif_t'], f['nif_p'])].append(f)
    for grupo in libres.values():
        for f in grupo:
            if f['resultado'] != 'NO LA TENEMOS':
                continue
            pareja = next((g for g in grupo if g is not f and g['resultado'] == 'NO LA TENEMOS'
                           and abs(g['total'] + f['total']) <= TOL), None)
            if pareja:
                f['resultado'] = pareja['resultado'] = 'Factura y abono que se anulan'
                f['nuestro_num'], pareja['nuestro_num'] = pareja['num'], f['num']
    return res


# ------------------------------------------------------------------ consulta de NetSuite para los proveedores pendientes
def cmd_consulta(a):
    pend = pendientes_de_sii(a.base)
    nifs = sorted({p['nif_p'] for p in pend if p['nif_p']})
    if not nifs:
        open(a.salida, 'w', encoding='utf-8').write('')
        print(json.dumps({'proveedores': 0, 'facturas': 0}))
        return
    desde = min(p['fexp'] for p in pend if p['fexp'])
    desde = date(desde.year - (1 if desde.month <= 3 else 0), (desde.month - 4) % 12 + 1, 1)  # 3 meses antes
    # Se acota a cada sociedad con sus proveedores pendientes y a los importes buscados: el emparejamiento con NetSuite
    # exige el mismo importe (salvo número idéntico con otro importe, caso raro que quedaría como «NO LA TENEMOS»).
    sub_de = {v: k for k, v in subsidiarias().items()}
    por_sub = defaultdict(set)
    for p in pend:
        if p['nif_t'] in sub_de and p['nif_p']:
            por_sub[sub_de[p['nif_t']]].add(p['nif_p'])
    pares = ' OR '.join('(tl.subsidiary = %s AND UPPER(v.vatregnumber) IN (%s))' % (
        s, ', '.join("'%s', 'ES%s'" % (n, n) for n in sorted(ns))) for s, ns in sorted(por_sub.items(), key=lambda kv: int(kv[0])))
    importes = sorted({'%.2f' % abs(p['total']) for p in pend})
    sql = ("SELECT tl.subsidiary || '|' || t.type || '|' || t.tranid || '|' || TO_CHAR(t.trandate, 'YYYYMMDD') || '|' || "
           "v.vatregnumber || '|' || TO_CHAR(ROUND(t.foreigntotal * NVL(t.exchangerate, 1), 2)) || '|' || "
           "TO_CHAR(t.custbody_fecha_expedicion, 'YYYYMMDD') || '|' || t.posting || '|' || t.id AS r "
           "FROM transaction t JOIN transactionline tl ON tl.transaction = t.id AND tl.mainline = 'T' "
           "JOIN vendor v ON v.id = t.entity "
           "WHERE t.type IN ('VendBill', 'VendCred') AND t.voided = 'F' AND (%s) "
           "AND ROUND(ABS(t.foreigntotal * NVL(t.exchangerate, 1)), 2) IN (%s) "
           "AND t.trandate >= TO_DATE('%s', 'YYYY-MM-DD') ORDER BY t.id" % (pares, ', '.join(importes), desde.isoformat()))
    with open(a.salida, 'w', encoding='utf-8') as f:
        f.write(sql)
    print(json.dumps({'proveedores': len(nifs), 'facturas': len(pend), 'desde': desde.isoformat(), 'fichero': a.salida}))


def leer_netsuite_proveedores(paths, subs):
    """Resultado de la consulta de proveedores: subsidiaria|tipo|nº|fecha|NIF|total|fecha emisión SII|posting|id."""
    from sii_cruce_netsuite import leer_lineas, f8
    out = []
    for p in paths or []:
        for l in leer_lineas(p):
            x = l.split('|')
            if len(x) < 9 or x[0] not in subs:
                continue
            signo = -1.0  # mismo criterio que leer_netsuite(): factura de compra positiva, abono de proveedor negativo
            out.append({'nif_t': subs[x[0]], 'nif': x[4], 'num': x[2], 'fexp': f8(x[6]) or f8(x[3]),
                        'total': round(signo * _f(x[5]), 2), 'id': x[8], 'origen': 'proveedores'})
    return out


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    i = sp.add_parser('importar'); i.add_argument('--base', required=True); i.add_argument('--dir', required=True); i.add_argument('--nif', required=True)
    c = sp.add_parser('consulta'); c.add_argument('--base', required=True); c.add_argument('--salida', required=True)
    a = ap.parse_args()
    {'importar': cmd_importar, 'consulta': cmd_consulta}[a.cmd](a)


if __name__ == '__main__':
    main()
