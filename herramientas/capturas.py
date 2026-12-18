"""Capturas de la ventana para el README, con un grupo de sociedades inventado.

    uv run python herramientas/capturas.py [pantalla ...] [--salida CARPETA]

Monta en una carpeta temporal un grupo de ocho sociedades que no existen, con sus facturas del año. Sus NIF llevan el
código de provincia 00, que Hacienda no asigna. Pide los datos de cada pantalla a la API real de la ventana
(src/controlsii/ventana/api.py), los pone en una copia de la ventana y la fotografía con Edge sin abrirla en pantalla.
Deja los PNG en docs/capturas. Los certificados también son inventados: no se mira ninguno del ordenador. Las
pantallas «equipo» y «unirse» son las de un segundo ordenador que consulta la carpeta (modo equipo). Nunca toca el
Programador de tareas ni enseña el usuario de Windows de quien la ejecuta.
"""
import json
import os
import random
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = tempfile.mkdtemp(prefix='control-sii-demo-')
os.environ['SII_CONFIG'] = os.path.join(DEMO, 'config.json')  # nada del Control SII del ordenador
sys.path.insert(0, os.path.join(RAIZ, 'src'))
sys.path.insert(0, os.path.join(RAIZ, 'src', 'controlsii', 'motor'))

from controlsii import certificados as CERT  # noqa: E402
from controlsii import config as C  # noqa: E402
from controlsii import descarga as D  # noqa: E402
from controlsii import equipo as E  # noqa: E402
from controlsii import programar as P  # noqa: E402
from controlsii.ventana import WEB  # noqa: E402
from controlsii.ventana import api as A  # noqa: E402
from sii_comun import escribir_csv, num_factura_norm  # noqa: E402
from sii_consolidado import CAB_EMI, CAB_REC  # noqa: E402

sys.path.insert(0, os.path.join(RAIZ, 'tests'))
import libros_erp as LE  # noqa: E402  (las facturas de los libros de IVA y su volcado con el formato de cada programa)
from formatos_erp import FORMATOS  # noqa: E402

C.DIR_APP = os.path.join(DEMO, 'app')  # perfiles y estado, tampoco los del ordenador
C.DIR_INDICE = os.path.join(DEMO, 'indice')  # y el índice de las facturas, aparte del de este ordenador
P.borrar = lambda: (True, 'nada')  # nunca el Programador de tareas de este ordenador
P.crear = lambda prog: (True, '')
E.quien = lambda: {'pc': 'PC-FISCAL', 'usuario': 'Ana'}  # quien descarga, inventado
E.documentos = lambda: os.path.join(DEMO, 'luis', 'Documentos')
CARPETA_LUIS = r'C:\Users\luis\Arbea\Fiscal - Documentos\Control SII'  # la que se ve en pantalla
SALIDA = os.path.join(RAIZ, 'docs', 'capturas')
PANTALLAS = ['inicio', 'descargar', 'comparar', 'datos', 'estadisticas', 'intragrupo', 'sociedades', 'equipo', 'unirse']
# solo si se piden (para revisar avisos, no van al README): el de consulta mientras descarga el otro ordenador, el
# que descargaba antes cuando otro ha tomado el relevo, qué sociedades descargar, la descarga esperando los
# certificados, creando el Excel consolidado del final, terminada o vista desde el Inicio, y la primera pregunta de
# «Enviar un problema»
EXTRAS = ['descargando', 'relevo', 'descarga-elegir', 'descarga-espera', 'descarga-excel', 'descarga-fin', 'descarga-inicio',
          'problema', 'problema-salir', 'ayuda', 'ayuda-carpetas']
HOY = date.today()
CERRADO = (HOY.replace(day=1) - timedelta(days=1 if HOY.day >= 16 else 32)).replace(day=1)  # último mes cerrado
MESES = list(range(1, CERRADO.month + 1)) if CERRADO.year == HOY.year else list(range(1, 13))
ANIO = CERRADO.year
rnd = random.Random(2026)
otro = random.Random(17)  # lo de los libros de IVA va aparte: así las demás pantallas no cambian
plazos = random.Random(29)  # y lo de los plazos y el cuadre, para las estadísticas, también
CUADRE_EMI = [(0.70, 'Contrastada'), (0.88, 'No contrastable'), (0.96, 'No contrastada'), (0.99, 'Parcialmente contrastada'),
              (1.0, 'En proceso de contraste')]
CUADRE_REC = [(0.74, 'Contrastada'), (0.86, 'No contrastable'), (0.95, 'No contrastada'), (0.99, 'Parcialmente contrastada'),
              (1.0, 'En proceso de contraste')]


def cuadre(tabla):
    x = plazos.random()
    return next(t for p, t in tabla if x < p)


def cif(letra, siete):
    """CIF con el dígito de control bien calculado (como tests/conftest.py)."""
    pares = sum(int(siete[i]) for i in (1, 3, 5))
    impares = sum(sum(divmod(int(siete[i]) * 2, 10)) for i in (0, 2, 4, 6))
    return '%s%s%d' % (letra, siete, (10 - (pares + impares) % 10) % 10)


# nombre, NIF y prefijo de sus facturas; Canarias no está en el SII de la AEAT (lleva el IGIC)
GRUPO = [('Arbea Corporación, S.L.', cif('B', '0010001'), 'C-%d-%04d'),
         ('Arbea Logística, S.L.', cif('B', '0010002'), 'L-%d-%04d'),
         ('Arbea Distribución, S.L.', cif('B', '0010003'), 'D%02d/%05d'),
         ('Arbea Inmuebles, S.L.', cif('B', '0010004'), 'INM-%d-%03d'),
         ('Arbea Ingeniería, S.L.', cif('B', '0010005'), 'ING%02d-%04d'),
         ('Arbea Agro, S.L.', cif('B', '0010006'), 'AG-%02d-%04d'),
         ('Arbea Servicios Digitales, S.L.', cif('B', '0010008'), 'SD%d-%04d'),
         ('Arbea Canarias, S.L.', cif('B', '0010007'), None)]
CLIENTES = ['Hiper Ribera, S.A.', 'Comercial Valdivia, S.L.', 'Restauración Montesa, S.L.', 'Supermercados Alfaro, S.L.',
            'Ferretería Lozoya, S.L.', 'Exportaciones Tormes, S.L.', 'Hoteles Saler, S.A.', 'Distribuciones Jalón, S.L.',
            'Construcciones Albarracín, S.A.', 'Bodegas Peñaflor, S.L.']
PROVEEDORES = ['Transportes Valdemar, S.A.', 'Suministros Industriales Ebro, S.L.', 'Mantenimientos Olmedo, S.L.',
               'Asesores Castell, S.L.P.', 'Limpiezas Brillante, S.L.', 'Gráficas Montes, S.A.', 'Talleres Alcázar, S.L.',
               'Software Abeto, S.L.', 'Telecom Cierzo, S.A.', 'Combustibles Moncayo, S.L.', 'Arrendamientos Vega, S.L.',
               'Seguridad Atalaya, S.L.']
NIF_EXT = {n: cif('A' if n.endswith('S.A.') else 'B', '002%04d' % i) for i, n in enumerate(CLIENTES + PROVEEDORES, 1)}
# el programa contable de cada sociedad (formatos de tests/formatos_erp.py), para que la comparación lea de todo
FORMATO_LIBRO = {0: 'aeat', 1: 'sage50', 2: 'holded', 3: 'odoo', 4: 'bc', 5: 'contasol', 6: 'netsuite'}


def numero(fmt, n):
    return fmt % (ANIO % 100 if '%02d' in fmt else ANIO, n)


def importe(tipico):
    base = round(min(max(rnd.lognormvariate(0, 0.8) * tipico, 90), tipico * 12), 2)
    tipo = 0.21 if rnd.random() < 0.88 else 0.10
    cuota = round(base * tipo, 2)
    return base, cuota, round(base + cuota, 2)


def dia(mes, d=None):
    d = d or rnd.randint(2, 28)
    return date(ANIO, mes, d)


def fila(cab, **v):
    return [str(v.get(c, '')) for c in cab]


def datos():
    """Escribe la configuración, el consolidado del SII, el libro de IVA de cada sociedad (cada una con el formato de un
    programa contable distinto, de tests/formatos_erp.py), la última descarga y la última comparación, que se hace de
    verdad con esos libros."""
    cfg = C.nueva()
    cfg['carpeta_datos'] = os.path.join(DEMO, 'Control SII')
    cfg['sociedades'] = [{'nif': nif, 'nombre': nom, 'carpeta': '%02d. %s' % (i, nom.split(',')[0].upper())}
                         for i, (nom, nif, _) in enumerate(GRUPO, 1)]
    cfg['programacion'] = {'frecuencia': 'semanal', 'dia': 0, 'hora': '09:00'}
    _, cfg['rutas'] = C.preparar_carpeta(cfg['carpeta_datos'])
    cfg['rutas']['logs'] = os.path.join(DEMO, 'logs')
    os.makedirs(cfg['rutas']['logs'], exist_ok=True)
    cons = os.path.join(cfg['rutas']['descargas_aeat'], C.CONSOLIDADO)
    emi, rec, cuenta = [], [], {}
    sig = {nif: 0 for _, nif, _ in GRUPO}
    libros = {nif: [] for _, nif, _ in GRUPO}  # el libro de IVA de cada sociedad, como lo lleva su contabilidad

    def al_libro(nif_soc, libro, num, fexp, contra, base, cuota, fcont=None):
        tipo = round(cuota / base * 100) if base else 0
        libros[nif_soc].append(LE.factura('L%d' % len(libros[nif_soc]), libro, '', num, fexp, contra + ('ES',),
                                          [(tipo, base, cuota)], fcont=fcont))

    def emitir(i, cliente, cliente_nif, mes, base_tipica, d=None, estado='Correcta', fija=None):
        nom, nif, fmt = GRUPO[i]
        sig[nif] += 1
        num = numero(fmt, sig[nif])
        fexp = dia(mes, d)
        if fija:  # servicios intragrupo: la misma cuota cada mes
            base, cuota = fija, round(fija * 0.21, 2)
            total = round(base + cuota, 2)
        else:
            base, cuota, total = importe(base_tipica)
        pres = fexp + timedelta(days=rnd.randint(1, 3))
        if plazos.random() < 0.006:  # alguna, tarde al SII
            pres += timedelta(days=plazos.randint(5, 12))
        emi.append(fila(CAB_EMI, ID='E%d' % len(emi), Sociedad=nom, NIF_Titular=nif, Ejercicio=ANIO, Periodo='%02d' % mes,
                        Num_Factura=num, Num_Factura_Norm=num_factura_norm(num), Fecha_Expedicion=fexp.isoformat(),
                        Fecha_Presentacion=pres.isoformat(), Contraparte_ID=cliente_nif, Contraparte_Nombre=cliente,
                        Tipo_Factura='F1', Base_Total=base, Cuota_Repercutida=cuota, Total_Factura=total, Estado=estado,
                        Estado_Cuadre=cuadre(CUADRE_EMI)))
        cuenta[nif] = cuenta.get(nif, 0) + 1
        al_libro(nif, 'E', num, fexp, (cliente, cliente_nif), base, cuota)
        return num, fexp, base, cuota, total

    def recibir(i, prov, prov_nif, mes, num, fexp, base, cuota, total, estado='Correcta', libro=True):
        nom, nif, _ = GRUPO[i]
        freg = fexp + timedelta(days=plazos.randint(0, 2))  # registro contable
        pres = freg + timedelta(days=rnd.randint(2, 4))
        if plazos.random() < 0.01:  # alguna, tarde al SII (y alguna, después del día 15 del mes siguiente)
            pres += timedelta(days=plazos.randint(5, 25))
        rec.append(fila(CAB_REC, ID='R%d' % len(rec), Sociedad=nom, NIF_Titular=nif, Ejercicio=ANIO, Periodo='%02d' % mes,
                        Num_Factura=num, Num_Factura_Norm=num_factura_norm(num), Fecha_Expedicion=fexp.isoformat(),
                        Fecha_Registro_Contable=freg.isoformat(), Fecha_Presentacion=pres.isoformat(),
                        Contraparte_ID=prov_nif, Contraparte_Nombre=prov, Tipo_Factura='F1', ISP='N', Base_Total=base,
                        Cuota_Soportada=cuota, Total_Factura=total, Estado=estado, Estado_Cuadre=cuadre(CUADRE_REC)))
        cuenta[nif] = cuenta.get(nif, 0) + 1
        if libro:
            al_libro(nif, 'R', num, fexp, (prov, prov_nif), base, cuota, fcont=fexp + timedelta(days=otro.randint(0, 3)))

    operativas = [1, 2, 3, 4, 5, 6]  # las que venden fuera del grupo (por índice en GRUPO)
    tipica = {1: 2400, 2: 1800, 3: 9000, 4: 6500, 5: 1500, 6: 3200}
    for mes in MESES:
        for i in operativas:
            for _ in range(rnd.randint(14, 34)):
                c = rnd.choice(CLIENTES)
                estado = 'Aceptada con errores' if rnd.random() < 0.01 else 'Correcta'
                emitir(i, c, NIF_EXT[c], mes, tipica[i], estado=estado)
        for i in [0] + operativas:
            for _ in range(rnd.randint(10, 26)):
                p = rnd.choice(PROVEEDORES)
                num = '%s-%d' % (p[:3].upper(), rnd.randint(1000, 99999))
                fexp = dia(mes)
                recibir(i, p, NIF_EXT[p], mes, num, fexp, *importe(900))
        # servicios de la sociedad cabecera a las demás y transportes de Logística a Distribución, con algún descuadre;
        # en el libro de la receptora, la factura tal como la emitió la cabecera
        for j in operativas:
            num, fexp, base, cuota, total = emitir(0, GRUPO[j][0], GRUPO[j][1], mes, 0, d=28, fija=4500 + 1250 * j)
            al_libro(GRUPO[j][1], 'R', num, fexp, GRUPO[0][:2], base, cuota, fcont=fexp)
            if (j, mes) == (5, 9):
                continue  # Agro no tiene la de septiembre en el SII: «Solo emitida» (y fuera de plazo en su libro)
            sii_fexp, sii_cuota = fexp, cuota
            if (j, mes) == (3, 6):
                sii_cuota = round(cuota / 2, 2)  # la receptora la tiene con otro IVA: «Importe distinto»
            if (j, mes) == (4, 3):
                sii_fexp = fexp + timedelta(days=2)  # «Fecha distinta»
            recibir(j, GRUPO[0][0], GRUPO[0][1], mes, num, sii_fexp, base, sii_cuota, round(base + sii_cuota, 2),
                    libro=False)
        num, fexp, base, cuota, total = emitir(1, GRUPO[2][0], GRUPO[2][1], mes, 7000, d=15)
        al_libro(GRUPO[2][1], 'R', num, fexp, GRUPO[1][:2], base, cuota, fcont=fexp)
        recibir(2, GRUPO[1][0], GRUPO[1][1], mes, '%02d/%04d' % (ANIO % 100, 900 + mes) if mes == 9 else num,
                fexp, base, cuota, total, libro=False)  # septiembre, con otro número: «Número distinto»
    recibir(6, GRUPO[0][0], GRUPO[0][1], 9, 'C-%d-0999' % ANIO, dia(9, 29), 1250.0, 262.5, 1512.5)  # «Solo recibida»
    escribir_csv(os.path.join(cons, 'SII_Emitidas_Facturas.csv'), CAB_EMI, emi)
    escribir_csv(os.path.join(cons, 'SII_Recibidas_Facturas.csv'), CAB_REC, rec)
    hasta = '%d/%02d' % (ANIO, CERRADO.month)
    descarga = (HOY - timedelta(days=2)).strftime('%d/%m/%Y')
    filas = []
    for i, (nom, nif, fmt) in enumerate(GRUPO, 1):
        if fmt is None:  # Canarias: apuntada, pero sin nada cerrado
            filas.append([nif, nom, str(i), '', '', '', '', '', ''])
            continue
        rec_hasta, emi_hasta = hasta, hasta
        if nif == GRUPO[5][1]:  # Agro va atrasada
            rec_hasta, emi_hasta = '%d/%02d' % (ANIO, CERRADO.month - 1), '%d/%02d' % (ANIO, CERRADO.month - 2)
        filas.append([nif, nom, str(i), rec_hasta, '', descarga, emi_hasta, '', descarga])
    escribir_csv(os.path.join(cons, 'SII_Sociedades.csv'), C.CAB_SOCIEDADES, filas)
    C.guardar(cfg)
    cfg = C.cargar()
    # la última descarga (hace dos días, a las 9:00)
    estados = {GRUPO[5][1]: 'CON ERRORES', GRUPO[7][1]: 'NO ESTA EN EL SII'}
    res = {'fecha': '%sT09:00:41' % (HOY - timedelta(days=2)).isoformat(), 'error_general': '',
           'sociedades': [{'sociedad': nom, 'nif': nif, 'estado': estados.get(nif, 'OK'),
                           'registros': 0 if fmt is None else rnd.randint(60, 240)} for nom, nif, fmt in GRUPO]}
    with open(os.path.join(cfg['rutas']['logs'], 'ultimo_resultado.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    hoy = HOY - timedelta(days=2)  # la última comparación, la de la descarga de hace dos días
    descuadrar(libros, hoy)
    proveedores_que_no_tenemos(cons)
    for i, (nom, nif, fmt) in enumerate(GRUPO):
        if fmt is None:
            continue
        carpeta = os.path.join(cfg['rutas']['libros_contables'], cfg['sociedades'][i]['carpeta'])
        os.makedirs(carpeta, exist_ok=True)
        formato = dict(FORMATOS[FORMATO_LIBRO[i]], _sociedad={'nif': nif, 'nombre': nom},
                       _compras=[f for f in libros[nif] if f['libro'] == 'R'])
        LE.volcar(formato, carpeta, libros[nif])
    cruce = comparar(cfg, hoy)
    E.publicar(cfg, resultado=res, cruce=cruce, certs=certificados())  # para el ordenador que consulta
    return cfg


def descuadrar(libros, hoy):
    """Lo que la contabilidad tiene distinto del SII, además de los descuadres intragrupo: importes distintos, facturas
    sin enviar (fuera de plazo y aún en plazo) y recibidas que faltan en el libro (en el SII sí están)."""
    m = CERRADO.month
    externos = set(NIF_EXT.values())

    def del_mes(i, libro):
        nif = GRUPO[i][1]
        return [f for f in libros[nif] if f['libro'] == libro and f['nif'] in externos and LE.fecha_libro(f, libro).month == m]

    for i, libro, base, cuota in [(1, 'E', -45.0, 0), (2, 'R', 0, 63.0), (4, 'E', 27.0, 0), (6, 'R', 0, -50.0)]:
        f = del_mes(i, libro)[0]
        b, c = f['base'] + base, f['cuota'] + cuota
        f.update(lineas=[(f['lineas'][0][0], b, c, 0, 0.0)], base=b, cuota=c, total=round(b + c, 2), liquido=round(b + c, 2))
    for i, num, d, contra in [(1, 'L-%d-0912' % ANIO, 3, 'Transportes Valdemar, S.A.'),
                              (3, 'INM-%d-918' % ANIO, 5, 'Hoteles Saler, S.A.'),
                              (4, 'ING%02d-0991' % (ANIO % 100), 6, 'Construcciones Albarracín, S.A.')]:
        base = round(otro.uniform(800, 9000), 2)
        libros[GRUPO[i][1]].append(LE.factura('F%d' % i, 'E', '', num, date(ANIO, m, d), (contra, NIF_EXT[contra], 'ES'),
                                              [(21, base, round(base * 0.21, 2))]))
    # recién emitidas, aún en plazo (los días hábiles de antes de la comparación)
    dias, d = [], hoy - timedelta(days=1)
    while len(dias) < 3:
        if d.weekday() < 5:
            dias.append(d)
        d -= timedelta(days=1)
    for k, (i, contra) in enumerate([(1, 'Hiper Ribera, S.A.'), (2, 'Distribuciones Jalón, S.L.'),
                                     (4, 'Exportaciones Tormes, S.L.'), (5, 'Comercial Valdivia, S.L.'),
                                     (3, 'Restauración Montesa, S.L.'), (6, 'Ferretería Lozoya, S.L.')]):
        base = round(otro.uniform(400, 6000), 2)
        num = numero(GRUPO[i][2], 980 + k)
        libros[GRUPO[i][1]].append(LE.factura('P%d' % k, 'E', '', num, dias[k % 3], (contra, NIF_EXT[contra], 'ES'),
                                              [(21, base, round(base * 0.21, 2))]))
    # recibidas que están en el SII y no en el libro: «Solo en el SII»
    for i in (1, 2, 3, 4, 5):
        f = del_mes(i, 'R')[-1]
        libros[GRUPO[i][1]].remove(f)


def proveedores_que_no_tenemos(cons):
    """Facturas que los proveedores han declarado a nombre de las sociedades y que no están ni en su SII ni en su libro."""
    from sii_proveedores import CAB, FICHERO
    m = CERRADO.month
    filas = []
    for i, prov, num, d, base in [(2, 'Suministros Industriales Ebro, S.L.', 'SUM-70815', 9, 2600.0),
                                  (1, 'Combustibles Moncayo, S.L.', 'COM-55188', 12, 2250.0),
                                  (5, 'Telecom Cierzo, S.A.', 'TEL-88340', 14, 150.0),
                                  (3, 'Mantenimientos Olmedo, S.L.', 'MAN-6701', 16, 600.0),
                                  (4, 'Software Abeto, S.L.', 'SOF-20502', 19, 1200.0)]:
        nom, nif, _ = GRUPO[i]
        cuota = round(base * 0.21, 2)
        filas.append(fila(CAB, NIF_Titular=nif, Sociedad=nom, Ejercicio_Imputacion=ANIO, Periodo_Imputacion='%02d' % m,
                          NIF_Proveedor=NIF_EXT[prov], Proveedor=prov, Num_Factura=num, Num_Factura_Norm=num_factura_norm(num),
                          Fecha_Expedicion=date(ANIO, m, d).isoformat(), Tipo_Factura='F1', Clave_Regimen='01', Base=base,
                          Cuota=cuota, Total=round(base + cuota, 2), Estado_Cuadre='No contrastada',
                          Fecha_Descarga=(HOY - timedelta(days=2)).isoformat()))
    escribir_csv(os.path.join(cons, FICHERO), CAB, filas)


def comparar(cfg, hoy):
    """«Comparar con mi contabilidad» de verdad, aceptando lo que propone la primera vez (como quien pulsa Intro)."""
    from controlsii import comparar as CMP
    from controlsii import ui
    callar = ('texto', 'info', 'aviso', 'ok', 'tabla', 'titulo')
    antes = {k: getattr(ui, k) for k in callar + ('si_no', 'elegir')}
    ui.si_no = lambda pregunta, defecto=True: False if pregunta.startswith('¿Abro') else defecto
    ui.elegir = lambda pregunta, opciones, defecto=1, grupos=None: defecto - 1
    for k in callar:
        setattr(ui, k, lambda *a, **kw: None)
    try:
        if CMP.ejecutar(cfg, hoy=hoy) != 0:
            sys.exit('La comparación con los libros de IVA ha fallado')
    finally:
        for k, v in antes.items():
            setattr(ui, k, v)
    t = CMP.ultimo['totales']
    print('comparación  %d facturas · %d correctas · %d con otro importe · %d pendientes · %d fuera de plazo · '
          '%d solo en el SII · %d de proveedores que no tenemos' % (t['facturas'], t['ok'], t['importe_distinto'],
                                                                     t['pendientes_en_plazo'], t['fuera_de_plazo'],
                                                                     t['solo_en_sii'], t['proveedores_no_tenemos']))
    return CMP.ultimo


def certificados():
    """Certificados inventados: uno a punto de caducar y Canarias sin el suyo en este ordenador."""
    out = []
    for k, (nom, nif, fmt) in enumerate(GRUPO):
        if fmt is None:
            continue
        hasta = HOY + timedelta(days=24) if k == 4 else date(HOY.year + 1 + k % 2, 3 + k, 15)
        out.append({'nif': nif, 'nombre': nom.upper(), 'titular': '', 'hasta': hasta, 'desde': date(HOY.year - 1, 3, 1),
                    'dias': (hasta - HOY).days, 'vigente': True, 'huella': nif, 'subject': 'x'})
    return out


def _meses_atras(k):
    m = HOY.month - k
    return '%d/%02d' % (HOY.year + (m - 1) // 12, (m - 1) % 12 + 1)


def _sociedad(k, n, idx, estado='OK', segundos=0, registros=0, parar=None):
    """Lo que manda el motor (descargar.ps1 -Eventos) de la sociedad k de n: el censo, los doce meses de facturas de
    proveedores, los libros (el último mes cerrado y el anterior, que se repasa) y guardar. Con parar se queda en ese
    periodo de los libros (de 0 a 3): la que se está descargando. Las pausas mueven el reloj de la captura."""
    nom, nif, _ = GRUPO[idx]
    previo = CERRADO - timedelta(days=1)
    libros = [('R', previo), ('R', CERRADO), ('E', previo), ('E', CERRADO)]  # el orden del motor: recibidas primero
    ev = [{'tipo': 'sociedad', 'i': k, 'n': n, 'nif': nif, 'nombre': nom, 'periodos': len(libros)},
          {'tipo': 'fase', 'nif': nif, 'fase': 'censo'}]
    if estado == 'NO ESTA EN EL SII':
        return ev + [{'pausa': segundos}, {'tipo': 'fin_sociedad', 'nif': nif, 'estado': estado, 'registros': 0,
                                           'errores': 0}]
    ev += [{'tipo': 'paso', 'nif': nif, 'fase': 'proveedores', 'hecho': j, 'total': 12, 'periodo': _meses_atras(11 - j)}
           for j in range(12)]
    for j, (libro, mes) in enumerate(libros):
        ev.append({'tipo': 'paso', 'nif': nif, 'fase': 'libros', 'hecho': j, 'total': len(libros),
                   'periodo': '%d/%02d' % (mes.year, mes.month), 'libro': libro})
        if j == parar:
            return ev + [{'pausa': segundos}]
    return ev + [{'tipo': 'fase', 'nif': nif, 'fase': 'guardando'}, {'pausa': segundos},
                 {'tipo': 'fin_sociedad', 'nif': nif, 'estado': estado, 'registros': registros, 'errores': 0,
                  'periodos': len(libros)}]


def eventos(resumen):
    """Descargas simuladas con los eventos que manda el motor, contados como en la ventana (api.Avance). «descargar»,
    la del README: cuatro sociedades hechas (una fuera del SII) y la quinta bajando las recibidas del último mes
    cerrado. Para revisar: «descarga-espera» (sin certificados en Windows), «descarga-excel» (el Excel consolidado del
    final), «descarga-fin» (terminada, con el resumen que se le pasa) y «descarga-inicio» (la de «descargar», vista
    desde el Inicio)."""
    n = len(GRUPO)
    inicio = [{'tipo': 'inicio', 'sociedades': n}]
    hechas = (_sociedad(1, n, 0, segundos=41, registros=74) + _sociedad(2, n, 1, segundos=68, registros=236)
              + _sociedad(3, n, 2, segundos=73, registros=251) + _sociedad(4, n, 7, 'NO ESTA EN EL SII', segundos=3))
    a_medias = inicio + hechas + _sociedad(5, n, 3, segundos=22, parar=1)
    resto = (_sociedad(5, n, 3, segundos=64, registros=188) + _sociedad(6, n, 4, segundos=57, registros=143)
             + _sociedad(7, n, 5, segundos=49, registros=97) + _sociedad(8, n, 6, segundos=38, registros=61))
    excel = inicio + hechas + resto + [{'tipo': 'consolidado'}, {'pausa': 9}]
    espera = inicio + [{'tipo': 'espera', 'minutos': 10, 'hasta': '09:40'}, {'pausa': 64}]

    def contados(ev):
        av = A.Avance(12)
        return [av.evento(e) if 'tipo' in e else e for e in ev]
    # el aviso del final lo manda la API, no el motor; y el título de la ventana vuelve a ser el de siempre
    fin = contados(excel) + [{'tipo': 'fin_descarga', 'ok': True, 'html': resumen, 'titulo': A.TITULO}]
    return {'descargar': contados(a_medias), 'descarga-inicio': contados(a_medias), 'descarga-excel': contados(excel),
            'descarga-espera': contados(espera), 'descarga-fin': fin}


def primera_pregunta(clave):
    """La primera pregunta de un flujo (su página y su formulario) tal como le llega a la ventana: corre el flujo de
    verdad hasta ahí y lo cancela."""
    class Ventana:
        def __init__(self):
            self.js = []

        def evaluate_js(self, s):
            self.js.append(s)
    b = A.Api()
    b._ventana = Ventana()
    b.flujo(clave)
    preguntas = []
    for _ in range(200):
        preguntas = [m for m in (json.loads(s[len('cs.flujo('):-1]) for s in list(b._ventana.js) if s.startswith('cs.flujo('))
                     if m['tipo'] == 'pregunta']
        if preguntas:
            break
        time.sleep(0.05)
    b.cancelar()
    return preguntas[0] if preguntas else None


def grabar(cfg):
    """Lo que la API real devuelve a cada pantalla."""
    CERT.listar = lambda: (certificados(), None)
    a = A.Api()
    o = a.opciones_datos()
    intra = ('%d/01' % ANIO, '%d/%02d' % (ANIO, CERRADO.month - 2))  # hasta donde están cerradas todas (Agro va atrasada)
    grabado = {'inicio': a.inicio(), 'opciones': o, 'comparacion': a.comparacion(), 'sociedades': a.sociedades(),
               'facturas': a.facturas({'libro': 'emitidas', 'nif': '', 'por': 'periodo', 'desde': o['desde'],
                                       'hasta': o['hasta'], 'busca': ''}, 500),
               'estadisticas': a.estadisticas({'nif': '', 'desde': o['desde'], 'hasta': o['hasta']}),
               'intragrupo': a.intragrupo(*intra), 'intra': intra,
               'eventos': eventos(A.pintado(lambda: D.resumen(A._estado_ultima(cfg), cfg))),
               'problema': primera_pregunta('problema'),
               # la ayuda trae las carpetas de este ordenador: en la captura, las de Ana (como CARPETA_LUIS)
               'ayuda': json.loads(json.dumps(a.ayuda(), ensure_ascii=False).replace(
                   json.dumps(DEMO)[1:-1], json.dumps(r'C:\Users\ana\Documents')[1:-1]))}
    # el ordenador de Luis, unido al equipo: la misma carpeta, sin certificados ni descargas
    propia = os.environ['SII_CONFIG']
    os.environ['SII_CONFIG'] = os.path.join(DEMO, 'luis', 'config.json')
    try:
        E.unirse(C.nueva(), cfg['carpeta_datos'])
        b = A.Api()
        revisar = dict(b.revisar_equipo(cfg['carpeta_datos']), carpeta=CARPETA_LUIS)
        grabado.update({'inicio_equipo': b.inicio(), 'sociedades_equipo': b.sociedades(), 'revisar': revisar})
    finally:
        os.environ['SII_CONFIG'] = propia
    return grabado


CSS = """
html, body { height: 100%; background: #E4E7EB; }
.marco { position: fixed; inset: 28px; display: flex; flex-direction: column; border-radius: 8px; overflow: hidden;
  background: var(--fondo); box-shadow: 0 0 0 1px rgba(20, 26, 35, .14), 0 12px 32px rgba(20, 26, 35, .16); }
.titulo-ventana { flex: none; display: flex; align-items: center; gap: 8px; height: 32px; padding-left: 12px;
  background: var(--menu); border-bottom: 1px solid var(--linea); font: 400 12px/16px 'Segoe UI', sans-serif; }
.titulo-ventana img { width: 16px; height: 16px; }
.botones-ventana { display: flex; height: 100%; margin-left: auto; }
.botones-ventana i { position: relative; width: 46px; height: 100%; }
.botones-ventana i::before, .botones-ventana i::after { content: ''; position: absolute; background: var(--texto); }
.min::before { left: 18px; top: 16px; width: 10px; height: 1px; }
.max::before { left: 18px; top: 11px; width: 8px; height: 8px; border: 1px solid var(--texto); background: none !important;
  border-radius: 1px; }
.cerrar::before, .cerrar::after { left: 17px; top: 16px; width: 12px; height: 1px; transform: rotate(45deg); }
.cerrar::after { transform: rotate(-45deg); }
.marco .app { flex: 1 1 auto; height: auto; min-height: 0; }
"""

JS = """// Pantallas de Control SII con datos inventados, para las capturas del README (herramientas/capturas.py)
const DEMO = %s;
const PANTALLA = new URLSearchParams(location.search).get('p') || 'inicio';
const copia = (v) => Promise.resolve(JSON.parse(JSON.stringify(v)));
const INICIO = PANTALLA === 'equipo' ? DEMO.inicio_equipo
  : PANTALLA === 'unirse' ? { version: DEMO.inicio.version, configurado: false }
  : PANTALLA === 'descargando' ? Object.assign({}, DEMO.inicio_equipo, { descargando: { quien: DEMO.inicio_equipo.equipo.quien, desde: '09:00', propia: false } })
  : PANTALLA === 'relevo' ? Object.assign({}, DEMO.inicio, { aviso: 'Esta carpeta la descarga ahora Luis, en PC-LUIS. Si tiene que descargarla este ordenador, elige «Volver a configurar» y guarda la configuración: así pasa a descargar este.' })
  : PANTALLA === 'descarga-inicio' ? Object.assign({}, DEMO.inicio, { descargando: { ventana: true } })
  : DEMO.inicio;
window.pywebview = { api: {
  inicio: () => copia(INICIO), actualizacion: () => copia({ hay: false }),
  opciones_datos: () => copia(DEMO.opciones), facturas: () => copia(DEMO.facturas),
  intragrupo: () => copia(DEMO.intragrupo), comparacion: () => copia(DEMO.comparacion),
  estadisticas: () => copia(DEMO.estadisticas),
  sociedades: () => copia(PANTALLA === 'equipo' ? DEMO.sociedades_equipo : DEMO.sociedades),
  descargar: () => copia({ ok: true }), revisar_equipo: () => copia(DEMO.revisar),
  ayuda: () => copia(DEMO.ayuda), abrir_guia: () => copia(true), cancelar: () => copia(true),
  config_actual: () => copia({ configurado: false, carpeta: DEMO.revisar.carpeta, modo: 'consulta', desde: '2017/07',
    programacion: { frecuencia: 'manual', dia: 0, hora: '09:00' }, aviso: 'siempre',
    dias: ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'] }),
} };
(() => {  // el marco de la ventana de Windows
  const app = document.querySelector('.app');
  const marco = document.createElement('div');
  marco.className = 'marco';
  marco.innerHTML = '<div class="titulo-ventana"><img src="icono.png" alt=""><span>Control SII</span>' +
    '<span class="botones-ventana"><i class="min"></i><i class="max"></i><i class="cerrar"></i></span></div>';
  app.parentNode.insertBefore(marco, app);
  marco.appendChild(app);
})();
setTimeout(async () => {
  if (['inicio', 'equipo', 'descargando', 'relevo'].includes(PANTALLA)) return;
  if (PANTALLA === 'unirse') {  // la página para unirse, con la carpeta ya comprobada
    await ir('configurar', 'vista');
    await new Promise((r) => setTimeout(r, 50));
    estado.conf.equipo.info = DEMO.revisar;
    pintar();
    return;
  }
  if (PANTALLA === 'problema' || PANTALLA === 'problema-salir') {  // su primera página y el cuadro, los de verdad
    estado.flujo = { clave: 'problema', html: DEMO.problema.html, spec: DEMO.problema.spec, fin: null, ocupado: false };
    estado.vista = 'flujo';
    pintar();
    if (PANTALLA === 'problema-salir') await ir('inicio', 'vista');  // irse sin contestar: se cancela solo
    return;
  }
  if (PANTALLA === 'ayuda' || PANTALLA === 'ayuda-carpetas') {  // un tema con subtítulos, listas y una tabla; y las carpetas
    await ir('ayuda', 'vista');
    await prepararAyuda();
    estado.ayuda.tema = PANTALLA === 'ayuda' ? 'descargar' : 'carpetas';
    pintar();
    return;
  }
  if (PANTALLA === 'descarga-elegir') {  // qué sociedades descargar: marcadas la que va atrasada y otra
    if (!estado.datos) await cargarInicio();
    await ir('descargar', 'vista');
    estado.elegir.modo = 'elegir';
    DEMO.inicio.tiras.filter((t, i) => t.texto === 'Cerrado hasta' || i === 3).forEach((t) => estado.elegir.marcadas.add(t.nif));
    pintar();
    return;
  }
  if (DEMO.eventos[PANTALLA]) {  // una descarga simulada, con los eventos del motor ya contados por api.Avance
    await ir('descargar', 'vista');
    await empezarDescarga();
    let t = Date.now();
    Date.now = () => t;  // un reloj que avanza con la descarga simulada
    for (const e of DEMO.eventos[PANTALLA]) { if (e.pausa) t += e.pausa * 1000; else cs.evento(e); }
    const ultimo = DEMO.eventos[PANTALLA].filter((e) => e.titulo).pop();  // el título que pondría Python
    if (ultimo) document.querySelector('.titulo-ventana span').textContent = ultimo.titulo;
    if (PANTALLA === 'descarga-inicio') await ir('inicio', 'vista');
    return;
  }
  await ir(PANTALLA, 'vista');
  if (PANTALLA === 'intragrupo') {
    await new Promise((r) => setTimeout(r, 50));
    [estado.intra.desde, estado.intra.hasta] = DEMO.intra;
    await cruzarIntra();
  }
}, 30);
"""


def pagina(grabado):
    d = os.path.join(DEMO, 'ventana')
    shutil.copytree(WEB, d)
    shutil.copy(os.path.join(RAIZ, 'docs', 'icono.png'), os.path.join(d, 'icono.png'))
    with open(os.path.join(d, 'demo.js'), 'w', encoding='utf-8') as f:
        f.write(JS % json.dumps(grabado, ensure_ascii=False, default=str))
    with open(os.path.join(d, 'demo.css'), 'w', encoding='utf-8') as f:
        f.write(CSS)
    p = os.path.join(d, 'index.html')
    html = open(p, encoding='utf-8').read()
    html = html.replace('<link rel="stylesheet" href="app.css">', '<link rel="stylesheet" href="app.css">\n<link rel="stylesheet" href="demo.css">')
    html = html.replace('<script src="app.js"></script>', '<script src="demo.js"></script>\n<script src="app.js"></script>')
    open(p, 'w', encoding='utf-8').write(html)
    return p


def edge():
    for r in (r'%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe', r'%ProgramFiles%\Microsoft\Edge\Application\msedge.exe'):
        r = os.path.expandvars(r)
        if os.path.isfile(r):
            return r
    sys.exit('No encuentro Microsoft Edge')


def fotografiar(indice, pantallas, salida=SALIDA, ancho=1600, alto=1000, escala=1.5):
    os.makedirs(salida, exist_ok=True)
    url = 'file:///' + indice.replace('\\', '/')
    for p in pantallas:
        destino = os.path.join(salida, p + '.png')
        subprocess.run([edge(), '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run',
                        '--disable-extensions', '--user-data-dir=' + os.path.join(DEMO, 'edge'),
                        '--force-device-scale-factor=%s' % escala, '--window-size=%d,%d' % (ancho, alto),
                        '--virtual-time-budget=4000', '--screenshot=' + destino, url + '?p=' + p],
                       capture_output=True, timeout=120)
        print('%-11s %s (%d KB)' % (p, destino, os.path.getsize(destino) // 1024))


def main():
    args = sys.argv[1:]
    salida = args[args.index('--salida') + 1] if '--salida' in args[:-1] else SALIDA
    pantallas = [p for p in args if p in PANTALLAS + EXTRAS] or PANTALLAS
    try:
        grabado = grabar(datos())
        fotografiar(pagina(grabado), pantallas, salida)
    finally:
        borrar(DEMO)


def borrar(carpeta):
    """La copia de la ventana puede heredar el «solo lectura» de su carpeta original, y Edge tarda en soltar la suya."""
    for _ in range(20):
        for raiz, dirs, fichs in os.walk(carpeta):
            for x in dirs + fichs:
                try:
                    os.chmod(os.path.join(raiz, x), stat.S_IWRITE | stat.S_IREAD)
                except OSError:
                    pass
        shutil.rmtree(carpeta, ignore_errors=True)
        if not os.path.exists(carpeta):
            return
        time.sleep(0.5)
    print('No he podido borrar la carpeta temporal', carpeta)


if __name__ == '__main__':
    main()
