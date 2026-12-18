"""Tarea programada de Windows que lanza la descarga. Se crea solo para el usuario actual (sin administrador), con su
nombre en el de la tarea, porque los certificados están en su almacén personal."""
import getpass
import os
import re
import subprocess
import sys
from controlsii.sistema import POWERSHELL

CARPETA_TAREA = '\\ControlSII\\'
TAREA_ANTIGUA = 'Control SII'  # hasta la 0.2.26, sin el usuario: en un ordenador con varios usuarios chocaban
_ES_MIA = '$a.Principal.UserId -in @([Security.Principal.WindowsIdentity]::GetCurrent().Name, $env:USERNAME)'
DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
_DIAS_EN = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']


def nombre_tarea():
    """Una tarea por usuario de Windows, «Control SII (ana)»: en un ordenador compartido o en un servidor de escritorios
    remotos cada persona tiene la suya, con sus certificados, y no pisa ni borra la de otra."""
    usuario = re.sub(r'[^\w.\- ]', '_', os.environ.get('USERNAME') or getpass.getuser() or '').strip()[:60]
    return 'Control SII (%s)' % (usuario or 'usuario')


def comando():
    """(ejecutable, argumentos) que debe lanzar la tarea."""
    exe = os.path.join(os.path.dirname(sys.executable), 'control-sii.exe')
    if os.path.isfile(exe):
        return exe, 'descargar --programada'
    return sys.executable, '-m controlsii descargar --programada'


def _ps(script):
    r = subprocess.run([POWERSHELL, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command',
                        '[Console]::OutputEncoding = [Text.Encoding]::UTF8; ' + script],
                       capture_output=True, timeout=120, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return r.returncode, r.stdout.decode('utf-8-sig', 'replace').strip(), r.stderr.decode('utf-8', 'replace').strip()


def _q(s):
    return "'" + str(s).replace("'", "''") + "'"


def _antigua(accion):
    """La tarea de antes de la 0.2.27 (sin usuario en el nombre), solo si es de este usuario: la de otro, Windows no la
    deja ver ni tocar. accion: lo que se hace con ella ($a)."""
    return (f'$a = Get-ScheduledTask -TaskName {_q(TAREA_ANTIGUA)} -TaskPath {_q(CARPETA_TAREA)} -ErrorAction SilentlyContinue; '
            f'if ($a -and ({_ES_MIA})) {{ {accion} }}; ')


def _xml(prog, exe, args):
    from xml.sax.saxutils import escape
    from datetime import date
    f, hora = prog['frecuencia'], str(prog['hora'])
    if not re.fullmatch(r'([01][0-9]|2[0-3]):[0-5][0-9]', hora):
        raise ValueError('Hora no válida: %s' % hora)
    if f == 'diaria':
        horario = '<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>'
    elif f == 'semanal':
        horario = ('<ScheduleByWeek><DaysOfWeek><%s /></DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek>'
                   % _DIAS_EN[int(prog['dia'])])
    else:
        meses = ''.join('<%s />' % m for m in ('January', 'February', 'March', 'April', 'May', 'June', 'July',
                                                 'August', 'September', 'October', 'November', 'December'))
        horario = ('<ScheduleByMonth><DaysOfMonth><Day>%d</Day></DaysOfMonth><Months>%s</Months></ScheduleByMonth>'
                   % (int(prog['dia']), meses))
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Descarga de los libros SII de la AEAT (Control SII)</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{date.today().isoformat()}T{hora}:00</StartBoundary>
      <Enabled>true</Enabled>
      {horario}
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author"><UserId>__USUARIO__</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <ExecutionTimeLimit>PT6H</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec><Command>{escape(exe)}</Command><Arguments>{escape(args)}</Arguments></Exec>
  </Actions>
</Task>
"""


def crear(prog):
    """prog: {'frecuencia': 'diaria'|'semanal'|'mensual', 'dia': 0-6 (semanal) o 1-28 (mensual), 'hora': 'HH:MM'}.
    Devuelve (ok, mensaje): el mensaje es la fecha de la próxima ejecución o el error."""
    import tempfile
    if prog.get('frecuencia') not in ('diaria', 'semanal', 'mensual'):
        return borrar()
    exe, args = comando()
    nombre = nombre_tarea()
    fd, ruta = tempfile.mkstemp(suffix='.xml')
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
        fh.write(_xml(prog, exe, args))
    try:  # la suya, y fuera la de antes si era de este usuario (si no, se dispararían las dos)
        cod, out, err = _ps(
            f"$x = [IO.File]::ReadAllText({_q(ruta)}, [Text.Encoding]::UTF8).Replace('__USUARIO__', "
            "[Security.SecurityElement]::Escape([Security.Principal.WindowsIdentity]::GetCurrent().Name)); "
            f'Register-ScheduledTask -Xml $x -TaskName {_q(nombre)} -TaskPath {_q(CARPETA_TAREA)} -Force | Out-Null; '
            + _antigua(f'Unregister-ScheduledTask -TaskName {_q(TAREA_ANTIGUA)} -TaskPath {_q(CARPETA_TAREA)} -Confirm:$false '
                       '-ErrorAction SilentlyContinue') +
            f'(Get-ScheduledTaskInfo -TaskName {_q(nombre)} -TaskPath {_q(CARPETA_TAREA)}).NextRunTime.ToString("dd/MM/yyyy HH:mm")')
    finally:
        os.remove(ruta)
    if cod != 0:
        return False, 'Windows no ha dejado crear la tarea: ' + (err.splitlines() or ['error desconocido'])[0]
    return True, out


def borrar():
    """Quita la tarea programada de este usuario (y la de antes de la 0.2.27, si era suya). Si no había ninguna, también
    vale (True): no queda nada programado."""
    nombre, ruta = nombre_tarea(), _q(CARPETA_TAREA)
    cod, out, err = _ps("$ErrorActionPreference = 'Stop'; $hecho = $false; "
                        f'$t = Get-ScheduledTask -TaskName {_q(nombre)} -TaskPath {ruta} -ErrorAction SilentlyContinue; '
                        f'if ($t) {{ Unregister-ScheduledTask -TaskName {_q(nombre)} -TaskPath {ruta} -Confirm:$false; $hecho = $true }}; '
                        + _antigua(f'Unregister-ScheduledTask -TaskName {_q(TAREA_ANTIGUA)} -TaskPath {ruta} -Confirm:$false; $hecho = $true') +
                        'if ($hecho) { "borrada" } else { "no había ninguna" }; exit 0')
    if cod != 0:
        return False, 'No he podido quitar la tarea: ' + (err.splitlines() or [''])[0]
    return True, out


def estado():
    """Devuelve None si no hay tarea, o {'proxima': 'dd/mm/aaaa hh:mm', 'ultima': ..., 'resultado': int}. Mira la de
    este usuario y, si no la hay, la de antes de la 0.2.27 si es suya (hasta que se vuelva a guardar la programación)."""
    cod, out, _ = _ps(f'$t = Get-ScheduledTask -TaskName {_q(nombre_tarea())} -TaskPath {_q(CARPETA_TAREA)} -ErrorAction SilentlyContinue; '
                      'if (-not $t) { ' + _antigua('$t = $a') + '}; '
                      'if ($t) { $i = $t | Get-ScheduledTaskInfo; "{0}|{1}|{2}" -f $i.NextRunTime, $i.LastRunTime, $i.LastTaskResult }')
    if cod != 0 or not out:
        return None
    p = out.split('|')
    return {'proxima': p[0], 'ultima': p[1], 'resultado': p[2]}


def describir(prog):
    f = (prog or {}).get('frecuencia', 'manual')
    if f == 'diaria':
        return f'cada día a las {prog["hora"]}'
    if f == 'semanal':
        return f'cada {DIAS[int(prog["dia"])].lower()} a las {prog["hora"]}'
    if f == 'mensual':
        return f'el día {prog["dia"]} de cada mes a las {prog["hora"]}'
    return 'solo cuando la lances tú'
