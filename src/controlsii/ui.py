"""Pantallas y preguntas en la consola, pensadas para personas sin conocimientos técnicos."""
import os
import re

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

consola = Console(highlight=False)


def titulo(texto, subtitulo=None):
    consola.print()
    consola.print(Panel(f'[bold]{texto}[/]' + (f'\n[dim]{subtitulo}[/]' if subtitulo else ''),
                        border_style='blue', expand=False, padding=(0, 2)))


def paso(n, total, texto):
    consola.print()
    consola.rule(f'[bold blue]Paso {n} de {total}[/] · {texto}', align='left', style='blue')


def ok(texto):
    consola.print(f'  [green]✓[/] {texto}')


def aviso(texto):
    consola.print(f'  [yellow]⚠[/] {texto}')


def error(texto):
    consola.print(f'  [red]✗[/] {texto}')


def info(texto):
    consola.print(f'    [dim]{texto}[/]')


def texto(t=''):
    consola.print(f'  {t}' if t else '')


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


def elegir(pregunta, opciones, defecto=1):
    """opciones: lista de textos. Devuelve el índice (desde 0) de la elegida."""
    consola.print(f'  {pregunta}')
    for i, o in enumerate(opciones, 1):
        consola.print(f'    [bold]{i}[/]. {o}')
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
    t = Table(show_header=True, header_style='bold', box=None, padding=(0, 2), pad_edge=True)
    for i, c in enumerate(columnas):
        t.add_column(c, justify=(justificar or {}).get(i, 'left'))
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
