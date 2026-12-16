"""Pantalla completa de Control SII (Textual): menú fijo a la izquierda y, a la derecha, lo que se elige.

Nada se desplaza hacia abajo: cada opción ocupa su sitio y se actualiza en él. Las opciones que hacen preguntas
(configurar, descarga automática y comparar) se abren un momento en la consola normal y al terminar se vuelve
aquí. Las pantallas reutilizan lo que pinta la consola (módulo ui), capturado y mostrado dentro del panel.
"""
import os
import time
import webbrowser

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, ContentSwitcher, Footer, OptionList, ProgressBar, Static
from textual.widgets.option_list import Option

from controlsii import __version__
from controlsii import config as C
from controlsii import descarga as D
from controlsii import ui

# (id, texto); id None = título de grupo, '-' = separador
MENU = [
    (None, 'Trabajo'),
    ('inicio', 'Inicio'),
    ('descargar', 'Descargar de Hacienda'),
    ('comparar', 'Comparar con mi contabilidad'),
    (None, 'Consultar'),
    ('sociedades', 'Sociedades y certificados'),
    ('carpeta', 'Abrir la carpeta'),
    (None, 'Ajustes'),
    ('programar', 'Descarga automática'),
    ('configurar', 'Volver a configurar'),
    ('ayuda', 'Ayuda'),
    ('-', ''),
    ('salir', 'Salir'),
]
PANELES = {'inicio', 'descargar', 'sociedades', 'ayuda'}  # el resto son acciones


def _texto(fn, ancho):
    """Lo que fn() pinta con ui, como texto con colores para un Static."""
    with ui.capturar(ancho) as buf:
        fn()
    return Text.from_ansi(buf.getvalue().rstrip('\n'))


class ControlSII(App):
    TITLE = 'Control SII'
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { background: #121212; color: #d0d0d0; }
    #menu { width: 34; height: 100%; background: #171717; border-right: vkey #2a2a2a; padding: 1 0; }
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
    """
    BINDINGS = [
        Binding('q', 'salir', 'Salir'),
        Binding('ctrl+q', 'salir', 'Salir', show=False, priority=True),
        Binding('f1', 'ir("ayuda")', 'Ayuda'),
        Binding('f5', 'refrescar', 'Refrescar'),
        Binding('escape', 'menu', 'Menú', show=False),
    ]

    def __init__(self):
        super().__init__()
        self.descargando = False
        self.nombres, self.inicio_soc = {}, {}
        self.n_soc = 0
        self.actual = None
        self.lineas = []

    # ------------------------------------------------------------------ montaje
    def compose(self) -> ComposeResult:
        with Horizontal():
            with Vertical(id='menu'):
                yield Static('Control SII', id='marca')
                yield Static(f'versión {__version__} · solo consulta', id='version')
                yield OptionList(*self._opciones(), id='opciones')
            with Vertical(id='contenido'):
                with ContentSwitcher(initial='inicio', id='paneles'):
                    with VerticalScroll(id='inicio'):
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
                        with VerticalScroll(id='desc-log'):
                            yield Static(id='desc-lineas')
                            yield Static(id='desc-res')
                    with VerticalScroll(id='sociedades'):
                        yield Static(id='soc-lista')
                    with Horizontal(id='ayuda'):
                        yield OptionList(id='temas')
                        with VerticalScroll(id='tema-caja'):
                            yield Static(id='tema')
        yield Footer()

    def _opciones(self):
        for clave, texto in MENU:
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

    # ------------------------------------------------------------------ utilidades
    def _ancho(self):
        return max(self.query_one('#contenido').size.width - 6, 60)

    def _ocultar_barras(self, ocultar):
        for i in ('#total-txt', '#total-bar', '#soc-txt', '#soc-bar'):
            self.query_one(i).display = not ocultar

    def _mostrar(self, panel):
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
        if ev.option.id in PANELES:
            self._mostrar(ev.option.id)

    @on(OptionList.OptionSelected, '#opciones')
    def _elegida(self, ev):
        self.action_ir(ev.option.id)

    def action_ir(self, clave):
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
        elif clave in ('comparar', 'programar', 'configurar'):
            self._en_consola(clave)

    def action_menu(self):
        self.query_one('#opciones', OptionList).focus()

    def action_refrescar(self):
        actual = self.query_one('#paneles', ContentSwitcher).current
        if actual in PANELES and actual != 'descargar':
            self._mostrar(actual)

    def action_salir(self):
        if self.descargando:
            self.notify('Hay una descarga en marcha. Espera a que termine para salir', severity='warning')
            return
        self.exit(0)

    def _en_consola(self, clave):
        """Las opciones con preguntas se hacen en la consola normal; al terminar se vuelve a la pantalla completa."""
        if self.descargando:
            self.notify('Espera a que termine la descarga', severity='warning')
            return
        import argparse

        from controlsii import cli
        orden = {
            'comparar': lambda: cli.cmd_cruzar(argparse.Namespace(programada=False)),
            'programar': lambda: cli.cmd_programar(None),
            'configurar': lambda: cli.cmd_configurar(argparse.Namespace(sin_descarga=True)),
        }[clave]
        with self.suspend():
            os.system('cls' if os.name == 'nt' else 'clear')
            try:
                orden()
            except (KeyboardInterrupt, EOFError):
                ui.texto()
                ui.aviso('Cancelado')
            except Exception as e:  # noqa: BLE001 - que un fallo no cierre la pantalla completa
                ui.error(f'Algo ha fallado: {e}')
            ui.pausa()
        self.action_ir('inicio')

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
        elif actual == 'ayuda' and hasattr(self, '_temas'):
            self._pintar_tema(self.query_one('#temas', OptionList).highlighted or 0)


def ejecutar():
    return ControlSII().run() or 0
