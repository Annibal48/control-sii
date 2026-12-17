"""Asistente de configuración: carpeta, desde cuándo, sociedades y certificados, y programación."""
import os
import re

from controlsii import certificados as CERT
from controlsii import config as C
from controlsii import equipo as E
from controlsii import notificar as N
from controlsii import programar as P
from controlsii import ui
from controlsii.nif import validar

TOTAL = 4


# ---------------------------------------------------------------- cálculos (los usan la consola y la ventana)
def carpeta_sugerida(cfg):
    return (cfg or {}).get('carpeta_datos') or os.path.join(os.path.expanduser('~'), 'Documents', 'Control SII')


def normalizar_carpeta(texto):
    """Ruta completa escrita por la persona (admite %USERPROFILE% y comillas). ValueError si no es completa."""
    carpeta = os.path.expandvars((texto or '').strip().strip('"'))
    if not carpeta or not os.path.isabs(carpeta):
        raise ValueError('Escribe una ruta completa, por ejemplo D:\\Fiscal\\Control SII')
    return carpeta


def normalizar_desde(texto):
    """«2021», «2021-05» o «2021/05» → «2021-05». Antes de julio de 2017 (inicio del SII) → «2017-07»."""
    m = re.fullmatch(r'(\d{4})(?:[-/](\d{1,2}))?', (texto or '').strip())
    if not (m and 2017 <= int(m.group(1)) <= 2100 and 1 <= int(m.group(2) or 1) <= 12):
        raise ValueError('Escribe un año desde 2017, por ejemplo 2019.')
    y, mes = int(m.group(1)), int(m.group(2) or 1)
    if (y, mes) < (2017, 7):
        y, mes = 2017, 7
    return '%04d-%02d' % (y, mes)


def normalizar_hora(texto):
    m = re.fullmatch(r'(\d{1,2})[:.h]?(\d{2})?', (texto or '').strip())
    if m and int(m.group(1)) < 24 and int(m.group(2) or 0) < 60:
        return '%02d:%02d' % (int(m.group(1)), int(m.group(2) or 0))
    raise ValueError('Escribe la hora así: 09:00')


def normalizar_programacion(prog):
    """{'frecuencia': diaria|semanal|mensual|manual, 'dia', 'hora'} comprobado. ValueError si algo no vale."""
    f = (prog or {}).get('frecuencia') or 'manual'
    if f == 'manual':
        return {'frecuencia': 'manual'}
    if f not in ('diaria', 'semanal', 'mensual'):
        raise ValueError('Frecuencia no válida.')
    nueva = {'frecuencia': f}
    if f == 'semanal':
        d = int(prog.get('dia', 0))
        if not 0 <= d <= 6:
            raise ValueError('Día de la semana no válido.')
        nueva['dia'] = d
    elif f == 'mensual':
        d = int(prog.get('dia', 1))
        if not 1 <= d <= 28:
            raise ValueError('Escribe un día del mes del 1 al 28.')
        nueva['dia'] = d
    nueva['hora'] = normalizar_hora(prog.get('hora', '09:00'))
    return nueva


def asignar_carpetas(sociedades):
    """Las carpetas que ya tenían se conservan; las nuevas se numeran a continuación («07. EMPRESA»)."""
    usados = [s['carpeta'] for s in sociedades if s.get('carpeta')]
    n = max([int(m.group(1)) for u in usados for m in [re.match(r'^(\d+)\.', u)] if m] or [0])
    for s in sociedades:
        if not s.get('carpeta'):
            n += 1
            s['carpeta'] = C.nombre_carpeta(n, s['nombre'])
    return sociedades


def aplicar(cfg, carpeta, desde, sociedades, programacion, aviso='siempre'):
    """Guarda una configuración completa de una vez (lo que la consola hace paso a paso). sociedades: lista de
    {nif, nombre, carpeta (opcional)}. Comprueba todo antes de tocar nada; luego crea las carpetas, guarda, apunta las
    sociedades en el control de descargas y programa (o quita) la descarga automática. Devuelve (cfg, avisos).
    ValueError si algo no vale; OSError si no se puede crear la carpeta."""
    carpeta = normalizar_carpeta(carpeta)
    desde = normalizar_desde(desde)
    prog = normalizar_programacion(programacion)
    if aviso not in N.MODOS:
        raise ValueError('Aviso no válido.')
    previas = {s['nif']: s for s in cfg.get('sociedades') or []}
    socs, vistos = [], set()
    for s in sociedades or []:
        nif, err = validar(s.get('nif'))
        if err:
            raise ValueError('%s: %s' % (s.get('nif'), err))
        if nif in vistos:
            continue
        vistos.add(nif)
        carpeta_soc = s.get('carpeta') or (previas.get(nif) or {}).get('carpeta')
        if carpeta_soc and not C.sociedad_valida({'nif': nif, 'carpeta': carpeta_soc}):
            carpeta_soc = None  # una carpeta con barras o «..» no se usa: se le da una nueva
        socs.append({'nif': nif, 'nombre': (s.get('nombre') or '').strip() or nif, 'carpeta': carpeta_soc})
    raiz, rutas = C.preparar_carpeta(carpeta)
    cfg['modo'] = 'descarga'
    cfg['carpeta_datos'] = raiz
    cfg['rutas'].update(rutas)
    cfg['desde'] = desde
    cfg['sociedades'] = [s for s in asignar_carpetas(socs) if C.sociedad_valida(s)]
    C.guardar(cfg)
    C.sincronizar_sociedades(cfg)
    avisos = []
    if prog['frecuencia'] == 'manual':
        P.borrar()
    else:
        cfg['aviso'] = aviso
        ok, msg = P.crear(prog)
        if ok:
            avisos.append('Programado %s. Próxima descarga: %s.' % (P.describir(prog), msg))
        else:
            avisos.append('No se ha podido programar la descarga automática: %s' % msg)
            prog = {'frecuencia': 'manual'}
    cfg['programacion'] = prog
    C.guardar(cfg)
    E.publicar(cfg)
    return cfg, avisos


def ejecutar():
    cfg = C.cargar() or C.nueva()
    primera = not C.existe()
    ui.titulo('Control SII · Configuración',
              'Te haré unas preguntas. Pulsa Intro para aceptar la respuesta propuesta.')
    if paso_modo(cfg) == 'consulta':
        return cfg
    paso_carpeta(cfg)
    cfg['modo'] = 'descarga'
    paso_desde(cfg)
    paso_sociedades(cfg)
    C.guardar(cfg)
    C.sincronizar_sociedades(cfg)
    paso_programacion(cfg)
    C.guardar(cfg)
    E.publicar(cfg)
    final(cfg, primera)
    return cfg


def paso_modo(cfg):
    """Si este ordenador descarga de Hacienda o se une a la carpeta que llena otro (modo equipo, equipo.py)."""
    i = ui.elegir('¿Qué hace este ordenador?', ['Descarga de Hacienda (tiene los certificados de las sociedades)',
                                               'Se une a un equipo: consulta lo que descarga otro ordenador'],
                  2 if E.es_consulta(cfg) else 1)
    if i != 1:
        return 'descarga'
    ui.texto('Elige la carpeta compartida (SharePoint, Teams o una unidad de red) que llena el ordenador que descarga: '
             'la que tiene dentro «1. Descargas AEAT».')
    while True:
        texto = ui.preguntar('Carpeta del equipo', cfg.get('carpeta_datos') if E.es_consulta(cfg) else None)
        try:
            cfg, r = E.unirse(cfg, texto)
            break
        except ValueError as e:
            ui.error(str(e))
    ui.ok('Te has unido al equipo: %d sociedades%s.' % (len(cfg['sociedades']),
                                                         ' · descarga ' + r['quien'] if r['quien'] else ''))
    ui.info('Este ordenador solo consulta: no descarga ni compara. Tus Excel se guardan en %s.' % cfg['rutas']['informes'])
    return 'consulta'


# ---------------------------------------------------------------- 1. carpeta
def paso_carpeta(cfg):
    ui.paso(1, TOTAL, 'Dónde guardar las descargas')
    sugerida = carpeta_sugerida(cfg)
    ui.texto('En esta carpeta se guardarán los libros que se descargan de Hacienda y los informes.')
    ui.texto(f'Sugerida: [bold]{sugerida}[/]')
    i = ui.elegir('¿Qué quieres hacer?', ['Usar la sugerida', 'Elegir otra carpeta (se abre una ventana)', 'Escribir la ruta'])
    carpeta = sugerida
    if i == 1:
        ui.info('Se ha abierto la ventana para elegir carpeta (si no la ves, mira detrás de esta).')
        carpeta = ui.elegir_carpeta('Elige la carpeta para Control SII', os.path.dirname(sugerida)) or None
        if not carpeta:
            ui.aviso('No se ha elegido ninguna carpeta.')
            i = 2
    if i == 2:
        while True:
            try:
                carpeta = normalizar_carpeta(ui.preguntar('Escribe la ruta de la carpeta', sugerida))
                break
            except ValueError as e:
                ui.error(str(e))
    try:
        existia = C.es_carpeta_descargas(carpeta)
        raiz, rutas = C.preparar_carpeta(carpeta)
    except OSError as e:
        ui.error(f'No puedo crear la carpeta: {e}')
        return paso_carpeta(cfg)
    cfg['carpeta_datos'] = raiz
    cfg['rutas'].update(rutas)
    if existia:
        ui.ok('Esta carpeta ya tiene descargas del SII: la uso tal cual y solo se bajará lo que falte.')
        if not cfg['sociedades']:
            cfg['sociedades'] = C.sociedades_existentes(rutas['descargas_aeat'])
    ui.ok(f'Carpeta lista: [bold]{raiz}[/]')
    ui.info(f'{os.path.basename(rutas["descargas_aeat"])}  ·  {C.SUB_LIBROS}  ·  {C.SUB_INFORMES}')


# ---------------------------------------------------------------- 2. desde cuándo
def paso_desde(cfg):
    ui.paso(2, TOTAL, 'Desde cuándo descargar')
    ui.texto('La primera vez se descarga todo desde la fecha que elijas. Después, solo lo que falte.')
    ui.info('El SII empezó en julio de 2017. Si no lo sabes, deja el valor propuesto: los meses sin datos se saltan.')
    actual = cfg.get('desde') or C.DESDE_SII
    while True:
        r = ui.preguntar('Primer año (o año-mes, por ejemplo 2021 o 2021-05)', actual[:4] if actual.endswith('-01') else actual)
        try:
            cfg['desde'] = normalizar_desde(r)
            break
        except ValueError as e:
            ui.error(str(e))
    ui.ok(f'Se descargará desde {cfg["desde"][5:]}/{cfg["desde"][:4]}.')


# ---------------------------------------------------------------- 3. sociedades
def paso_sociedades(cfg):
    ui.paso(3, TOTAL, 'Sociedades y certificados')
    ui.texto('Buscando certificados de representante instalados en este ordenador…')
    certs, err = CERT.listar()
    if err:
        ui.error(err)
    disponibles = CERT.de_sociedades(certs)
    actuales = {s['nif']: s for s in cfg['sociedades']}
    pats = cfg.get('certificados', {}).get('patrones_subject')

    if disponibles:
        n = len(disponibles)
        ui.texto(f'He encontrado {n} {"certificado" if n == 1 else "certificados"} de sociedades:')
        filas = [[c['nif'], c['nombre'][:45], c['hasta'].strftime('%d/%m/%Y'), CERT.estado_texto(c)] for c in disponibles]
        marcadas = [i for i, c in enumerate(disponibles) if not actuales or c['nif'] in actuales]
        idx = ui.elegir_varios('¿Cuáles quieres descargar?', ['NIF', 'Sociedad', 'Caduca', ''], filas, marcadas)
        elegidas = [disponibles[i] for i in idx]
    else:
        ui.aviso('No he encontrado ningún certificado de sociedad en este ordenador.')
        ui.info('Si usas un gestor de certificados, ábrelo y vuelve a configurar.')
        ui.info('Para instalar un certificado: doble clic en el fichero .pfx o .p12 y sigue el asistente de Windows.')
        elegidas = []

    sociedades = []
    for c in elegidas:
        previa = actuales.get(c['nif'])
        sociedades.append({'nif': c['nif'], 'nombre': (previa or {}).get('nombre') or c['nombre'],
                           'carpeta': (previa or {}).get('carpeta')})
    # las que ya estaban configuradas y no tienen certificado ahora (gestor cerrado, caducado...)
    for nif, s in actuales.items():
        if nif not in {c['nif'] for c in disponibles}:
            ui.aviso(f'{s["nombre"]} ({nif}) estaba configurada pero ahora no veo su certificado.')
            if ui.si_no('¿La mantengo?', True):
                sociedades.append(dict(s))

    ui.texto()
    ui.texto('Si falta alguna, escribe su NIF. Cuando termines, pulsa Intro sin escribir nada.')
    while True:
        r = ui.preguntar('NIF a añadir', '')
        if not r:
            break
        nif, err = validar(r)
        if err:
            ui.error(err)
            continue
        if any(s['nif'] == nif for s in sociedades):
            ui.info('Esa sociedad ya está en la lista.')
            continue
        c = CERT.buscar(certs, nif, pats)
        if c:
            ui.ok(f'{c["nombre"]}: certificado válido hasta {c["hasta"]:%d/%m/%Y}.')
            sociedades.append({'nif': nif, 'nombre': c['nombre'], 'carpeta': None})
            continue
        ui.error(f'No encuentro el certificado de {nif} en este ordenador.')
        ui.info('Sin certificado no se puede descargar. Puedes añadirla igualmente y se descargará cuando lo instales.')
        op = ui.elegir('¿Qué hago?', ['Volver a buscarlo (después de instalarlo)', 'Añadirla igualmente', 'No añadirla'])
        if op == 0:
            certs, _ = CERT.listar()
            c = CERT.buscar(certs, nif, pats)
            if c:
                ui.ok(f'Encontrado: {c["nombre"]}, válido hasta {c["hasta"]:%d/%m/%Y}.')
                sociedades.append({'nif': nif, 'nombre': c['nombre'], 'carpeta': None})
            else:
                ui.error('Sigue sin aparecer. Puedes volver a intentarlo más tarde con «Sociedades y certificados».')
        elif op == 1:
            nombre = ui.preguntar('Nombre de la sociedad', nif)
            sociedades.append({'nif': nif, 'nombre': nombre, 'carpeta': None})

    if not sociedades:
        ui.aviso('No hay ninguna sociedad configurada. Podrás añadirlas más tarde.')
    cfg['sociedades'] = asignar_carpetas(sociedades)
    if sociedades:
        n = len(sociedades)
        ui.ok(f'{n} {"sociedad configurada" if n == 1 else "sociedades configuradas"}')


# ---------------------------------------------------------------- 4. programación
def paso_programacion(cfg, numerado=True):
    if numerado:
        ui.paso(4, TOTAL, 'Cuándo descargar automáticamente')
    else:
        ui.titulo('Descarga automática', 'Cada cuánto se descarga sola y si te avisa al terminar')
    prog = cfg.get('programacion') or {'frecuencia': 'manual'}
    opciones = ['Cada semana', 'Cada día', 'Cada mes', 'Solo cuando yo lo lance']
    claves = ['semanal', 'diaria', 'mensual', 'manual']
    defecto = claves.index(prog['frecuencia']) + 1 if prog.get('frecuencia') in claves and prog.get('hora') else 1
    i = ui.elegir('¿Cada cuánto quieres que se descargue?', opciones, defecto)
    nueva = {'frecuencia': claves[i]}
    if claves[i] == 'semanal':
        d = ui.elegir('¿Qué día?', P.DIAS, int(prog.get('dia', 0)) + 1 if prog.get('frecuencia') == 'semanal' else 1)
        nueva['dia'] = d
    elif claves[i] == 'mensual':
        while True:
            r = ui.preguntar('¿Qué día del mes? (1 a 28)', str(prog.get('dia', 1)) if prog.get('frecuencia') == 'mensual' else '17')
            if r.isdigit() and 1 <= int(r) <= 28:
                nueva['dia'] = int(r)
                break
            ui.error('Escribe un número del 1 al 28.')
        ui.info('Consejo: a partir del día 16 la AEAT ya tiene cerrado el mes anterior.')
    if claves[i] != 'manual':
        while True:
            try:
                nueva['hora'] = normalizar_hora(ui.preguntar('¿A qué hora? (HH:MM)', prog.get('hora', '09:00')))
                break
            except ValueError as e:
                ui.error(str(e))
        avisos = ['Siempre, con el resumen', 'Solo si hay algo que revisar', 'Nunca']
        a = ui.elegir('¿Te aviso con una notificación de Windows al terminar?', avisos,
                      N.MODOS.index(cfg.get('aviso', 'siempre')) + 1 if cfg.get('aviso', 'siempre') in N.MODOS else 1)
        cfg['aviso'] = N.MODOS[a]
        ok, msg = P.crear(nueva)
        if ok:
            ui.ok(f'Programado {P.describir(nueva)}. Próxima descarga: {msg}.')
            ui.info('El ordenador tiene que estar encendido y con tu sesión iniciada. Si está apagado a esa hora, '
                    'se hará al encenderlo.')
        else:
            ui.error(msg)
            ui.info('Puedes volver a intentarlo desde el menú, en «Programación».')
            nueva = {'frecuencia': 'manual'}
    else:
        P.borrar()
        ui.ok('Sin programación: lanza la descarga desde el acceso directo «Control SII» cuando quieras.')
    cfg['programacion'] = nueva


# ---------------------------------------------------------------- resumen
def final(cfg, primera):
    ui.titulo('Configuración terminada')
    ui.texto(f'Carpeta: [bold]{cfg["carpeta_datos"]}[/]')
    ui.texto(f'Desde: {cfg["desde"][5:]}/{cfg["desde"][:4]}')
    ui.texto(f'Sociedades: {len(cfg["sociedades"])}')
    ui.texto(f'Descarga automática: {P.describir(cfg.get("programacion"))}')
    if primera and cfg['sociedades']:
        ui.texto()
        ui.info('La primera descarga puede tardar bastante si hay muchos años y sociedades: se piden todos los meses.')
