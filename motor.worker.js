// El motor de Diédrico (Python) dentro del navegador. El enunciado no sale del dispositivo.
import { loadPyodide } from 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs';

let py, m, conVision = false;
const avisar = estado => postMessage({ estado });
const callado = { messageCallback() {} };
const listo = (async () => {
  avisar('Descargando Python para el navegador…');
  py = await loadPyodide();
  avisar('Descargando las librerías de cálculo y dibujo…');
  await py.loadPackage(['numpy', 'sympy', 'matplotlib', 'pydantic'], callado);
  avisar('Arrancando el motor geométrico…');
  const r = await fetch(new URL('motor/diedrico.zip?v=f36d1e2b', import.meta.url));
  if (!r.ok) throw new Error('No se ha podido descargar el motor');
  py.unpackArchive(await r.arrayBuffer(), 'zip', { extractDir: '/motor' });
  py.runPython('import sys; sys.path.insert(0, "/motor")');
  m = py.pyimport('motor_web');
  postMessage({ listo: true });
})();
listo.catch(e => postMessage({ fallo: String(e.message || e) }));

self.onmessage = async ({ data: { id, orden, dato } }) => {
  try {
    await listo;
    let r;
    if (orden === 'resolver') r = JSON.parse(m.resolver_enunciado(dato));
    else if (orden === 'paso') r = m.paso(dato);
    else if (orden === 'foto') {
      if (!conVision) {
        avisar('Descargando el lector de imágenes…');
        await py.loadPackage('opencv-python', callado);
        conVision = true;
      }
      avisar('Buscando la línea de tierra, los puntos y las trazas…');
      const u = py.toPy(dato.bytes);
      r = JSON.parse(m.foto_analizar(u, dato.rotacion, dato.esquinas ? JSON.stringify(dato.esquinas) : undefined));
      u.destroy();
      for (const k of ['jpeg', 'foto', 'texto']) { const b = m.foto_imagen(k); r[k] = b.toJs(); b.destroy(); }
    }
    else if (orden === 'texto') r = m.foto_texto(dato);
    else if (orden === 'elementos') r = JSON.parse(m.foto_elementos(dato));
    else if (orden === 'resolver_foto') r = JSON.parse(m.foto_resolver(dato.texto, JSON.stringify(dato.lt), JSON.stringify(dato.marcas), JSON.stringify(dato.tipos), dato.solido));
    else if (orden === 'archivo') {
      if (dato === 'dxf') {
        await py.loadPackage('micropip', callado);
        await py.pyimport('micropip').install('ezdxf');
      }
      const b = m.archivo(dato);
      r = b.toJs();
      b.destroy();
    }
    postMessage({ id, r });
  } catch (e) {
    postMessage({ id, error: String(e.message || e).trim().split('\n').pop() });
  }
};
