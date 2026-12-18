"""Ayuda dentro del programa: temas cortos, en lenguaje llano, con las rutas reales de este ordenador.

Un solo contenido (guia) para las dos pantallas: la ventana lo pinta con su propio estilo y la consola lo convierte en
texto (temas). Cada tema son bloques: párrafos ('p'), subtítulos ('h'), listas ('lista'), pasos numerados ('pasos'),
notas destacadas ('nota') y tablas pequeñas ('tabla'). Dentro del texto: **negrita**, `ruta o cifra` y [[tecla]].
"""
import os
import re
import webbrowser

from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from controlsii import __version__
from controlsii import config as C
from controlsii import ui

GUIA = 'https://github.com/alvarovillasclaras/control-sii#readme'


def _rutas(cfg):
    r = (cfg or {}).get('rutas') or {}
    return {
        'datos': (cfg or {}).get('carpeta_datos') or '(sin configurar)',
        'descargas': r.get('descargas_aeat') or '(sin configurar)',
        'libros': r.get('libros_contables') or '(sin configurar)',
        'informes': r.get('informes') or '(sin configurar)',
        'config': C.ruta_config(),
        'festivos': os.path.join(os.path.dirname(C.ruta_config()), 'festivos_adicionales.txt'),
        'indice': C.DIR_INDICE,
    }


def _tema(clave, titulo, resumen, bloques, ir=None):
    """ir: [opción del menú, tipo] para el botón que la abre desde la ayuda."""
    return {'clave': clave, 'titulo': titulo, 'resumen': resumen, 'bloques': [list(b) for b in bloques], 'ir': ir}


def _tabla(columnas, *filas):
    return ('tabla', {'columnas': list(columnas), 'filas': [list(f) for f in filas]})


def guia(cfg):
    """La ayuda entera, por grupos y temas."""
    r = _rutas(cfg)
    return [
        {'grupo': 'Empezar', 'temas': [
            _tema('que-hace', 'Qué hace Control SII',
                  'Descarga de Hacienda lo que el SII tiene de tus sociedades y lo compara con tu contabilidad', [
                      ('p', 'Control SII pide a la sede electrónica de la AEAT, con el certificado de cada sociedad, lo que '
                            'Hacienda tiene registrado en el SII:'),
                      ('lista', ['las facturas **emitidas** y **recibidas** que habéis enviado;',
                                 'las facturas que **tus proveedores han declarado** a nombre de tus sociedades.']),
                      ('p', 'Lo deja en Excel, por sociedad y consolidado, y puede hacerlo solo cada día, cada semana o cada '
                            'mes.'),
                      ('p', 'Si además le das el **libro de IVA** de tu programa contable, lo compara con el SII y te dice '
                            'qué facturas no se han enviado, cuáles llegaron fuera de plazo y cuáles tienen otro importe.'),
                      ('nota', '**Solo consulta**: nunca envía, modifica ni presenta nada en la AEAT ni en tu contabilidad.'),
                      ('p', 'Control SII %s · hecho por Álvaro Villasclaras · licencia MIT. No es una herramienta oficial '
                            'de la AEAT ni está respaldada por ella.' % __version__)]),
            _tema('primeros-pasos', 'Primeros pasos', 'De la instalación a la primera comparación', [
                ('pasos', ['**Configura** en «Volver a configurar»: la carpeta donde guardarlo todo, desde cuándo descargar '
                           '(por defecto, julio de 2017, cuando empezó el SII), las sociedades (salen solas las que tienen '
                           'certificado en este ordenador) y si quieres que descargue solo.',
                           '**Descarga** en «Descargar de Hacienda». La primera vez de cada sociedad tarda unos minutos; '
                           'después solo pide lo que falta.',
                           '**Deja el libro de IVA** de tu programa contable en `%s`, dentro de la carpeta de cada sociedad '
                           'o en la raíz si trae todas.' % r['libros'],
                           '**Compara** en «Comparar con mi contabilidad» y revisa lo que te señala.']),
                ('p', 'Mientras tanto, «Inicio» te enseña de un vistazo qué meses tienes descargados de cada sociedad.')],
                ir=['configurar', 'vista']),
            _tema('tus-datos', 'Tus datos no salen de tu ordenador', 'Con quién se conecta Control SII y con quién no', [
                ('nota', '**Todo se trabaja en local**: las facturas, los libros de IVA, los Excel y los certificados se '
                         'quedan en tu ordenador. Control SII no tiene servidor, ni cuentas, ni nube.'),
                ('lista', ['**Con la AEAT**, para pedir los libros de tus sociedades con su certificado. Windows usa el '
                           'certificado sin que el programa lea, copie ni guarde su clave privada.',
                           '**Con GitHub**, para ver si hay una versión nueva. Al instalar o actualizar se baja también el '
                           'propio programa y lo que necesita para funcionar (Python y sus librerías).',
                           '**Si trabajas en equipo**, los datos van a la carpeta compartida que elijas, y a ningún otro sitio.',
                           '**«Enviar un problema»** prepara un informe con los datos tapados y lo abre en tu correo: solo '
                           'sale si tú lo envías.']),
                ('p', 'Lo descargado se guarda sin cifrar, para que puedas abrirlo con Excel. Para protegerlo, cifra el disco '
                      'con BitLocker y, si usas una carpeta compartida, deja que la proteja SharePoint u OneDrive.'),
                ('p', 'Para que las pantallas vayan rápidas aunque haya cientos de miles de facturas, Control SII guarda '
                      'además un **índice** (una copia para consultar) en la carpeta local de tu usuario. Tampoco sale de '
                      'tu ordenador ni se comparte, y se puede borrar sin perder nada: se rehace solo a partir de lo '
                      'descargado.')]),
        ]},
        {'grupo': 'Pantallas', 'temas': [
            _tema('inicio', 'Inicio', 'Qué tienes descargado de cada sociedad, de un vistazo', [
                ('p', 'Cada fila es una sociedad y cada casilla, un mes del año en curso:'),
                _tabla(['Casilla', 'Qué quiere decir'],
                       ['Descargado', 'ya tienes de Hacienda lo registrado en el SII ese mes'],
                       ['Último mes cerrado', 'el último mes que ya no cambia: un mes se cierra el día 16 del siguiente'],
                       ['Falta', 'falta descargarlo, o aún no estaba cerrado cuando se descargó'],
                       ['Mes en curso', 'el mes de hoy, que sigue abierto'],
                       ['No está en el SII', 'la AEAT dice que la sociedad no está dada de alta en el SII']),
                ('p', 'Al lado tienes cuándo fue la **última descarga** y cómo terminó, la **descarga automática** que '
                      'tienes programada y el botón **Descargar lo pendiente**, que descarga todas las sociedades.'),
                ('nota', 'Pasa el ratón por una casilla para ver de qué mes es.')], ir=['inicio', 'vista']),
            _tema('descargar', 'Descargar de Hacienda', 'Pide a la AEAT los meses pendientes', [
                ('h', 'Qué se descarga'),
                ('lista', ['**La primera vez**, todos los meses desde la fecha que elegiste. Puede tardar un rato.',
                           '**Después, solo lo que falta**: el mes en curso, los meses que aún no estaban cerrados y el '
                           'último mes cerrado, por si hubo cambios.',
                           '**Una vez al mes**, una revisión más profunda: vuelve a bajar los 12 últimos meses cerrados, '
                           'por si hubo correcciones tardías.',
                           '**Facturas de proveedores**: siempre los 12 últimos meses.']),
                ('h', 'Todas o solo algunas'),
                ('p', 'Por defecto descarga todas las sociedades. Con **Elegir** marcas las que quieras, por ejemplo la '
                      'que va atrasada. Descargar solo algunas no cuenta como la revisión profunda del mes: esa se hace en '
                      'la siguiente descarga de todas.'),
                ('h', 'Mientras descarga'),
                ('p', 'Ves qué sociedad, qué libro y qué mes está pidiendo, una barra que avanza con cada mes y cuánto '
                      'tiempo lleva. Puedes moverte por el programa: en el menú, «Descargar de Hacienda» lleva un punto y '
                      'por qué sociedad va, y el título de la ventana también lo dice, así que se ve en la barra de tareas '
                      'aunque la minimices. No cierres la ventana hasta que termine.'),
                ('h', 'Cómo termina cada sociedad'),
                _tabla(['Estado', 'Qué quiere decir'],
                       ['Correcta', 'se ha descargado todo lo pendiente'],
                       ['Con avisos', 'se ha descargado, pero algún mes dio error o un Excel estaba abierto'],
                       ['Fuera del SII', 'la AEAT dice que no está dada de alta en el SII, así que no se descarga'],
                       ['Sin certificado', 'no hay en Windows un certificado vigente de esa sociedad'],
                       ['Con error', 'no se ha podido terminar: el resultado de abajo dice por qué'],
                       ['Sin terminar', 'la descarga se cortó mientras iba por ella'])], ir=['descargar', 'vista']),
            _tema('comparar', 'Comparar con mi contabilidad', 'Cruza el SII con tu libro de IVA y te dice qué revisar', [
                ('h', 'El libro de IVA'),
                ('p', 'Exporta el libro de IVA de tu programa contable (Excel `.xlsx` o `.xls`, o CSV) y déjalo en `%s`: '
                      'dentro de la carpeta de cada sociedad, o en la raíz si el fichero trae todas.' % r['libros']),
                ('p', 'Reconoce el formato de los programas más usados: a3, Sage, ContaSol, Holded, Odoo, Business '
                      'Central, NetSuite, SAP o el modelo de la AEAT, entre otros. La primera vez que ve un formato te '
                      'enseña qué columna ha encontrado para cada dato y te deja corregirla; después lo recuerda.'),
                ('h', 'El resultado'),
                _tabla(['Resultado', 'Qué quiere decir'],
                       ['Correcta', 'está en el SII con los mismos importes (con 2 céntimos de margen)'],
                       ['Importe distinto', 'está en el SII, pero la cuota o el total no coinciden'],
                       ['Pendiente en plazo', 'aún no está en el SII, pero no han pasado 4 días hábiles'],
                       ['Fuera de plazo', 'no está en el SII y ya han pasado más de 4 días hábiles'],
                       ['Solo en el SII', 'está en el SII pero no en tu libro de IVA'],
                       ['Proveedor que no tenemos', 'un proveedor la ha declarado a tu nombre y no está en tu contabilidad']),
                ('p', 'La pantalla enseña la última comparación, con una barra por tipo y la lista de facturas para '
                      'revisar. **Comparar de nuevo** la repite con los libros que haya en la carpeta. El informe Excel '
                      'queda en `%s`.' % r['informes'])], ir=['comparar', 'vista']),
            _tema('intragrupo', 'Cruce intragrupo', 'Lo que una sociedad emitió a otra del grupo frente a lo que la otra '
                                                    'tiene recibido', [
                ('p', 'Elige desde y hasta (por fecha de expedición) y pulsa **Cruzar**. Usa lo ya descargado: no '
                      'consulta a Hacienda. Empareja por número de factura, sin espacios, signos ni ceros a la izquierda; '
                      'lo que no casa así lo intenta casar por fecha e importe.'),
                _tabla(['Resultado', 'Qué quiere decir'],
                       ['Cuadra', 'la emitida y la recibida coinciden'],
                       ['Importe distinto', 'casan por número, pero no por importe'],
                       ['Fecha distinta', 'casan por número, pero no por fecha'],
                       ['Número distinto', 'casan por fecha e importe, con el número escrito de otra forma'],
                       ['Solo emitida', 'la emisora la tiene y la receptora no'],
                       ['Solo recibida', 'la receptora la tiene y la emisora no'])], ir=['intragrupo', 'vista']),
            _tema('datos', 'Datos descargados', 'Las facturas del SII, con filtros, y su Excel para una auditoría o una '
                                                'inspección', [
                ('lista', ['**Libro**: emitidas, recibidas o las dos.',
                           '**Sociedad**: una o todas.',
                           '**Fechas**: por periodo de liquidación, por fecha de expedición o por registro en el SII. En '
                           '«Desde» y «Hasta» vale un mes (`2026/01`), un día (`15/01/2026`) o un año.',
                           '**Buscar**: por número de factura, NIF o nombre.']),
                ('p', 'Arriba tienes el total de facturas, base, IVA y total; las anuladas no suman. En pantalla se ven las '
                      '500 primeras.'),
                ('p', '**Exportar a Excel** saca todas las filtradas, si quieres con el desglose por tipo de IVA, y una hoja '
                      'de procedencia: qué se pidió, de qué descarga sale cada dato y qué puede faltar.')],
                ir=['datos', 'vista']),
            _tema('estadisticas', 'Estadísticas', 'Lo que dice el SII descargado, no la contabilidad', [
                ('p', 'Por periodo de liquidación y sin las anuladas, para una sociedad o todas:'),
                ('lista', ['**IVA según el SII**: por mes y sociedad, el repercutido, el recargo, el IVA autoliquidado '
                           '(inversión del sujeto pasivo e intracomunitarias), el deducible y el resultado. Sirve para '
                           'cuadrar con el 303 o el 322.',
                           '**Plazos de envío**: emitidas, 4 días hábiles desde la expedición; recibidas, 4 desde el '
                           'registro contable y antes del día 16 del mes siguiente (en 2017 eran 8).',
                           '**Clientes y proveedores** principales, marcando los del grupo.',
                           '**Estado en la AEAT y cuadre**: correctas, con errores y anuladas, y qué parte han contrastado '
                           'ya tus clientes y proveedores.']),
                ('nota', 'La posible sanción por retraso es orientativa: un 0,5 % del importe de cada factura llevada tarde, '
                         'con un mínimo de 300 € y un máximo de 6.000 € por trimestre y sociedad (art. 200.3 de la LGT).')],
                ir=['estadisticas', 'vista']),
            _tema('sociedades', 'Sociedades y certificados', 'Qué certificado usa cada sociedad y hasta cuándo vale', [
                _tabla(['Estado', 'Qué quiere decir'],
                       ['Vale hasta', 'el certificado está vigente'],
                       ['Caduca en N días', 'caduca en 30 días o menos: renuévalo a tiempo'],
                       ['Caducado', 'ya no vale: esa sociedad no se descarga hasta que pongas uno nuevo'],
                       ['Sin certificado', 'no hay en Windows ninguno de esa sociedad'],
                       ['Windows no lo da por bueno', 'no viene de una entidad de confianza o no sirve para identificarse; '
                                                      'la AEAT puede rechazarlo']),
                ('p', 'Si una sociedad tiene varios certificados, se usa uno que Windows dé por bueno y, entre esos, el que '
                      'más tarde caduca.'),
                ('p', 'Debajo salen los certificados de otras sociedades que hay en este ordenador y no tienes '
                      'configuradas: puedes añadirlas en «Volver a configurar».'),
                ('nota', 'Si usas un gestor de certificados que los publica solo mientras está abierto, ábrelo antes de '
                         'descargar.')], ir=['sociedades', 'vista']),
        ]},
        {'grupo': 'Ajustes', 'temas': [
            _tema('automatica', 'Descarga automática', 'Que la descarga se haga sola, sin abrir el programa', [
                ('p', 'Elige cada cuánto (cada día, cada semana o cada mes), a qué hora y si quieres un aviso al terminar: '
                      'siempre, con el resumen; solo si hay algo que revisar; o nunca. Pulsando el aviso se abre el informe.'),
                ('p', 'Se programa en el Programador de tareas de Windows, como «Control SII» con tu usuario al lado: en un '
                      'ordenador compartido cada persona tiene la suya. El ordenador tiene que estar encendido, con tu '
                      'sesión iniciada y con internet; si estaba apagado a esa hora, se hace al encenderlo.')],
                ir=['programar', 'flujo']),
            _tema('configurar', 'Volver a configurar', 'La carpeta, las sociedades y si este ordenador descarga o consulta', [
                ('pasos', ['**Carpeta**: dónde guardar las descargas, los libros y los informes. Aquí también eliges si '
                           'este ordenador descarga o solo consulta lo que descarga tu equipo.',
                           '**Desde cuándo**: el primer mes que se descarga.',
                           '**Sociedades**: las que tienen certificado en este ordenador salen solas; también puedes añadir '
                           'una por su NIF.',
                           '**Descarga automática**: cada cuánto y a qué hora.',
                           '**Revisar y guardar**: nada se guarda hasta este paso.'])], ir=['configurar', 'vista']),
            _tema('equipo', 'Trabajar en equipo', 'Un ordenador descarga y los demás consultan', [
                ('p', '**El ordenador que descarga** es el que tiene los certificados. Su carpeta de datos tiene que estar en '
                      'una carpeta compartida: una biblioteca de SharePoint o los archivos de un canal de Teams, '
                      'sincronizada con OneDrive, o una unidad de red. Al terminar cada descarga y cada comparación deja ahí '
                      'lo que los demás necesitan, en la subcarpeta `.control-sii`, que no hay que tocar.'),
                ('p', '**Los demás** instalan Control SII y, en «Volver a configurar», eligen «Consulta lo que descarga mi '
                      'equipo» y la carpeta compartida. Ven el inicio, los datos descargados, la última comparación, el '
                      'cruce intragrupo y los certificados del ordenador que descarga, y sacan sus propios Excel, que se '
                      'guardan en su carpeta Documentos. No descargan, no programan ni comparan: así nadie pisa los ficheros '
                      'de otro. Mientras descarga el otro ordenador, el Inicio lo dice.'),
                ('nota', 'Para que otro ordenador pase a descargar, configúralo como el que descarga, con la misma carpeta, '
                         'y el anterior como consulta. Si los dos descargan, se pisarán los ficheros.')],
                ir=['configurar', 'vista']),
            _tema('actualizar', 'Actualizaciones', 'Las versiones nuevas llegan solas', [
                ('p', 'Al abrirse, y luego cada 4 horas si la dejas abierta, Control SII mira si hay una versión nueva. Si la '
                      'hay, te la ofrece arriba con lo que trae. '
                      '**Actualizar ahora** abre una ventanita con el progreso, cierra esta y vuelve a abrir Control SII con '
                      'la versión nueva. Tu configuración y tus datos no cambian.'),
                ('p', 'Si hay una descarga en marcha, espera a que termine. Con **Más tarde** te lo vuelve a ofrecer la '
                      'próxima vez que abras el programa.')]),
        ]},
        {'grupo': 'Problemas', 'temas': [
            _tema('problemas', 'Problemas frecuentes', 'Lo que suele pasar y qué hacer', [
                ('h', 'Sin certificado'),
                ('p', 'El certificado de esa sociedad no está en Windows o ha caducado. Si usas un gestor de certificados que '
                      'los publica solo mientras está abierto, ábrelo antes de descargar.'),
                ('h', 'No está en el SII'),
                ('p', 'La AEAT contesta que esa sociedad no está dada de alta en el SII y queda como fuera del SII, sin '
                      'descargar (solo cuesta una consulta). No es un error: si no va a estarlo, quítala en «Volver a '
                      'configurar».'),
                ('h', 'Un Excel no se ha actualizado'),
                ('p', 'Estaba abierto durante la descarga. Ciérralo: se actualizará en la siguiente.'),
                ('h', 'No reconoce mi libro de IVA'),
                ('p', 'Tiene que tener una fila de títulos con, al menos, número de factura, fecha, NIF, base y cuota. Vale el '
                      '`.xls` antiguo y el `.xlsx` con un libro en cada hoja. Si las columnas se detectaron mal, al comparar '
                      'te deja corregirlas.'),
                ('h', 'Me salen muchas «fuera de plazo»'),
                ('p', 'Mira si el libro está en la carpeta de la sociedad correcta, o si incluye meses que aún no se han '
                      'descargado del SII (el aviso de la comparación te lo indica). Si una factura sí se envió, revisa el '
                      'número: se compara sin espacios ni signos, pero tiene que ser el mismo.'),
                ('h', 'Qué festivos cuenta el plazo'),
                ('p', 'Los nacionales, calculados para cualquier año (incluido el Viernes Santo). Para descontar también los '
                      'de tu comunidad o tu municipio, escribe una fecha por línea (`2027-02-28`) en `%s`.' % r['festivos']),
                ('nota', 'Si nada de esto lo resuelve, usa «Enviar un problema».')]),
            _tema('enviar', 'Enviar un problema', 'Un informe del fallo, para que lo envíes tú', [
                ('p', 'Cuenta qué ha pasado en el cuadro grande (Intro cambia de línea; [[Ctrl]] + [[Intro]] acepta). Control '
                      'SII añade la versión, el Windows, el último error y el registro de la última descarga, con los NIF, '
                      'los nombres de las sociedades, las direcciones de correo y tu usuario de Windows tapados.'),
                ('p', 'Te enseña el informe entero y, si quieres, lo abre en tu correo (en Outlook, con el informe adjunto). '
                      'Nada sale de tu ordenador hasta que pulses «Enviar».')], ir=['problema', 'flujo']),
            _tema('carpetas', 'Dónde está cada cosa', 'Las carpetas de este ordenador', [
                _tabla(['Qué', 'Dónde'],
                       ['Descargas del SII', '`%s`' % r['descargas']],
                       ['Libros contables', '`%s`' % r['libros']],
                       ['Informes', '`%s`' % r['informes']],
                       ['Configuración', '`%s`' % r['config']],
                       ['Festivos adicionales', '`%s`' % r['festivos']],
                       ['Índice de las facturas', '`%s`' % r['indice']]),
                ('p', 'En las descargas, cada sociedad tiene su carpeta con dos CSV (emitidas y recibidas) y un Excel con el '
                      'análisis. En «00. CONSOLIDADO» están todas juntas.'),
                ('p', 'El índice es solo de este ordenador: si lo borras, se rehace la próxima vez que abras «Datos '
                      'descargados», «Estadísticas» o el cruce intragrupo.')], ir=['carpeta', 'accion']),
            _tema('teclado', 'Teclado', 'Para hacerlo todo sin ratón', [
                _tabla(['Tecla', 'Qué hace'],
                       ['[[Tab]] y [[Mayús]] + [[Tab]]', 'pasa al siguiente control o vuelve al anterior'],
                       ['[[Intro]]', 'acepta la respuesta o pulsa el botón marcado'],
                       ['[[Ctrl]] + [[Intro]]', 'acepta en un cuadro de texto grande'],
                       ['[[Espacio]]', 'marca o desmarca una casilla'],
                       ['[[↑]] [[↓]]', 'eligen en una lista de opciones'],
                       ['[[Esc]]', 'cancela una pantalla con preguntas; lo ya guardado se mantiene']),
                ('p', 'Irte a otra opción del menú con una pregunta sin contestar también la cancela.')]),
        ]},
    ]


# ------------------------------------------------------------------ la consola: el mismo contenido, en texto
def _rich(texto):
    """**negrita**, `ruta` y [[tecla]] en marcas de Rich; el resto, escapado."""
    out = []
    for p in re.split(r'(\*\*[^*]+\*\*|`[^`]+`|\[\[[^\]]+\]\])', texto):
        if p.startswith('**') and p.endswith('**') and len(p) > 4:
            out.append('[bold]%s[/]' % ui.escape(p[2:-2]))
        elif p.startswith('`') and p.endswith('`') and len(p) > 2:
            out.append('[bold]%s[/]' % ui.escape(p[1:-1]))
        elif p.startswith('[[') and p.endswith(']]'):
            out.append(ui.escape(p[2:-2]))
        else:
            out.append(ui.escape(p))
    return ''.join(out)


def _texto(tema):
    lineas = []
    for tipo, c in tema['bloques']:
        if tipo == 'h':
            lineas += ['', '[bold]%s[/]' % _rich(c)]
        elif tipo == 'p':
            lineas.append(_rich(c))
        elif tipo == 'nota':
            lineas += ['', '[grey62]%s[/]' % _rich(c)]
        elif tipo == 'lista':
            lineas += ['  • ' + _rich(x) for x in c]
        elif tipo == 'pasos':
            lineas += ['  %d. %s' % (i, _rich(x)) for i, x in enumerate(c, 1)]
        elif tipo == 'tabla':
            lineas += ['  • [bold]%s[/]: %s' % (_rich(f[0]), ' · '.join(_rich(x) for x in f[1:])) for f in c['filas']]
    return '\n'.join(lineas).strip('\n')


def temas(cfg):
    """La ayuda de la consola: (título, texto) por tema y, al final, la guía en internet."""
    lista = [(t['titulo'], _texto(t)) for g in guia(cfg) for t in g['temas']]
    return lista + [('Ver la guía completa en internet', None)]


def mostrar(cfg=None):
    cfg = cfg if cfg is not None else C.cargar()
    lista = temas(cfg)
    while True:
        ui.titulo('Ayuda', 'Elige un tema, o 0 para volver')
        ui.texto()
        for i, (t, _) in enumerate(lista, 1):
            ui.texto(f'  [bold]{i}[/]  {t}')
        ui.texto()
        r = ui.preguntar('Tema (0 para volver)', '0')
        if not r.isdigit() or not 0 <= int(r) <= len(lista):
            ui.error(f'Escribe un número del 0 al {len(lista)}.')
            continue
        if int(r) == 0:
            return 0
        titulo, cuerpo = lista[int(r) - 1]
        if cuerpo is None:
            webbrowser.open(GUIA)
            ui.ok(f'Abierta en el navegador: {GUIA}')
        else:
            ui.titulo(titulo)
            ui.consola.print()
            _cuerpo(cuerpo)
        ui.pausa()


def _cuerpo(cuerpo):
    """Pinta un tema: párrafos con margen y listas («1. …», «- …») con sangría francesa, para que al partir
    una línea larga el texto siga alineado y no vuelva a la columna 0."""
    for linea in cuerpo.strip('\n').split('\n'):
        m = re.match(r'^(\s*)(\d+\.|[-•])\s+(.*)$', linea)
        if m:
            g = Table.grid(padding=(0, 1))
            g.add_column(width=len(m.group(2)), justify='right', no_wrap=True)
            g.add_column(ratio=1)
            g.add_row(m.group(2), Text.from_markup(m.group(3)))
            ui.consola.print(Padding(g, (0, 2, 0, 2 + len(m.group(1)))))
        else:
            sang = len(linea) - len(linea.lstrip(' '))
            ui.consola.print(Padding(Text.from_markup(linea.strip()), (0, 2, 0, 2 + sang)) if linea.strip() else '')
