"""Lectura del libro de IVA exportado de cualquier programa contable (Excel o CSV).

Cada programa exporta con columnas distintas. Aquí se detecta la fila de cabecera, se propone qué columna es cada
dato (número de factura, fecha, NIF, base, cuota…) y se guarda ese «perfil» para reconocer el mismo formato
la próxima vez sin preguntar.
"""
import csv
import hashlib
import io
import json
import os
import re
import unicodedata
from collections import OrderedDict, defaultdict
from datetime import date, datetime, timedelta

from controlsii import config as C
from controlsii.nif import normalizar as nif_norm

EXTENSIONES = ('.xlsx', '.xlsm', '.csv', '.txt', '.xls')
TOL = 0.02

# campo -> (etiqueta para el usuario, obligatorio, sinónimos normalizados; los primeros tienen prioridad)
CAMPOS = OrderedDict([
    ('numero', ('Nº de factura', True, ['numero factura', 'num factura', 'n factura', 'no factura', 'nro factura',
                                         'numero de factura', 'factura', 'num fra', 'n fra', 'numero fra', 'n documento',
                                         'numero documento', 'documento', 'serie y numero', 'serie numero', 'referencia',
                                         'numero', 'num', 'n'])),
    ('serie', ('Serie (si va aparte)', False, ['serie', 'serie factura'])),
    ('fecha', ('Fecha de expedición', False, ['fecha expedicion', 'fecha factura', 'fecha emision', 'fecha fra',
                                             'f factura', 'f expedicion', 'fecha documento', 'fecha doc', 'fecha'])),
    ('fecha_contable', ('Fecha contable / registro', False, ['fecha contable', 'fecha registro', 'fecha contabilizacion',
                                                           'fecha asiento', 'f registro', 'f contable', 'fecha recepcion',
                                                           'fecha de registro', 'fecha operacion contable'])),
    ('nif', ('NIF de cliente / proveedor', True, ['nif', 'cif', 'nif cif', 'cif nif', 'nif proveedor', 'nif cliente',
                                                  'cif proveedor', 'cif cliente', 'nif contraparte', 'nif tercero',
                                                  'nif emisor', 'nif destinatario', 'dni', 'identificador', 'vat', 'nif iva'])),
    ('nombre', ('Nombre de cliente / proveedor', False, ['razon social', 'nombre', 'proveedor', 'cliente', 'tercero',
                                                         'contraparte', 'denominacion', 'nombre proveedor', 'nombre cliente',
                                                         'acreedor', 'deudor', 'entidad', 'nombre tercero'])),
    ('base', ('Base imponible', True, ['base imponible', 'base', 'importe base', 'bi', 'b i', 'base iva', 'neto'])),
    ('cuota', ('Cuota de IVA', True, ['cuota iva', 'cuota', 'importe iva', 'iva', 'cuota repercutida', 'cuota soportada',
                                      'cuota deducible', 'impuesto'])),
    ('tipo', ('Tipo de IVA (%)', False, ['tipo iva', '% iva', 'iva %', 'porcentaje iva', 'tipo impositivo', 'tipo', 'tasa', '%'])),
    ('total', ('Total factura', False, ['total factura', 'importe total', 'total', 'importe', 'total documento', 'liquido'])),
    ('libro', ('Emitida / recibida (si va en una columna)', False, ['libro', 'emitida recibida', 'tipo libro', 'clase',
                                                                    'tipo transaccion', 'tipo operacion', 'tipo movimiento',
                                                                    'tipo registro', 'tipo documento'])),
    ('sociedad', ('Sociedad (si el fichero trae varias)', False, ['subsidiaria', 'sociedad', 'empresa', 'nif sociedad',
                                                                  'nif empresa', 'nif titular', 'compania', 'titular',
                                                                  'nombre sociedad', 'nombre empresa'])),
])
FECHAS = ('fecha', 'fecha_contable')  # basta con una de las dos

MULTIPLES = ('base', 'cuota')  # pueden ir en varias columnas (una por tipo de IVA) que se suman
EXCLUIR_MULTIPLES = ('retencion', 'irpf', 'recargo', 'total', 'tipo', 'exent', 'no sujet', 'porcentaje', 'autoliquid',
                     'intracomunitari', 'deducible', 'rectificad')
EXCLUIR_TOKENS = {'ce', 'isp', 'ue', 'aiv'}  # cuotas autoliquidadas: no se suman a la cuota de la factura
FORMAS_JURIDICAS = {'s', 'l', 'u', 'a', 'sl', 'slu', 'sa', 'sau', 'slp', 'sll', 'scoop', 'coop', 'sc', 'cb', 'unipersonal',
                    'sociedad', 'limitada', 'anonima'}
PALABRAS_E = ('emitid', 'expedid', 'venta', 'repercutid', 'cliente', 'ingreso')
PALABRAS_R = ('recibid', 'compra', 'soportad', 'proveedor', 'gasto', 'acreedor')


# ------------------------------------------------------------------ utilidades
def norm_txt(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    s = s.replace('º', ' ').replace('°', ' ')
    s = re.sub(r'[^a-z0-9%]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def num_factura_norm(s):
    t = re.sub(r'[^A-Z0-9]', '', str(s or '').upper())
    return t.lstrip('0')


def importe(v):
    """Convierte importes de cualquier formato a float: 1.234,56 · 1,234.56 · -1234,5 · (1.234,56) · 1.234,56 €."""
    if v is None or v == '':
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(' ', '').replace(' ', '').replace(' ', '').replace('€', '').replace('EUR', '')
    if not s or s in ('-', '--'):
        return None
    neg = s.startswith('(') and s.endswith(')')
    s = s.strip('()')
    if s.endswith('-'):
        neg, s = True, s[:-1]
    if ',' in s and '.' in s:
        if s.rfind(',') > s.rfind('.'):
            s = s.replace('.', '').replace(',', '.')
        else:
            s = s.replace(',', '')
    elif ',' in s:
        s = s.replace(',', '.') if s.count(',') == 1 else s.replace(',', '')
    elif s.count('.') > 1 or re.fullmatch(r'-?\d{1,3}(\.\d{3})+', s):
        s = s.replace('.', '')
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


def fecha(v):
    if v is None or v == '':
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 20000 < v < 80000:  # número de serie de Excel
        return date(1899, 12, 30) + timedelta(days=int(v))
    s = str(v).strip()[:19]
    for f in ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%Y-%m-%d', '%Y/%m/%d', '%d/%m/%y', '%d-%m-%y', '%Y-%m-%d %H:%M:%S',
              '%d/%m/%Y %H:%M:%S', '%Y%m%d'):
        try:
            return datetime.strptime(s if '%H' in f else s[:10], f).date()
        except ValueError:
            continue
    return None


def libro_de_texto(t):
    t = norm_txt(t)
    if not t:
        return None
    if any(p in t for p in PALABRAS_E) or t in ('e', 'emi', 'v'):
        return 'E'
    if any(p in t for p in PALABRAS_R) or t in ('r', 'rec', 'c'):
        return 'R'
    return None


# ------------------------------------------------------------------ lectura de ficheros
MAX_MB = 200            # un libro de IVA de varios años ocupa unos pocos MB
MAX_FILAS = 1_000_000   # entre todas las hojas (el máximo de Excel es 1.048.576 por hoja)
MAX_COLUMNAS = 500


def _demasiado(que):
    return ValueError('%s: no parece un libro de IVA. Exporta solo las columnas y los años que necesitas.' % que)


def leer_tabla(ruta):
    """Devuelve una lista de hojas: [(nombre_hoja, filas)] con filas como listas de valores.
    Con tope de tamaño, filas y columnas: un fichero raro o dañado no debe agotar la memoria del ordenador."""
    if os.path.getsize(ruta) > MAX_MB * 1024 * 1024:
        raise _demasiado('El fichero ocupa más de %d MB' % MAX_MB)
    ext = os.path.splitext(ruta)[1].lower()
    if ext in ('.xlsx', '.xlsm'):
        import openpyxl
        wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        hojas, total = [], 0
        try:
            for ws in wb.worksheets:
                ws.reset_dimensions()  # sin fiarse del tamaño que declara la hoja: se leen solo las celdas que hay
                filas = []
                for r in ws.iter_rows(values_only=True):
                    total += 1
                    if total > MAX_FILAS:
                        raise _demasiado('Tiene más de %s filas' % format(MAX_FILAS, ',').replace(',', '.'))
                    filas.append(list(r[:MAX_COLUMNAS]))
                hojas.append((ws.title, filas))
        finally:
            wb.close()
        return hojas
    if ext == '.xls':
        try:
            import xlrd
        except ImportError:
            raise ValueError('Es un Excel antiguo (.xls). Ábrelo y guárdalo como .xlsx (o .csv) en la misma carpeta.')
        wb = xlrd.open_workbook(ruta)
        if sum(s.nrows for s in wb.sheets()) > MAX_FILAS:
            raise _demasiado('Tiene más de %s filas' % format(MAX_FILAS, ',').replace(',', '.'))
        return [(s.name, [s.row_values(i)[:MAX_COLUMNAS] for i in range(s.nrows)]) for s in wb.sheets()]
    datos = open(ruta, 'rb').read()
    for enc in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            txt = datos.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    muestra = txt[:20000]
    delim = max([';', ',', '\t', '|'], key=lambda d: muestra.count(d))
    filas = []
    for f in csv.reader(io.StringIO(txt), delimiter=delim):
        if len(filas) >= MAX_FILAS:
            raise _demasiado('Tiene más de %s filas' % format(MAX_FILAS, ',').replace(',', '.'))
        filas.append(f[:MAX_COLUMNAS])
    return [('CSV', filas)]


def _puntuar_cabecera(fila):
    n = 0
    for c in fila:
        t = norm_txt(c)
        if t and len(t) < 60 and any(t == s or t.startswith(s + ' ') or t.endswith(' ' + s) for _, _, sins in CAMPOS.values() for s in sins):
            n += 1
    return n


def buscar_cabecera(hojas):
    """(índice de hoja, índice de fila) de la cabecera más probable, mirando las 40 primeras filas de cada hoja."""
    mejor = (0, -1, -1)
    for ih, (_, filas) in enumerate(hojas):
        for i, f in enumerate(filas[:40]):
            p = _puntuar_cabecera(f)
            if p > mejor[0]:
                mejor = (p, ih, i)
    if mejor[0] < 3:
        return None
    return mejor[1], mejor[2]


def proponer_columnas(cabecera):
    """Para cada campo, el índice de la columna que mejor encaja (o None)."""
    cols = [norm_txt(c) for c in cabecera]
    asignadas, res = set(), {}
    # 1.ª pasada: coincidencias exactas, por orden de prioridad de sinónimos
    for campo, (_, _, sins) in CAMPOS.items():
        for s in sins:
            i = next((i for i, c in enumerate(cols) if c == s and i not in asignadas), None)
            if i is not None:
                res[campo] = i
                asignadas.add(i)
                break
    # 2.ª pasada: la cabecera contiene el sinónimo (p. ej. «Base imponible (EUR)»)
    for campo, (_, _, sins) in CAMPOS.items():
        if campo in res:
            continue
        for s in sins:
            if len(s) < 3:
                continue
            i = next((i for i, c in enumerate(cols) if i not in asignadas and re.search(r'(^| )' + re.escape(s) + r'( |$)', c)), None)
            if i is not None:
                res[campo] = i
                asignadas.add(i)
                break
    # base y cuota en varias columnas (Base 21 %, Base 10 %…): se suman todas
    for campo in MULTIPLES:
        if campo not in res:
            continue
        extra = [i for i, c in enumerate(cols) if i not in asignadas and re.search(r'(^| )' + campo + r'( |$)', c)
                 and not any(x in c for x in EXCLUIR_MULTIPLES) and not EXCLUIR_TOKENS & set(c.split())]
        res[campo] = [res[campo]] + extra
        asignadas.update(extra)
    return res


def firma(cabecera):
    t = '|'.join(norm_txt(c) for c in cabecera if norm_txt(c))
    return hashlib.sha1(t.encode()).hexdigest()[:16]


# ------------------------------------------------------------------ perfiles (formatos ya conocidos)
def _ruta_perfiles():
    return os.path.join(C.DIR_APP, 'perfiles_libros.json')


def cargar_perfiles():
    try:
        with open(_ruta_perfiles(), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def guardar_perfil(fir, perfil):
    p = cargar_perfiles()
    p[fir] = perfil
    os.makedirs(C.DIR_APP, exist_ok=True)
    with open(_ruta_perfiles(), 'w', encoding='utf-8') as f:
        json.dump(p, f, ensure_ascii=False, indent=2)


def _ruta_libros_fichero():
    return os.path.join(C.DIR_APP, 'libros_ficheros.json')


def libro_recordado(ruta):
    try:
        with open(_ruta_libros_fichero(), encoding='utf-8') as f:
            return json.load(f).get(os.path.normcase(os.path.abspath(ruta)))
    except (OSError, ValueError):
        return None


def recordar_libro(ruta, libro):
    try:
        with open(_ruta_libros_fichero(), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d[os.path.normcase(os.path.abspath(ruta))] = libro
    os.makedirs(C.DIR_APP, exist_ok=True)
    with open(_ruta_libros_fichero(), 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


# ------------------------------------------------------------------ análisis de un fichero
class Formato:
    """Resultado de analizar un fichero: dónde está la cabecera y qué columna es cada campo."""

    def __init__(self, ruta):
        self.ruta = ruta
        self.hojas = leer_tabla(ruta)
        pos = buscar_cabecera(self.hojas)
        if pos is None:
            raise ValueError('No encuentro la fila de títulos (Nº factura, Fecha, NIF, Base, Cuota…).')
        self.ih, self.ifila = pos
        self.cabecera = ['' if c is None else str(c).strip() for c in self.hojas[self.ih][1][self.ifila]]
        self.firma = firma(self.cabecera)
        perfil = cargar_perfiles().get(self.firma)
        self.conocido = perfil is not None
        self.mapa_libro = (perfil or {}).get('valores_libro', {})
        self.mapa_sociedad = (perfil or {}).get('valores_sociedad', {})  # valor normalizado -> NIF o '-'
        self.soc_por_valor = None
        self.signos = dict((perfil or {}).get('signos', {}))  # {'E': 1 | -1, 'R': 1 | -1}
        if perfil:
            idx = {norm_txt(c): i for i, c in enumerate(self.cabecera)}
            self.columnas = {}
            for k, v in perfil['columnas'].items():
                if isinstance(v, list):
                    ids = [idx[norm_txt(x)] for x in v if norm_txt(x) in idx]
                    if ids:
                        self.columnas[k] = ids
                elif norm_txt(v) in idx:
                    self.columnas[k] = idx[norm_txt(v)]
            self.libro_defecto = perfil.get('libro')
        else:
            self.columnas = proponer_columnas(self.cabecera)
            self.libro_defecto = None
            if 'libro' not in self.columnas:
                i = self._columna_libro()
                if i is not None:
                    if self.columnas.get('tipo') == i:
                        del self.columnas['tipo']
                    self.columnas['libro'] = i

    def _columna_libro(self):
        """Una columna cuyos valores dicen si la factura es emitida o recibida (Venta/Compra, E/R…)."""
        usadas = {x for v in self.columnas.values() for x in (v if isinstance(v, list) else [v])} - {self.columnas.get('tipo')}
        muestra = [f for f in self.filas[:500] if any(v not in (None, '') for v in f)]
        for i in range(len(self.cabecera)):
            if i in usadas:
                continue
            vals = [f[i] for f in muestra if i < len(f) and f[i] not in (None, '') and not isinstance(f[i], (int, float))]
            if len(vals) < max(2, len(muestra) * 0.9):
                continue
            libros = [libro_de_texto(v) for v in vals]
            if all(libros) and len(set(libros)) == 2:
                return i
        return None

    @property
    def filas(self):
        return self.hojas[self.ih][1][self.ifila + 1:]

    def faltan(self):
        f = [k for k, (_, oblig, _) in CAMPOS.items() if oblig and k not in self.columnas]
        if not any(k in self.columnas for k in FECHAS):
            f.append('fecha')
        return f

    def asignar_sociedades(self, sociedades):
        """Valores de la columna «Sociedad» -> NIF de una sociedad configurada, '-' (no es nuestra) o None (no se sabe).
        Devuelve {valor: (destino, nº de filas, automático)}."""
        i = self.columnas.get('sociedad')
        if i is None:
            return {}
        cuenta = defaultdict(int)
        for f in self.filas:
            v = str(f[i]).strip() if i < len(f) and f[i] not in (None, '') else ''
            if v and norm_txt(v) not in ('total', 'totales'):
                cuenta[v] += 1
        nifs = {s['nif'] for s in sociedades}
        out = {}
        for v, n in cuenta.items():
            guardado = self.mapa_sociedad.get(norm_txt(v))
            if guardado and (guardado == '-' or guardado in nifs):
                out[v] = (guardado, n, False)
            else:
                out[v] = (sociedad_probable(v, sociedades), n, True)
        self.soc_por_valor = {v: d for v, (d, _, _) in out.items()}
        return out

    def signo(self, lb, libro):
        """1 o -1: cómo vienen las facturas de ese libro en el fichero (mayoría de líneas, de todas las sociedades)."""
        if lb in self.signos:
            return self.signos[lb]
        i_total = self.columnas.get('total')
        pos = neg = 0
        for f in self.filas:
            if libro == 'columna':
                v = self.columnas['libro']
                if v >= len(f) or libro_de_valor(self, f[v]) != lb:
                    continue
            elif libro != lb:
                continue
            ids = i_total if i_total is not None else self.columnas.get('base')
            ids = ids if isinstance(ids, list) else [ids]
            t = sum(importe(f[x]) or 0 for x in ids if x is not None and x < len(f))
            if abs(t) > TOL:
                pos += t > 0
                neg += t < 0
        s = -1 if neg > pos * 1.5 else 1
        if pos + neg >= 20:
            self.signos[lb] = s  # con suficientes líneas, se recuerda para los demás ficheros del mismo formato
        return s

    def valores_libro(self):
        """Valores distintos de la columna «libro» con su libro: {valor: 'E' | 'R' | '-' | None (no se sabe)}."""
        i = self.columnas.get('libro')
        if i is None:
            return {}
        out = {}
        for f in self.filas:
            v = str(f[i]).strip() if i < len(f) and f[i] not in (None, '') else ''
            if v and v not in out and norm_txt(v) not in ('total', 'totales', 'suma'):
                out[v] = self.mapa_libro.get(norm_txt(v)) or libro_de_texto(v)
        return out

    def nombre_columnas(self, campo):
        i = self.columnas.get(campo)
        if i is None:
            return ''
        return ' + '.join('«%s»' % self.cabecera[x] for x in (i if isinstance(i, list) else [i]))

    def ejemplo(self, campo, n=3):
        i = self.columnas.get(campo)
        if i is None:
            return []
        ids = i if isinstance(i, list) else [i]
        vals = []
        for f in self.filas:
            v = [f[x] for x in ids if x < len(f) and f[x] not in (None, '')]
            if v:
                vals.append(v[0] if len(v) == 1 else ' + '.join(str(x) for x in v))
            if len(vals) >= n:
                break
        return vals

    def libro_detectado(self):
        """'E', 'R', 'columna' (va en una columna) o None si no se sabe."""
        if 'libro' in self.columnas:
            return 'columna'
        recordado = libro_recordado(self.ruta)
        if recordado:
            return recordado
        por_nombre = libro_de_texto(os.path.splitext(os.path.basename(self.ruta))[0]) or libro_de_texto(self.hojas[self.ih][0])
        if por_nombre:
            return por_nombre
        cab = ' '.join(norm_txt(c) for c in self.cabecera)
        e = sum(p in cab for p in ('cliente', 'repercutid', 'destinatario'))
        r = sum(p in cab for p in ('proveedor', 'soportad', 'deducible', 'emisor', 'acreedor'))
        if e != r:
            return 'E' if e > r else 'R'
        return self.libro_defecto

    def guardar(self, libro=None):
        perfil = {'columnas': {k: ([self.cabecera[x] for x in i] if isinstance(i, list) else self.cabecera[i])
                               for k, i in self.columnas.items()},
                  'ejemplo_fichero': os.path.basename(self.ruta), 'guardado': date.today().isoformat()}
        if libro in ('E', 'R'):
            perfil['libro'] = libro
        if self.mapa_libro:
            perfil['valores_libro'] = self.mapa_libro
        if self.mapa_sociedad:
            perfil['valores_sociedad'] = self.mapa_sociedad
        if self.signos:
            perfil['signos'] = self.signos
        guardar_perfil(self.firma, perfil)


def _nombre_clave(t):
    return ' '.join(w for w in norm_txt(t).split() if w not in FORMAS_JURIDICAS)


VACIAS = {'de', 'del', 'la', 'las', 'los', 'el', 'y', 'e'}
ABREVIATURAS = [(r'\bc e\b', 'compania energetica'), (r'\bcia\b', 'compania'), (r'\bcomp\b', 'compania'),
                (r'\bsdad\b', 'sociedad'), (r'\bhnos\b', 'hermanos')]


def _palabras(t):
    t = norm_txt(t)
    for a, b in ABREVIATURAS:
        t = re.sub(a, b, t)
    out = set()
    for w in t.split():
        if w in FORMAS_JURIDICAS or w in VACIAS:
            continue
        out.add(w[:-1] if len(w) > 4 and w.endswith('s') else w)
    return out


def parecido_nombre(a, b):
    """0..1: palabras en común entre dos nombres de sociedad (sin forma jurídica, abreviaturas ni plurales)."""
    pa, pb = _palabras(a), _palabras(b)
    if not pa or not pb:
        return 0.0
    return len(pa & pb) / len(pa | pb)


def sociedad_probable(valor, sociedades):
    """NIF de la sociedad a la que se refiere el valor (NIF o nombre), o None si no está claro."""
    if valor in (None, ''):
        return None
    for s in sociedades:
        if es_de_sociedad(valor, s):
            return s['nif']
    notas = sorted(((parecido_nombre(valor, s.get('nombre', '')), s['nif']) for s in sociedades), reverse=True)
    if notas and notas[0][0] >= 0.6 and (len(notas) == 1 or notas[0][0] - notas[1][0] >= 0.2):
        return notas[0][1]
    return None


def es_de_sociedad(valor, sociedad):
    """¿El valor de la columna «Sociedad» (NIF o nombre) es esta sociedad? sociedad: {'nif', 'nombre'}."""
    if valor in (None, ''):
        return False
    if nif_norm(valor) == sociedad['nif']:
        return True
    a, b = _nombre_clave(valor), _nombre_clave(sociedad.get('nombre', ''))
    if not a or not b:
        return False
    corto, largo = sorted((a, b), key=len)
    return a == b or (len(corto) >= 6 and largo.startswith(corto))


def libro_de_valor(fmt, v):
    """'E', 'R', '-' (no es una factura: se ignora) o None (no se sabe)."""
    return fmt.mapa_libro.get(norm_txt(v)) or libro_de_texto(v)


def extraer(fmt, libro, sociedad):
    """Facturas del fichero, ya agrupadas (una por nº de factura y NIF). libro: 'E', 'R' o 'columna'.
    sociedad: {'nif', 'nombre'}; si el fichero trae una columna de sociedad, solo se leen sus filas.
    Devuelve (facturas, avisos)."""
    col = fmt.columnas
    nif_titular = sociedad['nif']

    def g(f, k):
        i = col.get(k)
        if isinstance(i, list):
            i = i[0]
        return f[i] if i is not None and i < len(f) else None

    def suma(f, k):
        ids = col.get(k)
        if ids is None:
            return None
        vals = [importe(f[i]) for i in (ids if isinstance(ids, list) else [ids]) if i < len(f)]
        vals = [v for v in vals if v is not None]
        return sum(vals) if vals else None

    lineas, avisos, sin_num, otras, ignoradas = [], [], 0, 0, 0
    desconocidos = defaultdict(int)
    for n, f in enumerate(fmt.filas, start=fmt.ifila + 2):
        if not any(v not in (None, '') for v in f):
            continue
        numero = str(g(f, 'numero') or '').strip()
        if isinstance(g(f, 'numero'), float) and g(f, 'numero').is_integer():
            numero = str(int(g(f, 'numero')))
        serie = str(g(f, 'serie') or '').strip()
        base, cuota = suma(f, 'base'), suma(f, 'cuota')
        if any(isinstance(v, str) and norm_txt(v) in ('total', 'totales', 'total general', 'suma', 'subtotal') for v in f):
            continue  # fila de totales
        if not numero:
            if base is not None or cuota is not None:
                sin_num += 1
            continue
        if norm_txt(numero) in ('total', 'totales', 'suma', 'subtotal'):
            continue
        if 'sociedad' in col:
            v = g(f, 'sociedad')
            if fmt.soc_por_valor is not None:
                propia = fmt.soc_por_valor.get(str(v).strip() if v is not None else '') == nif_titular
            else:
                propia = es_de_sociedad(v, sociedad)
            if not propia:
                otras += 1
                continue
        lb = libro if libro in ('E', 'R') else libro_de_valor(fmt, g(f, 'libro'))
        if lb == '-':
            ignoradas += 1
            continue
        if lb is None:
            desconocidos[str(g(f, 'libro') or '(vacío)')] += 1
            continue
        fx, fc = fecha(g(f, 'fecha')), fecha(g(f, 'fecha_contable'))
        lineas.append({'fila': n, 'libro': lb, 'numero': (serie + numero) if serie and not numero.startswith(serie) else numero,
                       'fecha': fx or fc, 'f_contab': fc, 'fecha_real': fx is not None, 'nif': nif_norm(g(f, 'nif')),
                       'nombre': str(g(f, 'nombre') or '').strip(),
                       'base': base or 0.0, 'cuota': cuota or 0.0, 'total': importe(g(f, 'total'))})
    if sin_num:
        avisos.append('%d fila(s) con importes pero sin nº de factura (totales o subtotales): no se han tenido en cuenta.' % sin_num)
    for v, k in desconocidos.items():
        avisos.append('%d fila(s) con «%s» en la columna «%s»: no sé si son emitidas o recibidas y no se han leído.' % (
            k, v, fmt.cabecera[col['libro']]))
    if ignoradas:
        avisos.append('%d fila(s) que no son facturas (según tu indicación) no se han leído.' % ignoradas)
    sin_fecha = sum(1 for l in lineas if l['fecha'] is None)
    if sin_fecha:
        avisos.append('%d línea(s) sin fecha reconocible.' % sin_fecha)

    grupos = OrderedDict()
    for l in lineas:
        k = (l['libro'], num_factura_norm(l['numero']), l['nif'])
        grupos.setdefault(k, []).append(l)
    facturas = []
    for (lb, norm, nif), ls in grupos.items():
        base = round(sum(l['base'] for l in ls), 2)
        cuota = round(sum(l['cuota'] for l in ls), 2)
        totales = [l['total'] for l in ls if l['total'] is not None]
        if not totales:
            total = round(base + cuota, 2)
        else:
            # el total puede venir por línea (se suma) o repetido en cada línea de la factura (se toma una vez)
            cands = [round(sum(totales), 2), round(totales[0], 2)]
            total = min(cands, key=lambda t: abs(t - (base + cuota)))
        facturas.append({'nif_tit': nif_titular, 'libro': lb, 'numero': ls[0]['numero'], 'norm': norm, 'nif': nif,
                         'nombre': ls[0]['nombre'], 'fecha': ls[0]['fecha'], 'f_contab': ls[0]['f_contab'],
                         'fecha_real': ls[0]['fecha_real'],
                         'base': base, 'cuota': cuota, 'total': total, 'lineas': len(ls),
                         'origen': '%s (fila %d)' % (os.path.basename(fmt.ruta), ls[0]['fila'])})
    # signo: hay programas que dan las compras (o las ventas) en negativo. Se decide con el fichero entero
    # (todas las sociedades y meses), no con las pocas facturas de una sociedad, y se guarda en el formato.
    for lb in ('E', 'R'):
        if fmt.signo(lb, libro) < 0:
            for x in facturas:
                if x['libro'] == lb:
                    x['base'], x['cuota'], x['total'] = -x['base'], -x['cuota'], -x['total']
            if any(x['libro'] == lb for x in facturas):
                avisos.append('Las %s vienen en negativo: se ha cambiado el signo para compararlas con el SII.' % (
                    'emitidas' if lb == 'E' else 'recibidas'))
    if otras and not facturas:
        avisos.append('Ninguna fila es de %s (%d de otras sociedades).' % (sociedad.get('nombre') or nif_titular, otras))
    return facturas, avisos


def ficheros_sociedad(carpeta):
    if not os.path.isdir(carpeta):
        return []
    return sorted(os.path.join(carpeta, f) for f in os.listdir(carpeta)
                  if f.lower().endswith(EXTENSIONES) and not f.startswith(('~$', '.')))
