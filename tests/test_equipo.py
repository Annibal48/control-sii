"""Modo equipo: un ordenador descarga a una carpeta compartida (SharePoint, Teams, unidad de red) y los demás la
consultan. Dos ordenadores simulados con su propia configuración; la carpeta del que consulta está en otra ruta, como
la sincroniza OneDrive en cada ordenador. Datos inventados."""
import argparse
import json
import os
import shutil
from datetime import date, datetime, timedelta

import pytest

from conftest import cif
from controlsii import config as C
from controlsii import equipo as E
from controlsii import ui
from controlsii.ventana import api as A

N1, N2 = cif('B', '0000001'), cif('B', '0000002')
HASTA = date.today() + timedelta(days=400)


@pytest.fixture
def tareas(monkeypatch):
    """Ningún test toca el Programador de tareas de Windows."""
    from controlsii import programar as P
    hechas = []
    monkeypatch.setattr(P, 'borrar', lambda: hechas.append('borrar') or (True, 'no había ninguna'))
    monkeypatch.setattr(P, 'crear', lambda prog: hechas.append(('crear', prog)) or (True, '22/12/2026 9:00'))
    return hechas


def _ana(tmp_path, monkeypatch):
    """El ordenador que descarga (el de Ana) y su carpeta compartida, con dos sociedades."""
    monkeypatch.setenv('SII_CONFIG', str(tmp_path / 'ana' / 'config.json'))
    monkeypatch.setattr(E, 'quien', lambda: {'pc': 'PC-ANA', 'usuario': 'ana'})
    cfg = C.nueva()
    _, cfg['rutas'] = C.preparar_carpeta(str(tmp_path / 'ana' / 'SharePoint' / 'Control SII'))
    cfg['carpeta_datos'] = str(tmp_path / 'ana' / 'SharePoint' / 'Control SII')
    cfg['rutas']['logs'] = str(tmp_path / 'ana' / 'logs')
    cfg['sociedades'] = [{'nif': N1, 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '01. EMPRESA UNO'},
                         {'nif': N2, 'nombre': 'EMPRESA DOS, S.L.', 'carpeta': '02. EMPRESA DOS'}]
    cfg['programacion'] = {'frecuencia': 'semanal', 'dia': 0, 'hora': '09:00'}
    C.guardar(cfg)
    C.sincronizar_sociedades(cfg)
    return C.cargar()


def _publicar_todo(tmp_path, monkeypatch, cfg):
    """Lo que deja el ordenador que descarga: una descarga (por descarga.cerrar) y una comparación."""
    from controlsii import descarga as D
    monkeypatch.setattr(E, '_listar_certificados', lambda: [
        {'nif': N1, 'nombre': 'EMPRESA UNO', 'titular': '', 'hasta': HASTA, 'desde': date(2025, 1, 1), 'dias': 400,
         'vigente': True, 'huella': N1, 'subject': 'x'}])
    os.makedirs(cfg['rutas']['logs'], exist_ok=True)
    with open(D.ruta_resultado(cfg), 'w', encoding='utf-8') as f:
        json.dump({'fecha': '2026-12-15 09:00', 'base': cfg['carpeta_datos'], 'log': 'C:\\Users\\ana\\sii.log',
                   'error_general': '', 'sociedades': [{'sociedad': 'EMPRESA UNO, S.L.', 'estado': 'OK'},
                                                       {'sociedad': 'EMPRESA DOS, S.L.', 'estado': 'CON ERRORES'}]}, f)
    assert D.cerrar(cfg, False)['fecha'] == '2026-12-15 09:00'
    informe = os.path.join(cfg['rutas']['informes'], 'Cruce SII-contabilidad 2026-12-15.xlsx')
    open(informe, 'wb').close()
    assert E.publicar(cfg, cruce={'fecha': '2026-12-15', 'excel': informe, 'totales': {'facturas': 10, 'ok': 9,
                                                                                       'importe_distinto': 1},
                                  'incidencias': [{'tipo': 'importe_distinto', 'sociedad': 'EMPRESA UNO, S.L.',
                                                   'libro': 'Emitidas', 'numero': 'F-1', 'fecha': '2026-11-03',
                                                   'contraparte': 'CLIENTE', 'total': 121.0, 'detalle': 'x'}]},
                      certs=False)


def _luis(tmp_path, monkeypatch, ana):
    """El ordenador de Luis: la misma carpeta, sincronizada por OneDrive en otra ruta, y unido al equipo."""
    compartida = str(tmp_path / 'luis' / 'Empresa' / 'Fiscal - Documentos' / 'Control SII')
    shutil.copytree(ana['carpeta_datos'], compartida)
    monkeypatch.setenv('SII_CONFIG', str(tmp_path / 'luis' / 'config.json'))
    monkeypatch.setattr(E, 'documentos', lambda: str(tmp_path / 'luis' / 'Documentos'))
    cfg, visto = E.unirse(C.nueva(), compartida)
    return cfg, visto, compartida


def test_el_que_descarga_publica_para_el_equipo(tmp_path, monkeypatch):
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    d = os.path.join(ana['carpeta_datos'], E.CARPETA)
    assert os.path.isfile(os.path.join(d, 'LEEME.txt'))
    eq = json.load(open(os.path.join(d, E.EQUIPO), encoding='utf-8'))
    assert eq['descarga'] == {'pc': 'PC-ANA', 'usuario': 'ana'} and eq['programacion']['frecuencia'] == 'semanal'
    # la fecha del certificado y no el texto (los días que quedan los cuenta quien lo mira); con certs=False se conserva
    assert eq['certificados'] == {N1: {'hasta': HASTA.isoformat()}, N2: None}
    res = json.load(open(os.path.join(d, E.RESULTADO), encoding='utf-8'))
    assert 'base' not in res and 'log' not in res and res['sociedades'][1]['estado'] == 'CON ERRORES'  # sin rutas suyas
    cruce = json.load(open(os.path.join(d, E.CRUCE), encoding='utf-8'))
    assert cruce['excel'] == os.path.join(C.SUB_INFORMES, 'Cruce SII-contabilidad 2026-12-15.xlsx')  # relativa


def test_publicar_nunca_falla_ni_escribe_desde_un_ordenador_de_consulta(tmp_path):
    assert E.publicar({'carpeta_datos': str(tmp_path / 'no-existe'), 'sociedades': []}) is False
    assert E.publicar({'modo': 'consulta', 'carpeta_datos': str(tmp_path), 'sociedades': []}) is False
    assert not os.path.exists(tmp_path / E.CARPETA)


def test_unirse_al_equipo(tmp_path, monkeypatch, tareas):
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    with pytest.raises(ValueError):
        E.revisar(str(tmp_path))  # una carpeta sin descargas de Control SII
    cfg, visto, compartida = _luis(tmp_path, monkeypatch, ana)
    assert visto['quien'] == 'ana, en PC-ANA' and visto['ultima'] == '2026-12-15 09:00'
    assert cfg['modo'] == 'consulta' and cfg['carpeta_datos'] == compartida and cfg['programacion'] == {'frecuencia': 'manual'}
    assert [s['nif'] for s in cfg['sociedades']] == [N1, N2]
    assert cfg['rutas']['informes'] == str(tmp_path / 'luis' / 'Documentos' / 'Control SII')  # sus Excel, no en la compartida
    assert tareas == ['borrar']  # se quita la descarga automática que tuviera este ordenador
    # también vale elegir «1. Descargas AEAT»
    assert E.revisar(os.path.join(compartida, C.SUB_DESCARGAS))['carpeta'] == compartida
    # si el que descarga añade una sociedad, el de consulta la ve sin volver a configurar
    otra = {'nif': cif('B', '0000003'), 'nombre': 'EMPRESA TRES, S.L.', 'carpeta': '03. EMPRESA TRES'}
    C.sincronizar_sociedades(dict(ana, rutas=dict(ana['rutas'], descargas_aeat=os.path.join(compartida, C.SUB_DESCARGAS)),
                                  sociedades=ana['sociedades'] + [otra]))
    assert [s['nif'] for s in C.cargar()['sociedades']] == [N1, N2, otra['nif']]


def test_la_ventana_en_modo_consulta(tmp_path, monkeypatch, tareas):
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    cfg, _, compartida = _luis(tmp_path, monkeypatch, ana)
    a = A.Api()
    d = a.inicio()
    assert d['modo'] == 'consulta' and d['equipo']['quien'] == 'ana, en PC-ANA'
    assert d['programa'] == 'cada lunes a las 09:00'  # la descarga automática del otro ordenador
    assert d['ultima']['fecha'] == '15/12/2026 09:00' and '1 con avisos' in d['ultima']['resumen']
    # no descarga, no compara y no programa: lo dice y dice quién lo hace
    r = a.descargar()
    assert r['ok'] is False and 'ana, en PC-ANA' in r['mensaje']
    assert a.flujo('comparar')['ok'] is False and a.flujo('programar')['ok'] is False
    # la última comparación del otro, con el informe en la carpeta de este ordenador
    c = a.comparacion()
    assert c['hay'] and c['totales']['importe_distinto'] == 1
    assert c['excel'] == os.path.join(compartida, C.SUB_INFORMES, 'Cruce SII-contabilidad 2026-12-15.xlsx')
    # los certificados del ordenador que descarga
    s = a.sociedades()
    assert s['consulta'] and s['quien'] == 'ana, en PC-ANA' and s['otros'] == []
    assert s['filas'][0]['cert']['texto'] == 'Vale hasta %s' % HASTA.strftime('%m/%Y')
    assert s['filas'][1]['cert']['estado'] == 'sin' and s['filas'][1]['sii']['texto'] == 'Con avisos'
    assert a.config_actual()['modo'] == 'consulta'


def test_un_ordenador_de_consulta_no_descarga_ni_compara_desde_la_consola(tmp_path, monkeypatch, tareas):
    from controlsii import cli
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    _luis(tmp_path, monkeypatch, ana)
    errores = []
    monkeypatch.setattr(ui, 'error', lambda t: errores.append(t))
    assert cli.cmd_descargar(argparse.Namespace(nif=None, todo=False, programada=True)) == 2
    assert cli.cmd_cruzar(argparse.Namespace(programada=False)) == 2
    assert cli.cmd_programar(None) == 2
    assert len(errores) == 3 and all('ana, en PC-ANA' in t for t in errores)
    assert ('crear' not in [h[0] for h in tareas if isinstance(h, tuple)])


def test_aviso_si_la_carpeta_ya_la_llena_otro_ordenador(tmp_path, monkeypatch):
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    a = A.Api()
    assert a.revisar_carpeta(ana['carpeta_datos'])['otro'] == ''  # el mismo ordenador que la llena
    monkeypatch.setattr(E, 'quien', lambda: {'pc': 'PC-LUIS', 'usuario': 'luis'})
    assert a.revisar_carpeta(ana['carpeta_datos'])['otro'] == 'ana, en PC-ANA'
    r = a.revisar_equipo(ana['carpeta_datos'])
    assert r['ok'] and r['sociedades'] == 2 and r['quien'] == 'ana, en PC-ANA' and r['ultima'] == '15/12/2026 09:00'
    assert a.revisar_equipo(str(tmp_path))['ok'] is False


def test_unirse_desde_la_ventana_y_desde_la_consola(tmp_path, monkeypatch, tareas):
    from controlsii import asistente as AS
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    monkeypatch.setenv('SII_CONFIG', str(tmp_path / 'luis' / 'config.json'))
    monkeypatch.setattr(E, 'documentos', lambda: str(tmp_path / 'luis' / 'Documentos'))
    r = A.Api().unirse_equipo(ana['carpeta_datos'])
    assert r['ok'] and r['resumen']['sociedades'] == 2 and r['resumen']['quien'] == 'ana, en PC-ANA'
    assert E.es_consulta(C.cargar())
    # en la consola: «Se une a un equipo», una carpeta que no vale y luego la buena
    respuestas = iter([str(tmp_path), ana['carpeta_datos']])
    monkeypatch.setattr(ui, 'elegir', lambda pregunta, opciones, defecto=1, grupos=None: 1)
    monkeypatch.setattr(ui, 'preguntar', lambda pregunta, defecto=None: next(respuestas))
    errores = []
    monkeypatch.setattr(ui, 'error', lambda t: errores.append(t))
    monkeypatch.setenv('SII_CONFIG', str(tmp_path / 'marta' / 'config.json'))
    assert AS.paso_modo(C.nueva()) == 'consulta' and len(errores) == 1
    assert E.es_consulta(C.cargar())


# ------------------------------------------------------------------ fase 2: un solo ordenador descarga, con candado
def _sincronizar(origen, destino):
    """Lo que hace OneDrive: lo publicado en una copia de la carpeta aparece en la otra. Los temporales «~$…» no se
    sincronizan; además, el latido del candado los crea y los quita mientras se copia (una prueba que fallaba a veces)."""
    shutil.copytree(os.path.join(origen, E.CARPETA), os.path.join(destino, E.CARPETA), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('~$*'))


def _leer_json(ruta, espera=2.0):
    """El JSON de ruta. En Windows, abrirlo justo cuando otro hilo lo sustituye (el latido del candado, con os.replace)
    da PermissionError un instante: se reintenta (el programa, en equipo.leer, lo toma por «no hay» y vuelve a mirar)."""
    import time
    fin = time.time() + espera
    while True:
        try:
            with open(ruta, encoding='utf-8') as f:
                return json.load(f)
        except PermissionError:
            if time.time() > fin:
                raise
            time.sleep(0.01)


def test_el_candado_de_la_descarga(tmp_path, monkeypatch, tareas):
    import time
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    _, _, compartida = _luis(tmp_path, monkeypatch, ana)
    reloj = [datetime(2026, 12, 15, 9, 0, 0)]
    monkeypatch.setattr(E, '_ahora', lambda: reloj[0])
    monkeypatch.setattr(E, 'LATIDO', 0.02)
    ruta = os.path.join(ana['carpeta_datos'], E.CARPETA, E.CANDADO)
    with E.descargando(ana):
        c = E.candado(ana)
        assert c['pc'] == 'PC-ANA' and c['inicio'] == '2026-12-15T09:00:00'
        reloj[0] = datetime(2026, 12, 15, 9, 1, 0)  # se renueva cada minuto
        fin = time.time() + 5
        while _leer_json(ruta)['latido'] != '2026-12-15T09:01:00' and time.time() < fin:
            time.sleep(0.02)
        assert _leer_json(ruta)['latido'] == '2026-12-15T09:01:00'
        # el ordenador de Luis lo ve (cuando OneDrive lo ha sincronizado)
        _sincronizar(ana['carpeta_datos'], compartida)
        monkeypatch.setattr(E, 'quien', lambda: {'pc': 'PC-LUIS', 'usuario': 'luis'})
        d = A.Api().inicio()
        assert d['descargando'] == {'quien': 'ana, en PC-ANA', 'desde': '09:00', 'propia': False}
    assert not os.path.exists(ruta) and E.candado(ana) is None  # al terminar se quita
    # uno de una descarga cortada a medias (sin renovar en un cuarto de hora) no cuenta
    E._escribir(ruta, {'pc': 'PC-ANA', 'usuario': 'ana', 'inicio': '2026-12-15T09:00:00', 'latido': '2026-12-15T09:01:00'})
    reloj[0] = datetime(2026, 12, 15, 9, 15, 0)
    assert E.candado(ana) is not None
    reloj[0] = datetime(2026, 12, 15, 9, 17, 0)
    assert E.candado(ana) is None


def test_solo_descarga_el_ordenador_que_figura_y_el_relevo(tmp_path, monkeypatch, tareas):
    from controlsii import asistente as AS
    from controlsii import cli, notificar
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    # el ordenador de Luis, configurado (por error) para descargar en la misma carpeta, que él tiene en otra ruta
    compartida = str(tmp_path / 'luis' / 'Fiscal - Documentos' / 'Control SII')
    shutil.copytree(ana['carpeta_datos'], compartida)
    monkeypatch.setenv('SII_CONFIG', str(tmp_path / 'luis' / 'config.json'))
    monkeypatch.setattr(E, 'quien', lambda: {'pc': 'PC-LUIS', 'usuario': 'luis'})
    luis = dict(ana, carpeta_datos=compartida, rutas=dict(ana['rutas'], descargas_aeat=os.path.join(compartida, C.SUB_DESCARGAS)))
    C.guardar(luis)
    assert 'la descarga ahora ana, en PC-ANA' in E.puede_descargar(C.cargar())
    avisos, errores = [], []
    monkeypatch.setattr(notificar, 'avisar', lambda cfg, res, cruce: avisos.append(res['error_general']))
    monkeypatch.setattr(ui, 'error', lambda t: errores.append(t))
    assert cli.cmd_descargar(argparse.Namespace(nif=None, todo=False, programada=True)) == 2
    assert avisos and 'ana, en PC-ANA' in avisos[0]  # la descarga automática no se hace y Windows lo dice
    assert cli.cmd_cruzar(argparse.Namespace(programada=False)) == 2 and cli.cmd_programar(None) == 2
    assert 'ana, en PC-ANA' in A.Api().inicio()['aviso'] and A.Api().descargar()['ok'] is False
    # el relevo: Luis guarda su configuración para descargar; desde entonces descarga él y el de Ana se para
    AS.aplicar(C.cargar(), compartida, '2017/07', luis['sociedades'], {'frecuencia': 'manual'})
    assert E.puede_descargar(C.cargar()) == '' and A.Api().inicio()['aviso'] == ''
    _sincronizar(compartida, ana['carpeta_datos'])
    monkeypatch.setenv('SII_CONFIG', str(tmp_path / 'ana' / 'config.json'))
    monkeypatch.setattr(E, 'quien', lambda: {'pc': 'PC-ANA', 'usuario': 'ana'})
    assert 'la descarga ahora luis, en PC-LUIS' in E.puede_descargar(C.cargar())


def test_nadie_descarga_mientras_descarga_otro(tmp_path, monkeypatch, tareas):
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    with E.descargando(ana):  # Ana descarga; mientras, Luis toma el relevo
        monkeypatch.setattr(E, 'quien', lambda: {'pc': 'PC-LUIS', 'usuario': 'luis'})
        E.publicar(ana, certs=False)
        assert E.puede_descargar(ana).startswith('Ya está descargando ana, en PC-ANA desde las ')
        assert E.puede_descargar(ana, en_curso=False) == ''  # programar sí (no escribe nada ahora)


def test_la_carpeta_del_equipo_no_esta(tmp_path, monkeypatch, tareas):
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    _, _, compartida = _luis(tmp_path, monkeypatch, ana)
    shutil.rmtree(compartida)  # OneDrive dejó de sincronizarla
    d = A.Api().inicio()
    assert 'No encuentro la carpeta del equipo' in d['error_equipo'] and d['tiras']


def test_escrituras_sin_ficheros_a_medias(tmp_path, monkeypatch):
    import sii_actualizar
    from openpyxl import Workbook
    from controlsii import informe as INF
    ana = _ana(tmp_path, monkeypatch)
    _publicar_todo(tmp_path, monkeypatch, ana)
    C.sincronizar_sociedades(ana)
    temporales = [os.path.join(r, f) for r, _, fs in os.walk(tmp_path) for f in fs if f.startswith('~$') or f.endswith('.tmp')]
    assert temporales == []
    # la copia del motor a la carpeta compartida: con el temporal que OneDrive no sube y reintentando si está cogido
    out, base = tmp_path / 'out', tmp_path / 'base'
    (out / 'x').mkdir(parents=True)
    (out / 'x' / 'a.csv').write_text('nuevo', encoding='utf-8')
    reales, vistos = os.replace, []

    def replace(a, b):
        vistos.append(os.path.basename(a))
        if len(vistos) < 3:
            raise PermissionError(32, 'lo tiene otro proceso')
        reales(a, b)
    monkeypatch.setattr(os, 'replace', replace)
    monkeypatch.setattr('time.sleep', lambda s: None)
    assert sii_actualizar.publicar(str(out), str(base), [os.path.join('x', 'a.csv')]) == []
    assert (base / 'x' / 'a.csv').read_text(encoding='utf-8') == 'nuevo' and vistos[0] == '~$a.csv.tmp'
    # un informe abierto en Excel: no se queda a medias ni deja el temporal
    monkeypatch.setattr(os, 'replace', lambda a, b: (_ for _ in ()).throw(PermissionError(32, 'abierto en Excel')))
    with pytest.raises(PermissionError):
        INF.guardar_libro(Workbook(), str(tmp_path / 'inf' / 'Informe.xlsx'))
    assert os.listdir(tmp_path / 'inf') == []
