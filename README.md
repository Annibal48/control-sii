<img src="docs/icono.png" alt="" width="88" align="right">

# Control SII

[![Tests](https://github.com/alvarovillasclaras/control-sii/actions/workflows/tests.yml/badge.svg)](https://github.com/alvarovillasclaras/control-sii/actions/workflows/tests.yml)

**Descarga automáticamente de Hacienda los libros del SII de tus sociedades**, para que tengas siempre a mano lo que la AEAT tiene registrado de cada una:

- las facturas **emitidas** y **recibidas** que habéis enviado al SII;
- las facturas que **tus proveedores han declarado** a nombre de tus sociedades.

Lo deja todo en Excel, por sociedad y consolidado, y lo actualiza solo, cada semana, cada día o cada mes.

Y si le das **el libro de IVA de tu programa contable** (cualquiera: basta un Excel o CSV exportado), lo compara con el SII y te dice qué facturas **no se han enviado**, cuáles se enviaron **con otro importe** y qué facturas de proveedores **no tienes contabilizadas**.

> Solo consulta: no presenta, no envía y no modifica nada en Hacienda.

## En qué se diferencia

Casi todo el software libre sobre el SII sirve para **enviar** facturas a la AEAT: son módulos de un ERP concreto (como los de [Odoo](https://github.com/OCA/l10n-spain) o Tryton) o librerías para programadores en Python, PHP, .NET o Node. Control SII hace el camino contrario: **consulta lo que Hacienda tiene registrado y lo compara con tu contabilidad**.

| | Módulos de ERP y librerías SII | Control SII |
|---|---|---|
| **Para qué** | Enviar facturas al SII | Consultar el SII y cuadrarlo con la contabilidad |
| **Programa contable** | Solo el ERP del módulo | Cualquiera: basta un Excel o CSV del libro de IVA |
| **Quién lo usa** | Un programador lo integra | El departamento fiscal lo instala con una línea, sin permisos de administrador |
| **Facturas que tus proveedores han declarado** | Rara vez | Las descarga y avisa de las que no tienes contabilizadas |
| **Varias sociedades** | Las del ERP, cada una con su configuración | Todas a la vez, con consolidado y cruce intragrupo |
| **Riesgo al probarlo** | Puede presentar o modificar registros | Ninguno: solo consulta |

---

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
|---|---|
| **Inicio** | una tira de 12 meses por sociedad con lo que ya tienes descargado, la última descarga y la descarga automática |
| **Descargar de Hacienda** | descarga lo pendiente; ves cada sociedad pasar de «Descargando» a «Correcta», «Con avisos» o «Fuera del SII», con sus facturas y el tiempo |
| **Comparar con mi contabilidad** | el resultado de la última comparación (barra por tipo, filtros y lista de facturas para revisar); desde ahí se vuelve a comparar |
| **Cruce intragrupo** | lo que cada sociedad emitió a otra del grupo frente a lo que la otra tiene recibido |
| **Datos descargados** | las facturas del SII con filtros y buscador; «Exportar a Excel» saca lo filtrado con su hoja de procedencia (auditorías, inspecciones) |
| **Sociedades y certificados** | el certificado de cada sociedad, cómo fue su última descarga y hasta qué mes está cerrada |
| **Volver a configurar** | el asistente por pasos: carpeta, desde cuándo, sociedades, descarga automática; nada se guarda hasta el último paso |

Las opciones que hacen preguntas (por ejemplo, qué columna del libro de IVA es cada dato) las hacen dentro de la ventana, con su respuesta propuesta ya puesta. Esc cancela. Al abrirse, mira si hay una versión nueva: si la hay, la ofrece arriba y, al actualizar, una ventanita enseña el progreso (sin consolas) y Control SII se vuelve a abrir solo con la versión nueva. En **Ayuda** tienes explicado cada paso con las carpetas de tu ordenador.

¿Prefieres el teclado? `control-sii` en PowerShell abre la pantalla de consola de siempre (también en el menú Inicio, «Control SII (consola)»), y `control-sii --clasico` el menú de texto.

Si programaste la descarga automática, no tienes que hacer nada: el ordenador tiene que estar encendido y con tu sesión iniciada. Si estaba apagado a esa hora, la descarga se hace al encenderlo.

Al terminar, Windows te muestra un aviso con el resumen: cuántas facturas se han descargado, si alguna sociedad se ha quedado sin certificado y, si comparas con tu contabilidad, las facturas fuera de plazo o con importe distinto. Pulsándolo se abre el informe. En «Descarga automática» puedes elegir que avise siempre, solo si hay algo que revisar, o nunca.

### Qué se descarga

- **La primera vez**, todos los meses desde la fecha que elijas (por defecto, julio de 2017, cuando empezó el SII). Puede tardar un rato.
- **Después, solo lo que falta**: el mes en curso, los meses que aún no estaban cerrados y el último mes cerrado, por si hubo cambios. Un mes se da por cerrado a partir del día 16 del mes siguiente.
- **Una vez al mes, una revisión más profunda**: se vuelven a bajar los últimos 12 meses cerrados, para detectar correcciones tardías.
- **Facturas de proveedores**: siempre los últimos 12 meses.

### Comparar con tu contabilidad

1. Exporta de tu programa contable el **libro registro de facturas emitidas** y el de **recibidas**, en Excel (`.xlsx`) o CSV, tal cual salen: da igual que haya títulos encima, que los importes lleven `€` o que vaya un fichero por mes. Puede ser un fichero para cada libro o uno con los dos, siempre que tenga una columna que diga si cada factura es venta o compra (si usa sus propios nombres, como «Nota de crédito», te pregunta una vez qué es cada uno).
2. Déjalos en `2. Libros contables`, dentro de la carpeta de la sociedad. Si el fichero es de todo el grupo y tiene una columna con la sociedad (NIF o nombre), déjalo directamente en `2. Libros contables`: cada sociedad se queda con sus filas. Reconoce la sociedad aunque el nombre no sea idéntico («C.E. del Norte, S.L.U.» = «Compañía Energética del Norte, S.L.») y la primera vez te enseña la relación para que la confirmes.
3. En el menú, elige **Comparar con mi contabilidad**.

La primera vez que ve un formato, te enseña qué columna ha encontrado para cada dato (nº de factura, fecha, NIF, base, cuota…) y te deja corregirla. Lo recuerda: la próxima vez ya no pregunta, y la descarga automática hace también la comparación.

El informe (`3. Informes\Cruce SII-contabilidad <fecha>.xlsx`) separa:

| Resultado | Qué significa |
|---|---|
| **Correctas** | está en el SII con los mismos importes (0,02 € de margen) |
| **Importe distinto** | está en el SII, pero no coincide la cuota o el total |
| **Pendientes (en plazo)** | no está en el SII, pero aún no han pasado 4 días hábiles |
| **Fuera de plazo** | no está en el SII y ya han pasado más de 4 días hábiles |
| **Solo en el SII** | está en el SII, pero no en el libro contable de esos meses |
| **Proveedores que no tenemos** | un proveedor la ha declarado a tu nombre y no está ni en el SII ni en tu libro |

Si tu programa da las compras en negativo, lo detecta y les cambia el signo. Si el libro no trae fecha de expedición, usa la fecha contable. Detecta las retenciones de IRPF (el total del libro sin la retención) y el IVA autoliquidado (compras intracomunitarias o con inversión del sujeto pasivo), para no dar falsas diferencias.

### Cruce intragrupo

Si tienes varias sociedades de un mismo grupo, **Cruce intragrupo** comprueba que lo que cada una ha emitido a otra está igual en las recibidas de la otra, según el SII. Empareja por número de factura (sin espacios, signos ni ceros a la izquierda) y, si no casa, por fecha e importe. Solo preguntas desde y hasta (fecha de expedición).

| Resultado | Qué significa |
|---|---|
| **Cuadra** | mismo número, fecha e importes (0,02 € de margen) |
| **Importe distinto** | la base o la cuota no coinciden |
| **Fecha distinta** | mismos importes, otra fecha de expedición |
| **Número distinto** | misma fecha e importe con otro número: probablemente la misma factura escrita de otra forma |
| **Solo emitida** | la emisora la tiene y la receptora no (avisa si las recibidas de la receptora aún no están cerradas) |
| **Solo recibida** | la receptora la tiene y la emisora no |

El Excel (`3. Informes\Cruce intragrupo <desde> a <hasta>.xlsx`) trae la diferencia por pareja de sociedades, útil para las eliminaciones de la consolidación, la lista de facturas para revisar y las que cuadran. Con inversión del sujeto pasivo solo compara la base. Las anuladas no se cruzan. También sin preguntas: `control-sii intragrupo --desde 2026/01 --hasta 2026/06`.

### Excel por periodos (auditoría, inspección)

Cuando te piden las facturas de unas fechas concretas, elige **Excel por periodos** en el menú:

1. Las sociedades (todas o algunas) y los libros (emitidas, recibidas o los dos).
2. La fecha por la que filtrar: el **periodo de liquidación** (el ejercicio y mes con que se declaró en el SII; es la opción por defecto), la **fecha de expedición** o la **fecha de registro en el SII** (para revisar plazos).
3. Desde y hasta: un mes (`2026/03`), un día (`15/03/2026`) o un año (`2026`).
4. Si quieres, solo un cliente o proveedor (por su NIF o parte del nombre) y el desglose por tipo de IVA.

El Excel queda en `3. Informes` con una hoja **Procedencia** (qué se pidió, de qué descarga salen los datos y qué puede faltar, por ejemplo meses aún sin cerrar), un **resumen** por sociedad y una hoja por libro con una fila por factura, filtros y totales. Usa lo ya descargado: no consulta a Hacienda.

También sin preguntas: `control-sii extraer --desde 2026/01 --hasta 2026/06 [--por periodo|expedicion|presentacion] [--libros ambos|emitidas|recibidas] [--nif ...] [--contraparte ...] [--desglose]`.

### Dónde queda todo

```
📁 Control SII\
   📁 1. Descargas AEAT\
      📁 00. CONSOLIDADO\     todas las sociedades juntas (SII_Consolidado.xlsx)
      📁 01. EMPRESA A\       libros de cada sociedad (CSV + Excel)
   📁 2. Libros contables\
      📁 01. EMPRESA A\       aquí dejas el libro de IVA de tu programa contable
   📁 3. Informes\          el resultado de cada comparación
```

## Preguntas frecuentes

**Algo no funciona y no sé por qué.** Elige **Enviar un problema** en el menú. Te pide que cuentes qué ha pasado y prepara un informe con la versión, el Windows, el último error y el registro de la última descarga, con los NIF, los nombres de las sociedades, los correos y tu usuario de Windows tapados. Te lo enseña entero y lo abre en tu correo (en Outlook, con el informe adjunto) para que lo envíes tú: nada se manda solo. La dirección se puede cambiar al enviarlo y se recuerda.

**Dice «no está en el SII».** La AEAT contesta que esa sociedad no está dada de alta en el SII, así que no se descarga (solo cuesta una consulta). Si no va a estarlo, quítala en «Volver a configurar».

**Dice «sin certificado».** El certificado de esa sociedad no está en este ordenador o ha caducado. Si usas un gestor de certificados, ábrelo antes de la hora de la descarga.

**Un Excel no se ha actualizado.** Estaba abierto durante la descarga. Ciérralo; se actualizará en la siguiente.

**No reconoce mi libro de IVA.** Tiene que tener una fila de títulos con, al menos, nº de factura, fecha, NIF, base y cuota. Si es un `.xls` antiguo, ábrelo en Excel y guárdalo como `.xlsx`. Si las columnas se detectaron mal, al comparar desde el menú te deja corregirlas.

**Me salen muchas «fuera de plazo».** Mira si el libro está en la carpeta de la sociedad correcta, o si incluye meses que aún no se han descargado del SII (el aviso te lo indica).

**¿Qué festivos cuenta para el plazo de 4 días hábiles?** Los nacionales, calculados para cualquier año (incluido el Viernes Santo). Si quieres descontar también los de tu comunidad o tu municipio, crea `%APPDATA%\ControlSII\festivos_adicionales.txt` con una fecha por línea (`2027-02-28`). Ese fichero no se toca al actualizar.

**¿Cómo lo quito?** En PowerShell: `control-sii desinstalar` y después `uv tool uninstall control-sii`. Tus descargas no se borran.

---

## Para técnicos

- Python (gestionado con [uv](https://docs.astral.sh/uv/)), instalado en el perfil del usuario con `uv tool install`.
- Configuración en `%APPDATA%\ControlSII\config.json`. Se puede usar otra con la variable `SII_CONFIG`.
- **Ventana**: `src/controlsii/ventana/` ([pywebview](https://pywebview.flowrl.com/) con el motor de Edge que trae Windows; HTML, CSS y JavaScript sin dependencias en `web/`). Es la misma lógica que la consola: la pantalla llama a Python directamente (`api.py`, sin abrir puertos) y las opciones con preguntas reutilizan los mismos flujos con un puente que convierte cada pregunta en un formulario. El acceso directo usa el lanzador `control-sii-ventana` (sin consola); los errores quedan en `%APPDATA%\ControlSII\logs\ventana.log`. El icono lo genera `herramientas/hacer_icono.py`, sin dependencias.
- La conexión con la AEAT se hace con .NET (`src/controlsii/motor/descargar.ps1`), porque Python no puede usar certificados de Windows con clave no exportable: tarjetas, tokens o gestores centralizados.
  - **Libros registro**: los ZIP de «Exportación sin límite» de la sede, una petición por sociedad, libro y mes.
  - **Facturas de proveedores**: el servicio web SOAP `ConsultaLRFactInformadasProveedor`.
- **Comparación**: `src/controlsii/libros.py` lee el libro (detecta la fila de títulos, los formatos de número y fecha españoles y las columnas por sinónimos; suma varias columnas de base o cuota y agrupa las líneas de una misma factura). Los formatos aprendidos se guardan en `%APPDATA%\ControlSII\perfiles_libros.json`. `src/controlsii/cruce.py` empareja por sociedad, nº de factura normalizado y, en recibidas, NIF del proveedor.
- **Actualizaciones**: al abrir el menú se consulta la última versión en la API de GitHub, por el número fijo del repositorio y no por su nombre (2 s como máximo; si no hay conexión, no se hace nada). La variable `CONTROLSII_SIN_ACTUALIZAR` lo desactiva. Si aceptas, se instala exactamente la versión que se te ha enseñado: el instalador se vuelve a lanzar sin consola, enseña el progreso en una ventana propia, espera a que el programa se cierre, lo actualiza y lo abre (`CONTROLSII_SIN_VENTANA` lo hace en una consola, como antes).
- **Seguridad**:
  - Con la AEAT solo hay consultas: no existe código para presentar ni anular nada. La validación TLS del servidor es la normal de Windows.
  - La clave privada de los certificados nunca se lee, se copia ni se guarda: Windows la usa para la conexión.
  - Las versiones nuevas se buscan por el número fijo del repositorio en GitHub, no por el nombre de la cuenta: si la cuenta cambia de nombre y otra persona registra el antiguo, no se instala nada suyo.
  - El instalador fija las librerías de Python a las que existían cuando se publicó esa versión (`uv tool install --exclude-newer <fecha>`): una versión posterior de una librería no entra sin una versión nueva de Control SII.
  - PowerShell se lanza por su ruta completa (no se ejecuta un `powershell.exe` dejado en la carpeta actual).
  - El NIF y la carpeta de cada sociedad se validan antes de usarlos en la consulta y en las rutas.
  - Los textos de la AEAT, de los proveedores y del libro contable se guardan en los Excel como texto, nunca como fórmulas.
  - Los libros contables se leen con tope de tamaño, filas y columnas.
- **Tests**: `uv run --group dev pytest` (con datos inventados; la CI los pasa en Windows con Python 3.10, 3.12 y 3.13).
- Comandos: `control-sii [configurar | descargar [--nif ...] [--todo] | cruzar | intragrupo --desde ... | extraer --desde ... | problema | actualizar | certificados | programar | estado | abrir | desinstalar]`.

Hecho por [Álvaro Villasclaras](https://github.com/alvarovillasclaras). Licencia MIT.
