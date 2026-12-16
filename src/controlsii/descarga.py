"""Descarga de la AEAT: lanza el motor (motor/descargar.ps1) y resume el resultado."""
import json
import os
import subprocess
import sys
from datetime import date

from controlsii import config as C
from controlsii import ui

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
        self.p = Progress(SpinnerColumn(style='blue'), TextColumn('{task.description}', markup=True),
                          BarColumn(bar_width=30, complete_style='blue', finished_style='green'),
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
            self.c.print(f'  [yellow]⚠[/] No hay ningún certificado en Windows (¿gestor de certificados cerrado?). '
                         f'Vuelvo a mirar cada {e.get("minutos")} min, hasta las {e.get("hasta")}.')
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
                txt = {'proveedores': 'facturas de proveedores', 'libros': 'libros'}.get(fase, fase)
                self.p.update(self.soc, total=e.get('total'), completed=e.get('hecho'),
                              detalle=f'[dim]{txt} · {e.get("periodo", "")} · {e.get("hecho")}/{e.get("total")}[/]')
            else:
                self.p.update(self.soc, total=None, completed=0, detalle=f'[dim]{FASES.get(fase, fase)}[/]')
        elif t == 'fin_sociedad':
            nif = e.get('nif')
            nombre = f'{self.nombres.get(nif, nif)[:40]:<40}'
            dur = _dur(time.time() - self.inicio.get(nif, time.time()))
            est = e.get('estado')
            if est == 'SIN CERTIFICADO':
                self.c.print(f'  [red]✗[/] {nombre}  [red]sin certificado[/]')
            elif est == 'NO ESTA EN EL SII':
                self.c.print(f'  [dim]–[/] {nombre}  [dim]no está dada de alta en el SII: no se descarga[/]')
            else:
                reg = int(e.get('registros') or 0)
                meses = int(e.get('periodos') or 0)
                txt = (f'{meses} meses · {reg:,} facturas'.replace(',', '.') if meses else 'nada pendiente')
                marca = '[green]✓[/]' if not e.get('errores') else '[yellow]⚠[/]'
                extra = '' if not e.get('errores') else f'  [yellow]{e.get("errores")} aviso(s)[/]'
                self.c.print(f'  {marca} {nombre}  [dim]{txt} · {dur}[/]{extra}')
            if self.soc is not None:
                self.p.remove_task(self.soc)
                self.soc = None
            if self.total is not None:
                self.p.advance(self.total)
                hechas = int(self.p.tasks[[x.id for x in self.p.tasks].index(self.total)].completed)
                self.p.update(self.total, detalle=f'{hechas} de {self.n} sociedades')
        elif t == 'consolidado':
            self.soc = self.p.add_task('Excel consolidado', total=None, detalle='[dim]juntando todas las sociedades[/]')


def _lanzar(args, env):
    """Ejecuta el motor y pinta el progreso. Las líneas que no son eventos (errores de PowerShell) se muestran
    tal cual al final."""
    otras = []
    p = subprocess.Popen(args + ['-Eventos'], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    with Progreso(ui.consola) as prog:
        for linea in iter(p.stdout.readline, b''):
            t = linea.decode('utf-8', errors='replace').rstrip()
            if t.startswith('@@'):
                try:
                    prog.evento(json.loads(t[2:]))
                except ValueError:
                    pass
            elif t.strip():
                otras.append(t)
    cod = p.wait()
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


def ejecutar(cfg, nifs=None, todo=False, programada=False):
    """Lanza la descarga y muestra el resumen. Devuelve el código de salida (0 = todo bien)."""
    revisar, profunda = meses_a_revisar(cfg)
    C.sincronizar_sociedades(cfg)
    args = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', os.path.join(MOTOR, 'descargar.ps1'),
            '-Python', sys.executable, '-Revisar', str(revisar)]
    if nifs:
        args += ['-Nif', ','.join(nifs)]  # con -File, PowerShell no recibe bien varios valores sueltos
    if todo:
        args.append('-Todo')
    if programada and not cfg.get('espera_certificados_min'):
        args += ['-EsperaCertificadosMin', '0']
    env = dict(os.environ, SII_CONFIG=C.ruta_config(), PYTHONIOENCODING='utf-8')

    ui.titulo('Descarga de Hacienda (SII)', 'Solo consulta: no se envía ni se modifica nada en la AEAT.')
    if profunda:
        ui.info(f'Primera descarga del mes: también se repasan los {revisar} últimos meses cerrados.')
    ui.texto()
    cod = _lanzar(args, env)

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
    resumen(res, cfg)
    return cod


def resumen(res, cfg):
    ui.titulo('Resultado')
    if res is None:
        ui.error('La descarga no ha dejado resumen. Revisa los mensajes de arriba.')
        return
    if res.get('error_general'):
        ui.error(res['error_general'])
        if 'certificado' in res['error_general'].lower():
            ui.info('Si usas un gestor de certificados, ábrelo y vuelve a lanzar la descarga.')
    filas = []
    for s in res.get('sociedades', []):
        pers = s.get('periodos') or []
        nuevos = sum(int(p.get('registros') or 0) for p in pers)
        estado = {'OK': '[green]✓ correcto[/]', 'SIN CERTIFICADO': '[red]✗ sin certificado[/]',
                  'NO ESTA EN EL SII': '[dim]– no está en el SII[/]'}.get(
            s.get('estado'), f'[yellow]⚠ {str(s.get("estado", "")).lower()}[/]')
        prov = s.get('proveedores') or {}
        filas.append([s.get('sociedad') or s.get('nif'), estado, len(pers), f'{nuevos:,}'.replace(',', '.'),
                      f'{int(prov.get("registros") or 0):,}'.replace(',', '.') if prov else '-'])
    if filas:
        ui.tabla(['Sociedad', 'Estado', 'Meses descargados', 'Facturas', 'De proveedores'], filas,
                 {2: 'right', 3: 'right', 4: 'right'})
        socs = res.get('sociedades', [])
        cuenta = {}
        for x in socs:
            cuenta[x.get('estado')] = cuenta.get(x.get('estado'), 0) + 1
        n_ok = cuenta.pop('OK', 0)
        partes = [f'{n_ok} correcta' if n_ok == 1 else f'{n_ok} correctas']
        nombres = {'SIN CERTIFICADO': 'sin certificado', 'NO ESTA EN EL SII': 'fuera del SII', 'CON ERRORES': 'con avisos'}
        partes += [f'{v} {nombres.get(k, str(k).lower())}' for k, v in cuenta.items()]
        total = sum(int(p.get('registros') or 0) for x in socs for p in (x.get('periodos') or []))
        ui.texto(f'[bold]{len(socs)} {"sociedad" if len(socs) == 1 else "sociedades"}[/]: ' + ', '.join(partes) + f' · {total:,} facturas'.replace(',', '.'))
    for s in res.get('sociedades', []):
        for e in (s.get('errores') or [])[:5]:
            ui.aviso(f'{s.get("sociedad") or s.get("nif")}: {e}')
    fuera = [s.get('sociedad') or s.get('nif') for s in res.get('sociedades', []) if s.get('estado') == 'NO ESTA EN EL SII']
    if fuera:
        ui.info('No están dadas de alta en el SII (la AEAT lo dice en la primera consulta), así que no se descargan: '
                + ', '.join(x.rstrip('.') for x in fuera) + '. Si no van a estarlo, quítalas en «Volver a configurar».')
    if res.get('consolidado') and res['consolidado'] not in ('OK', 'Sin cambios'):
        ui.aviso(res['consolidado'])
    ui.texto()
    ui.texto(f'Los ficheros están en: [bold]{cfg["rutas"]["descargas_aeat"]}[/]')
    dur = int(res.get('duracion_segundos') or 0)
    ui.info(f'Duración: {dur // 60} min {dur % 60} s. Detalle técnico: {res.get("log", "")}')
