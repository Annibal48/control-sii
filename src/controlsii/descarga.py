"""Descarga de la AEAT: lanza el motor (motor/descargar.ps1) y resume el resultado."""
import json
import os
import subprocess
import sys
from datetime import date

from controlsii import config as C
from controlsii import ui
from controlsii.sistema import POWERSHELL, TASKKILL

MOTOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'motor')

FASES = {'censo': 'comprobando que está en el SII', 'guardando': 'guardando los ficheros'}


def _dur(seg):
    seg = int(seg)
    return f'{seg // 60} min {seg % 60:02d} s' if seg >= 60 else f'{seg} s'


class Progreso:
    """Pinta el avance de la descarga a partir de los eventos '@@{json}' que escribe descargar.ps1 -Eventos:
    una barra para la sociedad en curso, otra para el total, y una línea fija por cada sociedad terminada."""

    def __init__(self, consola):
        from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
        self.c = consola
        self.p = Progress(SpinnerColumn(style='#5f87af'), TextColumn('{task.description}', markup=True),
                          BarColumn(bar_width=30, style='grey23', complete_style='#5f87af', finished_style='green'),
                          TextColumn('{task.fields[detalle]}', markup=True), TimeElapsedColumn(),
                          console=consola, transient=True)
        self.total = self.soc = None
        self.nombres, self.inicio = {}, {}
        self.n = 0

    def __enter__(self):
        self.p.__enter__()
        return self

    def __exit__(self, *a):
        self.p.__exit__(*a)

    def evento(self, e):
        import time
        t = e.get('tipo')
        if t == 'inicio':
            self.n = int(e.get('sociedades') or 0)
            self.total = self.p.add_task('[bold]Total[/]', total=max(self.n, 1), detalle=f'0 de {self.n} sociedades')
        elif t == 'espera':
            self.c.print('  ' + texto_espera(e))
        elif t == 'sociedad':
            nif = e.get('nif')
            self.nombres[nif] = e.get('nombre') or nif
            self.inicio[nif] = time.time()
            nombre = self.nombres[nif][:34]
            if self.soc is not None:
                self.p.remove_task(self.soc)
            self.soc = self.p.add_task(f'{e.get("i")}/{e.get("n")} {nombre}', total=None, detalle='')
        elif t in ('fase', 'paso') and self.soc is not None:
            fase = e.get('fase')
            if t == 'paso':
                self.p.update(self.soc, total=e.get('total'), completed=e.get('hecho'), detalle=f'[dim]{texto_fase(e)}[/]')
            else:
                self.p.update(self.soc, total=None, completed=0, detalle=f'[dim]{texto_fase(e)}[/]')
        elif t == 'fin_sociedad':
            nif = e.get('nif')
            self.c.print('  ' + linea_fin(e, self.nombres.get(nif, nif), time.time() - self.inicio.get(nif, time.time())))
            if self.soc is not None:
                self.p.remove_task(self.soc)
                self.soc = None
            if self.total is not None:
                self.p.advance(self.total)
                hechas = int(self.p.tasks[[x.id for x in self.p.tasks].index(self.total)].completed)
                self.p.update(self.total, detalle=f'{hechas} de {self.n} sociedades')
        elif t == 'consolidado':
            self.soc = self.p.add_task('Consolidado', total=None, detalle='[dim]juntando todas las sociedades: CSV y Excel[/]')


def linea_fin(e, nombre, segundos):
    """Línea fija de una sociedad terminada: marca de estado, nombre y lo descargado (marcado de Rich)."""
    nombre = ui.escape(f'{str(nombre)[:40]:<40}')
    est = e.get('estado')
    if est == 'SIN CERTIFICADO':
        return f'[red]✗[/] {nombre}  [red]sin certificado[/]'
    if est == 'NO ESTA EN EL SII':
        return f'[grey50]–[/] {nombre}  [grey62]fuera del SII: no se descarga[/]'
    reg = int(e.get('registros') or 0)
    meses = int(e.get('periodos') or 0)
    txt = f'{meses} {"mes" if meses == 1 else "meses"} · {_n(reg)} facturas' if meses else 'nada pendiente'
    n = int(e.get('errores') or 0)
    marca = '[green]✓[/]' if not n else '[yellow]⚠[/]'
    extra = '' if not n else f'  [yellow]{n} {"aviso" if n == 1 else "avisos"}[/]'
    return f'{marca} {nombre}  [grey62]{txt} · {_dur(segundos)}[/]{extra}'


def texto_fase(e):
    """Qué está haciendo ahora la sociedad en curso (eventos 'fase' y 'paso')."""
    fase = e.get('fase')
    if e.get('tipo') == 'paso':
        txt = {'proveedores': 'facturas de proveedores', 'libros': 'libros'}.get(fase, fase)
        return f'{txt} · {e.get("periodo", "")} · {e.get("hecho")}/{e.get("total")}'
    return FASES.get(fase, fase)


def texto_espera(e, marcado=True):
    """La espera de los certificados: con la marca de Rich para la consola, o en texto llano para la ventana."""
    t = (f'No hay ningún certificado en Windows (¿gestor de certificados cerrado?). '
         f'Vuelvo a mirar cada {e.get("minutos")} min, hasta las {e.get("hasta")}')
    return f'[yellow]⚠[/] {t}' if marcado else t + '.'


def _parar(p):
    """Para el motor y lo que haya lanzado (los Python de cada sociedad). Corre sin consola, así que Ctrl-C no le
    llega: sin esto seguía descargando por detrás y la siguiente descarga decía «ya hay otra en curso». Cortarlo es
    seguro: cada fichero se copia a su sitio de una vez (sii_actualizar.publicar) y el candado de un proceso que ya no
    existe se ignora."""
    if p.poll() is not None:
        return
    try:
        subprocess.run([TASKKILL, '/PID', str(p.pid), '/T', '/F'], capture_output=True, timeout=30,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError):
        p.kill()


def lanzar(args, env, al_evento):
    """Ejecuta el motor y pasa cada evento '@@{json}' a al_evento. Devuelve (código, otras líneas): las que no
    son eventos (errores de PowerShell), para enseñarlas al final. Si se corta (Ctrl-C, la pantalla que se cierra),
    para también el motor."""
    otras = []
    p = subprocess.Popen(args + ['-Eventos'], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        for linea in iter(p.stdout.readline, b''):
            t = linea.decode('utf-8', errors='replace').rstrip()
            if t.startswith('@@'):
                try:
                    al_evento(json.loads(t[2:]))
                except ValueError:
                    pass
            elif t.strip():
                otras.append(t)
    except BaseException:
        _parar(p)
        raise
    return p.wait(), otras


def _lanzar(args, env):
    """Ejecuta el motor y pinta el progreso en la consola."""
    with Progreso(ui.consola) as prog:
        cod, otras = lanzar(args, env, prog.evento)
    for t in otras[-15:]:
        ui.info(t)
    return cod


def _estado_path():
    return os.path.join(C.DIR_APP, 'estado.json')


def _leer_estado():
    try:
        with open(_estado_path(), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _guardar_estado(e):
    os.makedirs(C.DIR_APP, exist_ok=True)
    with open(_estado_path(), 'w', encoding='utf-8') as f:
        json.dump(e, f, ensure_ascii=False, indent=2)


def meses_a_revisar(cfg, hoy=None):
    """Meses ya cerrados que se vuelven a descargar por si hubo cambios tardíos. La primera descarga de cada mes
    es una revisión profunda (revision_profunda_meses, 12 por defecto); el resto, revisar_meses (1)."""
    mes = (hoy or date.today()).strftime('%Y-%m')
    if _leer_estado().get('revision_profunda') != mes:
        return int(cfg.get('revision_profunda_meses', 12)), True
    return int(cfg.get('revisar_meses', 1)), False


def ruta_resultado(cfg):
    logs = cfg['rutas'].get('logs') or 'logs'
    if not os.path.isabs(logs):
        logs = os.path.join(os.path.dirname(C.ruta_config()), logs)
    return os.path.join(logs, 'ultimo_resultado.json')


ultimo = None  # resultado de la última descarga (para el aviso de Windows)


def preparar(cfg, nifs=None, todo=False, programada=False):
    """Orden para el motor. Devuelve (args, env, revisar, profunda)."""
    revisar, profunda = meses_a_revisar(cfg)
    C.sincronizar_sociedades(cfg)
    args = [POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', os.path.join(MOTOR, 'descargar.ps1'),
            '-Python', sys.executable, '-Revisar', str(revisar)]
    if nifs:
        args += ['-Nif', ','.join(nifs)]  # con -File, PowerShell no recibe bien varios valores sueltos
    if todo:
        args.append('-Todo')
    if programada and not cfg.get('espera_certificados_min'):
        args += ['-EsperaCertificadosMin', '0']
    env = dict(os.environ, SII_CONFIG=C.ruta_config(), PYTHONIOENCODING='utf-8')
    return args, env, revisar, profunda


def cerrar(cfg, profunda, nifs=None):
    """Lee el resultado que deja el motor y anota la revisión profunda del mes. Devuelve el resultado (o None)."""
    res = None
    try:
        with open(ruta_resultado(cfg), encoding='utf-8-sig') as f:
            res = json.load(f)
    except (OSError, ValueError):
        pass
    if res is not None and profunda and not res.get('error_general') and not nifs:
        e = _leer_estado()
        e['revision_profunda'] = date.today().strftime('%Y-%m')
        _guardar_estado(e)
    global ultimo
    ultimo = res
    if res is not None:
        from controlsii import equipo
        from controlsii import indice
        equipo.publicar(cfg, resultado=res)  # para los ordenadores que consultan esta carpeta
        indice.preparar_en_segundo_plano(cfg)  # el índice de las pantallas, al día con lo que se acaba de descargar
    return res


def ejecutar(cfg, nifs=None, todo=False, programada=False):
    """Lanza la descarga y muestra el resumen. Devuelve el código de salida (0 = todo bien)."""
    args, env, revisar, profunda = preparar(cfg, nifs, todo, programada)
    ui.titulo('Descarga de Hacienda (SII)', 'Solo consulta: no se envía ni se modifica nada en la AEAT.')
    if profunda:
        ui.info(f'Primera descarga del mes: también se repasan los {revisar} últimos meses cerrados.')
    ui.texto()
    from controlsii import equipo
    with equipo.descargando(cfg):  # el candado de la carpeta, para el resto del equipo
        cod = _lanzar(args, env)
        res = cerrar(cfg, profunda, nifs)
    resumen(res, cfg)
    return cod


ESTADOS = {  # estado del motor -> (marca, color, texto); el mismo nombre en todas las pantallas
    'OK': ('✓', 'green', 'correcta'),
    'NO ESTA EN EL SII': ('–', 'grey50', 'fuera del SII'),
    'CON ERRORES': ('⚠', 'yellow', 'con avisos'),
    'ERROR': ('✗', 'red', 'con error'),
    'SIN CERTIFICADO': ('✗', 'red', 'sin certificado'),
}
PLURALES = {'correcta': 'correctas', 'con avisos': 'con avisos', 'fuera del SII': 'fuera del SII',
            'con error': 'con error', 'sin certificado': 'sin certificado'}


def _n(x):
    return f'{int(x):,}'.replace(',', '.')


def estado(e):
    m, color, txt = ESTADOS.get(e, ('⚠', 'yellow', str(e or '').lower()))
    return f'[{color}]{m}[/] {txt}'


def recuento(socs):
    """'13 correctas · 1 con avisos · 1 fuera del SII', en el orden de ESTADOS y con plurales bien puestos."""
    cuenta = {}
    for x in socs:
        cuenta[x.get('estado')] = cuenta.get(x.get('estado'), 0) + 1
    partes = []
    for k in list(ESTADOS) + [k for k in cuenta if k not in ESTADOS]:
        if cuenta.get(k):
            m, color, txt = ESTADOS.get(k, ('⚠', 'yellow', str(k).lower()))
            partes.append(f'[{color}]{cuenta[k]} {txt if cuenta[k] == 1 else PLURALES.get(txt, txt)}[/]')
    return '  [grey62]·[/]  '.join(partes) or '[grey62]sin sociedades[/]'


def resumen(res, cfg):
    ui.titulo('Resultado')
    if res is None:
        ui.error('La descarga no ha dejado resumen. Revisa los mensajes de arriba')
        return
    if res.get('error_general'):
        ui.error(ui.escape(str(res['error_general'])))
        if 'certificado' in res['error_general'].lower():
            ui.info('Si usas un gestor de certificados, ábrelo y vuelve a lanzar la descarga.')
    socs = res.get('sociedades', [])
    filas = []
    for s in socs:
        pers = s.get('periodos') or []
        prov = s.get('proveedores') or {}
        filas.append([ui.escape(str(s.get('sociedad') or s.get('nif'))), estado(s.get('estado')), len(pers) or '–',
                      _n(sum(int(p.get('registros') or 0) for p in pers)) if pers else '–',
                      _n(prov.get('registros') or 0) if prov else '–'])
    if filas:
        ui.consola.print()
        ui.tabla(['Sociedad', 'Estado', 'Meses', 'Facturas', 'Proveedores'], filas, {2: 'right', 3: 'right', 4: 'right'})
        total = sum(int(p.get('registros') or 0) for x in socs for p in (x.get('periodos') or []))
        ui.consola.print()
        ui.texto(f'{len(socs)} {"sociedad" if len(socs) == 1 else "sociedades"}  [grey62]·[/]  {recuento(socs)}'
                 f'  [grey62]·[/]  {_n(total)} facturas')
    con_avisos = [s for s in socs if s.get('errores') and s.get('estado') != 'SIN CERTIFICADO']
    if con_avisos:
        ui.consola.print()
    for s in con_avisos:
        e = s['errores']
        ui.aviso(f'{ui.escape(str(s.get("sociedad") or s.get("nif")).rstrip("."))}: {len(e)} '
                 f'{"aviso" if len(e) == 1 else "avisos"} [grey62]· por ejemplo: {ui.escape(str(e[0]))}[/]')
    fuera = [s.get('sociedad') or s.get('nif') for s in socs if s.get('estado') == 'NO ESTA EN EL SII']
    if fuera:
        ui.info('«Fuera del SII»: la AEAT no la tiene dada de alta, así que no se descarga. '
                'Si no va a estarlo, quítala en «Volver a configurar»')
    if res.get('consolidado') and res['consolidado'] not in ('OK', 'Sin cambios'):
        ui.aviso(ui.escape(str(res['consolidado'])))
    ui.consola.print()
    dur = int(res.get('duracion_segundos') or 0)
    log = os.path.basename(str(res.get('log') or ''))
    ui.campos([('Ficheros', cfg['rutas']['descargas_aeat']),
               ('Duración', _dur(dur) + (f'  [grey62]· detalle en el log {log}[/]' if log else ''))])
