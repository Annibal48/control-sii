<div align="center">

<img src="docs/icono.png" alt="" width="96">

# Control SII

**Descarga de Hacienda los libros del SII de tus sociedades y los cuadra con tu contabilidad.**

Todo se trabaja en tu ordenador: **ni tus facturas ni tus certificados salen de él**.

[![Tests](https://github.com/alvarovillasclaras/control-sii/actions/workflows/tests.yml/badge.svg)](https://github.com/alvarovillasclaras/control-sii/actions/workflows/tests.yml)
[![Versión](https://img.shields.io/github/v/release/alvarovillasclaras/control-sii?label=versi%C3%B3n&color=1f4e79)](https://github.com/alvarovillasclaras/control-sii/releases/latest)
[![Windows 10 y 11](https://img.shields.io/badge/Windows-10%20%C2%B7%2011-1f4e79)](#qué-necesitas)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-1f4e79)](LICENSE)

[Instalación](#instalación-2-minutos) · [Uso](#uso) · [Tus datos](#tus-datos-no-salen-de-tu-ordenador) · [Preguntas frecuentes](#preguntas-frecuentes) · [Para técnicos](#para-técnicos)

<img src="docs/capturas/inicio.png" alt="Inicio de Control SII: una tira de doce meses por sociedad con lo que ya está descargado, la última descarga y la descarga automática" width="100%">

<sub>Las capturas son de la aplicación real con un grupo de sociedades inventado.</sub>

</div>

<div align="justify">

## Qué hace

Control SII **descarga automáticamente de Hacienda los libros del SII de tus sociedades**, para que tengas siempre a mano lo que la AEAT tiene registrado de cada una:

- las facturas **emitidas** y **recibidas** que habéis enviado al SII;
- las facturas que **tus proveedores han declarado** a nombre de tus sociedades.

Lo deja todo en Excel, por sociedad y consolidado, y lo actualiza solo, cada semana, cada día o cada mes.

Y si le das **el libro de IVA de tu programa contable** (cualquiera: basta un Excel o CSV exportado), lo compara con el SII y te dice qué facturas **no se han enviado**, cuáles se enviaron **con otro importe** y qué facturas de proveedores **no tienes contabilizadas**.

En la ventana tienes además **estadísticas según el SII**: el IVA de cada mes y sociedad para cuadrar el 303 o el 322, los plazos de envío con la posible sanción, tus principales clientes y proveedores, y qué parte de las facturas ha contrastado ya la otra parte.

> Solo consulta: no presenta, no envía y no modifica nada en Hacienda.

Todo esto es posible gracias a los servicios que la **Agencia Tributaria (AEAT)** pone a disposición de los contribuyentes en su sede electrónica para el [Suministro Inmediato de Información (SII)](https://sede.agenciatributaria.gob.es/Sede/iva/suministro-inmediato-informacion.html): la exportación de los libros registro y el servicio web de consulta de las facturas que los proveedores han declarado. Control SII solo los usa para consultar, con el certificado de cada sociedad. No es una herramienta oficial de la AEAT ni está respaldada por ella.

## Tus datos no salen de tu ordenador

> **Todo se trabaja en local.** Tus facturas, tus libros de IVA, los Excel y tus certificados se quedan en tu ordenador. Control SII no tiene servidor, ni cuentas, ni nube: no envía tus datos a nadie, tampoco a quien lo ha hecho.

- **Facturas y libros de IVA**: las facturas bajan de Hacienda directamente a tu carpeta, y ahí mismo se comparan con tu libro de IVA. No se suben a ningún sitio.
- **Certificados**: Windows los usa para identificarte ante la AEAT, igual que cuando entras en su sede electrónica con el navegador. Control SII nunca lee, copia ni guarda la clave privada.
- **Con quién se conecta**: con la AEAT, para pedir tus propios libros, y con GitHub, para ver si hay una versión nueva. Al instalar o actualizar baja también el propio programa y lo que necesita para funcionar (Python y sus librerías). Nunca manda tus facturas ni tus certificados.
- **Si trabajas en equipo**: los datos van a la carpeta compartida que elijas (por ejemplo, la de SharePoint o Teams de tu empresa), y a ningún otro sitio.
- **El índice de las facturas**: para que las pantallas respondan al momento aunque tengas cientos de miles de facturas, Control SII guarda una copia para consultar (un índice SQLite) en la carpeta local de tu usuario, nunca en OneDrive ni en la carpeta compartida. Tampoco sale del ordenador, y se puede borrar sin perder nada: se rehace solo.
- **Si algo falla**: «Enviar un problema» prepara un informe con los datos tapados y lo abre en tu correo. Solo sale si tú lo envías.

## En qué se diferencia

Casi todo el software libre sobre el SII sirve para **enviar** facturas a la AEAT: son módulos de un ERP concreto (como los de [Odoo](https://github.com/OCA/l10n-spain) o Tryton) o librerías para programadores en Python, PHP, .NET o Node. Control SII hace el camino contrario: **consulta lo que Hacienda tiene registrado y lo compara con tu contabilidad**.

| | Módulos de ERP y librerías SII | Control SII |
|:---|:---|:---|
| **Para qué** | Enviar facturas al SII | Consultar el SII y cuadrarlo con la contabilidad |
| **Programa contable** | Solo el ERP del módulo | Cualquiera: basta un Excel o CSV del libro de IVA |
| **Quién lo usa** | Un programador lo integra | El departamento fiscal lo instala con una línea, sin permisos de administrador |
| **Facturas que tus proveedores han declarado** | Rara vez | Las descarga y avisa de las que no tienes contabilizadas |
| **Varias sociedades** | Las del ERP, cada una con su configuración | Todas a la vez, con consolidado y cruce intragrupo |
| **Riesgo al probarlo** | Puede presentar o modificar registros | Ninguno: solo consulta |

Hay también servicios de pago que cotejan con la AEAT, normalmente como parte de una plataforma de envío al SII en la nube. Control SII es gratuito, se ejecuta en tu ordenador ([los datos y los certificados no salen de él](#tus-datos-no-salen-de-tu-ordenador)) y no envía nada, así que complementa al programa con el que ya presentas.

## Instalación (2 minutos)

1. Abre **PowerShell**: pulsa la tecla Windows, escribe `PowerShell` y pulsa Intro.
2. Copia esta línea, pégala en la ventana azul (clic derecho) y pulsa Intro:

```powershell
irm https://github.com/alvarovillasclaras/control-sii/releases/latest/download/instalar.ps1 | iex
```

3. Responde a las preguntas. El instalador:
   - instala lo que haga falta (te pregunta antes de instalar nada y **no necesita permisos de administrador**);
   - te deja un acceso directo **Control SII** en el escritorio;
   - te pregunta en qué **carpeta** guardar las descargas;
   - busca los **certificados** de tus sociedades instalados en el ordenador y te deja elegir cuáles descargar;
   - te pregunta **cada cuánto** quieres que se descargue solo.

> ¿Prefieres no pegar comandos? Descarga el ZIP de la [última versión](https://github.com/alvarovillasclaras/control-sii/releases/latest), descomprímelo y haz doble clic en `instalar.bat`.

## Qué necesitas

- Un ordenador con **Windows 10 u 11**.
- El **certificado electrónico de representante** de cada sociedad, instalado en ese ordenador. Para instalarlo, haz doble clic en el fichero `.pfx` o `.p12` y sigue el asistente de Windows.

## Uso

Haz doble clic en **Control SII**, en el escritorio. Se abre una ventana normal de Windows, con el menú a la izquierda:

| Pantalla | Qué hace |
|:---|:---|
| **Inicio** | una tira de 12 meses por sociedad con lo que ya tienes descargado, la última descarga y la descarga automática |
| **Descargar de Hacienda** | descarga lo pendiente de todas las sociedades o solo de las que elijas, con una barra que avanza mes a mes y el tiempo que lleva; ves cada sociedad pasar de «Descargando» a «Correcta», «Con avisos» o «Fuera del SII», con sus facturas |
| **Comparar con mi contabilidad** | el resultado de la última comparación (barra por tipo, filtros y lista de facturas para revisar); desde ahí se vuelve a comparar |
| **Cruce intragrupo** | lo que cada sociedad emitió a otra del grupo frente a lo que la otra tiene recibido |
| **Datos descargados** | las facturas del SII con filtros y buscador; «Exportar a Excel» saca lo filtrado con su hoja de procedencia (auditorías, inspecciones) |
| **Sociedades y certificados** | el certificado de cada sociedad, cómo fue su última descarga y hasta qué mes está cerrada |
| **Volver a configurar** | el asistente por pasos: carpeta, desde cuándo, sociedades, descarga automática; nada se guarda hasta el último paso. También sirve para unirse a la carpeta de tu equipo |

Las opciones que hacen preguntas (por ejemplo, qué columna del libro de IVA es cada dato) las hacen dentro de la ventana, con su respuesta propuesta ya puesta. Esc cancela. En **Ayuda** tienes explicado cada paso con las carpetas de tu ordenador.

Al abrirse, mira si hay una versión nueva. Si la hay, la ofrece arriba y, al actualizar, una ventanita enseña el progreso y Control SII se vuelve a abrir solo con la versión nueva.

¿Prefieres el teclado? `control-sii` en PowerShell abre la pantalla de consola de siempre (también en el menú Inicio, «Control SII (consola)»), y `control-sii --clasico` el menú de texto.

### Descargar de Hacienda

<p align="center"><img src="docs/capturas/descargar.png" alt="Descarga en marcha: cuatro sociedades terminadas y la quinta bajando las recibidas del último mes cerrado; la barra va por la mitad, el reloj dice cuánto lleva y el título de la ventana, «Descargando 5 de 8»" width="100%"></p>

- **La primera vez**, todos los meses desde la fecha que elijas (por defecto, julio de 2017, cuando empezó el SII). Puede tardar un rato.
- **Después, solo lo que falta**: el mes en curso, los meses que aún no estaban cerrados y el último mes cerrado, por si hubo cambios. Un mes se da por cerrado a partir del día 16 del mes siguiente.
- **Una vez al mes, una revisión más profunda**: se vuelven a bajar los últimos 12 meses cerrados, para detectar correcciones tardías.
- **Facturas de proveedores**: siempre los últimos 12 meses.
- **Todas o solo algunas**: por defecto, todas las sociedades; con «Elegir» marcas las que quieras (por ejemplo, la que va atrasada). Descargar solo algunas no cuenta como la revisión profunda del mes: esa se hace en la siguiente descarga de todas.

Mientras descarga ves por qué sociedad, qué libro y qué mes va, una barra que avanza con cada mes que llega de Hacienda y cuánto tiempo lleva. Puedes moverte por el programa: en el menú, «Descargar de Hacienda» lleva un punto y por qué sociedad va, y el título de la ventana también lo dice, así que se ve en la barra de tareas aunque la tengas minimizada. Al final, mientras junta todas las sociedades en el consolidado (sus CSV y el Excel), la barra va y viene: está trabajando aunque no pueda medir cuánto le falta.

Si programaste la descarga automática, no tienes que hacer nada: el ordenador tiene que estar encendido y con tu sesión iniciada. Si estaba apagado a esa hora, la descarga se hace al encenderlo.

Al terminar, Windows te muestra un aviso con el resumen: cuántas facturas se han descargado, si alguna sociedad se ha quedado sin certificado y, si comparas con tu contabilidad, las facturas fuera de plazo o con importe distinto. Pulsándolo se abre el informe. En «Descarga automática» puedes elegir que avise siempre, solo si hay algo que revisar, o nunca.

### Comparar con tu contabilidad

<p align="center"><img src="docs/capturas/comparar.png" alt="Resultado de una comparación: 27 facturas para revisar de 3202 comparadas, con una barra por tipo y la lista con el detalle de cada una" width="100%"></p>

1. Exporta de tu programa contable el **libro registro de facturas emitidas** y el de **recibidas**, en Excel (`.xlsx` o `.xls`) o CSV, tal cual salen: da igual que haya títulos encima, que los importes lleven `€` o que vaya un fichero por mes. Puede ser un fichero para cada libro o uno con los dos, siempre que tenga una columna que diga si cada factura es venta o compra (si usa sus propios nombres, como «Nota de crédito», te pregunta una vez qué es cada uno).
2. Déjalos en `2. Libros contables`, dentro de la carpeta de la sociedad. Si el fichero es de todo el grupo y tiene una columna con la sociedad (NIF o nombre), déjalo directamente en `2. Libros contables`: cada sociedad se queda con sus filas. Reconoce la sociedad aunque el nombre no sea idéntico («C.E. del Norte, S.L.U.» = «Compañía Energética del Norte, S.L.») y la primera vez te enseña la relación para que la confirmes.
3. En el menú, elige **Comparar con mi contabilidad**.

La primera vez que ve un formato, te enseña qué columna ha encontrado para cada dato (nº de factura, fecha, NIF, base, cuota…) y te deja corregirla. Lo recuerda: la próxima vez ya no pregunta, y la descarga automática hace también la comparación.

El informe (`3. Informes\Cruce SII-contabilidad <fecha>.xlsx`) separa:

| Resultado | Qué significa |
|:---|:---|
| **Correctas** | está en el SII con los mismos importes (0,02 € de margen) |
| **Importe distinto** | está en el SII, pero no coincide la cuota o el total |
| **Pendientes (en plazo)** | no está en el SII, pero aún no han pasado 4 días hábiles |
| **Fuera de plazo** | no está en el SII y ya han pasado más de 4 días hábiles |
| **Solo en el SII** | está en el SII, pero no en el libro contable de esos meses |
| **Proveedores que no tenemos** | un proveedor la ha declarado a tu nombre y no está ni en el SII ni en tu libro |

Si tu programa da las compras en negativo, lo detecta y les cambia el signo. Si el libro no trae fecha de expedición, usa la fecha contable. Para no dar falsas diferencias, detecta las retenciones de IRPF (el total del libro sin la retención), el IVA autoliquidado (compras intracomunitarias o con inversión del sujeto pasivo, aunque el programa lo repita en emitidas o como autofactura) y el recargo de equivalencia, aunque vaya sumado a la cuota. Entiende títulos en inglés, cabeceras de dos filas, fechas sin año o en formato mes/día/año y facturas cuya segunda línea deja en blanco el número.

Está probado con libros inventados que copian la exportación de los programas más usados: el formato oficial de la AEAT (el que sacan también A3ERP y a3ASESOR), a3ASESOR, Sage 50, Sage 200, ContaSol, Holded, Odoo, Business Central, NetSuite y SAP. Cuando el fabricante no publica sus columnas, se han deducido de sus manuales.

### Cruce intragrupo

<p align="center"><img src="docs/capturas/intragrupo.png" alt="Cruce intragrupo: 5 facturas para revisar entre sociedades del grupo y las parejas de sociedades con diferencias" width="100%"></p>

Si tienes varias sociedades de un mismo grupo, **Cruce intragrupo** comprueba que lo que cada una ha emitido a otra está igual en las recibidas de la otra, según el SII. Empareja por número de factura (sin espacios, signos ni ceros a la izquierda) y, si no casa, por fecha e importe. Solo preguntas desde y hasta (fecha de expedición).

| Resultado | Qué significa |
|:---|:---|
| **Cuadra** | mismo número, fecha e importes (0,02 € de margen) |
| **Importe distinto** | la base o la cuota no coinciden |
| **Fecha distinta** | mismos importes, otra fecha de expedición |
| **Número distinto** | misma fecha e importe con otro número: probablemente la misma factura escrita de otra forma |
| **Solo emitida** | la emisora la tiene y la receptora no (avisa si las recibidas de la receptora aún no están cerradas) |
| **Solo recibida** | la receptora la tiene y la emisora no |

El Excel (`3. Informes\Cruce intragrupo <desde> a <hasta>.xlsx`) trae la diferencia por pareja de sociedades, útil para las eliminaciones de la consolidación, la lista de facturas para revisar y las que cuadran. Con inversión del sujeto pasivo solo compara la base. Las anuladas no se cruzan. También sin preguntas: `control-sii intragrupo --desde 2026/01 --hasta 2026/06`.

### Datos descargados y Excel por periodos

<p align="center"><img src="docs/capturas/datos.png" alt="Datos descargados: las facturas emitidas del año con sus filtros, el total y el estado de cada una en el SII" width="100%"></p>

Cuando te piden las facturas de unas fechas concretas (una auditoría, una inspección), entra en **Datos descargados**:

1. Elige el libro (emitidas, recibidas o los dos) y la sociedad, o todas.
2. La fecha por la que filtrar: el **periodo de liquidación** (el ejercicio y mes con que se declaró en el SII; es la opción por defecto), la **fecha de expedición** o la **fecha de registro en el SII** (para revisar plazos).
3. Desde y hasta: un mes (`2026/03`), un día (`15/03/2026`) o un año (`2026`). El buscador encuentra un número de factura, un NIF o parte de un nombre.
4. Pulsa **Exportar a Excel**, si quieres con el desglose por tipo de IVA.

El Excel queda en `3. Informes` con una hoja **Procedencia** (qué se pidió, de qué descarga salen los datos y qué puede faltar, por ejemplo meses aún sin cerrar), un **resumen** por sociedad y una hoja por libro con una fila por factura, filtros y totales. Usa lo ya descargado: no consulta a Hacienda.

En la consola es **Excel por periodos**. También sin preguntas: `control-sii extraer --desde 2026/01 --hasta 2026/06 [--por periodo|expedicion|presentacion] [--libros ambos|emitidas|recibidas] [--nif ...] [--contraparte ...] [--desglose]`.

### Estadísticas

<p align="center"><img src="docs/capturas/estadisticas.png" alt="Estadísticas: el resultado del IVA, el porcentaje de facturas enviadas en plazo, la posible sanción y el gráfico del IVA devengado y deducible de cada mes" width="100%"></p>

Todo según lo registrado en el SII, no según la contabilidad: cada factura cuenta en su periodo de liquidación y las anuladas no suman. Elige la sociedad (o todas) y desde y hasta.

| Bloque | Qué enseña |
|:---|:---|
| **IVA según el SII** | por mes y por sociedad: el repercutido, el recargo de equivalencia, el IVA autoliquidado (inversión del sujeto pasivo e intracomunitarias), el deducible y el resultado, para cuadrar con el 303 o el 322 |
| **Plazos de envío** | qué parte de las facturas llegó al SII en plazo (4 días hábiles; 8 en 2017) por libro, sociedad y mes, las que más tarde llegaron y la posible sanción por retraso |
| **Clientes y proveedores** | los diez que más te facturan y a los que más facturas, con su peso, marcando los del grupo |
| **Estado en la AEAT y cuadre** | correctas, aceptadas con errores y anuladas, y qué parte han contrastado ya tus clientes y proveedores |

La posible sanción es orientativa: un 0,5 % del importe de cada factura llevada tarde al SII, con un mínimo de 300 € y un máximo de 6.000 € por trimestre y sociedad (art. 200.3 de la Ley General Tributaria), sin reducciones.

### Sociedades y certificados

<p align="center"><img src="docs/capturas/sociedades.png" alt="Sociedades y certificados: el certificado de cada sociedad, uno que caduca en 24 días y otro que falta" width="100%"></p>

Para cada sociedad, el certificado que usa y hasta cuándo vale (avisa cuando le quedan 30 días o menos), cómo fue su última descarga y hasta qué mes tiene cerradas las emitidas y las recibidas.

### Trabajar en equipo

<p align="center"><img src="docs/capturas/equipo.png" alt="Inicio de un ordenador en modo consulta: ve lo mismo que el que descarga y quién lo hace" width="100%"></p>

Varias personas del departamento pueden ver lo mismo. Un ordenador, el que tiene los certificados, descarga en una carpeta compartida: una biblioteca de SharePoint o los Archivos de un canal de Teams, sincronizada con OneDrive, o una unidad de red. Los demás instalan Control SII y, en **Volver a configurar**, eligen **Consulta lo que descarga mi equipo** y esa carpeta.

Los ordenadores que consultan ven el inicio, los datos descargados, la última comparación, el cruce intragrupo y los certificados del ordenador que descarga, y sacan sus propios Excel, que se guardan en su carpeta Documentos. No descargan, no programan nada ni comparan: solo escribe en la carpeta compartida el ordenador que descarga, y así nadie pisa los ficheros de otro. Mientras descarga, los demás lo ven («Descargando ahora…»), y lo que escribe llega entero: nunca un fichero a medias.

Si cambias el ordenador que descarga, configura el nuevo como «Descarga de Hacienda» con la misma carpeta. Desde ese momento el anterior deja de descargar (si tenía la descarga automática, Windows avisa de que no se ha hecho) y ofrece pasar a solo consultar con un clic.

### Dónde queda todo

```
Control SII\
├── 1. Descargas AEAT\
│   ├── 00. CONSOLIDADO\    todas las sociedades juntas (SII_Consolidado.xlsx)
│   └── 01. EMPRESA A\      libros de cada sociedad (CSV + Excel)
├── 2. Libros contables\
│   └── 01. EMPRESA A\      aquí dejas el libro de IVA de tu programa contable
└── 3. Informes\            el resultado de cada comparación y cada Excel
```

Cada ordenador guarda además su **índice de facturas** en `%LOCALAPPDATA%\ControlSII\indice`: una copia de lo descargado para que las pantallas vayan rápidas. Se puede borrar cuando quieras; se rehace solo.

## Preguntas frecuentes

<details>
<summary><b>¿Mis facturas o mis certificados salen del ordenador?</b></summary>

No. Todo se trabaja en local: las facturas bajan de Hacienda a tu carpeta y ahí se quedan, y los certificados los usa Windows sin que el programa lea, copie ni guarde su clave privada. Control SII no tiene servidor ni nube, y solo se conecta con la AEAT y con GitHub (para las versiones nuevas). Lo tienes explicado en [Tus datos no salen de tu ordenador](#tus-datos-no-salen-de-tu-ordenador).

</details>

<details>
<summary><b>¿Aguanta muchas facturas?</b></summary>

Sí. Se ha probado con un millón de facturas inventadas (15 sociedades, de 2017 a 2026):

- **Datos descargados** se abre en medio segundo y el buscador responde en menos de uno. Las **estadísticas** de un año salen en 1,4 s y las de todo el histórico, en unos 5 s; el **cruce intragrupo**, en 1,4 s. La ventana no pasa de 150 MB de memoria.
- Al final de cada descarga, el consolidado de las 15 sociedades se reescribe en unos 14 s.
- `SII_Consolidado.xlsx`, el libro Excel de cada sociedad y «Exportar a Excel» se escriben fila a fila, con la memoria fija (unos 40 MB). Con un millón de facturas, el Excel consolidado es un libro de más de 200 MB y tarda unos siete minutos. Si unas facturas no caben en una hoja de Excel (más de 1.048.576 filas), el Excel lo dice y remite a los CSV, que las tienen completas.

Con unas decenas de miles de facturas, todo va al momento.

</details>

<details>
<summary><b>Algo no funciona y no sé por qué</b></summary>

Elige **Enviar un problema** en el menú. Te pide que cuentes qué ha pasado y prepara un informe con la versión, el Windows, el último error y el registro de la última descarga, con los NIF, los nombres de las sociedades, los correos y tu usuario de Windows tapados. Te lo enseña entero y lo abre en tu correo (en Outlook, con el informe adjunto) para que lo envíes tú: nada se manda solo. La dirección se puede cambiar al enviarlo y se recuerda.

</details>

<details>
<summary><b>Dice «no está en el SII»</b></summary>

La AEAT contesta que esa sociedad no está dada de alta en el SII, así que no se descarga (solo cuesta una consulta). Si no va a estarlo, quítala en «Volver a configurar».

</details>

<details>
<summary><b>Dice «sin certificado»</b></summary>

El certificado de esa sociedad no está en este ordenador o ha caducado. Si usas un gestor de certificados, ábrelo antes de la hora de la descarga.

</details>

<details>
<summary><b>Una sociedad cambió de NIF (por ejemplo, de S.L. a S.A.)</b></summary>

La AEAT da los libros antiguos al NIF de hoy, pero cada factura conserva el NIF de entonces. Hasta que Control SII sabe cuál era, rechaza esos meses: el registro dice «registros de otro titular». Añade el NIF anterior en `%APPDATA%\ControlSII\config.json`, con el de hoy delante:

```json
"nif_anteriores": {"A00000001": ["B00000001"]}
```

En la siguiente descarga entran esos meses, guardados con el NIF de hoy, y el cruce intragrupo cuenta como de esa sociedad lo que las demás registraron con el NIF anterior. Basta con el certificado de hoy.

</details>

<details>
<summary><b>Un Excel no se ha actualizado</b></summary>

Estaba abierto durante la descarga. Ciérralo; se actualizará en la siguiente.

</details>

<details>
<summary><b>La actualización se queda en «Cerrar la versión abierta»</b></summary>

Espera a que Control SII se cierre, y a veces queda uno abierto sin ventana: por ejemplo, si el navegador de Windows (WebView2) se quedó colgado al abrirlo mientras Windows instalaba otra cosa. Desde la versión 0.2.32, a los pocos segundos sale el botón **Cerrar Control SII**, y la ventana que no llega a abrirse se cierra sola a los dos minutos. Con una versión anterior, cierra `pythonw.exe` en el Administrador de tareas: la actualización sigue sola.

</details>

<details>
<summary><b>No reconoce mi libro de IVA</b></summary>

Tiene que tener una fila de títulos con, al menos, nº de factura, fecha, NIF, base y cuota. Vale también el `.xls` antiguo (ContaSol lo saca así) y el `.xlsx` con un libro en cada hoja. Si las columnas se detectaron mal, al comparar desde el menú te deja corregirlas.

</details>

<details>
<summary><b>Me salen muchas «fuera de plazo»</b></summary>

Mira si el libro está en la carpeta de la sociedad correcta, o si incluye meses que aún no se han descargado del SII (el aviso te lo indica).

</details>

<details>
<summary><b>¿Qué festivos cuenta para el plazo de 4 días hábiles?</b></summary>

Los nacionales, calculados para cualquier año (incluido el Viernes Santo). Si quieres descontar también los de tu comunidad o tu municipio, crea `%APPDATA%\ControlSII\festivos_adicionales.txt` con una fecha por línea (`2027-02-28`). Ese fichero no se toca al actualizar.

</details>

<details>
<summary><b>¿Cómo lo quito?</b></summary>

En PowerShell: `control-sii desinstalar` y después `uv tool uninstall control-sii`. Tus descargas no se borran.

</details>

---

## Para técnicos

### Cómo está hecho

- Python (gestionado con [uv](https://docs.astral.sh/uv/)), instalado en el perfil del usuario con `uv tool install`.
- Configuración en `%APPDATA%\ControlSII\config.json`. Se puede usar otra con la variable `SII_CONFIG`.
- **Ventana**: `src/controlsii/ventana/` ([pywebview](https://pywebview.flowrl.com/) con el motor de Edge que trae Windows; HTML, CSS y JavaScript sin dependencias en `web/`). Es la misma lógica que la consola: la pantalla llama a Python directamente (`api.py`, sin abrir puertos) y las opciones con preguntas reutilizan los mismos flujos con un puente que convierte cada pregunta en un formulario. El acceso directo usa el lanzador `control-sii-ventana` (sin consola); los errores quedan en `%APPDATA%\ControlSII\logs\ventana.log`. La primera vez se abre a la medida de la pantalla (1440 × 900 como mucho, sin pasar del 90 % del espacio que deja la barra de tareas, y maximizada en pantallas pequeñas); después, como la dejaste al cerrarla, si ese sitio sigue en alguna pantalla (`ventana/geometria.py`, en `%APPDATA%\ControlSII\ventana.json`).
- La conexión con la AEAT se hace con .NET (`src/controlsii/motor/descargar.ps1`), porque Python no puede usar certificados de Windows con clave no exportable: tarjetas, tokens o gestores centralizados.
  - **Libros registro**: los ZIP de «Exportación sin límite» de la sede, una petición por sociedad, libro y mes.
  - **Facturas de proveedores**: el servicio web SOAP `ConsultaLRFactInformadasProveedor`.
- **Comparación**: `src/controlsii/libros.py` lee el libro (detecta la fila de títulos, los formatos de número y fecha españoles y las columnas por sinónimos; suma varias columnas de base o cuota y agrupa las líneas de una misma factura). Los formatos aprendidos se guardan en `%APPDATA%\ControlSII\perfiles_libros.json`. `src/controlsii/cruce.py` empareja por sociedad, nº de factura normalizado y, en recibidas, NIF del proveedor.
- **Estadísticas**: `src/controlsii/estadisticas.py` las calcula del consolidado, con las mismas reglas de plazo que el Excel del consolidado y los festivos nacionales (más los que añadas).
- **Muchas facturas**: los CSV del consolidado son los datos de verdad, lo que se comparte y lo que abre Excel.
  - Las pantallas consultan un índice SQLite local (`src/controlsii/indice.py`, en `%LOCALAPPDATA%\ControlSII\indice`) que se rehace cuando cambian los CSV: al abrir la ventana y al terminar una descarga, en segundo plano.
  - Los Excel (`SII_Consolidado.xlsx`, el libro de cada sociedad y «Exportar a Excel») se escriben fila a fila (openpyxl en modo `write_only`, con lxml para el XML), leyendo los CSV en flujo: la memoria no crece con las facturas. En el libro de cada sociedad, las hojas pequeñas (resúmenes y análisis) se montan aparte y se copian; las de facturas y la de incidencias van fila a fila. Una hoja que no cabe en Excel (más de 1.048.576 filas) se sustituye por un aviso que remite a su CSV.
  - Las estadísticas recorren una sola vez las facturas del periodo, según las va leyendo el índice, sin guardarlas: la memoria tampoco crece con ellas. Los días hábiles se calculan sin contar los días uno a uno.
  - La descarga deja preparadas las filas de cada sociedad y reescribe los cuatro CSV del consolidado una sola vez al final, en una pasada, en lugar de una vez por sociedad.
- **Modo equipo**: `src/controlsii/equipo.py`. El ordenador que descarga publica en `<carpeta de datos>\.control-sii` quién descarga, su descarga automática, la caducidad de sus certificados y el resumen de la última descarga y de la última comparación, sin rutas de su ordenador. Los de consulta leen de ahí y sacan las sociedades del `SII_Sociedades.csv` de la carpeta. Solo descarga, compara y programa el ordenador que figura en `equipo.json`; mientras descarga, un candado (`descarga_en_curso.json`, renovado cada minuto y caducado a los 15 sin renovar) se lo dice a los demás. Todo lo que se escribe en la carpeta pasa por un temporal `~$…`, que OneDrive no sincroniza, y se sustituye de una vez.
- **Actualizaciones**: al abrir el menú o la ventana se consulta la última versión en la API de GitHub, por el número fijo del repositorio y no por su nombre (2 s como máximo; si no hay conexión, no se hace nada). Con la ventana abierta se vuelve a mirar cada 4 horas, hasta que avisa. La variable `CONTROLSII_SIN_ACTUALIZAR` lo desactiva. Si aceptas, se instala exactamente la versión que se te ha enseñado: el instalador se vuelve a lanzar sin consola, enseña el progreso en una ventana propia, espera a que el programa se cierre, lo actualiza y lo abre (`CONTROLSII_SIN_VENTANA` lo hace en una consola, como antes). Cuenta como abierto todo lo de Control SII: los lanzadores, lo que hay en su carpeta, el Python que ejecuta un lanzador y lo que han abierto ellos. Si a los 15 s sigue abierto y nada de eso tiene ventana, ofrece el botón «Cerrar Control SII». Además, la ventana que no llega a verse en dos minutos (WebView2 colgado al arrancar) cierra su proceso y lo anota en `ventana.log`. Cada versión publica el instalador dos veces, con los mismos bytes: `instalar.ps1`, el de la instalación, y `actualizar.ps1`, el que baja la actualización. Así el contador de descargas de GitHub separa las instalaciones nuevas de las actualizaciones, sin que el programa envíe nada.

### Seguridad

- Nada sale del ordenador: no hay servidor propio, cuentas ni telemetría. El programa solo se conecta con la AEAT (las consultas, con el certificado de cada sociedad) y con la API de GitHub (la versión nueva). El instalador baja además el programa de GitHub y, si faltan, uv (astral.sh), Python y sus librerías (PyPI). Las facturas, los libros y los Excel solo se escriben en tu disco o en la carpeta compartida que elijas.
- Con la AEAT solo hay consultas: no existe código para presentar ni anular nada. La validación TLS del servidor es la normal de Windows.
- La clave privada de los certificados nunca se lee, se copia ni se guarda: Windows la usa para la conexión.
- Si una sociedad tiene varios certificados, se usa uno que Windows dé por bueno: su cadena llega a una entidad raíz de confianza y sirve para identificarse ante un servidor. Entre esos, el que más tarde caduca; así, uno de prueba o hecho a mano que dure más no gana al de verdad. Si solo hay uno y no lo es, se usa igual: el registro de la descarga lo avisa y «Sociedades y certificados» lo marca.
- Las versiones nuevas se buscan por el número fijo del repositorio en GitHub, no por el nombre de la cuenta: si la cuenta cambia de nombre y otra persona registra el antiguo, no se instala nada suyo.
- El instalador fija las librerías de Python a las que existían cuando se publicó esa versión (`uv tool install --exclude-newer <fecha>`): una versión posterior de una librería no entra sin una versión nueva de Control SII.
- PowerShell se lanza por su ruta completa (no se ejecuta un `powershell.exe` dejado en la carpeta actual).
- El NIF y la carpeta de cada sociedad se validan antes de usarlos en la consulta y en las rutas.
- Los textos de la AEAT, de los proveedores y del libro contable se guardan en los Excel como texto, nunca como fórmulas.
- Los libros contables se leen con tope de tamaño, filas y columnas.
- Cada usuario de Windows tiene su propia tarea programada («Control SII (usuario)»). Así, en un ordenador compartido o en un servidor de escritorios remotos, nadie pisa ni borra la de otro.
- Las pruebas de GitHub usan las acciones fijadas por su commit exacto, no por una etiqueta que su dueño puede mover, y no guardan credenciales.
- El índice de las facturas (SQLite) va en la carpeta local del usuario, nunca en OneDrive ni en la carpeta compartida: un SQLite sincronizado se puede estropear, y en modo equipo los ordenadores chocarían. Es solo una copia para consultar: se puede borrar y se rehace a partir de los CSV.
- Lo descargado se guarda sin cifrar en la carpeta que elijas, porque son Excel y CSV para abrir con cualquier programa. Para protegerlo, cifra el disco con BitLocker y, si usas una carpeta compartida, deja que la proteja SharePoint u OneDrive.

### Desarrollo

- **Tests**: `uv run --group dev pytest` (con datos inventados; la CI los pasa en Windows con Python 3.10, 3.12 y 3.13). `tests/formatos_erp.py` reproduce el libro de IVA tal como lo exportan 14 programas y variantes, con la fuente de cada formato.
- **Capturas de este README**: `uv run python herramientas/capturas.py` monta un grupo de sociedades inventado (con NIF de código de provincia 00, que Hacienda no asigna), pide los datos de cada pantalla a la API real de la ventana y la fotografía con Edge sin abrirla. La de «Comparar» sale de una comparación de verdad, con el libro de IVA de cada sociedad en el formato de un programa contable distinto, y la de «Descargar», de los mismos avisos que manda la descarga de verdad. `descarga-elegir`, `descarga-espera`, `descarga-excel`, `descarga-fin` y `descarga-inicio` sacan, solo si se piden, el resto de momentos de una descarga para revisarlos; `problema`, `problema-salir`, `ayuda` y `ayuda-carpetas`, la primera pregunta de «Enviar un problema», qué pasa al salir de ella y la ayuda. El icono sale de `herramientas/hacer_icono.py`. Ninguna de las dos usa librerías externas.
- **Comandos**: `control-sii [configurar | descargar [--nif ...] [--todo] | cruzar | intragrupo --desde ... | extraer --desde ... | problema | actualizar | certificados | programar | estado | abrir | desinstalar]`.

---

Hecho por [Álvaro Villasclaras](https://github.com/alvarovillasclaras). Licencia MIT. Usa los servicios del SII de la Agencia Tributaria; no es una herramienta oficial de la AEAT.

</div>
