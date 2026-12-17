// -----------------------------------------------------------------------------
// caracteres.js — Analisis caracter a caracter de la comparacion por sintesis en
// varios fotogramas del mismo video. Para cada posicion del texto de la plantilla
// prueba sus candidatas (formato GT o el patron de la 1.a linea de candidatas) en
// cada fotograma, solo con los pixeles de ese caracter que no estan quemados, y
// combina: NCC media, votos (fotogramas en que queda primera), margen y empate.
// Un fotograma sin datos para un caracter (fuera de la imagen o casi todo quemado)
// no cuenta para ese caracter; un clic en su celda lo excluye o lo vuelve a incluir.
// La vista muestra, por posicion, los pixeles de cada fotograma y su media, y por
// candidata el glifo limpio superpuesto a los pixeles y la candidata degradada.
// No es una probabilidad: ordena hipotesis segun los pixeles.
// Usa el estado de app.js y las funciones de comparar.js.
// Author: Saul López
// Date:   2026-12-17
// -----------------------------------------------------------------------------
"use strict";

const MAX_FOTOS_CARACTER = 24;   // fotogramas analizados como mucho (los mas cercanos al actual)
const MIN_UTIL_CARACTER = 0.25;  // fraccion minima de pixeles utiles del caracter para que cuente
const ALTO_CELDA = 44, TOP_CARACTER = 5;
let ultimoPorCaracter = null, estadoCaracteres = null;

const numFot = (G) => (G.origen && Number.isFinite(G.origen.fotograma) ? G.origen.fotograma : null);
const etiquetaFot = (G) => (numFot(G) !== null ? `fot. ${numFot(G)}` : G.nombre);

// el actual y los fotogramas del mismo video (mismo SHA-256 y tamano) que tienen geometria, los mas cercanos primero
function fotogramasParaCaracteres(F) {
  if (!F.origen || !F.origen.sha256Video) return [F];
  const n0 = numFot(F) ?? 0, dist = (G) => Math.abs((numFot(G) ?? n0) - n0);
  const mismos = fuentes.filter((G) => G === F || (G.origen && G.origen.sha256Video === F.origen.sha256Video && G.w === F.w && G.h === F.h && esquinas(G).length === 4));
  return mismos.sort((a, b) => dist(a) - dist(b)).slice(0, MAX_FOTOS_CARACTER).sort((a, b) => (numFot(a) ?? 0) - (numFot(b) ?? 0));
}

function analizarPorCaracter() {
  const base = $("plantilla").value.toUpperCase().trim();
  if (!base) throw new Error("escribe en la plantilla el texto aproximado y acercalo");
  const idx = [...base].map((c, i) => (c.trim() ? i : -1)).filter((i) => i >= 0);
  const linea = $("candidatos").value.split(/\n|,/).map((s) => s.trim()).find(Boolean) || "";
  const opciones = RP.opcionesPorPosicion(base, linea);
  if (opciones.length !== idx.length) throw new Error("el patron de candidatas no tiene la longitud del texto de la plantilla");
  const params = plantillaParams(), modelo = modeloDegradacion(), fots = fotogramasParaCaracteres(F0());
  const puntos = idx.map(() => []), vistas = idx.map(() => []), info = [];
  for (const G of fots) {
    let ctx;
    try { ctx = contextoSintesis(base, params, G); } catch (e) {
      info.push({ fuente: G.nombre, fotograma: numFot(G), error: e.message });
      idx.forEach((_, i) => { puntos[i].push(null); vistas[i].push(null); });
      continue;
    }
    const a = ajustarPlantilla(base, params, modelo, ctx, true, true), r0 = puntuar(ctx, base, a.params, modelo, true);
    info.push({ fuente: G.nombre, fotograma: numFot(G), ncc: +r0.ncc.toFixed(4), quemados: ctx.quemados, enRegion: ctx.enRegion });
    idx.forEach((si, i) => {
      // utiles frente al area entera del caracter: una letra que se sale de la imagen no cuenta por la tira que queda dentro
      const ch = r0.chars[i], v = { G, ctx, params: a.params, base, caja: ch ? ch.caja : null, n: ch ? ch.n : 0, nTotal: ch ? Math.round(Math.max(ch.area, ch.nTotal)) : 0 };
      if (!ch || v.nTotal < 4 || v.n / v.nTotal < MIN_UTIL_CARACTER) { puntos[i].push(null); vistas[i].push({ ...v, sinDatos: true }); return; }
      const sc = {}, mods = {};
      for (const c of opciones[i]) {
        const txt = base.slice(0, si) + c + base.slice(si + 1), r = puntuar(ctx, txt, a.params, modelo, true);
        sc[c] = r.chars[i].ncc; mods[c] = r.mod;
      }
      puntos[i].push(sc); vistas[i].push({ ...v, mods });
    });
  }
  return { base, idx, opciones, puntos, vistas, info, excluidos: idx.map(() => new Set()), modelo, quemados: { excluir: $("sinQuemados").checked, umbral: +$("umbralQuemado").value } };
}

// agrega con las exclusiones del usuario y deja el resultado para el registro JSON
function agregarCaracteres(E) {
  const pp = E.puntos.map((fs, i) => fs.map((s, k) => (E.excluidos[i].has(k) ? null : s)));
  E.agregado = RP.agregarPorCaracter(pp);
  ultimoPorCaracter = {
    base: E.base, modelo: E.modelo, quemados: E.quemados, minUtil: MIN_UTIL_CARACTER, fotogramas: E.info,
    posiciones: E.agregado.map((a, i) => ({
      posicion: i + 1, opciones: E.opciones[i].length, conDatos: a.conDatos, total: a.total, margen: a.margen === null ? null : +a.margen.toFixed(4), empate: a.empate,
      sinDatos: E.vistas[i].map((v, k) => (v && v.sinDatos ? E.info[k].fotograma ?? E.info[k].fuente : null)).filter((x) => x !== null),
      excluidosPorUsuario: [...E.excluidos[i]].map((k) => E.info[k].fotograma ?? E.info[k].fuente),
      ranking: a.ranking.slice(0, 10).map((x) => ({ c: x.c, ncc: +x.ncc.toFixed(4), votos: x.votos })),
    })),
    nota: "NCC media por caracter con solo sus pixeles utiles; votos = fotogramas en que la candidata queda primera. Ordena hipotesis; no es una probabilidad.",
  };
}

// ---------------------------------------------------------------- vista
// caja del caracter con margen, en coordenadas de la salida
const cajaVista = (c) => { const m = 0.15 * (c.y1 - c.y0); return { x0: c.x0 - m, x1: c.x1 + m, y0: c.y0 - m, y1: c.y1 + m }; };

// muestrea en la imagen original (vecino mas cercano: los pixeles tal cual) la caja del caracter a ancho x alto;
// estado 0 = util, 1 = quemado, 2 = fuera de la imagen. Con `mod`, muestrea tambien la candidata degradada
function muestrearCelda(v, ancho, alto, mod = null) {
  const { ctx, G } = v, b = cajaVista(v.caja), n = ancho * alto, gris = new Float32Array(n), estado = new Uint8Array(n), modelo = mod ? new Float32Array(n) : null;
  const d = G.datos.data;
  for (let py = 0; py < alto; py++) for (let px = 0; px < ancho; px++) {
    const q = py * ancho + px, [x, y] = RP.aplicarH(ctx.H, b.x0 + ((px + 0.5) / ancho) * (b.x1 - b.x0), b.y0 + ((py + 0.5) / alto) * (b.y1 - b.y0));
    const xi = Math.floor(x), yi = Math.floor(y);
    if (xi < 0 || yi < 0 || xi >= G.w || yi >= G.h) { estado[q] = 2; continue; }
    const o = (yi * G.w + xi) * 4;
    gris[q] = ctx.Wg[0] * d[o] + ctx.Wg[1] * d[o + 1] + ctx.Wg[2] * d[o + 2];
    if (ctx.util && (d[o] >= ctx.umbral || d[o + 1] >= ctx.umbral || d[o + 2] >= ctx.umbral)) estado[q] = 1;
    if (mod) {
      const i = Math.floor((xi - ctx.x0) / ctx.f), j = Math.floor((yi - ctx.y0) / ctx.f);
      modelo[q] = i >= 0 && j >= 0 && i < ctx.bw && j < ctx.bh ? ctx.signo * mod[j * ctx.bw + i] : 0; // en el sentido del gris observado
    }
  }
  return { gris, estado, modelo };
}
// lleva a 0-1 con el rango de los pixeles utiles
function normalizar(a, estado) {
  let lo = Infinity, hi = -Infinity;
  for (let q = 0; q < a.length; q++) if (!estado[q]) { lo = Math.min(lo, a[q]); hi = Math.max(hi, a[q]); }
  const s = hi > lo ? 1 / (hi - lo) : 0;
  return a.map((x) => (x - lo) * s);
}
function lienzoCelda(valores, estado, ancho, alto, escala) {
  const c = document.createElement("canvas"); c.width = ancho; c.height = alto;
  const x = c.getContext("2d"), im = x.createImageData(ancho, alto);
  for (let q = 0; q < ancho * alto; q++) {
    const px = q % ancho, py = Math.floor(q / ancho), o = q * 4;
    const rgb = estado[q] === 1 ? [190, 30, 30] : estado[q] === 2 ? ((px + py) % 6 < 3 ? [70, 70, 70] : [35, 35, 35]) : Array(3).fill(Math.round(255 * valores[q]));
    im.data.set([...rgb, 255], o);
  }
  x.putImageData(im, 0, 0);
  c.style.width = `${ancho * escala}px`; c.style.height = `${alto * escala}px`; c.style.imageRendering = "pixelated";
  return c;
}
// glifo limpio de la candidata, en la fuente de la plantilla, superpuesto en color a los pixeles observados
function superponerGlifo(lienzo, v, txt) {
  const b = cajaVista(v.caja), s = lienzo.width / (b.x1 - b.x0);
  const { lienzo: g } = RP.renderHipotesis(v.ctx.w * s, v.ctx.h * s, txt, v.params, "#22d3ee");
  const x = lienzo.getContext("2d"); x.globalAlpha = 0.45; x.drawImage(g, b.x0 * s, b.y0 * s, (b.x1 - b.x0) * s, (b.y1 - b.y0) * s, 0, 0, lienzo.width, lienzo.height); x.globalAlpha = 1;
  return lienzo;
}

function dibujarPosicion(E, i, cont) {
  cont.replaceChildren();
  const a = E.agregado[i], vs = E.vistas[i], ref = vs.find((v) => v && v.caja && !v.sinDatos) || vs.find((v) => v && v.caja);
  const cab = document.createElement("div"); cab.className = "cabCar";
  const top = a.ranking[0];
  cab.textContent = `posicion ${i + 1} · ${E.opciones[i].length} candidatas · ${a.conDatos} de ${a.total} fotogramas con datos`
    + (!a.conDatos ? " · SIN DATOS: ningun fotograma tiene este caracter con pixeles utiles"
      : ` · 1.a «${top.c}» NCC ${top.ncc.toFixed(3)}` + (a.margen === null ? "" : a.empate ? ` · EMPATE (margen ${a.margen.toFixed(3)})` : ` · margen ${a.margen.toFixed(3)}`));
  cont.appendChild(cab);
  if (!ref) return;
  const b = cajaVista(ref.caja), alto = ALTO_CELDA, ancho = Math.max(4, Math.round((alto * (b.x1 - b.x0)) / (b.y1 - b.y0))), esc = 2;
  // pixeles de cada fotograma y su media
  const fila = document.createElement("div"); fila.className = "filaCar";
  const suma = new Float32Array(ancho * alto), cuenta = new Uint16Array(ancho * alto);
  vs.forEach((v, k) => {
    const fig = document.createElement("figure"), cap = document.createElement("figcaption");
    const excl = E.excluidos[i].has(k);
    if (!v || !v.caja) { cap.textContent = `${E.info[k].fotograma ?? "?"} error`; fig.appendChild(cap); fila.appendChild(fig); return; }
    const m = muestrearCelda(v, ancho, alto), val = normalizar(m.gris, m.estado);
    if (!v.sinDatos && !excl) for (let q = 0; q < val.length; q++) if (!m.estado[q]) { suma[q] += val[q]; cuenta[q]++; }
    const cv = lienzoCelda(val, m.estado, ancho, alto, esc);
    fig.className = v.sinDatos ? "sinDatos" : excl ? "excluido" : "";
    fig.title = v.sinDatos ? `${etiquetaFot(v.G)}: sin datos (${v.n} de ${v.nTotal} px utiles)` : `${etiquetaFot(v.G)}: ${v.n} de ${v.nTotal} px utiles · clic: ${excl ? "volver a incluir" : "excluir"} este fotograma para este caracter`;
    cap.textContent = numFot(v.G) ?? k + 1;
    fig.append(cv, cap);
    if (!v.sinDatos) fig.onclick = () => { excl ? E.excluidos[i].delete(k) : E.excluidos[i].add(k); agregarCaracteres(E); dibujarPosicion(E, i, cont); };
    fila.appendChild(fig);
  });
  const est = Uint8Array.from(cuenta, (c) => (c ? 0 : 1)), media = Float32Array.from(suma, (s, q) => (cuenta[q] ? s / cuenta[q] : 0));
  const fm = document.createElement("figure"), cm = document.createElement("figcaption"); fm.className = "media";
  cm.textContent = "media"; fm.title = "media de los fotogramas con datos (cada uno llevado a 0-1); rojo = quemado en todos";
  fm.append(lienzoCelda(normalizar(media, est), est, ancho, alto, esc), cm); fila.appendChild(fm);
  cont.appendChild(fila);
  // candidatas: glifo superpuesto a los pixeles del fotograma con mas pixeles utiles, y la candidata degradada
  const vistaMejor = vs.map((v, k) => [v, k]).filter(([v, k]) => v && v.mods && !E.excluidos[i].has(k)).sort((p, q) => q[0].n - p[0].n)[0];
  if (!vistaMejor) return;
  const [vb] = vistaMejor, filaC = document.createElement("div"); filaC.className = "filaCar";
  for (const x of a.ranking.slice(0, TOP_CARACTER)) {
    const txt = vb.base.slice(0, E.idx[i]) + x.c + vb.base.slice(E.idx[i] + 1), m = muestrearCelda(vb, ancho, alto, vb.mods[x.c]);
    const obs = superponerGlifo(lienzoCelda(normalizar(m.gris, m.estado), m.estado, ancho, alto, esc), vb, txt);
    const sinEstado = new Uint8Array(m.estado.length).map((_, q) => (m.estado[q] === 2 ? 2 : 0));
    const deg = lienzoCelda(normalizar(m.modelo, sinEstado), sinEstado, ancho, alto, esc);
    const fig = document.createElement("figure"), cap = document.createElement("figcaption"); fig.className = "cand";
    fig.title = `«${x.c}»: glifo de la plantilla sobre los pixeles de ${etiquetaFot(vb.G)} · la misma candidata degradada como la foto · NCC media ${x.ncc.toFixed(4)} · primera en ${x.votos} de ${a.conDatos} fotogramas`;
    cap.textContent = `${x.c} ${x.ncc.toFixed(2)} · ${x.votos}/${a.conDatos}`;
    fig.append(obs, deg, cap); filaC.appendChild(fig);
  }
  cont.appendChild(filaC);
}

// la vista de la pagina en un solo lienzo, para el informe: una franja por posicion con su cabecera y sus celdas
function lienzoVistaCaracteres() {
  const filas = [...$("vistaCaracteres").querySelectorAll(".posCar")].map((p) => ({ t: p.querySelector(".cabCar").textContent, fs: [...p.querySelectorAll(".filaCar")].map((f) => [...f.querySelectorAll("canvas")]) }));
  const esc = 2, sep = 4, altoFila = ALTO_CELDA * esc + sep, anchoFila = (cs) => cs.reduce((s, c) => s + c.width * esc + sep, 0);
  const W = Math.max(400, ...filas.flatMap((f) => f.fs.map(anchoFila))), H = filas.reduce((s, f) => s + 16 + f.fs.length * altoFila, 0);
  const c = document.createElement("canvas"); c.width = W; c.height = Math.max(1, H);
  const x = c.getContext("2d"); x.fillStyle = "#141414"; x.fillRect(0, 0, W, H); x.imageSmoothingEnabled = false; x.font = "12px monospace";
  let y = 0;
  for (const f of filas) {
    x.fillStyle = "#e5e7eb"; x.fillText(f.t, 2, y + 12); y += 16;
    for (const cs of f.fs) { let xx = 0; for (const cv of cs) { x.drawImage(cv, xx, y, cv.width * esc, cv.height * esc); xx += cv.width * esc + sep; } y += altoFila; }
  }
  return c;
}

function mostrarCaracteres(E) {
  const raiz = $("vistaCaracteres"); raiz.replaceChildren();
  E.idx.forEach((_, i) => { const c = document.createElement("div"); c.className = "posCar"; raiz.appendChild(c); dibujarPosicion(E, i, c); });
}

$("btnPorCaracter").onclick = () => {
  $("infoCaracteres").textContent = "analizando...";
  setTimeout(() => { // deja pintar el aviso antes del calculo
    try {
      const t0 = performance.now(), E = analizarPorCaracter();
      agregarCaracteres(E); estadoCaracteres = E; mostrarCaracteres(E);
      const conError = E.info.filter((x) => x.error).length;
      $("infoCaracteres").textContent = `${E.info.length} fotograma(s) · ${E.idx.length} posiciones · ${(performance.now() - t0).toFixed(0)} ms`
        + (conError ? ` · ${conError} sin geometria utilizable` : "") + (E.quemados.excluir ? ` · quemados (>= ${E.quemados.umbral}) excluidos` : " · quemados incluidos")
        + " · NCC media con solo los pixeles utiles de cada caracter; votos = fotogramas en que queda primera. Ordena hipotesis, no es una probabilidad."
        + " Clic en la celda de un fotograma: excluirlo para ese caracter.";
    } catch (err) { $("infoCaracteres").textContent = "no se puede analizar: " + err.message; }
  }, 20);
};

// ---------------------------------------------------------------- zona de la placa en los fotogramas
// nitidez y quemados dentro de las esquinas de cada fotograma del mismo video, y el mejor (zona.js)
const MAX_QUEMADO_ZONA = 0.2;
let ultimaZona = null;
function medirZonaFotogramas() {
  const F = F0();
  if (!F || esquinas(F).length !== 4) throw new Error("marca primero las esquinas de la zona");
  const fots = F.origen && F.origen.sha256Video
    ? fuentes.filter((G) => G.origen && G.origen.sha256Video === F.origen.sha256Video && G.w === F.w && G.h === F.h && esquinas(G).length === 4).sort((a, b) => (numFot(a) ?? 0) - (numFot(b) ?? 0))
    : [F];
  const umbral = +$("umbralQuemado").value || 250, filas = fots.map((G) => ({ G, ...RP.medirZona(G.datos.data, G.w, G.h, esquinas(G), umbral) }));
  const im = RP.mejorFotograma(filas, MAX_QUEMADO_ZONA), mejor = im >= 0 ? filas[im].G : null;
  ultimaZona = { umbral, maxQuemado: MAX_QUEMADO_ZONA, mejor: mejor ? { fuente: mejor.nombre, fotograma: numFot(mejor) } : null,
    fotogramas: filas.map((f) => ({ fuente: f.G.nombre, fotograma: numFot(f.G), px: f.px, nitidez: +f.nitidez.toFixed(2), quemado: +f.quemado.toFixed(4) })) };
  $("tablaZonaT").hidden = false;
  $("tablaZona").innerHTML = filas.map((f, i) => `<tr data-i="${fuentes.indexOf(f.G)}" title="clic: ir a este fotograma"${i === im ? ' class="mejor"' : ""}><td>${escHtml(String(numFot(f.G) ?? f.G.nombre))}</td>`
    + `<td>${f.nitidez.toFixed(1)}</td><td>${(100 * f.quemado).toFixed(1)}</td><td>${i === im ? "★ mejor" : ""}</td></tr>`).join("");
  $("tablaZona").querySelectorAll("tr").forEach((tr) => (tr.onclick = () => seleccionar(+tr.dataset.i)));
  $("infoZona").textContent = `${filas.length} fotograma(s) · mejor: ${mejor ? etiquetaFot(mejor) : "ninguno"} (el mas nitido con <= ${MAX_QUEMADO_ZONA * 100} % de la zona quemada;`
    + " si ninguno, el menos quemado). La nitidez solo cuenta pixeles no quemados; sube tambien con el ruido.";
  return mejor;
}
$("btnMedirZona").onclick = () => { try { medirZonaFotogramas(); } catch (e) { $("infoZona").textContent = "no se puede medir: " + e.message; } };
$("btnMejorFot").onclick = () => {
  try { const G = medirZonaFotogramas(); if (G) seleccionar(fuentes.indexOf(G)); } catch (e) { $("infoZona").textContent = "no se puede medir: " + e.message; }
};
