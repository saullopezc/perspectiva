// -----------------------------------------------------------------------------
// video.js — Navegacion por fotogramas y captura desde <video> (sin re-codificar:
// se copia el fotograma decodificado por el navegador a un canvas).
// Author: Saul López
// Date:   2026-11-13
// Modified By:   Saul López
// Modified Date: 2026-12-17
// -----------------------------------------------------------------------------
"use strict";
window.RP = window.RP || {};

// pts (mediaTime) del fotograma presentado; lo actualiza requestVideoFrameCallback. Es null desde que se busca otro
// instante hasta que el navegador confirma el fotograma nuevo: en un equipo lento el aviso llega tarde, o llega antes el
// del fotograma anterior, y darlo por bueno rotulaba la captura con un numero que no era el suyo.
RP.ptsPresentado = null;
let busqueda = null; // [de, a] de la ultima busqueda de la herramienta; vale hasta la siguiente (pueden llegar varios avisos viejos)
// Aviso de un fotograma anterior a la busqueda `de` -> `a`: un fotograma nunca empieza despues del instante que se ve,
// asi que al avanzar el nuevo es posterior a `de` y al retroceder no pasa de `a`. Comparar solo con el ultimo pts conocido
// no basta: si un aviso tarda mas que el limite de espera, llega durante el paso siguiente y lo rotulaba con su numero
RP.ptsViejo = (pts, de, a) => (a < de ? pts > a + 1e-3 : pts <= de + 1e-4);
RP.reiniciarPts = () => { RP.ptsPresentado = busqueda = null; };
RP.anotarPts = (pts) => {
  if (busqueda && RP.ptsViejo(pts, ...busqueda)) return false;
  RP.ptsPresentado = pts; return true;
};
// Al reproducir, o al buscar con los controles del navegador, lo que se presente ya no responde a la busqueda de la herramienta
RP.seguirBusqueda = (video) => {
  video.addEventListener("play", RP.reiniciarPts);
  video.addEventListener("seeking", () => { if (!busqueda || Math.abs(video.currentTime - busqueda[1]) > 3e-3) RP.reiniciarPts(); });
};
const hayRVFC = typeof HTMLVideoElement !== "undefined" && "requestVideoFrameCallback" in HTMLVideoElement.prototype;
const esperarPresentacion = (video) => new Promise((ok) => {
  if (!hayRVFC) return ok(null);
  let id = 0;
  const limite = setTimeout(() => { video.cancelVideoFrameCallback(id); ok(RP.ptsPresentado); }, 400);
  const aviso = (_, m) => {
    if (RP.anotarPts(m.mediaTime)) { clearTimeout(limite); ok(m.mediaTime); } else id = video.requestVideoFrameCallback(aviso);
  };
  id = video.requestVideoFrameCallback(aviso);
});

// Busca t y espera a que el fotograma correspondiente se presente; devuelve su pts (o null: vale currentTime)
RP.irA = async (video, t) => {
  t = Math.max(0, Math.min(video.duration || t, t));
  if (Math.abs(video.currentTime - t) < 1e-4) return RP.ptsPresentado;
  busqueda = [Math.max(video.currentTime, RP.ptsPresentado ?? 0), t]; RP.ptsPresentado = null;
  const presentado = esperarPresentacion(video);
  await new Promise((ok) => { video.addEventListener("seeked", ok, { once: true }); video.currentTime = t; });
  return presentado;
};

// Indice del fotograma que se ve en el instante t. Vale para los dos significados de mediaTime:
// Chromium da el pts del fotograma (a veces redondeado al ms: 0.133 -> 3.99 fotogramas) y Firefox
// el instante buscado (p. ej. el centro, 4.5). floor con 0.05 de holgura acierta en ambos.
// Con `tiempos` (instante de cada fotograma, del contenedor) es exacto aunque los fps sean variables;
// sin ellos se supone un ritmo constante de `fps`.
RP.indiceFotograma = (t, fps, tiempos) => {
  if (!tiempos?.length) return Math.floor(t * fps + 0.05);
  const n = tiempos.length, x = t + 0.05 * (n > 1 ? (tiempos[n - 1] - tiempos[0]) / (n - 1) : 1 / fps);
  let lo = 0, hi = n - 1; // ultimo k con tiempos[k] <= x
  while (lo < hi) { const m = (lo + hi + 1) >> 1; if (tiempos[m] <= x) lo = m; else hi = m - 1; }
  return lo;
};
// Instante en el CENTRO del fotograma k (nunca en su frontera)
RP.centroFotograma = (k, fps, tiempos) => {
  if (!tiempos?.length) return (k + 0.5) / fps;
  k = Math.max(0, Math.min(tiempos.length - 1, k));
  const sig = tiempos[k + 1] ?? tiempos[k] + (k ? tiempos[k] - tiempos[k - 1] : 1 / fps);
  return (tiempos[k] + sig) / 2;
};
// Paso de +-n fotogramas: al centro del fotograma destino
RP.pasoFotograma = (video, n, fps, tiempos) => {
  const k = RP.indiceFotograma(RP.ptsPresentado ?? video.currentTime, fps, tiempos);
  return RP.irA(video, RP.centroFotograma(k + n, fps, tiempos));
};

RP.capturar = async (video, t) => {
  const pts = t != null ? await RP.irA(video, t) : RP.ptsPresentado;
  const c = document.createElement("canvas");
  c.width = video.videoWidth; c.height = video.videoHeight;
  const cx = c.getContext("2d");
  cx.drawImage(video, 0, 0);
  const datos = cx.getImageData(0, 0, c.width, c.height);
  return { canvas: c, datos, t: pts ?? video.currentTime, tSolicitado: video.currentTime, pts,
    sha256Pixeles: await RP.sha256(datos.data.buffer.slice(0)) };
};

RP.miniatura = (fuente, alto = 40) => {
  const c = document.createElement("canvas"), w = fuente.width || fuente.videoWidth, h = fuente.height || fuente.videoHeight;
  c.height = alto; c.width = Math.max(1, Math.round((w * alto) / h));
  c.getContext("2d").drawImage(fuente, 0, 0, c.width, c.height);
  return c.toDataURL("image/jpeg", 0.7);
};
