"""Instalador, actualizaciones, tarea programada, certificados e informe."""
import os
import shutil
import subprocess
import sys
import xml.dom.minidom
from datetime import date

import openpyxl
import pytest

from conftest import RAIZ, cif
from controlsii import __version__
from controlsii import actualizar as A
from controlsii import certificados as CERT
from controlsii import descarga as D
from controlsii import informe as INF
from controlsii import programar as P

INSTALADOR = os.path.join(RAIZ, 'instalar.ps1')


# ---------------------------------------------------------------- instalador
def test_instalador_sin_bom_y_ascii():
    """«irm | iex» muestra un error si el fichero empieza por BOM, y PowerShell 5.1 lee mal lo que no es ASCII."""
    datos = open(INSTALADOR, 'rb').read()
    assert not datos.startswith(b'\xef\xbb\xbf')
    datos.decode('ascii')


@pytest.mark.skipif(not shutil.which('powershell'), reason='solo en Windows')
@pytest.mark.parametrize('script', [INSTALADOR, os.path.join(RAIZ, 'src', 'controlsii', 'motor', 'descargar.ps1')])
def test_scripts_powershell_se_pueden_analizar(script):
    cmd = ("$e=$null; [System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$null,[ref]$e) | Out-Null;"
           " $e.Count" % script.replace("'", "''"))
    r = subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True, timeout=120)
    assert r.stdout.strip() == '0', r.stdout + r.stderr


def _funciones_del_instalador(codigo):
    """Ejecuta en PowerShell solo las funciones del instalador (sin instalar nada) y luego el código dado."""
    cmd = ("$e=$null; $a=[System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$null,[ref]$e);"
           " foreach ($f in $a.FindAll({ $args[0] -is [System.Management.Automation.Language.FunctionDefinitionAst] }, $false))"
           " { iex $f.Extent.Text }; %s" % (INSTALADOR.replace("'", "''"), codigo))
    entorno = {k: v for k, v in os.environ.items() if not k.startswith('CONTROLSII_')}
    return subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True, timeout=120, env=entorno)


@pytest.mark.skipif(not shutil.which('powershell'), reason='solo en Windows')
def test_instalador_textos_con_tilde_y_sin_ventana_fuera_de_la_actualizacion():
    # las tildes de la ventana se escriben con ~ para que el fichero siga siendo ASCII
    r = _funciones_del_instalador("[int[]][char[]](Get-Texto 'versi~on ~<a~>') -join ','")
    assert r.stdout.strip() == ','.join(str(ord(c)) for c in 'versión «a»'), r.stdout + r.stderr
    # instalado a mano (sin CONTROLSII_SIN_ASISTENTE) no se abre ninguna ventana: todo sigue en la consola
    r = _funciones_del_instalador('Start-Ventana')
    assert r.stdout.strip().splitlines()[-1] == 'False', r.stdout + r.stderr


def test_versiones_coinciden():
    texto = open(os.path.join(RAIZ, 'pyproject.toml'), encoding='utf-8').read()
    assert 'version = "%s"' % __version__ in texto


# ---------------------------------------------------------------- actualizaciones
def test_comparar_versiones():
    assert A._tupla('v0.10.0') > A._tupla('0.9.9') > A._tupla('0.2.3')
    assert A._tupla('0.2.3') == A._tupla('v0.2.3')


def test_sin_actualizar_no_consulta_github(monkeypatch):
    monkeypatch.setenv('CONTROLSII_SIN_ACTUALIZAR', '1')
    monkeypatch.setattr(A.urllib.request, 'urlopen', lambda *a, **k: pytest.fail('no debería conectarse'))
    assert A.ultima() is None and A.hay_nueva() is None


def test_hay_nueva(monkeypatch):
    monkeypatch.setattr(A, 'ultima', lambda timeout=2.0: ('99.0.0', '- algo'))
    assert A.hay_nueva()[0] == '99.0.0'
    monkeypatch.setattr(A, 'ultima', lambda timeout=2.0: (__version__, ''))
    assert A.hay_nueva() is None


# ---------------------------------------------------------------- tarea programada
@pytest.mark.parametrize('prog, esperado', [
    ({'frecuencia': 'diaria', 'hora': '08:00'}, 'ScheduleByDay'),
    ({'frecuencia': 'semanal', 'hora': '07:30', 'dia': 0}, 'Monday'),
    ({'frecuencia': 'mensual', 'hora': '09:15', 'dia': 16}, '<Day>16</Day>'),
])
def test_xml_de_la_tarea(prog, esperado):
    x = P._xml(prog, r'C:\Ruta con espacios & cosas\control-sii.exe', 'descargar --programada')
    xml.dom.minidom.parseString(x.replace('encoding="UTF-16"', 'encoding="UTF-8"'))  # XML bien formado
    assert esperado in x and '&amp; cosas' in x and 'T%s:00' % prog['hora'] in x


# ---------------------------------------------------------------- certificados
def test_interpretar_certificado_de_representante():
    n = cif('B', '1111111')
    s = 'CN=12345678Z NOMBRE APELLIDO (R: %s), OID.2.5.4.97=VATES-%s, O="ENERGIAS DEL NORTE, S.L.", C=ES' % (n, n)
    assert CERT.interpretar(s) == (n, 'ENERGIAS DEL NORTE, S.L.', '12345678Z NOMBRE APELLIDO')


def test_buscar_certificado_vigente_mas_largo():
    n = cif('B', '1111111')
    certs = [{'nif': n, 'vigente': True, 'hasta': date(2027, 1, 1), 'subject': ''},
             {'nif': n, 'vigente': True, 'hasta': date(2028, 1, 1), 'subject': ''},
             {'nif': n, 'vigente': False, 'hasta': date(2029, 1, 1), 'subject': ''}]
    assert CERT.buscar(certs, n)['hasta'] == date(2028, 1, 1)
    assert CERT.buscar(certs, cif('B', '2222222')) is None


def test_mejor_el_certificado_que_windows_da_por_bueno():
    """Uno de prueba (o hecho a mano) que dure más no gana al de verdad: primero los que Windows da por buenos, como en
    la descarga. Si solo hay uno que no lo es, se usa igual, con su aviso."""
    n = cif('B', '0010001')
    bueno = {'nif': n, 'nombre': 'A', 'vigente': True, 'hasta': date(2027, 1, 1), 'dias': 400, 'subject': '', 'valido': True}
    prueba = dict(bueno, hasta=date(2036, 1, 1), dias=3000, valido=False)
    assert CERT.buscar([prueba, bueno], n) is bueno and CERT.de_sociedades([prueba, bueno]) == [bueno]
    assert CERT.buscar([prueba], n) is prueba  # el único: se usa, y se avisa
    assert 'no lo da por bueno' in CERT.estado_texto(prueba) and CERT.estado_texto(bueno) == '[green]✓[/]'
    from controlsii.ventana.api import estado_cert
    assert estado_cert(prueba)['estado'] == 'dudoso' and estado_cert(bueno)['estado'] == 'ok'
    # el mismo criterio en la lista de certificados y en la descarga
    motor = open(os.path.join(RAIZ, 'src', 'controlsii', 'motor', 'descargar.ps1'), encoding='utf-8', errors='replace').read()
    for clave in ('Test-CertificadoValido', '1.3.6.1.5.5.7.3.2', '2.5.29.37.0', 'X509RevocationMode]::NoCheck'):
        assert clave in motor and clave in CERT._PS, clave


# ---------------------------------------------------------------- revisión de meses
def test_revision_profunda_una_vez_al_mes():
    cfg = {'revisar_meses': 1, 'revision_profunda_meses': 12}
    assert D.meses_a_revisar(cfg, date(2027, 1, 5)) == (12, True)
    D._guardar_estado({'revision_profunda': '2027-01'})
    assert D.meses_a_revisar(cfg, date(2027, 1, 20)) == (1, False)
    assert D.meses_a_revisar(cfg, date(2027, 2, 2)) == (12, True)


# ---------------------------------------------------------------- informe
def test_informe_excel(tmp_path):
    n = cif('B', '1111111')
    soc = [{'nif': n, 'nombre': 'ENERGIAS DEL NORTE, S.L.'}]
    fila = dict(nif_tit=n, libro='E', numero='N1', fecha=date(2026, 11, 3), f_contab=None, nif='X', nombre='C',
                base=100.0, cuota=21.0, total=121.0, origen='l.xlsx (fila 2)', resultado='FUERA DE PLAZO', detalle='',
                periodo_sii='', fexp_sii=None, base_sii=None, cuota_sii=None, total_sii=None, estado_sii='', dias=9)
    ruta = tmp_path / 'informe.xlsx'
    INF.escribir(str(ruta), [fila], [], [], soc, [], {(n, 'E'): ['2026/11']}, date(2026, 12, 16))
    wb = openpyxl.load_workbook(ruta)
    assert wb.sheetnames[:3] == ['Resumen', 'Sin enviar', 'Importe distinto']
    ws = wb['Sin enviar']
    assert ws['B2'].value == 'Facturas sin enviar al SII' and ws['B4'].value == 'EUR · Cruce del 16/12/2026'
    assert ws['D6'].value == 'Nº factura' and ws['D7'].value == 'N1'
    assert ws['I7'].number_format == '#,##0.00;(#,##0.00);"–"' and ws['I7'].font.name == 'Arial'
    assert not ws.sheet_view.showGridLines and ws.freeze_panes == 'C7'
    res = wb['Resumen']
    total = next(r for r in range(7, res.max_row + 1) if res.cell(r, 2).value == 'Total')
    assert res.cell(total, 6).value.startswith('=SUBTOTAL(9,F7:F')
    assert not any(ws.merged_cells.ranges for ws in wb.worksheets)
    d = INF.resumen_json(str(tmp_path / 'r.json'), [fila], [], [], soc, [], date(2026, 12, 16), str(ruta))
    assert d['totales']['fuera_de_plazo'] == 1


def test_sin_acentos_rotos(tmp_path):
    """Ningún texto del programa ni del informe con acentos mal codificados («CÃ³mo» en vez de «Cómo»)."""
    import glob
    import zipfile
    roto = ('Ã', 'Â', 'â€')
    for f in glob.glob(os.path.join(RAIZ, 'src', '**', '*.py'), recursive=True) + [os.path.join(RAIZ, 'README.md')]:
        texto = open(f, encoding='utf-8').read()
        assert not any(x in texto for x in roto), f
    n = cif('B', '1111111')
    ruta = tmp_path / 'i.xlsx'
    INF.escribir(str(ruta), [], [], [], [{'nif': n, 'nombre': 'COMPAÑÍA, S.L.'}], [], {}, date(2026, 12, 16))
    import html
    with zipfile.ZipFile(ruta) as z:  # con lxml, openpyxl escribe los acentos como referencias (C&#243;mo): es lo mismo
        xml_total = html.unescape(''.join(z.read(x).decode('utf-8') for x in z.namelist() if x.endswith('.xml')))
    assert 'Cómo leer este informe' in xml_total and 'Léeme' in xml_total
    assert not any(x in xml_total for x in roto)
