#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# qa_video_pantalla.py — QA en navegador real del video en pantalla completa con
# navegacion y captura (video_pantalla.js): la barra propia aparece, ocupa la
# pantalla, -1 / +1 fotograma y las flechas mueven exactamente un fotograma, la
# captura (boton y tecla C) rotula el fotograma presentado con los mismos pixeles
# que buscarlo, y se sale con el boton, con el gesto del navegador o con Esc.
# Se repite simulando un navegador sin pantalla completa de elementos (iPhone):
# el marco ocupa la ventana por CSS. Video con fps variables (vfr.mp4): el
# numero de fotograma sale de la tabla de tiempos.
#
# Uso:  [QA_NAV=firefox] .venv-qa/bin/python tests/web/qa_video_pantalla.py DIR_MUESTRAS
#       DIR_MUESTRAS: DIR_BASE/muestras de tests/web/generar_insumos.py (vfr.mp4)
# Author: Saul López
# Date:   2026-12-17
# -----------------------------------------------------------------------------
import os
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
HTML = RAIZ / "tools" / "web" / "perspectiva.html"
CHROME = Path.home() / ".cache/ms-playwright/chromium-1243/chrome-linux64/chrome"
NAV = os.environ.get("QA_NAV", "chromium")
SALIDA = RAIZ / "_local" / "qa" / f"{datetime.now():%Y%m%d_%H%M%S}_web_video_pantalla_{NAV}"
SIN_API = (
    "Element.prototype.requestFullscreen = undefined; Element.prototype.webkitRequestFullscreen = undefined;"
)
res = []


def caso(grupo, nombre, ok, detalle=""):
    res.append({"grupo": grupo, "control": nombre, "ok": bool(ok), "detalle": str(detalle)[:400]})
    print(f"{'OK   ' if ok else 'FALLO'} [{grupo}] {nombre}  {detalle}")


def estado(pg):
    return pg.evaluate(
        """() => { const m = document.getElementById('videoMarco'), r = m.getBoundingClientRect(),
          b = document.getElementById('barraPC').getBoundingClientRect();
          return { pc: m.classList.contains('pc'), ventana: m.classList.contains('pcVentana'),
            nativa: (document.fullscreenElement || document.webkitFullscreenElement) === m,
            cubre: Math.abs(r.width - innerWidth) < 2 && Math.abs(r.height - innerHeight) < 2 && r.top < 1 && r.left < 1,
            barra: b.height > 0, fot: +document.getElementById('fotPC').textContent.split(' ')[1],
            fotBloque: +document.getElementById('tVideo').textContent.split(' ')[1], n: fuentes.length,
            aviso: document.getElementById('avisoPC').textContent }; }"""
    )


def esperar(pg, expr, arg):
    # sin excepcion: si no llega, lo dira el caso que lo comprueba
    try:
        pg.wait_for_function(expr, arg=arg, timeout=5000)
    except PlaywrightTimeout:
        pass


def esperar_fot(pg, k):
    esperar(pg, "(k) => +document.getElementById('fotPC').textContent.split(' ')[1] === k", k)


def recorrido(pg, grupo, video):
    errores = []
    pg.on("pageerror", lambda e: errores.append(f"pageerror: {e}"))
    pg.goto(HTML.as_uri())
    pg.wait_for_timeout(800)
    pg.set_input_files("#archivo", str(video))
    pg.wait_for_function("() => video.readyState >= 2", timeout=15000)
    caso(grupo, "fuera de pantalla completa la barra propia no se ve", not estado(pg)["barra"], estado(pg))

    pg.click("#btnPantallaCompleta")
    pg.wait_for_function("() => document.getElementById('videoMarco').classList.contains('pc')")
    pg.wait_for_timeout(300)
    e = estado(pg)
    modo = "nativa" if e["nativa"] else "ventana (CSS)" if e["ventana"] else "ninguna"
    caso(
        grupo,
        f"entra en pantalla completa ({modo}) y el marco ocupa toda la pantalla",
        e["pc"] and e["cubre"],
        e,
    )
    caso(grupo, "la barra propia se ve en pantalla completa", e["barra"], e)

    for _ in range(3):
        pg.click("#btnPCSig")
    esperar_fot(pg, 3)
    e = estado(pg)
    caso(
        grupo,
        "1 fot. > x3 desde el 0: fotograma 3, igual en la barra y en el bloque",
        e["fot"] == e["fotBloque"] == 3,
        e,
    )
    vistos = []
    for accion, k in (("ArrowRight", 4), ("ArrowRight", 5), ("ArrowLeft", 4), ("#btnPCAnt", 3)):
        pg.click(accion) if accion.startswith("#") else pg.keyboard.press(accion)
        esperar_fot(pg, k)
        vistos.append(estado(pg)["fot"])
    caso(grupo, "flechas -> -> <- y boton < : 4, 5, 4, 3", vistos == [4, 5, 4, 3], vistos)

    n = estado(pg)["n"]
    pg.click("#btnPCCapturar")
    esperar(pg, "(n) => fuentes.length > n", n)
    pg.keyboard.press("c")
    esperar(pg, "(n) => fuentes.length > n + 1", n)
    caps = pg.evaluate("(n) => fuentes.slice(n).map((F) => [F.origen.fotograma, F.sha256])", n)
    ref = pg.evaluate(
        """async () => { const T = vActual().archivo.meta.video.tiempos; await RP.irA(video, RP.centroFotograma(3, 1, T));
          return (await RP.capturar(video, null)).sha256Pixeles; }"""
    )
    e = estado(pg)
    caso(
        grupo, "Capturar y tecla C: dos capturas rotuladas fotograma 3", [c[0] for c in caps] == [3, 3], caps
    )
    caso(
        grupo,
        "la captura tiene los pixeles del fotograma 3 buscado por su instante",
        all(c[1] == ref for c in caps),
        caps,
    )
    caso(grupo, "la barra avisa de la captura", "capturado fot. 3" in e["aviso"], e["aviso"])
    caso(grupo, "sigue en pantalla completa tras capturar", e["pc"] and e["cubre"], e)

    if e["nativa"]:  # el usuario sale con el gesto del navegador (Esc nativo): el marco vuelve a su sitio
        pg.evaluate("() => document.exitFullscreen()")
        pg.wait_for_timeout(300)
        e = estado(pg)
        caso(
            grupo,
            "al salir con el gesto del navegador el marco vuelve a su sitio",
            not e["pc"] and not e["barra"],
            e,
        )
        pg.click("#btnPantallaCompleta")
        pg.wait_for_function("() => document.getElementById('videoMarco').classList.contains('pc')")
        pg.wait_for_timeout(300)
        pg.click("#btnPCSalir")
    else:
        pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)
    e = estado(pg)
    caso(
        grupo,
        f"sale con {'el boton salir' if modo == 'nativa' else 'Esc'}: sin pantalla completa ni barra",
        not e["pc"] and not e["nativa"] and not e["barra"],
        e,
    )
    pg.keyboard.press("ArrowRight")
    pg.wait_for_timeout(300)
    caso(
        grupo,
        "fuera de pantalla completa las flechas ya no mueven el video",
        estado(pg)["fotBloque"] == 3,
        estado(pg),
    )
    caso(grupo, "sin errores de JS", not errores, errores[:5])
    return modo


def main(dir_muestras):
    video = Path(dir_muestras).resolve() / "vfr.mp4"
    SALIDA.mkdir(parents=True)
    with sync_playwright() as p:
        nav = (
            p.firefox.launch(headless=True)
            if NAV == "firefox"
            else p.chromium.launch(
                **({"executable_path": str(CHROME)} if CHROME.exists() else {}), headless=True
            )
        )
        modo = recorrido(nav.new_page(viewport={"width": 1280, "height": 800}), "pantalla", video)
        pg = nav.new_page(viewport={"width": 390, "height": 844})  # movil sin pantalla completa de elementos
        pg.add_init_script(SIN_API)
        modo_movil = recorrido(pg, "sin API (movil)", video)
        caso(
            "sin API (movil)",
            "sin la API cae en la ventana completa por CSS",
            modo_movil == "ventana (CSS)",
            modo_movil,
        )
        nav.close()
    fallos = [x for x in res if not x["ok"]]
    (SALIDA / "REPORTE.md").write_text(
        f"# QA video en pantalla completa — {NAV} (modo: {modo})\n\n{len(res)} casos, {len(fallos)} fallos\n\n"
        "| grupo | control | resultado | detalle |\n|---|---|---|---|\n"
        + "\n".join(
            f"| {x['grupo']} | {x['control']} | {'OK' if x['ok'] else 'FALLO'} | {x['detalle'].replace('|', '/')} |"
            for x in res
        )
        + "\n"
    )
    print(f"\n{len(res)} casos, {len(fallos)} fallos -> {SALIDA}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
