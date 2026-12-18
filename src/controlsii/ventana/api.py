"""Lo que la ventana pide a Python (pywebview la expone como window.pywebview.api) y lo que Python le avisa.

La pantalla es HTML; la lógica es la de siempre. Los flujos con preguntas (configurar, comparar, Excel por periodos…)
corren en un hilo con un PuenteWeb: lo que pintan con ui se convierte en HTML y cada pregunta llega a la ventana como
un formulario; la respuesta vuelve por responder(). La descarga avisa de cada paso con cs.evento().
"""
import argparse
from collections import OrderedDict
import io
import json
import os
import queue
import re
import threading
import time
from datetime import date

from rich.console import Console
from rich.terminal_theme import TerminalTheme
from rich.text import Text

from controlsii import __version__
from controlsii import config as C
from controlsii import ui

ANCHO = 110  # columnas del texto de los flujos


class Cancelado(BaseException):
    """La persona ha cancelado el flujo o ha cerrado la ventana (BaseException: ningún «except Exception» lo traga)."""


# ------------------------------------------------------------------ texto de consola → HTML
# Colores ANSI básicos para fondo claro (los demás vienen en RGB y se oscurecen si no se leen sobre blanco)
TEMA = TerminalTheme(
    (255, 255, 255), (20, 26, 35),
    [(20, 26, 35), (180, 35, 24), (46, 125, 79), (138, 83, 0), (31, 78, 121), (110, 60, 140), (20, 110, 120),
     (74, 85, 101)],
    [(74, 85, 101), (180, 35, 24), (46, 125, 79), (138, 83, 0), (31, 78, 121), (110, 60, 140), (20, 110, 120),
     (20, 26, 35)])


def _luminancia(r, g, b):
    def c(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * c(r) + 0.7152 * c(g) + 0.0722 * c(b)


def legible(hexa):
    """El mismo color, oscurecido hasta leerse sobre blanco (contraste 4,5:1)."""
    r, g, b = (int(hexa[i:i + 2], 16) for i in (1, 3, 5))
    while (1.05 / (_luminancia(r, g, b) + 0.05)) < 4.5 and (r or g or b):
        r, g, b = int(r * 0.9), int(g * 0.9), int(b * 0.9)
    return '#%02x%02x%02x' % (r, g, b)


def a_html(texto_ansi, ancho=ANCHO):
    """Texto con colores ANSI (lo que pinta ui) como HTML con estilos en línea, legible sobre fondo claro."""
    c = Console(record=True, file=io.StringIO(), width=ancho, force_terminal=True, color_system='truecolor')
    c.print(Text.from_ansi(texto_ansi.rstrip('\n')), end='', soft_wrap=True)
    h = c.export_html(inline_styles=True, code_format='{code}', theme=TEMA)
    return re.sub(r'(?<![-\w])color: (#[0-9a-fA-F]{6})', lambda m: 'color: ' + legible(m.group(1)), h)


def pintado(fn, ancho=ANCHO):
    """Lo que fn() pinta con ui, como HTML."""
    with ui.capturar(ancho) as buf:
        fn()
    return a_html(buf.getvalue(), ancho)


# ------------------------------------------------------------------ puente de los flujos
class _Bufer(io.StringIO):
    def __init__(self, al_escribir):
        super().__init__()
        self._al_escribir = al_escribir

    def write(self, s):
        n = super().write(s)
        self._al_escribir()
        return n


class PuenteWeb:
    """Hace de consola de un flujo que corre en otro hilo (lo mismo que el Puente de la pantalla completa). Lo que se
    pinta entre una pregunta y la siguiente es una «página»; el último título la encabeza."""

    def __init__(self, api, clave, ancho=ANCHO):
        self.api, self.clave, self.ancho = api, clave, ancho
        self.respuestas = queue.Queue()
        self.cancelado = False
        self.esperando = False
        self._cab = self._cab_pagina = self._ultima = ''
        self._primer_titulo = True  # el primero lo enseña ya la ventana, en la cabecera de la pantalla
        self._aviso = 0.0
        self.consola = ui.consola_texto(ancho, _Bufer(self._al_escribir))

    def _cuerpo(self):
        return self.consola.file.getvalue()

    def pagina(self):
        """Lo pintado desde la última pregunta, sin las líneas en blanco del principio (la que separaba el primer título,
        que la ventana ya pone en su cabecera, del texto se quedaría sola)."""
        return re.sub(r'\A(?:[ \t]*\n)+', '', self._cab_pagina + self._cuerpo())

    def pagina_final(self):
        return self.pagina() if self._cuerpo().strip() else (self._ultima or self.pagina())

    def cabecera(self, pintar, titulo=None):
        primero, self._primer_titulo = self._primer_titulo, False
        if primero and titulo and not self._cuerpo().strip():
            return  # el título del flujo ya está encima, en la cabecera de la ventana: no se repite
        c = ui.consola_texto(self.ancho)
        pintar(c)
        self._cab = c.file.getvalue()
        if self._cuerpo().strip():
            pintar(self.consola)
        else:
            self._cab_pagina += self._cab

    def _avisar(self, datos):
        if self.cancelado or self.api._cerrada:
            raise Cancelado
        self.api._js('cs.flujo', dict(datos, clave=self.clave))

    def _al_escribir(self):
        ahora = time.monotonic()
        if ahora - self._aviso > 0.3 and not self.esperando:
            self._aviso = ahora
            self._avisar({'tipo': 'pagina', 'html': a_html(self.pagina(), self.ancho)})

    def _esperar(self):
        while True:  # nunca sin límite: si se cierra la ventana, el hilo termina enseguida
            try:
                return self.respuestas.get(timeout=0.25)
            except queue.Empty:
                if self.cancelado or self.api._cerrada:
                    raise Cancelado from None

    def _preguntar(self, spec):
        self._ultima = self.pagina()
        self.esperando = True
        self._avisar({'tipo': 'pregunta', 'html': a_html(self._ultima, self.ancho), 'spec': spec})
        r = self._esperar()
        self.esperando = False
        if self.cancelado:
            raise Cancelado
        f = self.consola.file
        f.seek(0)
        f.truncate()
        self._cab_pagina = self._cab
        return r

    # ---- lo que llama ui
    def preguntar(self, pregunta, defecto, largo=False):
        return str(self._preguntar({'tipo': 'texto', 'pregunta': pregunta, 'defecto': '' if defecto is None else str(defecto),
                                    'largo': bool(largo)}))

    def si_no(self, pregunta, defecto):
        return bool(self._preguntar({'tipo': 'si_no', 'pregunta': pregunta, 'defecto': bool(defecto)}))

    def elegir(self, pregunta, opciones, defecto, grupos):
        defecto = max(0, min(int(defecto), len(opciones) - 1))
        r = self._preguntar({'tipo': 'elegir', 'pregunta': pregunta, 'opciones': [str(o) for o in opciones],
                             'defecto': defecto, 'grupos': {str(k): v for k, v in (grupos or {}).items()}})
        return max(0, min(int(r), len(opciones) - 1))

    def elegir_varios(self, pregunta, columnas, filas, marcadas):
        r = self._preguntar({'tipo': 'varios', 'pregunta': pregunta, 'columnas': [str(c) for c in columnas],
                             'filas': [[str(x) for x in f] for f in filas],
                             'marcadas': list(range(len(filas))) if marcadas is None else list(marcadas)})
        return [int(i) for i in r if 0 <= int(i) < len(filas)]

    def pausa(self):
        self._preguntar({'tipo': 'pausa', 'pregunta': ''})

    def mostrar(self, nota):
        self._avisar({'tipo': 'pagina', 'html': a_html(self.pagina(), self.ancho), 'nota': nota})


def _flujos():
    from controlsii import cli
    return {
        'comparar': lambda: cli.cmd_cruzar(argparse.Namespace(programada=False)),
        'intragrupo': lambda: cli.cmd_intragrupo(argparse.Namespace(desde=None)),
        'extraer': lambda: cli.cmd_extraer(argparse.Namespace(desde=None)),
        'programar': lambda: cli.cmd_programar(None),
        'configurar': lambda: cli.cmd_configurar(argparse.Namespace(sin_descarga=True)),
        'problema': lambda: cli.cmd_problema(None),
    }


def _no_puede(cfg, en_curso=True):
    """Modo equipo: el motivo si este ordenador no puede descargar, comparar o programar (solo lo hace el que
    figura como el que descarga, y no mientras descarga otro); '' si puede."""
    from controlsii import equipo as E
    return E.puede_descargar(cfg, en_curso) if cfg else ''


# ------------------------------------------------------------------ datos del Inicio
def _estado_ultima(cfg):
    from controlsii import descarga as D
    from controlsii import equipo as E
    if E.es_consulta(cfg):
        return E.leer(cfg, E.RESULTADO)
    try:
        with open(D.ruta_resultado(cfg), encoding='utf-8-sig') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def tiras(cfg, ctl, res, hoy=None):
    """Una fila por sociedad con 12 casillas (enero a diciembre del año en curso): ok, ultimo, falta, curso, futuro
    o fuera (no está en el SII)."""
    hoy = hoy or date.today()
    fuera = {s.get('sociedad') for s in (res or {}).get('sociedades') or [] if s.get('estado') == 'NO ESTA EN EL SII'}
    out = []
    for s in cfg.get('sociedades') or []:
        f = ctl.get(s['nif']) or {}
        meses = [x for x in (f.get('Rec_Cerrado_Hasta'), f.get('Emi_Cerrado_Hasta')) if x]
        cerr = min(meses) if len(meses) == 2 else ''
        celdas = []
        for m in range(1, 13):
            p = '%d/%02d' % (hoy.year, m)
            if s['nombre'] in fuera:
                e = 'fuera'
            elif m > hoy.month:
                e = 'futuro'
            elif m == hoy.month:
                e = 'curso'
            elif cerr and p <= cerr:
                e = 'ultimo' if p == cerr else 'ok'
            else:
                e = 'falta'
            celdas.append({'estado': e, 'periodo': p})
        if s['nombre'] in fuera:
            texto, periodo = 'No está en el SII', ''
        elif not cerr:
            texto, periodo = 'Sin meses cerrados', ''
        elif cerr >= '%d/%02d' % ((hoy.year, hoy.month - 1) if hoy.month > 1 else (hoy.year - 1, 12)):
            texto, periodo = 'Al día hasta', cerr
        else:
            texto, periodo = 'Cerrado hasta', cerr
        out.append({'nombre': s['nombre'], 'nif': s['nif'], 'celdas': celdas, 'texto': texto, 'periodo': periodo})
    return out


def _plano(markup):
    try:
        return Text.from_markup(str(markup)).plain
    except Exception:  # noqa: BLE001
        return str(markup)

# ------------------------------------------------------------------ facturas descargadas (para la pantalla «Datos»)
_CACHE = {}  # ruta del CSV -> (fecha de modificación, facturas): solo las columnas que usa la pantalla
_ESTADOS_SII = {'correcta': ('Correcta', 'p-ok'), 'aceptadaconerrores': ('Con errores', 'p-aviso'),
                'aceptada con errores': ('Con errores', 'p-aviso'), 'anulada': ('Anulada', 'p-gris')}


def _num(v):
    try:
        return float(v) if v not in ('', None) else 0.0
    except ValueError:
        return 0.0


def facturas_libro(dir_cons, libro):
    """Facturas de un libro del consolidado, ya preparadas para filtrar (se leen una vez mientras no cambie el CSV)."""
    from controlsii import extraer as X
    ruta = os.path.join(dir_cons, X.FICHEROS[libro][0])
    try:
        marca = os.path.getmtime(ruta)
    except OSError:
        return []
    c = _CACHE.get(ruta)
    if c and c[0] == marca:
        return c[1]
    cab, ix, filas = X._leer(ruta)
    cuota = 'Cuota_Repercutida' if libro == 'emitidas' else 'Cuota_Soportada'
    out = []
    for f in filas:
        if len(f) < len(cab):
            continue
        g = lambda k: f[ix[k]].strip() if k in ix else ''  # noqa: E731
        mes, ej = X._mes(g('Periodo')), g('Ejercicio')
        out.append({'libro': libro, 'nif_soc': g('NIF_Titular'), 'sociedad': g('Sociedad'),
                    'periodo': date(int(ej), mes, 1) if mes and ej.isdigit() else None,
                    'periodo_txt': '%s/%s' % (ej, g('Periodo')), 'expedicion': X._fecha_iso(g('Fecha_Expedicion')),
                    'presentacion': X._fecha_iso(g('Fecha_Presentacion')), 'num': g('Num_Factura'),
                    'nif': g('Contraparte_ID'), 'nombre': g('Contraparte_Nombre'), 'base': _num(g('Base_Total')),
                    'cuota': _num(g(cuota)), 'total': _num(g('Total_Factura')), 'estado': g('Estado'),
                    'clave': X._plano(g('Num_Factura') + ' ' + g('Contraparte_ID') + ' ' + g('Contraparte_Nombre'))})
    _CACHE[ruta] = (marca, out)
    return out


def _fecha_txt(d):
    return d.strftime('%d/%m/%Y') if d else ''


def _filtro(filtro):
    """El filtro de la pantalla, comprobado: (libros, nif, por, desde, hasta, busca). ValueError si no vale."""
    from controlsii import extraer as X
    libro = filtro.get('libro') or 'emitidas'
    if libro not in ('emitidas', 'recibidas', 'ambos'):
        raise ValueError('Libro no válido')
    por = filtro.get('por') or 'periodo'
    if por not in X.POR:
        raise ValueError('Fecha no válida')
    try:
        d, h = X.limite(filtro.get('desde')), X.limite(filtro.get('hasta'), True)
    except ValueError:
        raise ValueError('No entiendo las fechas: escribe un mes (2026/03), un día (15/03/2026) o un año (2026).')
    if h < d:
        raise ValueError('«Hasta» es anterior a «Desde».')
    return (['emitidas', 'recibidas'] if libro == 'ambos' else [libro]), (filtro.get('nif') or '').strip(), por, d, h, \
        (filtro.get('busca') or '').strip()


def estado_cert(c):
    """Cómo enseñar un certificado (o su falta): estado, texto, clase del punto y fecha."""
    if c is None:
        return {'estado': 'sin', 'texto': 'Sin certificado', 'clase': 'p-mal', 'hasta': ''}
    if c['dias'] < 0:
        return {'estado': 'caducado', 'texto': 'Caducado', 'clase': 'p-mal', 'hasta': c['hasta'].strftime('%d/%m/%Y')}
    if not c.get('valido', True):  # su emisor no es de confianza o no sirve para identificarse: la AEAT puede rechazarlo
        return {'estado': 'dudoso', 'texto': 'Windows no lo da por bueno', 'clase': 'p-aviso',
                'hasta': c['hasta'].strftime('%d/%m/%Y')}
    if c['dias'] <= 30:
        return {'estado': 'caduca', 'texto': 'Caduca en %d días' % c['dias'], 'clase': 'p-aviso',
                'hasta': c['hasta'].strftime('%d/%m/%Y')}
    return {'estado': 'ok', 'texto': 'Vale hasta %s' % c['hasta'].strftime('%m/%Y'), 'clase': 'p-ok',
            'hasta': c['hasta'].strftime('%d/%m/%Y')}


def _dentro(ruta, carpetas):
    r = os.path.normcase(os.path.realpath(ruta))
    return any(c and r.startswith(os.path.normcase(os.path.realpath(c)) + os.sep) for c in carpetas)


# ------------------------------------------------------------------ la descarga, contada para la ventana
TITULO = 'Control SII'  # el de la ventana (__init__.py); durante la descarga dice por dónde va
LIBROS = {'E': 'Emitidas', 'R': 'Recibidas'}
PESO_GUARDAR = 6  # guardar una sociedad (sus ficheros y su Excel) cuenta como seis consultas a la AEAT


def _mayuscula(texto):
    return texto[:1].upper() + texto[1:]


class Avance:
    """Lo que la ventana enseña de una descarga en marcha, a partir de los eventos del motor (descargar.ps1 -Eventos).
    A cada evento le añade lo que hace ahora la sociedad en curso ('ahora'), la parte hecha del total ('avance': de 0
    a 1 y nunca hacia atrás; None mientras no se puede medir) y el título de la ventana ('titulo').

    Dentro de cada sociedad cuenta consultas a la AEAT: la del censo, una por cada mes de facturas de proveedores y
    otra por cada periodo de los libros; guardar cuenta como PESO_GUARDAR. Los meses de proveedores llegan con el
    primer paso; hasta entonces valen los de la configuración, como en el motor."""

    def __init__(self, meses_proveedores=12):
        self.meses_proveedores = meses_proveedores
        self.n = self.i = self.hechas = 0
        self.prov = self.libros = self.hecho = 0  # de la sociedad en curso
        self.con_prov = False  # ha llegado algún paso de proveedores de la sociedad en curso
        self.en_sociedad = False
        self.medible = False  # antes de la primera sociedad (y con el Excel consolidado) no hay nada que medir
        self.avance = 0.0
        self.titulo = 'Preparando la descarga · ' + TITULO

    def _parte(self):
        """Lo hecho de la sociedad en curso, de 0 a 1."""
        if not self.en_sociedad:
            return 0.0
        return min(self.hecho / (1 + self.prov + self.libros + PESO_GUARDAR), 1.0)

    def evento(self, e):
        """Una copia del evento con 'avance', 'titulo' y, si cambia lo que se está haciendo, 'ahora' o 'texto'."""
        e = dict(e)
        try:
            ahora = self._contar(e)
        except (TypeError, ValueError):  # un evento que no sabe contar llega tal cual: la descarga sigue
            ahora = None
        if self.n:
            self.avance = max(self.avance, min((self.hechas + self._parte()) / self.n, 1.0))
        e['avance'] = round(self.avance, 4) if self.medible else None
        e['titulo'] = self.titulo
        if ahora:
            e['ahora'] = ahora
        return e

    def _contar(self, e):
        """Apunta el evento y devuelve lo que hace ahora la sociedad en curso (o None si no cambia)."""
        from controlsii import descarga as D
        t, fase = e.get('tipo'), e.get('fase')
        ahora = None
        if t == 'inicio':
            self.n = int(e.get('sociedades') or 0)
        elif t == 'espera':
            e['texto'] = D.texto_espera(e, marcado=False)
            self.titulo = 'Esperando los certificados · ' + TITULO
        elif t == 'sociedad':
            self.i, self.n = int(e.get('i') or self.i + 1), int(e.get('n') or self.n)
            self.prov, self.libros, self.hecho = self.meses_proveedores, int(e.get('periodos') or 0), 0
            self.con_prov, self.en_sociedad, self.medible = False, True, True
            ahora = 'Empezando'
            self.titulo = 'Descargando %d de %d · %s' % (self.i, self.n, TITULO)
        elif t == 'fase':
            if fase == 'censo':
                self.hecho = 0
            elif fase == 'guardando':
                self.hecho = 1 + self.prov + self.libros
            ahora = _mayuscula(D.FASES.get(fase, str(fase or '')))
        elif t == 'paso':
            hecho, total = int(e.get('hecho') or 0), int(e.get('total') or 0)
            if fase == 'proveedores':
                self.prov, self.con_prov, self.hecho = total, True, 1 + hecho
                que = 'Facturas de proveedores'
            else:
                if not self.con_prov:
                    self.prov = 0  # se salta los proveedores (la AEAT dice que no está en el censo)
                self.libros = total or self.libros
                self.hecho = 1 + self.prov + hecho
                que = LIBROS.get(e.get('libro'), 'Libros')
            cuenta = '%d de %d' % (hecho + 1, total) if total else ''  # el motor avisa antes de pedir cada uno
            ahora = ' · '.join(x for x in (que, str(e.get('periodo') or ''), cuenta) if x)
        elif t == 'fin_sociedad':
            self.hechas += 1
            self.en_sociedad, self.hecho = False, 0
        elif t == 'consolidado':
            self.medible = False
            self.titulo = 'Creando el Excel consolidado · ' + TITULO
        return ahora


# ------------------------------------------------------------------ la API
class Api:
    """Métodos que la ventana llama. pywebview publica los que no empiezan por «_»."""

    def __init__(self):
        self._ventana = None
        self._cerrada = False
        self._puente = None
        self._descargando = False
        self._nueva = None  # versión nueva encontrada en GitHub (para actualizar)
        self._titulo = TITULO

    # ---- avisos a la ventana
    def _js(self, funcion, datos):
        if self._ventana is not None and not self._cerrada:
            self._ventana.evaluate_js('%s(%s)' % (funcion, json.dumps(datos, default=str, ensure_ascii=False)))

    def _poner_titulo(self, titulo):
        """El título de la ventana, que también se ve en la barra de tareas: con la ventana detrás de otra o
        minimizada, dice por dónde va la descarga."""
        if not titulo or titulo == self._titulo or self._ventana is None or self._cerrada:
            return
        self._titulo = titulo
        try:
            self._ventana.set_title(titulo)
        except Exception:  # noqa: BLE001  (la ventana cerrándose: el título ya da igual)
            pass

    def _cerrando(self):
        """Al cerrar la ventana. Con una descarga en marcha no se cierra (devolver False lo impide)."""
        if self._descargando:
            self._js('cs.aviso', 'Hay una descarga en marcha. Espera a que termine para cerrar.')
            return False
        self._cerrada = True
        if self._puente is not None:
            self._puente.cancelado = True
        return True

    def _cerrar(self):
        """Cierra la ventana desde Python (para que el instalador pueda sustituir el programa)."""
        self._cerrada = True
        if self._puente is not None:
            self._puente.cancelado = True
        if self._ventana is not None:
            self._ventana.destroy()

    # ---- actualizaciones
    def actualizacion(self):
        """Si hay una versión nueva en GitHub: cuál y qué trae (como el aviso de la consola al abrir)."""
        from controlsii import actualizar as ACT
        u = ACT.hay_nueva(timeout=3)
        if not u:
            return {'hay': False}
        self._nueva = u
        notas = [l.strip().lstrip('-* ').replace('**', '') for l in u[1].splitlines() if l.strip().startswith(('-', '*'))]
        return {'hay': True, 'version': u[0], 'actual': __version__, 'notas': notas[:6]}

    def _se_puede_actualizar(self):
        if self._descargando:
            return 'Espera a que termine la descarga.'
        if self._puente is not None:
            return 'Termina o cancela lo que tienes abierto antes de actualizar.'
        if not self._nueva:
            return 'No hay ninguna versión nueva.'
        return None

    def actualizar(self):
        """Abre la ventana de la actualización (la del instalador) y, en cuanto se ve, cierra esta: el programa en uso no
        puede sustituirse a sí mismo. Al terminar, el instalador vuelve a abrir Control SII. Tarda unos segundos."""
        from controlsii import actualizar as ACT
        motivo = self._se_puede_actualizar()
        if motivo:
            return {'ok': False, 'mensaje': motivo}
        if not ACT.esperar(ACT.instalar(self._nueva[0], self._nueva[2])):
            return {'ok': False, 'consola': True,
                    'mensaje': 'No se ha podido abrir la ventana de la actualización (¿sin conexión?). '
                               'Puedes hacerla en una consola.'}
        threading.Timer(0.3, self._cerrar).start()
        return {'ok': True}

    def actualizar_consola(self):
        """De reserva, si la ventana de la actualización no se abre: el instalador en una consola."""
        from controlsii import actualizar as ACT
        motivo = self._se_puede_actualizar()
        if motivo:
            return {'ok': False, 'mensaje': motivo}
        ACT.instalar(self._nueva[0], self._nueva[2], consola=True)
        threading.Timer(1.5, self._cerrar).start()
        return {'ok': True}

    # ---- datos
    def inicio(self):
        from controlsii import descarga as D
        from controlsii import equipo as E
        from controlsii import extraer as X
        from controlsii import programar as P
        cfg = C.cargar()
        # la descarga de esta ventana; la de otro ordenador (o la automática de este) va más abajo, con el candado
        datos = {'version': __version__, 'configurado': cfg is not None,
                 'descargando': {'ventana': True} if self._descargando else False}
        if cfg is None:
            return datos
        try:
            ctl = X.control(X.carpeta_consolidado(cfg))
        except (X.SinDatos, OSError):  # OSError: la carpeta del equipo no está (OneDrive sin sincronizar)
            ctl = {}
        res = _estado_ultima(cfg)
        ultima = None
        if res:
            fecha = str(res.get('fecha') or '')
            ultima = {'fecha': '%s/%s/%s %s' % (fecha[8:10], fecha[5:7], fecha[:4], fecha[11:16]) if fecha else '',
                      'resumen': _plano(D.recuento(res.get('sociedades') or [])),
                      'error': res.get('error_general') or ''}
        desde = str(cfg.get('desde') or '')
        datos.update({'sociedades': len(cfg['sociedades']), 'desde': desde.replace('-', '/'),
                      'carpeta': cfg.get('carpeta_datos') or '', 'programa': P.describir(cfg.get('programacion')),
                      'ultima': ultima, 'anio': date.today().year, 'tiras': tiras(cfg, ctl, res),
                      'modo': 'consulta' if E.es_consulta(cfg) else 'descarga'})
        if E.es_consulta(cfg):
            info = E.leer(cfg, E.EQUIPO) or {}
            datos['equipo'] = {'quien': E.texto_quien(info), 'publicado': bool(info)}
            datos['programa'] = P.describir(info.get('programacion')) if info else 'la decide el ordenador que descarga'
            if not os.path.isdir(cfg.get('carpeta_datos') or ''):
                datos['error_equipo'] = ('No encuentro la carpeta del equipo (%s). Si está en SharePoint o en Teams, '
                                         'comprueba que OneDrive la está sincronizando.' % cfg.get('carpeta_datos'))
        else:
            datos['aviso'] = E.puede_descargar(cfg, en_curso=False)  # la descarga ahora otro ordenador
        c = E.candado(cfg)
        if c and not self._descargando:  # una descarga en marcha: de otro, o la automática de este
            datos['descargando'] = {'quien': E.texto_quien({'descarga': c}), 'desde': str(c.get('inicio'))[11:16],
                                    'propia': c.get('pc') == E.quien()['pc']}
        f = str((res or {}).get('fecha') or '')
        try:
            datos['dias_ultima'] = (date.today() - date.fromisoformat(f[:10])).days if f else None
        except ValueError:
            datos['dias_ultima'] = None
        return datos

    def texto(self, clave):
        """Pantallas de solo lectura, en HTML: sociedades (certificados)."""
        from controlsii import cli
        if clave == 'sociedades':
            return pintado(lambda: cli.cmd_certificados(None))
        return ''

    def ayuda(self):
        """La ayuda por grupos y temas, en bloques que la ventana pinta con su estilo (ayuda.guia), con las carpetas de
        este ordenador."""
        from controlsii import ayuda
        return {'grupos': ayuda.guia(C.cargar()), 'version': __version__}

    def abrir_guia(self):
        """La guía completa (el README de GitHub) en el navegador: siempre esa dirección, nunca otra que llegue de fuera."""
        from controlsii import ayuda
        if not os.environ.get('CONTROLSII_SIN_VENTANAS'):
            import webbrowser
            webbrowser.open(ayuda.GUIA)
        return True

    def abrir_carpeta(self):
        cfg = C.cargar()
        d = (cfg or {}).get('carpeta_datos') or ''
        if d and os.path.isdir(d) and not os.environ.get('CONTROLSII_SIN_VENTANAS'):
            os.startfile(d)
            return True
        return bool(d and os.path.isdir(d))

    # ---- descarga
    def descargar(self, nifs=None):
        """Descarga lo pendiente de todas las sociedades o, con nifs, solo de esas (como «descargar --nif»)."""
        cfg = C.cargar()
        if self._descargando:
            return {'ok': False, 'mensaje': 'Ya hay una descarga en marcha.'}
        if cfg is None or not cfg.get('sociedades'):
            return {'ok': False, 'mensaje': 'Control SII aún no está configurado: elige «Volver a configurar».'}
        if self._puente is not None:
            return {'ok': False, 'mensaje': 'Termina o cancela lo que tienes abierto antes de descargar.'}
        motivo = _no_puede(cfg)
        if motivo:
            return {'ok': False, 'mensaje': motivo}
        if nifs is not None:
            configuradas = {s['nif'] for s in cfg['sociedades']}
            nifs = list(dict.fromkeys(n for n in nifs if isinstance(n, str) and n in configuradas))
            if not nifs:
                return {'ok': False, 'mensaje': 'Marca al menos una sociedad.'}
            if len(nifs) == len(configuradas):
                nifs = None  # todas: una descarga completa, que también anota la revisión profunda del mes
        self._descargando = True
        threading.Thread(target=self._descarga, args=(cfg, nifs), daemon=True).start()
        return {'ok': True}

    def _descarga(self, cfg, nifs=None):
        from controlsii import descarga as D
        otras, res = [], None
        try:  # como el motor: 12 meses de proveedores si la configuración no dice otra cosa
            meses = int(cfg.get('meses_proveedores'))
        except (TypeError, ValueError):
            meses = 12
        avance = Avance(meses)

        def al_evento(e):
            try:
                e = avance.evento(e)
            except Exception:  # noqa: BLE001  (un evento raro no para la descarga: llega tal cual)
                pass
            self._js('cs.evento', e)
            self._poner_titulo(e.get('titulo'))
        try:
            self._poner_titulo(avance.titulo)
            args, env, revisar, profunda = D.preparar(cfg, nifs)
            if profunda:
                self._js('cs.evento', {'tipo': 'nota', 'texto': 'Primera descarga del mes: también se repasan los '
                                                                '%d últimos meses cerrados' % revisar})
            from controlsii import equipo as E
            with E.descargando(cfg):  # el candado de la carpeta, para el resto del equipo
                _, otras = D.lanzar(args, env, al_evento)
                res = D.cerrar(cfg, profunda, nifs)  # solo unas: no cuenta como la revisión profunda del mes
        except Exception as e:  # noqa: BLE001
            from controlsii import problema
            problema.registrar_error(e)
            otras = ['No se ha podido lanzar la descarga: %s' % e]

        def pintar():
            for t in otras[-15:]:
                ui.info(ui.escape(str(t)))
            D.resumen(res, cfg)
        try:
            html = pintado(pintar)
        except Exception as e:  # noqa: BLE001
            html = '<b>No se ha podido enseñar el resultado: %s</b>' % e
        self._descargando = False
        self._poner_titulo(TITULO)
        ok = res is not None and not res.get('error_general')
        self._js('cs.evento', {'tipo': 'fin_descarga', 'ok': ok, 'html': html})

    # ---- datos descargados
    def opciones_datos(self):
        from controlsii import extraer as X
        cfg = C.cargar()
        if cfg is None:
            return {'ok': False, 'mensaje': 'Control SII aún no está configurado.'}
        hasta = X._hasta_propuesto(cfg)
        return {'ok': True, 'sociedades': [{'nif': s['nif'], 'nombre': s['nombre']} for s in cfg['sociedades']],
                'desde': hasta[:4] + '/01', 'hasta': hasta}

    def facturas(self, filtro, limite=500):
        """Facturas descargadas que cumplen el filtro (las primeras «limite») y la suma de todas."""
        from controlsii import extraer as X
        cfg = C.cargar()
        if cfg is None:
            return {'ok': False, 'mensaje': 'Control SII aún no está configurado.'}
        try:
            libros, nif, por, d, h, busca = _filtro(filtro or {})
            dir_cons = X.carpeta_consolidado(cfg)
        except (ValueError, X.SinDatos) as e:
            return {'ok': False, 'mensaje': str(e)}
        q = X._plano(busca)
        sel = [r for lib in libros for r in facturas_libro(dir_cons, lib)
               if (not nif or r['nif_soc'] == nif) and r[por] and d <= r[por] <= h and (not q or q in r['clave'])]
        sel.sort(key=lambda r: (r['expedicion'] or date.min, r['num']))
        vivas = [r for r in sel if not r['estado'].lower().startswith('anulad')]
        filas = []
        for r in sel[:max(1, min(int(limite or 500), 5000))]:
            est, clase = _ESTADOS_SII.get(r['estado'].lower(), (r['estado'] or '-', 'p-gris'))
            filas.append({'libro': 'Emitida' if r['libro'] == 'emitidas' else 'Recibida', 'sociedad': r['sociedad'],
                          'fecha': _fecha_txt(r['expedicion']), 'periodo': r['periodo_txt'], 'num': r['num'],
                          'nombre': r['nombre'], 'nif': r['nif'], 'base': r['base'], 'cuota': r['cuota'],
                          'total': r['total'], 'estado': est, 'clase': clase})
        return {'ok': True, 'total': len(sel), 'filas': filas, 'anuladas': len(sel) - len(vivas),
                'suma': {'base': round(sum(r['base'] for r in vivas), 2), 'cuota': round(sum(r['cuota'] for r in vivas), 2),
                         'total': round(sum(r['total'] for r in vivas), 2)}}

    def estadisticas(self, filtro):
        """Las estadísticas según el SII de las facturas cuyo periodo va de «desde» a «hasta» (de una sociedad o de todas)."""
        from controlsii import cruce
        from controlsii import estadisticas as S
        from controlsii import extraer as X
        cfg = C.cargar()
        if cfg is None:
            return {'ok': False, 'mensaje': 'Control SII aún no está configurado.'}
        try:
            _, nif, _, d, h, _ = _filtro(dict(filtro or {}, libro='ambos', por='periodo'))
            dir_cons = X.carpeta_consolidado(cfg)
        except (ValueError, X.SinDatos) as e:
            return {'ok': False, 'mensaje': str(e)}
        res = S.calcular(S.facturas(dir_cons, 'emitidas'), S.facturas(dir_cons, 'recibidas'), d, h, nif=nif or None,
                         sociedades={s['nif']: s['nombre'] for s in cfg['sociedades']},
                         festivos=cruce.festivos_nacionales(range(d.year, h.year + 2)))
        return dict(res, ok=True, desde='%d/%02d' % (d.year, d.month), hasta='%d/%02d' % (h.year, h.month))

    def exportar(self, filtro, desglose=False):
        """El Excel por periodos (con hoja de procedencia) de lo que enseña la pantalla, y lo abre."""
        from controlsii import extraer as X
        cfg = C.cargar()
        if cfg is None:
            return {'ok': False, 'mensaje': 'Control SII aún no está configurado.'}
        try:
            libros, nif, por, d, h, busca = _filtro(filtro or {})
            op = {'nifs': [nif] if nif else None, 'libros': 'ambos' if len(libros) == 2 else libros[0], 'por': por,
                  'desde': d, 'hasta': h, 'texto_desde': str(filtro.get('desde')).strip(),
                  'texto_hasta': str(filtro.get('hasta')).strip(), 'contraparte': '', 'busca': busca,
                  'desglose': bool(desglose)}
            ruta, res, avs = X.extraer(cfg, op)
        except (ValueError, X.SinDatos) as e:
            return {'ok': False, 'mensaje': str(e)}
        except PermissionError:
            return {'ok': False, 'mensaje': 'No se ha podido guardar el Excel: ¿está abierto?'}
        if ruta is None:
            return {'ok': False, 'mensaje': 'No hay ninguna factura con esos filtros.'}
        X.abrir(ruta)
        return {'ok': True, 'ruta': ruta, 'facturas': sum(v['n'] for v in res.values()), 'avisos': avs}

    def abrir(self, ruta):
        """Abre un Excel que ha hecho el programa (solo de sus carpetas de informes y descargas)."""
        from controlsii import extraer as X
        cfg = C.cargar() or {}
        r = cfg.get('rutas') or {}
        if not (isinstance(ruta, str) and ruta.lower().endswith('.xlsx') and os.path.isfile(ruta)
                and _dentro(ruta, [r.get('informes'), r.get('descargas_aeat'), cfg.get('carpeta_datos')])):
            return False
        X.abrir(ruta)
        return True

    # ---- cruce intragrupo
    def intragrupo(self, desde, hasta):
        from controlsii import extraer as X
        from controlsii import intragrupo as G
        cfg = C.cargar()
        if cfg is None:
            return {'ok': False, 'mensaje': 'Control SII aún no está configurado.'}
        try:
            op = {'desde': X.limite(desde), 'hasta': X.limite(hasta, True), 'texto_desde': str(desde).strip(),
                  'texto_hasta': str(hasta).strip()}
        except ValueError:
            return {'ok': False, 'mensaje': 'No entiendo las fechas: escribe un mes (2026/03), un día (15/03/2026) o '
                                            'un año (2026).'}
        if op['hasta'] < op['desde']:
            return {'ok': False, 'mensaje': '«Hasta» es anterior a «Desde».'}
        try:
            calc = G.calcular(cfg, op)
        except (X.SinDatos, ValueError) as e:  # ValueError: menos de dos sociedades
            return {'ok': False, 'mensaje': str(e)}
        if not calc['pares']:
            return {'ok': True, 'total': 0, 'avisos': calc['avisos']}
        try:
            ruta = G.escribir(cfg, op, calc)
        except PermissionError:
            ruta = None
        claves = ['resultado', 'emisor', 'receptor', 'num_e', 'num_r', 'fecha_e', 'fecha_r', 'periodo_e', 'periodo_r',
                  'base_e', 'base_r', 'cuota_e', 'cuota_r', 'dif', 'que']
        revisar = [{k: (_fecha_txt(v) if isinstance(v, date) else v) for k, v in zip(claves, f)} for f in calc['revisar']]
        parejas = [{'emisor': f[0], 'receptor': f[1], 'emitidas': f[2], 'base_e': f[3], 'recibidas': f[4], 'base_r': f[5],
                    'dif_base': f[6], 'dif_cuota': f[9], 'cuadran': f[10], 'diferencias': f[11], 'solo_e': f[12],
                    'solo_r': f[13]} for f in calc['parejas']]
        return {'ok': True, 'total': len(calc['pares']), 'ruta': ruta, 'avisos': calc['avisos'],
                'cuenta': {k: calc['cuenta'].get(k, 0) for k in G.ORDEN}, 'parejas': parejas, 'revisar': revisar[:2000]}

    # ---- última comparación con la contabilidad
    def comparacion(self):
        cfg = C.cargar()
        if cfg is None:
            return {'hay': False}
        from controlsii import equipo as E
        from controlsii import problema
        if E.es_consulta(cfg):
            d = E.leer(cfg, E.CRUCE)
            if d is None:
                return {'hay': False}
            d['excel'] = E.ruta_informe(cfg, d.get('excel'))
        else:
            try:
                with open(os.path.join(problema.carpeta_logs(cfg), 'ultimo_cruce.json'), encoding='utf-8-sig') as f:
                    d = json.load(f)
            except (OSError, ValueError):
                return {'hay': False}
        inc = d.get('incidencias')
        if inc is None:  # resumen de una versión anterior: solo trae algunas listas
            inc = [{'tipo': 'fuera_de_plazo', 'sociedad': x[0], 'libro': x[1], 'numero': x[2], 'fecha': x[3],
                    'contraparte': '', 'total': x[4], 'detalle': ''} for x in d.get('fuera_de_plazo') or []]
            inc += [{'tipo': 'importe_distinto', 'sociedad': x[0], 'libro': x[1], 'numero': x[2], 'fecha': '',
                     'contraparte': '', 'total': None, 'detalle': x[3]} for x in d.get('importe_distinto') or []]
        for x in inc:
            f = str(x.get('fecha') or '')
            if len(f) >= 10 and f[4] == '-':
                x['fecha'] = '%s/%s/%s' % (f[8:10], f[5:7], f[:4])
        fecha = str(d.get('fecha') or '')
        return {'hay': True, 'fecha': '%s/%s/%s' % (fecha[8:10], fecha[5:7], fecha[:4]) if len(fecha) >= 10 else fecha,
                'excel': d.get('excel') or '', 'totales': d.get('totales') or {}, 'incidencias': inc}

    # ---- sociedades y certificados
    def sociedades(self):
        from controlsii import certificados as CERT
        from controlsii import descarga as D
        from controlsii import extraer as X
        from controlsii import equipo as E
        cfg = C.cargar()
        if cfg is None:
            return {'ok': False, 'mensaje': 'Control SII aún no está configurado.'}
        consulta = E.es_consulta(cfg)
        if consulta:  # los certificados están en el ordenador que descarga, no en este
            info = E.leer(cfg, E.EQUIPO)
            certs, err = [], ''
        else:
            certs, err = CERT.listar()
        pats = (cfg.get('certificados') or {}).get('patrones_subject')
        try:
            ctl = X.control(X.carpeta_consolidado(cfg))
        except X.SinDatos:
            ctl = {}
        res = _estado_ultima(cfg) or {}
        estado_soc = {s.get('sociedad'): s.get('estado') for s in res.get('sociedades') or []}
        filas = []
        for s in cfg['sociedades']:
            cert = estado_cert(E.cert_publicado(info, s['nif']) if consulta else CERT.buscar(certs, s['nif'], pats))
            if consulta and not info:
                cert = {'estado': 'desconocido', 'texto': 'Lo sabe el ordenador que descarga', 'clase': 'p-gris', 'hasta': ''}
            e = estado_soc.get(s['nombre'])
            marca, color, texto = D.ESTADOS.get(e, ('', '', 'sin descargar' if not e else e))
            f = ctl.get(s['nif']) or {}
            filas.append({'nombre': s['nombre'], 'nif': s['nif'], 'cert': cert,
                          'sii': {'texto': texto[:1].upper() + texto[1:], 'clase': {'green': 'p-ok', 'yellow': 'p-aviso', 'red': 'p-mal'}.get(color, 'p-gris')},
                          'rec': f.get('Rec_Cerrado_Hasta') or '', 'emi': f.get('Emi_Cerrado_Hasta') or ''})
        conf = {s['nif'] for s in cfg['sociedades']}
        otros = [{'nif': c['nif'], 'nombre': c['nombre'], 'hasta': c['hasta'].strftime('%d/%m/%Y')}
                 for c in CERT.de_sociedades(certs) if c['nif'] not in conf]
        return {'ok': True, 'filas': filas, 'otros': otros, 'error': err or '', 'consulta': consulta,
                'quien': E.texto_quien(info) if consulta else ''}

    # ---- configuración (el asistente, en la ventana)
    def config_actual(self):
        from controlsii import asistente as AS
        from controlsii import programar as P
        cfg = C.cargar()
        base = cfg or C.nueva()
        prog = base.get('programacion') or {'frecuencia': 'manual'}
        f = prog.get('frecuencia', 'manual')
        return {'configurado': cfg is not None, 'carpeta': AS.carpeta_sugerida(cfg),
                'modo': base.get('modo') or 'descarga',
                'desde': str(base.get('desde') or C.DESDE_SII).replace('-', '/'),
                'programacion': {'frecuencia': f, 'dia': prog.get('dia', 0 if f != 'mensual' else 17),
                                 'hora': prog.get('hora', '09:00')},
                'aviso': base.get('aviso', 'siempre'), 'dias': P.DIAS}

    def elegir_carpeta(self, inicial=''):
        """La ventana normal de Windows para elegir carpeta. Devuelve la ruta o '' si se cancela."""
        import webview
        if self._ventana is None:
            return ''
        r = self._ventana.create_file_dialog(webview.FileDialog.FOLDER,
                                             directory=inicial if inicial and os.path.isdir(inicial) else '')
        return (r[0] if isinstance(r, (list, tuple)) else r or '') if r else ''

    def revisar_carpeta(self, carpeta):
        """Sin crear nada: si la ruta vale y si ya tiene descargas del SII (y de qué sociedades)."""
        from controlsii import asistente as AS
        try:
            c = AS.normalizar_carpeta(carpeta)
        except ValueError as e:
            return {'ok': False, 'mensaje': str(e)}
        from controlsii import equipo as E
        descargas = c if C.es_carpeta_descargas(c) else os.path.join(c, C.SUB_DESCARGAS)
        existia = C.es_carpeta_descargas(descargas)
        raiz = os.path.dirname(descargas) if existia and descargas == c else c
        info = E.leer({'carpeta_datos': raiz}, E.EQUIPO) or {}
        otro = (info.get('descarga') or {}).get('pc') not in (None, '', E.quien()['pc'])
        return {'ok': True, 'carpeta': c, 'existia': existia, 'otro': E.texto_quien(info) if otro else '',
                'sociedades': C.sociedades_existentes(descargas) if existia else []}

    def revisar_equipo(self, carpeta):
        """Para unirse a un equipo: si la carpeta es la que llena otro ordenador, de quién y qué trae."""
        from controlsii import equipo as E
        try:
            r = E.revisar(carpeta)
        except ValueError as e:
            return {'ok': False, 'mensaje': str(e)}
        f = r['ultima']
        return {'ok': True, 'carpeta': r['carpeta'], 'sociedades': len(r['sociedades']), 'quien': r['quien'],
                'ultima': '%s/%s/%s %s' % (f[8:10], f[5:7], f[:4], f[11:16]) if len(f) >= 16 else ''}

    def unirse_equipo(self, carpeta):
        """Este ordenador pasa a consultar la carpeta del equipo (sin descargar ni programar nada)."""
        from controlsii import equipo as E
        if self._descargando:
            return {'ok': False, 'mensaje': 'Espera a que termine la descarga.'}
        try:
            cfg, r = E.unirse(C.cargar() or C.nueva(), carpeta)
        except ValueError as e:
            return {'ok': False, 'mensaje': str(e)}
        except OSError as e:
            return {'ok': False, 'mensaje': 'No puedo guardar la configuración: %s' % e}
        _CACHE.clear()
        return {'ok': True, 'resumen': {'carpeta': cfg['carpeta_datos'], 'sociedades': len(cfg['sociedades']),
                                        'quien': r['quien'] or 'el ordenador que descarga',
                                        'informes': cfg['rutas']['informes']}}

    def candidatos(self, carpeta=''):
        """Sociedades para elegir: las de los certificados instalados, las ya configuradas y las que trae la carpeta."""
        from controlsii import certificados as CERT
        certs, err = CERT.listar()
        cfg = C.cargar() or C.nueva()
        pats = (cfg.get('certificados') or {}).get('patrones_subject')
        actuales = OrderedDict((s['nif'], s) for s in cfg.get('sociedades') or [])
        existentes = self.revisar_carpeta(carpeta).get('sociedades', []) if carpeta else []
        out = OrderedDict()
        for c in CERT.de_sociedades(certs):
            previa = actuales.get(c['nif']) or {}
            out[c['nif']] = {'nif': c['nif'], 'nombre': previa.get('nombre') or c['nombre'],
                             'carpeta': previa.get('carpeta'), 'cert': estado_cert(c),
                             'marcada': not actuales or c['nif'] in actuales, 'origen': 'certificado'}
        for s in list(actuales.values()) + existentes:
            if s['nif'] in out:
                if not out[s['nif']]['carpeta'] and s.get('carpeta'):
                    out[s['nif']]['carpeta'] = s['carpeta']
                continue
            out[s['nif']] = {'nif': s['nif'], 'nombre': s['nombre'], 'carpeta': s.get('carpeta'),
                             'cert': estado_cert(CERT.buscar(certs, s['nif'], pats)), 'marcada': True,
                             'origen': 'configurada' if s['nif'] in actuales else 'carpeta'}
        return {'ok': True, 'sociedades': list(out.values()), 'error': err or ''}

    def buscar_nif(self, nif):
        """Un NIF escrito a mano: si es válido y si su certificado está en este ordenador."""
        from controlsii import certificados as CERT
        from controlsii.nif import validar
        n, err = validar(nif)
        if err:
            return {'ok': False, 'mensaje': err}
        cfg = C.cargar() or C.nueva()
        certs, _ = CERT.listar()
        c = CERT.buscar(certs, n, (cfg.get('certificados') or {}).get('patrones_subject'))
        return {'ok': True, 'nif': n, 'nombre': c['nombre'] if c else '', 'carpeta': None, 'cert': estado_cert(c),
                'marcada': True, 'origen': 'añadida'}

    def guardar_configuracion(self, datos):
        from controlsii import asistente as AS
        from controlsii import programar as P
        if self._descargando:
            return {'ok': False, 'mensaje': 'Espera a que termine la descarga.'}
        datos = datos or {}
        cfg = C.cargar() or C.nueva()
        try:
            cfg, avisos = AS.aplicar(cfg, datos.get('carpeta'), datos.get('desde'), datos.get('sociedades') or [],
                                     datos.get('programacion') or {}, datos.get('aviso') or 'siempre')
        except ValueError as e:
            return {'ok': False, 'mensaje': str(e)}
        except OSError as e:
            return {'ok': False, 'mensaje': 'No puedo crear la carpeta: %s' % e}
        _CACHE.clear()
        return {'ok': True, 'avisos': avisos,
                'resumen': {'carpeta': cfg['carpeta_datos'], 'desde': cfg['desde'].replace('-', '/'),
                            'sociedades': len(cfg['sociedades']), 'programa': P.describir(cfg.get('programacion'))}}

    # ---- flujos con preguntas
    def flujo(self, clave):
        flujos = _flujos()
        if clave not in flujos:
            return {'ok': False, 'mensaje': 'No sé abrir «%s».' % clave}
        if self._puente is not None:
            return {'ok': False, 'mensaje': 'Ya hay algo abierto: termínalo o cancélalo.'}
        if self._descargando:
            return {'ok': False, 'mensaje': 'Espera a que termine la descarga.'}
        if clave in ('comparar', 'programar'):
            motivo = _no_puede(C.cargar(), en_curso=clave == 'comparar')
            if motivo:
                return {'ok': False, 'mensaje': motivo}
        p = self._puente = PuenteWeb(self, clave)
        threading.Thread(target=self._correr, args=(p, flujos[clave]), daemon=True).start()
        return {'ok': True}

    def _correr(self, p, fn):
        estado = 'ok'
        with ui.con_puente(p):
            try:
                fn()
            except Cancelado:
                estado = 'cancelado'
            except Exception as e:  # noqa: BLE001 - que un fallo no deje la ventana colgada
                from controlsii import problema
                problema.registrar_error(e)
                estado = 'error'
                try:
                    ui.error('Algo ha fallado: %s' % ui.escape(str(e)))
                    ui.info('Puedes avisar con «Enviar un problema»: el detalle va en el informe.')
                except Cancelado:
                    pass
        self._puente = None
        if not self._cerrada:
            self._js('cs.flujo', {'tipo': 'fin', 'clave': p.clave, 'estado': estado,
                                  'html': a_html(p.pagina_final(), p.ancho)})

    def responder(self, valor):
        p = self._puente
        if p is None or not p.esperando:
            return False
        p.respuestas.put(valor)
        return True

    def cancelar(self, esperar=False):
        """Cancela el flujo abierto. esperar: hasta que se cierre (unos segundos como mucho), para poder abrir otra cosa
        justo después, como al irse a otra pantalla con una pregunta sin contestar."""
        p = self._puente
        if p is None:
            return False
        p.cancelado = True
        fin = time.monotonic() + (3 if esperar else 0)
        while self._puente is p and time.monotonic() < fin:
            time.sleep(0.05)
        return True
