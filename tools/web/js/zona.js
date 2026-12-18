// -----------------------------------------------------------------------------
// zona.js — Medidas de la zona marcada (p. ej. la placa) en un fotograma: nitidez
// (varianza del laplaciano de la luminancia) y fraccion de pixeles quemados, solo
// dentro del poligono de sus esquinas; y la eleccion del mejor fotograma: el mas
// nitido entre los poco quemados (la nitidez sola premia los bordes de lo quemado).
// Funciones puras (sin DOM): se prueban en Node.
// Author: Saul López
// Date:   2026-12-17
// -----------------------------------------------------------------------------
"use strict";
window.RP = window.RP || {};

// punto dentro de un poligono (rayo horizontal)
RP.dentroPoligono = (x, y, P) => {
  let d = false;
  for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
    const [xi, yi] = P[i], [xj, yj] = P[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) d = !d;
  }
  return d;
};

// d: RGBA de W x H; P: esquinas de la zona. Devuelve { px, nitidez, quemado (0-1) }. El laplaciano solo se
// cuenta donde el pixel y sus 4 vecinos estan dentro y ninguno quemado (el borde de lo quemado no es nitidez).
RP.medirZona = (d, W, H, P, umbral = 250) => {
  if (!P || P.length < 3) return { px: 0, nitidez: 0, quemado: 0 };
  const xs = P.map((p) => p[0]), ys = P.map((p) => p[1]);
  const x0 = Math.max(0, Math.floor(Math.min(...xs))), x1 = Math.min(W - 1, Math.ceil(Math.max(...xs)));
  const y0 = Math.max(0, Math.floor(Math.min(...ys))), y1 = Math.min(H - 1, Math.ceil(Math.max(...ys)));
  if (x1 < x0 || y1 < y0) return { px: 0, nitidez: 0, quemado: 0 };
  const bw = x1 - x0 + 1, bh = y1 - y0 + 1, L = new Float32Array(bw * bh), ok = new Uint8Array(bw * bh);
  let px = 0, q = 0;
  for (let j = 0; j < bh; j++) for (let i = 0; i < bw; i++) {
    if (!RP.dentroPoligono(x0 + i + 0.5, y0 + j + 0.5, P)) continue;
    const o = ((y0 + j) * W + x0 + i) * 4, k = j * bw + i;
    L[k] = 0.299 * d[o] + 0.587 * d[o + 1] + 0.114 * d[o + 2]; px++;
    if (d[o] >= umbral || d[o + 1] >= umbral || d[o + 2] >= umbral) q++; else ok[k] = 1;
  }
  let n = 0, s = 0, s2 = 0;
  for (let j = 1; j < bh - 1; j++) for (let i = 1; i < bw - 1; i++) {
    const k = j * bw + i;
    if (!ok[k] || !ok[k - 1] || !ok[k + 1] || !ok[k - bw] || !ok[k + bw]) continue;
    const v = 4 * L[k] - L[k - 1] - L[k + 1] - L[k - bw] - L[k + bw]; n++; s += v; s2 += v * v;
  }
  return { px, nitidez: n ? s2 / n - (s / n) ** 2 : 0, quemado: px ? q / px : 0 };
};

// indice del mejor fotograma de medidas [{ px, nitidez, quemado }]: el mas nitido con quemado <= maxQuemado;
// si ninguno lo cumple, el menos quemado. -1 si no hay ninguno con zona
RP.mejorFotograma = (medidas, maxQuemado = 0.2) => {
  const con = medidas.map((m, i) => [m, i]).filter(([m]) => m && m.px > 0);
  if (!con.length) return -1;
  const limpios = con.filter(([m]) => m.quemado <= maxQuemado);
  if (limpios.length) return limpios.reduce((a, b) => (b[0].nitidez > a[0].nitidez ? b : a))[1];
  return con.reduce((a, b) => (b[0].quemado < a[0].quemado ? b : a))[1];
};
