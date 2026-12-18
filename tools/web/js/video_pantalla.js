// -----------------------------------------------------------------------------
// video_pantalla.js — Video en pantalla completa con navegacion y captura: el
// marco del video (no el <video> solo, cuya pantalla completa nativa oculta los
// botones) pasa a pantalla completa con una barra propia: -1 / +1 fotograma,
// Capturar, fotograma y tiempo, aviso de la ultima captura y salir. Teclas:
// flechas = fotograma, C = capturar, Esc = salir. Si el navegador no deja poner
// un elemento en pantalla completa (iPhone), el marco ocupa la ventana con CSS.
// Los botones de la barra pulsan los del bloque Video: el paso, el numero de
// fotograma y el registro de la captura son los mismos (app.js).
// Author: Saul López
// Date:   2026-12-17
// -----------------------------------------------------------------------------
"use strict";

(() => {
  const marco = $("videoMarco"), barra = $("barraPC");
  const activa = () => marco.classList.contains("pc");
  const nativa = () => (document.fullscreenElement || document.webkitFullscreenElement) === marco;

  async function entrar() {
    marco.classList.add("pc");
    const pedir = marco.requestFullscreen || marco.webkitRequestFullscreen;
    try { if (pedir) await pedir.call(marco); } catch { /* sin permiso o sin soporte: queda la ventana completa por CSS */ }
    marco.classList.toggle("pcVentana", !nativa());
    copiarIndicador(); $("btnPCSalir").focus();
  }
  async function salir() {
    if (nativa()) { try { await (document.exitFullscreen || document.webkitExitFullscreen).call(document); } catch { /* ya salio */ } }
    marco.classList.remove("pc", "pcVentana"); $("btnPantallaCompleta").focus();
  }
  // salir con Esc o el gesto del navegador: el marco vuelve a su sitio
  const alCambiar = () => { if (activa() && !nativa() && !marco.classList.contains("pcVentana")) marco.classList.remove("pc"); };
  document.addEventListener("fullscreenchange", alCambiar);
  document.addEventListener("webkitfullscreenchange", alCambiar);

  // el indicador de la barra es copia del del bloque Video (mostrarT en app.js)
  const copiarIndicador = () => { $("fotPC").textContent = $("tVideo").textContent; };
  new MutationObserver(copiarIndicador).observe($("tVideo"), { childList: true, characterData: true, subtree: true });

  const pulsar = (id) => $(id).onclick();
  async function capturar() {
    const n = fuentes.length; await pulsar("btnCapturar");
    const F = fuentes.length > n ? F0() : null;
    $("avisoPC").textContent = F ? `capturado fot. ${F.origen.fotograma} · ${F.origen.t.toFixed(3)} s` : "sin captura";
  }

  $("btnPantallaCompleta").onclick = entrar;
  $("btnPCSalir").onclick = salir;
  $("btnPCAnt").onclick = () => pulsar("btnFotAnt");
  $("btnPCSig").onclick = () => pulsar("btnFotSig");
  $("btnPCCapturar").onclick = capturar;
  barra.addEventListener("pointerdown", (e) => e.stopPropagation()); // que no llegue al lienzo

  // en pantalla completa las teclas son del video, antes que las de los puntos (app.js)
  window.addEventListener("keydown", (e) => {
    if (!activa()) return;
    const accion = { ArrowLeft: () => pulsar("btnFotAnt"), ArrowRight: () => pulsar("btnFotSig"), c: capturar, C: capturar, Escape: salir }[e.key];
    if (!accion) return;
    e.preventDefault(); e.stopImmediatePropagation(); accion();
  }, true);
})();
