"""Programas de Windows que lanza Control SII, por su ruta completa.

Al lanzar un programa por su nombre («powershell»), Windows lo busca antes en la carpeta actual que en System32:
un «powershell.exe» dejado en una carpeta compartida o en Descargas se ejecutaría en su lugar si control-sii se
abre desde ahí. Por eso se usa siempre la ruta completa.
"""
import os

_SISTEMA = os.environ.get('SystemRoot') or os.environ.get('windir') or r'C:\Windows'
POWERSHELL = os.path.join(_SISTEMA, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
if not os.path.isfile(POWERSHELL):  # fuera de Windows (pruebas): el nombre, como antes
    POWERSHELL = 'powershell'
TASKKILL = os.path.join(_SISTEMA, 'System32', 'taskkill.exe')
if not os.path.isfile(TASKKILL):
    TASKKILL = 'taskkill'
