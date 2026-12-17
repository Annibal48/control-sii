"""«Comparar con mi contabilidad»: lee los libros de IVA de «2. Libros contables», los cruza con el SII y hace el informe."""
import os
from datetime import date

from controlsii import config as C
from controlsii import cruce as X
from controlsii import informe as INF
from controlsii import libros as L
from controlsii import ui
from controlsii.ui import escape as _e

ETIQ_LIBRO = {'E': 'Emitidas', 'R': 'Recibidas', 'columna': 'Las dos (según una columna)'}


def _corregir_columnas(fmt):
    """Deja al usuario cambiar la columna de cada dato."""
    cols = fmt.cabecera
    opciones = ['(no está en el fichero)'] + ['%s   [dim]%s[/]' % (_e(str(c or '(sin título)')), _e(_muestra(fmt, i)))
                                             for i, c in enumerate(cols)]
    for campo, (etiq, oblig, _) in L.CAMPOS.items():
        actual = fmt.columnas.get(campo)
        if isinstance(actual, list):
            actual = actual[0]
        defecto = 1 if actual is None else actual + 2
        i = ui.elegir('%s%s' % (etiq, '' if oblig else ' (opcional)'), opciones, defecto)
        if i == 0:
            fmt.columnas.pop(campo, None)
        else:
            previo = fmt.columnas.get(campo)
            if isinstance(previo, list) and previo and previo[0] == i - 1:
                continue  # se deja la suma de columnas detectada
            fmt.columnas[campo] = [i - 1] if campo in L.MULTIPLES else i - 1


def _muestra(fmt, i):
    for f in fmt.filas:
        if i < len(f) and f[i] not in (None, ''):
            v = f[i]
            return v.strftime('%d/%m/%Y') if hasattr(v, 'strftime') else str(v)[:25]
    return ''


def _mostrar(fmt):
    filas = []
    for campo, (etiq, oblig, _) in L.CAMPOS.items():
        if campo not in fmt.columnas and not oblig:
            continue
        ej = ', '.join((v.strftime('%d/%m/%Y') if hasattr(v, 'strftime') else str(v))[:18] for v in fmt.ejemplo(campo))
        filas.append([etiq, _e(fmt.nombre_columnas(campo)) or '[red]no encontrada[/]', _e(ej)])
    ui.tabla(['Dato', 'Columna del fichero', 'Ejemplo'], filas)


def _preguntar_valores_libro(fmt):
    """Pregunta qué libro es cada valor de la columna emitida/recibida que no se reconoce solo (p. ej. «Nota de crédito»)."""
    valores = fmt.valores_libro()
    conocidos = [(v, l) for v, l in valores.items() if l]
    if conocidos:
        ui.texto('Columna «%s»:' % _e(str(fmt.cabecera[fmt.columnas['libro']])))
        for v, l in conocidos:
            ui.info('  %s → %s' % (_e(v), {'E': 'emitidas', 'R': 'recibidas', '-': 'no es una factura'}[l]))
    for v, l in valores.items():
        if l:
            continue
        n = sum(1 for f in fmt.filas if fmt.columnas['libro'] < len(f) and str(f[fmt.columnas['libro']]).strip() == v)
        k = ui.elegir('«%s» (%d filas) es…' % (_e(v), n),
                      ['Factura emitida (venta o abono a cliente)', 'Factura recibida (compra o abono de proveedor)',
                       'No es una factura (no leer)'], 1)
        fmt.mapa_libro[L.norm_txt(v)] = 'ER-'[k]


def _confirmar_sociedades(fmt, sociedades, interactivo, siempre=False):
    """Relaciona los valores de la columna «Sociedad» con las sociedades configuradas. Devuelve avisos."""
    asig = fmt.asignar_sociedades(sociedades)
    if not asig:
        return []
    nom = {s['nif']: s['nombre'] for s in sociedades}
    dudosos = [v for v, (d, _, auto) in asig.items() if d is None]
    if interactivo and (siempre or dudosos):
        ui.texto()
        ui.texto('Columna «%s»: ¿de qué sociedad es cada valor?' % _e(str(fmt.cabecera[fmt.columnas['sociedad']])))
        ui.tabla(['', 'En el fichero', 'Filas', 'Sociedad'],
                 [[i + 1, _e(v), n, nom.get(d, '[dim]no es de mis sociedades[/]' if d == '-' else '[red]¿?[/]')]
                  for i, (v, (d, n, _)) in enumerate(asig.items())], justificar={2: 'right'})
        valores = list(asig)
        if dudosos or not ui.si_no('¿Es correcto?', True):
            opciones = [s['nombre'] for s in sociedades] + ['No es de ninguna de mis sociedades']
            cambiar = [v for v in valores if asig[v][0] is None]
            if not dudosos or ui.si_no('¿Quieres revisar también los que ya tienen sociedad?', False):
                cambiar = valores
            for v in cambiar:
                d = asig[v][0]
                defecto = next((i + 1 for i, s in enumerate(sociedades) if s['nif'] == d), len(opciones))
                k = ui.elegir('«%s» es…' % _e(v), opciones, defecto)
                fmt.mapa_sociedad[L.norm_txt(v)] = sociedades[k]['nif'] if k < len(sociedades) else '-'
        for v, (d, _, _) in asig.items():
            fmt.mapa_sociedad.setdefault(L.norm_txt(v), d or '-')
        fmt.guardar()
        asig = fmt.asignar_sociedades(sociedades)
    sin = [(v, n) for v, (d, n, _) in asig.items() if d is None]
    return ['%d fila(s) de «%s»: no sé de qué sociedad son y no se han leído (compara desde el menú para indicarlo).'
            % (n, v) for v, n in sin]


def preparar_fichero(ruta, interactivo, hoja=None):
    """Analiza un fichero (o una de sus hojas). Devuelve (Formato, libro) o (None, motivo)."""
    try:
        fmt = L.Formato(ruta, hoja)
    except Exception as e:  # noqa: BLE001 - cualquier fallo al leer se cuenta al usuario
        return None, str(e)
    libro = fmt.libro_detectado()
    if fmt.conocido and not fmt.faltan() and libro:
        if libro == 'columna' and interactivo and None in fmt.valores_libro().values():
            _preguntar_valores_libro(fmt)  # han aparecido tipos de transacción nuevos
            fmt.guardar()
        return fmt, libro
    if not interactivo:
        return None, 'formato nuevo: ábrelo una vez desde el menú («Comparar con mi contabilidad») para indicar sus columnas'
    ui.texto()
    ui.texto('[bold]%s[/]  ·  formato nuevo (títulos en la fila %d)' % (_e(fmt.nombre_fuente), fmt.fila_titulos))
    _mostrar(fmt)
    if fmt.faltan() or not ui.si_no('¿Están bien las columnas?', True):
        _corregir_columnas(fmt)
        if fmt.faltan():
            return None, 'faltan columnas obligatorias: ' + ', '.join(L.CAMPOS[k][0] for k in fmt.faltan())
    if 'libro' not in fmt.columnas:
        opciones = ['Facturas emitidas (ventas)', 'Facturas recibidas (compras)', 'Las dos: lo indica una columna']
        defecto = 2 if libro == 'R' else 1
        k = ui.elegir('¿Qué libro es?', opciones, defecto)
        if k == 2:
            cols = ['%s   [dim]%s[/]' % (c or '(sin título)', _muestra(fmt, i)) for i, c in enumerate(fmt.cabecera)]
            fmt.columnas['libro'] = ui.elegir('¿Qué columna dice si es emitida o recibida?', cols, 1)
            libro = 'columna'
        else:
            libro = 'ER'[k]
    else:
        libro = 'columna'
    if libro == 'columna':
        _preguntar_valores_libro(fmt)
    fmt.guardar(libro if libro in 'ER' else None)
    L.recordar_libro(ruta, libro, hoja)
    ui.ok('Formato guardado: la próxima vez se leerá sin preguntar.')
    return fmt, libro


ultimo = None  # resumen del último cruce (para el aviso de Windows)


def ejecutar(cfg, programada=False, hoy=None):
    global ultimo
    ultimo = None
    hoy = hoy or date.today()
    interactivo = not programada
    rutas = cfg['rutas']
    if not programada:
        ui.titulo('Comparar con mi contabilidad')
    sociedades = cfg['sociedades']
    raiz_libros = rutas.get('libros_contables')
    if not raiz_libros:
        ui.error('No hay carpeta de libros contables configurada. Vuelve a configurar.')
        return 2
    ficheros, facturas, leidos = [], [], []
    for s in sociedades:
        ficheros += [(s, f) for f in L.ficheros_sociedad(os.path.join(raiz_libros, s['carpeta']))]
    ficheros += [(None, f) for f in L.ficheros_sociedad(raiz_libros)]  # ficheros de grupo, en la raíz
    if not ficheros:
        ui.aviso('No hay ningún libro de IVA en «%s».' % raiz_libros)
        ui.texto('Exporta de tu programa contable el libro de facturas emitidas y el de recibidas (Excel o CSV)')
        ui.texto('y déjalos en la carpeta de cada sociedad. Por ejemplo:')
        ui.texto('  [bold]%s[/]' % os.path.join(raiz_libros, sociedades[0]['carpeta'] if sociedades else '01. SOCIEDAD',
                                               'Emitidas 2026.xlsx'))
        if interactivo and os.path.isdir(raiz_libros) and ui.si_no('¿Abro la carpeta?', True):
            os.startfile(raiz_libros)
        return 0
    con_rec, vistos, confirmados = set(), set(), set()
    # un Excel puede traer cada libro en su hoja (formato de la AEAT, Odoo, A3ERP agrupado): cada hoja se lee aparte
    ficheros = [(s, ruta, hoja) for s, ruta in ficheros for hoja in L.hojas_con_libros(ruta)]
    for s, ruta, hoja in ficheros:
        fmt, libro = preparar_fichero(ruta, interactivo, hoja)
        nombre = os.path.relpath(ruta, raiz_libros) + (' · ' + hoja if hoja else '')
        if fmt is None:
            ui.aviso('%s: no se ha leído (%s).' % (_e(nombre), _e(libro)))
            leidos.append({'nif': s['nif'] if s else '', 'fichero': nombre, 'libro': '', 'facturas': 0,
                           'formato': 'no leído', 'avisos': [libro]})
            continue
        avisos_soc = []
        if 'sociedad' in fmt.columnas:
            nuevo = ruta not in confirmados and not fmt.mapa_sociedad
            avisos_soc = _confirmar_sociedades(fmt, sociedades, interactivo, siempre=nuevo)
            confirmados.add(ruta)
            for a in avisos_soc:
                if a not in vistos:
                    ui.aviso('%s: %s' % (_e(nombre), _e(a)))
                    vistos.add(a)
        if s is not None:
            destino = [s]
        elif 'sociedad' in fmt.columnas:
            destino = sociedades  # fichero de grupo: cada sociedad se queda con sus filas
        elif len(sociedades) == 1:
            destino = sociedades
        else:
            msg = 'está fuera de las carpetas de las sociedades y no tiene columna de sociedad: muévelo a la de su sociedad'
            ui.aviso('%s: %s.' % (_e(nombre), msg))
            leidos.append({'nif': '', 'fichero': nombre, 'libro': '', 'facturas': 0, 'formato': 'no leído', 'avisos': [msg]})
            continue
        for soc in destino:
            fs, avisos = L.extraer(fmt, libro, soc)
            if s is None and len(destino) > 1 and not fs:
                continue  # en el fichero de grupo no hay filas de esta sociedad
            facturas += fs
            if any(f['libro'] == 'R' for f in fs):
                con_rec.add(soc['nif'])
            leidos.append({'nif': soc['nif'], 'fichero': nombre, 'libro': ETIQ_LIBRO[libro], 'facturas': len(fs),
                           'formato': 'conocido' if fmt.conocido else 'nuevo', 'avisos': avisos})
            ui.info('%s · %s%s · %d facturas' % (nombre, ETIQ_LIBRO[libro],
                                                 ' · ' + soc['nombre'] if len(destino) > 1 or 'sociedad' in fmt.columnas else '',
                                                 len(fs)))
            for a in [a for a in avisos if a not in vistos][:5]:
                ui.aviso('   ' + a)
                vistos.add(a)
    if not facturas:
        ui.aviso('No se ha leído ninguna factura.')
        return 1
    facturas, quitadas = L.quitar_autorrepercutidas(facturas)
    for nif, n in quitadas.items():
        msg = ('%d autorrepercusión(es) de compras con inversión del sujeto pasivo en el libro de emitidas: no se comparan '
               '(en el SII van solo en recibidas).' % n)
        ui.aviso('%s: %s' % (_e(next((s['nombre'] for s in sociedades if s['nif'] == nif), nif)), msg))
        for l in leidos:
            if l['nif'] == nif and l['libro'] in ('Emitidas', ETIQ_LIBRO['columna']):
                l['avisos'].append(msg)
                break

    descargas = rutas['descargas_aeat']
    try:
        emi, rec = X.cargar_sii(descargas)
    except SystemExit:
        ui.error('Aún no hay datos del SII descargados. Descarga primero de Hacienda.')
        return 2
    desde_txt = cfg.get('desde') or C.DESDE_SII
    desde = date(int(desde_txt[:4]), int(desde_txt[5:7]), 1)
    festivos = X.festivos_nacionales(range(desde.year, hoy.year + 2))
    res, solo_sii, cobertura = X.cruzar(facturas, emi, rec, hoy, festivos, desde)
    try:
        prov = X.proveedores(descargas, facturas, hoy, con_rec, {s['nif'] for s in sociedades})
    except SystemExit:
        prov = []
    except Exception as e:  # noqa: BLE001
        ui.aviso('No se han podido revisar las facturas de proveedores: %s' % e)
        prov = []

    # un libro que casi no casa con el SII suele estar en la carpeta de otra sociedad
    nom = {s['nif']: s['nombre'] for s in sociedades}
    por_fichero = {}
    for r in res:
        k = (r['nif_tit'], r['origen'].rsplit(' (fila', 1)[0])
        t = por_fichero.setdefault(k, [0, 0])
        t[0] += 1
        t[1] += r['resultado'] in ('OK', 'Importe distinto')
    for (nif, fich), (n, casadas) in por_fichero.items():
        if n >= 20 and casadas < n * 0.2:
            msg = ('%s: solo %d de %d facturas están en el SII de %s. ¿Es el libro de otra sociedad o de un periodo '
                   'aún no descargado?' % (fich, casadas, n, nom.get(nif, nif).rstrip('.')))
            ui.aviso(msg)
            for l in leidos:
                if l['nif'] == nif and os.path.basename(l['fichero']) == fich:
                    l['avisos'].append(msg)

    dir_inf = rutas.get('informes') or os.path.join(cfg['carpeta_datos'], C.SUB_INFORMES)
    excel = os.path.join(dir_inf, 'Cruce SII-contabilidad %s.xlsx' % hoy.isoformat())
    try:
        INF.escribir(excel, res, solo_sii, prov, sociedades, leidos, cobertura, hoy)
    except PermissionError:
        from datetime import datetime
        ui.aviso('El informe de hoy está abierto en Excel: guardo una copia con la hora.')
        excel = excel.replace('.xlsx', ' %s.xlsx' % datetime.now().strftime('%H%M'))
        INF.escribir(excel, res, solo_sii, prov, sociedades, leidos, cobertura, hoy)
    logs = cfg['rutas'].get('logs') or 'logs'
    if not os.path.isabs(logs):
        logs = os.path.join(os.path.dirname(C.ruta_config()), logs)
    os.makedirs(logs, exist_ok=True)
    d = INF.resumen_json(os.path.join(logs, 'ultimo_cruce.json'), res, solo_sii, prov, sociedades, leidos, hoy, excel)
    ultimo = d
    from controlsii import equipo
    equipo.publicar(cfg, cruce=d, certs=False)  # para los ordenadores que consultan esta carpeta
    resumen(d, excel)
    if interactivo and ui.si_no('¿Abro el informe?', True):
        os.startfile(excel)
    return 0


def resumen(d, excel):
    t = d['totales']
    ui.texto()
    ui.tabla(['', 'Facturas'], [
        ['Facturas de la contabilidad revisadas', t['facturas']],
        ['[green]Correctas[/]', t['ok']],
        ['[yellow]Importe distinto[/]', t['importe_distinto']],
        ['Pendientes de enviar (en plazo)', t['pendientes_en_plazo']],
        ['[red]Fuera de plazo[/]', t['fuera_de_plazo']],
        ['Solo en el SII', t['solo_en_sii']],
        ['[red]De proveedores que no tenemos[/]', t['proveedores_no_tenemos']],
    ], justificar={1: 'right'})
    if t['fuera_de_plazo'] == 0 and t['importe_distinto'] == 0:
        ui.ok('Todo lo de la contabilidad está en el SII.')
    ui.texto('Informe: [bold]%s[/]' % excel)
