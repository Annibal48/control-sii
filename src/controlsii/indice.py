"""Índice local de las facturas descargadas (SQLite), para que «Datos descargados», «Estadísticas» y el cruce
intragrupo respondan al momento aunque haya cientos de miles o millones de facturas.

Los CSV del consolidado siguen siendo los datos de verdad: lo que se comparte (en modo equipo) y lo que se abre en
Excel. El índice es una copia para consultar deprisa, con solo las columnas que usan esas pantallas:

- vive en la carpeta local del usuario (%LOCALAPPDATA%), nunca en OneDrive ni en una carpeta compartida, donde un
  fichero SQLite puede estropearse; en modo equipo, cada ordenador hace el suyo a partir de los CSV compartidos;
- se rehace solo cuando cambia alguno de los CSV de facturas (fecha y tamaño) y se puede borrar cuando se quiera;
- sqlite3 viene con Python: no hay que instalar nada, no hay servidor y nada sale del ordenador.
"""
import os
import shutil
import sqlite3
import threading
from datetime import date

from controlsii import config as C
from controlsii import extraer as X
from controlsii.nif import normalizar as nif_norm

VERSION = 1  # súbela si cambian las columnas o cómo se calculan: el índice de cada usuario se rehace solo
FICHERO = 'facturas.sqlite'
LIBROS = ('emitidas', 'recibidas')  # en este orden: así salen cuando se piden los dos (como antes, al leer los CSV)
COLUMNAS = [('libro', 'TEXT'), ('nif_soc', 'TEXT'), ('sociedad', 'TEXT'), ('periodo', 'TEXT'), ('periodo_txt', 'TEXT'),
            ('expedicion', 'TEXT'), ('presentacion', 'TEXT'), ('registro', 'TEXT'), ('num', 'TEXT'),
            ('num_norm', 'TEXT'), ('tipo', 'TEXT'), ('nif', 'TEXT'), ('nif_norm', 'TEXT'), ('nombre', 'TEXT'),
            ('base', 'REAL'), ('cuota', 'REAL'), ('total', 'REAL'), ('recargo', 'REAL'), ('isp', 'REAL'),
            ('deducible', 'REAL'), ('marca_isp', 'INTEGER'), ('estado', 'TEXT'), ('anulada', 'INTEGER'),
            ('cuadre', 'TEXT'), ('clave', 'TEXT')]
# el de periodo lleva lo que suma «Datos descargados» y su orden: el recuento y las primeras filas salen solo del índice
INDICES = {'f_periodo': 'libro, periodo, nif_soc, anulada, base, cuota, total, expedicion, num',
           'f_expedicion': 'libro, expedicion', 'f_presentacion': 'libro, presentacion'}
FECHAS = {'periodo': 'periodo', 'expedicion': 'expedicion', 'presentacion': 'presentacion'}
_CERROJO = threading.Lock()  # una sola puesta al día a la vez en este proceso; entre procesos se encarga SQLite


class SinIndice(ValueError):
    """No se ha podido preparar el índice: el mensaje se puede enseñar tal cual (es un ValueError para que lo enseñen
    las pantallas y los comandos que ya enseñan esos errores)."""


def ruta():
    return os.path.join(C.DIR_INDICE, FICHERO)


def _conectar(espera=600):
    """Conexión al índice (una por consulta: la ventana atiende cada llamada en su propio hilo). Lo crea, o lo vacía si
    es de otra versión del programa. espera: segundos que aguarda si otro proceso lo está rehaciendo."""
    os.makedirs(C.DIR_INDICE, exist_ok=True)
    db = sqlite3.connect(ruta(), timeout=espera, isolation_level=None)  # las transacciones, a mano
    try:
        db.execute('PRAGMA journal_mode=WAL')  # quien consulta sigue viendo lo anterior mientras otro lo rehace
        db.execute('PRAGMA synchronous=NORMAL')
        if db.execute('PRAGMA user_version').fetchone()[0] != VERSION:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DROP TABLE IF EXISTS facturas')
            db.execute('DROP TABLE IF EXISTS fuentes')
            db.execute('CREATE TABLE facturas (%s)' % ', '.join('%s %s' % c for c in COLUMNAS))
            db.execute('CREATE TABLE fuentes (libro TEXT PRIMARY KEY, ruta TEXT, firma TEXT, filas INTEGER)')
            db.execute('PRAGMA user_version = %d' % VERSION)
            db.execute('COMMIT')
    except BaseException:
        db.close()
        raise
    return db


def borrar():
    """Borra el índice (se rehará la próxima vez que haga falta). False si no se puede (otro proceso lo tiene abierto)."""
    ok = True
    for sufijo in ('', '-wal', '-shm'):
        try:
            os.remove(ruta() + sufijo)
        except FileNotFoundError:
            pass
        except OSError:
            ok = False
    return ok


# ------------------------------------------------------------------ puesta al día
def _fuentes(dir_cons):
    return {lib: os.path.join(dir_cons, X.FICHEROS[lib][0]) for lib in LIBROS}


def _firma(ruta_csv):
    return repr(X.firma(ruta_csv))


def _vistas(db):
    return {lib: (r, f) for lib, r, f in db.execute('SELECT libro, ruta, firma FROM fuentes')}


def al_dia(dir_cons):
    """Deja el índice al día con los CSV de facturas de dir_cons: si alguno ha cambiado desde la última vez (o es otra
    carpeta), lo rehace entero. Devuelve True si lo ha rehecho. SinIndice si no se puede."""
    with _CERROJO:
        try:
            return _al_dia(dir_cons)
        except sqlite3.OperationalError as e:  # ocupado (otro proceso lo rehace muy despacio), disco lleno...
            raise SinIndice('No se ha podido preparar el índice de las facturas: %s' % e) from e
        except sqlite3.DatabaseError:  # el fichero está estropeado: se borra y se hace de nuevo
            if not borrar():
                raise SinIndice('El índice de las facturas está estropeado y no se puede borrar (¿otra ventana de '
                                'Control SII abierta?). Ciérrala y vuelve a intentarlo.')
            try:
                return _al_dia(dir_cons)
            except sqlite3.Error as e:
                raise SinIndice('No se ha podido preparar el índice de las facturas: %s' % e) from e
        except OSError as e:
            raise SinIndice('No se ha podido preparar el índice de las facturas: %s' % e) from e


def _al_dia(dir_cons):
    fuentes = _fuentes(dir_cons)
    db = _conectar()
    try:
        if _vistas(db) == {lib: (r, _firma(r)) for lib, r in fuentes.items()}:
            return False
        db.execute('BEGIN IMMEDIATE')  # si otro proceso lo está rehaciendo, espera a que termine
        try:
            if _vistas(db) == {lib: (r, _firma(r)) for lib, r in fuentes.items()}:  # lo acaba de rehacer otro
                db.execute('ROLLBACK')
                return False
            _rehacer(db, fuentes)
            db.execute('COMMIT')
        except BaseException:
            db.execute('ROLLBACK')
            raise
        try:
            db.execute('PRAGMA wal_checkpoint(TRUNCATE)')  # que el diario no se quede del tamaño del índice
        except sqlite3.Error:
            pass
        return True
    finally:
        db.close()


def _rehacer(db, fuentes):
    """Vacía el índice y lo llena con los dos CSV (dentro de la transacción de _al_dia: quien consulta mientras tanto
    ve lo anterior). Sin índices al cargar y creándolos al final, que es mucho más rápido."""
    for nombre in INDICES:
        db.execute('DROP INDEX IF EXISTS %s' % nombre)
    db.execute('DELETE FROM facturas')
    db.execute('DELETE FROM fuentes')
    insertar = 'INSERT INTO facturas VALUES (%s)' % ', '.join('?' * len(COLUMNAS))
    copia = os.path.join(C.DIR_INDICE, '~copia.csv')
    try:
        for lib in LIBROS:
            firma = _copiar(fuentes[lib], copia)
            n = [0]
            if firma != repr(None):
                db.executemany(insertar, _filas(lib, copia, n))
            db.execute('INSERT INTO fuentes VALUES (?, ?, ?, ?)', (lib, fuentes[lib], firma, n[0]))
    finally:
        try:
            os.remove(copia)
        except OSError:
            pass
    for nombre, cols in INDICES.items():
        db.execute('CREATE INDEX %s ON facturas (%s)' % (nombre, cols))
    db.execute('ANALYZE')


def _copiar(ruta_csv, copia):
    """Copia el CSV a la carpeta del índice y devuelve su firma: se lee de la copia, para tener el original abierto lo
    menos posible (una descarga que lo esté sustituyendo no choca con el índice). Si cambia mientras se copia, otra vez."""
    for _ in range(3):
        antes = _firma(ruta_csv)
        if antes == repr(None):
            return antes
        shutil.copyfile(ruta_csv, copia)
        if _firma(ruta_csv) == antes:
            return antes
    raise SinIndice('Los datos descargados están cambiando ahora mismo (¿hay una descarga en marcha?). Vuelve a '
                    'intentarlo dentro de un momento.')


def _num(v):
    try:
        return float(v) if v else 0.0
    except ValueError:
        return 0.0


def _dia(v):
    """'AAAA-MM-DD' de una fecha del CSV (que puede llevar hora), o None si no es una fecha."""
    v = v[:10]
    try:
        date.fromisoformat(v)
    except ValueError:
        return None
    return v


def _filas(lib, ruta_csv, n):
    """Las filas del índice de un CSV de facturas, en el orden del fichero (las incompletas, fuera, como al leer el
    CSV en las pantallas). n[0]: cuántas."""
    cab, ix, filas = X.abrir_csv(ruta_csv)
    if not cab:
        return
    largo, emitidas = len(cab), lib == 'emitidas'

    def col(nombre):  # lo de esa columna, sin espacios ('' si el CSV no la tiene)
        k = ix.get(nombre)
        return (lambda f: f[k].strip()) if k is not None else (lambda f: '')
    nif_t, soc, ejer, peri, fexp, fpre, freg, numf, norm, tipo, contra, nomb, base, cuota_c, isp_c, recargo, ded_c, \
        total, marca, est, cuadre = map(col, (
            'NIF_Titular', 'Sociedad', 'Ejercicio', 'Periodo', 'Fecha_Expedicion', 'Fecha_Presentacion',
            'Fecha_Registro_Contable', 'Num_Factura', 'Num_Factura_Norm', 'Tipo_Factura', 'Contraparte_ID',
            'Contraparte_Nombre', 'Base_Total', 'Cuota_Repercutida' if emitidas else 'Cuota_Soportada', 'Cuota_ISP',
            'Cuota_Recargo', 'Cuota_Deducible', 'Total_Factura', 'ISP', 'Estado', 'Estado_Cuadre'))
    for f in filas:
        if len(f) < largo:
            continue
        ej, per = ejer(f), peri(f)
        mes = X._mes(per)
        num, nif, nombre, estado = numf(f), contra(f), nomb(f), est(f)
        cuota = _num(cuota_c(f))
        isp = deducible = None
        if not emitidas:
            isp, d = _num(isp_c(f)), ded_c(f)
            deducible = _num(d) if d != '' else cuota + isp
        n[0] += 1
        yield (lib, nif_t(f), soc(f), date(int(ej), mes, 1).isoformat() if mes and ej.isdigit() else None,
               '%s/%s' % (ej, per), _dia(fexp(f)), _dia(fpre(f)), None if emitidas else _dia(freg(f)), num, norm(f),
               tipo(f), nif, nif_norm(nif), nombre, _num(base(f)), cuota, _num(total(f)), _num(recargo(f)), isp,
               deducible, int(not emitidas and marca(f) == 'S'), estado, int(estado.lower().startswith('anulad')),
               cuadre(f), X._plano(num + ' ' + nif + ' ' + nombre))


# ------------------------------------------------------------------ consultas
def _consulta(dir_cons):
    """El índice al día y una conexión para consultarlo."""
    al_dia(dir_cons)
    try:
        return _conectar()
    except sqlite3.Error as e:
        raise SinIndice('No se ha podido abrir el índice de las facturas: %s' % e) from e


def _fecha(v):
    return date.fromisoformat(v) if v else None


MUCHAS = 0.1  # si lo pedido pasa de esta parte de los libros, se recorre la tabla entera en vez de ir fila a fila


def _tabla(db, where_rango, args, libros):
    """De dónde leer: 'facturas' o 'facturas NOT INDEXED'. Si el rango pedido abarca buena parte de los libros,
    recorrer la tabla entera, que se lee seguida, es mucho más rápido que ir a buscar fila a fila lo que señala un
    índice (y SQLite no lo sabe). El recuento del rango sale del índice, sin tocar la tabla."""
    en_rango = db.execute('SELECT COUNT(*) FROM facturas WHERE ' + where_rango, args).fetchone()[0]
    total = db.execute('SELECT TOTAL(filas) FROM fuentes WHERE libro IN (%s)' % ', '.join('?' * len(libros)),
                       list(libros)).fetchone()[0]
    return 'facturas NOT INDEXED' if en_rango > total * MUCHAS else 'facturas'


def facturas(dir_cons, libros, nif, por, desde, hasta, busca='', limite=500):
    """Lo que enseña «Datos descargados»: cuántas facturas cumplen el filtro, cuántas de ellas están anuladas, la suma
    de las que no y las primeras «limite» (por fecha de expedición y nº)."""
    where = ['libro IN (%s)' % ', '.join('?' * len(libros)), '%s BETWEEN ? AND ?' % FECHAS[por]]
    args = list(libros) + [desde.isoformat(), hasta.isoformat()]
    rango, args_rango = ' AND '.join(where), list(args)
    if nif:
        where.append('nif_soc = ?')
        args.append(nif)
    q = X._plano(busca)  # solo letras y cifras: no hay nada que escapar en LIKE
    if q:
        where.append('clave LIKE ?')
        args.append('%' + q + '%')
    w = ' AND '.join(where)
    orden = 'ORDER BY expedicion, num, libro, rowid'
    db = _consulta(dir_cons)
    try:
        # por periodo y sin buscador, el índice f_periodo lo tiene todo; si no, puede convenir recorrer la tabla
        tabla = _tabla(db, rango, args_rango, libros) if q or por != 'periodo' else 'facturas'
        n, anuladas, base, cuota, total = db.execute(
            'SELECT COUNT(*), TOTAL(anulada), TOTAL(CASE WHEN anulada = 0 THEN base END), TOTAL(CASE WHEN anulada = 0 '
            'THEN cuota END), TOTAL(CASE WHEN anulada = 0 THEN total END) FROM %s WHERE %s' % (tabla, w), args).fetchone()
        # primero cuáles y después su detalle, solo de esas
        filas = db.execute(
            'SELECT libro, sociedad, expedicion, periodo_txt, num, nombre, nif, base, cuota, total, estado FROM facturas '
            'WHERE rowid IN (SELECT rowid FROM %s WHERE %s %s LIMIT ?) %s' % (tabla, w, orden, orden),
            args + [limite]).fetchall()
    finally:
        db.close()
    claves = ('libro', 'sociedad', 'expedicion', 'periodo_txt', 'num', 'nombre', 'nif', 'base', 'cuota', 'total', 'estado')
    filas = [dict(zip(claves, f)) for f in filas]
    for f in filas:
        f['expedicion'] = _fecha(f['expedicion'])
    return {'total': n, 'anuladas': int(anuladas), 'filas': filas,
            'suma': {'base': round(base, 2), 'cuota': round(cuota, 2), 'total': round(total, 2)}}


# lo que lee filas_estadisticas de cada libro, en el orden de estadisticas.CAMPOS (en las emitidas, el registro
# contable, la ISP y lo deducible no cuentan y van vacíos)
_ESTADISTICAS = {
    'emitidas': 'nif_soc, sociedad, periodo, expedicion, presentacion, NULL, num, nif_norm, nombre, base, cuota, total, '
                'recargo, 0.0, 0.0, estado, anulada, cuadre',
    'recibidas': 'nif_soc, sociedad, periodo, expedicion, presentacion, registro, num, nif_norm, nombre, base, cuota, '
                 'total, recargo, isp, deducible, estado, anulada, cuadre'}


class _Lectura:
    """Lo que devuelve filas_estadisticas: «with … as (emitidas, recibidas)». Al salir, cierra la conexión."""

    def __init__(self, db, where, args):
        self.db, self.where, self.args = db, where, args

    def _libro(self, lib):
        tabla = _tabla(self.db, self.where, [lib] + self.args, [lib])
        yield from self.db.execute('SELECT %s FROM %s WHERE %s ORDER BY rowid'  # el orden del CSV, como al leerlo
                                   % (_ESTADISTICAS[lib], tabla, self.where), [lib] + self.args)

    def __enter__(self):
        return self._libro('emitidas'), self._libro('recibidas')

    def __exit__(self, *error):
        self.db.close()


def filas_estadisticas(dir_cons, desde, hasta, nif=None):
    """Las facturas de cada libro cuyo periodo del SII va de desde a hasta (de una sociedad o de todas), para
    estadisticas.calcular_filas: «with filas_estadisticas(…) as (emitidas, recibidas)», dos iterables de tuplas con los
    campos de estadisticas.CAMPOS (los de estadisticas.facturas, con las fechas en texto aaaa-mm-dd). Se van leyendo del
    índice según se recorren, primero las emitidas: ni todas en memoria ni un diccionario por factura, que con un millón
    de facturas eran más de 1 GB y la mitad del tiempo. El índice se pone al día (o falla con SinIndice) al llamarla."""
    where, args = 'libro = ? AND periodo BETWEEN ? AND ?', [desde.isoformat(), hasta.isoformat()]
    if nif:
        where += ' AND nif_soc = ?'
        args.append(nif)
    return _Lectura(_consulta(dir_cons), where, args)


def entre_sociedades(dir_cons, grupo, anteriores=None):
    """Las facturas emitidas y recibidas entre sociedades del grupo, con lo que necesita el cruce intragrupo, y cuántas
    de ellas están anuladas (que no se cruzan). Devuelve {'E': (facturas, anuladas), 'R': (...)}.
    anteriores: {NIF anterior: NIF actual} de las sociedades del grupo que cambiaron de NIF (config.nif_anteriores). Lo
    que lleva el NIF anterior, como titular o como contraparte, cuenta como de la sociedad con su NIF de hoy."""
    actuales = {g.upper() for g in grupo}
    anteriores = {k.upper(): v.upper() for k, v in (anteriores or {}).items() if v.upper() in actuales}
    hoy = lambda n: anteriores.get(n, n)  # noqa: E731
    grupo = sorted(actuales | set(anteriores))
    marcas = ', '.join('?' * len(grupo))
    db = _consulta(dir_cons)
    out = {}
    try:
        for lib, letra in (('emitidas', 'E'), ('recibidas', 'R')):
            facturas, anuladas = [], 0
            for tit, otra, num, norm, fexp, per, base, cuota, total, isp, tipo, anulada in db.execute(
                    'SELECT UPPER(nif_soc), UPPER(nif), num, num_norm, expedicion, periodo_txt, base, cuota, total, '
                    'marca_isp, tipo, anulada FROM facturas NOT INDEXED WHERE libro = ? AND UPPER(nif_soc) IN (%s) AND '
                    'UPPER(nif) IN (%s) AND UPPER(nif_soc) <> UPPER(nif) ORDER BY rowid' % (marcas, marcas),
                    [lib] + grupo + grupo):  # mira todas las facturas: de un tirón, sin pasar por ningún índice
                tit, otra = hoy(tit), hoy(otra)
                if tit == otra:  # entre el NIF anterior y el de hoy de una misma sociedad: no es intragrupo
                    continue
                if anulada:
                    anuladas += 1
                    continue
                facturas.append({'titular': tit, 'otra': otra, 'num': num, 'norm': norm, 'fecha': _fecha(fexp),
                                 'periodo': per, 'base': base, 'cuota': cuota, 'total': total, 'isp': bool(isp),
                                 'tipo': tipo})
            out[letra] = (facturas, anuladas)
    finally:
        db.close()
    return out


# ------------------------------------------------------------------ en segundo plano
_en_marcha = threading.Lock()  # la puesta al día en segundo plano, si hay una


def preparar_en_segundo_plano(cfg):
    """Pone el índice al día en otro hilo (al abrir la ventana o al terminar una descarga), para que la primera
    consulta no tenga que esperar. Si ya hay una en marcha, no lanza otra. Los errores se callan: la consulta lo
    volverá a intentar y, si falla, lo dirá. Devuelve el hilo, o None si no ha hecho falta lanzarlo."""
    if not _en_marcha.acquire(blocking=False):
        return None

    def tarea():
        try:
            al_dia(X.carpeta_consolidado(cfg))
        except Exception:  # noqa: BLE001
            pass
        finally:
            _en_marcha.release()
    hilo = threading.Thread(target=tarea, name='indice-facturas', daemon=True)
    hilo.start()
    return hilo
