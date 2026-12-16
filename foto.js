// De una foto a los datos: hoja enderezada, enunciado leído y cada elemento señalado sobre el dibujo.
import { $, pedir, mostrar, avisar, limpiar, estado } from './cliente.js?v=f36d1e2b';
import { esc } from './solucion.js?v=f36d1e2b';

const LT = { clave: 'LT', rotulo: 'LT', tipo: 'recta', de: 'lt', texto: 'la línea de tierra' };
let foto = null;      // bytes de la foto, ya reducida
let giro = 0;
let hoja = null;      // lo que ha encontrado el motor
let elementos = [];   // qué hay que señalar, según el enunciado
let extras = [];      // lo que añade el alumno
let marcas = {};      // clave → posición en mm; las puestas a mano llevan manual: true
let fuera = new Set();// «no está en la lámina»
let actual = null;    // clave que se está señalando
let primero = null;   // primer extremo de una recta puesta a mano
let solido = false;
let esquinas = null;  // mientras se ajusta la hoja
let turno = 0;

// ---------------------------------------------------------------- foto
$('archivo').onchange = async e => {
  const f = e.target.files[0];
  e.target.value = '';
  if (!f) return;
  try {
    // el navegador abre también HEIC si puede y aplica la orientación del móvil
    const b = await createImageBitmap(f), k = Math.min(1, 2400 / Math.max(b.width, b.height)), c = document.createElement('canvas');
    c.width = Math.round(b.width * k); c.height = Math.round(b.height * k);
    c.getContext('2d').drawImage(b, 0, 0, c.width, c.height);
    foto = new Uint8Array(await (await new Promise(r => c.toBlob(r, 'image/jpeg', .93))).arrayBuffer());
  } catch { avisar('No se puede abrir esa imagen.', '<span>Prueba con una foto en JPG o PNG.</span>'); return; }
  giro = 0; extras = []; $('texto').value = '';
  $('elegir').textContent = 'Cambiar de foto';
  await analizar(null, true);
};

async function analizar(esq, leer) {
  limpiar();
  $('mesa').classList.add('ocupada');
  estado('Preparando la foto…');
  try { hoja = await pedir('foto', { bytes: foto, rotacion: giro, esquinas: esq }); }
  catch (e) { estado(''); $('mesa').classList.remove('ocupada'); avisar('No se ha podido analizar la foto.', `<span>${esc(e.message)}</span>`); return; }
  $('mesa').classList.remove('ocupada');
  $('mesa').hidden = false;
  esquinas = null; marcas = {}; fuera = new Set(); actual = null; primero = null;
  if (hoja.lt) marcas.LT = { x1: hoja.lt.x_inicio, y1: hoja.lt.y, x2: hoja.lt.x_fin, y2: hoja.lt.y };
  ponerImagen(hoja.jpeg, hoja.ancho, hoja.alto);
  estado('');
  pintar();
  if (leer) leerTexto(); else actualizar();
}

function ponerImagen(bytes, ancho, alto) {
  const i = $('imagen');
  URL.revokeObjectURL(i.src);
  i.src = URL.createObjectURL(new Blob([bytes], { type: 'image/jpeg' }));
  i.style.aspectRatio = `${ancho} / ${alto}`;
  $('capa').setAttribute('viewBox', `0 0 ${ancho} ${alto}`);
}

// ---------------------------------------------------------------- enunciado
async function leerTexto() {
  const mio = ++turno, nota = $('notatexto');
  nota.textContent = 'Leyendo el enunciado de la foto…';
  let t = '';
  try {
    const { createWorker } = (await import('https://cdn.jsdelivr.net/npm/tesseract.js@7.0.0/dist/tesseract.esm.min.js')).default;
    const w = await createWorker('spa');
    const { data } = await w.recognize(new Blob([hoja.texto], { type: 'image/png' }));
    await w.terminate();
    t = await pedir('texto', data.text);
  } catch (e) { console.warn('Sin lector de texto:', e); }
  if (mio !== turno) return;
  if ($('texto').value.trim()) nota.textContent = 'Comprueba que está completo.';
  else if (t.length > 25) {
    $('texto').value = t;
    nota.textContent = 'Leído de la foto. Compáralo con la lámina y corrige lo que haga falta.';
    $('texto').style.height = Math.min($('texto').scrollHeight + 4, 360) + 'px';
  } else nota.textContent = 'No he podido leerlo en la foto. Escríbelo o pégalo tal como está en la lámina.';
  actualizar();
}

let reloj;
$('texto').oninput = () => { clearTimeout(reloj); reloj = setTimeout(actualizar, 500); };

async function actualizar() {
  const texto = $('texto').value.trim();
  if (!hoja || !texto) { $('bloque').hidden = true; elementos = []; pintar(); return; }
  const r = await pedir('elementos', texto);
  elementos = r.elementos;
  solido = r.pide_solido;
  for (const k of Object.keys(marcas)) if (!marcas[k].manual && k !== 'LT') delete marcas[k];
  for (const [k, m] of Object.entries(r.propuesta)) marcas[k] ??= m;
  $('bloque').hidden = false;
  actual = null;
  siguiente();
}

// ---------------------------------------------------------------- señalar
const todos = () => [LT, ...elementos, ...extras.filter(x => !elementos.some(e => e.clave === x.clave))];
const dudosa = m => m && !m.manual && m.confianza < .8;

function siguiente() {
  primero = null;
  actual = todos().find(e => !marcas[e.clave] && !fuera.has(e.clave))?.clave ?? null;
  pintar();
}

$('elementos').onclick = e => {
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.no) { const k = b.dataset.no; delete marcas[k]; fuera.add(k); siguiente(); return; }
  actual = actual === b.dataset.k && marcas[actual] ? null : b.dataset.k;
  primero = null;
  fuera.delete(b.dataset.k);
  pintar();
  if (actual && innerWidth <= 900) document.querySelector('.hoja').scrollIntoView({ behavior: 'smooth', block: 'start' });
};

$('sumar').onclick = () => {
  const n = $('nombre').value.trim(), [de, p] = $('clase').value.split('.');
  if (!/^[A-Za-zα-ω]\d?$/.test(n)) { $('nombre').focus(); return; }
  const N = de === 'recta' ? n : n.toUpperCase(), clave = `${N}.${p}`, prima = p === 'v' ? '′' : '';
  if (!todos().some(x => x.clave === clave)) extras.push({ clave, de, tipo: de === 'punto' ? 'punto' : 'recta', rotulo: (de === 'plano' ? N : N.toLowerCase()) + prima, texto: $('clase').selectedOptions[0].textContent.toLowerCase().replace(/ de una? \w+$/, ` de ${N}`) });
  $('nombre').value = '';
  fuera.delete(clave);
  actual = clave;
  pintar();
};

const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
function aRecta(s, p) {
  const dx = s.x2 - s.x1, dy = s.y2 - s.y1, t = Math.max(0, Math.min(1, ((p.x - s.x1) * dx + (p.y - s.y1) * dy) / (dx * dx + dy * dy)));
  return Math.hypot(p.x - s.x1 - t * dx, p.y - s.y1 - t * dy);
}
const cerca = (v, f, r) => { let m = null, d = r; for (const x of v) if (f(x) < d) { d = f(x); m = x; } return m; };

$('capa').onclick = e => {
  if (esquinas) return;
  const c = $('capa').getBoundingClientRect(), mm = hoja.ancho / c.width;
  const p = { x: (e.clientX - c.left) * mm, y: (e.clientY - c.top) * mm };
  const radio = Math.max(4, Math.min(14, 22 * mm));  // un dedo no acierta al milímetro
  if (!actual) {  // sin nada pendiente: tocar un rótulo lo selecciona para cambiarlo
    const k = cerca(Object.keys(marcas), k => 'x' in marcas[k] ? dist(marcas[k], p) : aRecta(marcas[k], p) + 2, radio);
    if (k) { actual = k; pintar(); }
    return;
  }
  const el = todos().find(x => x.clave === actual);
  let m;
  if (el.tipo === 'punto') {
    const fines = hoja.lineas.flatMap(s => [{ x: s.x1, y: s.y1 }, { x: s.x2, y: s.y2 }]);
    m = cerca(hoja.marcas, q => dist(q, p), radio) ?? cerca(fines, q => dist(q, p), radio * .6) ?? p;
    m = { x: m.x, y: m.y };
  } else {
    const s = primero ? null : cerca(hoja.lineas, s => aRecta(s, p), radio * .7);
    if (s) m = { ...s };
    else if (!primero) { primero = p; pintar(); return; }
    else if (dist(primero, p) < 5) return;
    else m = { x1: primero.x, y1: primero.y, x2: p.x, y2: p.y };
  }
  marcas[actual] = { ...m, manual: true };
  siguiente();
};

// ---------------------------------------------------------------- dibujo
function pintar() {
  if (esquinas) { pintarEsquinas(); return; }
  const lista = todos();
  let s = primero ? `<circle class="pto act" cx="${primero.x}" cy="${primero.y}" r="1.6"/>` : '';
  if (actual && hoja) s += hoja.marcas.length < 25 ? hoja.marcas.map(m => `<circle class="pista" cx="${m.x}" cy="${m.y}" r="2.6"/>`).join('') : '';
  for (const e of lista) {
    const m = marcas[e.clave];
    if (!m) continue;
    const c = (e.clave === actual ? 'act' : dudosa(m) ? 'duda' : '') + (e.clave === 'LT' ? ' lt' : '');
    if ('x' in m) s += `<circle class="pto ${c}" cx="${m.x}" cy="${m.y}" r="2.4"/><text class="${c}" x="${m.x + 3.4}" y="${m.y + (e.clave.endsWith('.v') ? -3 : 6.5)}">${esc(e.rotulo)}</text>`;
    else {
      const lejos = !hoja.lt || Math.abs(m.y1 - hoja.lt.y) > Math.abs(m.y2 - hoja.lt.y) ? [m.x1, m.y1, m.x2, m.y2] : [m.x2, m.y2, m.x1, m.y1];
      s += `<line class="rec ${c}" x1="${m.x1}" y1="${m.y1}" x2="${m.x2}" y2="${m.y2}"/><text class="${c}" x="${lejos[0] * .85 + lejos[2] * .15 + 2}" y="${lejos[1] * .85 + lejos[3] * .15 - 2}">${esc(e.rotulo)}</text>`;
    }
  }
  $('capa').innerHTML = s;
  $('elementos').innerHTML = lista.map(e => {
    const m = marcas[e.clave], no = fuera.has(e.clave);
    const est = no ? 'No está en la lámina' : !m ? 'Sin señalar' : dudosa(m) ? 'No estoy seguro: compruébalo' : m.manual ? 'Señalado por ti' : 'Encontrado';
    return `<div class="elem ${e.clave === actual ? 'act' : no ? 'no' : !m ? 'falta' : dudosa(m) ? 'duda' : 'bien'}"><button data-k="${e.clave}" aria-pressed="${e.clave === actual}"><b>${esc(e.rotulo)}</b><span>${esc(e.texto[0].toUpperCase() + e.texto.slice(1))}<small>${est}</small></span></button>${e.clave === 'LT' || no ? '' : `<button class="quitar" data-no="${e.clave}" aria-label="${esc(e.rotulo)} no está en la lámina" title="No está en la lámina">×</button>`}</div>`;
  }).join('') + (solido ? `<div class="elem ${hoja?.solido ? 'bien' : 'falta'}"><p><b>◯</b><span>El sólido dibujado<small>${hoja?.solido ? { cono: 'Cono', tronco_cono: 'Tronco de cono', cilindro: 'Cilindro' }[hoja.solido.tipo] + ' encontrado' : 'No lo he encontrado en la foto'}</small></span></p></div>` : '');
  const a = lista.find(e => e.clave === actual), falta = lista.some(e => !marcas[e.clave] && !fuera.has(e.clave));
  $('ahora').innerHTML = a ? (primero ? `Ahora toca el otro extremo de <b>${esc(a.rotulo)}</b>` : `Toca <b>${esc(a.rotulo)}</b>, ${esc(a.texto)}`)
    : elementos.length ? 'Todo señalado. Toca un elemento si quieres cambiarlo.' : '';
  $('ahora').classList.toggle('pide', !!a);
  $('notadatos').textContent = elementos.length ? 'Mira en la lámina que cada letra está en su sitio. Toca un dato de la lista para cambiarlo.'
    : 'En el enunciado no he encontrado qué está dibujado. Añádelo abajo, en «Falta algún dato».';
  $('ir').disabled = falta || !marcas.LT;
}

$('ampliar').onclick = () => {
  const v = $('lienzo').parentElement, x = v.scrollLeft + v.clientWidth / 2, y = v.scrollTop + v.clientHeight / 2, si = $('lienzo').classList.toggle('grande');
  $('ampliar').setAttribute('aria-pressed', si);
  $('ampliar').textContent = si ? 'Reducir' : 'Ampliar';
  v.scrollTo((si ? 2 * x : x / 2) - v.clientWidth / 2, (si ? 2 * y : y / 2) - v.clientHeight / 2);
};
$('girar').onclick = () => { giro = (giro + 90) % 360; analizar(null, !$('texto').value.trim()); };

// ---------------------------------------------------------------- esquinas de la hoja
$('ajustar').onclick = () => {
  if (esquinas) { const q = esquinas; analizar(q, !$('texto').value.trim()); $('ajustar').textContent = 'Ajustar hoja'; return; }
  esquinas = hoja.esquinas.map(p => [...p]);
  ponerImagen(hoja.foto, ...hoja.foto_px);
  $('ajustar').textContent = 'Aplicar';
  pintar();
};
function pintarEsquinas() {
  const r = hoja.foto_px[0] / 26, p = esquinas.map(q => q.join(',')).join(' ');
  $('capa').innerHTML = `<polygon class="borde" points="${p}" stroke-width="${r / 6}"/>` + esquinas.map((q, i) => `<circle class="asa" data-i="${i}" cx="${q[0]}" cy="${q[1]}" r="${r}" stroke-width="${r / 6}"/>`).join('');
  $('ahora').textContent = 'Arrastra cada círculo hasta una esquina del papel y pulsa «Aplicar».';
  $('ahora').classList.add('pide');
}
$('capa').addEventListener('pointerdown', e => {
  const i = e.target.dataset?.i;
  if (!esquinas || i === undefined) return;
  e.preventDefault();
  $('capa').setPointerCapture(e.pointerId);
  const mover = ev => {
    const c = $('capa').getBoundingClientRect(), [w, h] = hoja.foto_px;
    esquinas[i] = [Math.max(0, Math.min(w, (ev.clientX - c.left) / c.width * w)), Math.max(0, Math.min(h, (ev.clientY - c.top) / c.height * h))];
    pintar();
  };
  const fin = () => { $('capa').removeEventListener('pointermove', mover); };
  $('capa').addEventListener('pointermove', mover);
  $('capa').addEventListener('pointerup', fin, { once: true });
  $('capa').addEventListener('pointercancel', fin, { once: true });
});

// ---------------------------------------------------------------- resolver
$('ir').onclick = async () => {
  limpiar();
  $('ir').disabled = true;
  estado('Resolviendo y comprobando…');
  const dadas = {}, tipos = {};
  for (const e of todos()) if (marcas[e.clave] && e.clave !== 'LT') { dadas[e.clave] = marcas[e.clave]; tipos[e.clave.slice(0, -2)] = e.de; }
  const l = marcas.LT, lt = { y: (l.y1 + l.y2) / 2, x_inicio: Math.min(l.x1, l.x2), x_fin: Math.max(l.x1, l.x2) };
  const texto = $('texto').value.trim();
  try {
    const r = await pedir('resolver_foto', { texto, lt, marcas: dadas, tipos, solido: solido && !!hoja.solido });
    estado('');
    mostrar(r, 'Comprueba que el enunciado está completo y que cada dato está en su sitio.');
    if (r.svg && r.resuelto && (!hoja.hoja || !hoja.completa) && /\d ?mm/.test(texto)) $('aviso').insertAdjacentHTML('beforeend', '<div class="aviso nota"><span>No se ve el borde entero del papel, así que he supuesto que la imagen es una hoja A4. Si el enunciado da medidas en milímetros, pulsa «Ajustar hoja» o haz la foto con la hoja completa.</span></div>');
    ($('aviso').firstChild ?? $('sol')).scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (e) { estado(''); avisar('No se puede resolver con estos datos.', `<span>${esc(e.message)}</span>`); }
  $('ir').disabled = false;
};
