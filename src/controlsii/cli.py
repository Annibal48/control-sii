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
    cod = descarga.ejecutar(cfg, nifs=nifs, todo=a.todo, programada=a.programada)
    cruce = None
    if _hay_libros(cfg):
        from controlsii import comparar
        if a.programada:
            try:
                comparar.ejecutar(cfg, programada=True)
                cruce = comparar.ultimo
            except Exception as e:  # noqa: BLE001 - la descarga ya está hecha; el cruce no debe tumbarla
                ui.error(f'No se ha podido comparar con la contabilidad: {e}')
        elif ui.si_no('¿Comparar ahora con tu contabilidad?', True):
            comparar.ejecutar(cfg)
    if a.programada:
        from controlsii import notificar
        notificar.avisar(cfg, descarga.ultimo, cruce)
    return cod


def _hay_libros(cfg):
    from controlsii import libros
    raiz = cfg['rutas'].get('libros_contables')
    if not raiz or not os.path.isdir(raiz):
        return False
    return bool(libros.ficheros_sociedad(raiz)) or any(
        libros.ficheros_sociedad(os.path.join(raiz, s['carpeta'])) for s in cfg['sociedades'])


def cmd_cruzar(a):
    from controlsii import comparar
    cfg = C.cargar()
    if cfg is None:
        ui.error('Control SII aún no está configurado. Ejecuta: control-sii configurar')
        return 2
    return comparar.ejecutar(cfg, programada=getattr(a, 'programada', False))


def cmd_actualizar(a):
    from controlsii import actualizar
    ui.titulo('Buscar actualizaciones')
    u = actualizar.ultima(timeout=10)
    if u is None:
        ui.error('No he podido consultar GitHub (¿sin internet?).')
        return 1
    if actualizar._tupla(u[0]) <= actualizar._tupla(__version__):
        ui.ok(f'Tienes la última versión ({__version__}).')
        return 0
    ui.aviso(f'Hay una versión nueva: {u[0]} (tienes la {__version__}).')
    if ui.si_no('¿Actualizar ahora?', True):
        actualizar.instalar(u[0], u[2])
        ui.texto('Se ha abierto el instalador en otra ventana.')
    return 0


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
    asistente.paso_programacion(cfg, numerado=False)
    C.guardar(cfg)
    return 0


def cmd_estado(a):
    cfg = C.cargar()
    ui.titulo('Control SII', f'Libros del SII de tus sociedades · versión {__version__}')
    if cfg is None:
        ui.aviso('Aún no está configurado. Ejecuta: control-sii configurar')
        return 0
    ui.consola.print()
    auto = P.describir(cfg.get('programacion'))
    e = P.estado()
    if e:
        auto += f'  [grey62]· próxima {e["proxima"][:16]}[/]'
    ui.campos([('Carpeta', cfg['carpeta_datos']),
               ('Sociedades', f'{len(cfg["sociedades"])}  [grey62]· desde {cfg["desde"][5:]}/{cfg["desde"][:4]}[/]'),
               ('Descarga automática', auto),
               ('Última descarga', _ultima_descarga(cfg))])
    return 0


def _ultima_descarga(cfg):
    """Una línea con el resultado de la última descarga (logs/ultimo_resultado.json)."""
    import json
    from controlsii import descarga
    try:
        with open(descarga.ruta_resultado(cfg), encoding='utf-8-sig') as f:
            res = json.load(f)
    except (OSError, ValueError):
        return '[grey62]ninguna todavía[/]'
    socs = res.get('sociedades') or []
    fecha = str(res.get('fecha') or '')
    cuando = f'{fecha[8:10]}/{fecha[5:7]}/{fecha[:4]} {fecha[11:16]}'
    if res.get('error_general'):
        return f'{cuando}  [red]✗ no se hizo[/] [grey62]· {res["error_general"][:70]}[/]'
    return f'{cuando}  [grey62]·[/] {descarga.recuento(socs)}'


def cmd_abrir(a):
    cfg = C.cargar()
    if cfg and os.path.isdir(cfg['carpeta_datos']):
        os.startfile(cfg['carpeta_datos'])
    return 0


def cmd_ayuda(a):
    from controlsii import ayuda
    return ayuda.mostrar()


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


def _pantalla_completa(clasico=False):
    """La pantalla completa necesita una consola de verdad; si no la hay (o se pide --clasico), menú clásico."""
    if clasico or os.environ.get('CONTROLSII_CLASICO'):
        return False
    try:
        import textual  # noqa: F401
    except ImportError:
        return False
    return sys.stdin.isatty() and sys.stdout.isatty()


def menu(clasico=False):
    from controlsii import actualizar
    if actualizar.ofrecer():
        return 0
    if _pantalla_completa(clasico):  # si aún no está configurado, la pantalla completa abre el asistente
        from controlsii import tui
        return tui.ejecutar()
    cfg = _cfg_o_asistente()
    opciones = [
        ('Descargar de Hacienda ahora', lambda: cmd_descargar(argparse.Namespace(nif=None, todo=False, programada=False))),
        ('Comparar con mi contabilidad', lambda: cmd_cruzar(argparse.Namespace(programada=False))),
        ('Abrir la carpeta de Control SII', lambda: cmd_abrir(None)),
        ('Sociedades y certificados', lambda: cmd_certificados(None)),
        ('Cambiar la descarga automática', lambda: cmd_programar(None)),
        ('Volver a configurar', lambda: cmd_configurar(argparse.Namespace(sin_descarga=True))),
        ('Ayuda', lambda: cmd_ayuda(None)),
        ('Salir', None),
    ]
    grupos = {0: 'Trabajo', 2: 'Consultar', 4: 'Ajustes', 6: ''}
    while True:
        cmd_estado(None)
        ui.texto()
        i = ui.elegir('¿Qué quieres hacer?', [o[0] for o in opciones], 1, grupos=grupos)
        if opciones[i][1] is None:
            return 0
        opciones[i][1]()
        if opciones[i][0] != 'Ayuda':
            ui.pausa()


def main(argv=None):
    if os.name == 'nt':
        for s in (sys.stdout, sys.stderr):
            try:
                s.reconfigure(encoding='utf-8')
            except (AttributeError, ValueError):
                pass
    ap = argparse.ArgumentParser(prog='control-sii', description='Descarga los libros registro del SII de la AEAT y los compara con tu contabilidad.')
    ap.add_argument('--version', action='version', version=f'control-sii {__version__}')
    ap.add_argument('--clasico', action='store_true', help='menú de texto en vez de la pantalla completa')
    sp = ap.add_subparsers(dest='cmd')
    c = sp.add_parser('configurar', help='asistente de configuración')
    c.add_argument('--sin-descarga', action='store_true', help='no ofrecer la primera descarga al terminar')
    d = sp.add_parser('descargar', help='descargar ahora de la AEAT')
    d.add_argument('--nif', nargs='+', help='solo estas sociedades')
    d.add_argument('--todo', action='store_true', help='volver a descargar todos los meses')
    d.add_argument('--programada', action='store_true', help=argparse.SUPPRESS)
    x = sp.add_parser('cruzar', help='comparar el SII con los libros de IVA de la contabilidad')
    x.add_argument('--programada', action='store_true', help=argparse.SUPPRESS)
    sp.add_parser('actualizar', help='buscar e instalar una versión nueva')
    sp.add_parser('certificados', help='sociedades y estado de sus certificados')
    sp.add_parser('programar', help='cambiar la descarga automática')
    sp.add_parser('estado', help='resumen de la configuración')
    sp.add_parser('abrir', help='abrir la carpeta de descargas')
    sp.add_parser('ayuda', help='ayuda para usar el programa')
    sp.add_parser('desinstalar', help='quitar la descarga automática y explicar cómo desinstalar')
    a = ap.parse_args(argv)
    try:
        if not a.cmd:
            return sys.exit(menu(a.clasico))
        f = {'configurar': cmd_configurar, 'descargar': cmd_descargar, 'cruzar': cmd_cruzar, 'actualizar': cmd_actualizar,
             'certificados': cmd_certificados,
             'programar': cmd_programar, 'estado': cmd_estado, 'abrir': cmd_abrir, 'desinstalar': cmd_desinstalar,
             'ayuda': cmd_ayuda}[a.cmd]
        sys.exit(f(a) or 0)
    except (KeyboardInterrupt, EOFError):
        ui.texto()
        ui.aviso('Cancelado. Puedes volver a empezar cuando quieras.')
        sys.exit(130)


if __name__ == '__main__':
    main()
