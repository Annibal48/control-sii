"""Lo que la ventana pide a Python (pywebview la expone como window.pywebview.api) y lo que Python le avisa.

La pantalla es HTML; la lógica es la de siempre. Los flujos con preguntas (configurar, comparar, Excel por periodos…)
corren en un hilo con un PuenteWeb: lo que pintan con ui se convierte en HTML y cada pregunta llega a la ventana como
un formulario; la respuesta vuelve por responder(). La descarga avisa de cada paso con cs.evento().
"""
import argparse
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
        self._aviso = 0.0
        self.consola = ui.consola_texto(ancho, _Bufer(self._al_escribir))

    def _cuerpo(self):
        return self.consola.file.getvalue()

    def pagina(self):
        return self._cab_pagina + self._cuerpo()

    def pagina_final(self):
        return self.pagina() if self._cuerpo().strip() else (self._ultima or self.pagina())

    def cabecera(self, pintar):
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
    def preguntar(self, pregunta, defecto):
        return str(self._preguntar({'tipo': 'texto', 'pregunta': pregunta, 'defecto': '' if defecto is None else str(defecto)}))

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


# ------------------------------------------------------------------ datos del Inicio
def _estado_ultima(cfg):
    from controlsii import descarga as D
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


# ------------------------------------------------------------------ la API
class Api:
    """Métodos que la ventana llama. pywebview publica los que no empiezan por «_»."""

    def __init__(self):
        self._ventana = None
        self._cerrada = False
        self._puente = None
        self._descargando = False

    # ---- avisos a la ventana
    def _js(self, funcion, datos):
        if self._ventana is not None and not self._cerrada:
            self._ventana.evaluate_js('%s(%s)' % (funcion, json.dumps(datos, default=str, ensure_ascii=False)))

    def _cerrando(self):
        """Al cerrar la ventana. Con una descarga en marcha no se cierra (devolver False lo impide)."""
        if self._descargando:
            self._js('cs.aviso', 'Hay una descarga en marcha. Espera a que termine para cerrar.')
            return False
        self._cerrada = True
        if self._puente is not None:
            self._puente.cancelado = True
        return True

    # ---- datos
    def inicio(self):
        from controlsii import descarga as D
        from controlsii import extraer as X
        from controlsii import programar as P
        cfg = C.cargar()
        datos = {'version': __version__, 'configurado': cfg is not None, 'descargando': self._descargando}
        if cfg is None:
            return datos
        try:
            ctl = X.control(X.carpeta_consolidado(cfg))
        except X.SinDatos:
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
                      'ultima': ultima, 'anio': date.today().year, 'tiras': tiras(cfg, ctl, res)})
        return datos

    def texto(self, clave):
        """Pantallas de solo lectura, en HTML: sociedades (certificados) o un tema de la ayuda."""
        from controlsii import cli
        if clave == 'sociedades':
            return pintado(lambda: cli.cmd_certificados(None))
        if clave == 'ayuda':
            from controlsii import ayuda
            temas = []
            for titulo, cuerpo in ayuda.temas(C.cargar()):
                if cuerpo is None:
                    continue
                temas.append({'titulo': titulo, 'html': pintado(lambda c=cuerpo: ayuda._cuerpo(c))})
            return temas
        return ''

    def abrir_carpeta(self):
        cfg = C.cargar()
        d = (cfg or {}).get('carpeta_datos') or ''
        if d and os.path.isdir(d) and not os.environ.get('CONTROLSII_SIN_VENTANAS'):
            os.startfile(d)
            return True
        return bool(d and os.path.isdir(d))

    # ---- descarga
    def descargar(self):
        cfg = C.cargar()
        if self._descargando:
            return {'ok': False, 'mensaje': 'Ya hay una descarga en marcha.'}
        if cfg is None or not cfg.get('sociedades'):
            return {'ok': False, 'mensaje': 'Control SII aún no está configurado: elige «Volver a configurar».'}
        if self._puente is not None:
            return {'ok': False, 'mensaje': 'Termina o cancela lo que tienes abierto antes de descargar.'}
        self._descargando = True
        threading.Thread(target=self._descarga, args=(cfg,), daemon=True).start()
        return {'ok': True}

    def _descarga(self, cfg):
        from controlsii import descarga as D
        otras, res = [], None
        try:
            args, env, revisar, profunda = D.preparar(cfg)
            if profunda:
                self._js('cs.evento', {'tipo': 'nota', 'texto': 'Primera descarga del mes: también se repasan los '
                                                                '%d últimos meses cerrados' % revisar})
            _, otras = D.lanzar(args, env, lambda e: self._js('cs.evento', e))
            res = D.cerrar(cfg, profunda)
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
        ok = res is not None and not res.get('error_general')
        self._js('cs.evento', {'tipo': 'fin_descarga', 'ok': ok, 'html': html})

    # ---- flujos con preguntas
    def flujo(self, clave):
        flujos = _flujos()
        if clave not in flujos:
            return {'ok': False, 'mensaje': 'No sé abrir «%s».' % clave}
        if self._puente is not None:
            return {'ok': False, 'mensaje': 'Ya hay algo abierto: termínalo o cancélalo.'}
        if self._descargando:
            return {'ok': False, 'mensaje': 'Espera a que termine la descarga.'}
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

    def cancelar(self):
        p = self._puente
        if p is None:
            return False
        p.cancelado = True
        return True
