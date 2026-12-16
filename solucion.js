// Una solución paso a paso: la lámina y la lista de pasos, sincronizadas.
const el = html => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstChild; };
export const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// d: {titulo, enunciado, verificacion, resultados, pasos: [{texto}], imagen: async k => url}
export function montar(caja, d) {
  const n = d.pasos.length - 1;
  const raiz = el(`<div class="solucion">
    <div class="papel"><img alt="Lámina resuelta"></div>
    <div class="guion">
      <div class="cabeza"><h3>${esc(d.titulo)}</h3>${d.enunciado ? `<p class="enunciado">${esc(d.enunciado)}</p>` : ''}
        <span class="ok">${esc(d.verificacion)} comprobaciones numéricas correctas</span></div>
      <div class="mandos"><button class="boton" data-m="-1">Anterior</button><button class="boton principal" data-m="1">Siguiente paso</button></div>
      <ol class="pasos">${d.pasos.map((p, i) => `<li><button data-k="${i}"><b>${i || '·'}</b><span>${esc(p.texto)}</span></button></li>`).join('')}</ol>
      ${d.resultados?.length ? `<details><summary>Resultados y medidas</summary><ul class="resultados">${d.resultados.map(r => `<li${/^\s/.test(r) ? ' class="sub"' : ''}>${esc(r)}</li>`).join('')}</ul></details>` : ''}
    </div></div>`);
  caja.replaceChildren(raiz);
  const q = s => raiz.querySelector(s), img = q('img');
  let k = n, turno = 0;

  async function ir(nuevo) {
    k = Math.max(0, Math.min(n, nuevo));
    raiz.querySelectorAll('.pasos li').forEach((li, i) => {
      li.className = i === k ? 'actual' : i < k ? 'hecho' : '';
      if (i === k) li.firstChild.setAttribute('aria-current', 'step'); else li.firstChild.removeAttribute('aria-current');
    });
    q('[data-m="-1"]').disabled = k === 0;
    q('[data-m="1"]').disabled = k === n;
    const t = ++turno, url = await d.imagen(k);
    if (t !== turno) return;
    img.src = url;
    img.alt = k ? `Lámina hasta el paso ${k}` : 'Lámina con los datos';
  }
  raiz.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (b) ir(b.dataset.k ? +b.dataset.k : k + +b.dataset.m);
  });
  ir(k);
}
