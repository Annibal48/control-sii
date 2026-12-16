"""Asistente de configuración: carpeta, desde cuándo, sociedades y certificados, y programación."""
import os
import re

from controlsii import certificados as CERT
from controlsii import config as C
from controlsii import notificar as N
from controlsii import programar as P
from controlsii import ui
from controlsii.nif import validar

TOTAL = 4


def ejecutar():
    cfg = C.cargar() or C.nueva()
    primera = not C.existe()
    ui.titulo('Control SII · Configuración',
              'Te haré unas preguntas. Pulsa Intro para aceptar lo que aparece entre paréntesis.')
    paso_carpeta(cfg)
    paso_desde(cfg)
    paso_sociedades(cfg)
    C.guardar(cfg)
    C.sincronizar_sociedades(cfg)
    paso_programacion(cfg)
    C.guardar(cfg)
    final(cfg, primera)
    return cfg


# ---------------------------------------------------------------- 1. carpeta
def paso_carpeta(cfg):
    ui.paso(1, TOTAL, 'Dónde guardar las descargas')
    actual = cfg.get('carpeta_datos')
    sugerida = actual or os.path.join(os.path.expanduser('~'), 'Documents', 'Control SII')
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
            carpeta = ui.preguntar('Escribe la ruta de la carpeta', sugerida).strip('"')
            if carpeta and os.path.isabs(os.path.expandvars(carpeta)):
                carpeta = os.path.expandvars(carpeta)
                break
            ui.error('Escribe una ruta completa, por ejemplo D:\\Fiscal\\Control SII')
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
        m = re.fullmatch(r'(\d{4})(?:[-/](\d{1,2}))?', r)
        if m and 2017 <= int(m.group(1)) <= 2100 and 1 <= int(m.group(2) or 1) <= 12:
            y, mes = int(m.group(1)), int(m.group(2) or 1)
            if (y, mes) < (2017, 7):
                y, mes = 2017, 7
            cfg['desde'] = '%04d-%02d' % (y, mes)
            break
        ui.error('Escribe un año desde 2017, por ejemplo 2019.')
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
        ui.texto(f'He encontrado {len(disponibles)} certificado(s) de sociedades:')
        filas = []
        for i, c in enumerate(disponibles, 1):
            marca = '•' if (not actuales or c['nif'] in actuales) else ' '
            filas.append([f'{marca} {i}', c['nif'], c['nombre'][:45], c['hasta'].strftime('%d/%m/%Y'), CERT.estado_texto(c)])
        ui.tabla(['', 'NIF', 'Sociedad', 'Caduca', ''], filas)
        defecto = 'todos' if not actuales else ','.join(str(i) for i, c in enumerate(disponibles, 1) if c['nif'] in actuales) or 'ninguno'
        idx = ui.elegir_varios('¿Cuáles quieres descargar? (números separados por comas, «todos» o «ninguno»)', len(disponibles), defecto)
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
    # carpetas: se conservan las que ya tenían; las nuevas, numeradas a continuación
    usados = [s['carpeta'] for s in sociedades if s.get('carpeta')]
    n = max([int(m.group(1)) for u in usados for m in [re.match(r'^(\d+)\.', u)] if m] or [0])
    for s in sociedades:
        if not s.get('carpeta'):
            n += 1
            s['carpeta'] = C.nombre_carpeta(n, s['nombre'])
    cfg['sociedades'] = sociedades
    if sociedades:
        ui.ok(f'{len(sociedades)} sociedad(es) configurada(s).')


# ---------------------------------------------------------------- 4. programación
def paso_programacion(cfg):
    ui.paso(4, TOTAL, 'Cuándo descargar automáticamente')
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
            r = ui.preguntar('¿A qué hora? (HH:MM)', prog.get('hora', '09:00'))
            m = re.fullmatch(r'(\d{1,2})[:.h]?(\d{2})?', r)
            if m and int(m.group(1)) < 24 and int(m.group(2) or 0) < 60:
                nueva['hora'] = '%02d:%02d' % (int(m.group(1)), int(m.group(2) or 0))
                break
            ui.error('Escribe la hora así: 09:00')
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
