"""Comprobaciones de la revisión de seguridad. Datos inventados."""
import csv
import glob
import json
import os
import re
import subprocess
import time
import zipfile

import pytest
from openpyxl import Workbook

from controlsii import actualizar as A
from controlsii import config as C
from controlsii import informe as INF
from controlsii import libros as L
from controlsii import programar as P
from controlsii import sistema
from controlsii import ui
import sii_actualizar
import sii_comun
import sii_excel

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FORMULA = '=HYPERLINK("http://ejemplo.invalid/x","Pulsa aquí")'


def _xml_hojas(ruta):
    with zipfile.ZipFile(ruta) as z:
        return ''.join(z.read(n).decode('utf-8') for n in z.namelist() if n.startswith('xl/worksheets/sheet'))


# ------------------------------------------------------------------ texto que empieza por «=» en los Excel
def test_texto_de_la_aeat_no_es_formula_en_el_libro(tmp_path):
    wb = Workbook()
    sii_excel._hoja_datos(wb, 'Datos', ['Nombre o Razón Social', 'Nº Serie + Nº Factura', 'Base Imponible'],
                          [['PROVEEDOR UNO, S.L.', FORMULA, '100,00']], 'FFFFFF',
                          extra=[('Doble', lambda n, H: '=C%d*2' % n, None)])
    ruta = tmp_path / 'libro.xlsx'
    wb.save(ruta)
    xml = _xml_hojas(ruta)
    assert 'HYPERLINK' not in xml.split('<f>')[-1] if '<f>' in xml else True
    assert '<f>C2*2</f>' in xml           # la columna calculada sigue siendo fórmula
    assert xml.count('<f>') == 1          # y el nº de factura no


def test_texto_del_libro_no_es_formula_en_el_informe(tmp_path):
    wb = Workbook()
    INF._hoja(wb, 'Proveedores', ['Proveedor', 'Nº factura', 'Total'], [['PROVEEDOR UNO, S.L.', FORMULA, 10.0]],
              [30, 20, 12], total=[2])
    ruta = tmp_path / 'informe.xlsx'
    wb.save(ruta)
    xml = _xml_hojas(ruta)
    assert 'HYPERLINK' not in ''.join(re.findall(r'<f>(.*?)</f>', xml))
    assert 'SUBTOTAL' in xml  # el total sí es una fórmula


def test_libro_grande_sin_recorrer_la_hoja_en_cada_fila(monkeypatch):
    """Guardar un libro de muchas filas no puede recorrer la hoja entera en cada fila (ws.max_row, ws[n]): con miles
    de facturas, eso convertía el guardado de una sociedad en minutos."""
    from openpyxl.worksheet.worksheet import Worksheet
    cuenta = {'n': 0}
    for nombre in ('max_row', 'max_column'):
        def contar(self, _original=getattr(Worksheet, nombre)):
            cuenta['n'] += 1
            return _original.fget(self)
        monkeypatch.setattr(Worksheet, nombre, property(contar))
    filas = [['PROVEEDOR %d, S.L.' % i, 'F-%d' % i, '%d,00' % i] for i in range(2000)]
    filas[7][1] = FORMULA
    wb = Workbook()
    sii_excel._hoja_datos(wb, 'Datos', ['Nombre o Razón Social', 'Nº Serie + Nº Factura', 'Base Imponible'], filas,
                          'FFFFFF', extra=[('Doble', lambda n, H: '=C%d*2' % n, None)])
    assert cuenta['n'] < 100, cuenta
    ws = wb['Datos']
    assert ws.cell(row=9, column=2).data_type == 's'  # el nº de factura raro, como texto
    assert ws.cell(row=9, column=4).data_type == 'f'  # la columna calculada, fórmula


def test_anadir_protege_solo_las_columnas_de_datos():
    wb = Workbook()
    ws = wb.active
    sii_excel._anadir(ws, ['=raro', 'normal', '=SUM(1,2)'], 2)
    sii_excel._anadir(ws, ('=otro', 5))
    assert [c.data_type for c in ws[1]] == ['s', 's', 'f']
    assert ws.cell(row=2, column=1).data_type == 's' and ws.cell(row=2, column=2).data_type == 'n'


def test_ninguna_hoja_se_recorre_en_cada_fila():
    for f in glob.glob(os.path.join(RAIZ, 'src', 'controlsii', '**', '*.py'), recursive=True):
        assert not re.search(r'\[\s*\w+\.max_row\s*\]', open(f, encoding='utf-8').read()), f


# ------------------------------------------------------------------ NIF y carpeta de cada sociedad
@pytest.mark.parametrize('nif, carpeta, valida', [
    ('B00000001', '01. EMPRESA UNO', True),
    ('B00000001', '..', False),
    ('B00000001', '..\\..\\Inicio', False),
    ('B00000001', 'C:\\Windows', False),
    ('B00000001', 'sub/carpeta', False),
    ('B00000001', '', False),
    ('B00000001', ' EMPRESA', False),
    ("B0000000'", '01. EMPRESA UNO', False),
    ('B00000001</sii:NIF>', '01. EMPRESA UNO', False),
    ('b00000001', '01. EMPRESA UNO', False),
])
def test_sociedad_valida(nif, carpeta, valida):
    assert C.sociedad_valida({'nif': nif, 'carpeta': carpeta}) is valida
    assert sii_comun.sociedad_valida(nif, carpeta) is valida


def test_cargar_descarta_sociedades_no_validas(tmp_path):
    cfg = C.nueva()
    cfg['carpeta_datos'] = str(tmp_path)
    cfg['sociedades'] = [{'nif': 'B00000001', 'nombre': 'EMPRESA UNO, S.L.', 'carpeta': '01. EMPRESA UNO'},
                         {'nif': 'B00000002', 'nombre': 'MALA, S.L.', 'carpeta': '..\\..\\fuera'}]
    C.guardar(cfg)
    assert [s['nif'] for s in C.cargar()['sociedades']] == ['B00000001']


def _sociedades_csv(base, filas):
    os.makedirs(os.path.join(base, C.CONSOLIDADO), exist_ok=True)
    with open(os.path.join(base, C.CONSOLIDADO, 'SII_Sociedades.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(C.CAB_SOCIEDADES)
        w.writerows(filas)


def test_carpeta_existente_con_filas_no_validas(tmp_path):
    _sociedades_csv(str(tmp_path), [['B00000001', 'EMPRESA UNO, S.L.', '01. EMPRESA UNO'],
                                    ['B00000002', 'MALA, S.L.', '..\\..\\fuera'],
                                    ['X<1>', 'MALA DOS', '02. MALA']])
    assert [s['nif'] for s in C.sociedades_existentes(str(tmp_path))] == ['B00000001']
    sii_actualizar.CD = C.CONSOLIDADO
    _, socs = sii_actualizar.cargar_sociedades(str(tmp_path))
    assert [s[0] for s in socs] == ['B00000001']


def test_motor_valida_nif_y_carpeta_y_escapa_el_xml():
    ps1 = open(os.path.join(RAIZ, 'src', 'controlsii', 'motor', 'descargar.ps1'), encoding='utf-8').read()
    assert "[regex]::Escape($n)" in ps1
    assert "<sii:NIF>' + (& $esc $n) +" in ps1
    assert "'^[A-Z0-9]{9}$'" in ps1


# ------------------------------------------------------------------ ficheros de contabilidad raros
def test_libro_que_declara_un_tamano_enorme(tmp_path):
    """Una hoja que dice ocupar A1:XFD1048576 no se rellena hasta ahí (se leen solo sus celdas)."""
    wb = Workbook()
    ws = wb.active
    for fila in (['Fecha', 'Número factura', 'NIF', 'Base imponible', 'Cuota IVA'],
                 ['01/11/2026', 'F1', 'B00000001', 100, 21], ['02/11/2026', 'F2', 'B00000001', 200, 42]):
        ws.append(fila)
    sano, raro = tmp_path / 'sano.xlsx', tmp_path / 'raro.xlsx'
    wb.save(sano)
    with zipfile.ZipFile(sano) as zi, zipfile.ZipFile(raro, 'w', zipfile.ZIP_DEFLATED) as zo:
        for n in zi.namelist():
            datos = zi.read(n)
            if n == 'xl/worksheets/sheet1.xml':
                datos = re.sub(rb'<dimension ref="[^"]*"\s*/>', b'<dimension ref="A1:XFD1048576"/>', datos)
                assert b'XFD1048576' in datos
            zo.writestr(n, datos)
    t = time.monotonic()
    hojas = L.leer_tabla(str(raro))
    assert time.monotonic() - t < 10
    assert len(hojas[0][1]) == 3 and max(len(f) for f in hojas[0][1]) == 5


def test_libro_con_demasiadas_filas(tmp_path, monkeypatch):
    monkeypatch.setattr(L, 'MAX_FILAS', 2)
    ruta = tmp_path / 'libro.csv'
    ruta.write_text('Fecha;Número;NIF\n01/11/2026;F1;B00000001\n02/11/2026;F2;B00000001\n', encoding='utf-8')
    with pytest.raises(ValueError, match='no parece un libro de IVA'):
        L.leer_tabla(str(ruta))


# ------------------------------------------------------------------ programas y tareas de Windows
def test_powershell_por_su_ruta_completa():
    if os.name == 'nt':
        assert os.path.isabs(sistema.POWERSHELL) and os.path.isfile(sistema.POWERSHELL)
    for f in glob.glob(os.path.join(RAIZ, 'src', 'controlsii', '*.py')):
        assert "['powershell'" not in open(f, encoding='utf-8').read(), f


class _Motor:
    """Lo que devuelve subprocess.Popen al lanzar el motor, con la salida que se le dé."""
    pid = 4321

    def __init__(self, leer):
        self.stdout = type('Salida', (), {'readline': staticmethod(leer)})()
        self.terminado = False

    def poll(self):
        return 0 if self.terminado else None

    def wait(self):
        return 0

    def kill(self):
        raise AssertionError('debería pararse con taskkill')


def test_cancelar_para_el_motor(monkeypatch):
    """Con Ctrl-C la descarga se corta de verdad: el motor corre sin consola y seguía descargando por detrás (la
    siguiente descarga decía «ya hay otra en curso»). Se para con todo lo que haya lanzado."""
    from controlsii import descarga as D
    parado = []

    def ctrl_c():
        raise KeyboardInterrupt
    monkeypatch.setattr(D.subprocess, 'Popen', lambda *a, **k: _Motor(ctrl_c))
    monkeypatch.setattr(D.subprocess, 'run', lambda args, **k: parado.append(args))
    with pytest.raises(KeyboardInterrupt):
        D.lanzar(['motor'], {}, lambda e: None)
    assert parado == [[sistema.TASKKILL, '/PID', '4321', '/T', '/F']]


def test_descarga_normal_no_para_nada(monkeypatch):
    from controlsii import descarga as D
    lineas = iter([b'@@{"tipo": "fin"}\n', b'aviso de PowerShell\n', b''])
    eventos, parado = [], []
    monkeypatch.setattr(D.subprocess, 'Popen', lambda *a, **k: _Motor(lambda: next(lineas)))
    monkeypatch.setattr(D.subprocess, 'run', lambda args, **k: parado.append(args))
    assert D.lanzar(['motor'], {}, eventos.append) == (0, ['aviso de PowerShell'])
    assert eventos == [{'tipo': 'fin'}] and parado == []


def test_hora_de_la_tarea_validada():
    assert 'T09:30:00' in P._xml({'frecuencia': 'diaria', 'hora': '09:30'}, 'control-sii.exe', 'descargar')
    with pytest.raises(ValueError):
        P._xml({'frecuencia': 'diaria', 'hora': '09:00</StartBoundary><Exec>'}, 'control-sii.exe', 'descargar')


# ------------------------------------------------------------------ actualización
URL_029 = 'https://github.com/otra-cuenta/control-sii/releases/download/v0.2.9/instalar.ps1'


def test_actualizar_instala_la_version_ensenada(monkeypatch):
    lanzado = []
    monkeypatch.setattr(A.subprocess, 'Popen', lambda args, **k: lanzado.append((args, k)))
    A.instalar('0.2.9', URL_029)
    args, k = lanzado[-1]
    assert args[0] == sistema.POWERSHELL
    assert 'irm %s | iex; exit 1' % URL_029 in args[-1]
    assert "CONTROLSII_VERSION='0.2.9'" in args[-1] and "CONTROLSII_DESDE_PROGRAMA='%d'" % os.getpid() in args[-1]
    # sin consola: el progreso se ve en la ventana del instalador, que sale con 0 al abrirse
    assert k['creationflags'] == getattr(subprocess, 'CREATE_NO_WINDOW', 0) and k['stdout'] == subprocess.DEVNULL
    A.instalar('0.2.9', URL_029 + "; Remove-Item x")  # una dirección con otra cosa no entra en la orden
    assert 'irm %s | iex' % A.INSTALADOR in lanzado[-1][0][-1] and 'Remove-Item' not in lanzado[-1][0][-1]
    A.instalar('0.3.0', URL_029)  # ni el instalador de otra versión
    assert 'irm %s | iex' % A.INSTALADOR in lanzado[-1][0][-1] and "CONTROLSII_VERSION='0.3.0'" in lanzado[-1][0][-1]
    A.instalar("0.2.9'; Remove-Item x")  # una versión con otra cosa no entra en la orden
    assert 'irm %s | iex' % A.INSTALADOR in lanzado[-1][0][-1] and 'Remove-Item' not in lanzado[-1][0][-1]
    # de reserva, en una consola como antes: se cierra sola si va bien y, si no, se queda abierta con el mensaje
    A.instalar('0.2.9', URL_029, consola=True)
    args, k = lanzado[-1]
    assert "CONTROLSII_SIN_VENTANA='1'" in args[-1] and 'irm %s | iex' % URL_029 in args[-1]
    assert 'if ($env:CONTROLSII_ABIERTO) { Start-Sleep' in args[-1] and 'pause' in args[-1]
    assert k['creationflags'] == getattr(subprocess, 'CREATE_NEW_CONSOLE', 0)


def test_esperar_la_ventana_de_la_actualizacion():
    class Proceso:
        def __init__(self, codigo):
            self.codigo, self.matado = codigo, False

        def wait(self, timeout=None):
            if self.codigo is None:
                raise subprocess.TimeoutExpired('powershell', timeout)
            return self.codigo

        def kill(self):
            self.matado = True
    assert A.esperar(Proceso(0)) is True and A.esperar(Proceso(1)) is False
    colgado = Proceso(None)
    assert A.esperar(colgado, limite=0.1) is False and colgado.matado


def test_desde_la_consola_si_no_se_abre_la_ventana_va_en_otra_consola(monkeypatch):
    lanzados = []
    monkeypatch.setattr(A, 'instalar', lambda version=None, instalador=None, consola=False: lanzados.append(consola) or consola)
    monkeypatch.setattr(A, 'esperar', lambda p, limite=90: False)
    A.actualizar_ahora('0.2.9', URL_029)
    assert lanzados == [False, True]
    lanzados.clear()
    monkeypatch.setattr(A, 'esperar', lambda p, limite=90: True)
    A.actualizar_ahora('0.2.9', URL_029)
    assert lanzados == [False]


def test_versiones_por_el_numero_del_repositorio():
    """Ni el programa ni el instalador preguntan a GitHub por el nombre de la cuenta, que puede cambiar de manos."""
    assert A.API == 'https://api.github.com/repositories/%d/releases/latest' % A.REPO_ID
    ps1 = open(os.path.join(RAIZ, 'instalar.ps1'), encoding='utf-8').read()
    assert '$RepoId = %d' % A.REPO_ID in ps1 and 'api.github.com/repositories/$RepoId/releases/' in ps1
    for f in glob.glob(os.path.join(RAIZ, 'src', 'controlsii', '**', '*.py'), recursive=True) + [os.path.join(RAIZ, 'instalar.ps1')]:
        assert 'api.github.com/repos/' not in open(f, encoding='utf-8').read(), f


def test_version_de_github_con_nombre_raro(monkeypatch):
    class R:
        def __init__(self, d):
            self.d = json.dumps(d).encode()

        def read(self, *a):
            return self.d

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.delenv('CONTROLSII_SIN_ACTUALIZAR', raising=False)
    monkeypatch.setattr(A.urllib.request, 'urlopen', lambda *a, **k: R({'tag_name': 'v9.9.9[/]', 'body': ''}))
    assert A.ultima() is None
    bueno = 'https://github.com/otra-cuenta/control-sii/releases/download/v9.9.9/instalar.ps1'
    for url, esperado in [(bueno, bueno),
                          (bueno.replace('9.9.9', '9.9.8'), None),                 # de otra versión
                          ('https://ejemplo.invalid/v9.9.9/instalar.ps1', None),    # fuera de GitHub
                          (bueno.replace('otra-cuenta', "otra'cuenta"), None)]:
        d = {'tag_name': 'v9.9.9', 'body': '- [/] nota', 'assets': [{'name': 'instalar.ps1', 'browser_download_url': url}]}
        monkeypatch.setattr(A.urllib.request, 'urlopen', lambda *a, d=d, **k: R(d))
        assert A.ultima() == ('9.9.9', '- [/] nota', esperado)


def test_la_actualizacion_baja_actualizar_ps1(monkeypatch):
    """Cada versión publica el instalador también como actualizar.ps1: la actualización baja ese, y GitHub cuenta aparte
    las instalaciones (instalar.ps1, el enlace del README) y las actualizaciones. Sin que el programa envíe nada."""
    base = 'https://github.com/otra-cuenta/control-sii/releases/download/v9.9.9/'
    inst = {'name': 'instalar.ps1', 'browser_download_url': base + 'instalar.ps1'}
    act = {'name': 'actualizar.ps1', 'browser_download_url': base + 'actualizar.ps1'}
    assert A._instalador({'assets': [inst, act]}, '9.9.9') == base + 'actualizar.ps1'
    assert A._instalador({'assets': [inst]}, '9.9.9') == base + 'instalar.ps1'  # las versiones de antes solo traen este
    otra = dict(act, browser_download_url=base.replace('9.9.9', '9.9.8') + 'actualizar.ps1')
    assert A._instalador({'assets': [inst, otra]}, '9.9.9') == base + 'instalar.ps1'  # el de otra versión no vale
    assert A._instalador({'assets': [dict(act, browser_download_url=base + 'instalar.ps1')]}, '9.9.9') is None
    lanzado = []
    monkeypatch.setattr(A.subprocess, 'Popen', lambda args, **k: lanzado.append(args))
    A.instalar('9.9.9', base + 'actualizar.ps1')
    assert 'irm %sactualizar.ps1 | iex' % base in lanzado[-1][-1]


# ------------------------------------------------------------------ texto con corchetes
def test_corchetes_en_los_datos_no_paran_el_programa():
    with ui.capturar(100) as buf:
        ui.texto('Proveedor [/] raro')
        ui.aviso('Mensaje de la AEAT [/b] raro')
        ui.info('[/]')
        ui.campos([('Fichero', 'C:\\Datos\\[/]libro.csv')])
        ui.tabla(['Sociedad', 'Estado'], [['EMPRESA [/x]', '[green]✓[/] correcta']])
    texto = buf.getvalue()
    assert 'Proveedor [/] raro' in texto and 'EMPRESA [/x]' in texto and '[green]' not in texto


def test_el_instalador_abre_la_version_nueva_al_actualizar():
    """Desde el programa (CONTROLSII_SIN_ASISTENTE) y si ya estaba instalado, abre la versión nueva y lo indica."""
    ps1 = open(os.path.join(RAIZ, 'instalar.ps1'), encoding='utf-8').read()
    paso = ps1[ps1.index('if ($env:CONTROLSII_SIN_ASISTENTE) {'):ps1.index('# 6. asistente')]
    assert 'if ($habia)' in paso and 'Start-Process -FilePath $abrir' in paso and "$env:CONTROLSII_ABIERTO = '1'" in paso
    assert ps1.index('Control SII actualizado') < ps1.index('Start-Process -FilePath $abrir')  # solo tras instalar bien


# ------------------------------------------------------------------ guardar la configuración y quitar la tarea
def test_guardar_reintenta_si_windows_lo_niega_un_momento(monkeypatch):
    cfg = C.nueva()
    reales, fallos = os.replace, []

    def replace(a, b):
        if len(fallos) < 2:
            fallos.append(1)
            raise PermissionError(5, 'Acceso denegado')
        reales(a, b)
    monkeypatch.setattr(C.os, 'replace', replace)
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    cfg['grupo'] = 'Tras dos intentos'
    C.guardar(cfg)
    assert len(fallos) == 2 and C.cargar()['grupo'] == 'Tras dos intentos'


def test_guardar_acaba_avisando_si_sigue_bloqueado(monkeypatch):
    def replace(a, b):
        raise PermissionError(5, 'Acceso denegado')
    monkeypatch.setattr(C.os, 'replace', replace)
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    with pytest.raises(PermissionError):
        C.guardar(C.nueva())


def test_la_tarea_lleva_el_usuario_de_windows(monkeypatch):
    """En un ordenador con varios usuarios (o un servidor de escritorios remotos) cada uno tiene su tarea. La de antes de
    la 0.2.27, sin usuario en el nombre, se quita solo si es suya. Nunca se toca el Programador de tareas de verdad."""
    monkeypatch.setenv('USERNAME', 'ana.lópez')
    assert P.nombre_tarea() == 'Control SII (ana.lópez)'
    monkeypatch.setenv('USERNAME', 'raro\\nombre*')
    assert P.nombre_tarea() == 'Control SII (raro_nombre_)'  # lo que Windows no admite en el nombre de una tarea
    monkeypatch.setenv('USERNAME', 'ana')
    ordenes = []
    monkeypatch.setattr(P, '_ps', lambda s: ordenes.append(s) or (0, '20/12/2026 09:00|x|0', ''))
    assert P.crear({'frecuencia': 'diaria', 'hora': '09:00'}) == (True, '20/12/2026 09:00|x|0')
    for orden in ordenes[-1:] + [P.borrar() and ordenes[-1], P.estado() and ordenes[-1]]:
        assert "-TaskName 'Control SII (ana)'" in orden and "-TaskName 'Control SII' " in orden  # la suya y la antigua
        assert 'Principal.UserId -in' in orden  # la antigua, solo si es de este usuario


def test_las_acciones_de_la_ci_van_fijadas_por_commit():
    """Una etiqueta (v7) la puede mover su dueño; un commit, no: lo que se ejecuta en la CI no cambia sin cambiar aquí."""
    usos = []
    for f in glob.glob(os.path.join(RAIZ, '.github', 'workflows', '*.yml')):
        for linea in open(f, encoding='utf-8'):
            m = re.search(r'uses:\s*([^\s#]+)', linea)
            if m and not m.group(1).startswith('./'):
                usos.append(m.group(1))
                assert re.fullmatch(r'[\w.-]+/[\w.-]+(/[\w./-]+)?@[0-9a-f]{40}', m.group(1)), (f, linea)
    assert usos  # hay acciones, y todas fijadas


def test_quitar_una_tarea_que_no_existe_vale(monkeypatch):
    ordenes = []
    monkeypatch.setattr(P, '_ps', lambda s: ordenes.append(s) or (0, 'no había ninguna', ''))
    assert P.borrar() == (True, 'no había ninguna')
    assert 'exit 0' in ordenes[0] and "$ErrorActionPreference = 'Stop'" in ordenes[0]  # un fallo real sí da error
    monkeypatch.setattr(P, '_ps', lambda s: (1, '', 'Acceso denegado'))
    assert P.borrar() == (False, 'No he podido quitar la tarea: Acceso denegado')
