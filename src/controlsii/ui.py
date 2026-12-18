"""Pantallas y preguntas en la consola, pensadas para personas sin conocimientos técnicos."""
import contextlib
import io
import os
import re
import subprocess
import sys
import threading

from rich.console import Console
from rich.padding import Padding
from rich.prompt import Prompt
from rich.table import Table
from rich.errors import MarkupError
from rich.markup import escape
from rich.text import Text



class _ConsolaPorHilo:
    """La consola de ui. Por defecto escribe en la terminal, pero cada hilo puede redirigir la suya (para capturar
    lo que pinta) sin tocar la de los demás: la pantalla completa pinta un panel mientras un formulario o una
    consulta de certificados corren en otro hilo."""

    def __init__(self, real):
        object.__setattr__(self, '_real', real)
        object.__setattr__(self, '_hilo', threading.local())

    def actual(self):
        c = getattr(self._hilo, 'c', None)
        return self._real if c is None else c

    def fijar(self, c):
        anterior = getattr(self._hilo, 'c', None)
        self._hilo.c = c
        return anterior

    def __getattr__(self, nombre):
        return getattr(self.actual(), nombre)

    def __setattr__(self, nombre, valor):
        setattr(self.actual(), nombre, valor)

    def __enter__(self):
        return self.actual().__enter__()

    def __exit__(self, *a):
        return self.actual().__exit__(*a)


consola = _ConsolaPorHilo(Console(highlight=False))
_hilo = threading.local()


def puente():
    """El formulario de la pantalla completa que atiende las preguntas de este hilo, o None (consola normal).
    Tiene preguntar, si_no, elegir, elegir_varios, pausa, mostrar y cabecera, y su propia consola."""
    return getattr(_hilo, 'puente', None)


@contextlib.contextmanager
def con_puente(p):
    """Mientras dure, las preguntas y lo que pinte este hilo van al formulario p."""
    _hilo.puente = p
    try:
        with redirigir(p.consola):
            yield p
    finally:
        _hilo.puente = None

# Estilo de consola: sobrio, como un libro registro. Títulos con una regla fina en lugar de cajas; el azul solo
# en el título de cada pantalla; colores únicamente para estados (verde, ámbar, rojo) en una columna fija de
# marcas (✓ – ⚠ ✗); las líneas largas siguen con sangría, nunca desde la columna 0.
ACENTO = 'bold #5f87af'
REGLA = 'grey35'
MARCAS = {'ok': ('✓', 'green'), 'aviso': ('⚠', 'yellow'), 'error': ('✗', 'red'), 'nada': ('–', 'grey50')}


def _m(s, style=''):
    """Texto con marcado de Rich. Si trae corchetes que no son marcado (un dato de un fichero o un mensaje de la
    AEAT, p. ej. «[/]»), se enseña tal cual: un dato raro nunca debe parar el programa."""
    if isinstance(s, Text):
        return s
    try:
        return Text.from_markup(str(s), style=style)
    except MarkupError:
        return Text(str(s), style=style)


def _sin_punto(t):
    """Los mensajes cortos (una sola frase) no llevan punto final."""
    t = str(t)
    return t[:-1] if t.endswith('.') and not t.endswith('..') and '. ' not in t else t


def titulo(texto, subtitulo=None):
    def pintar(c):
        c.print()
        c.rule(f'[{ACENTO}]{texto}[/]', align='left', style=REGLA)
        if subtitulo:
            c.print(Padding(_m(subtitulo, 'grey62'), (0, 0, 0, 2)))
    p = puente()
    if p is not None:
        return p.cabecera(pintar, titulo=texto)  # en un formulario, el título encabeza cada página hasta el siguiente
    pintar(consola)


def paso(n, total, texto):
    def pintar(c):
        c.print()
        c.rule(f'[{ACENTO}]Paso {n} de {total}[/] [grey62]· {texto}[/]', align='left', style=REGLA)
    p = puente()
    if p is not None:
        return p.cabecera(pintar)
    pintar(consola)


def marca(tipo, texto, sangria=2):
    """Una línea con su marca de estado en una columna fija; si no cabe, sigue alineada con el texto."""
    simbolo, color = MARCAS[tipo]
    g = Table.grid(padding=(0, 1))
    g.add_column(width=1, style=color, no_wrap=True)
    g.add_column(ratio=1)
    g.add_row(simbolo, _m(_sin_punto(texto)))
    consola.print(Padding(g, (0, 0, 0, sangria)))


def ok(texto):
    marca('ok', texto)


def aviso(texto):
    marca('aviso', texto)


def error(texto):
    marca('error', texto)


def info(texto):
    consola.print(Padding(_m(texto, 'grey62'), (0, 0, 0, 4)))


def texto(t=''):
    consola.print(Padding(_m(t), (0, 0, 0, 2)) if t else '')


def campos(pares, ancho=None):
    """Etiquetas alineadas a la izquierda y valores en una columna, como la cabecera de un libro."""
    g = Table.grid(padding=(0, 3))
    g.add_column(style='grey62', no_wrap=True, width=ancho or max(len(k) for k, _ in pares))
    g.add_column(ratio=1)
    for k, v in pares:
        t = _m(v).copy()
        t.overflow = 'fold'  # las rutas largas siguen en la línea de abajo, sin «…»
        g.add_row(k, t)
    consola.print(Padding(g, (0, 0, 0, 2)))


def preguntar(pregunta, defecto=None, largo=False):
    """Una respuesta de texto. largo: puede ocupar varias líneas (en la ventana, un cuadro grande para escribir)."""
    p = puente()
    if p is not None:
        return ((p.preguntar(pregunta, defecto, largo=True) if largo else p.preguntar(pregunta, defecto)) or '').strip()
    r = Prompt.ask(Text('  ').append_text(_m(pregunta)), default=defecto, show_default=defecto not in (None, ''))
    return (r or '').strip()


def si_no(pregunta, defecto=True):
    p = puente()
    if p is not None:
        return bool(p.si_no(pregunta, defecto))
    while True:
        r = Prompt.ask(Text('  ').append_text(_m(pregunta)).append(' [S/n]' if defecto else ' [s/N]', style='bold'),
                       default='', show_default=False)
        r = (r or '').strip().lower()
        if not r:
            return defecto
        if r in ('s', 'si', 'sí', 'y', 'yes'):
            return True
        if r in ('n', 'no'):
            return False
        error('Responde s (sí) o n (no).')


def elegir(pregunta, opciones, defecto=1, grupos=None):
    """opciones: lista de textos. Devuelve el índice (desde 0) de la elegida.
    grupos: {índice de la primera opción del grupo: nombre}, para separar el menú en bloques."""
    p = puente()
    if p is not None:
        return p.elegir(pregunta, list(opciones), defecto - 1, grupos)
    consola.print(Text('  ').append_text(_m(pregunta)))
    ancho = len(str(len(opciones)))
    for i, o in enumerate(opciones, 1):
        if grupos and (i - 1) in grupos:
            if i > 1:
                consola.print()
            if grupos[i - 1].strip():
                consola.print(Text('    ' + grupos[i - 1], style='grey50'))
        consola.print(Text.assemble('    ', (f'{i:>{ancho}}', 'bold'), '  ', _m(o)))
    while True:
        r = preguntar('Escribe el número', str(defecto))
        if r.isdigit() and 1 <= int(r) <= len(opciones):
            return int(r) - 1
        error(f'Escribe un número del 1 al {len(opciones)}.')


def leer_numeros(r, n):
    """'1,3', '1-3', 'todos' o 'ninguno' -> índices (desde 0). ValueError con el motivo si no se entiende."""
    r = (r or '').strip().lower()
    if r in ('todos', 'todas', 't', '*'):
        return list(range(n))
    if r in ('ninguno', 'ninguna', 'n', '0', ''):
        return []
    sel = set()
    try:
        for parte in re.split(r'[,\s;]+', r):
            if not parte:
                continue
            if '-' in parte:
                a, b = (int(x) for x in parte.split('-', 1))
                sel.update(range(a, b + 1))
            else:
                sel.add(int(parte))
    except ValueError:
        raise ValueError('Escribe los números separados por comas (por ejemplo 1,3), «todos» o «ninguno».') from None
    if not all(1 <= x <= n for x in sel):
        raise ValueError(f'Los números tienen que estar entre 1 y {n}.')
    return sorted(x - 1 for x in sel)


def elegir_varios(pregunta, columnas, filas, marcadas=None):
    """Lista para marcar varias filas (por ejemplo, sociedades). Devuelve los índices (desde 0) elegidos.
    marcadas: índices propuestos (None = todas). En la consola se muestra numerada y se escriben los números."""
    n = len(filas)
    marcadas = list(range(n)) if marcadas is None else sorted(marcadas)
    p = puente()
    if p is not None:
        return sorted(p.elegir_varios(pregunta, list(columnas), [list(f) for f in filas], marcadas))
    tabla([''] + list(columnas), [[('• ' if i in marcadas else '  ') + str(i + 1)] + list(f) for i, f in enumerate(filas)])
    defecto = 'todos' if len(marcadas) == n else ','.join(str(i + 1) for i in marcadas) or 'ninguno'
    while True:
        try:
            return leer_numeros(preguntar(f'{pregunta} (números separados por comas, «todos» o «ninguno»)', defecto), n)
        except ValueError as e:
            error(str(e))


# La ventana de elegir carpeta se abre en un proceso aparte: Tk no admite que la use un hilo y la libere otro
# (la pantalla completa hace las preguntas en un hilo de trabajo), y así no queda nada de Tk en el programa.
_DIALOGO_CARPETA = r"""
import sys, tkinter
from tkinter import filedialog
raiz = tkinter.Tk()
try:
    raiz.withdraw()
    raiz.attributes('-topmost', True)
    ruta = filedialog.askdirectory(title=sys.argv[1], initialdir=sys.argv[2], mustexist=False)
finally:
    raiz.destroy()
sys.stdout.buffer.write((ruta or '').encode('utf-8'))
"""


def elegir_carpeta(titulo_ventana, inicial=None):
    """Abre la ventana normal de Windows para elegir carpeta. Devuelve la ruta o None si se cancela o no se puede abrir."""
    if os.environ.get('CONTROLSII_SIN_VENTANAS') or not sys.executable:
        return None
    p = puente()
    if p is not None:
        p.mostrar('Se ha abierto la ventana de Windows para elegir la carpeta. Si no la ves, mira detrás de esta')
    try:
        r = subprocess.run([sys.executable, '-I', '-c', _DIALOGO_CARPETA, titulo_ventana,
                            inicial or os.path.expanduser('~')], capture_output=True, timeout=3600,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        ruta = r.stdout.decode('utf-8', 'replace').strip()
    except Exception:
        return None
    return os.path.normpath(ruta) if ruta else None


def tabla(columnas, filas, justificar=None):
    t = Table(show_header=True, header_style='grey62', box=None, padding=(0, 2), pad_edge=True)
    filas = [[_m(x) for x in f] for f in filas]
    # si no cabe, se acorta con «…» la columna más ancha (nombres, ejemplos), sin bajar de 12; las cortas
    # (importes, fechas, estados) conservan su ancho
    anchos = [max([len(c)] + [f[i].cell_len for f in filas if i < len(f)]) for i, c in enumerate(columnas)]
    disponible = consola.width - 4 * len(anchos) - 1
    while sum(anchos) > disponible and max(anchos) > 12:
        anchos[anchos.index(max(anchos))] -= 1
    for i, c in enumerate(columnas):
        t.add_column(c, justify=(justificar or {}).get(i, 'left'), no_wrap=True, overflow='ellipsis',
                     min_width=anchos[i], max_width=anchos[i])
    for f in filas:
        t.add_row(*f)
    consola.print(t)


def pausa():
    p = puente()
    if p is not None:
        return p.pausa()
    if os.environ.get('CONTROLSII_SIN_PAUSA'):
        return
    try:
        input('\n  Pulsa Intro para continuar…')
    except EOFError:
        pass


def consola_texto(ancho, fichero=None):
    """Consola que escribe texto con colores ANSI en un búfer (para la pantalla completa)."""
    return Console(file=fichero if fichero is not None else io.StringIO(), width=max(int(ancho), 40),
                   force_terminal=True, color_system='truecolor', highlight=False)


@contextlib.contextmanager
def redirigir(c):
    """Lo que este hilo pinte con ui va a la consola c; los demás hilos siguen como estaban."""
    global consola
    if isinstance(consola, _ConsolaPorHilo):
        anterior = consola.fijar(c)
        try:
            yield c
        finally:
            consola.fijar(anterior)
    else:  # consola sustituida a mano (pruebas): cambio global, como antes
        anterior, consola = consola, c
        try:
            yield c
        finally:
            consola = anterior


@contextlib.contextmanager
def capturar(ancho=100):
    """Redirige lo que este hilo pinta con ui a un búfer (para enseñarlo dentro de la pantalla completa).
    Al salir, buf.getvalue() tiene el texto con colores ANSI."""
    c = consola_texto(ancho)
    with redirigir(c):
        yield c.file
