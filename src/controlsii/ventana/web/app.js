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

const ICONOS = {
  inicio: 'M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z',
  descargar: 'M12 3v12m0 0-4-4m4 4 4-4M4 17v3h16v-3',
  comparar: 'M8 3 4 7l4 4M4 7h16M16 21l4-4-4-4M20 17H4',
  intragrupo: 'M7 7h10M7 7l3-3M7 7l3 3M17 17H7m10 0-3-3m3 3-3 3',
  extraer: 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM3 10h18M9 10v10',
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
               ['comparar', 'Comparar con mi contabilidad', 'flujo'], ['intragrupo', 'Cruce intragrupo', 'flujo']]],
  ['Consultar', [['extraer', 'Excel por periodos', 'flujo'], ['sociedades', 'Sociedades y certificados', 'texto'],
                 ['carpeta', 'Abrir la carpeta', 'accion']]],
  ['Ajustes', [['programar', 'Descarga automática', 'flujo'], ['configurar', 'Volver a configurar', 'flujo'],
               ['ayuda', 'Ayuda', 'texto'], ['problema', 'Enviar un problema', 'flujo']]],
];
const TITULOS = {
  inicio: ['Inicio', 'Qué tienes descargado de cada sociedad'],
  descargar: ['Descargar de Hacienda', 'Pide a la AEAT los meses pendientes de todas las sociedades'],
  comparar: ['Comparar con mi contabilidad', 'Cruza el SII con tu libro de IVA y te dice qué revisar'],
  intragrupo: ['Cruce intragrupo', 'Lo emitido entre sociedades del grupo frente a lo recibido'],
  extraer: ['Excel por periodos', 'Las facturas del SII que te pidan (una auditoría, una inspección)'],
  sociedades: ['Sociedades y certificados', 'Qué certificado usa cada sociedad y hasta cuándo vale'],
  programar: ['Descarga automática', 'Que la descarga se haga sola, sin abrir el programa'],
  configurar: ['Volver a configurar', 'Cambia la carpeta de datos o las sociedades'],
  ayuda: ['Ayuda', 'Lo básico para usarlo'],
  problema: ['Enviar un problema', 'Prepara un informe con los datos tapados y lo abre en tu correo'],
};
const ESTADOS = {  // estado del motor -> [texto, clase del punto]
  'OK': ['Correcta', 'p-ok'], 'NO ESTA EN EL SII': ['Fuera del SII', 'p-gris'], 'CON ERRORES': ['Con avisos', 'p-aviso'],
  'ERROR': ['Con error', 'p-mal'], 'SIN CERTIFICADO': ['Sin certificado', 'p-mal'],
};

const estado = {
  vista: 'inicio', datos: null, textos: {},
  descarga: { corriendo: false, n: 0, hechas: 0, filas: new Map(), orden: [], notas: [], html: '', actual: null },
  flujo: null,  // {clave, html, spec, fin, ocupado}
};

// ------------------------------------------------------------------ avisos
let reloj;
cs.aviso = (texto) => {
  const a = $('#aviso'); a.textContent = texto; a.classList.add('visible');
  clearTimeout(reloj); reloj = setTimeout(() => a.classList.remove('visible'), 5000);
};

// ------------------------------------------------------------------ menú
function pintarMenu() {
  const caja = $('#opciones'); caja.replaceChildren();
  for (const [grupo, items] of MENU) {
    caja.append(el('div', { class: 'grupo', text: grupo }));
    for (const [clave, texto, tipo] of items) {
      const actual = estado.vista === clave || (estado.vista === 'flujo' && estado.flujo && estado.flujo.clave === clave);
      caja.append(el('button', { class: 'opcion', 'aria-current': actual ? 'page' : 'false', onclick: () => ir(clave, tipo) },
        svg(ICONOS[clave]), texto));
    }
  }
}

async function ir(clave, tipo) {
  if (tipo === 'accion') {
    const ok = await api().abrir_carpeta();
    cs.aviso(ok ? 'Abierta en el Explorador de Windows' : 'La carpeta aún no existe: configura Control SII primero');
    return;
  }
  if (estado.flujo && !estado.flujo.fin && estado.flujo.clave !== clave) {
    cs.aviso('Termina o cancela «' + TITULOS[estado.flujo.clave][0] + '» antes de abrir otra cosa');
    return;
  }
  if (tipo === 'flujo') {
    if (estado.flujo && estado.flujo.clave === clave && !estado.flujo.fin) { estado.vista = 'flujo'; pintar(); return; }
    const r = await api().flujo(clave);
    if (!r.ok) { cs.aviso(r.mensaje); return; }
    estado.flujo = { clave, html: '', spec: null, fin: null, ocupado: true };
    estado.vista = 'flujo';
  } else {
    estado.flujo = estado.flujo && estado.flujo.fin ? null : estado.flujo;
    estado.vista = clave;
    if (tipo === 'texto') cargarTexto(clave);
    if (clave === 'inicio') cargarInicio();
  }
  pintar();
  $('#contenido').focus();
}

// ------------------------------------------------------------------ pintar
function cabecera(clave) {
  const [t, s] = TITULOS[clave] || [clave, ''];
  return el('div', { class: 'cabecera' }, el('div', {}, el('h1', { text: t }), el('p', { class: 'sub', text: s })));
}

function pintar() {
  pintarMenu();
  const c = $('#contenido'); c.replaceChildren();
  const v = estado.vista;
  if (v === 'inicio') c.append(cabecera('inicio'), vistaInicio());
  else if (v === 'descargar') c.append(cabecera('descargar'), vistaDescarga());
  else if (v === 'flujo') c.append(cabecera(estado.flujo.clave), vistaFlujo());
  else if (v === 'sociedades') c.append(cabecera(v), estado.textos[v] ? el('pre', { class: 'pagina' }, html(estado.textos[v])) : cargando('Buscando los certificados instalados en Windows…'));
  else if (v === 'ayuda') c.append(cabecera(v), vistaAyuda());
}

function cargando(texto) {
  return el('div', { class: 'tarjeta pila' }, el('div', { text: texto }),
    el('div', { class: 'barra-fondo' }, el('div', { class: 'barra indeterminada' })));
}

// ---- inicio
async function cargarInicio() {
  estado.datos = await api().inicio();
  $('#version').textContent = 'Versión ' + estado.datos.version;
  if (estado.vista === 'inicio') pintar();
}

function vistaInicio() {
  const d = estado.datos;
  if (!d) return cargando('Leyendo lo descargado…');
  if (!d.configurado) {
    return el('div', { class: 'tarjeta pila' }, el('h2', { text: 'Aún no está configurado' }),
      el('div', { text: 'Elige la carpeta de datos y tus sociedades para empezar.' }),
      el('div', {}, el('button', { class: 'btn', onclick: () => ir('configurar', 'flujo') }, 'Configurar Control SII')));
  }
  const iniciales = el('div', { class: 'iniciales', 'aria-hidden': 'true' }, ...'EFMAMJJASOND'.split('').map((x) => el('span', { text: x })));
  const filas = d.tiras.map((t) => el('div', { class: 'tira-fila' },
    el('span', { text: t.nombre }),
    el('div', { class: 'tira', role: 'img', 'aria-label': t.texto + ' ' + t.periodo },
      ...t.celdas.map((c) => el('span', { class: 'casilla ' + c.estado, title: c.periodo + ' · ' + ({ ok: 'descargado', ultimo: 'último mes cerrado', falta: 'falta por descargar o cerrar', curso: 'mes en curso', futuro: 'aún no ha llegado', fuera: 'no está en el SII' })[c.estado] }))),
    el('span', { class: 'nota' }, t.texto + ' ', el('span', { class: 'm', text: t.periodo }))));
  const leyenda = el('div', { class: 'leyenda' },
    ...[['ok', 'Descargado'], ['ultimo', 'Último mes cerrado'], ['falta', 'Falta'], ['curso', 'Mes en curso'], ['fuera', 'No está en el SII']]
      .map(([k, t]) => el('span', {}, el('span', { class: 'casilla ' + k }), t)));
  const periodos = el('section', { class: 'tarjeta pila', style: 'flex: 2 1 560px; min-width: 0' },
    el('div', { class: 'botones', style: 'justify-content: space-between' }, el('h2', { text: 'Periodos descargados' }),
      el('span', { class: 'nota' }, d.sociedades + ' sociedades · año ', el('span', { class: 'm', text: String(d.anio) }))),
    el('div', { class: 'nota', text: 'Cada casilla es un mes: si ya tienes descargado de Hacienda lo registrado en el SII ese mes. Pasa el ratón por una casilla para ver cuál es.' }),
    el('div', { class: 'tira-fila' }, el('span'), iniciales, el('span')), ...filas, leyenda);
  const u = d.ultima;
  const lateral = el('div', { class: 'col', style: 'flex: 1 1 260px' },
    el('div', { class: 'tarjeta' }, el('div', { class: 'etiqueta', text: 'Última descarga' }),
      el('div', { class: 'm', style: 'font-size: 20px; line-height: 28px; margin-top: 8px', text: u ? u.fecha : 'Ninguna todavía' }),
      u ? el('div', { style: 'margin-top: 4px; color: var(--texto-2)', text: u.error ? 'No se hizo: ' + u.error : u.resumen }) : null),
    el('div', { class: 'tarjeta' }, el('div', { class: 'etiqueta', text: 'Descarga automática' }),
      el('div', { style: 'font-size: 16px; line-height: 24px; margin-top: 8px', text: d.programa }),
      el('button', { class: 'btn2', style: 'margin-top: 12px', onclick: () => ir('programar', 'flujo') }, 'Cambiar')),
    el('button', { class: 'btn', onclick: () => { ir('descargar', 'vista'); empezarDescarga(); } }, estado.descarga.corriendo ? 'Ver la descarga en marcha' : 'Descargar lo pendiente'));
  return el('div', { class: 'fila' }, periodos, lateral);
}

// ---- descarga
async function empezarDescarga() {
  if (estado.descarga.corriendo) return;
  const r = await api().descargar();
  if (!r.ok) { cs.aviso(r.mensaje); return; }
  estado.descarga = { corriendo: true, n: 0, hechas: 0, filas: new Map(), orden: [], notas: [], html: '', actual: null, inicio: Date.now() };
  pintar();
}

cs.evento = (e) => {
  const d = estado.descarga;
  const t = e.tipo;
  if (t === 'inicio') d.n = Number(e.sociedades || 0);
  else if (t === 'nota') d.notas.push(e.texto);
  else if (t === 'espera') d.notas.push(e.mensaje || e.texto || 'Esperando a que estén los certificados…');
  else if (t === 'sociedad') {
    d.actual = e.nif;
    if (!d.filas.has(e.nif)) d.orden.push(e.nif);
    d.filas.set(e.nif, { nombre: e.nombre || e.nif, estado: 'curso', paso: 'Empezando', facturas: '', tiempo: '', desde: Date.now() });
  } else if (t === 'fase' || t === 'paso') {
    const f = d.filas.get(d.actual);
    if (f) f.paso = [e.fase, e.periodo, e.total ? e.hecho + '/' + e.total : ''].filter(Boolean).join(' · ');
  } else if (t === 'fin_sociedad') {
    const f = d.filas.get(e.nif);
    if (f) {
      f.estado = e.estado; f.facturas = e.registros ?? ''; f.paso = '';
      f.tiempo = Math.round((Date.now() - f.desde) / 1000) + ' s';
    }
    d.hechas += 1;
  } else if (t === 'consolidado') d.notas.push('Juntando todas las sociedades en el Excel consolidado…');
  else if (t === 'fin_descarga') {
    d.corriendo = false; d.html = e.html; d.ok = e.ok;
    cs.aviso(e.ok ? 'Descarga terminada' : 'La descarga ha terminado con problemas: mira el resultado');
    cargarInicio();
  }
  if (estado.vista === 'descargar') pintar();
};

function vistaDescarga() {
  const d = estado.descarga;
  const n = d.n || d.orden.length || 1;
  const prog = el('div', { style: 'flex: 1 1 320px; min-width: 0' },
    el('div', { class: 'botones', style: 'justify-content: space-between; font-size: 14px; color: var(--texto-2)' },
      el('span', { text: d.corriendo ? (d.actual && d.filas.get(d.actual) ? d.filas.get(d.actual).nombre : 'Preparando…') : (d.html ? 'Terminada' : 'Lista para empezar') }),
      el('span', { class: 'm', text: d.hechas + ' de ' + (d.n || '–') })),
    el('div', { class: 'barra-fondo', style: 'margin-top: 8px' },
      d.corriendo && !d.n ? el('div', { class: 'barra indeterminada' }) : el('div', { class: 'barra', style: 'transform: scaleX(' + Math.min(d.hechas / n, 1) + ')' })));
  const arriba = el('div', { class: 'botones', style: 'gap: 24px; margin-bottom: 24px' },
    el('button', { class: 'btn', disabled: d.corriendo, onclick: empezarDescarga }, d.corriendo ? 'Descargando…' : d.html ? 'Volver a descargar' : 'Descargar ahora'), prog);
  const partes = [arriba];
  if (d.corriendo) partes.push(el('div', { class: 'nota', style: 'margin-bottom: 16px', text: 'Solo consulta: no se envía nada a Hacienda. Puedes moverte por el programa mientras descarga; no cierres la ventana.' }));
  if (d.orden.length) {
    partes.push(el('table', { class: 'tabla', style: 'margin-bottom: 24px' },
      el('thead', {}, el('tr', {}, ...['Sociedad', 'Estado', 'Ahora', 'Facturas', 'Tiempo'].map((h, i) => el('th', { text: h, style: i > 2 ? 'text-align: right' : '' })))),
      el('tbody', {}, ...d.orden.map((nif) => {
        const f = d.filas.get(nif);
        const [txt, clase] = f.estado === 'curso' ? ['Descargando', 'p-curso'] : (ESTADOS[f.estado] || [f.estado, 'p-gris']);
        return el('tr', {}, el('td', { text: f.nombre }),
          el('td', {}, el('span', { class: 'estado' }, el('span', { class: 'punto ' + clase }), txt)),
          el('td', { class: 'm', style: 'font-size: 13px; color: var(--texto-2)', text: f.paso }),
          el('td', { class: 'num', text: String(f.facturas) }), el('td', { class: 'num', style: 'color: var(--texto-2)', text: f.tiempo }));
      }))));
  }
  for (const nota of d.notas.slice(-5)) partes.push(el('div', { class: 'nota', style: 'margin-bottom: 8px', text: nota }));
  if (d.html) partes.push(el('pre', { class: 'pagina' }, html(d.html)));
  if (!d.corriendo && !d.html && !d.orden.length) {
    partes.push(el('div', { class: 'tarjeta', text: 'Se descarga lo que falte de cada sociedad configurada: la primera vez de cada sociedad tarda unos minutos; después, solo los meses pendientes.' }));
  }
  return el('div', {}, ...partes);
}

// ---- flujos con preguntas
cs.flujo = (m) => {
  const f = estado.flujo;
  if (!f || f.clave !== m.clave) return;
  f.html = m.html || f.html;
  f.nota = m.nota || '';
  if (m.tipo === 'pregunta') { f.spec = m.spec; f.ocupado = false; }
  else if (m.tipo === 'pagina') { f.spec = null; f.ocupado = true; }
  else if (m.tipo === 'fin') { f.spec = null; f.ocupado = false; f.fin = m.estado; cargarInicio(); }
  if (estado.vista === 'flujo') { pintar(); enfocar(); }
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
    const botones = [el('button', { class: 'btn', 'data-foco': true, onclick: () => { estado.flujo = null; ir('inicio', 'vista'); } }, 'Volver al inicio')];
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
  if (s.tipo === 'texto') {
    const campo = el('input', { class: 'campo', value: s.defecto, 'data-foco': true, 'aria-label': s.pregunta,
      onkeydown: (ev) => { if (ev.key === 'Enter') responder(campo.value); } });
    caja.append(campo, el('div', { class: 'botones' }, el('button', { class: 'btn', onclick: () => responder(campo.value) }, 'Aceptar'), cancelarBtn));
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

// ---- pantallas de solo lectura
async function cargarTexto(clave) {
  if (estado.textos[clave]) return;
  estado.textos[clave] = await api().texto(clave);
  if (clave === 'ayuda') estado.temaAyuda = 0;
  if (estado.vista === clave) pintar();
}

function vistaAyuda() {
  const temas = estado.textos.ayuda;
  if (!temas) return cargando('Abriendo la ayuda…');
  const i = estado.temaAyuda || 0;
  return el('div', { class: 'ayuda' },
    el('div', { class: 'temas' }, ...temas.map((t, j) => el('button', { class: 'opcion', 'aria-current': j === i ? 'page' : 'false', onclick: () => { estado.temaAyuda = j; pintar(); } }, t.titulo))),
    el('pre', { class: 'pagina' }, html(temas[i].html)));
}

// ------------------------------------------------------------------ teclado y arranque
document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape' && estado.vista === 'flujo' && estado.flujo && !estado.flujo.fin) cancelar();
});

window.addEventListener('pywebviewready', () => {
  pintar();
  cargarInicio();
});
if (window.pywebview && window.pywebview.api) { pintar(); cargarInicio(); }
