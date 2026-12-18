"""Pantalla completa de Control SII (Textual): menú fijo a la izquierda y, a la derecha, lo que se elige.

Nada se desplaza hacia abajo: cada opción ocupa su sitio y se actualiza en él. Los paneles reutilizan lo que
pinta la consola (módulo ui), capturado y mostrado dentro. Las opciones que hacen preguntas (configurar,
descarga automática y comparar) son los mismos flujos que en la consola, corriendo en otro hilo: un Puente
recoge lo que pintan y les contesta cada pregunta con un formulario (campo, botones Sí/No, lista o casillas).
"""
import argparse
import glob
import io
import os
import queue
import time
import webbrowser

from rich.errors import MarkupError
from rich.markup import escape
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.widgets import Button, ContentSwitcher, Footer, Input, OptionList, ProgressBar, SelectionList, Static
from textual.widgets.option_list import Option
from textual.widgets.selection_list import Selection

from controlsii import __version__
from controlsii import cli
from controlsii import config as C
from controlsii import descarga as D
from controlsii import libros as L
from controlsii import programar as P
from controlsii import ui

# (id, texto); id None = título de grupo, '-' = separador
MENU = [
    (None, 'Trabajo'),
    ('inicio', 'Inicio'),
    ('descargar', 'Descargar de Hacienda'),
    ('comparar', 'Comparar con mi contabilidad'),
    ('intragrupo', 'Cruce intragrupo'),
    (None, 'Consultar'),
    ('extraer', 'Excel por periodos'),
    ('sociedades', 'Sociedades y certificados'),
    ('carpeta', 'Abrir la carpeta'),
    (None, 'Ajustes'),
    ('programar', 'Descarga automática'),
    ('configurar', 'Volver a configurar'),
    ('ayuda', 'Ayuda'),
    ('problema', 'Enviar un problema'),
    ('-', ''),
    ('salir', 'Salir'),
]
PANELES = {'inicio', 'descargar', 'sociedades', 'ayuda'}  # el resto son acciones, con una ficha al pasar por ellas
AVISOS = {'siempre': 'siempre', 'incidencias': 'solo si hay algo que revisar', 'nunca': 'nunca'}

# opciones con preguntas: el mismo flujo que en la consola, contestado con formularios
FLUJOS = {
    'comparar': lambda: cli.cmd_cruzar(argparse.Namespace(programada=False)),
    'extraer': lambda: cli.cmd_extraer(argparse.Namespace(desde=None)),
    'intragrupo': lambda: cli.cmd_intragrupo(argparse.Namespace(desde=None)),
    'problema': lambda: cli.cmd_problema(None),
    'programar': lambda: cli.cmd_programar(None),
    'configurar': lambda: cli.cmd_configurar(argparse.Namespace(sin_descarga=True)),
}
PIES = {
    'texto': 'Intro para aceptar · Esc cancela',
    'si_no': 'Intro elige el botón marcado (o pulsa S / N) · Tab cambia de botón · Esc cancela',
    'elegir': '↑ ↓ para moverte · Intro elige · Esc cancela',
    'varios': 'Espacio o clic marca y desmarca · Tab hasta «Aceptar» · Esc cancela',
    'pausa': 'Intro para continuar · Esc cancela',
}
_CANCELAR = object()


def _texto(fn, ancho):
    """Lo que fn() pinta con ui, como texto con colores para un Static."""
    with ui.capturar(ancho) as buf:
        fn()
    return Text.from_ansi(buf.getvalue().rstrip('\n'))


def _marcado(s):
    """Texto con marcado de Rich; si trae corchetes que no son marcado (datos de un fichero), tal cual."""
    try:
        return Text.from_markup(str(s))
    except MarkupError:
        return Text(str(s))


def _ficha(clave, cfg, descargando=False):
    """Lo que hace una opción del menú que no es un panel, con su estado actual: se ve a la derecha al pasar por
    ella. Solo lee la configuración y la carpeta (nada lento: se pinta en cada movimiento del menú)."""
    r = (cfg or {}).get('rutas') or {}
    datos = (cfg or {}).get('carpeta_datos') or ''

    def ruta(x):
        return escape(x) if x else '[grey62](sin configurar)[/]'
    if clave == 'comparar':
        ui.titulo('Comparar con mi contabilidad', 'Cruza lo que Hacienda tiene en el SII con tu libro de IVA')
        ui.texto()
        if cfg is None:
            ui.aviso('Aún no está configurado: elige «Volver a configurar»')
            return
        libros = r.get('libros_contables') or ''
        n = sum(len(L.ficheros_sociedad(os.path.join(libros, s['carpeta']))) for s in cfg['sociedades'])
        n += len(L.ficheros_sociedad(libros)) if libros else 0
        informes = r.get('informes') or os.path.join(datos, C.SUB_INFORMES)
        hechos = sorted(glob.glob(os.path.join(glob.escape(informes), 'Cruce SII-contabilidad *.xlsx')))
        ultimo = os.path.basename(hechos[-1])[23:33] if hechos else ''
        ultimo = f'{ultimo[8:]}/{ultimo[5:7]}/{ultimo[:4]}' if len(ultimo) == 10 else 'ninguno todavía'
        ui.campos([('Libros de IVA', ruta(libros) + f'  [grey62]· {n} fichero{"" if n == 1 else "s"}[/]'),
                   ('Informes', ruta(informes)),
                   ('Último informe', ultimo)])
        ui.texto()
        ui.texto('Te dice qué facturas no se han enviado al SII, cuáles van fuera de plazo y cuáles tienen otro importe.')
        if not n:
            ui.aviso('No hay ningún libro de IVA todavía: exporta el de tu contabilidad (Excel o CSV) a esa carpeta')
        ui.texto()
        ui.info('Intro para empezar. Con un formato nuevo te pregunta qué columna es cada dato. Esc cancela')
    elif clave == 'intragrupo':
        ui.titulo('Cruce intragrupo', 'Lo que cada sociedad emitió a otra del grupo frente a lo que la otra tiene recibido')
        ui.texto()
        if cfg is None or len(cfg['sociedades']) < 2:
            ui.aviso('Necesita al menos dos sociedades configuradas')
            return
        ui.texto('Empareja cada factura emitida de una sociedad a otra con la que la otra tiene recibida en el SII, por '
                 'número (y, si no casa, por fecha e importe). Te dice cuáles cuadran, cuáles tienen otro importe, otra '
                 'fecha u otro número, y cuáles solo están en un lado.')
        ui.texto()
        ui.texto('El Excel lleva la diferencia por pareja de sociedades (útil para las eliminaciones de la '
                 'consolidación) y la lista de facturas para revisar.')
        ui.texto()
        ui.campos([('Sociedades', str(len(cfg['sociedades']))),
                   ('Se guarda en', ruta(r.get('informes') or os.path.join(datos, C.SUB_INFORMES)))])
        ui.texto()
        ui.info('Intro para empezar. Usa lo ya descargado: no consulta a Hacienda. Esc cancela')
    elif clave == 'extraer':
        ui.titulo('Excel por periodos', 'Las facturas del SII que te pidan (una auditoría, una inspección), en un Excel')
        ui.texto()
        if cfg is None:
            ui.aviso('Aún no está configurado: elige «Volver a configurar»')
            return
        ui.texto('Eliges las sociedades, los libros, la fecha por la que filtrar (periodo de liquidación, fecha de '
                 'expedición o de registro en el SII), desde y hasta, y si quieres un cliente o proveedor concreto.')
        ui.texto()
        ui.texto('El Excel lleva una hoja de procedencia: qué se pidió, de qué descarga sale y qué meses pueden faltar.')
        ui.texto()
        ui.campos([('Se guarda en', ruta(r.get('informes') or os.path.join(datos, C.SUB_INFORMES)))])
        ui.texto()
        ui.info('Intro para empezar. Usa lo ya descargado: no consulta a Hacienda. Esc cancela')
    elif clave == 'carpeta':
        ui.titulo('Abrir la carpeta', 'Donde Control SII deja todo lo que descarga y compara')
        ui.texto()
        ui.campos([('Carpeta', ruta(datos)),
                   ('Descargas del SII', ruta(r.get('descargas_aeat'))),
                   ('Libros contables', ruta(r.get('libros_contables'))),
                   ('Informes', ruta(r.get('informes')))])
        ui.texto()
        if datos and os.path.isdir(datos):
            ui.info('Intro la abre en el Explorador de Windows')
        else:
            ui.aviso('La carpeta aún no existe: configura Control SII primero')
    elif clave == 'programar':
        ui.titulo('Descarga automática', 'Que la descarga se haga sola, sin abrir el programa')
        ui.texto()
        if cfg is None:
            ui.aviso('Aún no está configurado: elige «Volver a configurar»')
            return
        ui.campos([('Ahora', P.describir(cfg.get('programacion'))),
                   ('Aviso al terminar', AVISOS.get(cfg.get('aviso'), str(cfg.get('aviso'))))])
        ui.texto()
        ui.texto('Se programa en el Programador de tareas de Windows. El ordenador tiene que estar encendido y con '
                 'tu sesión iniciada; si estaba apagado, se hace al encenderlo.')
        ui.texto()
        ui.info('Intro para cambiarla. Esc cancela sin tocar nada')
    elif clave == 'configurar':
        ui.titulo('Volver a configurar', 'Cambia la carpeta de datos o las sociedades')
        ui.texto()
        if cfg is None:
            ui.aviso('Aún no está configurado')
            ui.texto()
            ui.info('Intro abre el asistente')
            return
        desde = cfg.get('desde') or ''
        ui.campos([('Carpeta', ruta(datos)),
                   ('Sociedades', f'{len(cfg["sociedades"])}  [grey62]· desde {desde[5:]}/{desde[:4]}[/]')])
        ui.texto()
        ui.texto('Repasa los pasos del asistente. Cada pregunta trae tu respuesta actual: Intro la mantiene.')
        ui.texto()
        ui.info('Intro para empezar. Esc cancela: lo que ya estuviera guardado se mantiene')
    elif clave == 'problema':
        from controlsii import problema
        ui.titulo('Enviar un problema', 'Si algo no funciona, prepara un informe y lo abre en tu correo')
        ui.texto()
        ui.texto('Te pide que cuentes qué ha pasado y prepara un informe con la versión, el Windows, el último error '
                 'y el registro de la última descarga. Los NIF, los nombres de las sociedades, los correos y tu usuario '
                 'de Windows van tapados.')
        ui.texto()
        ui.texto('Antes de enviarlo lo ves entero. Se abre en tu correo (Outlook con el informe adjunto) y lo envías '
                 'tú: nada se manda solo.')
        ui.texto()
        ui.campos([('Se envía a', ui.escape(problema.destino(cfg)))])
        ui.texto()
        ui.info('Intro para empezar. Esc cancela')
    elif clave == 'salir':
        ui.titulo('Salir', 'Cierra Control SII')
        ui.texto()
        ui.texto('No se queda nada funcionando. La descarga automática, si la tienes, sigue programada en Windows.')
        ui.texto()
        if descargando:
            ui.aviso('Hay una descarga en marcha: espera a que termine para salir')
        else:
            ui.info('Intro o q para salir')


class Panel(VerticalScroll):
    """Panel de la derecha. Un clic en él no le da el foco: al volver a la ventana con un clic en el contenido, el
    foco seguía en el panel y ↑ ↓ intentaban desplazarlo en vez de mover el menú. Se desplaza con la rueda, o con
    Tab y las flechas."""
    FOCUS_ON_CLICK = False


class Lista(OptionList):
    """Lista que enseña en la barra de abajo cómo moverse por ella."""
    BINDINGS = [
        Binding('down', 'cursor_down', 'Moverse', key_display='↑ ↓'),
        Binding('up', 'cursor_up', 'Moverse', show=False),
    ]


class Menu(Lista):
    BINDINGS = [Binding('enter', 'select', 'Abrir', key_display='Intro')]


class Opciones(Lista):
    BINDINGS = [Binding('enter', 'select', 'Elegir', key_display='Intro')]


class Cancelado(BaseException):
    """El usuario ha cancelado el formulario (Esc, o al cerrar el programa). BaseException para que ningún
    «except Exception» de los flujos lo trague."""


class AvisoFormulario(Message):
    """Del hilo del formulario a la pantalla, sin esperar: qué método llamar y con qué. post_message es seguro entre
    hilos y no se bloquea; si la pantalla ya se está cerrando, devuelve False y el formulario se da por cancelado."""

    def __init__(self, que, *args):
        super().__init__()
        self.que, self.args = que, args


class _Bufer(io.StringIO):
    """Búfer de la página del formulario: avisa al escribir, para enseñar el avance mientras el flujo trabaja."""

    def __init__(self, al_escribir):
        super().__init__()
        self._al_escribir = al_escribir

    def write(self, s):
        n = super().write(s)
        self._al_escribir()
        return n


class Puente:
    """Hace de consola para un flujo con preguntas que corre en otro hilo. Lo que pinta entre una pregunta y la
    siguiente forma una «página»; el último título (o paso) encabeza las páginas siguientes. Cada pregunta se
    enseña en la pantalla completa y el hilo espera la respuesta en una cola."""

    def __init__(self, app, ancho):
        self.app = app
        self.ancho = ancho
        self.respuestas = queue.Queue()
        self.cancelado = False
        self.esperando = False
        self.tipo = None
        self._cab = ''         # último título: encabeza las páginas siguientes
        self._cab_pagina = ''  # títulos de esta página llegados antes de cualquier texto
        self._ultima = ''      # última página enseñada con una pregunta
        self._aviso = 0.0
        self.consola = ui.consola_texto(ancho, _Bufer(self._al_escribir))

    # ---- página
    def _cuerpo(self):
        return self.consola.file.getvalue()

    def pagina(self):
        return self._cab_pagina + self._cuerpo()

    def pagina_final(self):
        """Al terminar: lo pintado tras la última respuesta o, si no hay nada (p. ej. tras «¿Abro el informe?»),
        la última página, que tiene el resultado."""
        return self.pagina() if self._cuerpo().strip() else (self._ultima or self.pagina())

    def cabecera(self, pintar, titulo=None):
        c = ui.consola_texto(self.ancho)
        pintar(c)
        self._cab = c.file.getvalue()
        if self._cuerpo().strip():
            pintar(self.consola)  # ya hay texto en la página: el título va en su sitio
        else:
            self._cab_pagina += self._cab

    def _nueva_pagina(self):
        f = self.consola.file
        f.seek(0)
        f.truncate()
        self._cab_pagina = self._cab

    def _avisar(self, que, *args):
        try:
            entregado = self.app.post_message(AvisoFormulario(que, *args))
        except RuntimeError:  # el bucle de la pantalla ya está cerrado
            entregado = False
        if not entregado:
            raise Cancelado

    def _al_escribir(self):
        ahora = time.monotonic()
        if ahora - self._aviso > 0.3:
            self._aviso = ahora
            self._avisar('_form_trabajando', self.pagina(), None)

    def _esperar_respuesta(self):
        # Nunca se espera sin límite: si la pantalla se cierra (o falla) con una pregunta abierta, el hilo termina
        # enseguida y el programa puede cerrarse (Python espera a estos hilos al salir).
        while True:
            try:
                return self.respuestas.get(timeout=0.25)
            except queue.Empty:
                if self.cancelado or not self.app.is_running:
                    raise Cancelado from None

    def _preguntar(self, spec):
        if self.cancelado:
            raise Cancelado
        self._ultima = self.pagina()
        self.tipo = spec['tipo']
        self.esperando = True
        self._avisar('_form_pregunta', self._ultima, spec)
        r = self._esperar_respuesta()
        self.esperando = False
        if r is _CANCELAR or self.cancelado:
            raise Cancelado
        self._nueva_pagina()
        return r

    # ---- lo que llama ui
    def preguntar(self, pregunta, defecto, largo=False):  # largo: en la pantalla de consola, una línea basta
        return self._preguntar({'tipo': 'texto', 'pregunta': pregunta, 'defecto': '' if defecto is None else str(defecto)})

    def si_no(self, pregunta, defecto):
        return self._preguntar({'tipo': 'si_no', 'pregunta': pregunta, 'defecto': bool(defecto)})

    def elegir(self, pregunta, opciones, defecto, grupos):
        defecto = max(0, min(int(defecto), len(opciones) - 1))
        return self._preguntar({'tipo': 'elegir', 'pregunta': pregunta, 'opciones': opciones, 'defecto': defecto,
                                'grupos': grupos or {}})

    def elegir_varios(self, pregunta, columnas, filas, marcadas):
        return self._preguntar({'tipo': 'varios', 'pregunta': pregunta, 'columnas': columnas, 'filas': filas,
                                'marcadas': marcadas})

    def pausa(self):
        self._preguntar({'tipo': 'pausa', 'pregunta': ''})

    def mostrar(self, nota):
        """Enseña la página tal como va, con una nota (p. ej. mientras está abierta la ventana de elegir carpeta)."""
        if self.cancelado:
            raise Cancelado
        self._avisar('_form_trabajando', self.pagina(), nota)


def _filas_alineadas(columnas, filas, ancho):
    """Cabecera y filas de celdas (con marcado) como líneas con las columnas alineadas. Si no caben en ancho,
    se acorta la columna más ancha (con «…»), como en la tabla de la consola."""
    celdas = [[_marcado(c) for c in f] for f in [columnas] + filas]
    n = max((len(f) for f in celdas), default=0)
    anchos = [max([0] + [f[i].cell_len for f in celdas if i < len(f)]) for i in range(n)]
    while sum(anchos) + 3 * (n - 1) > ancho and max(anchos, default=0) > 12:
        anchos[anchos.index(max(anchos))] -= 1
    lineas = []
    for f in celdas:
        t = Text()
        for i, c in enumerate(f):
            if i:
                t.append('   ')
            c = c.copy()
            c.truncate(anchos[i], overflow='ellipsis', pad=i < len(f) - 1)
            t.append_text(c)
        lineas.append(t)
    lineas[0].stylize('#8a8a8a')
    return lineas[0], lineas[1:]


class ControlSII(App):
    TITLE = 'Control SII'
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { background: #121212; color: #d0d0d0; }
    #menu { width: 36; height: 100%; background: #171717; border-right: vkey #2a2a2a; padding: 1 0; }
    #marca { padding: 0 2 1 2; color: #8fa9c4; text-style: bold; }
    #version { padding: 0 2 1 2; color: #6c6c6c; }
    #opciones { border: none; background: #171717; padding: 0 1; height: 1fr; }
    #opciones:focus { border: none; }
    #opciones > .option-list--option-highlighted { background: #26313d; color: #f0f0f0; text-style: none; }
    #opciones:focus > .option-list--option-highlighted { background: #2f4256; }
    #opciones > .option-list--option-disabled { color: #6c6c6c; }
    #opciones > .option-list--separator { color: #2a2a2a; }
    #contenido { padding: 1 3; height: 100%; }
    #paneles { height: 1fr; }
    #paneles > * { height: 1fr; }
    .nota { color: #8a8a8a; padding: 0 0 1 0; }
    #barra-desc { height: auto; padding: 0 0 1 0; }
    #desc-ir { min-width: 22; margin-right: 2; }
    .etiqueta { height: 1; margin-top: 1; }
    ProgressBar { height: 1; }
    ProgressBar Bar { width: 50; }
    ProgressBar Bar > .bar--bar { color: #5f87af; background: #2a2a2a; }
    ProgressBar Bar > .bar--complete { color: #5f9a6e; }
    ProgressBar Bar > .bar--indeterminate { color: #5f87af; background: #2a2a2a; }
    #desc-log { margin-top: 1; height: 1fr; scrollbar-size-vertical: 1; }
    #desc-res { margin-top: 1; }
    #ayuda { layout: horizontal; }
    #temas { width: 36; border: none; background: #121212; }
    #temas > .option-list--option-highlighted { background: #26313d; text-style: none; }
    #tema-caja { padding: 0 0 0 2; border-left: vkey #2a2a2a; }
    Button { border: none; height: 1; background: #2f4256; color: #f0f0f0; }
    Button:hover { background: #3a5169; }
    Button:focus { text-style: bold; background: #3a5169; }
    Button.-disabled, Button:disabled { background: #2a2a2a; color: #6c6c6c; }
    Footer { background: #171717; }
    #form-pregunta { margin-top: 1; text-style: bold; color: #e6e6e6; }
    #form-respuesta { height: auto; margin-top: 1; }
    #form-respuesta Input { width: 72; border: tall #3a3a3a; background: #1b1b1b; }
    #form-respuesta Input:focus { border: tall #5f87af; }
    #form-respuesta OptionList, #form-respuesta SelectionList { height: auto; max-height: 18; border: none;
        background: #171717; padding: 0 1; }
    #form-respuesta OptionList > .option-list--option-highlighted { background: #26313d; color: #f0f0f0;
        text-style: none; }
    #form-respuesta OptionList:focus > .option-list--option-highlighted { background: #2f4256; }
    .botones { height: auto; margin-top: 1; }
    .botones Button { margin-right: 2; min-width: 12; }
    .botones.solos { margin-top: 0; }
    #form-pie { margin-top: 1; }
    .r-cabecera { padding: 0 0 0 5; }
    """
    BINDINGS = [
        Binding('down', 'mover(1)', 'Menú', key_display='↑ ↓'),
        Binding('up', 'mover(-1)', 'Menú', show=False),
        Binding('q', 'salir', 'Salir'),
        Binding('ctrl+q', 'salir', 'Salir', show=False, priority=True),
        Binding('f1', 'ir("ayuda")', 'Ayuda'),
        Binding('f5', 'refrescar', 'Refrescar'),
        Binding('escape', 'menu', 'Menú', show=False),
        Binding('s', 'si_no(True)', 'Sí', show=False),
        Binding('n', 'si_no(False)', 'No', show=False),
    ]

    def __init__(self):
        super().__init__()
        self.descargando = False
        self.nombres, self.inicio_soc = {}, {}
        self.n_soc = 0
        self.actual = None
        self.lineas = []
        self.formulario = None  # Puente del formulario abierto
        self._accion = 'comparar'  # la ficha que enseña el panel «accion»

    # ------------------------------------------------------------------ montaje
    def compose(self) -> ComposeResult:
        with Horizontal():
            with Vertical(id='menu'):
                yield Static('Control SII', id='marca')
                yield Static(f'versión {__version__} · solo consulta', id='version')
                yield Menu(*self._opciones(), id='opciones')
            with Vertical(id='contenido'):
                with ContentSwitcher(initial='inicio', id='paneles'):
                    with Panel(id='inicio'):
                        yield Static(id='inicio-txt')
                    with Vertical(id='descargar'):
                        yield Static(id='desc-cab')
                        with Horizontal(id='barra-desc'):
                            yield Button('Descargar ahora', id='desc-ir')
                            yield Static('', id='desc-estado', classes='nota')
                        yield Static('', id='total-txt', classes='etiqueta')
                        yield ProgressBar(id='total-bar', show_eta=False)
                        yield Static('', id='soc-txt', classes='etiqueta')
                        yield ProgressBar(id='soc-bar', show_eta=False, show_percentage=False)
                        with Panel(id='desc-log'):
                            yield Static(id='desc-lineas')
                            yield Static(id='desc-res')
                    with Panel(id='sociedades'):
                        yield Static(id='soc-lista')
                    with Panel(id='accion'):
                        yield Static(id='accion-txt')
                    with Horizontal(id='ayuda'):
                        yield Lista(id='temas')
                        with Panel(id='tema-caja'):
                            yield Static(id='tema')
                    with Panel(id='formulario'):
                        yield Static(id='form-texto')
                        yield Static('', id='form-pregunta')
                        yield Vertical(id='form-respuesta')
                        yield Static('', id='form-pie', classes='nota')
        yield Footer()

    def _opciones(self):
        from controlsii import equipo
        ocultas = {'descargar', 'comparar', 'programar'} if equipo.es_consulta(C.cargar()) else set()  # las hace el otro
        for clave, texto in MENU:
            if clave in ocultas:
                continue
            if clave is None:
                yield Option(Text(texto, style='#6c6c6c'), disabled=True)
            elif clave == '-':
                yield None
            else:
                yield Option('  ' + texto, id=clave)

    def on_mount(self):
        self.theme = 'textual-dark'
        self._ocultar_barras(True)
        self.query_one('#desc-cab', Static).update(Text.from_markup(
            '[bold #8fa9c4]Descarga de Hacienda (SII)[/]\n[#8a8a8a]Solo consulta: no se envía ni se modifica nada '
            'en la AEAT. Se descarga lo que falte de cada sociedad configurada.[/]\n'))
        opciones = self.query_one('#opciones', OptionList)
        opciones.highlighted = 1
        opciones.focus()
        self.call_after_refresh(self._pintar_inicio)
        if C.cargar() is None:  # primera vez: directamente al asistente
            self.call_after_refresh(self._abrir_formulario, 'configurar')

    # ------------------------------------------------------------------ utilidades
    def _ancho(self):
        return max(self.query_one('#contenido').size.width - 6, 60)

    def _ocultar_barras(self, ocultar):
        for i in ('#total-txt', '#total-bar', '#soc-txt', '#soc-bar'):
            self.query_one(i).display = not ocultar

    def _mostrar(self, panel):
        if not self.is_running:
            return  # un aviso del menú que llega con la pantalla ya cerrándose
        if panel not in PANELES:  # una acción: su ficha
            self.query_one('#accion-txt', Static).update(
                _texto(lambda: _ficha(panel, C.cargar(), self.descargando), self._ancho()))
            self._accion = panel
            panel = 'accion'
        self.query_one('#paneles', ContentSwitcher).current = panel
        if panel == 'inicio':
            self._pintar_inicio()
        elif panel == 'sociedades':
            self._pintar_sociedades()
        elif panel == 'ayuda':
            self._pintar_temas()

    def _pintar_inicio(self):
        from controlsii import cli

        def pintar():
            if C.cargar() is None:
                ui.titulo('Control SII', f'Libros del SII de tus sociedades · versión {__version__}')
                ui.texto()
                ui.aviso('Aún no está configurado: elige «Volver a configurar» en el menú de la izquierda')
                return
            cli.cmd_estado(None)
            ui.texto()
            ui.info('Elige en el menú de la izquierda: ↑ ↓ para moverte e Intro para abrir (también con el ratón)')
            if self.descargando:
                ui.texto()
                ui.aviso('Hay una descarga en marcha: la ves en «Descargar de Hacienda»')
        self.query_one('#inicio-txt', Static).update(_texto(pintar, self._ancho()))

    # ------------------------------------------------------------------ menú
    @on(OptionList.OptionHighlighted, '#opciones')
    def _resaltada(self, ev):
        if self.formulario is None and ev.option.id is not None:
            self._mostrar(ev.option.id)

    @on(OptionList.OptionSelected, '#opciones')
    def _elegida(self, ev):
        self.action_ir(ev.option.id)

    def action_ir(self, clave):
        if self.formulario is not None:
            self.notify('Termina el formulario o pulsa Esc para cancelarlo', severity='warning')
            return
        if clave in PANELES:
            opciones = self.query_one('#opciones', OptionList)
            idx = opciones.get_option_index(clave)
            if opciones.highlighted != idx:
                opciones.highlighted = idx
            self._mostrar(clave)
            if clave == 'descargar' and not self.descargando:
                self.query_one('#desc-ir', Button).focus()
            elif clave == 'ayuda':
                self.query_one('#temas', OptionList).focus()
        elif clave == 'carpeta':
            cfg = C.cargar()
            if cfg and os.path.isdir(cfg['carpeta_datos']):
                os.startfile(cfg['carpeta_datos'])
                self.notify('Abierta en el Explorador de Windows', timeout=3)
            else:
                self.notify('La carpeta aún no existe: configura Control SII primero', severity='warning')
        elif clave == 'salir':
            self.action_salir()
        elif clave in FLUJOS:
            self._abrir_formulario(clave)

    def action_menu(self):
        if self.formulario is not None:
            self._form_cancelar()
            return
        self.query_one('#opciones', OptionList).focus()

    def action_mover(self, paso):
        """↑ ↓ cuando el foco no está en una lista (un botón, o nada): vuelve al menú y se mueve en él."""
        if self.formulario is not None:
            return
        opciones = self.query_one('#opciones', OptionList)
        opciones.focus()
        opciones.action_cursor_down() if paso > 0 else opciones.action_cursor_up()

    def check_action(self, action, parameters):
        if action == 'mover' and self.formulario is not None:
            return False  # con un formulario abierto las flechas son suyas: no se anuncian
        return True

    def action_refrescar(self):
        actual = self.query_one('#paneles', ContentSwitcher).current
        if actual == 'accion':
            self._mostrar(self._accion)
        elif actual in PANELES and actual != 'descargar':
            self._mostrar(actual)

    def action_salir(self):
        if self.formulario is not None:
            self.notify('Pulsa Esc para cancelar el formulario antes de salir', severity='warning')
            return
        if self.descargando:
            self.notify('Hay una descarga en marcha. Espera a que termine para salir', severity='warning')
            return
        self.exit(0)

    def exit(self, *args, **kwargs):
        p = self.formulario
        if p is not None:  # que el hilo del formulario no se quede esperando una respuesta
            p.cancelado = True
            p.respuestas.put(_CANCELAR)
        return super().exit(*args, **kwargs)

    # ------------------------------------------------------------------ formularios
    def _abrir_formulario(self, clave):
        if self.formulario is not None:
            return
        if self.descargando:
            self.notify('Espera a que termine la descarga', severity='warning')
            return
        self.query_one('#paneles', ContentSwitcher).current = 'formulario'
        opciones = self.query_one('#opciones', OptionList)
        # el menú marca la opción abierta, sin avisar de «opción marcada»: ese aviso puede llegar con el formulario
        # ya terminado y pondría la ficha de la opción encima de su página final
        with opciones.prevent(OptionList.OptionHighlighted):
            opciones.highlighted = opciones.get_option_index(clave)
        opciones.disabled = True
        self.formulario = Puente(self, max(self.query_one('#contenido').size.width - 9, 60))
        self._form_trabajando('', None)
        self._correr_formulario(clave, self.formulario)

    @work(thread=True, group='formulario')
    def _correr_formulario(self, clave, p):
        estado = 'ok'
        with ui.con_puente(p):
            try:
                FLUJOS[clave]()
            except Cancelado:
                estado = 'cancelado'
            except Exception as e:  # noqa: BLE001 - que un fallo no cierre la pantalla completa
                estado = 'error'
                from controlsii import problema
                problema.registrar_error(e)
                try:
                    ui.error(f'Algo ha fallado: {e}')
                    ui.info('Puedes avisar con «Enviar un problema», en el menú: el detalle va en el informe.')
                except Cancelado:
                    pass
        try:
            self.post_message(AvisoFormulario('_fin_formulario', clave, p.pagina_final(), estado))
        except RuntimeError:  # la aplicación ya se ha cerrado
            pass

    @on(AvisoFormulario)
    def _aviso_formulario(self, m):
        getattr(self, m.que)(*m.args)

    def _form_poner(self, pagina, pregunta, pie):
        self.query_one('#form-texto', Static).update(Text.from_ansi((pagina or '').rstrip('\n')))
        preg = self.query_one('#form-pregunta', Static)
        preg.update(_marcado(pregunta) if pregunta else '')
        preg.display = bool(pregunta)
        self.query_one('#form-pie', Static).update(pie or '')
        self.query_one('#form-respuesta', Vertical).remove_children()

    def _form_trabajando(self, pagina, nota):
        if self.formulario is None:
            return
        self._form_poner(pagina, '', nota or 'Un momento…')

    def _form_pregunta(self, pagina, spec):
        if self.formulario is None:
            return
        tipo = spec['tipo']
        self._form_poner(pagina, spec.get('pregunta'), PIES[tipo])
        caja = self.query_one('#form-respuesta', Vertical)
        if tipo == 'texto':
            foco = Input(value=spec['defecto'], classes='r-texto')
            caja.mount(foco)
        elif tipo == 'si_no':
            si, no = Button('Sí', classes='r-si'), Button('No', classes='r-no')
            caja.mount(Horizontal(si, no, classes='botones solos'))
            foco = si if spec['defecto'] else no
        elif tipo == 'elegir':
            opciones = []
            for i, o in enumerate(spec['opciones']):
                g = spec['grupos'].get(i)
                if g is not None and g.strip():
                    opciones.append(Option(Text(g, style='#6c6c6c'), disabled=True))
                elif g is not None and i:
                    opciones.append(None)
                opciones.append(Option(_marcado(o), id=f'o{i}'))
            foco = Opciones(*opciones, classes='r-opciones')
            caja.mount(foco)
        elif tipo == 'varios':
            # casilla «▐X▌ » (4) y márgenes de la lista (1 + 1 + barra de desplazamiento)
            cab, lineas = _filas_alineadas(spec['columnas'], spec['filas'], caja.size.width - 8)
            foco = SelectionList(*[Selection(t, i, i in spec['marcadas']) for i, t in enumerate(lineas)],
                                 classes='r-varios')
            caja.mount(Static(cab, classes='r-cabecera'))
            caja.mount(foco)
            caja.mount(Horizontal(Button('Aceptar', classes='r-aceptar'), Button('Marcar todas', classes='r-todas'),
                                  Button('Ninguna', classes='r-ninguna'), classes='botones'))
        else:  # pausa
            foco = Button('Continuar', classes='r-continuar')
            caja.mount(Horizontal(foco, classes='botones solos'))
        self.call_after_refresh(self._enfocar, foco, spec)

    def _enfocar(self, control, spec):
        if self.formulario is None or not control.is_attached:
            return
        if spec['tipo'] == 'elegir':
            control.highlighted = control.get_option_index(f'o{spec["defecto"]}')
        control.focus()
        control.scroll_visible(animate=False)

    def _responder(self, valor):
        p = self.formulario
        if p is None or not p.esperando:
            return
        p.esperando = False
        self.query_one('#form-respuesta', Vertical).remove_children()
        self.query_one('#form-pregunta', Static).display = False
        self.query_one('#form-pie', Static).update('Un momento…')
        p.respuestas.put(valor)

    def _form_cancelar(self):
        p = self.formulario
        if p is None or p.cancelado:
            return
        p.cancelado = True
        p.respuestas.put(_CANCELAR)
        self.query_one('#form-respuesta', Vertical).remove_children()
        self.query_one('#form-pie', Static).update('Cancelando…')

    def _fin_formulario(self, clave, pagina, estado):
        self.formulario = None
        self.query_one('#opciones', OptionList).disabled = False
        nota = {'cancelado': 'Cancelado. Lo que ya estuviera guardado se mantiene',
                'error': 'No se ha podido terminar: mira el mensaje de arriba'}.get(estado, '')
        self._form_poner(pagina, '', nota)
        volver = Button('Volver al inicio', classes='r-volver')
        botones = [volver]
        cfg = C.cargar()
        if clave == 'configurar' and estado == 'ok' and cfg and cfg['sociedades']:
            botones.append(Button('Descargar ahora', classes='r-descargar'))
        self.query_one('#form-respuesta', Vertical).mount(Horizontal(*botones, classes='botones solos'))
        self.call_after_refresh(volver.focus)

    @on(Input.Submitted, '.r-texto')
    def _r_texto(self, ev):
        self._responder(ev.value)

    @on(Button.Pressed, '.r-si')
    def _r_si(self):
        self._responder(True)

    @on(Button.Pressed, '.r-no')
    def _r_no(self):
        self._responder(False)

    def action_si_no(self, valor):
        if self.formulario is not None and self.formulario.esperando and self.formulario.tipo == 'si_no':
            self._responder(bool(valor))

    @on(OptionList.OptionSelected, '.r-opciones')
    def _r_opcion(self, ev):
        ev.stop()
        self._responder(int(ev.option.id[1:]))

    @on(Button.Pressed, '.r-aceptar')
    def _r_aceptar(self):
        self._responder(sorted(self.query_one('.r-varios', SelectionList).selected))

    @on(Button.Pressed, '.r-todas')
    def _r_todas(self):
        self.query_one('.r-varios', SelectionList).select_all()

    @on(Button.Pressed, '.r-ninguna')
    def _r_ninguna(self):
        self.query_one('.r-varios', SelectionList).deselect_all()

    @on(Button.Pressed, '.r-continuar')
    def _r_continuar(self):
        self._responder(None)

    @on(Button.Pressed, '.r-volver')
    def _r_volver(self):
        self.action_ir('inicio')
        self.query_one('#opciones', OptionList).focus()

    @on(Button.Pressed, '.r-descargar')
    def _r_descargar(self):
        self.action_ir('descargar')
        self.query_one('#opciones', OptionList).focus()
        self._pulsar_descargar()

    # ------------------------------------------------------------------ descarga
    @on(Button.Pressed, '#desc-ir')
    def _pulsar_descargar(self):
        if self.descargando:
            return
        cfg = C.cargar()
        if cfg is None:
            self.notify('Control SII aún no está configurado: elige «Volver a configurar»', severity='error')
            return
        if not cfg['sociedades']:
            self.notify('No hay ninguna sociedad configurada', severity='error')
            return
        self.descargando = True
        self.query_one('#desc-ir', Button).disabled = True
        self.query_one('#desc-estado', Static).update('descargando… no cierres esta ventana')
        self.lineas = []
        self.query_one('#desc-lineas', Static).update('')
        self.query_one('#desc-res', Static).update('')
        self.nombres, self.inicio_soc, self.n_soc = {}, {}, 0
        tot = self.query_one('#total-bar', ProgressBar)
        tot.update(total=None, progress=0)
        self.query_one('#total-txt', Static).update('Total')
        self.query_one('#soc-txt', Static).update('Preparando…')
        self.query_one('#soc-bar', ProgressBar).update(total=None, progress=0)
        self._ocultar_barras(False)
        self._descargar(cfg)

    @work(thread=True, exclusive=True, group='descarga')
    def _descargar(self, cfg):
        cod, otras, res = 1, [], None
        try:
            args, env, revisar, profunda = D.preparar(cfg)
            if profunda:
                self.call_from_thread(self._log, f'[#8a8a8a]Primera descarga del mes: también se repasan los {revisar} '
                                                 f'últimos meses cerrados[/]')
            cod, otras = D.lanzar(args, env, lambda e: self.call_from_thread(self._evento, e))
            res = D.cerrar(cfg, profunda)
        except Exception as e:  # noqa: BLE001
            from controlsii import problema
            problema.registrar_error(e)
            otras = [f'No se ha podido lanzar la descarga: {e}']
        self.call_from_thread(self._fin_descarga, cfg, res, otras)

    def _log(self, markup):
        self.lineas.append(markup)
        self.query_one('#desc-lineas', Static).update(Text.from_markup('\n'.join(self.lineas)))
        self.query_one('#desc-log', VerticalScroll).scroll_end(animate=False)

    def _evento(self, e):
        t = e.get('tipo')
        tot = self.query_one('#total-bar', ProgressBar)
        soc = self.query_one('#soc-bar', ProgressBar)
        soc_txt = self.query_one('#soc-txt', Static)
        if t == 'inicio':
            self.n_soc = int(e.get('sociedades') or 0)
            tot.update(total=max(self.n_soc, 1), progress=0)
            self.query_one('#total-txt', Static).update(f'Total · 0 de {self.n_soc} sociedades')
        elif t == 'espera':
            self._log(D.texto_espera(e))
        elif t == 'sociedad':
            nif = e.get('nif')
            self.nombres[nif] = e.get('nombre') or nif
            self.inicio_soc[nif] = time.time()
            self.actual = nif
            soc.update(total=None, progress=0)
            soc_txt.update(Text.from_markup(f'{e.get("i")}/{e.get("n")}  {self.nombres[nif]}'))
        elif t in ('fase', 'paso'):
            cab = self.nombres.get(self.actual, '')
            if t == 'paso':
                soc.update(total=e.get('total') or None, progress=e.get('hecho') or 0)
            else:
                soc.update(total=None, progress=0)
            soc_txt.update(Text.from_markup(f'{cab}  [#8a8a8a]· {D.texto_fase(e)}[/]'))
        elif t == 'fin_sociedad':
            nif = e.get('nif')
            self._log(D.linea_fin(e, self.nombres.get(nif, nif), time.time() - self.inicio_soc.get(nif, time.time())))
            tot.advance(1)
            self.query_one('#total-txt', Static).update(f'Total · {int(tot.progress)} de {self.n_soc} sociedades')
            soc_txt.update('')
            soc.update(total=None, progress=0)
        elif t == 'consolidado':
            soc_txt.update(Text.from_markup('Excel consolidado  [#8a8a8a]· juntando todas las sociedades[/]'))
            soc.update(total=None, progress=0)

    def _fin_descarga(self, cfg, res, otras):
        self.descargando = False
        self._ocultar_barras(True)
        def pintar():
            for t in otras[-15:]:
                ui.info(t)
            D.resumen(res, cfg)
        caja = self.query_one('#desc-log', VerticalScroll)
        self.query_one('#desc-res', Static).update(_texto(pintar, max(caja.scrollable_content_region.width - 2, 60)))
        caja.scroll_end(animate=False)
        self.query_one('#desc-ir', Button).disabled = False
        self.query_one('#desc-estado', Static).update('terminada · puedes volver a lanzarla cuando quieras')
        ok = res is not None and not res.get('error_general')
        self.notify('Descarga terminada' if ok else 'La descarga ha terminado con problemas: mira el resultado',
                    severity='information' if ok else 'warning', timeout=6)

    # ------------------------------------------------------------------ sociedades
    def _pintar_sociedades(self):
        caja = self.query_one('#soc-lista', Static)
        caja.update(Text.from_markup('[bold #8fa9c4]Sociedades y certificados[/]\n\n[#8a8a8a]Buscando los certificados '
                                     'instalados en Windows…[/]'))
        self._cargar_sociedades(self._ancho())

    @work(thread=True, exclusive=True, group='sociedades')
    def _cargar_sociedades(self, ancho):
        from controlsii import cli
        try:
            txt = _texto(lambda: cli.cmd_certificados(None), ancho)
        except Exception as e:  # noqa: BLE001
            txt = Text(f'No he podido leer los certificados: {e}')
        self.call_from_thread(self.query_one('#soc-lista', Static).update, txt)

    # ------------------------------------------------------------------ ayuda
    def _pintar_temas(self):
        from controlsii import ayuda
        self._temas = ayuda.temas(C.cargar())
        temas = self.query_one('#temas', OptionList)
        temas.clear_options()
        temas.add_options([Option(t, id=str(i)) for i, (t, _) in enumerate(self._temas)])
        temas.highlighted = 0
        self._pintar_tema(0)

    def _pintar_tema(self, i):
        from controlsii import ayuda
        titulo, cuerpo = self._temas[i]
        if cuerpo is None:
            txt = Text.from_markup(f'[bold #8fa9c4]{titulo}[/]\n\nPulsa Intro para abrir la guía en el navegador:\n'
                                   f'{ayuda.GUIA}')
        else:
            def pintar():
                ui.titulo(titulo)
                ui.consola.print()
                ayuda._cuerpo(cuerpo)
            txt = _texto(pintar, self.query_one('#tema-caja').size.width - 3)
        self.query_one('#tema', Static).update(txt)

    @on(OptionList.OptionHighlighted, '#temas')
    def _tema_resaltado(self, ev):
        if ev.option.id is not None and hasattr(self, '_temas'):
            self._pintar_tema(int(ev.option.id))

    @on(OptionList.OptionSelected, '#temas')
    def _tema_elegido(self, ev):
        from controlsii import ayuda
        if self._temas[int(ev.option.id)][1] is None:
            webbrowser.open(ayuda.GUIA)
            self.notify('Abierta en el navegador', timeout=3)

    def on_resize(self, _):
        actual = self.query_one('#paneles', ContentSwitcher).current if self.is_mounted else None
        if actual == 'inicio':
            self._pintar_inicio()
        elif actual == 'accion':
            self._mostrar(self._accion)
        elif actual == 'ayuda' and hasattr(self, '_temas'):
            self._pintar_tema(self.query_one('#temas', OptionList).highlighted or 0)


def ejecutar():
    app = ControlSII()
    try:
        return app.run() or 0
    finally:
        if app.formulario is not None:  # que ningún hilo se quede esperando una respuesta
            app.formulario.cancelado = True
            app.formulario.respuestas.put(_CANCELAR)
