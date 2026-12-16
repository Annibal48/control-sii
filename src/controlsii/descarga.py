"""Descarga de la AEAT: lanza el motor (motor/descargar.ps1) y resume el resultado."""
import json
import os
import subprocess
import sys
from datetime import date

from controlsii import config as C
from controlsii import ui

MOTOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'motor')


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
        args += ['-Nif'] + list(nifs)
    if todo:
        args.append('-Todo')
    if programada and not cfg.get('espera_certificados_min'):
        args += ['-EsperaCertificadosMin', '0']
    env = dict(os.environ, SII_CONFIG=C.ruta_config(), PYTHONIOENCODING='utf-8')

    ui.titulo('Descarga de Hacienda (SII)', 'Solo consulta: no se envía ni se modifica nada en la AEAT.')
    if profunda:
        ui.info(f'Primera descarga del mes: también se repasan los {revisar} últimos meses cerrados.')
    ui.texto()
    cod = subprocess.call(args, env=env)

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
        estado = {'OK': '[green]✓ correcto[/]', 'SIN CERTIFICADO': '[red]✗ sin certificado[/]'}.get(
            s.get('estado'), f'[yellow]⚠ {str(s.get("estado", "")).lower()}[/]')
        prov = s.get('proveedores') or {}
        filas.append([s.get('sociedad') or s.get('nif'), estado, len(pers), f'{nuevos:,}'.replace(',', '.'),
                      f'{int(prov.get("registros") or 0):,}'.replace(',', '.') if prov else '-'])
    if filas:
        ui.tabla(['Sociedad', 'Estado', 'Periodos', 'Facturas', 'De proveedores'], filas, {2: 'right', 3: 'right', 4: 'right'})
    for s in res.get('sociedades', []):
        for e in (s.get('errores') or [])[:5]:
            ui.aviso(f'{s.get("sociedad") or s.get("nif")}: {e}')
    if res.get('consolidado') and res['consolidado'] not in ('OK', 'Sin cambios'):
        ui.aviso(res['consolidado'])
    ui.texto()
    ui.texto(f'Los ficheros están en: [bold]{cfg["rutas"]["descargas_aeat"]}[/]')
    dur = int(res.get('duracion_segundos') or 0)
    ui.info(f'Duración: {dur // 60} min {dur % 60} s. Detalle técnico: {res.get("log", "")}')
