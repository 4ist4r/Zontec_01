import { esc } from './solucion.js?v=f36d1e2b';

export const catalogo = () => fetch('ejercicios/ejercicios.json').then(r => r.json());
export const ficha = f => `<a class="ficha" href="ejercicio.html?id=${encodeURIComponent(f.id)}">
  <div class="mini"><img loading="lazy" alt="" src="ejercicios/${f.id}/${f.miniatura}"></div>
  <div class="txt"><h3>${esc(f.titulo)}</h3><p>${esc(f.resumen)}</p></div></a>`;
export const deFicha = f => ({
  ...f,
  imagen: async k => `ejercicios/${f.id}/${f.pasos[k].img}`,
});
