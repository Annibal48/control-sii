"""Aviso de Windows al terminar la descarga automática: resumen corto y botones para abrir el informe o la carpeta.

Se usa la notificación nativa de Windows 10/11 a través de PowerShell, sin instalar nada. Si no se puede
mostrar (Windows antiguo, notificaciones desactivadas), no pasa nada: el resultado sigue en el informe y en logs.
"""
import os
import pathlib
import subprocess
from xml.sax.saxutils import escape, quoteattr
from controlsii.sistema import POWERSHELL

MODOS = ('siempre', 'incidencias', 'nunca')
# Identificador de aplicación de Windows PowerShell: siempre está registrado, así que Windows no descarta el aviso.
_APP_ID = r'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'


def _n(x):
    return f'{int(x):,}'.replace(',', '.')


def _plural(n, uno, varios):
    return f'{_n(n)} {uno if n == 1 else varios}'


def resumen(res_descarga, cruce):
    """Devuelve (titulo, lineas, hay_incidencias) a partir del resultado de la descarga y del cruce (cualquiera puede ser None)."""
    malas, lineas = [], []
    if res_descarga is None:
        malas.append('La descarga no ha terminado bien: no hay resumen.')
    elif res_descarga.get('error_general'):
        malas.append('La descarga no se ha hecho: ' + str(res_descarga['error_general'])[:120])
    else:
        socs = res_descarga.get('sociedades') or []
        sin_cert = [s.get('sociedad') or s.get('nif') for s in socs if s.get('estado') == 'SIN CERTIFICADO']
        fuera = [s for s in socs if s.get('estado') == 'NO ESTA EN EL SII']
        otras = [s.get('sociedad') or s.get('nif') for s in socs
                 if s.get('estado') not in ('OK', 'SIN CERTIFICADO', 'NO ESTA EN EL SII')]
        if sin_cert:
            malas.append('Sin certificado: ' + ', '.join(sin_cert[:3]) + (' y %d más' % (len(sin_cert) - 3) if len(sin_cert) > 3 else ''))
        if otras:
            malas.append(_plural(len(otras), 'sociedad con errores en la descarga', 'sociedades con errores en la descarga'))
        nuevas = sum(int(p.get('registros') or 0) for s in socs for p in (s.get('periodos') or []))
        ok = len(socs) - len(sin_cert) - len(otras) - len(fuera)
        lineas.append('Descargadas %s de %s.' % (_plural(nuevas, 'factura', 'facturas'),
                                                  _plural(ok, 'sociedad', 'sociedades')))
    if cruce:
        t = cruce.get('totales') or {}
        if t.get('fuera_de_plazo'):
            malas.append(_plural(t['fuera_de_plazo'], 'factura sin enviar fuera de plazo', 'facturas sin enviar fuera de plazo'))
        if t.get('importe_distinto'):
            malas.append(_plural(t['importe_distinto'], 'factura con importe distinto', 'facturas con importe distinto'))
        if t.get('solo_en_sii'):
            malas.append(_plural(t['solo_en_sii'], 'factura en el SII que no está en contabilidad',
                                 'facturas en el SII que no están en contabilidad'))
        if t.get('proveedores_no_tenemos'):
            malas.append(_plural(t['proveedores_no_tenemos'], 'factura de proveedor que no tenemos',
                                 'facturas de proveedores que no tenemos'))
        if t.get('pendientes_en_plazo'):
            lineas.append(_plural(t['pendientes_en_plazo'], 'factura pendiente de enviar, aún en plazo',
                                  'facturas pendientes de enviar, aún en plazo'))
        if not malas:
            lineas.append('Contabilidad y SII cuadran: %s correctas.' % _n(t.get('ok') or 0))
    if malas:
        titulo = 'Control SII: %s' % _plural(len(malas), 'cosa que revisar', 'cosas que revisar')
    else:
        titulo = 'Control SII: todo correcto'
    return titulo, malas + lineas, bool(malas)


def xml_aviso(titulo, lineas, informe=None, carpeta=None):
    """XML del aviso. Al pulsarlo se abre el informe (o la carpeta)."""
    def uri(p):
        return quoteattr(pathlib.Path(p).resolve().as_uri())
    principal = informe or carpeta
    texto = lineas[:4]
    cuerpo = ''.join('<text>%s</text>' % escape(x) for x in [titulo, '\n'.join(texto)])
    botones = ''
    if informe:
        botones += '<action content="Abrir informe" activationType="protocol" arguments=%s/>' % uri(informe)
    if carpeta:
        botones += '<action content="Abrir carpeta" activationType="protocol" arguments=%s/>' % uri(carpeta)
    lanzar = ' activationType="protocol" launch=%s' % uri(principal) if principal else ''
    return ('<toast%s scenario="reminder"><visual><binding template="ToastGeneric">%s'
            '<text placement="attribution">Control SII</text></binding></visual>'
            '<actions>%s<action content="Cerrar" activationType="system" arguments="dismiss"/></actions></toast>'
            % (lanzar, cuerpo, botones))


_PS = r'''
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml($env:CONTROLSII_AVISO)
$t = New-Object Windows.UI.Notifications.ToastNotification $x
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:CONTROLSII_APPID).Show($t)
'''


def mostrar(titulo, lineas, informe=None, carpeta=None):
    """Muestra el aviso. Devuelve True si Windows lo ha aceptado."""
    if os.environ.get('CONTROLSII_SIN_AVISOS'):
        return False
    env = dict(os.environ, CONTROLSII_AVISO=xml_aviso(titulo, lineas, informe, carpeta), CONTROLSII_APPID=_APP_ID)
    try:
        r = subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', _PS],
                           env=env, capture_output=True, timeout=60,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def avisar(cfg, res_descarga, cruce):
    """Aviso al final de una ejecución programada, según la preferencia «aviso» de la configuración."""
    modo = cfg.get('aviso', 'siempre')
    titulo, lineas, incidencias = resumen(res_descarga, cruce)
    if modo == 'nunca' or (modo == 'incidencias' and not incidencias):
        return False
    informe = (cruce or {}).get('excel')
    if informe and not os.path.exists(informe):
        informe = None
    carpeta = (cfg.get('rutas') or {}).get('descargas_aeat') or cfg.get('carpeta_datos')
    if carpeta and not os.path.isdir(carpeta):
        carpeta = None
    return mostrar(titulo, lineas, informe, carpeta)
