#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# qa_controles.py — QA en navegador real de los controles que no cubrian las demas
# pruebas: teclado y gestos, coordenadas editables, plantilla (celdas, opacidad,
# desplazamiento, espaciado, paso fijo, negrita), degradacion en mosaico, escalas y
# contenidos de exportacion, copiar, ELA, mapas, video (fps a mano, paso del rango),
# alineado de la pila, formatos predefinidos y el ↺ de cada bloque. Cada grupo en su
# propia pagina, y cada caso con su control (un valor distinto que no debe coincidir).
#
# Uso:  [QA_NAV=firefox] .venv-qa/bin/python tests/web/qa_controles.py DIR_BASE
#       DIR_BASE: el directorio de tests/web/generar_insumos.py (muestras/, integridad/)
# Author: Saul López
# Date:   2026-12-13
# -----------------------------------------------------------------------------
import json
import os
import sys
from datetime import datetime
from itertools import pairwise
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
_HTML = os.environ.get(
    "QA_HTML", "perspectiva.html"
)  # absoluta: probar otra copia (p. ej. la carpeta publicada)
HTML = Path(_HTML) if os.path.isabs(_HTML) else RAIZ / "tools" / "web" / _HTML
CHROME = Path.home() / ".cache/ms-playwright/chromium-1243/chrome-linux64/chrome"
NAV = os.environ.get("QA_NAV", "chromium")
SALIDA = RAIZ / "_local" / "qa" / f"{datetime.now():%Y%m%d_%H%M%S}_web_controles_{NAV}"
res = []

# esquinas del rotulo de muestra_a, desordenadas (en orden: SI, SD, ID, II)
DESORDEN = [[288, 210], [140, 125], [290, 130], [138, 205]]
ORDEN = [[140, 125], [290, 130], [288, 210], [138, 205]]
# huella de la salida (pixeles de limpia) y de lo que se ve (lienzo de la salida, con la plantilla)
HUELLA = "() => limpia ? limpia.width + 'x' + limpia.height + ':' + Array.from(limpia.data).reduce((h, v, i) => (h * 31 + v + i) % 2147483647, 7) : null"
VISTA = "() => { const d = ctxS.getImageData(0, 0, cvS.width, cvS.height).data; let h = 7; for (let i = 0; i < d.length; i += 3) h = (h * 31 + d[i]) % 2147483647; return h; }"
PONER = "([s, v]) => { const el = document.querySelector(s); if (el.type === 'checkbox') el.checked = v; else el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); }"


def caso(grupo, nombre, ok, detalle=""):
    res.append({"grupo": grupo, "control": nombre, "ok": bool(ok), "detalle": str(detalle)[:500]})
    print(f"{'OK   ' if ok else 'FALLO'} [{grupo}] {nombre}  {detalle}")


def main(base):
    base = Path(base).resolve()
    M = base / "muestras"
    SALIDA.mkdir(parents=True)
    errores = []
    with sync_playwright() as p:
        nav = (
            p.firefox.launch(headless=True)
            if NAV == "firefox"
            else p.chromium.launch(
                **({"executable_path": str(CHROME)} if CHROME.exists() else {}), headless=True
            )
        )
        opciones = {"accept_downloads": True, "viewport": {"width": 1600, "height": 1000}}
        if NAV == "chromium":
            opciones["permissions"] = ["clipboard-read", "clipboard-write"]
        ctx = nav.new_context(**opciones)

        def pagina(imagenes, esquinas=None, completa=False):
            pg = ctx.new_page()
            pg.on("pageerror", lambda e: errores.append(f"pageerror: {e}"))
            pg.on("dialog", lambda dl: (errores.append(f"aviso: {dl.message}"), dl.dismiss()))
            pg.goto(HTML.as_uri())
            pg.wait_for_timeout(400)
            pg.evaluate(
                "() => document.querySelectorAll('#panel details.bloque').forEach((d) => (d.open = true))"
            )
            if imagenes:
                pg.set_input_files("#archivo", [str(i) for i in imagenes])
                pg.wait_for_function(f"() => archivos.length === {len(imagenes)}", timeout=15000)
                pg.evaluate("() => { if (fuentes.length) seleccionar(0); }")
            if completa:
                pg.click("label:has(input[name=modoGeo][value=completa])")
            elif esquinas:
                pg.evaluate(
                    "(E) => { F0().esquinas = E.map((p) => [...p]); dibujarFuente(); procesarYa(); }",
                    esquinas,
                )
            if completa or esquinas:
                pg.wait_for_function("() => limpia", timeout=10000)
            return pg

        def poner(pg, sel, v):
            pg.evaluate(PONER, [sel, v])
            pg.evaluate("() => procesarYa()")

        # ---------------- geometria, teclado y gestos
        pg = pagina([M / "muestra_a.png", M / "muestra_b.png"], DESORDEN)
        h_orden = pg.evaluate(HUELLA)
        orden = pg.evaluate("() => esquinas().map((p) => p.map(Math.round))")
        poner(pg, "#autoOrden", False)
        crudo = pg.evaluate("() => esquinas().map((p) => p.map(Math.round))")
        caso(
            "geometria",
            "ordenar desactivado: se usan las esquinas tal como se marcaron (y cambia la salida)",
            orden == ORDEN and crudo == DESORDEN and pg.evaluate(HUELLA) != h_orden,
            {"ordenadas": orden, "sin ordenar": crudo},
        )
        poner(pg, "#autoOrden", True)
        pg.evaluate("() => { sel = 0; document.activeElement.blur(); }")
        p0 = pg.evaluate("() => [...editables()[0]]")
        pg.keyboard.press("ArrowRight")
        pg.keyboard.press("ArrowRight")
        pg.keyboard.press("ArrowUp")
        pg.keyboard.press("Shift+ArrowDown")
        p1 = pg.evaluate("() => [...editables()[0]]")
        caso(
            "teclado",
            "flechas mueven el punto elegido 0.1 px; con Mayus, 1 px",
            abs(p1[0] - p0[0] - 0.2) < 1e-9 and abs(p1[1] - p0[1] - 0.9) < 1e-9,
            f"{p0} -> {p1}",
        )
        pg.evaluate("() => { editables()[0][0] -= 0.2; editables()[0][1] -= 0.9; sel = -1; procesarYa(); }")
        actual = []
        for tecla in ("PageDown", ",", "PageDown", "PageUp"):
            pg.keyboard.press(tecla)
            pg.wait_for_timeout(250)
            actual.append(pg.evaluate("() => actual"))
        caso(
            "teclado", "AvPag avanza y «,» y RePag retroceden en el carrusel", actual == [1, 0, 1, 0], actual
        )
        pg.keyboard.press("?")
        pg.wait_for_timeout(200)
        abierta = pg.evaluate("() => !document.getElementById('ayuda').hidden")
        pg.keyboard.press("Escape")
        caso(
            "teclado",
            "«?» abre la ayuda",
            abierta and pg.evaluate("() => document.getElementById('ayuda').hidden"),
        )
        # ventana de ayuda: enlace a Licencias (va a su seccion), enlace a GitHub (pestana nueva, sin acceso a esta) y ✕
        pg.click("#btnAyuda")
        pg.wait_for_timeout(300)
        pg.click("#irLicencias")
        pg.wait_for_timeout(400)
        lic = pg.evaluate(
            "() => { const s = document.getElementById('ay-licencias'), c = s.closest('#ayuda') || document.getElementById('ayuda'), r = s.getBoundingClientRect(); return r.top >= 0 && r.top < innerHeight; }"
        )
        gh = pg.evaluate(
            "() => { const a = [...document.querySelectorAll('#ayuda .cab a')].find((x) => x.textContent === 'GitHub'); return a && [a.href, a.target, a.rel]; }"
        )
        pg.click("#ayudaCerrar")
        cerrada = pg.evaluate("() => document.getElementById('ayuda').hidden")
        caso(
            "ayuda",
            "Licencias lleva a su seccion, GitHub abre en otra pestana con noopener y ✕ cierra",
            lic
            and gh
            and gh[0].startswith("https://github.com/")
            and gh[1] == "_blank"
            and "noopener" in gh[2]
            and cerrada,
            {"licencias a la vista": lic, "github": gh, "cerrada": cerrada},
        )
        poner(pg, "#zoomSalida", "8")
        pg.dblclick("#salidaWrap")
        pg.wait_for_timeout(300)
        z = pg.evaluate(
            "() => { const w = document.getElementById('salidaWrap'); return [+document.getElementById('zoomSalida').value, Math.max(0.25, Math.min(16, Math.min(w.clientWidth / limpia.width, w.clientHeight / limpia.height) * 0.98))]; }"
        )
        caso(
            "gestos",
            "doble clic en la salida la ajusta a la ventana",
            abs(z[0] - z[1]) < 1e-6 and z[0] != 8,
            z,
        )
        # coordenadas editables en el modo N puntos
        pg.click("label:has(input[name=modoGeo][value=control])")
        # 4 esquinas y el centro (cruce de las diagonales): con 5 puntos el ajuste deja residuo
        (x1, y1), (x2, y2), (x3, y3), (x4, y4) = ORDEN
        t = ((x1 - x2) * (y2 - y4) - (y1 - y2) * (x2 - x4)) / ((x1 - x3) * (y2 - y4) - (y1 - y3) * (x2 - x4))
        cinco = [*ORDEN, [x1 + t * (x3 - x1), y1 + t * (y3 - y1)]]
        pg.evaluate(
            "(E) => { const F = F0(), R = RP.REFERENCIAS_RECT(30, 15); F.control = E.map((p) => [...p]); F.controlRef = ['SI', 'SD', 'ID', 'II'].map((id) => ({ id, xy: R.find((r) => r.id === id).xy })).concat([{ id: 'manual', xy: [15, 7.5] }]); dibujarFuente(); procesarYa(); document.querySelector('#tablaPts').closest('details').open = true; }",
            cinco,
        )
        rms0 = pg.evaluate("() => F0().controlRes.rms")
        pg.evaluate(
            "() => { const e = document.querySelector('#tablaPts input[data-i=\"0\"][data-k=\"0\"]'); e.value = 150; e.dispatchEvent(new Event('change')); }"
        )
        pg.wait_for_timeout(300)
        r = pg.evaluate("() => ({ x: F0().control[0][0], rms: F0().controlRes.rms })")
        caso(
            "geometria",
            "N puntos: editar la X de un punto en la tabla lo mueve y cambia el residuo",
            r["x"] == 150 and abs(r["rms"] - rms0) > 0.5,
            {"antes": rms0, **r},
        )
        pg.close()

        # ---------------- plantilla: celdas, opacidad, negrita y paso fijo
        pg = pagina([M / "muestra_a.png"], ORDEN)
        pg.fill("#plantilla", "P123BCD")
        pg.wait_for_timeout(300)

        def columnas_distintas(a, b):  # columnas de la fila 2 donde las dos vistas difieren, agrupadas
            return pg.evaluate(
                "([a, b]) => { let n = 0, dentro = false; for (let x = 0; x < a.length; x++) { const d = a[x] !== b[x]; if (d && !dentro) n++; dentro = d; } return n; }",
                [a, b],
            )

        fila = "() => Array.from(ctxS.getImageData(0, 2, cvS.width, 1).data.filter((_, i) => i % 4 === 0))"
        sin = pg.evaluate(fila)
        lineas = {}
        for n in ("4", "7"):
            poner(pg, "#nCeldas", n)
            poner(pg, "#celdas", True)
            lineas[n] = columnas_distintas(sin, pg.evaluate(fila))
            poner(pg, "#celdas", False)
        caso(
            "plantilla",
            "celdas: n celdas dibujan n - 1 lineas (4 -> 3, 7 -> 6)",
            lineas == {"4": 3, "7": 6},
            lineas,
        )
        pg.fill("#plantilla", "")
        pg.wait_for_timeout(200)
        vacia = pg.evaluate(VISTA)
        pg.fill("#plantilla", "P123BCD")
        vistas = {}
        for op in ("0", "50", "100"):
            poner(pg, "#opPlantilla", op)
            vistas[op] = pg.evaluate(VISTA)
        caso(
            "plantilla",
            "opacidad 0 = sin plantilla; 50 y 100 distintas",
            vistas["0"] == vacia and vistas["50"] != vacia and vistas["50"] != vistas["100"],
        )
        poner(pg, "#opPlantilla", "70")
        v0 = pg.evaluate(VISTA)
        poner(pg, "#negritaTxt", False)  # viene activada
        caso(
            "plantilla",
            "negrita: quitarla llega a la plantilla y cambia lo que se ve",
            pg.evaluate("() => plantillaParams().negrita") is False and pg.evaluate(VISTA) != v0,
        )
        poner(pg, "#negritaTxt", True)
        # medidas sobre el dibujo de la plantilla (cajas de cada caracter y caja de la tinta), con un alto de texto
        # que cabe en el lienzo: al 55 % por defecto las 7 letras se salen y la tinta queda cortada en los bordes
        medir = """([txt, o]) => { const { lienzo, cajas } = RP.renderHipotesis(600, 300, txt, { ...plantillaParams(), altoPct: 20, ...o }); const d = lienzo.getContext('2d').getImageData(0, 0, 600, 300).data;
            let x0 = 1e9, x1 = -1, y0 = 1e9, y1 = -1;
            for (let y = 0; y < 300; y++) for (let x = 0; x < 600; x++) if (d[(y * 600 + x) * 4 + 3] > 127) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
            return { x0, x1, y0, y1, centros: cajas.map((c) => (c.x0 + c.x1) / 2) }; }"""
        m0 = pg.evaluate(medir, ["P123BCD", {"dxPct": 0, "dyPct": 0, "esp": 0}])
        mdx = pg.evaluate(medir, ["P123BCD", {"dxPct": 10, "dyPct": 0, "esp": 0}])
        mdy = pg.evaluate(medir, ["P123BCD", {"dxPct": 0, "dyPct": 10, "esp": 0}])
        mes = pg.evaluate(medir, ["P123BCD", {"dxPct": 0, "dyPct": 0, "esp": 3}])
        caso(
            "plantilla",
            "desplazamiento: dx 10 % mueve 60 px de 600; dy 10 % baja 30 px de 300",
            abs(mdx["x0"] - m0["x0"] - 60) <= 1
            and abs(mdy["y0"] - m0["y0"] - 30) <= 1
            and mdx["y0"] == m0["y0"],
            {"dx": mdx["x0"] - m0["x0"], "dy": mdy["y0"] - m0["y0"]},
        )
        caso(
            "plantilla",
            "espaciado 3: 6 px mas por hueco entre las 7 letras (36 px en total)",
            abs((mes["x1"] - mes["x0"]) - (m0["x1"] - m0["x0"]) - 36) <= 2,
            (mes["x1"] - mes["x0"]) - (m0["x1"] - m0["x0"]),
        )
        # con una fuente proporcional (la de por defecto es monoespaciada: con ella el paso ya es fijo)
        pg.wait_for_function("() => document.fonts.check('20px \"Barlow\"')", timeout=15000)
        fijo = pg.evaluate(medir, ["I1WM", {"pasoFijo": True, "fuente": "Barlow"}])["centros"]
        libre = pg.evaluate(medir, ["I1WM", {"pasoFijo": False, "fuente": "Barlow"}])["centros"]
        paso = [round(b - a, 3) for a, b in pairwise(fijo)]
        paso_libre = [round(b - a, 3) for a, b in pairwise(libre)]
        poner(pg, "#pasoFijoTxt", False)  # viene activado: quitarlo llega a la plantilla
        sin_paso = pg.evaluate("() => plantillaParams().pasoFijo") is False
        poner(pg, "#pasoFijoTxt", True)
        caso(
            "plantilla",
            "paso fijo: los centros de las letras quedan a la misma distancia (control: sin paso fijo, no)",
            sin_paso
            and pg.evaluate("() => plantillaParams().pasoFijo")
            and max(paso) - min(paso) < 0.01
            and max(paso_libre) - min(paso_libre) > 1,
            {"fijo": paso, "libre": paso_libre},
        )
        pg.close()

        # ---------------- degradacion en mosaico y «fijar» (fijar afecta a Ajustar; Comparar usa lo escrito)
        def pagina_mosaico(ox, oy, fijar=False):
            pg = pagina([M / "muestra_b.png"], [[128, 92], [612, 92], [612, 330], [128, 330]])
            pg.fill("#plantilla", "P 492GZC")
            pg.fill("#candidatos", "P49?GZC")
            pg.select_option("#degTipo", "mosaico")
            for k, v in (("#degBloque", 3), ("#degOx", ox), ("#degOy", oy)):
                pg.evaluate(
                    "([s, v]) => { const e = document.querySelector(s); e.value = v; e.dispatchEvent(new Event('input')); }",
                    [k, str(v)],
                )
            poner(pg, "#degFijar", fijar)
            return pg

        def pulsar(pg, boton, hecho):
            # corre en el hilo de la pagina (con el mosaico prueba cada desfase): se lanza sin esperar al clic
            pg.evaluate(
                "(b) => { ultimoRanking = null; infoComparar.textContent = ''; setTimeout(() => document.getElementById(b).click(), 0); }",
                boton,
            )
            pg.wait_for_function(hecho, timeout=180000, polling=1000)

        def ajustar(ox, oy, fijar=False):
            pg = pagina_mosaico(ox, oy, fijar)
            pulsar(pg, "btnAjustar", "() => /^(ajuste|no se puede)/.test(infoComparar.textContent)")
            r = pg.evaluate(
                "() => [infoComparar.textContent.startsWith('ajuste'), +degOx.value, +degOy.value]"
            )
            pg.close()
            return r

        pg = pagina_mosaico(1, 2)
        pulsar(pg, "btnComparar", "() => ultimoRanking || infoComparar.textContent.startsWith('no se puede')")
        comparado = pg.evaluate("() => ultimoRanking && ultimoRanking.modelo")
        pg.close()
        caso(
            "sintesis",
            "comparar en mosaico: usa el bloque y el desfase escritos (3, 1, 2)",
            comparado == {"tipo": "mosaico", "bloque": 3, "ox": 1, "oy": 2},
            comparado,
        )
        # sin fijar, el desfase se busca: desde dos arranques distintos, al menos uno se mueve (si solo se copiara lo
        # escrito, ninguno se moveria); el elegido queda en los controles
        libre_a, libre_b = ajustar(0, 0), ajustar(2, 2)
        caso(
            "sintesis",
            "mosaico sin fijar: Ajustar busca el desfase y deja el elegido en los controles",
            libre_a[0]
            and libre_b[0]
            and all(0 <= v < 3 for v in libre_a[1:] + libre_b[1:])
            and (libre_a[1:] != [0, 0] or libre_b[1:] != [2, 2]),
            {"desde 0,0": libre_a, "desde 2,2": libre_b},
        )
        # fijado, el desfase escrito se respeta aunque no sea el que elegiria la busqueda
        q = [(libre_a[1] + 1) % 3, libre_a[2]]
        fijado = ajustar(*q, fijar=True)
        caso(
            "sintesis",
            "mosaico fijado: Ajustar calibra el encaje y deja el desfase escrito",
            fijado == [True, *q],
            {"escrito": q, "tras ajustar": fijado, "libre": libre_a},
        )

        # ---------------- exportar: escalas y contenidos (cada descarga, pocas por pestana)
        pg = pagina([M / "muestra_a.png"], ORDEN)
        pg.select_option("#formatoExp", "png")

        def exportar(contenido, escala="1"):
            pg.select_option("#contenidoExp", contenido)
            pg.select_option("#escalaExp", escala)
            with pg.expect_download() as d:
                pg.click("#btnExportar")
            b = Path(d.value.path()).read_bytes()
            return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")

        w0, h0 = pg.evaluate("() => [limpia.width, limpia.height]")
        dims = {e: exportar("salida", e) for e in ("4", "8")}
        caso(
            "exportar",
            "escala 4x y 8x: la salida exportada mide 4 y 8 veces",
            dims == {"4": (4 * w0, 4 * h0), "8": (8 * w0, 8 * h0)},
            dims,
        )
        lienzo = exportar("vistaLienzo")
        caso(
            "exportar",
            "contenido «lienzo tal como se ve»: PNG del tamano del lienzo",
            list(lienzo) == pg.evaluate("() => [cvF.width, cvF.height]"),
            lienzo,
        )
        if NAV == "chromium":
            pg.select_option("#escalaExp", "1")
            pg.select_option("#contenidoExp", "salida")
            pg.click("#btnCopiarRapido")
            pg.wait_for_timeout(800)
            img = pg.evaluate(
                "async () => { const it = (await navigator.clipboard.read())[0], b = await it.getType('image/png'), bm = await createImageBitmap(b); return [bm.width, bm.height]; }"
            )
            caso(
                "copiar",
                "copiar desde Salida pone la salida en el portapapeles (PNG de su tamano)",
                img == [w0, h0],
                img,
            )
            pg.wait_for_function("() => archivos[0] && archivos[0].hashes", timeout=15000)
            pg.click("#btnCopiarHashes")
            pg.wait_for_timeout(500)
            t = pg.evaluate("() => navigator.clipboard.readText()")
            md5 = pg.evaluate("() => archivos[0].hashes.md5")
            caso(
                "copiar",
                "copiar hashes: nombre y MD5 del archivo en el portapapeles",
                t.startswith("muestra_a.png\n") and md5 in t,
                t[:80],
            )
        else:
            caso(
                "copiar",
                "NO PROBADO en Firefox headless: copiar desde Salida y copiar hashes (no deja leer el portapapeles por script)",
                True,
            )
        pg.close()

        # ---------------- integridad: ELA (amplificacion y autoescala), opacidad del mapa y abrir el mapa
        pg = pagina([base / "integridad" / "montaje_q70.jpg"])
        pg.evaluate(
            "() => { const e = document.getElementById('elaCalidad'); e.value = 70; e.dispatchEvent(new Event('input')); }"
        )
        media_canvas = "() => { const c = document.getElementById('elaCanvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let s = 0, sat = 0, nz = 0; for (let i = 0; i < d.length; i += 4) { s += d[i]; if (d[i] >= 254) sat++; if (d[i] > 0) nz++; } return [s / (d.length / 4), nz ? sat / nz : 0]; }"

        def ela(amp, auto):
            pg.evaluate(
                "([a, u]) => { const e = document.getElementById('elaAmp'); e.value = a; e.dispatchEvent(new Event('input')); document.getElementById('elaAuto').checked = u; ultimoELA = null; }",
                [amp, auto],
            )
            pg.click("#btnELA")
            pg.wait_for_function("() => ultimoELA", timeout=15000)
            return pg.evaluate(media_canvas), pg.evaluate("() => F0().ela")

        (m5, _), e5 = ela(20, False)
        (m10, _), e10 = ela(40, False)
        caso(
            "ELA",
            "amplificacion 40 frente a 20: el mapa duplica su brillo y queda anotada",
            1.6 < m10 / m5 < 2.2
            and e5["amplificacion"] == 20
            and e10["amplificacion"] == 40
            and not e10["autoescala"],
            {"media x20": round(m5, 3), "media x40": round(m10, 3)},
        )
        # a la calidad del original mas del 99 % de los pixeles no tiene error: la escala sale de los que lo tienen
        (_, sat), ea = ela(10, True)
        caso(
            "ELA",
            "autoescala: el percentil 99 de los pixeles con error pasa a blanco (alrededor del 1 % de ellos saturado)",
            ea["autoescala"] and 0.005 <= sat <= 0.05 and ea["amplificacion"] not in (1, 10),
            {"saturados entre los que tienen error": round(sat, 4), "amplificacion": ea["amplificacion"]},
        )
        pg.click("#btnMapaRuido")
        pg.wait_for_function(
            "() => ultimoMapa && !document.getElementById('mapaCanvas').hidden", timeout=30000
        )
        gris = "() => { const c = document.getElementById('mapaCanvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 0; i < d.length; i += 4) if (d[i] !== d[i + 1] || d[i + 1] !== d[i + 2]) return false; return true; }"
        opac = {}
        for op in ("0", "100"):
            pg.evaluate(
                "(v) => { const e = document.getElementById('mapaOpacidad'); e.value = v; e.dispatchEvent(new Event('input')); }",
                op,
            )
            opac[op] = pg.evaluate(gris)
        caso(
            "mapas",
            "opacidad 0: solo la imagen en gris; 100: el mapa en color",
            opac == {"0": True, "100": False},
            opac,
        )
        n0 = pg.evaluate("() => fuentes.length")
        sha_mapa = pg.evaluate(
            "async () => { const c = document.getElementById('mapaCanvas'); return RP.sha256(c.getContext('2d').getImageData(0, 0, c.width, c.height).data.buffer.slice(0)); }"
        )
        sha_fuente = pg.evaluate("() => F0().sha256")
        pg.click("#btnMapaAbrir")
        pg.wait_for_function(f"() => fuentes.length === {n0 + 1}", timeout=10000)
        nueva = pg.evaluate(
            "() => { const F = fuentes[fuentes.length - 1]; return { tipo: F.tipo, nombre: F.nombre, sha256: F.sha256, de: F.derivado.sha256Fuente }; }"
        )
        caso(
            "mapas",
            "abrir el mapa como imagen: fuente derivada con sus pixeles y el SHA-256 de su origen",
            nueva["tipo"] == "derivada"
            and nueva["nombre"].startswith("mapa de ruido")
            and nueva["sha256"] == sha_mapa
            and nueva["de"] == sha_fuente,
            nueva,
        )
        pg.close()

        # ---------------- video: fps escritos a mano y paso del rango
        pg = pagina([M / "clip.webm"])
        pg.wait_for_function("video.readyState >= 2", timeout=10000)
        fot = {}
        for fps in ("15", "30"):
            poner(pg, "#fps", fps)
            pg.evaluate("async () => { await RP.irA(video, 1.0); mostrarT(); }")
            fot[fps] = pg.evaluate("() => +document.getElementById('fotVideo').textContent.split(' ')[1]")
        caso(
            "video",
            "fps escritos a mano: en t = 1 s el indicador marca 15 a 15 fps y 30 a 30 fps",
            fot == {"15": 15, "30": 30},
            fot,
        )
        r = pg.evaluate(
            """async () => { const espera = (ms) => new Promise((ok) => setTimeout(ok, ms)), real = {};
            for (const k of [10, 12, 14, 11]) { await RP.irA(video, (k + 0.5) / 30); await espera(400); real[(await RP.capturar(video, null)).sha256Pixeles] = k; }
            await RP.irA(video, 10.5 / 30); await espera(500);
            for (const [id, v] of [['nRango', 3], ['rPaso', 2]]) document.getElementById(id).value = v;
            const n0 = fuentes.length; document.getElementById('btnRangoAqui').click(); await espera(3500);
            return fuentes.slice(n0).map((F) => [F.origen.fotograma, real[F.sha256] ?? '?']); }"""
        )
        caso(
            "video",
            "paso 2 al capturar N = 3: fotogramas 10, 12 y 14 (rotulo y pixeles)",
            r == [[10, 10], [12, 12], [14, 14]],
            r,
        )
        pg.close()

        # ---------------- pila: alinear no, entero y subpixel (copia desplazada 2.5 px a la derecha)
        pg = pagina([M / "muestra_a.png"], completa=True)
        b64 = pg.evaluate(
            "() => { const F = F0(), c = document.createElement('canvas'); c.width = F.w; c.height = F.h; const x = c.getContext('2d'); x.imageSmoothingEnabled = true; x.drawImage(F.img, 2.5, 0); return c.toDataURL('image/png').split(',')[1]; }"
        )
        copia = SALIDA / "desplazada_2.5.png"
        copia.write_bytes(__import__("base64").b64decode(b64))
        pg.set_input_files("#archivo", str(copia))
        pg.wait_for_function("() => fuentes.length === 2", timeout=15000)
        alin = {}
        for modo in ("no", "entero", "subpixel"):
            pg.evaluate(
                "(m) => { pila.length = 0; document.getElementById('alinPila').value = m; seleccionar(0); procesarYa(); }",
                modo,
            )
            pg.wait_for_function("() => limpia && actual === 0", timeout=10000)
            pg.click("#btnApilar")
            pg.evaluate("() => { seleccionar(1); procesarYa(); }")
            pg.wait_for_function("() => limpia && actual === 1", timeout=10000)
            pg.click("#btnApilar")
            alin[modo] = pg.evaluate("() => pila.length === 2 ? [pila[1].dy, pila[1].dx] : null")
        dx = {k: v and abs(v[1]) for k, v in alin.items()}
        caso(
            "apilado",
            "alinear: «no» deja 0, «entero» 2 o 3 px y «subpixel» 2.5 px (±0.3)",
            dx["no"] == 0
            and dx["entero"] in (2, 3)
            and dx["subpixel"] is not None
            and abs(dx["subpixel"] - 2.5) <= 0.3,
            alin,
        )
        pg.close()

        # ---------------- formatos predefinidos y ↺ de cada bloque
        pg = pagina([M / "muestra_a.png"], ORDEN)
        formas = {}
        for preset in ("21x12", "30.5x15.2"):
            pg.select_option("#preset", preset)
            pg.wait_for_timeout(300)
            formas[preset] = pg.evaluate(
                "() => [+document.querySelector('[data-p=anchoCm]').value, +document.querySelector('[data-p=altoCm]').value, limpia.width, limpia.height]"
            )
        ok_forma = all(
            f[:2] == [float(a), float(b)] and f[2] == round(f[3] * f[0] / f[1])
            for (a, b), f in ((k.split("x"), v) for k, v in formas.items())
        )
        pg.select_option("#preset", "libre")
        poner(pg, "[data-p=anchoCm]", "40")
        libre_v = pg.evaluate(
            "() => [document.getElementById('preset').value, +document.querySelector('[data-p=anchoCm]').value]"
        )
        caso(
            "forma",
            "21x12 y 30.5x15.2 ponen sus medidas y la salida respeta la proporcion; «libre» deja escribir",
            ok_forma and libre_v == ["libre", 40],
            {**formas, "libre": libre_v},
        )
        bloques = pg.evaluate(
            """() => { const DEF = DEFECTO, otro = (el) => {
                if (el.type === 'checkbox') return !DEF[el.dataset.p];
                if (el.tagName === 'SELECT') return [...el.options].map((o) => o.value).find((v) => v !== String(DEF[el.dataset.p]));
                const v = +DEF[el.dataset.p], mn = el.min !== '' ? +el.min : v - 10, mx = el.max !== '' ? +el.max : v + 10; return String(v === mx ? mn : mx); };
              const r = [], todos = [...document.querySelectorAll('#panel details.bloque')].filter((b) => b.querySelector('summary button.reset'));
              todos.forEach((b, i) => {
                const testigo = todos[(i + 1) % todos.length].querySelector('[data-p]');
                const mios = [...b.querySelectorAll('[data-p]')];
                for (const el of [...mios, testigo]) { const v = otro(el); if (el.type === 'checkbox') el.checked = v; else el.value = v; }
                b.querySelector('summary button.reset').click();
                const c = leerConfig();
                r.push({ bloque: b.querySelector('summary').childNodes[0].textContent.trim(), repuestos: mios.every((el) => String(c[el.dataset.p]) === String(DEF[el.dataset.p])), testigo: String(c[testigo.dataset.p]) !== String(DEF[testigo.dataset.p]) });
                aplicarConfig(DEF);
              });
              return r; }"""
        )
        caso(
            "restablecer",
            f"↺ de cada bloque ({len(bloques)}): repone solo los suyos (control: uno de otro bloque no cambia)",
            len(bloques) >= 4 and all(b["repuestos"] and b["testigo"] for b in bloques),
            [b for b in bloques if not (b["repuestos"] and b["testigo"])] or [b["bloque"] for b in bloques],
        )
        pg.close()

        caso("errores", "sin errores de JavaScript ni avisos", not errores, errores[:5])
        nav.close()
    fallos = [r for r in res if not r["ok"]]
    (SALIDA / "resultados.json").write_text(json.dumps(res, indent=2, ensure_ascii=False))
    filas = "\n".join(
        f"| {r['grupo']} | {r['control']} | {'OK' if r['ok'] else 'FALLO'} | {'' if r['ok'] else r['detalle']} |"
        for r in res
    )
    (SALIDA / "REPORTE.md").write_text(
        f"# QA controles — perspectiva.html\n\n{len(res)} casos, {len(fallos)} fallos · {NAV}\n\n| grupo | control | resultado | detalle |\n|---|---|---|---|\n{filas}\n"
    )
    print(f"\n{len(res)} casos, {len(fallos)} fallos -> {SALIDA}")
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main(sys.argv[1])
