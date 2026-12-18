"""Ayuda dentro del programa: temas cortos, en lenguaje llano, con las rutas reales de este ordenador."""
import os
import re
import webbrowser

from rich.padding import Padding
from rich.table import Table
from rich.text import Text

from controlsii import __version__
from controlsii import config as C
from controlsii import ui

GUIA = 'https://github.com/alvarovillasclaras/control-sii#readme'


def _rutas(cfg):
    r = (cfg or {}).get('rutas') or {}
    return {
        'datos': (cfg or {}).get('carpeta_datos') or '(sin configurar)',
        'descargas': r.get('descargas_aeat') or '(sin configurar)',
        'libros': r.get('libros_contables') or '(sin configurar)',
        'informes': r.get('informes') or '(sin configurar)',
        'config': C.ruta_config(),
        'festivos': os.path.join(os.path.dirname(C.ruta_config()), 'festivos_adicionales.txt'),
    }


def temas(cfg):
    r = _rutas(cfg)
    return [
        ('Qué hace Control SII', f"""
Descarga de la sede de la AEAT lo que Hacienda tiene registrado en el SII de cada una de tus sociedades
(facturas emitidas, recibidas y las que tus proveedores han declarado a tu nombre) y lo deja en Excel.

Si además dejas el libro de IVA de tu contabilidad, lo compara con el SII y te dice qué facturas no se
han enviado, cuáles están fuera de plazo y cuáles tienen otro importe.

[bold]Solo consulta[/]: nunca envía, modifica ni presenta nada en la AEAT ni en tu contabilidad.

[grey62]Control SII {__version__} · hecho por Álvaro Villasclaras · licencia MIT[/]"""),

        ('El menú, opción por opción', """
[bold]Inicio[/]                         carpeta, sociedades y cómo fue la última descarga.
[bold]Descargar de Hacienda[/]          descarga los meses pendientes de todas las sociedades (en la ventana, también solo de las que elijas).
[bold]Comparar con mi contabilidad[/]   cruza el SII con los libros de IVA de la carpeta de libros.
[bold]Cruce intragrupo[/]               lo emitido entre sociedades del grupo frente a lo recibido.
[bold]Excel por periodos[/]             las facturas del SII de unas fechas, para una auditoría o una inspección.
[bold]Sociedades y certificados[/]      qué certificado tiene cada sociedad y hasta cuándo vale.
[bold]Abrir la carpeta[/]               abre la carpeta donde está todo.
[bold]Descarga automática[/]            cada cuánto se descarga sola y si te avisa al terminar.
[bold]Volver a configurar[/]            cambia carpetas o sociedades.
[bold]Ayuda[/]                          esta pantalla.
[bold]Enviar un problema[/]             si algo no funciona: un informe con los datos tapados, desde tu correo.

El menú está siempre a la izquierda. Muévete con ↑ ↓ (a la derecha ves qué hace cada opción) y pulsa Intro, o haz clic con el ratón. Esc vuelve al menú, F1 abre la ayuda y q cierra el programa.
Comparar, Cruce intragrupo, Excel por periodos, Descarga automática y Volver a configurar hacen preguntas, y se contestan aquí mismo:
  • un campo de texto: ya trae la respuesta propuesta; Intro la acepta o escribe otra.
  • Sí / No: Intro elige el botón marcado; también vale pulsar S o N.
  • una lista: ↑ ↓ e Intro.
  • una lista con casillas (sociedades): Espacio o clic marca y desmarca; luego «Aceptar».
Esc cancela en cualquier momento: lo que ya estuviera guardado se mantiene."""),

        ('La descarga, paso a paso', """
Para cada sociedad, por orden:
  1. Busca su certificado en Windows. Si no está: [red]✗ sin certificado[/].
  2. Hace una consulta para ver si está dada de alta en el SII. Si no: [grey50]–[/] fuera del SII, y pasa a la siguiente.
  3. Descarga las facturas que los proveedores han declarado a su nombre (últimos 12 meses).
  4. Descarga los libros mes a mes. La primera vez empieza en julio de 2017 y tarda unos minutos por sociedad; después solo pide los meses pendientes y el último mes cerrado.
  5. Guarda los CSV y el Excel de la sociedad.

Mientras descarga verás por qué sociedad y qué mes va, cuánto tiempo lleva y una barra que avanza con cada mes (en la consola, una por sociedad y otra con el total). En la ventana, el título también dice por cuál va: se ve en la barra de tareas aunque esté minimizada.
Al terminar, una tabla con lo descargado.
La primera descarga de cada mes repasa también los 12 últimos meses, por si hubo cambios tardíos."""),

        ('Comparar con tu contabilidad', f"""
Exporta de tu programa contable el libro de IVA (Excel o CSV) y déjalo en:
  [bold]{r['libros']}[/]
dentro de la carpeta de cada sociedad, o en la raíz si el fichero trae todas las sociedades.

La primera vez que ve un formato te enseña qué columna ha encontrado para cada dato y te deja corregirla.
Lo recuerda: la próxima vez no pregunta.

Resultados: [green]correcta[/] · [yellow]pendiente en plazo[/] (menos de 4 días hábiles) · [red]fuera de plazo[/]
· importe distinto · solo en el SII. El informe Excel queda en:
  [bold]{r['informes']}[/]"""),

        ('Dónde está cada cosa', f"""
Descargas del SII      [bold]{r['descargas']}[/]
Libros contables       [bold]{r['libros']}[/]
Informes               [bold]{r['informes']}[/]
Configuración          [dim]{r['config']}[/]
Festivos adicionales   [dim]{r['festivos']}[/]

En las descargas, cada sociedad tiene su carpeta con dos CSV (emitidas y recibidas) y un Excel con el
análisis. En «00. CONSOLIDADO» están todas juntas.
Los festivos nacionales se cuentan solos; en el fichero de festivos adicionales puedes poner los de tu
comunidad o municipio (una fecha por línea, 2027-02-28)."""),

        ('Descarga automática y avisos', """
Se programa en Windows (Programador de tareas) a la hora que elijas. El ordenador tiene que estar encendido
y con tu sesión iniciada; si estaba apagado, se hace al encenderlo.

Al terminar, Windows te muestra un aviso con el resumen. Pulsándolo se abre el informe.
Puedes elegir que avise siempre, solo si hay algo que revisar, o nunca, en «Descarga automática»."""),

        ('Problemas frecuentes', """
[bold]Sin certificado[/]: el certificado de esa sociedad no está en Windows o ha caducado. Si usas un gestor
de certificados que los publica solo mientras está abierto, ábrelo antes de descargar.

[bold]No está en el SII[/]: la AEAT dice que la sociedad no está dada de alta en el SII. No es un error; si
no va a estarlo, quítala en «Volver a configurar».

[bold]No se ha podido copiar (¿abierto?)[/]: tenías el Excel abierto. Ciérralo y vuelve a descargar.

[bold]Una factura sale fuera de plazo y sí se envió[/]: revisa el nº de factura: se compara sin espacios ni
signos, pero tiene que ser el mismo número.

[bold]Actualizar[/]: al abrir el programa te avisa si hay versión nueva. También: control-sii actualizar.

[bold]Si nada de esto lo resuelve[/]: elige «Enviar un problema» en el menú. Prepara un informe con los datos de las
sociedades tapados, te lo enseña y lo abre en tu correo para que lo envíes tú."""),

        ('Estadísticas', """
En la ventana, «Estadísticas» enseña lo que dice el SII descargado (no la contabilidad), por periodo de liquidación
y sin las anuladas:

[bold]IVA según el SII[/]: por mes y sociedad, el repercutido, el recargo, el IVA autoliquidado (inversión del sujeto
pasivo e intracomunitarias), el deducible y el resultado. Sirve para cuadrar con el 303 o el 322.

[bold]Plazos de envío[/]: emitidas, 4 días hábiles desde la expedición; recibidas, 4 desde el registro contable y antes
del día 16 del mes siguiente (en 2017 eran 8). La posible sanción es orientativa: un 0,5 % del importe de cada factura
llevada tarde, con un mínimo de 300 € y un máximo de 6.000 € por trimestre y sociedad (art. 200.3 de la LGT).

[bold]Clientes y proveedores[/] principales, y el [bold]estado en la AEAT y el cuadre[/]: qué parte de las facturas
han contrastado ya tus clientes y proveedores."""),

        ('Trabajar en equipo', """
Varias personas del departamento pueden ver lo mismo: un ordenador descarga y los demás consultan.

[bold]El ordenador que descarga[/] es el que tiene los certificados de las sociedades. Su carpeta de datos tiene
que estar en una carpeta compartida: una biblioteca de SharePoint o los Archivos de un canal de Teams, sincronizada
con OneDrive, o una unidad de red. Al terminar cada descarga y cada comparación deja en esa carpeta lo que los demás
necesitan (en la subcarpeta .control-sii, que no hay que tocar).

[bold]Los demás[/] instalan Control SII y, en «Volver a configurar», eligen «Consulta lo que descarga mi equipo» y la
carpeta compartida (la que tiene dentro «1. Descargas AEAT»). Ven el inicio, los datos descargados, la última
comparación, el cruce intragrupo y los certificados del ordenador que descarga, y sacan sus Excel, que se guardan en
su carpeta Documentos\\Control SII. No descargan, no programan nada ni comparan: así nadie pisa los ficheros de otro.

Para que otro ordenador pase a descargar, configúralo como «Descarga de Hacienda» con la misma carpeta y el anterior
como «Consulta lo que descarga mi equipo»: si los dos descargan, se pisarán los ficheros."""),

        ('Ver la guía completa en internet', None),
    ]


def mostrar(cfg=None):
    cfg = cfg if cfg is not None else C.cargar()
    lista = temas(cfg)
    while True:
        ui.titulo('Ayuda', 'Elige un tema, o 0 para volver')
        ui.texto()
        for i, (t, _) in enumerate(lista, 1):
            ui.texto(f'  [bold]{i}[/]  {t}')
        ui.texto()
        r = ui.preguntar('Tema (0 para volver)', '0')
        if not r.isdigit() or not 0 <= int(r) <= len(lista):
            ui.error(f'Escribe un número del 0 al {len(lista)}.')
            continue
        if int(r) == 0:
            return 0
        titulo, cuerpo = lista[int(r) - 1]
        if cuerpo is None:
            webbrowser.open(GUIA)
            ui.ok(f'Abierta en el navegador: {GUIA}')
        else:
            ui.titulo(titulo)
            ui.consola.print()
            _cuerpo(cuerpo)
        ui.pausa()


def _cuerpo(cuerpo):
    """Pinta un tema: párrafos con margen y listas («1. …», «- …») con sangría francesa, para que al partir
    una línea larga el texto siga alineado y no vuelva a la columna 0."""
    for linea in cuerpo.strip('\n').split('\n'):
        m = re.match(r'^(\s*)(\d+\.|[-•])\s+(.*)$', linea)
        if m:
            g = Table.grid(padding=(0, 1))
            g.add_column(width=len(m.group(2)), justify='right', no_wrap=True)
            g.add_column(ratio=1)
            g.add_row(m.group(2), Text.from_markup(m.group(3)))
            ui.consola.print(Padding(g, (0, 2, 0, 2 + len(m.group(1)))))
        else:
            sang = len(linea) - len(linea.lstrip(' '))
            ui.consola.print(Padding(Text.from_markup(linea.strip()), (0, 2, 0, 2 + sang)) if linea.strip() else '')
