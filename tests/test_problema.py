"""Enviar un problema: el informe tapa los datos, se enseña antes y no se envía nada solo. Datos inventados."""
import json
import os

import pytest

from controlsii import cli
from controlsii import config as C
from controlsii import problema as PR

UNO = 'B00000001'


def _cfg(tmp_path):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    cfg['sociedades'] = [{'nif': UNO, 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '01. EMPRESA UNO'},
                         {'nif': 'B00000002', 'nombre': 'EMPRESA DOS, S.L.', 'carpeta': '02. EMPRESA DOS'}]
    cfg['rutas']['logs'] = str(tmp_path / 'logs')
    os.makedirs(cfg['rutas']['logs'])
    C.guardar(cfg)
    return C.cargar()


def test_tapa_los_datos(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    monkeypatch.setenv('USERNAME', 'pepito')
    casa = os.path.expanduser('~')
    texto = ('Descargando Empresa Uno, S.L. (B00000001) en ' + casa + r'\OneDrive - Grupo Ejemplo\01. EMPRESA UNO'
             ' · proveedor A28000006 y ESA28000006 · DNI 12345678Z · NIE X1234567L · otra vez A28000006'
             ' · correo ana.perez@ejemplo.es · certificado CN=ANA PEREZ - 12345678Z, O=EMPRESA DOS, S.L.'
             ' · usuario pepito')
    t = PR.tapar(texto, cfg)
    for dato in ('Empresa Uno', 'EMPRESA UNO', 'B00000001', 'A28000006', '12345678Z', 'X1234567L', 'ana.perez',
                 'ANA PEREZ', 'Grupo Ejemplo', 'pepito', 'EMPRESA DOS'):
        assert dato not in t, dato
    assert 'Sociedad 1' in t and 'Carpeta 1' in t and 'NIF-sociedad-1' in t and '%USERPROFILE%' in t
    assert t.count('NIF-1 ') == 3  # el mismo NIF de un tercero, con o sin «ES», lleva siempre la misma marca
    assert '<correo>' in t and 'CN=<oculto>' in t and '<usuario>' in t


def test_informe(tmp_path):
    cfg = _cfg(tmp_path)
    logs = cfg['rutas']['logs']
    with open(os.path.join(logs, 'ultimo_resultado.json'), 'w', encoding='utf-8') as f:
        json.dump({'fecha': '2026-12-17 10:00', 'duracion_segundos': 30, 'sociedades': [
            {'sociedad': 'EMPRESA UNO, S.L.', 'estado': 'OK'}, {'sociedad': 'EMPRESA DOS, S.L.', 'estado': 'OK'}]}, f)
    with open(os.path.join(logs, 'sii_2026-12-17_1000.log'), 'w', encoding='utf-8') as f:
        f.write('\n'.join('línea %d de EMPRESA UNO, S.L. con B00000001' % i for i in range(300)))
    with open(os.path.join(logs, 'ultimo_error.txt'), 'w', encoding='utf-8') as f:
        f.write('Traceback: ValueError en la carpeta 01. EMPRESA UNO')
    t = PR.informe(cfg, 'Al descargar sale un error en EMPRESA UNO, S.L.')
    assert 'Control SII' in t and 'Sociedades: 2' in t and 'Estados: OK 2' in t
    assert 'Al descargar sale un error en Sociedad 1' in t  # la descripción también se tapa
    assert 'Último error inesperado' in t and 'Carpeta 1' in t
    assert 'últimas 150 líneas' in t and 'línea 299' in t and 'línea 100 ' not in t
    assert 'EMPRESA UNO' not in t and 'B00000001' not in t


def test_informe_sin_configurar():
    assert 'aún no está configurado' in PR.informe(None, '')


def test_registra_el_ultimo_error(tmp_path, monkeypatch):
    monkeypatch.setattr(PR, 'carpeta_logs', lambda cfg=None: str(tmp_path))
    try:
        raise ValueError('algo raro')
    except ValueError as e:
        PR.registrar_error(e)
    texto = open(tmp_path / 'ultimo_error.txt', encoding='utf-8').read()
    assert 'ValueError: algo raro' in texto and 'Control SII' in texto


def test_enviar(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    respuestas = iter(['No me deja descargar\nSale un aviso en rojo', 'esto no es un correo', 'soporte@ejemplo.es'])
    pantalla, largas = [], []

    def preguntar(pregunta, defecto=None, largo=False):
        largas.append(largo)
        return next(respuestas)
    monkeypatch.setattr(PR.ui, 'preguntar', preguntar)
    monkeypatch.setattr(PR.ui, 'si_no', lambda pregunta, defecto=True: True)
    monkeypatch.setattr(PR.ui, 'texto', lambda t='': pantalla.append(t))
    abiertos = []
    monkeypatch.setattr(PR, 'abrir_correo', lambda *a: abiertos.append(a) or 'outlook')
    assert PR.enviar(cfg) == 0
    assert largas[0] is True and not any(largas[1:])  # la descripción, en un cuadro grande; el correo, en una línea
    para, asunto, cuerpo, adjunto = abiertos[0]
    assert para == 'soporte@ejemplo.es' and 'Control SII' in asunto and 'No me deja descargar\nSale un aviso en rojo' in cuerpo
    assert os.path.isfile(adjunto) and 'Sale un aviso en rojo' in open(adjunto, encoding='utf-8-sig').read()
    assert any('No me deja descargar' in str(t) for t in pantalla)  # se enseña antes de enviarlo
    assert C.cargar()['soporte'] == 'soporte@ejemplo.es'  # y se recuerda


def test_si_no_quiere_no_se_abre_nada(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    monkeypatch.setattr(PR.ui, 'preguntar', lambda pregunta, defecto=None, largo=False: 'algo')
    monkeypatch.setattr(PR.ui, 'si_no', lambda pregunta, defecto=True: False)
    monkeypatch.setattr(PR, 'abrir_correo', lambda *a: pytest.fail('no debe abrir el correo'))
    assert PR.enviar(cfg) == 0


def test_destinatario_por_defecto(tmp_path):
    cfg = _cfg(tmp_path)
    assert PR.destino(cfg) == PR.SOPORTE == 'alvice89@gmail.com'
    cfg['soporte'] = 'otra@ejemplo.es'
    assert PR.destino(cfg) == 'otra@ejemplo.es'
    assert PR.abrir_correo('a@b.es', 'x', 'y', 'z') is None  # en los tests no se abre ninguna ventana


def test_un_fallo_inesperado_se_registra(monkeypatch):
    registrados = []
    monkeypatch.setattr(PR, 'registrar_error', lambda e=None: registrados.append(e))

    def falla(a):
        raise RuntimeError('fallo de prueba')
    monkeypatch.setattr(cli, 'cmd_estado', falla)
    with pytest.raises(SystemExit) as e:
        cli.main(['estado'])
    assert e.value.code == 1 and isinstance(registrados[0], RuntimeError)
