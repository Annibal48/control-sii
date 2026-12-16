"""Aviso de Windows tras la descarga automática (sin mostrarlo: CONTROLSII_SIN_AVISOS está puesto en conftest)."""
import xml.dom.minidom

from controlsii import notificar as N

OK = {'sociedades': [{'sociedad': 'EMPRESA A', 'estado': 'OK', 'periodos': [{'registros': 10}, {'registros': 5}]}]}


def test_todo_correcto():
    t, lineas, inc = N.resumen(OK, {'totales': {'ok': 120}})
    assert t == 'Control SII: todo correcto' and not inc
    assert lineas == ['Descargadas 15 facturas de 1 sociedad.', 'Contabilidad y SII cuadran: 120 correctas.']


def test_incidencias_primero():
    res = {'sociedades': OK['sociedades'] + [{'sociedad': 'EMPRESA B', 'estado': 'SIN CERTIFICADO'}]}
    t, lineas, inc = N.resumen(res, {'totales': {'ok': 1000, 'fuera_de_plazo': 1, 'importe_distinto': 2,
                                                 'pendientes_en_plazo': 3, 'proveedores_no_tenemos': 4}})
    assert inc and t == 'Control SII: 4 cosas que revisar'
    assert lineas[0] == 'Sin certificado: EMPRESA B'
    assert '1 factura sin enviar fuera de plazo' in lineas and '2 facturas con importe distinto' in lineas
    assert lineas[-1] == '3 facturas pendientes de enviar, aún en plazo'


def test_descarga_fallida_y_sin_cruce():
    t, lineas, inc = N.resumen({'error_general': 'No se encuentra el certificado'}, None)
    assert inc and lineas == ['La descarga no se ha hecho: No se encuentra el certificado']
    assert N.resumen(None, None)[2]


def test_xml_valido_con_rutas_raras(tmp_path):
    informe = tmp_path / 'Cruce & más 2026.xlsx'
    x = N.xml_aviso('Control SII: <todo> "bien"', ['a & b'], str(informe), str(tmp_path))
    doc = xml.dom.minidom.parseString(x)
    t = doc.documentElement
    assert t.getAttribute('launch').startswith('file:///') and '%20' in t.getAttribute('launch')
    assert [a.getAttribute('content') for a in doc.getElementsByTagName('action')] == ['Abrir informe', 'Abrir carpeta', 'Cerrar']


def test_preferencia(monkeypatch):
    vistos = []
    monkeypatch.setattr(N, 'mostrar', lambda *a: vistos.append(a) or True)
    assert N.avisar({'aviso': 'nunca'}, None, None) is False
    assert N.avisar({'aviso': 'incidencias'}, OK, {'totales': {'ok': 5}}) is False
    assert N.avisar({'aviso': 'incidencias'}, None, None) is True
    assert N.avisar({}, OK, {'totales': {'ok': 5}, 'excel': 'no-existe.xlsx'}) is True
    assert vistos[-1][2] is None  # el informe no existe: no se ofrece abrirlo


def test_sociedad_fuera_del_sii_no_es_incidencia():
    res = {'sociedades': OK['sociedades'] + [{'sociedad': 'EMPRESA C', 'estado': 'NO ESTA EN EL SII'}]}
    t, lineas, inc = N.resumen(res, None)
    assert not inc and lineas == ['Descargadas 15 facturas de 1 sociedad.']
