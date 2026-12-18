/* Control SII · ventana. Habla con Python por window.pywebview.api; Python avisa con cs.evento (descarga),
   cs.flujo (páginas y preguntas de los flujos) y cs.aviso. Todo el texto propio se pone con textContent; el HTML
   que llega de Python es el que genera Rich (ya escapado). */
'use strict';

const cs = window.cs = {};
const api = () => window.pywebview.api;
const $ = (s) => document.querySelector(s);

function el(tag, props, ...hijos) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') n.className = v;
    else if (k === 'text') n.textContent = v;
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? '' : v);
  }
  for (const h of hijos.flat()) if (h !== null && h !== undefined && h !== false) n.append(h.nodeType ? h : document.createTextNode(String(h)));
  return n;
}
function svg(d, tam = 16) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('width', tam); s.setAttribute('height', tam); s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('fill', 'none'); s.setAttribute('stroke', 'currentColor'); s.setAttribute('stroke-width', '1.5');
  s.setAttribute('stroke-linecap', 'round'); s.setAttribute('stroke-linejoin', 'round'); s.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', d); s.append(p);
  return s;
}
function html(cadena) { const d = el('div'); d.innerHTML = cadena; return d; }  // solo para el HTML de Rich
const fmt = new Intl.NumberFormat('es-ES', { minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: 'always' });
const eur = (x) => (x === null || x === undefined || x === '' ? '' : fmt.format(Number(x)) + ' €');
// recuentos con el punto de los miles siempre (7.334, como los importes; el español de serie no lo pone en 4 cifras)
const ent = (n) => new Intl.NumberFormat('es-ES', { useGrouping: 'always' }).format(n);
const punto = (clase) => el('span', { class: 'punto ' + clase });
const puntoVivo = () => el('span', { class: 'punto p-curso vivo', 'aria-hidden': 'true' });  // algo en marcha

// duraciones como las de la consola (descarga._dur): «41 s», «3 min 05 s»; desde una hora, «1 h 05 min»
function duracion(seg) {
  seg = Math.max(0, Math.round(seg));
  if (seg < 60) return seg + ' s';
  if (seg < 3600) return Math.floor(seg / 60) + ' min ' + String(seg % 60).padStart(2, '0') + ' s';
  return Math.floor(seg / 3600) + ' h ' + String(Math.floor((seg % 3600) / 60)).padStart(2, '0') + ' min';
}
const hhmm = (ms) => new Date(ms).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' });
// un cronómetro en marcha (desde: milisegundos); cronometros() lo pone al día cada segundo mientras está en pantalla.
// En letra de máquina, como las cifras; dentro de una frase, con la letra de la frase ('cifra')
const cronometro = (desde, antes = '', clase = 'm') => el('span', { class: clase, 'data-desde': String(desde),
  'data-antes': antes, text: antes + duracion((Date.now() - desde) / 1000) });
function cronometros() {
  for (const n of document.querySelectorAll('[data-desde]')) {
    n.textContent = n.dataset.antes + duracion((Date.now() - Number(n.dataset.desde)) / 1000);
  }
}
setInterval(cronometros, 1000);

const ICONOS = {
  inicio: 'M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z',
  descargar: 'M12 3v12m0 0-4-4m4 4 4-4M4 17v3h16v-3',
  comparar: 'M8 3 4 7l4 4M4 7h16M16 21l4-4-4-4M20 17H4',
  intragrupo: 'M7 7h10M7 7l3-3M7 7l3 3M17 17H7m10 0-3-3m3 3-3 3',
  datos: 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM3 10h18M9 10v10',
  estadisticas: 'M4 20h16M7 16v-5M12 16V6M17 16v-8',
  sociedades: 'M5 3h14v18H5zM9 7h1M14 7h1M9 11h1M14 11h1M9 15h1M14 15h1',
  carpeta: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  programar: 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM12 7v5l3 2',
  configurar: 'M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4',
  ayuda: 'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.7M12 17h.01',
  problema: 'M4 5h16v11H8l-4 4zM12 8v3M12 13.5h.01',
};
// [clave, texto, tipo]: vista (pantalla propia), flujo (preguntas), texto (solo lectura), accion
const MENU = [
  ['Trabajo', [['inicio', 'Inicio', 'vista'], ['descargar', 'Descargar de Hacienda', 'vista'],
               ['comparar', 'Comparar con mi contabilidad', 'vista'], ['intragrupo', 'Cruce intragrupo', 'vista']]],
  ['Consultar', [['datos', 'Datos descargados', 'vista'], ['estadisticas', 'Estadísticas', 'vista'],
                 ['sociedades', 'Sociedades y certificados', 'vista'],
                 ['carpeta', 'Abrir la carpeta', 'accion']]],
  ['Ajustes', [['programar', 'Descarga automática', 'flujo'], ['configurar', 'Volver a configurar', 'vista'],
               ['ayuda', 'Ayuda', 'vista'], ['problema', 'Enviar un problema', 'flujo']]],
];
const TITULOS = {
  inicio: ['Inicio', 'Qué tienes descargado de cada sociedad'],
  descargar: ['Descargar de Hacienda', 'Pide a la AEAT los meses pendientes de todas tus sociedades o de las que elijas'],
  comparar: ['Comparar con mi contabilidad', 'Cruza el SII con tu libro de IVA y te dice qué revisar'],
  intragrupo: ['Cruce intragrupo', 'Lo que cada sociedad emitió a otra del grupo frente a lo que la otra tiene recibido'],
  datos: ['Datos descargados', 'Las facturas que Hacienda tiene en el SII. Fíltralas y sácalas a Excel para una auditoría o una inspección'],
  estadisticas: ['Estadísticas', 'Según el SII: el IVA de cada mes, los plazos de envío, clientes y proveedores, y el estado en la AEAT'],
  sociedades: ['Sociedades y certificados', 'Qué certificado usa cada sociedad, hasta cuándo vale y cómo fue su última descarga'],
  programar: ['Descarga automática', 'Que la descarga se haga sola, sin abrir el programa'],
  configurar: ['Volver a configurar', 'La carpeta, las sociedades y si este ordenador descarga o solo consulta'],
  ayuda: ['Ayuda', 'Cómo funciona cada pantalla, con las carpetas de este ordenador'],
  problema: ['Enviar un problema', 'Prepara un correo con un informe del fallo, para que lo envíes tú'],
  extraer: ['Excel por periodos', 'Las facturas del SII que te pidan'],
};
const ESTADOS = {  // estado del motor -> [texto, clase del punto]
  'OK': ['Correcta', 'p-ok'], 'NO ESTA EN EL SII': ['Fuera del SII', 'p-gris'], 'CON ERRORES': ['Con avisos', 'p-aviso'],
  'ERROR': ['Con error', 'p-mal'], 'SIN CERTIFICADO': ['Sin certificado', 'p-mal'],
  'SIN TERMINAR': ['Sin terminar', 'p-aviso'],  // la descarga se cortó mientras iba por ella
};
const TIPOS_COMP = [  // [clave del resumen, texto, clase]
  ['fuera_de_plazo', 'Fuera de plazo', 'p-mal'], ['importe_distinto', 'Importe distinto', 'p-aviso'],
  ['pendientes_en_plazo', 'Pendiente en plazo', 'p-curso'], ['solo_en_sii', 'Solo en el SII', 'p-gris'],
  ['proveedores_no_tenemos', 'Proveedor que no tenemos', 'p-prov'],
];
const TIPOS_INTRA = [
  ['Importe distinto', 'p-aviso'], ['Solo emitida', 'p-mal'], ['Solo recibida', 'p-prov'], ['Número distinto', 'p-curso'],
  ['Fecha distinta', 'p-gris'],
];

const estado = {
  vista: 'inicio', datos: null, textos: {},
  descarga: descargaNueva(false),
  elegir: { modo: 'todas', marcadas: new Set() },  // qué sociedades descargar: todas o las marcadas (por NIF)
  flujo: null,  // {clave, html, spec, fin, ocupado}
  opciones: null,  // sociedades y fechas propuestas
  df: null, dr: null, dcargando: false, dexportando: false, ddesglose: false, davisos: [],  // datos descargados
  intra: { desde: '', hasta: '', r: null, filtro: 'todas', cargando: false, todas: false },
  comp: null, compFiltro: 'todas',
  socs: null,
  est: { f: null, r: null, cargando: false },  // estadísticas
  ayuda: { g: null, tema: 'que-hace', busca: '' },  // grupos de temas (ayuda.guia), el tema abierto y lo buscado
  conf: null,  // asistente: {paso, datos, info, cand, nuevo, guardando, hecho}
  nueva: null, nuevaOculta: false,  // versión nueva en GitHub
};

// ------------------------------------------------------------------ avisos
let reloj;
cs.aviso = (texto) => {
  const a = $('#aviso'); a.textContent = texto; a.classList.add('visible');
  clearTimeout(reloj); reloj = setTimeout(() => a.classList.remove('visible'), 6000);
};

// ------------------------------------------------------------------ menú
const SOLO_DESCARGA = new Set(['descargar', 'programar']);  // lo que no hace un ordenador de consulta
const consulta = () => !!(estado.datos && estado.datos.modo === 'consulta');

function pintarMenu() {
  const caja = $('#opciones'); caja.replaceChildren();
  if (consulta()) caja.append(el('div', { class: 'modo-equipo' }, el('strong', { text: 'Modo consulta' }),
    el('span', { text: 'Descarga ' + estado.datos.equipo.quien })));
  for (const [grupo, items] of MENU) {
    caja.append(el('div', { class: 'grupo', text: grupo }));
    for (const [clave, texto, tipo] of items) {
      if (consulta() && SOLO_DESCARGA.has(clave)) continue;
      const actual = estado.vista === clave || (estado.vista === 'flujo' && estado.flujo && estado.flujo.clave === clave);
      caja.append(el('button', { class: 'opcion', 'data-clave': clave, 'aria-current': actual ? 'page' : 'false',
        onclick: () => ir(clave, tipo) }, svg(ICONOS[clave]), texto));
    }
  }
  marcaDescarga();
  marcaFlujo();
}

// un flujo que sigue trabajando mientras se mira otra pantalla: su opción del menú lleva el punto que late
function marcaFlujo() {
  for (const m of document.querySelectorAll('.opcion .en-flujo')) m.remove();
  const f = estado.flujo;
  if (!f || f.fin || estado.vista === 'flujo') return;
  const b = document.querySelector('.opcion[data-clave="' + f.clave + '"]');
  if (b) b.append(el('span', { class: 'en-curso en-flujo', title: 'Sigue trabajando' }, puntoVivo()));
}

// mientras descarga, «Descargar de Hacienda» lleva un punto que late y por qué sociedad va, en cualquier pantalla.
// Se pone al día en su sitio: rehacer el menú a cada aviso le quitaría el foco a quien lo recorre con el teclado
function marcaDescarga() {
  const b = document.querySelector('.opcion[data-clave="descargar"]');
  if (!b) return;
  const d = estado.descarga;
  let m = b.querySelector('.en-curso');
  if (!d.corriendo) {
    if (m) { m.remove(); b.removeAttribute('aria-label'); }
    return;
  }
  if (!m) { m = el('span', { class: 'en-curso' }, puntoVivo(), el('span', { class: 'm' })); b.append(m); }
  const va = d.consolidando ? d.hechas : d.i;
  m.lastChild.textContent = d.n && va ? va + '/' + d.n : '';
  b.setAttribute('aria-label', 'Descargar de Hacienda: descarga en marcha' + (d.n && va ? ', sociedad ' + va + ' de ' + d.n : ''));
}

async function ir(clave, tipo) {
  if (tipo === 'accion') {
    const ok = await api().abrir_carpeta();
    cs.aviso(ok ? 'Abierta en el Explorador de Windows' : 'La carpeta aún no existe: configura Control SII primero');
    return;
  }
  const f = estado.flujo;
  if (f && !f.fin && f.clave !== clave) {
    if (f.spec && !f.ocupado) {
      // esperando una respuesta: irse a otra pantalla es cancelarlo, como Esc (lo que ya estuviera guardado se mantiene)
      f.ocupado = true;
      await api().cancelar(true);
      estado.flujo = null;
      cs.aviso('«' + TITULOS[f.clave][0] + '» cancelado');
    } else if (tipo === 'flujo') {  // trabajando, y se pide otro: solo uno a la vez
      cs.aviso('«' + TITULOS[f.clave][0] + '» sigue trabajando: cuando termine podrás abrir «' + TITULOS[clave][0] + '»');
      return;
    }
    // trabajando y se va a otra pantalla: sigue por detrás; su opción del menú lleva un punto y el resultado espera allí
  }
  if (estado.flujo && estado.flujo.clave === clave && !estado.flujo.fin) { estado.vista = 'flujo'; pintar(); return; }
  if (tipo === 'flujo') {
    const r = await api().flujo(clave);
    if (!r.ok) { cs.aviso(r.mensaje); return; }
    estado.flujo = { clave, html: '', spec: null, fin: null, ocupado: true };
    estado.vista = 'flujo';
  } else {
    estado.flujo = estado.flujo && estado.flujo.fin ? null : estado.flujo;
    estado.vista = clave;
    if (tipo === 'texto') cargarTexto(clave);
    if (clave === 'inicio') cargarInicio();
    if (clave === 'datos') prepararDatos();
    if (clave === 'estadisticas') prepararEst();
    if (clave === 'ayuda') prepararAyuda();
    if (clave === 'intragrupo') prepararIntra();
    if (clave === 'comparar') cargarComparacion();
    if (clave === 'sociedades' && !estado.socs) cargarSociedades();
    if (clave === 'configurar') { const p = estado.confPaso; estado.confPaso = null; prepararConfig(p); }
  }
  pintar();
  $('#contenido').focus();
}

// ------------------------------------------------------------------ piezas comunes
function cabecera(clave) {
  const [t, s] = TITULOS[clave] || [clave, ''];
  return el('div', { class: 'cabecera' }, el('div', {}, el('h1', { text: t }), el('p', { class: 'sub', text: s })));
}

function pintar() {
  pintarMenu();
  const c = $('#contenido'); c.replaceChildren();
  const v = estado.vista;
  const vistas = { inicio: vistaInicio, descargar: vistaDescarga, datos: vistaDatos, estadisticas: vistaEst, comparar: vistaComparar,
    intragrupo: vistaIntra, sociedades: vistaSociedades, ayuda: vistaAyuda, configurar: vistaConfig };
  if (estado.nueva && !estado.nuevaOculta) c.append(avisoVersion());
  if (v === 'flujo') c.append(cabecera(estado.flujo.clave), vistaFlujo());
  else if (vistas[v]) c.append(cabecera(v), vistas[v]());
}

// ------------------------------------------------------------------ versión nueva
const CADA_VERSION = 4 * 60 * 60 * 1000;  // con la ventana abierta, se vuelve a mirar cada 4 horas

async function buscarVersion() {
  if (estado.nueva) return;  // ya se ha avisado (aunque se haya dejado para «Más tarde»)
  try {
    const r = await api().actualizacion();
    if (r.hay) { estado.nueva = r; pintar(); }
  } catch (e) { /* sin conexión o sin respuesta: se mirará la próxima vez */ }
}

function avisoVersion() {
  const n = estado.nueva, act = estado.actualizando;
  const preparando = act === 'preparando';
  let pie;
  if (preparando) {
    pie = el('div', { class: 'pila' },
      el('div', { class: 'nota', text: 'Preparando la actualización: en unos segundos se abre su ventana y esta se cierra.' }),
      el('div', { class: 'barra-fondo' }, el('div', { class: 'barra indeterminada' })));
  } else if (act && act.mensaje) {
    pie = el('div', { class: 'pila' }, el('div', { class: 'texto-mal', role: 'alert', text: act.mensaje }),
      act.consola ? el('div', { class: 'botones' },
        el('button', { class: 'btn2', onclick: actualizarConsola }, 'Actualizar con la consola')) : null);
  } else {
    pie = el('div', { class: 'nota', text: 'Se abre una ventana con el progreso, esta se cierra y Control SII se vuelve a abrir solo con la versión nueva. Tu configuración y tus datos no cambian.' });
  }
  return el('section', { class: 'tarjeta pila aviso-version', 'aria-label': 'Versión nueva' },
    el('div', { class: 'botones', style: 'justify-content: space-between' },
      el('div', {}, el('strong', { text: 'Hay una versión nueva de Control SII: ' }), el('span', { class: 'm', text: n.version }),
        el('span', { class: 'nota', text: ' · tienes la ' + n.actual })),
      el('div', { class: 'botones' },
        el('button', { class: 'btn', onclick: actualizarAhora, disabled: preparando }, preparando ? 'Preparando…' : 'Actualizar ahora'),
        el('button', { class: 'btn2', disabled: preparando,
          onclick: () => { estado.nuevaOculta = true; estado.actualizando = null; pintar(); } }, 'Más tarde'))),
    n.notas.length ? el('ul', { class: 'notas-version' }, ...n.notas.map((x) => el('li', { text: x }))) : null,
    pie);
}

async function actualizarAhora() {
  estado.actualizando = 'preparando'; pintar();
  const r = await api().actualizar();
  if (r.ok) return;  // esta ventana se cierra sola en cuanto se ve la de la actualización
  estado.actualizando = { mensaje: r.mensaje, consola: !!r.consola }; pintar();
}

async function actualizarConsola() {
  const r = await api().actualizar_consola();
  if (!r.ok) { cs.aviso(r.mensaje); return; }
  cs.aviso('Abriendo el instalador en una consola…');
}

function cargando(texto) {
  return el('div', { class: 'tarjeta pila' }, el('div', { text: texto }),
    el('div', { class: 'barra-fondo' }, el('div', { class: 'barra indeterminada' })));
}

function campo(props) { return el('input', Object.assign({ class: 'campo' }, props)); }

// barra apilada + leyenda que filtra. tipos: [[clave, texto, clase]], cuenta: {clave: n}
function barraYLeyenda(tipos, cuenta, filtro, alElegir) {
  const total = tipos.reduce((a, [k]) => a + (cuenta[k] || 0), 0);
  const barra = el('div', { class: 'apilada', role: 'img', 'aria-label': tipos.filter(([k]) => cuenta[k]).map(([k, t]) => cuenta[k] + ' ' + t.toLowerCase()).join(', ') },
    ...tipos.filter(([k]) => cuenta[k]).map(([k, , clase]) => el('span', { class: 'tramo ' + clase + (filtro !== 'todas' && filtro !== k ? ' apagado' : ''), style: 'flex: ' + cuenta[k] + ' 1 0' })));
  const ley = el('div', { class: 'leyenda-filtro', role: 'group', 'aria-label': 'Filtrar' },
    el('button', { class: 'ley', 'aria-pressed': filtro === 'todas' ? 'true' : 'false', onclick: () => alElegir('todas') }, 'Todas ', el('span', { class: 'm cuenta', text: ent(total) })),
    ...tipos.map(([k, t, clase]) => el('button', { class: 'ley', disabled: !cuenta[k], 'aria-pressed': filtro === k ? 'true' : 'false', onclick: () => alElegir(k) },
      punto(clase), t + ' ', el('span', { class: 'm cuenta', text: ent(cuenta[k] || 0) }))));
  return [total ? barra : null, ley];
}

// ------------------------------------------------------------------ inicio
async function cargarInicio() {
  estado.datos = await api().inicio();
  $('#version').textContent = 'Versión ' + estado.datos.version;
  pintarMenu();  // el modo de este ordenador (descarga o consulta) cambia el menú
  if (estado.vista === 'inicio') pintar();
}

function vistaInicio() {
  const d = estado.datos;
  if (!d) return cargando('Leyendo lo descargado…');
  if (!d.configurado) {
    return el('div', { class: 'tarjeta pila' }, el('h2', { text: 'Aún no está configurado' }),
      el('div', { text: 'Elige la carpeta de datos y tus sociedades para empezar.' }),
      el('div', {}, el('button', { class: 'btn', onclick: () => ir('configurar', 'vista') }, 'Configurar Control SII')));
  }
  const iniciales = el('div', { class: 'iniciales', 'aria-hidden': 'true' }, ...'EFMAMJJASOND'.split('').map((x) => el('span', { text: x })));
  const explica = { ok: 'descargado', ultimo: 'último mes cerrado', falta: 'falta por descargar o cerrar', curso: 'mes en curso', futuro: 'aún no ha llegado', fuera: 'no está en el SII' };
  const filas = d.tiras.map((t) => el('div', { class: 'tira-fila' },
    el('span', { text: t.nombre }),
    el('div', { class: 'tira', role: 'img', 'aria-label': t.texto + ' ' + t.periodo },
      ...t.celdas.map((c) => el('span', { class: 'casilla ' + c.estado, title: c.periodo + ' · ' + explica[c.estado] }))),
    el('span', { class: 'nota' }, t.texto + ' ', el('span', { class: 'm', text: t.periodo }))));
  const leyenda = el('div', { class: 'leyenda' },
    ...[['ok', 'Descargado'], ['ultimo', 'Último mes cerrado'], ['falta', 'Falta'], ['curso', 'Mes en curso'], ['fuera', 'No está en el SII']]
      .map(([k, t]) => el('span', {}, el('span', { class: 'casilla ' + k }), t)));
  const periodos = el('section', { class: 'tarjeta pila', style: 'flex: 2 1 560px; min-width: 0' },
    el('div', { class: 'botones', style: 'justify-content: space-between' }, el('h2', { text: 'Periodos descargados' }),
      el('span', { class: 'nota' }, d.sociedades + ' sociedades · año ', el('span', { class: 'm', text: String(d.anio) }))),
    el('div', { class: 'nota', text: 'Cada casilla es un mes: si ya tienes descargado de Hacienda lo registrado en el SII ese mes. Pasa el ratón por una casilla para ver cuál es.' }),
    el('div', { class: 'tira-fila' }, el('span'), iniciales, el('span')), ...filas, leyenda);
  const u = d.ultima, eq = d.modo === 'consulta' ? d.equipo : null;
  const lateral = el('div', { class: 'col', style: 'flex: 1 1 260px' },
    el('div', { class: 'tarjeta' }, el('div', { class: 'etiqueta', text: 'Última descarga' }),
      el('div', { class: 'm', style: 'font-size: 20px; line-height: 28px; margin-top: 8px', text: u ? u.fecha : 'Ninguna todavía' }),
      u ? el('div', { style: 'margin-top: 4px; color: var(--texto-2)', text: u.error ? 'No se hizo: ' + u.error : u.resumen }) : null,
      eq ? el('div', { class: 'nota', style: 'margin-top: 4px', text: 'La hace ' + eq.quien }) : null,
      eq && d.dias_ultima >= 10 ? el('div', { class: 'nota', style: 'margin-top: 4px' }, punto('p-aviso'), 'Es de hace ' + d.dias_ultima + ' días') : null,
      el('button', { class: 'btn2', style: 'margin-top: 12px', onclick: () => ir('datos', 'vista') }, 'Ver los datos')),
    el('div', { class: 'tarjeta' }, el('div', { class: 'etiqueta', text: 'Descarga automática' }),
      el('div', { style: 'font-size: 16px; line-height: 24px; margin-top: 8px', text: d.programa }),
      eq ? el('div', { class: 'nota', style: 'margin-top: 4px', text: 'En el ordenador que descarga' })
        : d.aviso ? null : el('button', { class: 'btn2', style: 'margin-top: 12px', onclick: () => ir('programar', 'flujo') }, 'Cambiar')),
    eq ? el('div', { class: 'tarjeta nota', text: 'Este ordenador solo consulta: ves lo mismo que el resto del equipo. Descargar y comparar lo hace ' + eq.quien + '.' })
      : d.aviso ? el('div', { class: 'tarjeta pila' }, el('div', {}, punto('p-aviso'), d.aviso),
        el('div', { class: 'botones' }, el('button', { class: 'btn2', onclick: pasarAConsulta }, 'Pasar a solo consultar'),
          el('button', { class: 'btn2', onclick: () => ir('configurar', 'vista') }, 'Volver a configurar')))
      : el('button', { class: 'btn', onclick: () => { ir('descargar', 'vista'); empezarDescarga(); } }, estado.descarga.corriendo ? 'Ver la descarga en marcha' : 'Descargar lo pendiente'));
  // avisos: la carpeta del equipo no está, o hay una descarga en marcha (la de esta ventana, la de otro ordenador o la
  // automática de este)
  const avisos = [];
  if (d.error_equipo) avisos.push(el('div', { class: 'tarjeta' }, punto('p-mal'), d.error_equipo));
  const dd = estado.descarga;
  if (d.descargando && d.descargando.ventana) {  // la de esta ventana
    avisos.push(el('div', { class: 'tarjeta' }, puntoVivo(), dd.corriendo
      ? ['Descarga en marcha desde las ' + hhmm(dd.inicio) + ' · lleva ', cronometro(dd.inicio, '', 'cifra'), '. Lo que ves se pondrá al día al terminar.']
      : 'Descarga en marcha. Lo que ves se pondrá al día al terminar.'));
  } else if (d.descargando) avisos.push(el('div', { class: 'tarjeta' }, punto('p-curso'), (d.descargando.propia
    ? 'La descarga automática está en marcha en este ordenador desde las ' + d.descargando.desde
    : 'Descargando ahora: ' + d.descargando.quien + ', desde las ' + d.descargando.desde) + '. Lo que ves se pondrá al día al terminar.'));
  const fila = el('div', { class: 'fila' }, periodos, lateral);
  return avisos.length ? el('div', { class: 'pila' }, ...avisos, fila) : fila;
}

// el ordenador que descargaba antes, cuando otro ha tomado el relevo: pasa a consultar la misma carpeta
async function pasarAConsulta() {
  const r = await api().unirse_equipo(estado.datos.carpeta);
  if (!r.ok) { cs.aviso(r.mensaje); return; }
  cs.aviso('Este ordenador ya solo consulta: descarga ' + r.resumen.quien);
  estado.opciones = null; estado.socs = null; estado.dr = null; estado.df = null; estado.comp = null; estado.intra.r = null;
  await cargarInicio();
  pintar();
}

// ------------------------------------------------------------------ descarga
// el estado de una descarga: n sociedades, i la que va, avance de 0 a 1 (null mientras no se puede medir)
function descargaNueva(corriendo) {
  return { corriendo, n: 0, i: 0, hechas: 0, avance: null, filas: new Map(), orden: [], notas: [], html: '', ok: null,
    actual: null, espera: false, consolidando: false, inicio: Date.now(), fin: null };
}

// nifs: las sociedades a descargar; sin ellas, todas (el botón del Inicio descarga siempre todas)
async function empezarDescarga(nifs) {
  if (estado.descarga.corriendo) return;
  const r = await api().descargar(Array.isArray(nifs) ? nifs : null);
  if (!r.ok) { cs.aviso(r.mensaje); return; }
  estado.descarga = descargaNueva(true);
  pintar();
}

// ---- qué sociedades: todas o las que se marquen (de las del Inicio, en el orden de la configuración)
const sociedadesConf = () => (estado.datos && estado.datos.tiras) || [];
const marcadas = () => sociedadesConf().filter((t) => estado.elegir.marcadas.has(t.nif)).map((t) => t.nif);
const puedeDescargar = () => !estado.descarga.corriendo && (estado.elegir.modo === 'todas' || marcadas().length > 0);
function textoDescargar() {
  const d = estado.descarga;
  if (d.corriendo) return 'Descargando…';
  if (estado.elegir.modo === 'elegir') {
    const n = marcadas().length;
    return !n ? 'Marca alguna sociedad' : 'Descargar ' + n + (n === 1 ? ' sociedad' : ' sociedades');
  }
  return d.fin ? 'Volver a descargar' : 'Descargar ahora';
}
function actualizarElegir() {  // al marcar o desmarcar, sin repintar: la casilla no pierde el foco
  const b = $('#btn-descargar');
  if (b) { b.textContent = textoDescargar(); b.disabled = !puedeDescargar(); }
  const c = $('#cuenta-elegidas');
  if (c) c.textContent = marcadas().length + ' de ' + sociedadesConf().length + ' marcadas';
}

function elegirSociedades() {
  const e = estado.elegir, socs = sociedadesConf();
  const modo = (m) => { e.modo = m; pintar(); const b = $('.seg[data-modo="' + m + '"]'); if (b) b.focus(); };
  const seg = el('div', { class: 'segmentado', role: 'group', 'aria-label': 'Qué sociedades descargar' },
    el('button', { class: 'seg', 'data-modo': 'todas', 'aria-pressed': e.modo === 'todas' ? 'true' : 'false', onclick: () => modo('todas') },
      'Todas', el('span', { class: 'm cuenta', text: String(socs.length) })),
    el('button', { class: 'seg', 'data-modo': 'elegir', 'aria-pressed': e.modo === 'elegir' ? 'true' : 'false', onclick: () => modo('elegir') }, 'Elegir'));
  const partes = [el('div', { class: 'filtros' }, el('span', { class: 'rotulo', text: 'Sociedades' }), seg)];
  if (e.modo === 'elegir') {
    const casillas = socs.map((t) => el('input', { type: 'checkbox', checked: e.marcadas.has(t.nif), 'data-nif': t.nif,
      onchange: (ev) => { if (ev.target.checked) e.marcadas.add(t.nif); else e.marcadas.delete(t.nif); actualizarElegir(); } }));
    const todas = (si) => {
      for (const c of casillas) { c.checked = si; if (si) e.marcadas.add(c.dataset.nif); else e.marcadas.delete(c.dataset.nif); }
      actualizarElegir();
    };
    partes.push(el('div', { class: 'lista-elegir', role: 'group', 'aria-label': 'Sociedades que descargar' },
      ...socs.map((t, i) => el('label', { class: 'elegible' }, casillas[i], el('span', { class: 'corta', text: t.nombre }),
        el('span', { class: 'nota' }, t.texto, t.periodo ? el('span', { class: 'm', text: ' ' + t.periodo }) : null)))));
    partes.push(el('div', { class: 'botones', style: 'gap: 16px' },
      el('button', { class: 'enlace', onclick: () => todas(true) }, 'Marcar todas'),
      el('button', { class: 'enlace', onclick: () => todas(false) }, 'Ninguna'),
      el('span', { class: 'nota', id: 'cuenta-elegidas', text: marcadas().length + ' de ' + socs.length + ' marcadas' })));
  }
  return el('div', { class: 'pila-8', style: 'margin-bottom: 24px' }, ...partes);
}

// cada evento del motor llega contado por Python (api.Avance): 'ahora' (lo que hace la sociedad en curso), 'avance'
// (de 0 a 1, o null) y 'titulo' (el de la ventana, que pone Python)
cs.evento = (e) => {
  const d = estado.descarga;
  const t = e.tipo;
  if ('avance' in e) d.avance = e.avance;
  if (t === 'inicio') d.n = Number(e.sociedades || 0);
  else if (t === 'nota') d.notas.push(e.texto);
  else if (t === 'espera') { d.espera = true; d.notas.push(e.texto || 'Esperando a que estén los certificados'); }
  else if (t === 'sociedad') {
    d.actual = e.nif; d.i = Number(e.i || d.i + 1); d.n = Number(e.n || d.n); d.espera = false;
    if (!d.filas.has(e.nif)) d.orden.push(e.nif);
    d.filas.set(e.nif, { nombre: e.nombre || e.nif, estado: 'curso', paso: e.ahora || 'Empezando', facturas: '', tiempo: '', desde: Date.now() });
  } else if (t === 'fase' || t === 'paso') {
    const f = d.filas.get(d.actual);
    if (f) f.paso = e.ahora || [e.fase, e.periodo].filter(Boolean).join(' · ');
  } else if (t === 'fin_sociedad') {
    const f = d.filas.get(e.nif);
    if (f) {
      f.estado = e.estado; f.paso = ''; f.tiempo = duracion((Date.now() - f.desde) / 1000);
      f.facturas = ['OK', 'CON ERRORES'].includes(e.estado) ? (e.registros ?? '') : '';  // las que no se han bajado, sin cifra
    }
    d.hechas += 1;
  } else if (t === 'consolidado') d.consolidando = true;
  else if (t === 'fin_descarga') {
    d.corriendo = false; d.consolidando = false; d.html = e.html; d.ok = e.ok; d.fin = Date.now();
    for (const f of d.filas.values()) if (f.estado === 'curso') { f.estado = 'SIN TERMINAR'; f.paso = ''; }
    estado.socs = null; estado.dr = null; estado.est.r = null;  // lo descargado ha cambiado
    cs.aviso(e.ok ? 'Descarga terminada' : 'La descarga ha terminado con problemas: mira el resultado');
    cargarInicio();
  }
  if (estado.vista === 'descargar') pintar(); else marcaDescarga();
};

function vistaDescarga() {
  const d = estado.descarga;
  const actual = d.corriendo && d.actual ? d.filas.get(d.actual) : null;
  const cab = !d.corriendo ? (d.fin ? (d.ok === false ? 'Terminada con problemas' : 'Terminada') : 'Lista para empezar')
    : d.consolidando ? 'Creando el consolidado'
    : actual ? actual.nombre
    : d.espera ? 'Esperando a que estén los certificados' : 'Preparando la descarga';
  const va = d.corriendo && !d.consolidando ? d.i : d.hechas;  // la sociedad que va; al final, las hechas
  const cuenta = d.n && (va || !d.corriendo) ? va + ' de ' + d.n : '';
  // la barra: lo que dice Python mientras descarga; al final, las sociedades hechas. null: aún no se puede medir
  const parte = d.corriendo ? d.avance : (d.n ? d.hechas / d.n : null);
  const pct = parte === null || parte === undefined ? null : Math.round(Math.min(Math.max(parte, 0), 1) * 100);
  const barra = el('div', { class: 'barra-fondo', style: 'margin-top: 8px', role: 'progressbar', 'aria-label': 'Avance de la descarga',
    'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': pct === null ? null : String(pct) },
    d.corriendo && pct === null ? el('div', { class: 'barra indeterminada' })
      : el('div', { class: 'barra', style: 'transform: scaleX(' + (pct || 0) / 100 + ')' }));
  const paso = d.consolidando ? 'Junta las ' + d.n + ' sociedades en un solo Excel; puede tardar un poco' : actual ? actual.paso : '';
  const tiempo = d.corriendo ? cronometro(d.inicio, 'Lleva ') : d.fin ? el('span', { class: 'm', text: 'Ha tardado ' + duracion((d.fin - d.inicio) / 1000) }) : null;
  const prog = el('div', { style: 'flex: 1 1 320px; min-width: 0' },
    el('div', { class: 'botones', style: 'justify-content: space-between; font-size: 14px; color: var(--texto-2)' },
      el('span', { text: cab }), el('span', { class: 'm', text: cuenta })),
    barra,
    paso || tiempo ? el('div', { class: 'linea-paso' }, el('span', { class: 'corta', text: paso }), tiempo) : null);
  const arriba = el('div', { class: 'botones', style: 'gap: 24px; margin-bottom: 24px' },
    el('button', { class: 'btn', id: 'btn-descargar', disabled: !puedeDescargar(),
      onclick: () => empezarDescarga(estado.elegir.modo === 'elegir' ? marcadas() : null) }, textoDescargar()), prog);
  const partes = d.corriendo ? [arriba] : [elegirSociedades(), arriba];
  if (d.corriendo) partes.push(el('div', { class: 'nota', style: 'margin-bottom: 16px', text: 'Solo consulta: no se envía nada a Hacienda. Puedes moverte por el programa mientras descarga; no cierres la ventana.' }));
  if (d.orden.length) {
    partes.push(el('table', { class: 'tabla', style: 'margin-bottom: 24px' },
      el('thead', {}, el('tr', {}, ...['Sociedad', 'Estado', 'Ahora', 'Facturas', 'Tiempo'].map((h, i) => el('th', { text: h, style: i > 2 ? 'text-align: right' : '' })))),
      el('tbody', {}, ...d.orden.map((nif) => {
        const f = d.filas.get(nif);
        const enCurso = f.estado === 'curso' && d.corriendo;
        const [txt, clase] = f.estado === 'curso' ? ['Descargando', 'p-curso'] : (ESTADOS[f.estado] || [f.estado, 'p-gris']);
        return el('tr', {}, el('td', { text: f.nombre }),
          el('td', {}, el('span', { class: 'estado' }, enCurso ? puntoVivo() : punto(clase), txt)),
          el('td', { style: 'color: var(--texto-2)', text: f.paso }),
          el('td', { class: 'num', text: String(f.facturas) }),
          el('td', { class: 'num', style: 'color: var(--texto-2)' }, enCurso ? cronometro(f.desde) : f.tiempo));
      }))));
  }
  for (const nota of d.notas.slice(-5)) partes.push(el('div', { class: 'nota', style: 'margin-bottom: 8px', text: nota }));
  if (d.html) {
    partes.push(el('pre', { class: 'pagina' }, html(d.html)));
    partes.push(el('div', { class: 'botones', style: 'margin-top: 16px' },
      el('button', { class: 'btn2', onclick: () => ir('datos', 'vista') }, 'Ver los datos'),
      el('button', { class: 'btn2', onclick: () => ir('comparar', 'vista') }, 'Comparar con mi contabilidad')));
  }
  if (!d.corriendo && !d.fin && !d.orden.length) {
    partes.push(el('div', { class: 'tarjeta', text: 'Se descarga lo que falte de cada sociedad configurada: la primera vez de cada sociedad tarda unos minutos; después, solo los meses pendientes.' }));
  }
  return el('div', {}, ...partes);
}

// ------------------------------------------------------------------ datos descargados
async function opciones() {
  if (!estado.opciones) estado.opciones = await api().opciones_datos();
  return estado.opciones;
}

async function prepararDatos() {
  const o = await opciones();
  if (!o.ok) { cs.aviso(o.mensaje); return; }
  if (!estado.df) estado.df = { libro: 'emitidas', nif: '', por: 'periodo', desde: o.desde, hasta: o.hasta, busca: '' };
  if (!estado.dr) buscarDatos();
  else if (estado.vista === 'datos') pintar();
}

async function buscarDatos() {
  estado.dcargando = true; if (estado.vista === 'datos') pintar();
  const r = await api().facturas(estado.df, 500);
  estado.dcargando = false;
  if (!r.ok) { cs.aviso(r.mensaje); estado.dr = estado.dr || { ok: false }; }
  else estado.dr = r;
  if (estado.vista === 'datos') pintar();
}

async function exportarDatos() {
  estado.dexportando = true; pintar();
  const r = await api().exportar(estado.df, estado.ddesglose);
  estado.dexportando = false;
  if (!r.ok) cs.aviso(r.mensaje);
  else { estado.davisos = r.avisos || []; cs.aviso('Excel guardado y abierto: ' + ent(r.facturas) + ' facturas, con su hoja de procedencia'); }
  pintar();
}

function vistaDatos() {
  const o = estado.opciones, f = estado.df;
  if (!o || !f) return cargando('Preparando…');
  const cambia = (k, v, buscar = true) => { f[k] = v; if (buscar) buscarDatos(); else pintar(); };
  const seg = el('div', { class: 'segmentado', role: 'group', 'aria-label': 'Libro' },
    ...[['emitidas', 'Emitidas'], ['recibidas', 'Recibidas'], ['ambos', 'Las dos']].map(([k, t]) =>
      el('button', { class: 'seg', 'aria-pressed': f.libro === k ? 'true' : 'false', onclick: () => cambia('libro', k) }, t)));
  const soc = el('select', { class: 'campo', 'aria-label': 'Sociedad', style: 'width: 240px', onchange: (ev) => cambia('nif', ev.target.value) },
    el('option', { value: '', text: 'Todas las sociedades' }), ...o.sociedades.map((s) => el('option', { value: s.nif, text: s.nombre, selected: f.nif === s.nif })));
  const por = el('select', { class: 'campo', 'aria-label': 'Fecha por la que filtrar', style: 'width: 220px', onchange: (ev) => cambia('por', ev.target.value) },
    ...[['periodo', 'Por periodo de liquidación'], ['expedicion', 'Por fecha de expedición'], ['presentacion', 'Por registro en el SII']]
      .map(([k, t]) => el('option', { value: k, text: t, selected: f.por === k })));
  const enter = (ev) => { if (ev.key === 'Enter') buscarDatos(); };
  const desde = campo({ value: f.desde, class: 'campo m', style: 'width: 120px', 'aria-label': 'Desde', title: 'Un mes (2026/01), un día (15/01/2026) o un año', oninput: (ev) => { f.desde = ev.target.value; }, onkeydown: enter });
  const hasta = campo({ value: f.hasta, class: 'campo m', style: 'width: 120px', 'aria-label': 'Hasta', oninput: (ev) => { f.hasta = ev.target.value; }, onkeydown: enter });
  const busca = campo({ value: f.busca, type: 'search', placeholder: 'Factura, NIF o nombre', style: 'flex: 1 1 200px; width: auto', 'aria-label': 'Buscar', oninput: (ev) => { f.busca = ev.target.value; }, onkeydown: enter });
  const filtros = el('div', { class: 'filtros' }, seg, soc, por,
    el('label', { class: 'rotulo' }, 'Desde', desde), el('label', { class: 'rotulo' }, 'Hasta', hasta), busca,
    el('button', { class: 'btn2', onclick: buscarDatos }, 'Buscar'));
  const partes = [filtros];
  const r = estado.dr;
  if (estado.dcargando && !r) partes.push(cargando('Leyendo las facturas descargadas…'));
  if (r && r.ok) {
    const ambos = f.libro === 'ambos', todas = !f.nif;
    // cada cifra con su etiqueta encima, como las de Estadísticas pero sin tarjeta: se leen de un vistazo
    const cifra = (etiqueta, valor, debajo) => el('div', { class: 'cifra-datos' },
      el('span', { class: 'etiqueta', text: etiqueta }), el('span', { class: 'm cifra-valor', text: valor }), debajo || null);
    const anuladas = r.anuladas === 1 ? '1 anulada, que no suma' : r.anuladas + ' anuladas, que no suman';
    const resumen = el('div', { class: 'resumen-cifras', 'aria-live': 'polite' },
      cifra('Facturas', ent(r.total), r.anuladas ? el('span', { class: 'nota', text: anuladas }) : null),
      cifra('Base imponible', eur(r.suma.base)), cifra('IVA', eur(r.suma.cuota)), cifra('Total', eur(r.suma.total)),
      estado.dcargando ? el('span', { class: 'nota', style: 'align-self: center', text: 'Actualizando…' }) : null);
    // exportar va arriba, junto al resumen: con muchas facturas, debajo de la tabla no se llega a ver
    const exportar = el('div', { class: 'botones', style: 'margin-left: auto' },
      el('label', { class: 'casilla-texto' }, el('input', { type: 'checkbox', checked: estado.ddesglose, onchange: (ev) => { estado.ddesglose = ev.target.checked; } }), 'Con el desglose por tipo de IVA'),
      el('button', { class: 'btn', disabled: estado.dexportando || !r.total, onclick: exportarDatos }, estado.dexportando ? 'Preparando el Excel…' : 'Exportar a Excel'));
    const lleva = 'una hoja de procedencia: qué se pidió, de qué descarga sale y qué puede faltar.';
    partes.push(el('div', { class: 'pila-8' }, el('div', { class: 'barra-datos' }, resumen, exportar),
      el('div', { class: 'nota', text: r.total > r.filas.length
        ? 'Se ven las ' + r.filas.length + ' primeras; el Excel lleva todas, con ' + lleva : 'El Excel lleva ' + lleva }),
      ...estado.davisos.map((a) => el('div', { class: 'nota' }, punto('p-aviso'), a))));
    if (r.filas.length) {
      const cab = [...(ambos ? ['Libro'] : []), 'Fecha', 'Factura', f.libro === 'emitidas' ? 'Cliente' : f.libro === 'recibidas' ? 'Proveedor' : 'Cliente o proveedor', ...(todas ? ['Sociedad'] : []), 'Base', 'IVA', 'Total', 'SII'];
      const derecha = new Set(['Base', 'IVA', 'Total']);
      partes.push(el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
        el('thead', {}, el('tr', {}, ...cab.map((h) => el('th', { text: h, style: derecha.has(h) ? 'text-align: right' : '' })))),
        el('tbody', {}, ...r.filas.map((x) => el('tr', {},
          ...(ambos ? [el('td', { text: x.libro })] : []),
          el('td', { class: 'm', style: 'color: var(--texto-2)', text: x.fecha }),
          el('td', { class: 'm', text: x.num }),
          el('td', {}, el('div', { text: x.nombre }), el('div', { class: 'm nota', text: x.nif })),
          ...(todas ? [el('td', { style: 'color: var(--texto-2)', text: x.sociedad })] : []),
          el('td', { class: 'num', text: eur(x.base) }), el('td', { class: 'num', style: 'color: var(--texto-2)', text: eur(x.cuota) }),
          el('td', { class: 'num', style: 'font-weight: 500', text: eur(x.total) }),
          el('td', {}, el('span', { class: 'estado' }, punto(x.clase), x.estado))))))));
    } else {
      partes.push(el('div', { class: 'tarjeta', text: 'Ninguna factura con esos filtros.' }));
    }
  }
  return el('div', { class: 'pila' }, ...partes);
}

// ------------------------------------------------------------------ estadísticas (según el SII)
async function prepararEst() {
  const o = await opciones();
  if (!o.ok) { cs.aviso(o.mensaje); return; }
  if (!estado.est.f) estado.est.f = { nif: '', desde: o.desde, hasta: o.hasta };
  if (!estado.est.r) cargarEst();
  else if (estado.vista === 'estadisticas') pintar();
}

async function cargarEst() {
  const e = estado.est;
  e.cargando = true; if (estado.vista === 'estadisticas') pintar();
  const r = await api().estadisticas(e.f);
  e.cargando = false;
  if (!r.ok) cs.aviso(r.mensaje); else e.r = r;
  if (estado.vista === 'estadisticas') pintar();
}

const pct = (x) => (x === null || x === undefined ? '–' : new Intl.NumberFormat('es-ES', { maximumFractionDigits: 1 }).format(x) + ' %');
const compacto = new Intl.NumberFormat('es-ES', { notation: 'compact', maximumFractionDigits: 1 });
const NS = 'http://www.w3.org/2000/svg';
function svgEl(tag, props) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(props || {})) n.setAttribute(k, v);
  return n;
}
function svgTexto(x, y, texto, ancla, clase) {
  const t = svgEl('text', { x, y, 'text-anchor': ancla, class: clase }); t.textContent = texto; return t;
}
function pasoBonito(bruto) {
  const e = Math.pow(10, Math.floor(Math.log10(bruto))), f = bruto / e;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * e;
}
// columna con 4 px redondeados en el extremo del dato y recta en la base
function columna(x, w, yv, y0, clase) {
  const h = Math.abs(y0 - yv), r = Math.min(4, w / 2, h);
  if (h < 0.5) return svgEl('path', { d: '', class: clase });
  const s = yv < y0 ? 1 : -1;
  const d = `M${x},${y0}V${yv + s * r}Q${x},${yv} ${x + r},${yv}H${x + w - r}Q${x + w},${yv} ${x + w},${yv + s * r}V${y0}Z`;
  return svgEl('path', { d, class: clase });
}

// barra fina dividida en partes ([n, texto, clase]); los nombres y cifras van en la lista de al lado
function segmentos(partes) {
  const total = partes.reduce((a, [n]) => a + n, 0);
  const b = el('div', { class: 'seg-barra', role: 'img',
    'aria-label': partes.map(([n, t]) => t + ': ' + ent(n)).join(', ') });
  for (const [n, t, clase] of partes) if (n > 0) b.append(el('i', { class: clase, style: 'flex: ' + n, title: t + ': ' + ent(n) + ' (' + pct(n * 100 / total) + ')' }));
  return b;
}
function listaPartes(partes) {
  const total = partes.reduce((a, [n]) => a + n, 0);
  return el('div', { class: 'lista-partes' }, ...partes.map(([n, t, clase]) => el('div', {}, punto(clase), el('span', { text: t }),
    el('span', { class: 'm cifra-parte', text: ent(n) + (total ? ' · ' + pct(n * 100 / total) : '') }))));
}

function kpi(etiqueta, valor, detalle) {
  return el('div', { class: 'kpi' }, el('div', { class: 'etiqueta', text: etiqueta }), el('div', { class: 'kpi-valor', text: valor }),
    detalle ? el('div', { class: 'nota', text: detalle }) : null);
}

function vistaEst() {
  const o = estado.opciones, e = estado.est, f = e.f;
  if (!o || !f) return cargando('Preparando…');
  const enter = (ev) => { if (ev.key === 'Enter') cargarEst(); };
  const soc = el('select', { class: 'campo', 'aria-label': 'Sociedad', style: 'width: 240px', onchange: (ev) => { f.nif = ev.target.value; cargarEst(); } },
    el('option', { value: '', text: 'Todas las sociedades' }), ...o.sociedades.map((s) => el('option', { value: s.nif, text: s.nombre, selected: f.nif === s.nif })));
  const desde = campo({ value: f.desde, class: 'campo m', style: 'width: 120px', 'aria-label': 'Desde', title: 'Un mes (2026/01) o un año', oninput: (ev) => { f.desde = ev.target.value; }, onkeydown: enter });
  const hasta = campo({ value: f.hasta, class: 'campo m', style: 'width: 120px', 'aria-label': 'Hasta', oninput: (ev) => { f.hasta = ev.target.value; }, onkeydown: enter });
  const partes = [el('div', { class: 'filtros' }, soc, el('label', { class: 'rotulo' }, 'Desde', desde), el('label', { class: 'rotulo' }, 'Hasta', hasta),
    el('button', { class: 'btn2', onclick: cargarEst }, 'Ver'),
    el('span', { class: 'nota', text: 'Por periodo de liquidación del SII. Las anuladas no cuentan.' }))];
  const r = e.r;
  if (!r) { if (e.cargando) partes.push(cargando('Calculando…')); return el('div', { class: 'pila' }, ...partes); }
  const todas = !f.nif;
  if (!r.facturas.emitidas && !r.facturas.recibidas) {
    partes.push(el('div', { class: 'tarjeta', text: 'Ninguna factura en el SII con esos filtros.' }));
    return el('div', { class: 'pila' }, ...partes);
  }
  partes.push(el('div', { class: 'pila' + (e.cargando ? ' recargando' : '') }, kpisEst(r), tarjetaIva(r, todas), tarjetaPlazos(r, todas),
    el('div', { class: 'dos-col' }, tarjetaRanking('Clientes principales', r.contrapartes.clientes),
      tarjetaRanking('Proveedores principales', r.contrapartes.proveedores)),
    tarjetaEstado(r)));
  return el('div', { class: 'pila' }, ...partes);
}

function kpisEst(r) {
  const t = r.iva.total, pe = r.plazos.emitidas, pr = r.plazos.recibidas;
  return el('div', { class: 'kpis' },
    kpi('Resultado del IVA', eur(t.resultado), 'Devengado ' + eur(t.devengado) + ' · deducible ' + eur(t.deducible)),
    kpi('Emitidas en plazo', pct(pe.pct_en_plazo), ent(pe.en_plazo) + ' de ' + ent(pe.facturas - pe.sin_fecha)),
    kpi('Recibidas en plazo', pct(pr.pct_en_plazo), ent(pr.en_plazo) + ' de ' + ent(pr.facturas - pr.sin_fecha)),
    kpi('Posible sanción por retraso', eur(r.plazos.sancion.total), 'Orientativa, sin reducciones'));
}

// ---- IVA según el SII
const COLS_IVA = [['repercutido', 'Repercutido'], ['recargo', 'Recargo'], ['autoliquidado', 'Autoliquidado'], ['devengado', 'Devengado'],
  ['deducible', 'Deducible'], ['resultado', 'Resultado']];
function filaIva(etiqueta, m, total, cols) {
  return el('tr', { class: total ? 'fila-total' : '' }, el('td', { class: 'm', text: etiqueta }),
    ...cols.map(([k]) => el('td', { class: 'num', style: k === 'resultado' ? 'font-weight: 500' : (k === 'devengado' || k === 'deducible' ? '' : 'color: var(--texto-2)'), text: eur(m[k]) })));
}

function tarjetaIva(r, todas) {
  const iva = r.iva;
  // recargo y autoliquidado solo si alguna vez los hay en el periodo
  const cols = COLS_IVA.filter(([k]) => !['recargo', 'autoliquidado'].includes(k) || iva.meses.some((m) => Math.abs(m[k]) > 0.005));
  const ley = el('div', { class: 'leyenda' }, el('span', {}, el('i', { class: 'muestra b-devengado' }), 'Devengado'),
    el('span', {}, el('i', { class: 'muestra b-deducible' }), 'Deducible'));
  const partes = [el('div', { class: 'cab-tarjeta' }, el('h2', { text: 'IVA según el SII' }), ley),
    el('p', { class: 'nota', text: 'Devengado: repercutido, recargo de equivalencia e IVA autoliquidado (inversión del sujeto pasivo e intracomunitarias). Deducible: la cuota deducible registrada. Sirve para cuadrar con el 303 o el 322.' }),
    graficoIva(iva.grafico),
    el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
      el('thead', {}, el('tr', {}, el('th', { text: 'Periodo' }), ...cols.map(([, t]) => el('th', { text: t, style: 'text-align: right' })))),
      el('tbody', {}, ...iva.meses.map((m) => filaIva(m.periodo, m, false, cols)), filaIva('Total', iva.total, true, cols))))];
  if (todas && iva.sociedades.length > 1) {
    partes.push(el('h3', { text: 'Por sociedad' }), el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
      el('thead', {}, el('tr', {}, ...['Sociedad', 'Devengado', 'Deducible', 'Resultado'].map((h, i) => el('th', { text: h, style: i ? 'text-align: right' : '' })))),
      el('tbody', {}, ...iva.sociedades.map((s) => el('tr', {}, el('td', { text: s.nombre }), el('td', { class: 'num', text: eur(s.devengado) }),
        el('td', { class: 'num', text: eur(s.deducible) }), el('td', { class: 'num', style: 'font-weight: 500', text: eur(s.resultado) })))))));
  }
  return el('section', { class: 'tarjeta pila', 'aria-label': 'IVA según el SII' }, ...partes);
}

// columnas finas por mes (o trimestre o año): devengado y deducible; detalle al pasar el ratón o con el teclado
function graficoIva(g) {
  const W = 960, H = 248, IZQ = 72, DER = 8, ARR = 12, ABAJO = 32;
  const pts = g.puntos, caja = el('div', { class: 'grafico' });
  if (!pts.length) return caja;
  const vals = pts.flatMap((p) => [p.devengado, p.deducible]);
  let max = Math.max(0, ...vals), min = Math.min(0, ...vals);
  const paso = pasoBonito((max - min) / 4 || 1);
  max = Math.ceil(max / paso) * paso; min = Math.floor(min / paso) * paso;
  if (max === min) max = min + paso;
  const alto = H - ARR - ABAJO, ancho = W - IZQ - DER, banda = ancho / pts.length;
  const y = (v) => ARR + (max - v) / (max - min) * alto;
  const grueso = Math.max(4, Math.min(24, (banda - 16) / 2));
  const s = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'svg-grafico', role: 'group', 'aria-label': 'Devengado y deducible por ' + g.unidad });
  for (let v = min; v <= max + paso / 2; v += paso) {
    s.append(svgEl('line', { x1: IZQ, x2: W - DER, y1: y(v), y2: y(v), class: Math.abs(v) < paso / 1e6 ? 'eje' : 'rejilla' }));
    s.append(svgTexto(IZQ - 10, y(v) + 4, compacto.format(Math.abs(v) < paso / 1e6 ? 0 : v), 'end', 'tick'));
  }
  const info = el('div', { class: 'info-grafico', 'aria-hidden': 'true' });
  const ocultar = () => info.classList.remove('visible');
  pts.forEach((p, i) => {
    const x0 = IZQ + i * banda + banda / 2;
    const grupo = svgEl('g', { class: 'grupo-barras', tabindex: '0',
      'aria-label': p.etiqueta + ': devengado ' + eur(p.devengado) + ', deducible ' + eur(p.deducible) + ', resultado ' + eur(p.resultado) });
    grupo.append(svgEl('rect', { x: IZQ + i * banda, y: ARR, width: banda, height: alto + ABAJO - 4, class: 'zona' }),
      columna(x0 - grueso - 1, grueso, y(p.devengado), y(0), 'b-devengado'), columna(x0 + 1, grueso, y(p.deducible), y(0), 'b-deducible'),
      svgTexto(x0, H - 10, p.etiqueta, 'middle', 'eje-x'));
    const mostrar = () => {
      const fila = (clase, valor, texto) => el('div', { class: 'info-fila' }, clase ? el('i', { class: 'clave-linea ' + clase }) : null,
        el('strong', { text: eur(valor) }), el('span', { text: texto }));
      info.replaceChildren(el('div', { class: 'info-titulo m', text: p.periodo }), fila('b-devengado', p.devengado, 'Devengado'),
        fila('b-deducible', p.deducible, 'Deducible'), fila(null, p.resultado, 'Resultado'));
      const px = caja.clientWidth * x0 / W;
      info.style.left = Math.max(0, Math.min(caja.clientWidth - 220, px + 16)) + 'px';
      info.classList.add('visible');
    };
    grupo.addEventListener('pointerenter', mostrar); grupo.addEventListener('focus', mostrar);
    grupo.addEventListener('pointerleave', ocultar); grupo.addEventListener('blur', ocultar);
    s.append(grupo);
  });
  caja.append(s, info);
  return caja;
}

// ---- plazos de envío
function tarjetaPlazos(r, todas) {
  const p = r.plazos;
  const partes = (x) => [[x.en_plazo, 'En plazo', 'p-ok'], [x.fuera, 'Fuera de plazo', 'p-mal'], [x.sin_fecha, 'Sin fecha de registro', 'p-espera']];
  const libro = (titulo, x) => el('div', { class: 'pila-8' },
    el('div', { class: 'cab-tarjeta' }, el('strong', { text: titulo }), el('span', { class: 'm', text: pct(x.pct_en_plazo) + ' en plazo' })),
    segmentos(partes(x)), listaPartes(partes(x).filter(([n], i) => n || i < 2)),
    x.fuera ? el('div', { class: 'nota', text: 'Importe de las de fuera de plazo: ' + eur(x.importe_fuera) }) : null);
  const bloques = [el('h2', { text: 'Plazos de envío' }),
    el('p', { class: 'nota', text: 'Emitidas: 4 días hábiles desde la expedición. Recibidas: 4 desde el registro contable y antes del día 16 del mes siguiente. En 2017 eran 8 días.' }),
    el('div', { class: 'dos-col' }, libro('Emitidas', p.emitidas), libro('Recibidas', p.recibidas))];
  if (todas && p.sociedades.length > 1) {
    bloques.push(el('h3', { text: 'Por sociedad' }), el('div', { class: 'lista-soc' }, ...p.sociedades.map((s) => el('div', { class: 'fila-soc' },
      el('span', { class: 'rank-nombre', text: s.nombre }), segmentos([[s.facturas - s.fuera, 'En plazo', 'p-ok'], [s.fuera, 'Fuera de plazo', 'p-mal']]),
      el('span', { class: 'm cifra-parte', text: pct(s.pct_en_plazo) }), el('span', { class: 'nota', text: ent(s.fuera) + ' fuera' })))));
  }
  if (p.meses.length > 1 && p.meses.some((m) => m.emitidas[1] || m.recibidas[1])) {
    const celda = (n, total) => el('td', { class: 'num', style: n ? '' : 'color: var(--texto-3)', text: n ? ent(n) + ' de ' + ent(total) : '–' });
    bloques.push(el('h3', { text: 'Fuera de plazo por mes' }), el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
      el('thead', {}, el('tr', {}, ...['Periodo', 'Emitidas', 'Recibidas'].map((h, i) => el('th', { text: h, style: i ? 'text-align: right' : '' })))),
      el('tbody', {}, ...p.meses.map((m) => el('tr', {}, el('td', { class: 'm', text: m.periodo }), celda(m.emitidas[1], m.emitidas[0]),
        celda(m.recibidas[1], m.recibidas[0])))))));
  }
  if (p.sancion.trimestres.length) {
    bloques.push(el('h3', { text: 'Posible sanción por retraso: ' + eur(p.sancion.total) }),
      el('p', { class: 'nota', text: 'Art. 200.3 de la Ley General Tributaria: un 0,5 % del importe de cada factura llevada tarde al SII, con un mínimo de 300 € y un máximo de 6.000 € por trimestre y sociedad. Es orientativa: sin reducciones ni lo que Hacienda pueda considerar.' }),
      el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
        el('thead', {}, el('tr', {}, ...['Sociedad', 'Trimestres con retraso', 'Facturas', 'Importe', 'Sanción'].map((h, i) => el('th', { text: h, style: i > 1 ? 'text-align: right' : '' })))),
        el('tbody', {}, ...p.sancion.sociedades.map((t) => el('tr', {}, el('td', { text: t.sociedad }),
          el('td', { class: 'm', style: 'color: var(--texto-2)', text: t.trimestres.join(' · ') }),
          el('td', { class: 'num', text: ent(t.facturas) }), el('td', { class: 'num', text: eur(t.importe) }),
          el('td', { class: 'num', style: 'font-weight: 500', text: eur(t.sancion) })))))));
  }
  if (p.peores.length) {
    bloques.push(el('h3', { text: 'Las que más tarde llegaron al SII' }), el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
      el('thead', {}, el('tr', {}, ...['Factura', 'Contraparte', ...(todas ? ['Sociedad'] : []), 'Fecha', 'En el SII', 'Días hábiles', 'Total'].map((h) =>
        el('th', { text: h, style: h === 'Días hábiles' || h === 'Total' ? 'text-align: right' : '' })))),
      el('tbody', {}, ...p.peores.map((x) => el('tr', {},
        el('td', {}, el('div', { class: 'm', text: x.num }), el('div', { class: 'nota', text: x.libro })),
        el('td', { text: x.nombre }), ...(todas ? [el('td', { style: 'color: var(--texto-2)', text: x.sociedad })] : []),
        el('td', { class: 'm', style: 'color: var(--texto-2)', text: x.fecha }), el('td', { class: 'm', text: x.presentacion }),
        el('td', { class: 'num', title: x.motivo, text: x.dias === null ? 'tras el día 15' : ent(x.dias) }),
        el('td', { class: 'num', text: eur(x.total) })))))));
  }
  return el('section', { class: 'tarjeta pila', 'aria-label': 'Plazos de envío' }, ...bloques);
}

// ---- clientes y proveedores: barras ordenadas, de un solo color
function tarjetaRanking(titulo, rk) {
  const max = Math.max(0, ...rk.filas.map((x) => x.base));
  const filas = rk.filas.map((x) => el('div', { class: 'rank', title: (x.pct !== null ? pct(x.pct) + ' de la base · ' : '') + ent(x.facturas) + ' facturas' },
    el('div', { class: 'rank-nombre' }, el('span', { class: 'corta', text: x.nombre }), x.grupo ? el('span', { class: 'chip', text: 'grupo' }) : null),
    el('div', { class: 'rank-barra' }, el('i', { style: 'width: ' + (max > 0 && x.base > 0 ? Math.max(1, x.base / max * 100) : 0) + '%' })),
    el('div', { class: 'rank-cifra m', text: eur(x.base) })));
  return el('section', { class: 'tarjeta pila', 'aria-label': titulo }, el('div', {}, el('h2', { text: titulo }),
    el('div', { class: 'nota', text: ent(rk.contrapartes) + ' en total · base ' + eur(rk.total) + ' · por base imponible' })),
    filas.length ? el('div', { class: 'lista-rank' }, ...filas) : el('div', { class: 'nota', text: 'Ninguna factura.' }));
}

// ---- estado en la AEAT y cuadre
const CLASE_ESTADO = { correcta: 'p-ok', aceptadaconerrores: 'p-aviso', anulada: 'p-gris', otras: 'p-espera' };
const CLASE_CUADRE = { 'Contrastada': 'p-ok', 'Parcialmente contrastada': 'p-aviso', 'No contrastada': 'p-mal',
  'En proceso de contraste': 'p-curso', 'No contrastable': 'p-gris', 'Sin dato': 'p-espera' };
function tarjetaEstado(r) {
  const est = r.estado;
  const bloque = (titulo, partes) => el('div', { class: 'pila-8' }, el('strong', { text: titulo }), segmentos(partes), listaPartes(partes));
  const estados = (xs) => xs.map((x) => [x.facturas, x.estado, CLASE_ESTADO[x.clave] || 'p-espera']);
  const cuadres = (xs) => xs.map((x) => [x.facturas, x.cuadre, CLASE_CUADRE[x.cuadre] || 'p-espera']);
  return el('section', { class: 'tarjeta pila', 'aria-label': 'Estado en la AEAT y cuadre' }, el('h2', { text: 'Estado en la AEAT y cuadre' }),
    el('p', { class: 'nota', text: 'El cuadre lo hace la AEAT: «contrastada» quiere decir que el cliente o el proveedor también la ha declarado igual en el SII.' }),
    el('div', { class: 'dos-col' }, bloque('Emitidas', estados(est.emitidas)), bloque('Recibidas', estados(est.recibidas))),
    el('div', { class: 'dos-col' }, bloque('Emitidas · cuadre con los clientes', cuadres(est.cuadre.emitidas)),
      bloque('Recibidas · cuadre con los proveedores', cuadres(est.cuadre.recibidas))));
}

// ------------------------------------------------------------------ cruce intragrupo
async function prepararIntra() {
  const o = await opciones();
  if (o.ok && !estado.intra.desde) { estado.intra.desde = o.desde; estado.intra.hasta = o.hasta; }
  if (estado.vista === 'intragrupo') pintar();
}

async function cruzarIntra() {
  const i = estado.intra;
  i.cargando = true; pintar();
  const r = await api().intragrupo(i.desde, i.hasta);
  i.cargando = false;
  if (!r.ok) cs.aviso(r.mensaje); else { i.r = r; i.filtro = 'todas'; i.todas = false; }
  pintar();
}

function vistaIntra() {
  const i = estado.intra;
  const enter = (ev) => { if (ev.key === 'Enter') cruzarIntra(); };
  const form = el('div', { class: 'tarjeta filtros' },
    el('label', { class: 'rotulo' }, 'Desde', campo({ value: i.desde, class: 'campo m', style: 'width: 120px', oninput: (ev) => { i.desde = ev.target.value; }, onkeydown: enter })),
    el('label', { class: 'rotulo' }, 'Hasta', campo({ value: i.hasta, class: 'campo m', style: 'width: 120px', oninput: (ev) => { i.hasta = ev.target.value; }, onkeydown: enter })),
    el('button', { class: 'btn', disabled: i.cargando, onclick: cruzarIntra }, i.cargando ? 'Cruzando…' : 'Cruzar'),
    el('span', { class: 'nota', text: 'Por fecha de expedición. Usa lo ya descargado: no consulta a Hacienda.' }));
  const partes = [form];
  const r = i.r;
  if (i.cargando && !r) partes.push(cargando('Emparejando las facturas entre sociedades del grupo…'));
  if (r && r.total === 0) partes.push(el('div', { class: 'tarjeta', text: 'No hay facturas entre sociedades del grupo en esas fechas.' }));
  if (r && r.total) {
    const revisar = r.total - r.cuenta['Cuadra'];
    const tipos = TIPOS_INTRA.map(([k, c]) => [k, k, c]);
    partes.push(el('section', { class: 'tarjeta pila' },
      el('div', { class: 'botones', style: 'align-items: baseline' },
        el('h2', { class: 'grande' }, el('span', { class: 'm', text: ent(revisar) }), revisar === 1 ? ' factura para revisar' : ' facturas para revisar'),
        el('span', { style: 'color: var(--texto-2)' }, 'de ', el('span', { class: 'm', text: ent(r.total) }), ' intragrupo · ', el('span', { class: 'm', text: ent(r.cuenta['Cuadra']) }), ' cuadran')),
      ...barraYLeyenda(tipos, r.cuenta, i.filtro, (k) => { i.filtro = k; pintar(); }),
      r.ruta ? el('div', {}, el('button', { class: 'btn2', onclick: () => api().abrir(r.ruta) }, 'Abrir el Excel')) : null));
    for (const a of r.avisos || []) partes.push(el('div', { class: 'nota' }, punto('p-aviso'), a));
    const pares = r.parejas.filter((p) => Math.abs(p.dif_base) > 0.02 || p.diferencias || p.solo_e || p.solo_r);
    if (pares.length) {
      const vistos = i.todas ? pares : pares.slice(0, 8);
      partes.push(el('h2', { text: 'Parejas de sociedades con diferencias' }));
      partes.push(el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
        el('thead', {}, el('tr', {}, ...['Emisor', 'Receptor', 'Emitidas', 'Recibidas', 'Diferencia base', 'Diferencia cuota', 'Para revisar'].map((h, j) => el('th', { text: h, style: j > 1 ? 'text-align: right' : '' })))),
        el('tbody', {}, ...vistos.map((p) => el('tr', {}, el('td', { text: p.emisor }), el('td', { text: p.receptor }),
          el('td', { class: 'num', text: ent(p.emitidas) }), el('td', { class: 'num', text: ent(p.recibidas) }),
          el('td', { class: 'num', text: eur(p.dif_base) }), el('td', { class: 'num', text: eur(p.dif_cuota) }),
          el('td', { class: 'num', text: ent(p.diferencias + p.solo_e + p.solo_r) })))))));
      if (pares.length > 8) partes.push(el('div', {}, el('button', { class: 'btn2', onclick: () => { i.todas = !i.todas; pintar(); } }, i.todas ? 'Ver solo las 8 primeras' : 'Ver las ' + pares.length)));
    }
    const filas = r.revisar.filter((x) => i.filtro === 'todas' || x.resultado === i.filtro);
    if (filas.length) {
      const clase = Object.fromEntries(TIPOS_INTRA);
      partes.push(el('h2', { text: 'Facturas para revisar' }));
      partes.push(el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
        el('thead', {}, el('tr', {}, ...['Resultado', 'Emisor → receptor', 'Nº emitida', 'Nº recibida', 'Expedición', 'Diferencia', 'Qué pasa'].map((h) => el('th', { text: h, style: h === 'Diferencia' ? 'text-align: right' : '' })))),
        el('tbody', {}, ...filas.slice(0, 500).map((x) => el('tr', {},
          el('td', {}, el('span', { class: 'estado' }, punto(clase[x.resultado] || 'p-gris'), x.resultado)),
          el('td', {}, el('div', { text: x.emisor }), el('div', { class: 'nota', text: '→ ' + x.receptor })),
          el('td', { class: 'm', text: x.num_e || '' }), el('td', { class: 'm', text: x.num_r || '' }),
          el('td', { class: 'm', style: 'color: var(--texto-2)', text: x.fecha_e || x.fecha_r || '' }),
          el('td', { class: 'num', text: eur(x.dif) }), el('td', { style: 'max-width: 420px', text: x.que })))))));
      if (filas.length > 500) partes.push(el('div', { class: 'nota', text: 'Se ven las 500 primeras; el Excel las lleva todas.' }));
    }
  }
  return el('div', { class: 'pila' }, ...partes);
}

// ------------------------------------------------------------------ comparación con la contabilidad
async function cargarComparacion() {
  estado.comp = await api().comparacion();
  if (estado.vista === 'comparar') pintar();
}

function vistaComparar() {
  const c = estado.comp;
  if (!c) return cargando('Leyendo la última comparación…');
  const comparar = consulta() ? null : el('button', { class: 'btn', onclick: () => ir('comparar', 'flujo') }, c.hay ? 'Comparar de nuevo' : 'Comparar ahora');
  if (!c.hay && consulta()) {
    return el('div', { class: 'tarjeta pila' }, el('h2', { text: 'Aún no hay ninguna comparación' }),
      el('div', { style: 'max-width: 720px', text: 'La hace ' + estado.datos.equipo.quien + ' después de cada descarga, si tiene los libros de IVA en «2. Libros contables». Cuando la haga, la verás aquí.' }));
  }
  if (!c.hay) {
    return el('div', { class: 'tarjeta pila' }, el('h2', { text: 'Aún no has comparado con tu contabilidad' }),
      el('div', { style: 'max-width: 720px', text: 'Exporta de tu programa contable el libro de IVA (Excel o CSV) de emitidas y de recibidas y déjalo en la carpeta «2. Libros contables», dentro de la carpeta de cada sociedad (o en la raíz si trae todas). La primera vez te preguntará qué columna es cada dato.' }),
      el('div', { class: 'botones' }, comparar, el('button', { class: 'btn2', onclick: () => ir('carpeta', 'accion') }, 'Abrir la carpeta')));
  }
  const t = c.totales || {};
  const cuenta = Object.fromEntries(TIPOS_COMP.map(([k]) => [k, t[k] || 0]));
  const revisar = TIPOS_COMP.reduce((a, [k]) => a + cuenta[k], 0);
  const partes = [el('section', { class: 'tarjeta pila' },
    el('div', { class: 'botones', style: 'align-items: baseline' },
      el('h2', { class: 'grande' }, el('span', { class: 'm', text: ent(revisar) }), revisar === 1 ? ' factura para revisar' : ' facturas para revisar'),
      el('span', { style: 'color: var(--texto-2)' }, 'de ', el('span', { class: 'm', text: ent(t.facturas || 0) }), ' comparadas · ', el('span', { class: 'm', text: ent(t.ok || 0) }), ' correctas · comparación del ', el('span', { class: 'm', text: c.fecha }))),
    ...barraYLeyenda(TIPOS_COMP, cuenta, estado.compFiltro, (k) => { estado.compFiltro = k; pintar(); }),
    el('div', { class: 'botones' }, c.excel ? el('button', { class: 'btn2', onclick: async () => { if (!(await api().abrir(c.excel))) cs.aviso('No encuentro el informe: puede que lo hayas movido'); } }, 'Abrir el informe') : null, comparar))];
  const filas = (c.incidencias || []).filter((x) => estado.compFiltro === 'todas' || x.tipo === estado.compFiltro);
  const info = Object.fromEntries(TIPOS_COMP.map(([k, txt, cl]) => [k, [txt, cl]]));
  if (filas.length) {
    partes.push(el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
      el('thead', {}, el('tr', {}, ...['Qué', 'Sociedad', 'Libro', 'Factura', 'Fecha', 'Contraparte', 'Importe', 'Detalle'].map((h) => el('th', { text: h, style: h === 'Importe' ? 'text-align: right' : '' })))),
      el('tbody', {}, ...filas.slice(0, 500).map((x) => {
        const [txt, cl] = info[x.tipo] || [x.tipo, 'p-gris'];
        return el('tr', {}, el('td', {}, el('span', { class: 'estado' }, punto(cl), txt)), el('td', { text: x.sociedad || '' }),
          el('td', { style: 'color: var(--texto-2)', text: x.libro || '' }), el('td', { class: 'm', text: x.numero || '' }),
          el('td', { class: 'm', style: 'color: var(--texto-2)', text: x.fecha || '' }), el('td', { text: x.contraparte || '' }),
          el('td', { class: 'num', text: eur(x.total) }), el('td', { style: 'max-width: 380px; color: var(--texto-2)', text: x.detalle || '' }));
      })))));
    if (filas.length > 500) partes.push(el('div', { class: 'nota', text: 'Se ven las 500 primeras; el informe las lleva todas.' }));
  }
  return el('div', { class: 'pila' }, ...partes);
}

// ------------------------------------------------------------------ sociedades
async function cargarSociedades() {
  estado.socs = null; if (estado.vista === 'sociedades') pintar();
  estado.socs = await api().sociedades();
  if (estado.vista === 'sociedades') pintar();
}

function vistaSociedades() {
  const s = estado.socs;
  if (!s) return cargando('Buscando los certificados instalados en Windows…');
  if (!s.ok) return el('div', { class: 'tarjeta', text: s.mensaje });
  const partes = [];
  if (s.consulta) partes.push(el('div', { class: 'nota', text: 'Los certificados son los del ordenador que descarga (' + s.quien + '), que es también el que cambia las sociedades.' }));
  if (s.error) partes.push(el('div', { class: 'tarjeta' }, punto('p-mal'), s.error));
  partes.push(el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
    el('thead', {}, el('tr', {}, ...['Sociedad', 'NIF', 'Certificado', 'Última descarga', 'Cerrado hasta'].map((h) => el('th', { text: h })))),
    el('tbody', {}, ...s.filas.map((f) => el('tr', {}, el('td', { text: f.nombre }), el('td', { class: 'm', text: f.nif }),
      el('td', {}, el('span', { class: 'estado' }, punto(f.cert.clase), f.cert.texto)),
      el('td', {}, el('span', { class: 'estado' }, punto(f.sii.clase), f.sii.texto)),
      el('td', { class: 'm', style: 'color: var(--texto-2)', text: f.rec === f.emi ? f.rec : 'rec. ' + (f.rec || '–') + ' · emi. ' + (f.emi || '–') })))))));
  if (s.otros.length) {
    partes.push(el('h2', { text: 'Otros certificados de sociedades en este ordenador' }));
    partes.push(el('div', { class: 'nota', text: 'Están instalados pero no son de ninguna sociedad configurada.' }));
    partes.push(el('table', { class: 'tabla' }, el('thead', {}, el('tr', {}, ...['Sociedad', 'NIF', 'Vale hasta'].map((h) => el('th', { text: h })))),
      el('tbody', {}, ...s.otros.map((o) => el('tr', {}, el('td', { text: o.nombre }), el('td', { class: 'm', text: o.nif }), el('td', { class: 'm', text: o.hasta }))))));
  }
  partes.push(el('div', { class: 'botones' }, el('button', { class: 'btn2', onclick: cargarSociedades }, 'Volver a mirar'),
    s.consulta ? null : el('button', { class: 'btn2', onclick: () => { estado.conf = null; estado.confPaso = 3; ir('configurar', 'vista'); } }, 'Cambiar las sociedades')));
  return el('div', { class: 'pila' }, ...partes);
}


// ------------------------------------------------------------------ asistente de configuración
const PASOS = ['Carpeta', 'Desde cuándo', 'Sociedades', 'Descarga automática', 'Revisar y guardar'];

async function prepararConfig(paso) {
  if (estado.conf && !estado.conf.hecho) { if (paso) await irPaso(paso); else if (estado.vista === 'configurar') pintar(); return; }
  if (estado.confCargando) return;  // ya se está preparando (dos clics seguidos)
  estado.confCargando = true;
  const c = await api().config_actual();
  estado.confCargando = false;
  estado.conf = { paso: 1, visto: 1, datos: { carpeta: c.carpeta, desde: c.desde, programacion: c.programacion, aviso: c.aviso },
    dias: c.dias, configurado: c.configurado, info: null, cand: null, cargandoCand: false, nuevo: { nif: '', nombre: '', pendiente: null },
    guardando: false, hecho: null, modo: c.modo, avisoOtro: false,
    equipo: { carpeta: c.modo === 'consulta' ? c.carpeta : '', info: null, comprobando: false, uniendo: false } };
  if (paso) await irPaso(paso);
  if (estado.vista === 'configurar') pintar();
}

async function cargarCandidatos() {
  const k = estado.conf;
  k.cargandoCand = true; pintar();
  const r = await api().candidatos(k.datos.carpeta);
  k.cargandoCand = false;
  const previas = new Map((k.cand || []).map((x) => [x.nif, x]));
  k.cand = r.sociedades.map((x) => (previas.has(x.nif) ? Object.assign(x, { marcada: previas.get(x.nif).marcada }) : x));
  for (const x of previas.values()) if (x.origen === 'añadida' && !k.cand.some((y) => y.nif === x.nif)) k.cand.push(x);
  k.errorCert = r.error;
  if (estado.vista === 'configurar') pintar();
}

async function irPaso(n) {
  const k = estado.conf;
  if (n > k.paso) {  // al avanzar se comprueba el paso actual
    if (k.paso === 1) {
      const r = await api().revisar_carpeta(k.datos.carpeta);
      if (!r.ok) { cs.aviso(r.mensaje); return; }
      k.datos.carpeta = r.carpeta; k.info = r;
      // si la carpeta ya la llena otro ordenador, se avisa antes de seguir (y un segundo «Siguiente» sigue)
      if (r.otro && !k.avisoOtro) { k.avisoOtro = true; pintar(); cs.aviso('Esta carpeta ya la llena ' + r.otro + ': lee el aviso'); return; }
    }
    if (k.paso === 2 && !/^\d{4}([\/-]\d{1,2})?$/.test(String(k.datos.desde).trim())) { cs.aviso('Escribe un año desde 2017 (por ejemplo 2019) o año/mes (2021/05)'); return; }
    if (k.paso === 3 && !k.cand) { cs.aviso('Espera a que termine de buscar los certificados'); return; }
  }
  k.paso = n; k.visto = Math.max(k.visto, n);
  if (n === 3 && !k.cand) cargarCandidatos();
  pintar();
}

async function anadirNif(forzar) {
  const k = estado.conf, nv = k.nuevo;
  if (forzar && nv.pendiente) {
    k.cand.push(Object.assign(nv.pendiente, { nombre: nv.nombre.trim() || nv.pendiente.nif }));
    k.nuevo = { nif: '', nombre: '', pendiente: null }; pintar(); return;
  }
  const r = await api().buscar_nif(nv.nif);
  if (!r.ok) { cs.aviso(r.mensaje); return; }
  if (k.cand.some((x) => x.nif === r.nif)) { const x = k.cand.find((y) => y.nif === r.nif); x.marcada = true; cs.aviso('Esa sociedad ya está en la lista: la he marcado'); k.nuevo = { nif: '', nombre: '', pendiente: null }; pintar(); return; }
  if (r.cert.estado === 'sin') { nv.pendiente = r; pintar(); return; }
  k.cand.push(r); k.nuevo = { nif: '', nombre: '', pendiente: null };
  cs.aviso(r.nombre + ': certificado encontrado');
  pintar();
}

async function guardarConfig() {
  const k = estado.conf;
  if (!k.cand) { cs.aviso('Falta revisar las sociedades (paso 3)'); return; }  // nunca se guarda una lista sin cargar
  k.guardando = true; pintar();
  const d = Object.assign({}, k.datos, { sociedades: k.cand.filter((x) => x.marcada).map((x) => ({ nif: x.nif, nombre: x.nombre, carpeta: x.carpeta })) });
  const r = await api().guardar_configuracion(d);
  k.guardando = false;
  if (!r.ok) { cs.aviso(r.mensaje); pintar(); return; }
  k.hecho = r;
  estado.opciones = null; estado.socs = null; estado.dr = null; estado.df = null; estado.comp = null; estado.intra.r = null; estado.textos = {}; estado.ayuda.g = null;
  cargarInicio();
  pintar();
}

function vistaConfig() {
  const k = estado.conf;
  if (!k) return cargando('Leyendo la configuración…');
  if (k.hecho && k.hecho.equipo) {
    const r = k.hecho.resumen;
    return el('div', { class: 'tarjeta pila' }, el('h2', { text: 'Te has unido a tu equipo' }),
      el('div', { class: 'resumen-conf' }, ...[['Carpeta', r.carpeta], ['Sociedades', String(r.sociedades)], ['Descarga', r.quien], ['Tus Excel', r.informes]]
        .map(([e, v]) => [el('span', { class: 'etiqueta', text: e }), el('span', { text: v })]).flat()),
      el('div', { class: 'nota', text: 'Este ordenador solo consulta: no descarga ni compara, y no tiene descarga automática.' }),
      el('div', { class: 'botones' }, el('button', { class: 'btn', onclick: () => { estado.conf = null; ir('inicio', 'vista'); } }, 'Ir al inicio')));
  }
  const modo = el('div', { class: 'tarjeta pila' }, el('div', { class: 'etiqueta', text: 'Este ordenador' }),
    el('div', { class: 'segmentado', role: 'group', 'aria-label': 'Qué hace este ordenador' },
      ...[['descarga', 'Descarga de Hacienda'], ['consulta', 'Consulta lo que descarga mi equipo']].map(([v, t]) =>
        el('button', { class: 'seg', 'aria-pressed': k.modo === v ? 'true' : 'false', onclick: () => { k.modo = v; pintar(); } }, t))),
    el('div', { class: 'nota', text: k.modo === 'consulta'
      ? 'Otro ordenador del departamento descarga a una carpeta compartida (SharePoint, Teams o una unidad de red) y este la consulta, sin certificados ni descargas.'
      : 'Este ordenador tiene los certificados de las sociedades y descarga de Hacienda.' }));
  if (k.modo === 'consulta' && !k.hecho) return el('div', { class: 'pila' }, modo, vistaUnirse(k));
  if (k.hecho) {
    const r = k.hecho.resumen;
    return el('div', { class: 'tarjeta pila' }, el('h2', { text: 'Configuración guardada' }),
      el('div', { class: 'resumen-conf' }, ...[['Carpeta', r.carpeta], ['Desde', r.desde], ['Sociedades', String(r.sociedades)], ['Descarga automática', r.programa]]
        .map(([e, v]) => [el('span', { class: 'etiqueta', text: e }), el('span', { class: e === 'Desde' ? 'm' : '', text: v })]).flat()),
      ...k.hecho.avisos.map((a) => el('div', { class: 'nota' }, punto(a.startsWith('No se ha') ? 'p-aviso' : 'p-ok'), a)),
      el('div', { class: 'botones' },
        r.sociedades ? el('button', { class: 'btn', onclick: () => { ir('descargar', 'vista'); empezarDescarga(); } }, 'Descargar ahora') : null,
        el('button', { class: r.sociedades ? 'btn2' : 'btn', onclick: () => { estado.conf = null; ir('inicio', 'vista'); } }, 'Ir al inicio')));
  }
  const pasos = el('ol', { class: 'pasos' }, ...PASOS.map((t, i) => el('li', {},
    el('button', { class: 'paso', 'aria-current': k.paso === i + 1 ? 'step' : 'false', disabled: i + 1 > k.visto, onclick: () => irPaso(i + 1) },
      el('span', { class: 'm num-paso', text: String(i + 1) }), t))));
  const cuerpo = [vistaPaso[k.paso - 1](k)];
  const modoArriba = k.paso === 1 ? modo : null;
  const nav = el('div', { class: 'botones' },
    k.paso > 1 ? el('button', { class: 'btn2', onclick: () => irPaso(k.paso - 1) }, 'Atrás') : null,
    k.paso < 5 ? el('button', { class: 'btn', onclick: () => irPaso(k.paso + 1) }, 'Siguiente')
      : el('button', { class: 'btn', disabled: k.guardando, onclick: guardarConfig }, k.guardando ? 'Guardando…' : 'Guardar la configuración'),
    el('span', { class: 'nota', text: k.configurado ? 'Lo que no cambies se queda como está. Nada se guarda hasta el último paso.' : 'Nada se guarda hasta el último paso.' }));
  return el('div', { class: 'pila' }, modoArriba, pasos, el('div', { class: 'tarjeta pila' }, ...cuerpo), nav);
}

function vistaUnirse(k) {
  const q = k.equipo;
  const comprobar = async () => {
    q.comprobando = true; q.info = null; pintar();
    const r = await api().revisar_equipo(q.carpeta);
    q.comprobando = false;
    if (!r.ok) { cs.aviso(r.mensaje); pintar(); return; }
    q.carpeta = r.carpeta; q.info = r; pintar();
  };
  const unirse = async () => {
    q.uniendo = true; pintar();
    const r = await api().unirse_equipo(q.carpeta);
    q.uniendo = false;
    if (!r.ok) { cs.aviso(r.mensaje); pintar(); return; }
    k.hecho = { equipo: true, resumen: r.resumen };
    estado.opciones = null; estado.socs = null; estado.dr = null; estado.df = null; estado.comp = null; estado.intra.r = null; estado.textos = {}; estado.ayuda.g = null;
    cargarInicio();
    pintar();
  };
  const i = q.info;
  return el('div', { class: 'tarjeta pila' }, el('h2', { text: 'La carpeta de tu equipo' }),
    el('div', { style: 'color: var(--texto-2)', text: 'Elige la carpeta compartida que llena el ordenador que descarga: la que tiene dentro «1. Descargas AEAT». Si está en SharePoint o en Teams, sincronízala antes en este ordenador con OneDrive («Sincronizar», en la biblioteca).' }),
    el('div', { class: 'filtros' },
      campo({ value: q.carpeta, style: 'flex: 1 1 420px', 'aria-label': 'Carpeta del equipo', oninput: (ev) => { q.carpeta = ev.target.value; q.info = null; } }),
      el('button', { class: 'btn2', onclick: async () => { const c = await api().elegir_carpeta(q.carpeta); if (c) { q.carpeta = c; await comprobar(); } } }, 'Elegir…'),
      el('button', { class: 'btn2', disabled: q.comprobando || !q.carpeta, onclick: comprobar }, q.comprobando ? 'Comprobando…' : 'Comprobar')),
    i ? el('div', { class: 'resumen-conf' }, ...[['Carpeta', i.carpeta], ['Sociedades', String(i.sociedades)],
      ['Descarga', i.quien || 'aún no lo dice: actualiza Control SII en el ordenador que descarga'], ['Última descarga', i.ultima || 'ninguna todavía']]
      .map(([e, v]) => [el('span', { class: 'etiqueta', text: e }), el('span', { class: e === 'Última descarga' ? 'm' : '', text: v })]).flat()) : null,
    el('div', { class: 'botones' },
      el('button', { class: 'btn', disabled: !i || q.uniendo, onclick: unirse }, q.uniendo ? 'Uniéndome…' : 'Unirme al equipo'),
      el('span', { class: 'nota', text: 'Este ordenador dejará de descargar (y se quitará su descarga automática, si la tenía). Tus Excel se guardarán en Documentos\\Control SII.' })));
}

const vistaPaso = [
  (k) => el('div', { class: 'pila' }, el('h2', { text: 'Dónde guardar las descargas' }),
    el('div', { style: 'color: var(--texto-2)', text: 'En esta carpeta se guardan los libros que se descargan de Hacienda, los libros de tu contabilidad para comparar y los informes.' }),
    el('div', { class: 'filtros' },
      campo({ value: k.datos.carpeta, style: 'flex: 1 1 420px', 'aria-label': 'Carpeta', oninput: (ev) => { k.datos.carpeta = ev.target.value; k.info = null; } }),
      el('button', { class: 'btn2', onclick: async () => { const c = await api().elegir_carpeta(k.datos.carpeta); if (c) { k.datos.carpeta = c; k.info = null; pintar(); } } }, 'Elegir…')),
    k.info && k.info.existia ? el('div', { class: 'nota' }, punto('p-ok'), 'Esta carpeta ya tiene descargas del SII (' + k.info.sociedades.length + ' sociedades): se usa tal cual y solo se bajará lo que falte.') : null,
    k.info && k.info.otro ? el('div', { class: 'nota' }, punto('p-aviso'), 'Esta carpeta ya la llena ' + k.info.otro + '. Si este ordenador también descarga en ella, os pisaréis los ficheros. Para solo consultarla, elige arriba «Consulta lo que descarga mi equipo».') : null,
    el('div', { class: 'nota', text: 'Dentro se crean «1. Descargas AEAT», «2. Libros contables» y «3. Informes».' })),
  (k) => el('div', { class: 'pila' }, el('h2', { text: 'Desde cuándo descargar' }),
    el('div', { style: 'color: var(--texto-2)', text: 'La primera vez se descarga todo desde la fecha que elijas; después, solo lo que falte. El SII empezó en julio de 2017: si no lo sabes, deja 2017/07 y los meses sin datos se saltan.' }),
    el('label', { class: 'rotulo' }, 'Primer mes', campo({ value: k.datos.desde, class: 'campo m', style: 'width: 140px', 'aria-label': 'Primer mes', oninput: (ev) => { k.datos.desde = ev.target.value; } }))),
  (k) => {
    if (!k.cand) return cargando('Buscando los certificados de sociedades instalados en este ordenador…');
    const filas = k.cand.map((x) => el('tr', {},
      el('td', {}, el('input', { type: 'checkbox', checked: x.marcada, 'aria-label': x.nombre, onchange: (ev) => { x.marcada = ev.target.checked; } })),
      el('td', { text: x.nombre }), el('td', { class: 'm', text: x.nif }),
      el('td', {}, el('span', { class: 'estado' }, punto(x.cert.clase), x.cert.texto)),
      el('td', { class: 'nota', text: { certificado: '', configurada: 'Ya estaba configurada', carpeta: 'Estaba en la carpeta', 'añadida': 'Añadida a mano' }[x.origen] || '' })));
    const nv = k.nuevo;
    const anadir = el('div', { class: 'filtros' },
      campo({ value: nv.nif, class: 'campo m', style: 'width: 160px', placeholder: 'NIF', 'aria-label': 'NIF a añadir', oninput: (ev) => { nv.nif = ev.target.value; nv.pendiente = null; }, onkeydown: (ev) => { if (ev.key === 'Enter') anadirNif(false); } }),
      el('button', { class: 'btn2', onclick: () => anadirNif(false) }, 'Añadir'),
      el('button', { class: 'btn2', disabled: k.cargandoCand, onclick: cargarCandidatos }, k.cargandoCand ? 'Buscando…' : 'Volver a buscar certificados'));
    const pendiente = nv.pendiente ? el('div', { class: 'tarjeta pila', style: 'background: var(--realce)' },
      el('div', {}, punto('p-mal'), 'No encuentro el certificado de ' + nv.pendiente.nif + ' en este ordenador. Sin certificado no se puede descargar; puedes añadirla y se descargará cuando lo instales.'),
      el('div', { class: 'filtros' }, campo({ value: nv.nombre, placeholder: 'Nombre de la sociedad', style: 'width: 320px', 'aria-label': 'Nombre de la sociedad', oninput: (ev) => { nv.nombre = ev.target.value; } }),
        el('button', { class: 'btn2', onclick: () => anadirNif(true) }, 'Añadirla igualmente'),
        el('button', { class: 'btn2', onclick: () => anadirNif(false) }, 'Volver a buscarlo'),
        el('button', { class: 'btn2', onclick: () => { k.nuevo = { nif: '', nombre: '', pendiente: null }; pintar(); } }, 'No añadirla'))) : null;
    return el('div', { class: 'pila' }, el('h2', { text: 'Sociedades y certificados' }),
      el('div', { style: 'color: var(--texto-2)', text: 'Marca las sociedades que quieres descargar. Salen las que tienen su certificado instalado en este ordenador y las que ya estaban configuradas.' }),
      k.errorCert ? el('div', { class: 'nota' }, punto('p-mal'), k.errorCert) : null,
      k.cand.length ? el('div', { class: 'desliza' }, el('table', { class: 'tabla' },
        el('thead', {}, el('tr', {}, el('th'), ...['Sociedad', 'NIF', 'Certificado', ''].map((h) => el('th', { text: h })))), el('tbody', {}, ...filas)))
        : el('div', { class: 'nota', text: 'No he encontrado ningún certificado de sociedad. Si usas un gestor de certificados, ábrelo y pulsa «Volver a buscar certificados». Para instalar uno: doble clic en el fichero .pfx o .p12.' }),
      el('div', { class: 'etiqueta', text: 'Si falta alguna, escribe su NIF' }), anadir, pendiente);
  },
  (k) => {
    const p = k.datos.programacion;
    const opciones = [['manual', 'Solo cuando la lance yo'], ['diaria', 'Cada día'], ['semanal', 'Cada semana'], ['mensual', 'Cada mes']];
    const radios = el('div', { class: 'elecciones', role: 'radiogroup', 'aria-label': 'Cada cuánto' }, ...opciones.map(([v, t]) =>
      el('label', { class: 'eleccion' }, el('input', { type: 'radio', name: 'frecuencia', checked: p.frecuencia === v, onchange: () => { p.frecuencia = v; if (v === 'mensual' && !(p.dia >= 1)) p.dia = 17; if (v === 'semanal' && !(p.dia >= 0 && p.dia <= 6)) p.dia = 0; pintar(); } }), t)));
    const extra = [];
    if (p.frecuencia === 'semanal') extra.push(el('label', { class: 'rotulo' }, 'Día', el('select', { class: 'campo', style: 'width: 160px', onchange: (ev) => { p.dia = Number(ev.target.value); } }, ...k.dias.map((d, i) => el('option', { value: i, text: d, selected: Number(p.dia) === i })))));
    if (p.frecuencia === 'mensual') extra.push(el('label', { class: 'rotulo' }, 'Día del mes', campo({ value: p.dia, class: 'campo m', style: 'width: 80px', type: 'number', min: 1, max: 28, oninput: (ev) => { p.dia = Number(ev.target.value); } })),
      el('span', { class: 'nota', text: 'A partir del día 16 la AEAT ya tiene cerrado el mes anterior.' }));
    if (p.frecuencia !== 'manual') {
      extra.push(el('label', { class: 'rotulo' }, 'Hora', campo({ value: p.hora, class: 'campo m', style: 'width: 90px', oninput: (ev) => { p.hora = ev.target.value; } })));
      extra.push(el('label', { class: 'rotulo' }, 'Avisarme al terminar', el('select', { class: 'campo', style: 'width: 260px', onchange: (ev) => { k.datos.aviso = ev.target.value; } },
        ...[['siempre', 'Siempre, con el resumen'], ['incidencias', 'Solo si hay algo que revisar'], ['nunca', 'Nunca']].map(([v, t]) => el('option', { value: v, text: t, selected: k.datos.aviso === v })))));
    }
    return el('div', { class: 'pila' }, el('h2', { text: 'Cuándo descargar automáticamente' }), radios,
      extra.length ? el('div', { class: 'filtros' }, ...extra) : null,
      el('div', { class: 'nota', text: p.frecuencia === 'manual' ? 'Lanzarás la descarga tú, desde «Descargar de Hacienda».' : 'Se programa en Windows. El ordenador tiene que estar encendido y con tu sesión iniciada; si está apagado a esa hora, se hace al encenderlo.' }));
  },
  (k) => {
    const marcadas = (k.cand || []).filter((x) => x.marcada);
    const p = k.datos.programacion;
    const prog = p.frecuencia === 'manual' ? 'Solo cuando la lances tú' : (p.frecuencia === 'diaria' ? 'Cada día' : p.frecuencia === 'semanal' ? 'Cada ' + (k.dias[p.dia] || '').toLowerCase() : 'El día ' + p.dia + ' de cada mes') + ' a las ' + p.hora;
    return el('div', { class: 'pila' }, el('h2', { text: 'Revisa y guarda' }),
      el('div', { class: 'resumen-conf' }, ...[['Carpeta', k.datos.carpeta], ['Desde', k.datos.desde],
        ['Sociedades', k.cand ? marcadas.length + (marcadas.length ? ': ' + marcadas.map((x) => x.nombre).join(', ') : '') : 'las que ya tenías'],
        ['Descarga automática', prog]].map(([e, v]) => [el('span', { class: 'etiqueta', text: e }), el('span', { class: e === 'Desde' ? 'm' : '', text: v })]).flat()),
      k.cand && !marcadas.length ? el('div', { class: 'nota' }, punto('p-aviso'), 'No hay ninguna sociedad marcada: podrás añadirlas más tarde.') : null);
  },
];

// ------------------------------------------------------------------ flujos con preguntas
cs.flujo = (m) => {
  const f = estado.flujo;
  if (!f || f.clave !== m.clave) return;
  f.html = m.html || f.html;
  f.nota = m.nota || '';
  if (m.tipo === 'pregunta') { f.spec = m.spec; f.ocupado = false; }
  else if (m.tipo === 'pagina') { f.spec = null; f.ocupado = true; }
  else if (m.tipo === 'fin') {
    f.spec = null; f.ocupado = false; f.fin = m.estado; cargarInicio();
    if (f.clave === 'comparar') estado.comp = null;
    if (f.clave === 'configurar') { estado.opciones = null; estado.socs = null; estado.dr = null; estado.df = null; }
  }
  if (estado.vista === 'flujo') { pintar(); enfocar(); return; }
  // sigue por detrás mientras se mira otra pantalla: avisa cuando termina o cuando pregunta algo
  const nombre = '«' + TITULOS[f.clave][0] + '»';
  if (m.tipo === 'fin') cs.aviso(nombre + (m.estado === 'ok' ? ' ha terminado' : m.estado === 'cancelado' ? ' se ha cancelado' : ' ha terminado con un error'));
  else if (m.tipo === 'pregunta') cs.aviso(nombre + ' espera tu respuesta: está en su opción del menú');
  if (m.tipo !== 'pagina') pintarMenu();
};

function enfocar() {
  const c = $('#contenido');
  const foco = c.querySelector('[data-foco]') || c.querySelector('input, button.btn');
  if (foco) foco.focus();
}

async function responder(valor) {
  const f = estado.flujo;
  if (!f || f.ocupado) return;
  f.ocupado = true; f.spec = null; pintar();
  await api().responder(valor);
}

async function cancelar() {
  if (estado.flujo && !estado.flujo.fin) await api().cancelar();
}

function vistaFlujo() {
  const f = estado.flujo;
  const partes = [];
  if (f.html) partes.push(el('pre', { class: 'pagina' }, html(f.html)));
  if (f.nota) partes.push(el('div', { class: 'nota', text: f.nota }));
  if (f.fin) {
    partes.push(el('div', { class: 'nota', text: f.fin === 'cancelado' ? 'Cancelado. Lo que ya estuviera guardado se mantiene.' : f.fin === 'error' ? 'No se ha podido terminar: mira el mensaje de arriba.' : '' }));
    const botones = [];
    if (f.clave === 'comparar' && f.fin === 'ok') botones.push(el('button', { class: 'btn', 'data-foco': true, onclick: () => { estado.flujo = null; ir('comparar', 'vista'); } }, 'Ver el resultado'));
    botones.push(el('button', { class: botones.length ? 'btn2' : 'btn', 'data-foco': botones.length ? null : true, onclick: () => { estado.flujo = null; ir('inicio', 'vista'); } }, 'Volver al inicio'));
    if (f.clave === 'configurar' && f.fin === 'ok') botones.push(el('button', { class: 'btn2', onclick: () => { estado.flujo = null; ir('descargar', 'vista'); empezarDescarga(); } }, 'Descargar ahora'));
    partes.push(el('div', { class: 'botones' }, ...botones));
  } else if (f.spec) {
    partes.push(formulario(f.spec));
  } else {
    partes.push(el('div', { class: 'pila' }, el('div', { class: 'barra-fondo', style: 'max-width: 320px' }, el('div', { class: 'barra indeterminada' })),
      el('div', {}, el('button', { class: 'btn2', onclick: cancelar }, 'Cancelar'))));
  }
  return el('div', { class: 'pila' }, ...partes);
}

function formulario(s) {
  const caja = el('div', { class: 'tarjeta pregunta' });
  if (s.pregunta) caja.append(el('div', { class: 'pregunta-texto', text: s.pregunta }));
  const cancelarBtn = el('button', { class: 'btn2', onclick: cancelar }, 'Cancelar');
  if (s.tipo === 'texto' && s.largo) {  // un texto de varias líneas: Intro cambia de línea y Ctrl + Intro acepta
    const c = el('textarea', { class: 'campo campo-largo', rows: '8', 'data-foco': true, 'aria-label': s.pregunta,
      onkeydown: (ev) => { if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); responder(c.value); } } });
    c.value = s.defecto;
    caja.append(c, el('div', { class: 'botones' }, el('button', { class: 'btn', onclick: () => responder(c.value) }, 'Aceptar'), cancelarBtn,
      el('span', { class: 'nota' }, 'Intro cambia de línea; ', el('kbd', { text: 'Ctrl' }), ' + ', el('kbd', { text: 'Intro' }), ' acepta')));
  } else if (s.tipo === 'texto') {
    const c = el('input', { class: 'campo', value: s.defecto, 'data-foco': true, 'aria-label': s.pregunta,
      onkeydown: (ev) => { if (ev.key === 'Enter') responder(c.value); } });
    caja.append(c, el('div', { class: 'botones' }, el('button', { class: 'btn', onclick: () => responder(c.value) }, 'Aceptar'), cancelarBtn));
  } else if (s.tipo === 'si_no') {
    const si = el('button', { class: s.defecto ? 'btn' : 'btn2', 'data-foco': s.defecto || null, onclick: () => responder(true) }, 'Sí');
    const no = el('button', { class: s.defecto ? 'btn2' : 'btn', 'data-foco': s.defecto ? null : true, onclick: () => responder(false) }, 'No');
    caja.append(el('div', { class: 'botones' }, si, no, cancelarBtn));
  } else if (s.tipo === 'elegir') {
    const lista = el('div', { class: 'elecciones', role: 'radiogroup', 'aria-label': s.pregunta });
    s.opciones.forEach((o, i) => {
      if (s.grupos && Object.prototype.hasOwnProperty.call(s.grupos, String(i)) && s.grupos[String(i)]) lista.append(el('div', { class: 'subgrupo', text: s.grupos[String(i)] }));
      lista.append(el('label', { class: 'eleccion', ondblclick: () => responder(i) },
        el('input', { type: 'radio', name: 'eleccion', value: i, checked: i === s.defecto, 'data-foco': i === s.defecto || null }), o));
    });
    const elegida = () => Number((lista.querySelector('input:checked') || { value: s.defecto }).value);
    lista.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') responder(elegida()); });
    caja.append(lista, el('div', { class: 'botones' }, el('button', { class: 'btn', onclick: () => responder(elegida()) }, 'Elegir'), cancelarBtn));
  } else if (s.tipo === 'varios') {
    const marcas = s.filas.map((_, i) => el('input', { type: 'checkbox', checked: s.marcadas.includes(i), 'aria-label': s.filas[i].join(' ') }));
    const tabla = el('table', { class: 'tabla' },
      el('thead', {}, el('tr', {}, el('th'), ...s.columnas.map((c) => el('th', { text: c })))),
      el('tbody', {}, ...s.filas.map((f, i) => el('tr', {}, el('td', {}, marcas[i]), ...f.map((x) => el('td', { text: x }))))));
    const todas = (v) => marcas.forEach((m) => { m.checked = v; });
    caja.append(el('div', { class: 'varios' }, tabla), el('div', { class: 'botones' },
      el('button', { class: 'btn', 'data-foco': true, onclick: () => responder(marcas.map((m, i) => (m.checked ? i : -1)).filter((i) => i >= 0)) }, 'Aceptar'),
      el('button', { class: 'btn2', onclick: () => todas(true) }, 'Marcar todas'), el('button', { class: 'btn2', onclick: () => todas(false) }, 'Ninguna'), cancelarBtn));
  } else {  // pausa
    caja.append(el('div', { class: 'botones' }, el('button', { class: 'btn', 'data-foco': true, onclick: () => responder(null) }, 'Continuar'), cancelarBtn));
  }
  return caja;
}

// ------------------------------------------------------------------ textos de solo lectura
async function cargarTexto(clave) {
  if (estado.textos[clave]) return;
  estado.textos[clave] = await api().texto(clave);
  if (estado.vista === clave) pintar();
}

// ------------------------------------------------------------------ ayuda
// El contenido viene de Python (ayuda.guia), el mismo que la consola, en bloques: aquí se pinta con el estilo de la
// ventana. Dentro del texto: **negrita**, `ruta o cifra` y [[tecla]]. Todo con textContent, nunca HTML
async function prepararAyuda() {
  if (!estado.ayuda.g) estado.ayuda.g = (await api().ayuda()).grupos;
  if (estado.vista === 'ayuda') pintar();
}

const sinTildes = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
function textoTema(t) {
  const partes = [t.titulo, t.resumen];
  for (const [, c] of t.bloques) partes.push(typeof c === 'string' ? c : Array.isArray(c) ? c.join(' ') : c.filas.flat().join(' '));
  return sinTildes(partes.join(' ').replace(/\*\*|`|\[\[|\]\]/g, ''));
}

function marcas(texto) {
  return String(texto).split(/(\*\*[^*]+\*\*|`[^`]+`|\[\[[^\]]+\]\])/).filter(Boolean).map((p) =>
    p.startsWith('**') && p.endsWith('**') ? el('strong', { text: p.slice(2, -2) })
      : p.startsWith('`') && p.endsWith('`') ? el('span', { class: 'codigo', text: p.slice(1, -1) })
        : p.startsWith('[[') && p.endsWith(']]') ? el('kbd', { text: p.slice(2, -2) }) : document.createTextNode(p));
}

function articuloAyuda(t) {
  if (!t) return [el('h2', { text: 'Nada con esas palabras' }), el('p', { class: 'ayuda-resumen', text: 'Prueba con otras, o borra la búsqueda para ver todos los temas.' })];
  const partes = [el('h2', { class: 'ayuda-titulo', text: t.titulo }), el('p', { class: 'ayuda-resumen', text: t.resumen })];
  for (const [tipo, c] of t.bloques) {
    if (tipo === 'h') partes.push(el('h3', {}, ...marcas(c)));
    else if (tipo === 'p') partes.push(el('p', {}, ...marcas(c)));
    else if (tipo === 'nota') partes.push(el('div', { class: 'ayuda-nota' }, ...marcas(c)));
    else if (tipo === 'lista') partes.push(el('ul', {}, ...c.map((x) => el('li', {}, ...marcas(x)))));
    else if (tipo === 'pasos') partes.push(el('ol', {}, ...c.map((x) => el('li', {}, ...marcas(x)))));
    else if (tipo === 'tabla') {
      partes.push(el('table', { class: 'tabla ayuda-tabla' },
        el('thead', {}, el('tr', {}, ...c.columnas.map((h) => el('th', { text: h })))),
        el('tbody', {}, ...c.filas.map((f) => el('tr', {}, ...f.map((x, i) => el('td', { class: i === 0 ? 'ayuda-clave' : null }, ...marcas(x))))))));
    }
  }
  if (t.ir) {
    const [clave, tipo] = t.ir;
    partes.push(el('div', { class: 'botones ayuda-ir' }, el('button', { class: 'btn2', onclick: () => ir(clave, tipo) },
      tipo === 'accion' ? 'Abrir la carpeta' : 'Ir a «' + TITULOS[clave][0] + '»')));
  }
  return partes;
}

// la lista y el tema se rehacen en su sitio: al escribir en el buscador, el cuadro no pierde el foco
function rellenarAyuda(lista = $('#ayuda-lista'), caja = $('#ayuda-tema')) {
  const a = estado.ayuda;
  if (!a.g || !lista || !caja) return;
  const q = sinTildes(a.busca.trim());
  const grupos = a.g.map((g) => ({ grupo: g.grupo, temas: g.temas.filter((t) => !q || textoTema(t).includes(q)) })).filter((g) => g.temas.length);
  const visibles = grupos.flatMap((g) => g.temas);
  const actual = visibles.find((t) => t.clave === a.tema) || visibles[0] || null;
  lista.replaceChildren(...grupos.flatMap((g) => [el('div', { class: 'ayuda-grupo', text: g.grupo }),
    ...g.temas.map((t) => el('button', { class: 'opcion', 'aria-current': actual && t.clave === actual.clave ? 'page' : 'false',
      onclick: () => { a.tema = t.clave; rellenarAyuda(); $('#contenido').scrollTop = 0; } }, t.titulo))]));
  caja.replaceChildren(...articuloAyuda(actual));
}

function vistaAyuda() {
  const a = estado.ayuda;
  if (!a.g) return cargando('Abriendo la ayuda…');
  const busca = el('input', { class: 'campo', type: 'search', value: a.busca, placeholder: 'Buscar en la ayuda', 'aria-label': 'Buscar en la ayuda',
    oninput: (ev) => { a.busca = ev.target.value; rellenarAyuda(); } });
  const lista = el('nav', { class: 'ayuda-temas', id: 'ayuda-lista', 'aria-label': 'Temas de la ayuda' });
  const caja = el('article', { class: 'tarjeta ayuda-tema', id: 'ayuda-tema' });
  rellenarAyuda(lista, caja);
  return el('div', { class: 'ayuda' },
    el('div', { class: 'ayuda-lado' }, busca, lista,
      el('button', { class: 'enlace ayuda-web', onclick: () => api().abrir_guia() }, 'La guía completa, en internet')),
    caja);
}

// ------------------------------------------------------------------ teclado y arranque
document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape' && estado.vista === 'flujo' && estado.flujo && !estado.flujo.fin) cancelar();
});

let arrancada = false;
function arrancar() {
  if (arrancada) return;
  arrancada = true;
  pintar();
  cargarInicio();
  buscarVersion();
  setInterval(buscarVersion, CADA_VERSION);  // quien la deja abierta días también se entera de las versiones nuevas
}
window.addEventListener('pywebviewready', arrancar);
if (window.pywebview && window.pywebview.api) arrancar();
