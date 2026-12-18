"""Configuración de la aplicación (%APPDATA%\\ControlSII\\config.json) y estructura de la carpeta de datos."""
import csv
import json
import os
import re
import time

DIR_APP = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'ControlSII')
DIR_TRABAJO = os.path.join(os.environ.get('LOCALAPPDATA') or DIR_APP, 'ControlSII', 'trabajo')
# el índice de las facturas (indice.py): local y de cada usuario, nunca en OneDrive ni en una carpeta compartida
DIR_INDICE = os.path.join(os.environ.get('LOCALAPPDATA') or DIR_APP, 'ControlSII', 'indice')

# Subcarpetas de la carpeta de datos que elige el usuario
SUB_DESCARGAS = '1. Descargas AEAT'
SUB_LIBROS = '2. Libros contables'
SUB_INFORMES = '3. Informes'
CONSOLIDADO = '00. CONSOLIDADO'
CAB_SOCIEDADES = ['NIF', 'Sociedad', 'Carpeta', 'Rec_Cerrado_Hasta', 'Rec_A_Repetir', 'Rec_Fecha_Descarga',
                  'Emi_Cerrado_Hasta', 'Emi_A_Repetir', 'Emi_Fecha_Descarga']

DESDE_SII = '2017-07'  # inicio del SII


def ruta_config():
    return os.environ.get('SII_CONFIG') or os.path.join(DIR_APP, 'config.json')


def existe():
    return os.path.isfile(ruta_config())


def nueva():
    return {
        'version': 1,
        'modo': 'descarga',  # o «consulta»: este ordenador solo mira lo que descarga otro (equipo.py)
        'grupo': 'Mis sociedades',
        'carpeta_datos': '',
        'desde': DESDE_SII,
        'sociedades': [],
        'rutas': {'descargas_aeat': '', 'libros_contables': '', 'informes': '', 'logs': 'logs'},
        'programacion': {'frecuencia': 'manual'},
        'aviso': 'siempre',  # notificación de Windows tras la descarga automática: siempre, incidencias o nunca
        'soporte': '',  # correo para «Enviar un problema»; vacío = el de problema.SOPORTE
        'revisar_meses': 1,
        'revision_profunda_meses': 12,
        'meses_proveedores': 12,
        'espera_certificados_min': 0,
        'certificados': {'patrones_subject': ['VATES-{nif}', r'\(R:\s*{nif}\)']},
    }


def sociedad_valida(s):
    """NIF de 9 letras o cifras y carpeta de un solo nivel (sin barras, «..» ni unidad). El NIF va a la consulta
    a la AEAT y la carpeta se une a la de descargas: lo que no cumpla esto no se usa."""
    nif, carpeta = str(s.get('nif') or ''), str(s.get('carpeta') or '')
    return bool(re.fullmatch(r'[A-Z0-9]{9}', nif)) and carpeta == carpeta.strip() and carpeta.strip('. ') != '' \
        and not re.search(r'[\\/:*?"<>|\x00-\x1f]', carpeta)


def cargar():
    if not existe():
        return None
    with open(ruta_config(), encoding='utf-8-sig') as f:
        cfg = json.load(f)
    base = nueva()
    for k, v in base.items():
        cfg.setdefault(k, v)
    cfg['sociedades'] = [s for s in cfg['sociedades'] if isinstance(s, dict) and sociedad_valida(s)]
    if cfg.get('modo') == 'consulta':  # las sociedades son las que tiene el que descarga, aunque las cambie
        compartidas = sociedades_existentes((cfg.get('rutas') or {}).get('descargas_aeat') or '')
        if compartidas:
            cfg['sociedades'] = compartidas
    return cfg


def tmp_junto(ruta):
    """Fichero temporal junto a ruta. Empieza por «~$», que OneDrive no sincroniza nunca: en una carpeta compartida
    con SharePoint o Teams nadie ve un fichero a medio escribir."""
    d, n = os.path.split(ruta)
    return os.path.join(d, '~$' + n + '.tmp')


def reemplazar(tmp, ruta, intentos=6, conservar=False):
    """Sustituye ruta por tmp de una vez. Windows la niega a veces un instante (el antivirus, el indexador o la
    sincronización revisando el fichero): se reintenta. Si sigue abierto (en Excel), PermissionError; el temporal se
    borra, salvo con conservar=True (para dejarlo con otro nombre)."""
    for intento in range(intentos):
        try:
            os.replace(tmp, ruta)
            return
        except PermissionError:
            if intento == intentos - 1:
                if not conservar:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                raise
            time.sleep(0.2 * (intento + 1))


def nif_anteriores(cfg):
    """{NIF anterior: NIF actual} de las sociedades que cambiaron de NIF (por ejemplo, al pasar de S.L. a S.A.), según
    «nif_anteriores» de config.json: {"NIF actual": ["NIF anterior", ...]}. La descarga lo usa para aceptar los libros
    antiguos que la AEAT da con el NIF anterior (motor/sii_comun.py) y el cruce intragrupo, para tomar como de la
    sociedad lo que las demás registraron con ese NIF. Las claves que empiezan por «_» son notas."""
    d = (cfg or {}).get('nif_anteriores')
    out = {}
    for actual, viejos in (d.items() if isinstance(d, dict) else ()):
        if str(actual).startswith('_'):
            continue
        for viejo in ([viejos] if isinstance(viejos, str) else viejos if isinstance(viejos, (list, tuple)) else ()):
            if str(viejo).strip():
                out[str(viejo).strip().upper()] = str(actual).strip().upper()
    return out


def guardar(cfg):
    os.makedirs(os.path.dirname(ruta_config()), exist_ok=True)
    tmp = tmp_junto(ruta_config())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    reemplazar(tmp, ruta_config())


def es_carpeta_descargas(ruta):
    """True si la carpeta ya es una carpeta de descargas del SII (tiene 00. CONSOLIDADO/SII_Sociedades.csv)."""
    return any(os.path.isfile(os.path.join(ruta, c, 'SII_Sociedades.csv')) for c in (CONSOLIDADO, 'CONSOLIDADO'))


def preparar_carpeta(carpeta):
    """Crea las subcarpetas de la carpeta de datos y devuelve el diccionario de rutas.
    Si la carpeta elegida ya contiene descargas del SII (de una instalación anterior), se usa tal cual."""
    carpeta = os.path.abspath(carpeta)
    if es_carpeta_descargas(carpeta):
        descargas = carpeta
        raiz = os.path.dirname(carpeta)
    else:
        descargas = os.path.join(carpeta, SUB_DESCARGAS)
        raiz = carpeta
    rutas = {
        'descargas_aeat': descargas,
        'libros_contables': os.path.join(raiz, SUB_LIBROS),
        'informes': os.path.join(raiz, SUB_INFORMES),
        'logs': 'logs',
    }
    for r in (descargas, rutas['libros_contables'], rutas['informes']):
        os.makedirs(r, exist_ok=True)
    if not es_carpeta_descargas(descargas):
        os.makedirs(os.path.join(descargas, CONSOLIDADO), exist_ok=True)
    return raiz, rutas


def nombre_carpeta(i, nombre):
    """Nombre de carpeta para una sociedad: '01. EMPRESA A' (sin caracteres que Windows no admite)."""
    limpio = re.sub(r'[\\/:*?"<>|]+', ' ', nombre or '').strip(' .')
    limpio = re.sub(r'\s+', ' ', limpio)[:60] or 'SOCIEDAD'
    return '%02d. %s' % (i, limpio)


def sincronizar_sociedades(cfg):
    """Escribe 00. CONSOLIDADO/SII_Sociedades.csv con las sociedades de la configuración, conservando
    lo que el motor de descarga ya había apuntado de cada una (meses cerrados, fechas…)."""
    descargas = cfg['rutas']['descargas_aeat']
    cd = CONSOLIDADO if os.path.isdir(os.path.join(descargas, CONSOLIDADO)) or not os.path.isdir(
        os.path.join(descargas, 'CONSOLIDADO')) else 'CONSOLIDADO'
    ruta = os.path.join(descargas, cd, 'SII_Sociedades.csv')
    cab, previas = CAB_SOCIEDADES, {}
    if os.path.isfile(ruta):
        with open(ruta, encoding='utf-8-sig', newline='') as f:
            filas = list(csv.reader(f, delimiter=';'))
        if filas:
            cab = filas[0]
            previas = {r[0].upper(): r for r in filas[1:] if r}
    salida = []
    for s in cfg['sociedades']:
        r = previas.get(s['nif'], [s['nif'], s['nombre'], s['carpeta']] + [''] * (len(cab) - 3))
        r = (r + [''] * len(cab))[:len(cab)]
        r[0], r[1], r[2] = s['nif'], s['nombre'], s['carpeta']
        salida.append(r)
        os.makedirs(os.path.join(descargas, s['carpeta']), exist_ok=True)
        if cfg['rutas'].get('libros_contables'):
            os.makedirs(os.path.join(cfg['rutas']['libros_contables'], s['carpeta']), exist_ok=True)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = tmp_junto(ruta)  # en una carpeta compartida, los demás no ven nunca el fichero a medias
    with open(tmp, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, delimiter=';', lineterminator='\r\n')
        w.writerow(cab)
        w.writerows(salida)
    reemplazar(tmp, ruta)
    return ruta


def sociedades_existentes(descargas):
    """Sociedades que ya hay en una carpeta de descargas (para reutilizar una instalación anterior)."""
    for cd in (CONSOLIDADO, 'CONSOLIDADO'):
        ruta = os.path.join(descargas, cd, 'SII_Sociedades.csv')
        if os.path.isfile(ruta):
            with open(ruta, encoding='utf-8-sig', newline='') as f:
                filas = list(csv.reader(f, delimiter=';'))
            socs = [{'nif': r[0].strip().upper(), 'nombre': r[1], 'carpeta': r[2]} for r in filas[1:] if len(r) >= 3 and r[0]]
            return [s for s in socs if sociedad_valida(s)]
    return []
