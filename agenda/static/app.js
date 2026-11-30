/* =====================================================================
   Agenda de Turnos — front
   Secciones:
     1. Utilidades          5. Acciones (con guardado optimista)
     2. Cliente de la API   6. Colores (paletas)
     3. Estado              7. Recorrido guiado
     4. Render              8. Eventos e inicio
   Regla de seguridad: todo texto que viene del servidor pasa por esc()
   antes de entrar a innerHTML. Además la CSP bloquea cualquier script inline.
   ===================================================================== */
'use strict';
(() => {

/* ------------------------------------------------------------ 1. Utilidades */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pad = n => String(n).padStart(2, '0');
const MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'];
const DIAS = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado'];
const fmtH = h => { const [a, b] = h.split(':').map(Number); return (a % 12 || 12) + ':' + pad(b) + (a >= 12 ? ' pm' : ' am'); };
const money = n => '$ ' + Math.round(+n || 0).toLocaleString('es-AR');
const todayKey = () => { const d = new Date(); return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`; };
const sleep = ms => new Promise(r => setTimeout(r, ms));

/** Link de WhatsApp para un celular argentino (agrega 549 si falta). */
function waLink(cel) {
  let d = String(cel || '').replace(/\D/g, '');
  if (!d) return '';
  if (d.startsWith('0')) d = d.slice(1);
  if (!d.startsWith('54')) d = '549' + d;
  return 'https://wa.me/' + d;
}

/* ------------------------------------------------------------ 2. Cliente de la API */
let csrf = '';

class ApiError extends Error {}

async function api(method, path, body) {
  const opts = { method, credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
  if (method !== 'GET') opts.headers['X-CSRF-Token'] = csrf;
  if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  let res;
  try { res = await fetch('/api' + path, opts); }
  catch { throw new ApiError('Sin conexión. No se guardó, probá de nuevo.'); }
  if (res.status === 401) { $('#blocked').hidden = false; throw new ApiError('Sesión vencida'); }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(data.error || 'No se pudo guardar');
  return data;
}

/* ------------------------------------------------------------ 3. Estado */
const S = { cfg: null, mes: '', t: {}, closed: {} };   // t: "AAAA-MM-DD|HH:MM" -> turno
let mode = 'mark', range = 'all', view = 'agenda';

const ym = () => S.mes.split('-').map(Number);
const daysIn = () => { const [y, m] = ym(); return new Date(y, m, 0).getDate(); };
const dkey = d => `${S.mes}-${pad(d)}`;
const split = k => k.split('|');

async function load(mes) {
  const data = await api('GET', '/estado' + (mes ? `?mes=${encodeURIComponent(mes)}` : ''));
  csrf = data.csrf;
  S.cfg = data.cfg; S.mes = data.mes;
  S.t = {}; S.closed = {};
  for (const t of data.turnos) S.t[`${t.fecha}|${t.hora}`] = t;
  for (const f of data.cerrados) S.closed[f] = true;
  applyTheme(S.cfg.acento, S.cfg.detalle);
}

/** Cuerpo que espera la API para guardar un turno. */
const turnoBody = t => ({ nom: t.nom || '', cel: t.cel || '', serv: t.serv || '', pre: +t.pre || 0,
  sena: !!t.sena, senaM: +t.senaM || 0, pago: t.pago === 'transferencia' ? 'transferencia' : 'efectivo', notas: t.notas || '' });

/* ------------------------------------------------------------ 4. Render */
function renderGarland() {
  let g = '<path d="M0 8 Q150 50 300 14 T600 8" stroke="#6f8a5f" stroke-width="5" fill="none" stroke-linecap="round" opacity=".75"/>'
        + '<path d="M0 8 Q150 50 300 14 T600 8" stroke="#8aa57a" stroke-width="2" fill="none" stroke-dasharray="3 5"/>';
  const pts = [[40, 20, 9, 'orn'], [100, 34, 12, 'ornG'], [170, 40, 10, 'orn'], [240, 30, 8, 'ornG'], [360, 22, 11, 'orn'], [430, 30, 9, 'ornG'], [500, 24, 12, 'orn'], [565, 14, 8, 'ornG']];
  for (const [x, y, r, f] of pts) {
    g += `<line x1="${x}" y1="${y - 6}" x2="${x}" y2="${y + 4}" stroke="var(--gold)"/><circle cx="${x}" cy="${y + 4 + r}" r="${r}" fill="url(#${f})"/><rect x="${x - 3}" y="${y + 1}" width="6" height="4" rx="1" fill="var(--gold)"/>`;
  }
  $('#garland').innerHTML = g;
}

function ranges() {
  const n = daysIn(), r = [['all', 'Todo el mes'], ['next', 'Próximos 7 días']];
  for (let a = 1; a <= n; a += 7) { const b = Math.min(a + 6, n); r.push([`${a}-${b}`, `${a} al ${b}`]); }
  return r;
}

function shownDays() {
  const n = daysIn(), all = [...Array(n)].map((_, i) => i + 1);
  if (range === 'all') return all;
  if (range === 'next') { const t = todayKey(), f = all.filter(d => dkey(d) >= t).slice(0, 7); return f.length ? f : all.slice(0, 7); }
  const [a, b] = range.split('-').map(Number);
  return all.filter(d => d >= a && d <= b);
}

function renderPoster() {
  const [y, m] = ym();
  $('#pBrand').textContent = S.cfg.brand.toUpperCase();
  $('#pSub').textContent = S.cfg.sub;
  $('#pMonth').textContent = MESES[m - 1];
  $('#pYear').textContent = y;
  $('#tMonth').textContent = MESES[m - 1];
}

function renderAgenda() {
  renderPoster();
  $('#ranges').innerHTML = ranges().map(([k, l]) => `<button type="button" data-r="${k}" aria-pressed="${k === range}">${l}</button>`).join('');
  $('#hint').textContent = mode === 'mark'
    ? 'Tocá un horario para marcarlo ocupado o libre. Mantené apretado para cargar los datos.'
    : 'Tocá un horario para cargar o ver los datos del turno.';
  const [y, m] = ym(), tk = todayKey();
  $('#grid').innerHTML = shownDays().map(d => {
    const k = dkey(d), dow = new Date(y, m - 1, d).getDay(), closed = S.closed[k];
    const slots = closed ? '<div class="closedtag">Cerrado</div>' : S.cfg.horas.map(h => {
      const t = S.t[`${k}|${h}`], on = !!t, name = t && t.nom ? t.nom.split(' ')[0] : '';
      return `<button type="button" class="slot${on ? ' on' : ''}" data-k="${k}|${h}" aria-pressed="${on}" aria-label="${fmtH(h)} ${on ? 'agendado' : 'disponible'}">`
        + `<span class="box"></span><span class="h">${fmtH(h)}</span><span class="ln">${esc(name)}</span>`
        + (on && t.nom ? `<span class="dot${t.sena ? ' paid' : ''}" title="${t.sena ? 'Señado' : 'Sin seña'}"></span>` : '')
        + '</button>';
    }).join('');
    return `<div class="day${closed ? ' closed' : ''}"><button type="button" class="dh${k === tk ? ' today' : ''}" data-day="${k}" aria-label="Opciones del ${DIAS[dow]} ${d}">`
      + `<b>${pad(d)}</b><span>${DIAS[dow]}</span><svg><use href="#i${(d - 1) % 4}"/></svg></button>${slots}</div>`;
  }).join('');
  const c = S.cfg;
  const ig = c.ig ? `<span>${esc(c.ig.startsWith('@') ? c.ig : '@' + c.ig)}</span>` : '';
  const loc = c.loc ? `<span>${esc(c.loc)}</span>` : '';
  $('#legend').innerHTML = `<span class="thanks">¡Gracias por elegirme!</span><span><i class="box"></i>Turno disponible</span>`
    + `<span><i class="box filled"></i>Turno agendado</span>${ig}${loc}`;
}

function renderTurnos() {
  const [y, m] = ym(), q = $('#q').value.trim().toLowerCase(), soloSinSena = $('#onlyNoSena').checked, desdeHoy = $('#fromToday').checked, tk = todayKey();
  const keys = Object.keys(S.t).sort();
  let total = 0, ef = 0, tr = 0, senas = 0, pend = 0, libres = 0;
  for (let d = 1; d <= daysIn(); d++) {
    const k = dkey(d);
    if (S.closed[k] || (desdeHoy && k < tk)) continue;
    for (const h of S.cfg.horas) if (!S.t[`${k}|${h}`]) libres++;
  }
  for (const k of keys) {
    const t = S.t[k], p = +t.pre || 0;
    total += p; if (t.pago === 'transferencia') tr += p; else ef += p;
    if (t.sena) senas += +t.senaM || 0; else if (t.nom) pend++;
  }
  $('#stats').innerHTML = `<div class="stat"><b>${keys.length}</b><small>Turnos agendados</small></div>`
    + `<div class="stat"><b>${libres}</b><small>Horarios libres${desdeHoy ? ' desde hoy' : ''}</small></div>`
    + `<div class="stat"><b class="warn">${pend}</b><small>Sin seña</small></div>`
    + `<div class="stat"><b>${money(total)}</b><small>Efectivo ${money(ef)} · Transf. ${money(tr)}</small></div>`
    + `<div class="stat"><b>${money(senas)}</b><small>Señas cobradas</small></div>`;

  const vis = keys.filter(k => {
    const t = S.t[k];
    if (desdeHoy && split(k)[0] < tk) return false;
    if (soloSinSena && t.sena) return false;
    return !q || `${t.nom} ${t.serv} ${t.cel}`.toLowerCase().includes(q);
  });
  if (!vis.length) {
    $('#list').innerHTML = `<p class="empty">${keys.length ? 'Ningún turno coincide con el filtro.' : 'Todavía no hay turnos. Marcá horarios en la Agenda y cargá los datos.'}</p>`;
    return;
  }
  const groups = {};
  for (const k of vis) (groups[split(k)[0]] ??= []).push(k);
  $('#list').innerHTML = Object.entries(groups).map(([day, ks]) => {
    const d = +day.slice(8), dow = new Date(y, m - 1, d).getDay(), sub = ks.reduce((a, k) => a + (+S.t[k].pre || 0), 0);
    return `<div class="dgroup" data-group="${day}"><h3>${DIAS[dow]} ${pad(d)}<small>${ks.length} turno${ks.length > 1 ? 's' : ''} · ${money(sub)}</small></h3>`
      + ks.map(k => {
        const t = S.t[k], [hh, ap] = fmtH(split(k)[1]).split(' '), wa = waLink(t.cel);
        return `<div class="row" data-open="${k}" tabindex="0" role="button">`
          + `<div class="t">${hh}<small>${ap}</small></div>`
          + `<div><div class="n">${esc(t.nom || 'Sin nombre')}</div><div class="s">${esc(t.serv || 'Servicio sin cargar')}${t.notas ? ' · ' + esc(t.notas) : ''}</div>`
          + (t.cel ? `<div class="c">${esc(t.cel)}${wa ? `<a href="${wa}" target="_blank" rel="noopener noreferrer">WhatsApp</a>` : ''}</div>` : '') + '</div>'
          + `<div class="r">${t.pre ? `<span class="price">${money(t.pre)}</span>` : ''}`
          + `<button type="button" class="pill ${t.sena ? 'yes' : 'no'}" data-sena="${k}">${t.sena ? 'Señó' + (t.senaM ? ' ' + money(t.senaM) : '') : 'Sin seña'}</button>`
          + `<small>${t.pago === 'transferencia' ? 'Transf.' : 'Efectivo'}</small></div></div>`;
      }).join('') + '</div>';
  }).join('');
}

function renderAjustes() {
  const c = S.cfg;
  $('#cBrand').value = c.brand; $('#cSub').value = c.sub; $('#cIg').value = c.ig; $('#cLoc').value = c.loc;
  $('#cHoras').value = c.horas.join(', ');
  $('#cAcento').value = c.acento; $('#cDetalle').value = c.detalle;
  const now = new Date(), opts = new Set([S.mes]);
  for (let i = -1; i < 6; i++) { const d = new Date(now.getFullYear(), now.getMonth() + i, 1); opts.add(`${d.getFullYear()}-${pad(d.getMonth() + 1)}`); }
  $('#cMes').innerHTML = [...opts].sort().map(o => `<option value="${o}"${o === S.mes ? ' selected' : ''}>${MESES[+o.slice(5) - 1]} ${o.slice(0, 4)}</option>`).join('');
  renderPalettes();
}

function render() {
  if (!S.cfg) return;
  if (view === 'agenda') renderAgenda();
  else if (view === 'turnos') renderTurnos();
  else renderAjustes();
}

/* ------------------------------------------------------------ Avisos y diálogos */
let toastTimer;
function toast(msg, action, fn, isError = false) {
  $('#tMsg').textContent = msg;
  const b = $('#tAct');
  b.hidden = !action;
  if (action) { b.textContent = action; b.onclick = () => { hideToast(); fn(); }; }
  $('#toast').classList.toggle('err', isError);
  $('#toast').classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hideToast, isError ? 5000 : 4000);
}
const hideToast = () => $('#toast').classList.remove('show');
const fail = e => toast(e.message || 'Algo falló', null, null, true);

function ask(title, text, buttons, link) {
  $('#aTitle').textContent = title;
  $('#aText').textContent = text;
  $('#aLink').hidden = !link;
  $('#aLink').textContent = link || '';
  const box = $('#aBtns');
  box.replaceChildren();
  for (const [label, cls, fn] of buttons) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'btn ' + (cls || ''); b.textContent = label;
    b.onclick = () => { if (!fn || fn() !== false) $('#dAsk').close(); };
    box.appendChild(b);
  }
  $('#dAsk').showModal();
}

/* ------------------------------------------------------------ 5. Acciones
   Guardado optimista: se actualiza la pantalla al toque y se guarda en segundo plano.
   Si el servidor falla, se vuelve atrás y se avisa. */
async function optimistic(mutate, request, rollback) {
  mutate(); render();
  try { await request(); }
  catch (e) { rollback(); render(); fail(e); throw e; }
}
const turnoUrl = k => { const [f, h] = split(k); return `/turnos/${f}/${encodeURIComponent(h)}`; };

function toggleSlot(k) {
  const prev = S.t[k];
  if (prev) {
    const liberar = () => optimistic(() => delete S.t[k], () => api('DELETE', turnoUrl(k)), () => S.t[k] = prev)
      .then(() => toast('Horario liberado', 'Deshacer', () => restore(k, prev))).catch(() => {});
    if (prev.nom) ask('¿Liberar este turno?', `Se borra el turno de ${prev.nom}.`, [['Cancelar', 'ghost'], ['Liberar', '', liberar]]);
    else liberar();
  } else {
    const [fecha, hora] = split(k), nuevo = { fecha, hora, ...turnoBody({}) };
    optimistic(() => S.t[k] = nuevo, () => api('PUT', turnoUrl(k), turnoBody(nuevo)), () => delete S.t[k])
      .then(() => toast('Agendado', 'Cargar datos', () => openTurno(k))).catch(() => {});
  }
}

function restore(k, t) {
  optimistic(() => S.t[k] = t, () => api('PUT', turnoUrl(k), turnoBody(t)), () => delete S.t[k]).catch(() => {});
}

function toggleSena(k) {
  const prev = S.t[k], next = { ...prev, sena: !prev.sena };
  optimistic(() => S.t[k] = next, () => api('PUT', turnoUrl(k), turnoBody(next)), () => S.t[k] = prev).catch(() => {});
}

function toggleDay(k) {
  const was = !!S.closed[k];
  optimistic(() => { if (was) delete S.closed[k]; else S.closed[k] = true; },
    () => api('PUT', `/dias/${k}`, { cerrado: !was }),
    () => { if (was) S.closed[k] = true; else delete S.closed[k]; }).catch(() => {});
}

/* Ficha del turno */
let current = null, pago = 'efectivo';
function setPago(p) { pago = p; $$('#fPago [data-p]').forEach(b => b.setAttribute('aria-pressed', b.dataset.p === p)); }

function openTurno(k) {
  current = k;
  const [day, h] = split(k), d = +day.slice(8), [y, m] = ym(), t = S.t[k] || {};
  $('#dtTitle').textContent = `${DIAS[new Date(y, m - 1, d).getDay()]} ${d} · ${fmtH(h)}`;
  $('#fNom').value = t.nom || ''; $('#fCel').value = t.cel || ''; $('#fServ').value = t.serv || '';
  $('#fPre').value = t.pre || ''; $('#fSenaM').value = t.senaM || ''; $('#fSena').checked = !!t.sena;
  $('#fNot').value = t.notas || ''; setPago(t.pago || 'efectivo');
  $('#fFree').hidden = !S.t[k];
  $('#dTurno').showModal();
}

async function saveTurno(e) {
  e.preventDefault();
  const k = current, [fecha, hora] = split(k), prev = S.t[k];
  const next = { fecha, hora, nom: $('#fNom').value.trim(), cel: $('#fCel').value.trim(), serv: $('#fServ').value.trim(),
    pre: +$('#fPre').value || 0, senaM: +$('#fSenaM').value || 0, sena: $('#fSena').checked || +$('#fSenaM').value > 0,
    pago, notas: $('#fNot').value.trim() };
  $('#fSave').disabled = true;
  try {
    const r = await api('PUT', turnoUrl(k), turnoBody(next));
    S.t[k] = r.turno;               // lo que guardó el servidor (ya validado) es la verdad
    $('#dTurno').close(); render(); toast('Turno guardado');
  } catch (err) { S.t[k] = prev; fail(err); }
  finally { $('#fSave').disabled = false; }
}

function freeFromSheet() {
  const k = current, prev = S.t[k];
  $('#dTurno').close();
  optimistic(() => delete S.t[k], () => api('DELETE', turnoUrl(k)), () => S.t[k] = prev)
    .then(() => toast('Turno liberado', 'Deshacer', () => restore(k, prev))).catch(() => {});
}

/* Ajustes */
function parseHoras(txt) {
  const out = [];
  for (const raw of txt.split(',').map(s => s.trim()).filter(Boolean)) {
    const m = raw.match(/^(\d{1,2})(?:[:.](\d{2}))?$/);
    if (!m || +m[1] > 23 || +(m[2] || 0) > 59) return null;
    out.push(`${pad(+m[1])}:${m[2] || '00'}`);
  }
  return out.length ? [...new Set(out)].sort() : null;
}

async function saveCfg(e) {
  e.preventDefault();
  const horas = parseHoras($('#cHoras').value);
  if (!horas) return toast('Revisá los horarios: usá el formato 8:00, 14:30, 20:30', null, null, true);
  const body = { brand: $('#cBrand').value.trim() || 'Mi agenda', sub: $('#cSub').value.trim(), ig: $('#cIg').value.trim(),
    loc: $('#cLoc').value.trim(), mes: $('#cMes').value, horas, acento: $('#cAcento').value, detalle: $('#cDetalle').value };
  try {
    const mesCambio = body.mes !== S.mes;
    S.cfg = (await api('PATCH', '/ajustes', body)).cfg;
    if (mesCambio) { range = 'all'; await load(body.mes); }
    applyTheme(S.cfg.acento, S.cfg.detalle);
    render(); toast('Ajustes guardados');
  } catch (err) { fail(err); }
}

async function importFile(e) {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  let data;
  try { data = JSON.parse(await file.text()); } catch { return toast('Ese archivo no es un respaldo válido', null, null, true); }
  ask('¿Restaurar respaldo?', 'Reemplaza todos los turnos actuales por los del archivo.', [['Cancelar', 'ghost'], ['Restaurar', '', () => {
    api('POST', '/respaldo', data).then(r => load(S.mes).then(() => { render(); toast(`Respaldo restaurado: ${r.turnos} turnos`); })).catch(fail);
  }]]);
}

function newLink() {
  ask('¿Generar un link nuevo?', 'El link viejo deja de funcionar y se cierran los demás celulares. Este queda abierto.', [['Cancelar', 'ghost'], ['Generar', '', () => {
    api('POST', '/link').then(r => {
      csrf = r.csrf;
      ask('Tu link nuevo', 'Guardalo en un lugar seguro, por ejemplo en tus mensajes destacados.', [
        ['Copiar', 'ghost', () => { navigator.clipboard?.writeText(r.link).then(() => toast('Link copiado'), () => toast('Mantené apretado el link para copiarlo')); return false; }],
        ['Listo', '']], r.link);
    }).catch(fail);
  }]]);
}

function wipeMonth() {
  const [y, m] = ym();
  ask(`¿Borrar los turnos de ${MESES[m - 1]}?`, 'Se borran todos los turnos y días cerrados de este mes. Conviene descargar un respaldo antes.', [['Cancelar', 'ghost'], ['Borrar', 'danger', () => {
    api('DELETE', `/meses/${S.mes}`).then(() => load(S.mes)).then(() => { render(); toast(`${MESES[m - 1]} ${y} quedó en blanco`); }).catch(fail);
  }]]);
}

/* ------------------------------------------------------------ 6. Colores
   Con 2 colores (principal y detalles) se derivan todos los demás,
   en claro y en oscuro, y se elige el color de texto que contrasta. */
const PALETAS = [
  ['Rosé', '#b77a7c', '#b8925a'], ['Nude', '#a9826a', '#8c6e4e'], ['Lila', '#8f76b3', '#c0a46b'],
  ['Fucsia', '#c2407a', '#d4a24c'], ['Navidad', '#b23a48', '#3f6f5a'], ['Pino', '#3f6f5a', '#c9a24a'],
  ['Celeste', '#5a8fb5', '#b9a27a'], ['Negro y oro', '#2f2a2b', '#c9a24a'],
];
const hex2rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const rgb2hex = c => '#' + c.map(v => pad(Math.round(v).toString(16))).join('');
const mix = (a, b, t) => { const x = hex2rgb(a), y = hex2rgb(b); return rgb2hex(x.map((v, i) => v + (y[i] - v) * t)); };
const lum = h => { const [r, g, b] = hex2rgb(h).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
const darkQuery = matchMedia('(prefers-color-scheme: dark)');

function applyTheme(acento, detalle) {
  const dark = darkQuery.matches, v = {};
  if (dark) {
    v.bg = mix('#141012', acento, .12); v.card = mix('#211a1c', acento, .14);
    v.ink = mix('#f8eeec', acento, .08); v.rose2 = mix(v.card, acento, .35); v.line = mix(v.card, acento, .28);
  } else {
    v.bg = mix('#ffffff', acento, .16); v.card = mix('#ffffff', acento, .03);
    v.ink = mix('#2a1517', acento, .2); v.rose2 = mix(v.card, acento, .25); v.line = mix(v.card, acento, .2);
  }
  v.soft = mix(v.ink, v.bg, .38);
  v.rose = acento; v.gold = detalle;
  v.on = lum(acento) > .45 ? '#2a1517' : '#ffffff';
  const root = document.documentElement.style;
  for (const [k, val] of Object.entries(v)) root.setProperty('--' + k, val);
  $('meta[name=theme-color]')?.setAttribute('content', v.bg);
  // Bolitas de la guirnalda con los colores elegidos
  $('#ornMid')?.setAttribute('stop-color', mix('#ffffff', acento, .45));
  $('#ornEnd')?.setAttribute('stop-color', mix(acento, '#000000', .15));
  $('#ornGMid')?.setAttribute('stop-color', mix('#ffffff', detalle, .55));
  $('#ornGEnd')?.setAttribute('stop-color', mix(detalle, '#000000', .2));
}

function renderPalettes() {
  const a = $('#cAcento').value, d = $('#cDetalle').value;
  $('#palettes').innerHTML = PALETAS.map(([n, pa, pd], i) =>
    `<button type="button" class="pal" data-pal="${i}" aria-pressed="${pa === a && pd === d}"><i><b data-c="${pa}"></b><b data-c="${pd}"></b></i>${n}</button>`).join('');
  // Los colores de muestra se aplican por CSSOM (la CSP no permite style="" inline).
  $$('#palettes b[data-c]').forEach(b => { b.style.background = b.dataset.c; });
}

function previewColors() {
  applyTheme($('#cAcento').value, $('#cDetalle').value);
  renderPalettes();
}

/* ------------------------------------------------------------ 7. Recorrido guiado */
const PASOS = [
  { t: '¡Hola! Esta es tu agenda', x: 'Te muestro en un minuto cómo se usa. Podés volver a verlo cuando quieras desde Ajustes.' },
  { s: '#grid .slot', t: 'Marcar un turno', x: 'Tocá un horario y queda tildado como ocupado. Si lo tocás de nuevo, se libera.' },
  { s: '#grid .slot', t: 'Cargar los datos', x: 'Mantené apretado un horario para anotar nombre, celular, servicio, precio y si hizo la seña.' },
  { s: '#modeSeg', t: 'Modo cargar datos', x: 'Si preferís, activá esto y cada toque abre la ficha directamente.' },
  { s: '#grid .dh', t: 'Opciones del día', x: 'Tocá el número del día para cerrarlo (por ejemplo el 25) o ver sus turnos.' },
  { s: '#ranges', t: 'Elegí qué días mostrar', x: 'El mes entero o una semana. Una semana entra justo en una captura.' },
  { s: '#capBtn', t: 'Modo captura', x: 'Esconde los botones y los nombres de tus clientas. Sacás captura y la subís a tus historias.' },
  { s: '#tabs [data-v=turnos]', t: 'Tus turnos', x: 'La lista con celular, WhatsApp, seña y cuánto vas a cobrar en efectivo y transferencia.' },
  { s: '#tabs [data-v=ajustes]', t: 'Ajustes', x: 'Tu nombre, Instagram, horarios y los colores de la agenda. Todo se guarda solo.' },
];
let paso = 0;

function startTour() {
  if (view !== 'agenda') go('agenda');
  range = 'all'; renderAgenda();
  paso = 0; $('#tour').hidden = false; showStep();
}

async function showStep() {
  const p = PASOS[paso], spot = $('#tourSpot'), bub = $('#tourBubble');
  $('#tourStep').textContent = `${paso + 1} de ${PASOS.length}`;
  $('#tourTitle').textContent = p.t; $('#tourText').textContent = p.x;
  $('#tourPrev').hidden = paso === 0;
  $('#tourNext').textContent = paso === PASOS.length - 1 ? '¡A usarla!' : 'Siguiente';
  const el = p.s && $(p.s);
  if (!el) { spot.classList.add('center'); bub.style.top = '30%'; return; }
  spot.classList.remove('center');
  el.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  await sleep(350);
  placeTour(el);
}

function placeTour(el) {
  const r = el.getBoundingClientRect(), spot = $('#tourSpot'), bub = $('#tourBubble'), m = 6;
  Object.assign(spot.style, { left: r.left - m + 'px', top: r.top - m + 'px', width: r.width + m * 2 + 'px', height: r.height + m * 2 + 'px' });
  const bh = bub.offsetHeight, below = r.bottom + 14;
  bub.style.top = (below + bh < innerHeight - 8 ? below : Math.max(8, r.top - bh - 14)) + 'px';
}

function endTour() {
  $('#tour').hidden = true;
  if (!S.cfg.tour) { S.cfg.tour = true; api('PATCH', '/ajustes', { tour: true }).catch(() => {}); }
}

/* ------------------------------------------------------------ 8. Eventos e inicio */
function go(v) {
  view = v;
  $$('.view').forEach(s => s.hidden = s.id !== 'v-' + v);
  $$('#tabs button').forEach(b => b.setAttribute('aria-current', b.dataset.v === v));
  scrollTo(0, 0);
  render();
}

function bindAgenda() {
  const grid = $('#grid');
  let longPressed = false, timer = null;
  const isCap = () => document.body.classList.contains('cap');
  // Mantener apretado = abrir la ficha (550 ms)
  grid.addEventListener('pointerdown', e => {
    const s = e.target.closest('.slot');
    if (!s || isCap()) return;
    longPressed = false;
    timer = setTimeout(() => { longPressed = true; navigator.vibrate?.(20); openTurno(s.dataset.k); }, 550);
  });
  ['pointerup', 'pointerleave', 'pointercancel', 'scroll'].forEach(ev => grid.addEventListener(ev, () => clearTimeout(timer)));
  grid.addEventListener('pointermove', e => { if (Math.abs(e.movementX) + Math.abs(e.movementY) > 6) clearTimeout(timer); });
  grid.addEventListener('contextmenu', e => { if (e.target.closest('.slot')) e.preventDefault(); });
  grid.addEventListener('click', e => {
    if (isCap()) return;
    const s = e.target.closest('.slot');
    if (s) {
      if (longPressed) { longPressed = false; return; }
      return mode === 'data' ? openTurno(s.dataset.k) : toggleSlot(s.dataset.k);
    }
    const h = e.target.closest('.dh');
    if (h) dayMenu(h.dataset.day);
  });
  $('#ranges').addEventListener('click', e => { const b = e.target.closest('[data-r]'); if (b) { range = b.dataset.r; renderAgenda(); } });
  const setMode = m => { mode = m; $('#mMark').setAttribute('aria-pressed', m === 'mark'); $('#mData').setAttribute('aria-pressed', m === 'data'); renderAgenda(); };
  $('#mMark').onclick = () => setMode('mark');
  $('#mData').onclick = () => setMode('data');
}

function dayMenu(k) {
  const closed = !!S.closed[k], d = +k.slice(8), n = S.cfg.horas.filter(h => S.t[`${k}|${h}`]).length;
  ask(`Día ${d}`, closed ? 'Este día está cerrado.' : `${n} de ${S.cfg.horas.length} horarios agendados.`, [
    [closed ? 'Abrir día' : 'Cerrar día', 'ghost', () => toggleDay(k)],
    ['Ver turnos', '', () => {
      $('#fromToday').checked = false; go('turnos');
      requestAnimationFrame(() => $(`[data-group="${k}"]`)?.scrollIntoView({ behavior: 'smooth' }));
    }]]);
}

function bindCapture() {
  const ex = $('#exitCap');
  let t;
  const peek = () => { ex.classList.remove('gone'); clearTimeout(t); t = setTimeout(() => ex.classList.add('gone'), 2200); };
  $('#capBtn').onclick = () => {
    document.body.classList.add('cap'); ex.hidden = false; peek(); scrollTo(0, 0);
    document.documentElement.requestFullscreen?.().catch(() => {});
    toast('Listo para la captura. Tocá la pantalla para ver el botón de salir.');
  };
  ex.onclick = e => {
    e.stopPropagation(); document.body.classList.remove('cap'); ex.hidden = true;
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  };
  document.addEventListener('click', e => { if (document.body.classList.contains('cap') && e.target !== ex) peek(); });
}

function bindTurnos() {
  const list = $('#list');
  list.addEventListener('click', e => {
    const p = e.target.closest('[data-sena]');
    if (p) return toggleSena(p.dataset.sena);
    if (e.target.closest('a')) return;
    const r = e.target.closest('[data-open]');
    if (r) openTurno(r.dataset.open);
  });
  list.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.dataset.open) openTurno(e.target.dataset.open); });
  ['#q', '#onlyNoSena', '#fromToday'].forEach(s => $(s).addEventListener('input', renderTurnos));
}

function bindSheet() {
  $('#fTurno').addEventListener('submit', saveTurno);
  $('#fCancel').onclick = () => $('#dTurno').close();
  $('#fFree').onclick = freeFromSheet;
  $('#fSenaM').addEventListener('input', e => { if (+e.target.value > 0) $('#fSena').checked = true; });
  $$('#fPago [data-p]').forEach(b => b.onclick = () => setPago(b.dataset.p));
}

function bindAjustes() {
  $('#cfgForm').addEventListener('submit', saveCfg);
  $('#palettes').addEventListener('click', e => {
    const b = e.target.closest('[data-pal]');
    if (!b) return;
    const [, a, d] = PALETAS[+b.dataset.pal];
    $('#cAcento').value = a; $('#cDetalle').value = d; previewColors();
  });
  $('#cAcento').addEventListener('input', previewColors);
  $('#cDetalle').addEventListener('input', previewColors);
  $('#bFile').addEventListener('change', importFile);
  $('#bLink').onclick = newLink;
  $('#bWipe').onclick = wipeMonth;
  $('#bTour').onclick = startTour;
}

function bindTour() {
  $('#tourNext').onclick = () => { if (paso < PASOS.length - 1) { paso++; showStep(); } else endTour(); };
  $('#tourPrev').onclick = () => { if (paso > 0) { paso--; showStep(); } };
  $('#tourSkip').onclick = endTour;
  addEventListener('resize', () => { if (!$('#tour').hidden) { const p = PASOS[paso]; const el = p.s && $(p.s); if (el) placeTour(el); } });
}

async function init() {
  renderGarland();
  bindAgenda(); bindCapture(); bindTurnos(); bindSheet(); bindAjustes(); bindTour();
  $('#tabs').addEventListener('click', e => { const b = e.target.closest('[data-v]'); if (b) go(b.dataset.v); });
  darkQuery.addEventListener('change', () => S.cfg && applyTheme(S.cfg.acento, S.cfg.detalle));
  try {
    await load();
    render();
    if (!S.cfg.tour) setTimeout(startTour, 400);   // primera vez: recorrido automático
  } catch (e) {
    $('#grid').innerHTML = `<p class="empty">${esc(e.message)}</p>`;
  }
}

init();
})();
