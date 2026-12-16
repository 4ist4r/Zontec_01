// Lo que comparten las páginas que resuelven: hablar con el motor y enseñar el resultado.
import { montar, esc } from './solucion.js?v=f36d1e2b';

export const $ = i => document.getElementById(i);
const lista = v => `<ul>${v.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
export const avisar = (titulo, html = '') => { $('aviso').innerHTML = titulo ? `<div class="aviso"><b>${titulo}</b>${html}</div>` : ''; };
export const estado = t => { $('estado').textContent = t; };

const w = new Worker('motor.worker.js?v=f36d1e2b', { type: 'module' }), espera = new Map();
let n = 0;
export let listo = false;
w.onmessage = ({ data: d }) => {
  if (d.estado) estado(d.estado + (listo ? '' : ' La primera vez tarda un poco más.'));
  else if (d.listo) { listo = true; estado(''); }
  else if (d.fallo) { estado(''); avisar('No se ha podido cargar el motor.', `<span>Comprueba la conexión y vuelve a cargar la página. (${esc(d.fallo)})</span>`); }
  else if (espera.has(d.id)) { const [si, no] = espera.get(d.id); espera.delete(d.id); d.error ? no(new Error(d.error)) : si(d.r); }
};
w.onerror = () => { estado(''); avisar('No se ha podido arrancar el motor.', '<span>Comprueba la conexión y usa una versión reciente de Chrome, Edge, Firefox o Safari.</span>'); };
export const pedir = (orden, dato) => new Promise((si, no) => { espera.set(++n, [si, no]); w.postMessage({ id: n, orden, dato }); });

export function limpiar() { avisar(''); $('sol').innerHTML = ''; $('bajar').hidden = true; }

// r: respuesta del motor; consejo: qué puede hacer el alumno si no se entiende
export function mostrar(r, consejo) {
  if (r.svg && r.resuelto) {
    const url = svg => URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }));
    const urls = new Map([[r.pasos.length, url(r.svg)]]);
    montar($('sol'), {
      titulo: 'Resolución', verificacion: r.comprobaciones.join('/'), resultados: r.resultados,
      pasos: [{ texto: r.entendido.length ? 'Datos: ' + r.entendido.join(', ') : 'Datos de la lámina' }, ...r.pasos.map(texto => ({ texto }))],
      imagen: async k => { if (!urls.has(k)) urls.set(k, url(await pedir('paso', k))); return urls.get(k); },
    });
    $('bajar').hidden = false;
    if (r.sin_reconocer.length) avisar('Resuelto solo en parte. Esto se ha quedado sin resolver:', lista(r.sin_reconocer));
  } else if (r.svg) avisar('La solución no ha pasado la comprobación numérica, así que no la enseño.', '<span>Revisa los datos.</span>');
  else avisar('No sé resolver este ejercicio.', (r.error ? `<span>${esc(r.error)}</span>` : '')
    + (r.sin_reconocer.length ? '<span>No he sabido interpretar:</span>' + lista(r.sin_reconocer) : '') + `<span>${consejo}</span>`);
}

$('bajar').onclick = async e => {
  const b = e.target.closest('button');
  if (!b) return;
  b.disabled = true;
  try {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([await pedir('archivo', b.dataset.f)]));
    a.download = 'lamina.' + b.dataset.f;
    a.click();
  } catch (err) { avisar('No se ha podido crear el archivo.', `<span>${esc(err.message)}</span>`); }
  b.disabled = false;
};
