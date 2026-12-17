"""Cruce intragrupo: lo que cada sociedad del grupo ha emitido a otra frente a lo que la otra tiene recibido, según el SII.

Empareja cada factura emitida de A a B con la recibida por B de A con el mismo número (normalizado: sin espacios,
signos ni ceros a la izquierda). Lo que no casa por número se intenta casar por fecha de expedición e importe
(números escritos de otra forma). Usa lo ya descargado (el consolidado): no consulta la AEAT.
"""
import os
from collections import Counter, OrderedDict, defaultdict
from datetime import date, datetime

from openpyxl import Workbook

from controlsii import config as C
from controlsii import extraer as X
from controlsii import informe as INF
from controlsii import ui

TOLERANCIA = 0.02  # euros, como en la comparación con la contabilidad
CUADRA, IMPORTE, FECHA, NUMERO = 'Cuadra', 'Importe distinto', 'Fecha distinta', 'Número distinto'
SOLO_E, SOLO_R = 'Solo emitida', 'Solo recibida'
ORDEN = [IMPORTE, SOLO_E, SOLO_R, NUMERO, FECHA, CUADRA]
COLORES = {IMPORTE: 'FBEBDD', SOLO_E: 'F6D5D1', SOLO_R: 'F6D5D1', NUMERO: 'FFF4D6', FECHA: 'FFF4D6', CUADRA: 'E8F1EA'}
QUE_HACER = {
    IMPORTE: 'Los importes no coinciden: revisa cuál de las dos está mal registrada.',
    FECHA: 'Mismos importes, distinta fecha de expedición: suele ser un error al registrarla.',
    NUMERO: 'Misma fecha e importe con otro número: probablemente es la misma factura escrita de otra forma.',
    SOLO_E: '%s la emitió y %s no la tiene registrada en el SII.',
    SOLO_R: '%s la tiene registrada como recibida y %s no la tiene emitida en el SII.',
}


def _f(v):
    try:
        return float(v) if v not in ('', None) else 0.0
    except ValueError:
        return 0.0


def _factura(f, ix, lib):
    """Lo que hace falta de una fila del consolidado."""
    cuota = _f(f[ix['Cuota_Repercutida']]) if lib == 'E' else _f(f[ix['Cuota_Soportada']])
    return {'titular': f[ix['NIF_Titular']].strip().upper(), 'otra': f[ix['Contraparte_ID']].strip().upper(),
            'num': f[ix['Num_Factura']].strip(), 'norm': f[ix['Num_Factura_Norm']].strip(),
            'fecha': X._fecha_iso(f[ix['Fecha_Expedicion']]),
            'periodo': '%s/%s' % (f[ix['Ejercicio']].strip(), f[ix['Periodo']].strip()),
            'base': _f(f[ix['Base_Total']]), 'cuota': cuota, 'total': _f(f[ix['Total_Factura']]),
            'isp': lib == 'R' and f[ix['ISP']].strip() == 'S', 'tipo': f[ix['Tipo_Factura']].strip()}


def _leer(dir_cons, lib, grupo):
    """Facturas del libro (E o R) entre sociedades del grupo, sin las anuladas. Devuelve (facturas, nº anuladas)."""
    _, ix, filas = X._leer(os.path.join(dir_cons, X.FICHEROS['emitidas' if lib == 'E' else 'recibidas'][0]))
    out, anuladas = [], 0
    for f in filas:
        if not ix or len(f) < len(ix):
            continue
        tit, otra = f[ix['NIF_Titular']].strip().upper(), f[ix['Contraparte_ID']].strip().upper()
        if tit not in grupo or otra not in grupo or tit == otra:
            continue
        if f[ix['Estado']].strip().lower().startswith('anulad'):
            anuladas += 1
            continue
        out.append(_factura(f, ix, lib))
    return out, anuladas


def _igual(a, b):
    return abs(a - b) <= TOLERANCIA


def cruzar(emitidas, recibidas):
    """Empareja. Devuelve una lista de (resultado, emitida o None, recibida o None)."""
    rec = defaultdict(list)  # (emisor, receptor, número normalizado) -> recibidas
    for r in sorted(recibidas, key=lambda r: (r['fecha'] or date.min, r['num'])):
        rec[(r['otra'], r['titular'], r['norm'])].append(r)
    pares, sueltas_e = [], []
    for e in sorted(emitidas, key=lambda e: (e['fecha'] or date.min, e['num'])):
        lista = rec.get((e['titular'], e['otra'], e['norm']))
        if not lista:
            sueltas_e.append(e)
            continue
        r = lista.pop(0)
        cuota_ok = r['isp'] or _igual(e['cuota'], r['cuota'])  # con inversión del sujeto pasivo, el emisor no repercute
        if not (_igual(e['base'], r['base']) and cuota_ok):
            pares.append((IMPORTE, e, r))
        elif e['fecha'] != r['fecha']:
            pares.append((FECHA, e, r))
        else:
            pares.append((CUADRA, e, r))
    # lo que queda: mismo emisor y receptor, misma fecha y mismo total -> la misma factura con otro número
    resto = defaultdict(list)
    for lista in rec.values():
        for r in lista:
            resto[(r['otra'], r['titular'], r['fecha'], round(r['total'], 2))].append(r)
    for e in sueltas_e:
        cand = resto.get((e['titular'], e['otra'], e['fecha'], round(e['total'], 2)))
        if e['fecha'] and cand:
            pares.append((NUMERO, e, cand.pop(0)))
        else:
            pares.append((SOLO_E, e, None))
    for lista in resto.values():
        pares.extend((SOLO_R, None, r) for r in lista)
    return pares


def _en_rango(par, desde, hasta):
    _, e, r = par
    return any(x and x['fecha'] and desde <= x['fecha'] <= hasta for x in (e, r))


def _pareja(par):
    _, e, r = par
    return (e['titular'], e['otra']) if e else (r['otra'], r['titular'])


def _fila(par, nombres, ctl):
    res, e, r = par
    emisor, receptor = _pareja(par)
    ne, nr = nombres.get(emisor, emisor), nombres.get(receptor, receptor)
    g = lambda x, k: x[k] if x else None  # noqa: E731
    dif = (e['total'] if e else 0.0) - (r['total'] if r else 0.0)
    que = QUE_HACER.get(res, '')
    if res == SOLO_E:
        que = que % (ne, nr)
        cerr = (ctl.get(receptor) or {}).get('Rec_Cerrado_Hasta', '')
        if e['periodo'].replace('/', '') > cerr.replace('/', ''):
            que += ' Puede estar pendiente: las recibidas de %s están cerradas hasta %s.' % (nr, cerr or 'ningún mes')
    elif res == SOLO_R:
        que = que % (nr, ne)
    elif res == IMPORTE and r and r['isp']:
        que += ' (Con inversión del sujeto pasivo solo se compara la base.)'
    return [res, ne, nr, g(e, 'num'), g(r, 'num'), g(e, 'fecha'), g(r, 'fecha'), g(e, 'periodo'), g(r, 'periodo'),
            g(e, 'base'), g(r, 'base'), g(e, 'cuota'), g(r, 'cuota'), round(dif, 2), que]


CAB = ['Resultado', 'Emisor', 'Receptor', 'Nº factura emitida', 'Nº factura recibida', 'Expedición (emisor)',
       'Expedición (receptor)', 'Periodo emisor', 'Periodo receptor', 'Base emitida', 'Base recibida',
       'Cuota emitida', 'Cuota recibida', 'Diferencia total', 'Qué pasa']
ANCHOS = [16, 26, 26, 16, 16, 11, 11, 9, 9, 13, 13, 12, 12, 12, 60]
FORMATOS = {5: INF.FMT_FECHA, 6: INF.FMT_FECHA, 9: INF.FMT_EUR, 10: INF.FMT_EUR, 11: INF.FMT_EUR, 12: INF.FMT_EUR,
            13: INF.FMT_EUR}


def resumen_parejas(pares, nombres):
    """Una fila por emisor → receptor: lo emitido, lo recibido, la diferencia y cuántas de cada resultado."""
    acc = OrderedDict()
    for par in pares:
        res, e, r = par
        k = _pareja(par)
        a = acc.setdefault(k, {'ne': 0, 'be': 0.0, 'ce': 0.0, 'nr': 0, 'br': 0.0, 'cr': 0.0, 'res': Counter()})
        if e:
            a['ne'] += 1
            a['be'] += e['base']
            a['ce'] += e['cuota']
        if r:
            a['nr'] += 1
            a['br'] += r['base']
            a['cr'] += r['cuota']
        a['res'][res] += 1
    filas = []
    for (em, rc), a in acc.items():
        filas.append([nombres.get(em, em), nombres.get(rc, rc), a['ne'], a['be'], a['nr'], a['br'],
                      round(a['be'] - a['br'], 2), a['ce'], a['cr'], round(a['ce'] - a['cr'], 2), a['res'][CUADRA],
                      a['res'][IMPORTE] + a['res'][FECHA] + a['res'][NUMERO], a['res'][SOLO_E], a['res'][SOLO_R]])
    filas.sort(key=lambda f: (-abs(f[6]), -(f[11] + f[12] + f[13]), f[0], f[1]))
    return filas


def _procedencia(wb, op, cuenta, anuladas, avs, ctl, grupo):
    ws = wb.active
    ws.title = 'Procedencia'
    INF._titulo(ws, 'Cruce intragrupo · %s a %s' % (op['texto_desde'], op['texto_hasta']),
                'Lo que cada sociedad emitió a otra del grupo frente a lo que la otra tiene recibido, según el SII',
                'Importes en euros')
    descargas = sorted({(ctl.get(n) or {}).get('Rec_Fecha_Descarga', '') for n in grupo} - {''})
    filas = [
        ('Facturas', 'Con fecha de expedición entre %s y %s (de la emitida o de la recibida)'
         % (op['desde'].strftime('%d/%m/%Y'), op['hasta'].strftime('%d/%m/%Y'))),
        ('Sociedades del grupo', '%d, las configuradas en Control SII' % len(grupo)),
        ('Cómo se emparejan', 'Por emisor, receptor y nº de factura sin espacios, signos ni ceros a la izquierda; lo '
                              'que no casa, por fecha de expedición e importe total'),
        ('Margen en importes', '%.2f €' % TOLERANCIA),
        ('Anuladas', '%d facturas anuladas en el SII no se cruzan' % anuladas),
        ('Resultado', ' · '.join('%s: %d' % (k, cuenta.get(k, 0)) for k in ORDEN)),
        ('Datos descargados de la AEAT', ', '.join(descargas) if descargas else 'sin fecha registrada'),
        ('Generado', datetime.now().strftime('%d/%m/%Y %H:%M')),
    ]
    r = 6
    for k, v in filas:
        ws.cell(r, 2, k).font = INF._f(color=INF.GRIS)
        ws.cell(r, 3, v).font = INF._f()
        r += 1
    r += 1
    ws.cell(r, 2, 'Qué puede faltar').font = INF._f(10, bold=True, color=INF.NAVY)
    for a in avs or ['Nada: todo lo pedido está descargado y cerrado.']:
        r += 1
        ws.cell(r, 2, a).font = INF._f()
    ws.column_dimensions['B'].width = 30
    ws.column_dimensions['C'].width = 100
    INF._impresion(ws, 3, 6)


def calcular(cfg, op, al_paso=None):
    """El cruce, sin escribir nada. op: desde y hasta (date). Devuelve un diccionario con pares, cuenta (por resultado),
    parejas (resumen por pareja), avisos, revisar y cuadran (filas como en el Excel), anuladas, ctl y grupo."""
    grupo = {s['nif'] for s in cfg.get('sociedades') or []}
    if len(grupo) < 2:
        raise ValueError('El cruce intragrupo necesita al menos dos sociedades configuradas.')
    nombres = {s['nif']: s['nombre'] for s in cfg['sociedades']}
    dir_cons = X.carpeta_consolidado(cfg)
    ctl = X.control(dir_cons)
    if al_paso:
        al_paso('Leyendo las facturas entre sociedades del grupo…')
    emitidas, an_e = _leer(dir_cons, 'E', grupo)
    recibidas, an_r = _leer(dir_cons, 'R', grupo)
    pares = [p for p in cruzar(emitidas, recibidas) if _en_rango(p, op['desde'], op['hasta'])]
    cuenta = Counter(p[0] for p in pares)
    avs = X.avisos({'nifs': None, 'libros': 'ambos', 'por': 'expedicion', 'desde': op['desde'], 'hasta': op['hasta']},
                   ctl, cfg, {'emitidas': {e['titular'] for e in emitidas}, 'recibidas': {r['titular'] for r in recibidas}})
    orden = {k: i for i, k in enumerate(ORDEN)}
    clave = lambda p: (orden[p[0]], _pareja(p), (p[1] or p[2])['fecha'] or date.min)  # noqa: E731
    return {'pares': pares, 'cuenta': cuenta, 'parejas': resumen_parejas(pares, nombres), 'avisos': avs,
            'revisar': [_fila(p, nombres, ctl) for p in sorted(pares, key=clave) if p[0] != CUADRA],
            'cuadran': [_fila(p, nombres, ctl)[:14] for p in sorted(pares, key=clave) if p[0] == CUADRA],
            'anuladas': an_e + an_r, 'ctl': ctl, 'grupo': grupo}


def escribir(cfg, op, calc, ruta=None):
    """El Excel del cruce ya calculado (texto_desde y texto_hasta de op, para el nombre). Devuelve su ruta."""
    res_par, revisar, cuadran = calc['parejas'], calc['revisar'], calc['cuadran']
    wb = Workbook()
    _procedencia(wb, op, calc['cuenta'], calc['anuladas'], calc['avisos'], calc['ctl'], calc['grupo'])
    INF._hoja(wb, 'Por pareja', ['Emisor', 'Receptor', 'Emitidas', 'Base emitida', 'Recibidas', 'Base recibida',
                                 'Diferencia base', 'Cuota emitida', 'Cuota recibida', 'Diferencia cuota', 'Cuadran',
                                 'Con diferencias', 'Solo emitidas', 'Solo recibidas'],
              res_par, [28, 28, 10, 15, 10, 15, 14, 14, 14, 14, 9, 11, 10, 10],
              {2: INF.FMT_NUM, 3: INF.FMT_EUR, 4: INF.FMT_NUM, 5: INF.FMT_EUR, 6: INF.FMT_EUR, 7: INF.FMT_EUR,
               8: INF.FMT_EUR, 9: INF.FMT_EUR, 10: INF.FMT_NUM, 11: INF.FMT_NUM, 12: INF.FMT_NUM, 13: INF.FMT_NUM},
              nota='Emisor → receptor, las de más diferencia primero', unidades='Importes en euros',
              total=[2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13], rotulo='Cruce por pareja de sociedades')
    INF._hoja(wb, 'Para revisar', CAB, revisar, ANCHOS, FORMATOS, col_estado=0, colores=COLORES,
              nota='%d facturas con alguna diferencia' % len(revisar), unidades='Importes en euros',
              rotulo='Facturas intragrupo para revisar')
    INF._hoja(wb, 'Cuadran', CAB[:14], cuadran, ANCHOS[:14], FORMATOS, nota='%d facturas' % len(cuadran),
              unidades='Importes en euros', total=[9, 10, 11, 12], rotulo='Facturas intragrupo que cuadran')
    ruta = ruta or os.path.join((cfg.get('rutas') or {}).get('informes') or
                                os.path.join(cfg['carpeta_datos'], C.SUB_INFORMES),
                                'Cruce intragrupo %s a %s.xlsx' % (op['texto_desde'].replace('/', '-'),
                                                                   op['texto_hasta'].replace('/', '-')))
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    try:
        INF.guardar_libro(wb, ruta)
    except PermissionError:  # abierto en Excel: se guarda con la hora
        base, ext = os.path.splitext(ruta)
        ruta = '%s %s%s' % (base, datetime.now().strftime('%H%M%S'), ext)
        INF.guardar_libro(wb, ruta)
    return ruta


def ejecutar_cruce(cfg, op, ruta=None, al_paso=None):
    """Calcula y escribe el Excel. Devuelve (ruta o None si no hay facturas, cuenta por resultado, filas del resumen
    por pareja, avisos)."""
    calc = calcular(cfg, op, al_paso)
    if not calc['pares']:
        return None, calc['cuenta'], calc['parejas'], calc['avisos']
    if al_paso:
        al_paso('Escribiendo el Excel (%d facturas)…' % len(calc['pares']))
    return escribir(cfg, op, calc, ruta), calc['cuenta'], calc['parejas'], calc['avisos']


def preguntar(cfg):
    """Desde y hasta. Devuelve op o None."""
    if len(cfg.get('sociedades') or []) < 2:
        ui.aviso('El cruce intragrupo necesita al menos dos sociedades configuradas.')
        return None
    ui.titulo('Cruce intragrupo', 'Lo que cada sociedad emitió a otra del grupo frente a lo que la otra tiene recibido')
    ui.texto()
    ui.info('Usa lo ya descargado: no consulta a Hacienda. Las fechas son de expedición de la factura.')
    ui.texto()
    hasta_def = X._hasta_propuesto(cfg)
    td, d = X._pedir_limite('Desde (un mes 2026/01, un día 15/01/2026 o un año)', hasta_def[:4] + '/01', False)
    while True:
        th, h = X._pedir_limite('Hasta', hasta_def, True)
        if h >= d:
            break
        ui.error('«Hasta» es anterior a «Desde».')
    return {'desde': d, 'hasta': h, 'texto_desde': td, 'texto_hasta': th}
