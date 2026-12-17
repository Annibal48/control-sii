# -*- coding: utf-8 -*-
"""Utilidades comunes para los libros registro SII descargados de la AEAT."""
import csv, io, re, json, os, time
from datetime import datetime, date, timedelta

LIBRO_R, LIBRO_E = 'Facturas recibidas', 'Facturas emitidas'


# ---------- lectura / escritura CSV de sociedad (formato de la consulta AEAT) ----------
def sociedad_valida(nif, carpeta):
    """NIF de 9 letras o cifras y carpeta de un solo nivel (sin barras, «..» ni unidad), como en config.py."""
    nif, carpeta = str(nif or ''), str(carpeta or '')
    return bool(re.fullmatch(r'[A-Z0-9]{9}', nif)) and carpeta == carpeta.strip() and carpeta.strip('. ') != '' \
        and not re.search(r'[\\/:*?"<>|\x00-\x1f]', carpeta)


def leer_csv(path):
    """Devuelve (cabecera, filas) de un CSV ';' UTF-8 con BOM. Si no existe -> (None, [])."""
    if not os.path.exists(path):
        return None, []
    with open(path, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.reader(f, delimiter=';'))
    if not rows:
        return None, []
    return rows[0], rows[1:]


def reemplazar(tmp, dst, intentos=4):
    """os.replace con reintentos: el antivirus o la sincronización (OneDrive) pueden tener el fichero un instante."""
    for intento in range(intentos):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if intento == intentos - 1:
                raise
            time.sleep(0.25 * (intento + 1))


def escribir_csv(path, cabecera, filas):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, delimiter=';', lineterminator='\r\n')
        w.writerow(cabecera)
        w.writerows(filas)


def norm_cab(s):
    return re.sub(r'\s+', '', s or '')


def parsear_export(txt, cabecera_canon):
    """Parsea el CSV exportado por la AEAT (windows-1252 ya decodificado).
    Devuelve filas con len(cabecera_canon) campos. Si la consulta no tiene datos -> []."""
    txt = txt.replace('\r\n', '\n').strip('\n')
    if not txt or ';' not in txt.split('\n', 1)[0]:
        return []  # "Sin Datos en la consulta"
    rows = list(csv.reader(io.StringIO(txt), delimiter=';'))
    cab = rows[0]
    n = len(cabecera_canon)
    # comprobar que las columnas coinciden con la cabecera canónica (ignorando espacios)
    cab_n = [norm_cab(c) for c in cab[:n]]
    can_n = [norm_cab(c) for c in cabecera_canon]
    if cab_n != can_n:
        dif = [(i, a, b) for i, (a, b) in enumerate(zip(cab_n, can_n)) if a != b][:5]
        raise ValueError('La cabecera exportada por la AEAT no coincide con la del fichero: %s' % dif)
    # columnas de fecha: la AEAT exporta unas como dd-mm-aaaa y otras como aaaa-mm-dd (desde nov-2026 la
    # Fecha Expedición de emitidas). En el CSV de la sociedad se guardan siempre como dd-mm-aaaa.
    i_fechas = [i for i, c in enumerate(cabecera_canon) if norm_cab(c).lower().startswith('fecha')]
    out = []
    for r in rows[1:]:
        if not any(x.strip() for x in r):
            continue
        if r[0].strip().lower().startswith('sin datos') and not any(x.strip() for x in r[1:]):
            continue  # "Sin Datos en la consulta" debajo de la cabecera
        if len(r) < n:
            r = r + [''] * (n - len(r))
        r = r[:n]
        for i in i_fechas:
            r[i] = fecha_dmy(r[i])
        out.append(r)
    return out


_ISO = re.compile(r'^\s*(\d{4})-(\d{2})-(\d{2})(.*)$')


def fecha_dmy(s):
    """'aaaa-mm-dd[ hh:mm:ss]' -> 'dd-mm-aaaa[ hh:mm:ss]'. Cualquier otro valor se devuelve igual."""
    m = _ISO.match(s or '')
    return '%s-%s-%s%s' % (m.group(3), m.group(2), m.group(1), m.group(4)) if m else s


def leer_zip_aeat(path):
    """Texto del CSV que viene dentro del ZIP de exportación de la AEAT (windows-1252)."""
    import zipfile
    with zipfile.ZipFile(path) as z:
        nombres = z.namelist()
        if not nombres:
            return ''
        return z.read(nombres[0]).decode('cp1252')


def carpeta_consolidado(base):
    """Nombre de la carpeta del consolidado dentro de '01. Descargas AEAT': '00. CONSOLIDADO' (desde el 19/11/2026)
    o 'CONSOLIDADO' (nombre anterior). Si no está ninguna, se para con un error claro en vez de no hacer nada."""
    for n in ('00. CONSOLIDADO', 'CONSOLIDADO'):
        if os.path.isfile(os.path.join(base, n, 'SII_Sociedades.csv')):
            return n
    raise SystemExit('No encuentro la carpeta del consolidado (00. CONSOLIDADO con SII_Sociedades.csv) dentro de %s' % base)


# ---------- conversiones ----------
def num(s):
    if s is None:
        return None
    s = str(s).strip()
    if s == '':
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        v = float(s)
    except ValueError:
        return None
    return int(v) if v.is_integer() and '.' not in s else v


def fnum(s):
    v = num(s)
    return float(v) if v is not None else 0.0


def fecha(s):
    s = (s or '').strip()
    if not s:
        return None
    for fmt in ('%d-%m-%Y %H:%M:%S', '%d-%m-%Y', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def iso(d, con_hora=False):
    if d is None:
        return ''
    return d.strftime('%Y-%m-%d %H:%M:%S' if con_hora else '%Y-%m-%d')


def num_factura_norm(s):
    t = re.sub(r'[^A-Z0-9]', '', (s or '').upper())
    t = t.lstrip('0')
    return t


def r2(x):
    return round(x + 0.0, 2)


# ---------- periodos ----------
def periodo_cierre(ej, per):
    """Un periodo (mes) se considera cerrado a partir del día 16 del mes siguiente."""
    ej, per = int(ej), int(per)
    y, m = (ej + 1, 1) if per == 12 else (ej, per + 1)
    return date(y, m, 16)


def periodo_inicio(ej, per):
    return date(int(ej), int(per), 1)


# ---------- festivos y días hábiles ----------
def pascua(y):
    """Domingo de Pascua (algoritmo de Meeus/Jones/Butcher, calendario gregoriano)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes, dia = divmod(h + l - 7 * m + 114, 31)
    return date(y, mes, dia + 1)


FIESTAS_FIJAS = ((1, 1), (1, 6), (5, 1), (8, 15), (10, 12), (11, 1), (12, 6), (12, 8), (12, 25))


def festivos_nacionales(anios):
    """Fiestas comunes a toda España: las nueve de fecha fija y el Viernes Santo.
    No incluye las autonómicas ni las locales (se pueden añadir en festivos_adicionales.txt, ver festivos())."""
    fs = set()
    for y in anios:
        fs.update(date(y, m, d) for m, d in FIESTAS_FIJAS)
        fs.add(pascua(y) - timedelta(days=2))
    return fs


def ruta_festivos_adicionales():
    return os.path.join(os.path.dirname(ruta_config()), 'festivos_adicionales.txt')


def festivos(anios):
    """Fiestas nacionales calculadas más las autonómicas o locales que el usuario haya puesto en
    festivos_adicionales.txt, junto a config.json (se conserva al actualizar el programa)."""
    return festivos_nacionales(anios) | cargar_festivos(ruta_festivos_adicionales())


def cargar_festivos(path):
    fs = set()
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if re.match(r'\d{4}-\d{2}-\d{2}', line):
                    fs.add(datetime.strptime(line[:10], '%Y-%m-%d').date())
    return fs


def dias_habiles(d1, d2, festivos):
    """Días hábiles transcurridos después de d1 hasta d2 (incluido)."""
    if d1 is None or d2 is None:
        return None
    a, b = d1.date() if isinstance(d1, datetime) else d1, d2.date() if isinstance(d2, datetime) else d2
    if b <= a:
        return 0
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in festivos:
            n += 1
    return n


# ---------- configuración ----------
# La escribe el asistente («control-sii configurar») en %APPDATA%\ControlSII\config.json.
# Se puede usar otra con la variable de entorno SII_CONFIG.
_CFG = None


def ruta_config():
    return os.environ.get('SII_CONFIG') or os.path.join(
        os.environ.get('APPDATA') or os.path.expanduser('~'), 'ControlSII', 'config.json')


def config():
    """Lee config.json una sola vez."""
    global _CFG
    if _CFG is None:
        ruta = ruta_config()
        if not os.path.isfile(ruta):
            raise SystemExit('No encuentro la configuración (%s). Ejecuta «control-sii configurar».' % ruta)
        with open(ruta, encoding='utf-8-sig') as fh:
            _CFG = json.load(fh)
    return _CFG


def ruta_cfg(clave):
    """Ruta de config['rutas'][clave]; las relativas se toman desde la carpeta de config.json."""
    r = os.path.expandvars(os.path.expanduser(config()['rutas'][clave]))
    return r if os.path.isabs(r) else os.path.normpath(os.path.join(os.path.dirname(ruta_config()), r))


def periodo_desde():
    """(año, mes) del primer periodo que se descarga. El SII empezó en julio de 2017."""
    d = str(config().get('desde') or '%s-01' % config().get('anio_inicial', 2017))
    y, m = (int(x) for x in d.split('-')[:2])
    return max((y, m), (2017, 7))


def nif_anteriores():
    """NIF actual -> NIF con los que la AEAT tiene libros antiguos de esa sociedad (cambio de forma jurídica)."""
    return {k.upper(): {x.upper() for x in v} for k, v in _sin_notas(config().get('nif_anteriores', {})).items()}


def nif_contabilizadas_agrupadas():
    """NIF de proveedores cuyas facturas se contabilizan agrupadas: no se reclaman."""
    return {k.upper() for k in proveedores_agrupados()}


def proveedores_agrupados():
    """NIF -> nombre de los proveedores contabilizados agrupados."""
    return _sin_notas(config().get('proveedores_contabilizados_agrupados', {}))


def _sin_notas(d):
    return {k: v for k, v in d.items() if not str(k).startswith('_')}
