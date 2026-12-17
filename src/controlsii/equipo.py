"""Modo equipo: un ordenador descarga de Hacienda a una carpeta compartida y el resto del departamento la consulta.

La carpeta de datos se comparte con SharePoint o Teams (sincronizada en cada ordenador con OneDrive) o en una unidad de
red. Solo escribe en ella el ordenador que descarga, que es el que tiene los certificados: así dos ordenadores nunca se
pisan un fichero. Al guardar la configuración, al terminar cada descarga y cada comparación deja en
<carpeta de datos>/.control-sii lo que los demás necesitan para ver lo mismo que él:

    equipo.json            quién descarga, su descarga automática y hasta cuándo valen sus certificados
    ultimo_resultado.json  la última descarga, sin las rutas de su ordenador
    ultimo_cruce.json      la última comparación con la contabilidad, con la ruta del informe relativa a la carpeta

Los ordenadores de consulta (configuración con «modo»: «consulta») leen de ahí, sacan las sociedades del
SII_Sociedades.csv de la carpeta y no descargan, no programan nada ni comparan. Sus Excel van a su carpeta Documentos,
para no escribir en la compartida.
"""
import json
import os
import time
from datetime import date, datetime

from controlsii import config as C

CARPETA = '.control-sii'
EQUIPO = 'equipo.json'
RESULTADO = 'ultimo_resultado.json'
CRUCE = 'ultimo_cruce.json'
LEEME = ('Esta carpeta la usa Control SII para que todo el equipo vea lo mismo: quién descarga, la última descarga y la '
         'última comparación con la contabilidad.\r\nLa escribe solo el ordenador que descarga. No borres ni cambies '
         'nada.\r\n')


def es_consulta(cfg):
    return (cfg or {}).get('modo') == 'consulta'


def carpeta(cfg):
    return os.path.join((cfg or {}).get('carpeta_datos') or '', CARPETA)


def quien():
    """El ordenador y el usuario de Windows que descargan (para que los demás sepan a quién preguntar)."""
    return {'pc': os.environ.get('COMPUTERNAME', ''), 'usuario': os.environ.get('USERNAME', '')}


def texto_quien(info):
    d = (info or {}).get('descarga') or {}
    if d.get('usuario') and d.get('pc'):
        return '%s, en %s' % (d['usuario'], d['pc'])
    return d.get('usuario') or d.get('pc') or 'el ordenador que descarga'


def _escribir(ruta, datos):
    tmp = ruta + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=1, default=str)
    for intento in range(6):  # el antivirus o la sincronización pueden negar la sustitución un instante
        try:
            os.replace(tmp, ruta)
            return
        except PermissionError:
            if intento == 5:
                raise
            time.sleep(0.2 * (intento + 1))


def leer(cfg, nombre):
    try:
        with open(os.path.join(carpeta(cfg), nombre), encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _listar_certificados():
    from controlsii import certificados as CERT
    return CERT.listar()[0]


def _certificados(cfg, certs):
    """Hasta cuándo vale el certificado de cada sociedad en este ordenador (None si no lo tiene). Se guarda la fecha
    y no el texto: «caduca en 20 días» lo calcula cada ordenador el día que lo mira."""
    from controlsii import certificados as CERT
    certs = _listar_certificados() if certs is None else certs
    pats = (cfg.get('certificados') or {}).get('patrones_subject')
    out = {}
    for s in cfg.get('sociedades') or []:
        c = CERT.buscar(certs, s['nif'], pats)
        out[s['nif']] = {'hasta': c['hasta'].isoformat()} if c else None
    return out


def _relativa(cfg, ruta):
    if not ruta:
        return ''
    try:
        rel = os.path.relpath(ruta, cfg['carpeta_datos'])
    except ValueError:  # otra unidad
        return os.path.basename(ruta)
    return os.path.basename(ruta) if rel.startswith('..') else rel


def ruta_informe(cfg, rel):
    """La ruta del informe de la última comparación en este ordenador (cada uno sincroniza la carpeta en otro sitio)."""
    if not rel or os.path.isabs(rel):
        return rel or ''
    return os.path.join(cfg['carpeta_datos'], rel)


def publicar(cfg, resultado=None, cruce=None, certs=None):
    """Lo hace el ordenador que descarga tras guardar la configuración, descargar o comparar. Nunca falla: si la
    carpeta no se puede escribir (sincronización en pausa, red caída), se publica la próxima vez. Con certs=False se
    conservan los certificados ya publicados (no han cambiado y mirarlos cuesta un segundo)."""
    if es_consulta(cfg) or not (cfg or {}).get('carpeta_datos') or not os.path.isdir(cfg['carpeta_datos']):
        return False
    try:
        d = carpeta(cfg)
        os.makedirs(d, exist_ok=True)
        leeme = os.path.join(d, 'LEEME.txt')
        if not os.path.isfile(leeme):
            with open(leeme, 'w', encoding='utf-8') as f:
                f.write(LEEME)
        previo = leer(cfg, EQUIPO) or {}
        _escribir(os.path.join(d, EQUIPO), {
            'version': 1, 'descarga': quien(), 'actualizado': datetime.now().isoformat(timespec='seconds'),
            'programacion': cfg.get('programacion') or {'frecuencia': 'manual'}, 'desde': cfg.get('desde'),
            'certificados': (previo.get('certificados') or {}) if certs is False else _certificados(cfg, certs)})
        if resultado is not None:
            _escribir(os.path.join(d, RESULTADO), {k: v for k, v in resultado.items() if k not in ('base', 'log')})
        if cruce is not None:
            c = dict(cruce)
            c['excel'] = _relativa(cfg, c.get('excel'))
            _escribir(os.path.join(d, CRUCE), c)
        return True
    except Exception:  # noqa: BLE001 - publicar nunca puede tumbar una descarga o una comparación
        return False


def cert_publicado(info, nif):
    """El certificado de esa sociedad tal como lo tiene el ordenador que descarga, con los días que le quedan hoy
    (el mismo formato que certificados.listar), o None."""
    c = ((info or {}).get('certificados') or {}).get(nif)
    if not c or not c.get('hasta'):
        return None
    try:
        hasta = date.fromisoformat(c['hasta'])
    except ValueError:
        return None
    return {'nif': nif, 'hasta': hasta, 'dias': (hasta - date.today()).days, 'vigente': hasta >= date.today()}


def documentos():
    """La carpeta Documentos del usuario, aunque OneDrive la haya movido."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:  # CSIDL_PERSONAL
            return buf.value
    except (AttributeError, OSError):
        pass
    return os.path.join(os.path.expanduser('~'), 'Documents')


def revisar(texto):
    """La carpeta compartida a la que unirse, sin crear nada. ValueError si no es una carpeta de Control SII."""
    from controlsii import asistente as AS
    c = os.path.normpath(AS.normalizar_carpeta(texto))
    if C.es_carpeta_descargas(c):  # ha elegido «1. Descargas AEAT»
        descargas, raiz = c, os.path.dirname(c)
    else:
        descargas, raiz = os.path.join(c, C.SUB_DESCARGAS), c
    if not C.es_carpeta_descargas(descargas):
        raise ValueError('Esta carpeta no tiene descargas de Control SII. Elige la carpeta compartida que llena el '
                         'ordenador que descarga: la que tiene dentro «1. Descargas AEAT».')
    datos = {'carpeta_datos': raiz}
    info = leer(datos, EQUIPO)
    res = leer(datos, RESULTADO) or {}
    return {'carpeta': raiz, 'descargas': descargas, 'sociedades': C.sociedades_existentes(descargas), 'equipo': info,
            'quien': texto_quien(info) if info else '', 'ultima': str(res.get('fecha') or '')}


def unirse(cfg, texto):
    """Este ordenador pasa a consultar la carpeta del equipo: sin descargas ni descarga automática (se quita la que
    hubiera) y con sus Excel en Documentos\\Control SII. Devuelve (cfg, lo que se ha visto en la carpeta)."""
    from controlsii import programar as P
    r = revisar(texto)
    cfg['modo'] = 'consulta'
    cfg['carpeta_datos'] = r['carpeta']
    cfg['rutas'] = {'descargas_aeat': r['descargas'], 'libros_contables': os.path.join(r['carpeta'], C.SUB_LIBROS),
                    'informes': os.path.join(documentos(), 'Control SII'), 'logs': 'logs'}
    cfg['sociedades'] = r['sociedades']
    if (r['equipo'] or {}).get('desde'):
        cfg['desde'] = r['equipo']['desde']
    cfg['programacion'] = {'frecuencia': 'manual'}
    os.makedirs(cfg['rutas']['informes'], exist_ok=True)
    C.guardar(cfg)
    P.borrar()  # un ordenador de consulta no descarga solo
    return cfg, r
