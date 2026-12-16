"""Pantallas y preguntas en la consola, pensadas para personas sin conocimientos técnicos."""
import contextlib
import io
import os
import re

from rich.console import Console
from rich.padding import Padding
from rich.prompt import Prompt
from rich.table import Table
from rich.text import Text

consola = Console(highlight=False)

# Estilo de consola: sobrio, como un libro registro. Títulos con una regla fina en lugar de cajas; el azul solo
# en el título de cada pantalla; colores únicamente para estados (verde, ámbar, rojo) en una columna fija de
# marcas (✓ – ⚠ ✗); las líneas largas siguen con sangría, nunca desde la columna 0.
ACENTO = 'bold #5f87af'
REGLA = 'grey35'
MARCAS = {'ok': ('✓', 'green'), 'aviso': ('⚠', 'yellow'), 'error': ('✗', 'red'), 'nada': ('–', 'grey50')}


def _sin_punto(t):
    """Los mensajes cortos (una sola frase) no llevan punto final."""
    t = str(t)
    return t[:-1] if t.endswith('.') and not t.endswith('..') and '. ' not in t else t


def titulo(texto, subtitulo=None):
    consola.print()
    consola.rule(f'[{ACENTO}]{texto}[/]', align='left', style=REGLA)
    if subtitulo:
        consola.print(Padding(Text.from_markup(subtitulo, style='grey62'), (0, 0, 0, 2)))


def paso(n, total, texto):
    consola.print()
    consola.rule(f'[{ACENTO}]Paso {n} de {total}[/] [grey62]· {texto}[/]', align='left', style=REGLA)


def marca(tipo, texto, sangria=2):
    """Una línea con su marca de estado en una columna fija; si no cabe, sigue alineada con el texto."""
    simbolo, color = MARCAS[tipo]
    g = Table.grid(padding=(0, 1))
    g.add_column(width=1, style=color, no_wrap=True)
    g.add_column(ratio=1)
    g.add_row(simbolo, Text.from_markup(_sin_punto(texto)))
    consola.print(Padding(g, (0, 0, 0, sangria)))


def ok(texto):
    marca('ok', texto)


def aviso(texto):
    marca('aviso', texto)


def error(texto):
    marca('error', texto)


def info(texto):
    consola.print(Padding(Text.from_markup(str(texto), style='grey62'), (0, 0, 0, 4)))


def texto(t=''):
    consola.print(Padding(Text.from_markup(str(t)), (0, 0, 0, 2)) if t else '')


def campos(pares, ancho=None):
    """Etiquetas alineadas a la izquierda y valores en una columna, como la cabecera de un libro."""
    g = Table.grid(padding=(0, 3))
    g.add_column(style='grey62', no_wrap=True, width=ancho or max(len(k) for k, _ in pares))
    g.add_column(ratio=1)
    for k, v in pares:
        t = Text.from_markup(str(v))
        t.overflow = 'fold'  # las rutas largas siguen en la línea de abajo, sin «…»
        g.add_row(k, t)
    consola.print(Padding(g, (0, 0, 0, 2)))


def preguntar(pregunta, defecto=None):
    r = Prompt.ask(f'  {pregunta}', default=defecto, show_default=defecto not in (None, ''))
    return (r or '').strip()


def si_no(pregunta, defecto=True):
    while True:
        r = Prompt.ask(f'  {pregunta} [bold]{"[S/n]" if defecto else "[s/N]"}[/]', default='', show_default=False)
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
    consola.print(f'  {pregunta}')
    ancho = len(str(len(opciones)))
    for i, o in enumerate(opciones, 1):
        if grupos and (i - 1) in grupos:
            if i > 1:
                consola.print()
            if grupos[i - 1].strip():
                consola.print(f'    [grey50]{grupos[i - 1]}[/]')
        consola.print(f'    [bold]{i:>{ancho}}[/]  {o}')
    while True:
        r = preguntar('Escribe el número', str(defecto))
        if r.isdigit() and 1 <= int(r) <= len(opciones):
            return int(r) - 1
        error(f'Escribe un número del 1 al {len(opciones)}.')


def elegir_varios(pregunta, n, defecto='todos'):
    """Devuelve los índices (desde 0) elegidos de entre n opciones ya mostradas. Acepta '1,3', '1-3', 'todos' o 'ninguno'."""
    while True:
        r = preguntar(pregunta, defecto).lower()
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
            error('Escribe los números separados por comas (por ejemplo 1,3), «todos» o «ninguno».')
            continue
        if all(1 <= x <= n for x in sel):
            return sorted(x - 1 for x in sel)
        error(f'Los números tienen que estar entre 1 y {n}.')


def elegir_carpeta(titulo_ventana, inicial=None):
    """Abre la ventana normal de Windows para elegir carpeta. Devuelve la ruta o None si se cancela o no se puede abrir."""
    if os.environ.get('CONTROLSII_SIN_VENTANAS'):
        return None
    try:
        import tkinter
        from tkinter import filedialog
        raiz = tkinter.Tk()
        raiz.withdraw()
        raiz.attributes('-topmost', True)
        ruta = filedialog.askdirectory(title=titulo_ventana, initialdir=inicial or os.path.expanduser('~'), mustexist=False)
        raiz.destroy()
        return os.path.normpath(ruta) if ruta else None
    except Exception:
        return None


def tabla(columnas, filas, justificar=None):
    t = Table(show_header=True, header_style='grey62', box=None, padding=(0, 2), pad_edge=True)
    filas = [[str(x) for x in f] for f in filas]
    # la primera columna (nombres) es la que se acorta con «…» si no cabe; las demás conservan su ancho
    anchos = [max([len(c)] + [Text.from_markup(f[i]).cell_len for f in filas if i < len(f)]) for i, c in enumerate(columnas)]
    resto = consola.width - sum(a + 4 for a in anchos[1:]) - 4 - 1
    for i, c in enumerate(columnas):
        t.add_column(c, justify=(justificar or {}).get(i, 'left'), no_wrap=True, overflow='ellipsis',
                     min_width=None if i == 0 else anchos[i], max_width=max(resto, 12) if i == 0 else None)
    for f in filas:
        t.add_row(*[str(x) for x in f])
    consola.print(t)


def pausa():
    if os.environ.get('CONTROLSII_SIN_PAUSA'):
        return
    try:
        input('\n  Pulsa Intro para continuar…')
    except EOFError:
        pass


@contextlib.contextmanager
def capturar(ancho=100):
    """Redirige todo lo que se pinta con ui a un búfer (para enseñarlo dentro de la pantalla completa).
    Al salir, buf.getvalue() tiene el texto con colores ANSI."""
    global consola
    anterior, buf = consola, io.StringIO()
    consola = Console(file=buf, width=max(int(ancho), 40), force_terminal=True, color_system='truecolor', highlight=False)
    try:
        yield buf
    finally:
        consola = anterior
