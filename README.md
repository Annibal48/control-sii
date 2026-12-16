# Control SII

**Descarga automáticamente de Hacienda los libros del SII de tus sociedades**, para que tengas siempre a mano lo que la AEAT tiene registrado de cada una:

- las facturas **emitidas** y **recibidas** que habéis enviado al SII;
- las facturas que **tus proveedores han declarado** a nombre de tus sociedades.

Lo deja todo en Excel, por sociedad y consolidado, y lo actualiza solo, cada semana, cada día o cada mes.

> Solo consulta: no presenta, no envía y no modifica nada en Hacienda.

---

## Instalación (2 minutos)

1. Abre **PowerShell**: pulsa la tecla Windows, escribe `PowerShell` y pulsa Intro.
2. Copia esta línea, pégala en la ventana azul (clic derecho) y pulsa Intro:

```powershell
irm https://github.com/Annibal48/control-sii/releases/latest/download/instalar.ps1 | iex
```

3. Responde a las preguntas. El instalador:
   - instala lo que haga falta (te pregunta antes de instalar nada y **no necesita permisos de administrador**);
   - te deja un acceso directo **Control SII** en el escritorio;
   - te pregunta en qué **carpeta** guardar las descargas;
   - busca los **certificados** de tus sociedades instalados en el ordenador y te deja elegir cuáles descargar;
   - te pregunta **cada cuánto** quieres que se descargue solo.

> ¿Prefieres no pegar comandos? Descarga el ZIP de la [última versión](https://github.com/Annibal48/control-sii/releases/latest), descomprímelo y haz doble clic en `instalar.bat`.

## Qué necesitas

- Un ordenador con **Windows 10 u 11**.
- El **certificado electrónico de representante** de cada sociedad, instalado en ese ordenador. Para instalarlo, haz doble clic en el fichero `.pfx` o `.p12` y sigue el asistente de Windows.

## Uso

Haz doble clic en **Control SII**, en el escritorio:

```
  1. Descargar de Hacienda ahora
  2. Abrir la carpeta de descargas
  3. Sociedades y certificados
  4. Cambiar la descarga automática
  5. Volver a configurar
  6. Salir
```

Si programaste la descarga automática, no tienes que hacer nada: el ordenador tiene que estar encendido y con tu sesión iniciada. Si estaba apagado a esa hora, la descarga se hace al encenderlo.

### Qué se descarga

- **La primera vez**, todos los meses desde la fecha que elijas (por defecto, julio de 2017, cuando empezó el SII). Puede tardar un rato.
- **Después, solo lo que falta**: el mes en curso, los meses que aún no estaban cerrados y el último mes cerrado, por si hubo cambios. Un mes se da por cerrado a partir del día 16 del mes siguiente.
- **Una vez al mes, una revisión más profunda**: se vuelven a bajar los últimos 12 meses cerrados, para detectar correcciones tardías.
- **Facturas de proveedores**: siempre los últimos 12 meses.

### Dónde queda todo

```
📁 Control SII\
   📁 1. Descargas AEAT\
      📁 00. CONSOLIDADO\     todas las sociedades juntas (SII_Consolidado.xlsx)
      📁 01. EMPRESA A\       libros de cada sociedad (CSV + Excel)
   📁 2. Libros contables\    (próximamente: aquí dejarás el libro de IVA de tu programa contable)
   📁 3. Informes\
```

## Preguntas frecuentes

**Dice «sin certificado».** El certificado de esa sociedad no está en este ordenador o ha caducado. Si usas un gestor de certificados, ábrelo antes de la hora de la descarga.

**Un Excel no se ha actualizado.** Estaba abierto durante la descarga. Ciérralo; se actualizará en la siguiente.

**¿Cómo lo quito?** En PowerShell: `control-sii desinstalar` y después `uv tool uninstall control-sii`. Tus descargas no se borran.

---

## Para técnicos

- Python (gestionado con [uv](https://docs.astral.sh/uv/)), instalado en el perfil del usuario con `uv tool install`.
- Configuración en `%APPDATA%\ControlSII\config.json`. Se puede usar otra con la variable `SII_CONFIG`.
- La conexión con la AEAT se hace con .NET (`src/controlsii/motor/descargar.ps1`), porque Python no puede usar certificados de Windows con clave no exportable: tarjetas, tokens o gestores centralizados.
  - **Libros registro**: los ZIP de «Exportación sin límite» de la sede, una petición por sociedad, libro y mes.
  - **Facturas de proveedores**: el servicio web SOAP `ConsultaLRFactInformadasProveedor`.
- Comandos: `control-sii [configurar | descargar [--nif ...] [--todo] | certificados | programar | estado | abrir | desinstalar]`.

Licencia MIT.
