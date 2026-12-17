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


def _no_puede(cfg, en_curso=True, programada=False):
    """Modo equipo: solo descarga, compara y programa el ordenador que figura como el que descarga (ni uno de
    consulta ni el que descargaba antes), y no mientras descarga otro. Si no puede, lo dice (en la descarga
    automática, también con un aviso de Windows) y devuelve True."""
    from controlsii import equipo
    motivo = equipo.puede_descargar(cfg, en_curso)
    if not motivo:
        return False
    ui.error(motivo)
    if programada:
        from controlsii import notificar
        notificar.avisar(cfg, {'error_general': motivo, 'sociedades': []}, None)
    return True


def cmd_configurar(a):
    from controlsii import asistente, equipo
    cfg = asistente.ejecutar()
    if equipo.es_consulta(cfg):
        return 0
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
    if _no_puede(cfg, programada=a.programada):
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
    if _no_puede(cfg):
        return 2
    return comparar.ejecutar(cfg, programada=getattr(a, 'programada', False))


def _eur(x):
    return f'{x:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.') + ' €'


def cmd_extraer(a):
    """Excel con las facturas del SII de unos periodos (auditoría, inspección). Con --desde no pregunta nada."""
    from controlsii import extraer as X
    cfg = C.cargar()
    if cfg is None:
        ui.error('Control SII aún no está configurado. Ejecuta: control-sii configurar')
        return 2
    desde = getattr(a, 'desde', None)
    if desde:
        hasta = getattr(a, 'hasta', None) or desde
        try:
            d, h = X.limite(desde), X.limite(hasta, True)
        except ValueError:
            ui.error('No entiendo las fechas: usa un mes (2026/03), un día (15/03/2026) o un año (2026).')
            return 2
        nifs = [n.upper() for n in a.nif] if a.nif else None
        conocidos = {s['nif'] for s in cfg['sociedades']}
        if nifs and not set(nifs) <= conocidos:
            ui.error('No está configurada: %s' % ', '.join(sorted(set(nifs) - conocidos)))
            return 2
        op = {'nifs': nifs, 'libros': a.libros, 'por': a.por, 'desde': d, 'hasta': h, 'texto_desde': desde,
              'texto_hasta': hasta, 'contraparte': (a.contraparte or '').strip(), 'desglose': a.desglose}
        if h < d:
            ui.error('«Hasta» es anterior a «Desde».')
            return 2
    else:
        op = X.preguntar(cfg)
        if op is None:
            return 0
    ui.texto()
    try:
        ruta, res, avs = X.extraer(cfg, op, ruta=getattr(a, 'salida', None),
                                   al_paso=ui.info)
    except (X.SinDatos, ValueError) as e:
        ui.error(str(e))
        return 1
    ui.texto()
    if ruta is None:
        ui.aviso('No hay ninguna factura con esos filtros.')
        for x in avs:
            ui.info(x)
        return 0
    ui.ok('Excel guardado: %d facturas' % sum(v['n'] for v in res.values()))
    ui.campos([(lib.capitalize(), f'{v["n"]}  [grey62]· base {_eur(v["base"])} · IVA {_eur(v["cuota"])}[/]')
               for lib, v in res.items()] + [('Fichero', ui.escape(ruta))])
    if avs:
        ui.texto()
        ui.texto('[bold]Qué puede faltar[/] (también está en la hoja «Procedencia»):')
        for x in avs:
            ui.info('• ' + ui.escape(x))
    if not desde and ui.si_no('¿Lo abro?', True):
        X.abrir(ruta)
    return 0


def cmd_intragrupo(a):
    """Cruce intragrupo: lo emitido entre sociedades del grupo frente a lo recibido. Con --desde no pregunta nada."""
    from controlsii import extraer as X
    from controlsii import intragrupo as G
    cfg = C.cargar()
    if cfg is None:
        ui.error('Control SII aún no está configurado. Ejecuta: control-sii configurar')
        return 2
    desde = getattr(a, 'desde', None)
    if desde:
        hasta = getattr(a, 'hasta', None) or desde
        try:
            op = {'desde': X.limite(desde), 'hasta': X.limite(hasta, True), 'texto_desde': desde, 'texto_hasta': hasta}
        except ValueError:
            ui.error('No entiendo las fechas: usa un mes (2026/03), un día (15/03/2026) o un año (2026).')
            return 2
        if op['hasta'] < op['desde']:
            ui.error('«Hasta» es anterior a «Desde».')
            return 2
    else:
        op = G.preguntar(cfg)
        if op is None:
            return 0
    ui.texto()
    try:
        ruta, cuenta, parejas, avs = G.ejecutar_cruce(cfg, op, ruta=getattr(a, 'salida', None), al_paso=ui.info)
    except (X.SinDatos, ValueError) as e:
        ui.error(str(e))
        return 1
    ui.texto()
    if ruta is None:
        ui.aviso('No hay facturas entre sociedades del grupo en esas fechas.')
        return 0
    revisar = sum(n for k, n in cuenta.items() if k != G.CUADRA)
    (ui.ok if not revisar else ui.aviso)('%d facturas intragrupo: %d cuadran y %d para revisar'
                                         % (sum(cuenta.values()), cuenta.get(G.CUADRA, 0), revisar))
    ui.campos([(k, str(cuenta[k])) for k in G.ORDEN if cuenta.get(k) and k != G.CUADRA] + [('Fichero', ui.escape(ruta))])
    peores = [f for f in parejas if abs(f[6]) > G.TOLERANCIA][:5]
    if peores:
        ui.texto()
        ui.texto('[bold]Parejas con más diferencia de base[/] (emitido − recibido):')
        ui.tabla(['Emisor', 'Receptor', 'Diferencia'], [[ui.escape(f[0]), ui.escape(f[1]), _eur(f[6])] for f in peores],
                 justificar={2: 'right'})
    if not desde and ui.si_no('¿Abro el Excel?', True):
        X.abrir(ruta)
    return 0


def cmd_problema(a):
    from controlsii import problema
    return problema.enviar(C.cargar())


def cmd_ventana(a):
    from controlsii import ventana
    return ventana.ejecutar()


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
        actualizar.actualizar_ahora(u[0], u[2])
        ui.texto('La actualización sigue en su ventana; al terminar se abre Control SII.')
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
    from controlsii import asistente, equipo
    cfg = _cfg_o_asistente()
    if _no_puede(cfg, en_curso=False):
        return 2
    asistente.paso_programacion(cfg, numerado=False)
    C.guardar(cfg)
    equipo.publicar(cfg, certs=False)  # los demás ven cuándo se descarga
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
        ('Cruce intragrupo', lambda: cmd_intragrupo(argparse.Namespace(desde=None))),
        ('Excel por periodos (auditoría, inspección)', lambda: cmd_extraer(argparse.Namespace(desde=None))),
        ('Abrir la carpeta de Control SII', lambda: cmd_abrir(None)),
        ('Sociedades y certificados', lambda: cmd_certificados(None)),
        ('Cambiar la descarga automática', lambda: cmd_programar(None)),
        ('Volver a configurar', lambda: cmd_configurar(argparse.Namespace(sin_descarga=True))),
        ('Ayuda', lambda: cmd_ayuda(None)),
        ('Enviar un problema', lambda: cmd_problema(None)),
        ('Salir', None),
    ]
    grupos = {0: 'Trabajo', 3: 'Consultar', 6: 'Ajustes', 8: ''}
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
    e = sp.add_parser('extraer', help='sacar un Excel con las facturas del SII de unos periodos (sin --desde, pregunta)')
    e.add_argument('--desde', help='un mes (2026/01), un día (15/01/2026) o un año (2026)')
    e.add_argument('--hasta', help='igual que --desde; si falta, el mismo')
    e.add_argument('--por', choices=['periodo', 'expedicion', 'presentacion'], default='periodo',
                   help='fecha por la que se filtra (por defecto, el periodo de liquidación)')
    e.add_argument('--libros', choices=['ambos', 'emitidas', 'recibidas'], default='ambos')
    e.add_argument('--nif', nargs='+', help='solo estas sociedades')
    e.add_argument('--contraparte', help='solo un cliente o proveedor (NIF o parte del nombre)')
    e.add_argument('--desglose', action='store_true', help='añadir el desglose por tipo de IVA')
    e.add_argument('--salida', help='ruta del Excel (por defecto, en la carpeta de informes)')
    g = sp.add_parser('intragrupo', help='cruzar lo emitido entre sociedades del grupo con lo recibido (sin --desde, pregunta)')
    g.add_argument('--desde', help='un mes (2026/01), un día (15/01/2026) o un año (2026), por fecha de expedición')
    g.add_argument('--hasta', help='igual que --desde; si falta, el mismo')
    g.add_argument('--salida', help='ruta del Excel (por defecto, en la carpeta de informes)')
    sp.add_parser('actualizar', help='buscar e instalar una versión nueva')
    sp.add_parser('certificados', help='sociedades y estado de sus certificados')
    sp.add_parser('programar', help='cambiar la descarga automática')
    sp.add_parser('estado', help='resumen de la configuración')
    sp.add_parser('abrir', help='abrir la carpeta de descargas')
    sp.add_parser('ayuda', help='ayuda para usar el programa')
    sp.add_parser('ventana', help='abrir la ventana de escritorio (en construcción)')
    sp.add_parser('problema', help='preparar un informe de un problema (con los datos tapados) y abrirlo en tu correo')
    sp.add_parser('desinstalar', help='quitar la descarga automática y explicar cómo desinstalar')
    a = ap.parse_args(argv)
    try:
        if not a.cmd:
            return sys.exit(menu(a.clasico))
        f = {'configurar': cmd_configurar, 'descargar': cmd_descargar, 'cruzar': cmd_cruzar, 'actualizar': cmd_actualizar,
             'extraer': cmd_extraer, 'intragrupo': cmd_intragrupo, 'problema': cmd_problema, 'ventana': cmd_ventana,
             'certificados': cmd_certificados,
             'programar': cmd_programar, 'estado': cmd_estado, 'abrir': cmd_abrir, 'desinstalar': cmd_desinstalar,
             'ayuda': cmd_ayuda}[a.cmd]
        sys.exit(f(a) or 0)
    except Exception as e:  # noqa: BLE001 - un fallo inesperado: se guarda el detalle para «Enviar un problema»
        from controlsii import problema
        problema.registrar_error(e)
        ui.error('Algo ha fallado: %s' % ui.escape(str(e) or type(e).__name__))
        ui.info('Puedes avisar con «control-sii problema»: el detalle va en el informe.')
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        ui.texto()
        ui.aviso('Cancelado. Puedes volver a empezar cuando quieras.')
        sys.exit(130)


if __name__ == '__main__':
    main()
