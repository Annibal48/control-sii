"""Cruce del SII descargado con el libro de IVA de la contabilidad (de cualquier programa).

Resultados por factura del libro contable:
  OK                     está en el SII con los mismos importes (0,02 € de tolerancia)
  Importe distinto       está en el SII, pero la cuota o el total no coinciden
  Pendiente (en plazo)   no está en el SII, pero aún no han pasado 4 días hábiles
  FUERA DE PLAZO         no está en el SII y ya han pasado más de 4 días hábiles
  En el SII solo anulada en el SII solo consta anulada
Y además:
  Solo en el SII         registros del SII de los meses que cubre el libro que no están en la contabilidad
  Proveedores            facturas que los proveedores han declarado a nombre de la sociedad y que no tenemos
"""
import os
import re
import sys
from collections import OrderedDict, defaultdict
from datetime import date, datetime, timedelta

from controlsii import config as C

MOTOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'motor')
if MOTOR not in sys.path:
    sys.path.insert(0, MOTOR)

TOL = 0.02
PLAZO = 4  # días hábiles
RETENCIONES = (0.15, 0.07, 0.19, 0.24, 0.01, 0.02, 0.35)
LIBRO = {'E': 'Emitidas', 'R': 'Recibidas'}


# ------------------------------------------------------------------ utilidades
def nif_norm(s):
    s = re.sub(r'[^A-Z0-9]', '', str(s or '').upper())
    return s[2:] if s.startswith('ES') and len(s) == 11 else s


def _f8(s):
    s = (s or '').strip()[:10]
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _fl(s):
    try:
        return float(s) if s not in (None, '') else 0.0
    except ValueError:
        return 0.0


def festivos_nacionales(anios):
    """Fiestas nacionales (calculadas) más las adicionales del usuario (festivos_adicionales.txt)."""
    from sii_comun import festivos
    return festivos(anios)


def dias_habiles(d1, d2, festivos):
    """Días hábiles después de d1 hasta d2 (incluido)."""
    if d1 is None or d2 is None or d2 <= d1:
        return 0
    n, d = 0, d1
    while d < d2:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in festivos:
            n += 1
    return n


# ------------------------------------------------------------------ SII descargado
def cargar_sii(descargas):
    from sii_comun import leer_csv, carpeta_consolidado
    cd = carpeta_consolidado(descargas)

    def tabla(fn):
        cab, filas = leer_csv(os.path.join(descargas, cd, fn))
        return [dict(zip(cab, f)) for f in filas] if cab else []
    emi, rec = tabla('SII_Emitidas_Facturas.csv'), tabla('SII_Recibidas_Facturas.csv')
    for libro, rows in (('E', emi), ('R', rec)):
        for r in rows:
            r['libro'] = libro
            r['periodo'] = '%s/%s' % (r['Ejercicio'], r['Periodo'].zfill(2))
            r['fexp'] = _f8(r['Fecha_Expedicion'])
            r['cuota'] = _fl(r['Cuota_Repercutida'] if libro == 'E' else r['Cuota_Soportada'])
            # inversión del sujeto pasivo (intracomunitarias, obras…): la cuota autoliquidada va aparte y no suma al total
            r['cuota_isp'] = _fl(r.get('Cuota_ISP')) if libro == 'R' else 0.0
            r['recargo'] = _fl(r.get('Cuota_Recargo'))
            r['total'] = _fl(r['Total_Factura'])
            r['base'] = _fl(r['Base_Total'])
            r['cid'] = nif_norm(r['Contraparte_ID'])
            r['anulada'] = r['Estado'].strip().lower().startswith('anulad')
            r['usada'] = False
    return emi, rec


# ------------------------------------------------------------------ cruce
def _mes(d):
    return d.strftime('%Y/%m') if d else None


def _rango_meses(a, b):
    out, y, m = [], int(a[:4]), int(a[5:])
    while '%04d/%02d' % (y, m) <= b:
        out.append('%04d/%02d' % (y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def cruzar(facturas, emi, rec, hoy, festivos, desde):
    """facturas: las del libro contable (libros.extraer). desde: date del primer periodo descargado del SII.
    Devuelve (resultados, solo_sii, cobertura {(nif, libro): [meses]})."""
    ix_e, ix_r, ix_r2 = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in emi:
        ix_e[(r['NIF_Titular'], r['Num_Factura_Norm'])].append(r)
    for r in rec:
        ix_r[(r['NIF_Titular'], r['cid'], r['Num_Factura_Norm'])].append(r)
        ix_r2[(r['NIF_Titular'], r['Num_Factura_Norm'])].append(r)

    def elegir(cands, f):
        libres = [c for c in cands if not c['usada'] and not c['anulada']]
        if not libres:
            return None
        libres.sort(key=lambda c: (abs(c['total'] - f['total']) > TOL, c['fexp'] != f['fecha'], c['periodo']))
        return libres[0]

    res, meses = [], defaultdict(set)
    for f in sorted(facturas, key=lambda x: (x['nif_tit'], x['libro'], x['fecha'] or date(1900, 1, 1), x['numero'])):
        fref = f['fecha'] if f['libro'] == 'E' else (f['f_contab'] or f['fecha'])
        if fref is not None and fref < desde:
            continue  # anterior a lo descargado del SII
        if fref is not None:
            meses[(f['nif_tit'], f['libro'])].add(_mes(fref))
        nota, s = '', None
        if f['libro'] == 'E':
            cands = ix_e.get((f['nif_tit'], f['norm']), [])
            s = elegir(cands, f)
        else:
            cands = ix_r.get((f['nif_tit'], f['nif'], f['norm']), [])
            s = elegir(cands, f)
            if s is None:
                c2 = ix_r2.get((f['nif_tit'], f['norm']), [])
                s = elegir([c for c in c2 if abs(c['total'] - f['total']) <= TOL or abs(c['cuota'] - f['cuota']) <= TOL], f)
                if s is not None:
                    nota = 'Casada solo por nº de factura: NIF en contabilidad %s, en el SII %s' % (f['nif'] or '(vacío)', s['cid'])
                    cands = c2
        fila = OrderedDict(nif_tit=f['nif_tit'], libro=f['libro'], numero=f['numero'], fecha=f['fecha'], f_contab=f['f_contab'],
                           nif=f['nif'], nombre=f['nombre'], base=f['base'], cuota=f['cuota'], total=f['total'],
                           origen=f['origen'], resultado='', detalle=nota, periodo_sii='', fexp_sii=None, base_sii=None,
                           cuota_sii=None, total_sii=None, estado_sii='', dias=None)
        if s is None:
            anul = [c for c in cands if c['anulada']]
            dias = dias_habiles(fref, hoy, festivos) if fref else None
            fila['dias'] = dias
            if anul:
                fila['resultado'] = 'En el SII solo anulada'
                fila['periodo_sii'], fila['estado_sii'] = anul[0]['periodo'], anul[0]['Estado']
            elif dias is not None and dias <= PLAZO:
                fila['resultado'] = 'Pendiente (en plazo)'
            else:
                fila['resultado'] = 'FUERA DE PLAZO'
            if fref is None:
                fila['detalle'] = fila['detalle'] or 'La contabilidad no tiene fecha para esta factura'
            elif fref > hoy and not fila['detalle']:
                fila['detalle'] = 'Fecha contable prevista: %s' % fref.strftime('%d/%m/%Y')
            elif not fila['detalle']:
                desde_txt = 'la fecha de la factura' if f['libro'] == 'E' or not f['f_contab'] else 'la fecha contable'
                fila['detalle'] = '%d %s desde %s (%s)' % (dias, 'día hábil' if dias == 1 else 'días hábiles', desde_txt,
                                                         fref.strftime('%d/%m/%Y'))
        else:
            s['usada'] = True
            fila.update(periodo_sii=s['periodo'], fexp_sii=s['fexp'], base_sii=s['base'], cuota_sii=s['cuota'],
                        total_sii=s['total'], estado_sii=s['Estado'])
            if not fila['nombre']:
                fila['nombre'] = s['Contraparte_Nombre']
            con_total = f.get('total_real', True)  # sin columna de total en el libro, se compara la base
            dt = round((s['total'] - f['total']) if con_total else (s['base'] - f['base']), 2)
            dc = round(s['cuota'] - f['cuota'], 2)
            difs = []
            # IVA autoliquidado (adquisiciones intracomunitarias, inversión del sujeto pasivo): el SII lleva la cuota
            auto = abs(f['cuota']) <= TOL and abs(s['cuota']) > TOL and abs((dt - dc) if con_total else dt) <= TOL
            if auto:
                nota = (nota + '. ' if nota else '') + 'IVA autoliquidado: en el SII consta cuota %.2f' % s['cuota']
            isp = s.get('cuota_isp') or 0.0
            if not auto and abs(dc) > TOL and abs(isp) > TOL and abs(f['cuota'] - s['cuota'] - isp) <= TOL:
                # la contabilidad lleva como cuota el IVA autoliquidado; el total, con él o sin él (lo que se paga)
                dc = 0.0
                if abs(dt + isp) <= TOL:
                    dt = 0.0
                nota = (nota + '. ' if nota else '') + 'IVA autoliquidado (inversión del sujeto pasivo): %.2f' % isp
            recargo = s.get('recargo') or 0.0
            if not auto and abs(dc) > TOL and abs(recargo) > TOL and abs(f['cuota'] - s['cuota'] - recargo) <= TOL:
                dc = 0.0  # la cuota de la contabilidad lleva sumado el recargo de equivalencia (Business Central)
                nota = (nota + '. ' if nota else '') + 'La cuota de la contabilidad incluye el recargo de equivalencia (%.2f)' % recargo
            reagyp = _fl(s.get('Compensacion_REAGYP'))
            if abs(dc) > TOL and reagyp and abs(reagyp - f['cuota']) <= TOL:
                auto = True  # régimen especial agrario: en el SII va como compensación, no como cuota
                nota = (nota + '. ' if nota else '') + 'Compensación REAGYP de %.2f (en el SII no es cuota)' % reagyp
            if not auto and abs(dc) > TOL:
                difs.append('cuota SII %.2f / contabilidad %.2f' % (s['cuota'], f['cuota']))
            if not auto and abs(dt) > TOL:
                ret = None
                if abs(dc) <= TOL and s['base'] and con_total:
                    ret = next((p for p in RETENCIONES if abs(dt - s['base'] * p) <= max(TOL, abs(s['base']) * 0.0005)), None)
                if ret is not None:
                    nota = (nota + '. ' if nota else '') + 'Total de la contabilidad neto de retención del %d %%' % round(ret * 100)
                elif con_total:
                    difs.append('total SII %.2f / contabilidad %.2f' % (s['total'], f['total']))
                else:
                    difs.append('base SII %.2f / contabilidad %.2f' % (s['base'], f['base']))
            if s['fexp'] and f['fecha'] and f.get('fecha_real', True) and s['fexp'] != f['fecha']:
                nota = (nota + '. ' if nota else '') + 'Fecha de expedición SII %s / contabilidad %s' % (
                    s['fexp'].strftime('%d/%m/%Y'), f['fecha'].strftime('%d/%m/%Y'))
            fila['resultado'] = 'Importe distinto' if difs else 'OK'
            fila['detalle'] = '; '.join(difs) + ('. ' + nota if difs and nota else nota if not difs else '')
            if s['Estado'].strip().lower() not in ('correcta', 'correcto', ''):
                fila['detalle'] = ('Estado en la AEAT: %s. ' % s['Estado']) + fila['detalle']
        res.append(fila)

    # facturas y abonos sin enviar que se anulan entre sí (mismo cliente o proveedor)
    sin = defaultdict(list)
    for fila in res:
        if fila['resultado'] in ('FUERA DE PLAZO', 'Pendiente (en plazo)'):
            sin[(fila['nif_tit'], fila['libro'], fila['nif'])].append(fila)
    for grupo in sin.values():
        for a in grupo:
            if a.get('_pareja'):
                continue
            b = next((b for b in grupo if b is not a and not b.get('_pareja') and abs(a['total']) > TOL
                      and abs(a['total'] + b['total']) <= TOL), None)
            if b:
                a['_pareja'] = b['_pareja'] = True
                a['detalle'] = 'Se anula con %s. %s' % (b['numero'], a['detalle'])
                b['detalle'] = 'Se anula con %s. %s' % (a['numero'], b['detalle'])
    for fila in res:
        fila.pop('_pareja', None)

    # meses que cubre cada libro (del primero al último): los registros del SII de esos meses sin casar son «Solo en el SII»
    cobertura = {k: _rango_meses(min(v), max(v)) for k, v in meses.items()}
    solo_sii = []
    for r in emi + rec:
        cub = cobertura.get((r['NIF_Titular'], r['libro']))
        if cub and r['periodo'] in cub and not r['usada'] and not r['anulada'] and (abs(r['total']) > TOL or abs(r['cuota']) > TOL):
            solo_sii.append(r)
    return res, solo_sii, cobertura


def proveedores(descargas, facturas, hoy, con_libro, nifs):
    """Facturas que los proveedores han declarado a nombre de nuestras sociedades, comparadas con nuestro SII y,
    si lo hay, con el libro de recibidas de la contabilidad. con_libro: NIF de las sociedades con libro de recibidas."""
    import sii_proveedores as PROV
    if not os.path.isfile(os.path.join(descargas, PROV.carpeta_consolidado(descargas), PROV.FICHERO)):
        return []
    lista = [{'nif_t': f['nif_tit'], 'nif': f['nif'], 'num': f['numero'], 'fexp': f['fecha'], 'total': f['total'],
              'id': f['origen'], 'origen': 'contabilidad'} for f in facturas if f['libro'] == 'R']
    res = [r for r in PROV.clasificar(descargas, lista, hoy) if r['nif_t'] in nifs]
    for r in res:
        if r['resultado'] == 'NO LA TENEMOS' and r['nif_t'] not in con_libro:
            r['resultado'] = 'No está en nuestro SII'
    return res
