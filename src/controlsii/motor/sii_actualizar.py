# -*- coding: utf-8 -*-
"""Orquestador de la descarga de libros SII.

  python3 sii_actualizar.py periodos  --base <copia de '01. Descargas AEAT'> --nif B00000001 [--hoy AAAA-MM-DD]
  python3 sii_actualizar.py aplicar   --base <copia> --descarga <SII_descarga_*.json> --out <salida>
                                       [--conclusiones conclusiones.txt] [--sin-consolidado] [--hoy AAAA-MM-DD]
                                       [--consolidado-al-final]
  python3 sii_actualizar.py consolidar --base <copia> --out <salida> [--publicar]   (tras aplicar --consolidado-al-final)
  python3 sii_actualizar.py conclusiones --xlsx <libro generado> --txt conclusiones.txt

'base' es una copia local de la carpeta 01. Descargas AEAT con, al menos: SII_control_descargas.csv,
CONSOLIDADO/SII_Sociedades.csv, la carpeta de la sociedad (sus 3 ficheros) y, para el consolidado, los 4 CSV de CONSOLIDADO.
'out' recibe los ficheros nuevos con la misma estructura de carpetas (relativa a 01. Descargas AEAT).
"""
import argparse, glob, json, os, re, shutil, sys
from datetime import date, datetime
from collections import OrderedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sii_comun import (leer_csv, escribir_csv, parsear_export, periodo_cierre, periodo_inicio, cargar_festivos, festivos,
                       leer_zip_aeat, norm_cab, LIBRO_R, LIBRO_E)
import sii_consolidado as CONS
import sii_excel as XL
from sii_comun import carpeta_consolidado, config, nif_anteriores, periodo_desde, reemplazar, sociedad_valida
CD = 'CONSOLIDADO'  # se fija en main() con carpeta_consolidado(--base)

# Los scripts y assets/ están en la misma carpeta.
# La descarga la hace sii_descargar_aeat.ps1 con el certificado de cada sociedad; aquí se procesa.
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
CAB_CTL = ['Libro', 'NIF', 'Sociedad', 'Ejercicio', 'Periodo', 'Estado', 'Nº registros', 'Fecha descarga', 'Observaciones']
CAB_SOC = ['NIF', 'Sociedad', 'Carpeta', 'Rec_Cerrado_Hasta', 'Rec_A_Repetir', 'Rec_Fecha_Descarga',
           'Emi_Cerrado_Hasta', 'Emi_A_Repetir', 'Emi_Fecha_Descarga']
OBS_PARCIAL = 'Periodo en curso al descargar: volver a descargar'
OBS_PEND = 'Periodo no cerrado'
OBS_SIN = 'La AEAT no devuelve registros'
DESDE = periodo_desde()  # (año, mes) del primer periodo que se descarga
ANIO_INICIAL = DESDE[0]
# NIF con los que la AEAT tiene registrados libros antiguos de una sociedad (cambio de forma jurídica).
# El control de titular los acepta; en el CONSOLIDADO todo queda con el NIF actual.
NIF_ANTERIORES = nif_anteriores()  # p. ej. una S.L. que pasó a S.A. y cambió de NIF


def hoy(args):
    return datetime.strptime(args.hoy, '%Y-%m-%d').date() if args.hoy else date.today()


def cargar_sociedades(base):
    cab, filas = leer_csv(os.path.join(base, CD, 'SII_Sociedades.csv'))
    return cab or CAB_SOC, [f for f in filas if len(f) >= 3 and sociedad_valida(f[0], f[2])]


def sociedad(base, nif):
    _, socs = cargar_sociedades(base)
    for s in socs:
        if s[0] == nif:
            return s
    raise SystemExit('NIF %s no está en CONSOLIDADO/SII_Sociedades.csv: añadir la sociedad (NIF;Nombre;Carpeta) antes de descargar.' % nif)


def completar_control(ctl, nif, nombre, h):
    """Asegura una fila por libro y mes desde DESDE (config) hasta diciembre del año en curso."""
    exist = {(c[0], c[1], int(c[3]), int(c[4])) for c in ctl}
    nuevos = []
    for libro in (LIBRO_R, LIBRO_E):
        for y in range(ANIO_INICIAL, h.year + 1):
            for m in range(1, 13):
                if (y, m) >= DESDE and (libro, nif, y, m) not in exist:
                    nuevos.append([libro, nif, nombre, str(y), '%02d' % m, 'Pendiente', '', '', OBS_PEND])
    return nuevos


def periodos_a_descargar(ctl, nif, h, revisar=0, todo=False):
    """Parciales y Pendientes cuyo mes ya ha empezado. Con revisar=N se añaden los N últimos meses ya cerrados
    (por si se registraron o modificaron facturas después del cierre). Con todo=True, todos los meses."""
    propios = [c for c in ctl if c[1] == nif and periodo_inicio(c[3], c[4]) <= h]
    sel = set()
    for libro in (LIBRO_R, LIBRO_E):
        rows = sorted([c for c in propios if c[0] == libro], key=lambda c: (int(c[3]), int(c[4])))
        cerrados = [c for c in rows if c[5] in ('Descargado', 'Sin datos')]
        for c in rows:
            if todo or c[5] in ('Parcial', 'Pendiente'):
                sel.add((libro, int(c[3]), int(c[4])))
        for c in cerrados[-revisar:] if revisar else []:
            sel.add((libro, int(c[3]), int(c[4])))
    out = [{'libro': 'R' if l == LIBRO_R else 'E', 'ej': str(y), 'per': '%02d' % p} for (l, y, p) in sel]
    out.sort(key=lambda x: (x['libro'] != 'R', x['ej'], x['per']))
    return out


def cmd_periodos(args):
    """Sin --nif devuelve una lista con todas las sociedades de SII_Sociedades.csv."""
    h = hoy(args)
    _, socs = cargar_sociedades(args.base)
    _, ctl = leer_csv(os.path.join(args.base, 'SII_control_descargas.csv'))
    nifs = [args.nif] if args.nif else [s[0] for s in socs]
    res = []
    for nif in nifs:
        s = sociedad(args.base, nif)
        c = ctl + completar_control(ctl, nif, s[1], h)
        p = periodos_a_descargar(c, nif, h, args.revisar, args.todo)
        res.append({'nif': s[0], 'sociedad': s[1], 'carpeta': s[2], 'periodos': p})
    txt = json.dumps(res[0] if args.nif else res, ensure_ascii=True)
    if args.salida:
        with open(args.salida, 'w', encoding='utf-8') as f:
            f.write(txt)
    else:
        print(txt)


def ficheros_sociedad(base, carpeta):
    """Ficheros actuales de la sociedad. Nombre fijo sin años (SII_<X>_Facturas_Recibidas.csv...); si aún no existe,
    se usa la versión antigua con años (…_2022-2026) como origen de datos."""
    d = os.path.join(base, carpeta)

    def f(nombre_fijo, pat):
        p = os.path.join(d, nombre_fijo)
        if os.path.exists(p):
            return p
        return (sorted(glob.glob(os.path.join(d, pat))) or [None])[-1]
    pref = nombre_pref(carpeta)
    return (f(pref + '_Facturas_Recibidas.csv', 'SII_*_Facturas_Recibidas_*.csv'),
            f(pref + '_Facturas_Emitidas.csv', 'SII_*_Facturas_Emitidas_*.csv'),
            f(pref + '_Libros_Registro.xlsx', 'SII_*_Libros_Registro_*.xlsx'))


def nombre_pref(carpeta):
    """Prefijo de los ficheros de la sociedad. La carpeta lleva delante el número de 01. Sociedades
    ('12. EJEMPLO'), pero los ficheros no: SII_EJEMPLO_Facturas_Emitidas.csv."""
    alias = re.sub(r'^\s*\d+\.\s*', '', carpeta)
    return 'SII_%s' % re.sub(r'[^A-Za-z0-9]+', '_', alias).strip('_')


def cab_canon(path_csv, libro):
    cab, _ = leer_csv(path_csv) if path_csv else (None, [])
    if cab:
        return cab
    with open(os.path.join(ASSETS, 'cabecera_%s.txt' % libro), encoding='utf-8') as f:
        return [l.rstrip('\n') for l in f if l.strip()]


def fusionar(filas, nuevos_por_periodo, cab):
    """Sustituye las filas de cada (ej, per) descargado por las nuevas. Orden: ejercicio, periodo, orden original."""
    iy, ip = cab.index('Ejercicio'), cab.index('Periodo')
    keys = set(nuevos_por_periodo)
    resto = [f for f in filas if (str(int(f[iy])), '%02d' % int(f[ip])) not in keys]
    todas = [(f, 0, i) for i, f in enumerate(resto)]
    k = len(todas)
    for (y, p), rows in nuevos_por_periodo.items():
        for r in rows:
            todas.append((r, 1, k)); k += 1
    todas.sort(key=lambda t: (int(t[0][iy]), int(t[0][ip]), t[1], t[2]))
    return [t[0] for t in todas]


def resumen_sociedad(ctl_nif, libro):
    rows = sorted([c for c in ctl_nif if c[0] == libro], key=lambda c: (int(c[3]), int(c[4])))
    cerrado = ''
    for c in rows:
        if c[5] in ('Descargado', 'Sin datos'):
            cerrado = '%s/%02d' % (c[3], int(c[4]))
        else:
            break
    repetir = ','.join('%s/%02d' % (c[3], int(c[4])) for c in rows if c[5] == 'Parcial')
    fechas = [datetime.strptime(c[7], '%d/%m/%Y') for c in rows if re.match(r'\d\d/\d\d/\d{4}', c[7] or '')]
    return cerrado, repetir, (max(fechas).strftime('%d/%m/%Y') if fechas else '')


def leer_conclusiones(path_xlsx, path_txt):
    if path_txt:
        with open(path_txt, encoding='utf-8') as f:
            return [l.rstrip('\n') for l in f]
    if path_xlsx and os.path.exists(path_xlsx):
        import openpyxl
        wb = openpyxl.load_workbook(path_xlsx, read_only=True)
        if 'Conclusiones' in wb.sheetnames:
            return [(r[0] if r and r[0] is not None else '') for r in wb['Conclusiones'].iter_rows(values_only=True)]
    return None


def cmd_aplicar(args):
    h = hoy(args)
    hoy_txt = h.strftime('%d/%m/%Y')
    with open(args.descarga, encoding='utf-8-sig') as f:
        d = json.load(f)
    dir_descarga = os.path.dirname(os.path.abspath(args.descarga))
    nif = d['nif']
    s = sociedad(args.base, nif)
    nombre, carpeta = s[1], s[2]
    out = args.out
    informe = OrderedDict(nif=nif, sociedad=nombre, carpeta=carpeta, fecha=hoy_txt, periodos=[], errores=[], ficheros=[])

    p_r, p_e, p_x = ficheros_sociedad(args.base, carpeta)
    cab_r, cab_e = cab_canon(p_r, 'recibidas'), cab_canon(p_e, 'emitidas')
    _, filas_r = leer_csv(p_r) if p_r else (None, [])
    _, filas_e = leer_csv(p_e) if p_e else (None, [])

    ctl_cab, ctl = leer_csv(os.path.join(args.base, 'SII_control_descargas.csv'))
    ctl_cab = ctl_cab or CAB_CTL
    ctl = ctl + completar_control(ctl, nif, nombre, h)
    idx = {(c[0], c[1], int(c[3]), int(c[4])): c for c in ctl}

    nuevos = {LIBRO_R: OrderedDict(), LIBRO_E: OrderedDict()}
    for res in d['resultados']:
        libro = LIBRO_R if res['libro'] == 'R' else LIBRO_E
        y, p = int(res['ej']), int(res['per'])
        c = idx[(libro, nif, y, p)]
        antes = c[6]
        if not res.get('ok'):
            c[8] = 'Error en la descarga del %s: %s' % (hoy_txt, (res.get('msg') or '')[:150])
            informe['errores'].append({'libro': libro, 'periodo': '%d/%02d' % (y, p), 'error': res.get('msg')})
            continue
        try:
            cab_l = cab_r if libro == LIBRO_R else cab_e
            txt = res.get('csv') or ''
            if res.get('fichero'):  # ZIP guardado por sii_descargar_aeat.ps1 junto al JSON
                txt = leer_zip_aeat(os.path.join(dir_descarga, res['fichero']))
            rows = parsear_export(txt, cab_l)
            # seguridad: todo lo descargado tiene que ser de esta sociedad y de este periodo
            cn = [norm_cab(x) for x in cab_l]
            i_t, i_y, i_p = cn.index('NIFTitular'), cn.index('Ejercicio'), cn.index('Periodo')
            validos = {nif.upper()} | NIF_ANTERIORES.get(nif.upper(), set())
            malos = [r for r in rows if r[i_t].strip().upper() not in validos or int(r[i_y]) != y or int(r[i_p]) != p]
            if malos:
                raise ValueError('la descarga trae %d registros de otro titular o periodo (p. ej. %s %s/%s)' % (
                    len(malos), malos[0][i_t], malos[0][i_y], malos[0][i_p]))
        except Exception as e:  # cabecera cambiada, ZIP dañado, registros de otro titular...: no se tocan los datos
            c[8] = 'Error al leer la descarga del %s: %s' % (hoy_txt, str(e)[:150])
            informe['errores'].append({'libro': libro, 'periodo': '%d/%02d' % (y, p), 'error': str(e)})
            continue
        nuevos[libro][(str(y), '%02d' % p)] = rows
        cerrado = h >= periodo_cierre(y, p)
        n = len(rows)
        if cerrado:
            c[5], c[6], c[8] = ('Descargado', str(n), '') if n else ('Sin datos', '', OBS_SIN)
        else:
            c[5], c[6], c[8] = 'Parcial', str(n), OBS_PARCIAL
        c[7] = hoy_txt
        informe['periodos'].append({'libro': libro, 'periodo': '%d/%02d' % (y, p), 'estado': c[5],
                                    'registros': n, 'registros_antes': antes})

    filas_r = fusionar(filas_r, nuevos[LIBRO_R], cab_r)
    filas_e = fusionar(filas_e, nuevos[LIBRO_E], cab_e)

    # años y nombres de fichero: nombres fijos, sin años
    anio_fin = h.year
    anios = list(range(ANIO_INICIAL, anio_fin + 1))
    pref = nombre_pref(carpeta)
    n_r = os.path.join(carpeta, '%s_Facturas_Recibidas.csv' % pref)
    n_e = os.path.join(carpeta, '%s_Facturas_Emitidas.csv' % pref)
    n_x = os.path.join(carpeta, '%s_Libros_Registro.xlsx' % pref)
    escribir_csv(os.path.join(out, n_r), cab_r, filas_r)
    escribir_csv(os.path.join(out, n_e), cab_e, filas_e)
    informe['ficheros'] += [n_r, n_e]
    antiguos = [os.path.relpath(p, args.base) for p in (p_r, p_e, p_x) if p]
    informe['ficheros_a_borrar'] = [a for a in antiguos if a not in (n_r, n_e, n_x)]

    # control global (orden: libro/NIF según aparición, luego ejercicio/periodo)
    orden = []
    for c in ctl:
        if (c[0], c[1]) not in orden:
            orden.append((c[0], c[1]))
    pos = {k: i for i, k in enumerate(orden)}
    ctl.sort(key=lambda c: (pos[(c[0], c[1])], int(c[3]), int(c[4])))
    escribir_csv(os.path.join(out, 'SII_control_descargas.csv'), ctl_cab, ctl)
    informe['ficheros'].append('SII_control_descargas.csv')

    # sociedades
    soc_cab, socs = cargar_sociedades(args.base)
    ctl_nif = [c for c in ctl if c[1] == nif]
    for srow in socs:
        if srow[0] == nif:
            rc, rr, rf = resumen_sociedad(ctl_nif, LIBRO_R)
            ec, er, ef = resumen_sociedad(ctl_nif, LIBRO_E)
            srow[3:9] = [rc, rr, rf, ec, er, ef]
    escribir_csv(os.path.join(out, CD, 'SII_Sociedades.csv'), soc_cab, socs)
    informe['ficheros'].append(os.path.join(CD, 'SII_Sociedades.csv'))

    # libro Excel de la sociedad
    fest = festivos(range(min(anios), max(anios) + 2) if anios else [])
    concl = leer_conclusiones(p_x, args.conclusiones)
    ctl_x = [c for c in ctl_nif]
    wb, met, inc = XL.libro_sociedad(nombre, nif, cab_r, filas_r, cab_e, filas_e, ctl_x, fest, concl, anios)
    wb.save(os.path.join(out, n_x))
    informe['ficheros'].append(n_x)
    descargados = {(p['libro'], p['periodo']) for p in informe['periodos']}
    met['incidencias_en_periodos_descargados'] = [
        [x[0], x[1], x[2], x[3], x[4], '%s/%s' % (x[5], x[6]), x[10], x[11], x[12]] for x in inc
        if ((LIBRO_R if x[1] == 'Recibida' else LIBRO_E), '%s/%s' % (x[5], x[6])) in descargados]
    met['conclusiones_actuales'] = concl
    met['control'] = {'recibidas': resumen_sociedad(ctl_nif, LIBRO_R), 'emitidas': resumen_sociedad(ctl_nif, LIBRO_E)}

    # consolidado
    if not args.sin_consolidado and args.consolidado_al_final:
        # la descarga reescribe los CSV consolidados una sola vez, al terminar (comando consolidar): aquí solo se
        # dejan preparadas las filas de esta sociedad
        nuevos = CONS.nuevas_filas(nif, nombre, cab_r, filas_r, cab_e, filas_e)
        CONS.guardar_pendiente(out, nif, nuevos)
        informe['consolidado'] = {k: {'sociedad_despues': len(v), 'pendiente': True} for k, v in nuevos.items()}
    elif not args.sin_consolidado:
        dcons = os.path.join(args.base, CD)
        res = CONS.actualizar_csvs(dcons, nif, nombre, cab_r, filas_r, cab_e, filas_e, os.path.join(out, CD))
        informe['consolidado'] = {k: {'filas_antes': v[0], 'filas_despues': v[1], 'sociedad_antes': v[2], 'sociedad_despues': v[3]}
                                  for k, v in res.items()}
        informe['ficheros'] += [os.path.join(CD, fn) for fn in CONS.FICHEROS.values()]
        if not args.sin_excel_consolidado:
            n_c = _excel_consolidado(os.path.join(out, CD), out, socs, soc_cab, ctl, ctl_cab, hoy_txt,
                                     '%s actualizada el %s' % (nombre, hoy_txt))
            informe['ficheros'].append(n_c)
        old_c = sorted(glob.glob(os.path.join(dcons, 'SII_Consolidado_*.xlsx')))
        informe['ficheros_a_borrar'] += [os.path.relpath(p, args.base) for p in old_c]

    if args.publicar:
        informe['no_copiados'] = publicar(out, args.base, informe['ficheros'])
    with open(os.path.join(out, 'metricas_%s.json' % pref), 'w', encoding='utf-8') as f:
        json.dump(met, f, ensure_ascii=False, indent=1, default=str)
    with open(os.path.join(out, 'informe_%s.json' % pref), 'w', encoding='utf-8') as f:
        json.dump(informe, f, ensure_ascii=False, indent=1, default=str)
    if not args.silencioso:
        print(json.dumps(informe, ensure_ascii=True, indent=1, default=str))


def _excel_consolidado(dir_csv, out, socs, soc_cab, ctl, ctl_cab, hoy_txt, nota):
    # las rutas, no las filas: el Excel lee los CSV en flujo y no los carga en memoria
    datos = {k: (os.path.join(dir_csv, fn), CONS.CABECERAS[k]) for k, fn in CONS.FICHEROS.items()}
    cerr = sorted({srow[3] for srow in socs if srow[3]})
    cobertura = ('sociedades cerradas hasta %s (según SII_Sociedades.csv). %s. Los periodos Parciales '
                 'deben volver a descargarse tras el día 16 del mes siguiente.' % (', '.join(cerr) if cerr else '-', nota))
    wbc = XL.consolidado(socs, soc_cab, ctl, ctl_cab, datos, hoy_txt, cobertura)
    n_c = os.path.join(CD, 'SII_Consolidado.xlsx')
    os.makedirs(os.path.join(out, CD), exist_ok=True)
    wbc.save(os.path.join(out, n_c))
    return n_c


def publicar(out, base, ficheros):
    """Copia los ficheros generados en 'out' a su sitio en 'base'. Devuelve los que no se pudieron copiar
    (normalmente porque están abiertos en Excel); esos se quedan en 'out' y se regeneran en la siguiente ejecución."""
    fallos = []
    for rel in ficheros:
        src, dst = os.path.join(out, rel), os.path.join(base, rel)
        # el temporal empieza por «~$»: OneDrive no lo sube, y en una carpeta compartida nadie ve un fichero a medias
        tmp = os.path.join(os.path.dirname(dst), '~$' + os.path.basename(dst) + '.tmp')
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, tmp)
            reemplazar(tmp, dst)
        except OSError as e:
            fallos.append({'fichero': rel, 'error': str(e)})
            try:
                os.remove(tmp)
            except OSError:
                pass
    return fallos


def cmd_consolidar(args):
    """El final de la descarga: reescribe una sola vez los 4 CSV de CONSOLIDADO con las filas que han dejado preparadas
    las sociedades descargadas (aplicar --consolidado-al-final), los publica y regenera SII_Consolidado.xlsx a partir de
    esos CSV nuevos (aunque alguno no se haya podido copiar por estar abierto). Imprime un JSON con lo hecho."""
    h = hoy(args)
    hoy_txt = h.strftime('%d/%m/%Y')
    pend = CONS.pendientes(args.out)
    res = OrderedDict(sociedades=list(pend), ficheros=[], no_copiados=[])
    if pend:
        dir_csv = os.path.join(args.out, CD)
        filas = CONS.fusionar(os.path.join(args.base, CD), pend, dir_csv)
        res['filas'] = {k: {'antes': a, 'despues': d} for k, (a, d) in filas.items()}
        csvs = [os.path.join(CD, fn) for fn in CONS.FICHEROS.values()]
        res['ficheros'] += csvs
        if args.publicar:
            res['no_copiados'] += publicar(args.out, args.base, csvs)
        try:  # los CSV ya están al día: si el Excel falla, se dice, pero no se deshace lo anterior
            soc_cab, socs = cargar_sociedades(args.base)
            ctl_cab, ctl = leer_csv(os.path.join(args.base, 'SII_control_descargas.csv'))
            n_c = _excel_consolidado(dir_csv, args.out, socs, soc_cab, ctl, ctl_cab or CAB_CTL, hoy_txt,
                                     'Actualizado el %s' % hoy_txt)
            res['ficheros'].append(n_c)
            if args.publicar:
                res['no_copiados'] += publicar(args.out, args.base, [n_c])
        except Exception as e:  # noqa: BLE001
            res['error_excel'] = '%s: %s' % (type(e).__name__, str(e)[:300])
    print(json.dumps(res, ensure_ascii=True))


def cmd_consolidado(args):
    """Regenera solo CONSOLIDADO/SII_Consolidado.xlsx a partir de los CSV que ya hay en 'base'."""
    h = hoy(args)
    hoy_txt = h.strftime('%d/%m/%Y')
    soc_cab, socs = cargar_sociedades(args.base)
    ctl_cab, ctl = leer_csv(os.path.join(args.base, 'SII_control_descargas.csv'))
    n_c = _excel_consolidado(os.path.join(args.base, CD), args.out, socs, soc_cab, ctl, ctl_cab or CAB_CTL,
                             hoy_txt, 'Actualizado el %s' % hoy_txt)
    res = {'ficheros': [n_c], 'no_copiados': publicar(args.out, args.base, [n_c]) if args.publicar else []}
    print(json.dumps(res, ensure_ascii=True))


def cmd_conclusiones(args):
    """Sustituye la hoja Conclusiones de un libro ya generado por el texto de un fichero (una línea por fila)."""
    import openpyxl
    from openpyxl.styles import Font, Alignment
    with open(args.txt, encoding='utf-8') as f:
        lines = [l.rstrip('\n') for l in f]
    wb = openpyxl.load_workbook(args.xlsx)
    ws = wb['Conclusiones']
    ws.delete_rows(1, ws.max_row)
    for i, line in enumerate(lines, 1):
        c = ws.cell(i, 1, line or None)
        c.alignment = Alignment(wrap_text=True, vertical='top')
        if i == 1:
            c.font = Font(bold=True, size=13, color=XL.AZUL)
        elif i == 2:
            c.font = Font(italic=True, color='595959')
        elif re.match(r'^\d+\.\s', line) or line in ('Pendiente', 'Pendientes'):
            c.font = Font(bold=True, color=XL.NARANJA)
    wb.save(args.xlsx)
    print('Conclusiones actualizadas: %d líneas' % len(lines))


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    a = sp.add_parser('periodos'); a.add_argument('--base', required=True); a.add_argument('--nif'); a.add_argument('--hoy')
    a.add_argument('--revisar', type=int, default=0, help='nº de meses ya cerrados que se vuelven a descargar')
    a.add_argument('--todo', action='store_true', help='todos los meses desde ANIO_INICIAL')
    a.add_argument('--salida', help='fichero JSON de salida (si no, por pantalla)')
    b = sp.add_parser('aplicar'); b.add_argument('--base', required=True); b.add_argument('--descarga', required=True)
    b.add_argument('--out', required=True); b.add_argument('--conclusiones'); b.add_argument('--sin-consolidado', action='store_true')
    b.add_argument('--sin-excel-consolidado', action='store_true', help='actualiza los CSV de CONSOLIDADO pero no el Excel')
    b.add_argument('--consolidado-al-final', action='store_true',
                   help='no toca CONSOLIDADO: deja las filas de la sociedad para el comando consolidar')
    b.add_argument('--publicar', action='store_true', help='copia lo generado en --out a su sitio en --base')
    b.add_argument('--silencioso', action='store_true'); b.add_argument('--hoy')
    c = sp.add_parser('conclusiones'); c.add_argument('--xlsx', required=True); c.add_argument('--txt', required=True)
    e = sp.add_parser('consolidado'); e.add_argument('--base', required=True); e.add_argument('--out', required=True)
    e.add_argument('--publicar', action='store_true'); e.add_argument('--hoy')
    g = sp.add_parser('consolidar', help='al final de la descarga: los CSV de CONSOLIDADO de una vez y el Excel')
    g.add_argument('--base', required=True); g.add_argument('--out', required=True)
    g.add_argument('--publicar', action='store_true'); g.add_argument('--hoy')
    args = ap.parse_args()
    global CD
    if getattr(args, 'base', None):
        CD = carpeta_consolidado(args.base)
    {'periodos': cmd_periodos, 'aplicar': cmd_aplicar, 'conclusiones': cmd_conclusiones,
     'consolidado': cmd_consolidado, 'consolidar': cmd_consolidar}[args.cmd](args)


if __name__ == '__main__':
    main()
