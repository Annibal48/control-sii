"""Estadísticas según el SII: IVA por mes, plazos de envío, clientes y proveedores, y estado y cuadre.

Todo sale del consolidado, es decir, de lo que la AEAT tiene registrado, no de la contabilidad. Cada factura cuenta en
su periodo de liquidación del SII (ejercicio y mes) y las anuladas no suman importes ni cuentan en los plazos.
"""
import os
from bisect import bisect_right
from collections import Counter, OrderedDict, defaultdict
from datetime import date, timedelta

from controlsii import extraer as X
from controlsii.nif import normalizar as nif_norm

PLAZO = 4       # días hábiles para llevar cada factura al SII (los mismos que revisa el Excel del consolidado)
PLAZO_2017 = 8  # en 2017, el primer año del SII, eran ocho
# sanción por llevar el SII con retraso (art. 200.3 de la Ley General Tributaria): un 0,5 % del importe de cada factura,
# con un mínimo de 300 € y un máximo de 6.000 € por trimestre. Orientativa: sin reducciones.
SANCION_PCT, SANCION_MIN, SANCION_MAX = 0.005, 300.0, 6000.0
MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
ESTADOS = OrderedDict([('correcta', 'Correctas'), ('aceptadaconerrores', 'Aceptadas con errores'), ('anulada', 'Anuladas')])
CUADRES = ['Contrastada', 'Parcialmente contrastada', 'No contrastada', 'En proceso de contraste', 'No contrastable']

_CACHE = {}


def _num(v):
    try:
        return float(v) if v not in ('', None) else 0.0
    except ValueError:
        return 0.0


def facturas(dir_cons, libro):
    """Las facturas de un libro del consolidado con lo que necesitan las estadísticas (se leen una vez mientras no
    cambie el CSV). libro: 'emitidas' o 'recibidas'."""
    ruta = os.path.join(dir_cons, X.FICHEROS[libro][0])
    try:
        marca = os.path.getmtime(ruta)
    except OSError:
        return []
    c = _CACHE.get(ruta)
    if c and c[0] == marca:
        return c[1]
    cab, ix, filas = X._leer(ruta)
    out = []
    for f in filas:
        if len(f) < len(cab):
            continue
        g = lambda k: f[ix[k]].strip() if k in ix else ''  # noqa: E731
        mes, ej = X._mes(g('Periodo')), g('Ejercicio')
        if not mes or not ej.isdigit():
            continue
        estado = g('Estado').lower().replace(' ', '')
        r = {'nif_soc': g('NIF_Titular'), 'sociedad': g('Sociedad'), 'periodo': date(int(ej), mes, 1),
             'expedicion': X._fecha_iso(g('Fecha_Expedicion')), 'presentacion': X._fecha_iso(g('Fecha_Presentacion')),
             'num': g('Num_Factura'), 'nif': nif_norm(g('Contraparte_ID')), 'nombre': g('Contraparte_Nombre'),
             'base': _num(g('Base_Total')), 'total': _num(g('Total_Factura')), 'recargo': _num(g('Cuota_Recargo')),
             'estado': estado, 'anulada': estado.startswith('anulad'), 'cuadre': g('Estado_Cuadre')}
        if libro == 'emitidas':
            r['cuota'] = _num(g('Cuota_Repercutida'))
        else:
            r['cuota'], r['isp'] = _num(g('Cuota_Soportada')), _num(g('Cuota_ISP'))
            deducible = g('Cuota_Deducible')
            r['deducible'] = _num(deducible) if deducible != '' else r['cuota'] + r['isp']
            r['registro'] = X._fecha_iso(g('Fecha_Registro_Contable'))
        out.append(r)
    _CACHE[ruta] = (marca, out)
    return out


def meses(desde, hasta):
    """El primer día de cada mes de desde a hasta."""
    out, d = [], date(desde.year, desde.month, 1)
    while d <= hasta:
        out.append(d)
        d = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return out


def _txt(m):
    return '%d/%02d' % (m.year, m.month)


def _dia(d):
    return d.strftime('%d/%m/%Y') if d else ''


def habiles(a, b, festivos):
    """Días hábiles después de a hasta b (incluido), sin sábados, domingos ni festivos (como sii_comun.dias_habiles).
    festivos: lista ordenada de los festivos que caen entre semana."""
    if b <= a:
        return 0
    semanas, resto = divmod((b - a).days, 7)
    n, d = semanas * 5, a + timedelta(days=semanas * 7)
    for _ in range(resto):
        d += timedelta(days=1)
        n += d.weekday() < 5
    return n - (bisect_right(festivos, b) - bisect_right(festivos, a))


def _plazo(d):
    return PLAZO_2017 if d.year == 2017 else PLAZO


def retraso(libro, r, festivos):
    """(fuera de plazo, días hábiles hasta su registro en el SII, motivo) o None si falta la fecha de presentación.
    Emitidas: 4 días hábiles desde la expedición. Recibidas: 4 desde el registro contable y, en todo caso, antes del
    día 16 del mes siguiente a su periodo."""
    b = r['presentacion']
    if b is None:
        return None
    if libro == 'emitidas':
        if r['expedicion'] is None:
            return None
        n = habiles(r['expedicion'], b, festivos)
        return n > _plazo(r['expedicion']), n, 'desde la expedición'
    a, p = r.get('registro'), r['periodo']
    limite = date(p.year + (p.month == 12), p.month % 12 + 1, 15)
    n = habiles(a, b, festivos) if a else None
    if n is not None and n > _plazo(a):
        return True, n, 'desde el registro contable'
    if b > limite:
        return True, n, 'después del día 15 del mes siguiente'
    return False, n, 'desde el registro contable'


def calcular(emitidas, recibidas, desde, hasta, nif=None, sociedades=None, festivos=(), top=10):
    """Las cuatro estadísticas de las facturas cuyo periodo del SII va de desde a hasta (de una sociedad o de todas).
    sociedades: {NIF: nombre} de las configuradas (para nombrarlas y marcar las del grupo)."""
    sociedades = sociedades or {}
    dentro = lambda r: (not nif or r['nif_soc'] == nif) and desde <= r['periodo'] <= hasta  # noqa: E731
    E = [r for r in emitidas if dentro(r)]
    R = [r for r in recibidas if dentro(r)]
    Ev = [r for r in E if not r['anulada']]
    Rv = [r for r in R if not r['anulada']]
    fest = sorted({f for f in festivos if f.weekday() < 5})
    return {'iva': _iva(Ev, Rv, desde, hasta, sociedades, por_sociedad=not nif),
            'plazos': _plazos(Ev, Rv, fest, sociedades, top),
            'contrapartes': {'clientes': _ranking(Ev, sociedades, top), 'proveedores': _ranking(Rv, sociedades, top)},
            'estado': {'emitidas': _estados(E), 'recibidas': _estados(R),
                       'cuadre': {'emitidas': _cuadre(Ev), 'recibidas': _cuadre(Rv)}},
            'facturas': {'emitidas': len(E), 'recibidas': len(R)}}


# ------------------------------------------------------------------ IVA según el SII
def _iva(E, R, desde, hasta, sociedades, por_sociedad):
    """Por mes: repercutido, recargo, autoliquidado (inversión del sujeto pasivo e intracomunitarias), devengado,
    deducible y resultado (devengado − deducible), como en el 303 o el 322, pero según lo registrado en el SII."""
    vacio = lambda: {'repercutido': 0.0, 'recargo': 0.0, 'autoliquidado': 0.0, 'deducible': 0.0}  # noqa: E731
    por_mes = OrderedDict((m, vacio()) for m in meses(desde, hasta))
    por_soc = defaultdict(vacio)
    for r in E:
        for d in (por_mes.get(r['periodo']), por_soc[r['nif_soc']]):
            if d is not None:
                d['repercutido'] += r['cuota']
                d['recargo'] += r['recargo']
    for r in R:
        for d in (por_mes.get(r['periodo']), por_soc[r['nif_soc']]):
            if d is not None:
                d['autoliquidado'] += r['isp']
                d['deducible'] += r['deducible']

    def cifras(d):
        dev = d['repercutido'] + d['recargo'] + d['autoliquidado']
        return {k: round(v, 2) for k, v in dict(d, devengado=dev, resultado=dev - d['deducible']).items()}

    filas = [dict(periodo=_txt(m), **cifras(d)) for m, d in por_mes.items()]
    total = cifras({k: sum(d[k] for d in por_mes.values()) for k in vacio()})
    nombres = {r['nif_soc']: r['sociedad'] for r in E + R}
    socs = [dict(nif=n, nombre=sociedades.get(n) or nombres.get(n, n), **cifras(d)) for n, d in por_soc.items()]
    socs.sort(key=lambda s: s['nombre'])
    return {'meses': filas, 'total': total, 'sociedades': socs if por_sociedad else [],
            'grafico': _grafico(filas)}


def _grafico(filas):
    """Puntos del gráfico: por mes (hasta 24), por trimestre (hasta 6 años) o por año."""
    if len(filas) <= 24:
        varios = len({f['periodo'][:4] for f in filas}) > 1
        return {'unidad': 'mes', 'puntos': [dict(_suma([f]), etiqueta=MESES[int(f['periodo'][5:]) - 1] + (
            ' ' + f['periodo'][2:4] if varios else ''), periodo=f['periodo']) for f in filas]}
    unidad = 'trimestre' if len(filas) <= 72 else 'año'
    grupos = OrderedDict()
    for f in filas:
        y, m = int(f['periodo'][:4]), int(f['periodo'][5:])
        clave = '%dT %02d' % ((m - 1) // 3 + 1, y % 100) if unidad == 'trimestre' else str(y)
        grupos.setdefault(clave, []).append(f)
    return {'unidad': unidad, 'puntos': [dict(_suma(fs), etiqueta=k, periodo=fs[0]['periodo'] + '–' + fs[-1]['periodo'])
                                         for k, fs in grupos.items()]}


def _suma(fs):
    return {k: round(sum(f[k] for f in fs), 2) for k in ('devengado', 'deducible', 'resultado')}


# ------------------------------------------------------------------ plazos de envío
def _plazos(E, R, festivos, sociedades, top):
    libros, por_mes, tarde = {}, defaultdict(lambda: {'emitidas': [0, 0], 'recibidas': [0, 0]}), []
    por_soc = defaultdict(lambda: [0, 0])  # facturas con fecha y fuera de plazo, de los dos libros
    for libro, rs in (('emitidas', E), ('recibidas', R)):
        fuera = sin = 0
        importe = 0.0
        for r in rs:
            x = retraso(libro, r, festivos)
            if x is None:
                sin += 1
                continue
            mes, soc = por_mes[r['periodo']][libro], por_soc[r['nif_soc']]
            mes[0] += 1
            soc[0] += 1
            if x[0]:
                fuera += 1
                mes[1] += 1
                soc[1] += 1
                importe += r['total']
                tarde.append((libro, r, x))
        con_fecha = len(rs) - sin
        libros[libro] = {'facturas': len(rs), 'sin_fecha': sin, 'fuera': fuera, 'en_plazo': con_fecha - fuera,
                         'pct_en_plazo': round((con_fecha - fuera) * 100.0 / con_fecha, 1) if con_fecha else None,
                         'importe_fuera': round(importe, 2)}
    # posible sanción, por sociedad y trimestre (del periodo de las facturas)
    trimestres = defaultdict(lambda: [0, 0.0])
    for libro, r, x in tarde:
        t = trimestres[(r['nif_soc'], r['periodo'].year, (r['periodo'].month - 1) // 3 + 1)]
        t[0] += 1
        t[1] += abs(r['total'])
    nombres = {r['nif_soc']: r['sociedad'] for r in E + R}
    sancion = []
    for (nif, y, t), (n, imp) in trimestres.items():
        sancion.append({'nif': nif, 'sociedad': sociedades.get(nif) or nombres.get(nif, nif), 'trimestre': '%d %dT' % (y, t),
                        'facturas': n, 'importe': round(imp, 2),
                        'sancion': round(min(max(imp * SANCION_PCT, SANCION_MIN), SANCION_MAX), 2)})
    sancion.sort(key=lambda s: (-s['sancion'], s['trimestre'], s['sociedad']))
    por_sociedad = {}
    for x in sorted(sancion, key=lambda x: x['trimestre']):
        g = por_sociedad.setdefault(x['nif'], {'nif': x['nif'], 'sociedad': x['sociedad'], 'trimestres': [], 'facturas': 0,
                                               'importe': 0.0, 'sancion': 0.0})
        g['trimestres'].append(x['trimestre'])
        g['facturas'] += x['facturas']
        g['importe'] = round(g['importe'] + x['importe'], 2)
        g['sancion'] = round(g['sancion'] + x['sancion'], 2)
    tarde.sort(key=lambda t: (-(t[2][1] or 0), -abs(t[1]['total'])))
    peores = [{'libro': 'Emitida' if libro == 'emitidas' else 'Recibida', 'sociedad': sociedades.get(r['nif_soc']) or r['sociedad'],
               'num': r['num'], 'nombre': r['nombre'], 'fecha': _dia(r['expedicion'] if libro == 'emitidas' else r.get('registro')),
               'presentacion': _dia(r['presentacion']), 'dias': x[1], 'motivo': x[2], 'total': r['total']}
              for libro, r, x in tarde[:top]]
    socs = [{'nif': n, 'nombre': sociedades.get(n) or nombres.get(n, n), 'facturas': t, 'fuera': f,
             'pct_en_plazo': round((t - f) * 100.0 / t, 1) if t else None} for n, (t, f) in por_soc.items()]
    socs.sort(key=lambda x: (x['pct_en_plazo'] if x['pct_en_plazo'] is not None else 101, x['nombre']))
    return {'emitidas': libros['emitidas'], 'recibidas': libros['recibidas'], 'sociedades': socs,
            'meses': [dict(periodo=_txt(m), **v) for m, v in sorted(por_mes.items())],
            'sancion': {'total': round(sum(s['sancion'] for s in sancion), 2), 'trimestres': sancion,
                        'sociedades': sorted(por_sociedad.values(), key=lambda g: (-g['sancion'], g['sociedad']))},
            'peores': peores, 'plazo': PLAZO}


# ------------------------------------------------------------------ clientes y proveedores
def _ranking(rs, sociedades, top):
    """Los que más facturan (o te facturan) por base imponible, con su peso en el total del libro."""
    total = sum(r['base'] for r in rs)
    grupos = defaultdict(lambda: {'base': 0.0, 'facturas': 0, 'nombres': Counter()})
    for r in rs:
        g = grupos[r['nif'] or r['nombre']]
        g['base'] += r['base']
        g['facturas'] += 1
        g['nombres'][r['nombre']] += 1
    filas = []
    for clave, g in sorted(grupos.items(), key=lambda kv: -kv[1]['base'])[:top]:
        filas.append({'nif': clave if clave != g['nombres'].most_common(1)[0][0] else '',
                      'nombre': g['nombres'].most_common(1)[0][0] or clave, 'facturas': g['facturas'],
                      'base': round(g['base'], 2), 'pct': round(g['base'] * 100.0 / total, 1) if total > 0 else None,
                      'grupo': clave in sociedades})
    return {'total': round(total, 2), 'contrapartes': len(grupos), 'filas': filas}


# ------------------------------------------------------------------ estado y cuadre
def _estados(rs):
    """Facturas e importe por estado en la AEAT: correctas, aceptadas con errores, anuladas (y otras, si las hay)."""
    cuenta = OrderedDict((k, [0, 0.0]) for k in ESTADOS)
    for r in rs:
        k = r['estado'] if r['estado'] in ESTADOS else 'otras'
        c = cuenta.setdefault(k, [0, 0.0])
        c[0] += 1
        c[1] += r['total']
    return [{'estado': ESTADOS.get(k, 'Otros estados'), 'clave': k, 'facturas': n, 'importe': round(imp, 2)}
            for k, (n, imp) in cuenta.items() if n or k in ESTADOS]


def _cuadre(rs):
    """Cuántas facturas ha contrastado ya la otra parte (clientes o proveedores que también llevan el SII)."""
    c = Counter(r['cuadre'] or 'Sin dato' for r in rs)
    orden = CUADRES + sorted(k for k in c if k not in CUADRES)
    return [{'cuadre': k, 'facturas': c[k], 'pct': round(c[k] * 100.0 / len(rs), 1) if rs else None}
            for k in orden if c[k] or k in CUADRES[:3]]
