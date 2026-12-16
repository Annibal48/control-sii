"""Punto de entrada: «control-sii» abre el menú (o el asistente la primera vez)."""
import argparse
import os
import sys

from controlsii import __version__
from controlsii import certificados as CERT
from controlsii import config as C
from controlsii import programar as P
from controlsii import ui


def _cfg_o_asistente():
    cfg = C.cargar()
    if cfg is None:
        from controlsii import asistente
        cfg = asistente.ejecutar()
    return cfg


def cmd_configurar(a):
    from controlsii import asistente
    cfg = asistente.ejecutar()
    if cfg['sociedades'] and not a.sin_descarga and ui.si_no('¿Quieres hacer la primera descarga ahora?', True):
        return cmd_descargar(argparse.Namespace(nif=None, todo=False, programada=False))
    return 0


def cmd_descargar(a):
    from controlsii import descarga
    cfg = C.cargar()
    if cfg is None:
        ui.error('Control SII aún no está configurado. Ejecuta: control-sii configurar')
        return 2
    if not cfg['sociedades']:
        ui.error('No hay ninguna sociedad configurada. Ejecuta: control-sii configurar')
        return 2
    nifs = [n.upper() for n in (a.nif or [])]
    return descarga.ejecutar(cfg, nifs=nifs, todo=a.todo, programada=a.programada)


def cmd_certificados(a):
    cfg = C.cargar() or C.nueva()
    certs, err = CERT.listar()
    ui.titulo('Sociedades y certificados')
    if err:
        ui.error(err)
    pats = cfg.get('certificados', {}).get('patrones_subject')
    filas = []
    for s in cfg['sociedades']:
        c = CERT.buscar(certs, s['nif'], pats)
        filas.append([s['nif'], s['nombre'][:45], c['hasta'].strftime('%d/%m/%Y') if c else '-', CERT.estado_texto(c)])
    if filas:
        ui.tabla(['NIF', 'Sociedad', 'Caduca', ''], filas)
    else:
        ui.aviso('No hay sociedades configuradas.')
    otros = [c for c in CERT.de_sociedades(certs) if c['nif'] not in {s['nif'] for s in cfg['sociedades']}]
    if otros:
        ui.texto()
        ui.texto('Otros certificados de sociedades en este ordenador (no configuradas):')
        ui.tabla(['NIF', 'Sociedad', 'Caduca'], [[c['nif'], c['nombre'][:45], c['hasta'].strftime('%d/%m/%Y')] for c in otros])
    return 0


def cmd_programar(a):
    from controlsii import asistente
    cfg = _cfg_o_asistente()
    asistente.paso_programacion(cfg)
    C.guardar(cfg)
    return 0


def cmd_estado(a):
    cfg = C.cargar()
    ui.titulo(f'Control SII {__version__}')
    if cfg is None:
        ui.aviso('Aún no está configurado. Ejecuta: control-sii configurar')
        return 0
    ui.texto(f'Carpeta: [bold]{cfg["carpeta_datos"]}[/]')
    ui.texto(f'Sociedades: {len(cfg["sociedades"])}  ·  desde {cfg["desde"][5:]}/{cfg["desde"][:4]}')
    ui.texto(f'Descarga automática: {P.describir(cfg.get("programacion"))}')
    e = P.estado()
    if e:
        ui.info(f'Próxima: {e["proxima"]}  ·  última: {e["ultima"]}')
    ui.info(f'Configuración: {C.ruta_config()}')
    return 0


def cmd_abrir(a):
    cfg = C.cargar()
    if cfg and os.path.isdir(cfg['carpeta_datos']):
        os.startfile(cfg['carpeta_datos'])
    return 0


def cmd_desinstalar(a):
    ui.titulo('Desinstalar Control SII')
    ui.texto('Se quitará la descarga automática. Tus descargas e informes NO se borran.')
    if not ui.si_no('¿Continuar?', False):
        return 0
    ok, msg = P.borrar()
    (ui.ok if ok else ui.error)('Descarga automática quitada.' if ok else msg)
    ui.texto('Para terminar, ejecuta en PowerShell:')
    ui.texto('[bold]uv tool uninstall control-sii[/]')
    ui.info(f'La configuración queda en {C.DIR_APP} (puedes borrar esa carpeta).')
    return 0


def menu():
    cfg = _cfg_o_asistente()
    opciones = [
        ('Descargar de Hacienda ahora', lambda: cmd_descargar(argparse.Namespace(nif=None, todo=False, programada=False))),
        ('Abrir la carpeta de descargas', lambda: cmd_abrir(None)),
        ('Sociedades y certificados', lambda: cmd_certificados(None)),
        ('Cambiar la descarga automática', lambda: cmd_programar(None)),
        ('Volver a configurar', lambda: cmd_configurar(argparse.Namespace(sin_descarga=True))),
        ('Salir', None),
    ]
    while True:
        cmd_estado(None)
        ui.texto()
        i = ui.elegir('¿Qué quieres hacer?', [o[0] for o in opciones], 1)
        if opciones[i][1] is None:
            return 0
        opciones[i][1]()
        ui.pausa()


def main(argv=None):
    if os.name == 'nt':
        for s in (sys.stdout, sys.stderr):
            try:
                s.reconfigure(encoding='utf-8')
            except (AttributeError, ValueError):
                pass
    ap = argparse.ArgumentParser(prog='control-sii', description='Descarga de los libros registro del SII de la AEAT.')
    ap.add_argument('--version', action='version', version=f'control-sii {__version__}')
    sp = ap.add_subparsers(dest='cmd')
    c = sp.add_parser('configurar', help='asistente de configuración')
    c.add_argument('--sin-descarga', action='store_true', help='no ofrecer la primera descarga al terminar')
    d = sp.add_parser('descargar', help='descargar ahora de la AEAT')
    d.add_argument('--nif', nargs='+', help='solo estas sociedades')
    d.add_argument('--todo', action='store_true', help='volver a descargar todos los meses')
    d.add_argument('--programada', action='store_true', help=argparse.SUPPRESS)
    sp.add_parser('certificados', help='sociedades y estado de sus certificados')
    sp.add_parser('programar', help='cambiar la descarga automática')
    sp.add_parser('estado', help='resumen de la configuración')
    sp.add_parser('abrir', help='abrir la carpeta de descargas')
    sp.add_parser('desinstalar', help='quitar la descarga automática y explicar cómo desinstalar')
    a = ap.parse_args(argv)
    try:
        if not a.cmd:
            return sys.exit(menu())
        f = {'configurar': cmd_configurar, 'descargar': cmd_descargar, 'certificados': cmd_certificados,
             'programar': cmd_programar, 'estado': cmd_estado, 'abrir': cmd_abrir, 'desinstalar': cmd_desinstalar}[a.cmd]
        sys.exit(f(a) or 0)
    except (KeyboardInterrupt, EOFError):
        ui.texto()
        ui.aviso('Cancelado. Puedes volver a empezar cuando quieras.')
        sys.exit(130)


if __name__ == '__main__':
    main()
