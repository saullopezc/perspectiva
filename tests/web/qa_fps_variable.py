#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# qa_fps_variable.py — QA en navegador real de la captura de un video con fps
# VARIABLES (MP4): el numero de fotograma, el paso de +-1 fotograma y el rango salen
# del instante de cada fotograma del contenedor, no de t * fps. Oraculo: los pts que
# da ffprobe; los fotogramas se distinguen por sus pixeles. Cada caso con su control.
#
# Uso:  [QA_NAV=firefox] .venv-qa/bin/python tests/web/qa_fps_variable.py DIR_MUESTRAS
#       DIR_MUESTRAS: DIR_BASE/muestras de tests/web/generar_insumos.py (vfr.mp4)
# Author: Saul López
# Date:   2026-12-17
# Modified By: Saul López
# Modified Date: 2026-12-17
# -----------------------------------------------------------------------------
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
HTML = RAIZ / "tools" / "web" / "perspectiva.html"
CHROME = Path.home() / ".cache/ms-playwright/chromium-1243/chrome-linux64/chrome"
NAV = os.environ.get("QA_NAV", "chromium")
SALIDA = RAIZ / "_local" / "qa" / f"{datetime.now():%Y%m%d_%H%M%S}_web_fps_variable_{NAV}"
res = []


def caso(grupo, nombre, ok, detalle=""):
    res.append({"grupo": grupo, "control": nombre, "ok": bool(ok), "detalle": str(detalle)[:400]})
    print(f"{'OK   ' if ok else 'FALLO'} [{grupo}] {nombre}  {detalle}")


def main(dir_muestras):
    video = Path(dir_muestras).resolve() / "vfr.mp4"
    salida = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "packet=pts_time",
            "-of",
            "csv=p=0",
            str(video),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    pts = sorted(float(x.strip(",")) for x in salida.split())
    centro = [
        (a + b) / 2 for a, b in zip(pts, pts[1:])
    ]  # instante en el centro de cada fotograma (menos el ultimo)
    SALIDA.mkdir(parents=True)
    with sync_playwright() as p:
        nav = (
            p.firefox.launch(headless=True)
            if NAV == "firefox"
            else p.chromium.launch(
                **({"executable_path": str(CHROME)} if CHROME.exists() else {}), headless=True
            )
        )
        pg = nav.new_page(viewport={"width": 1600, "height": 1000})
        errores = []
        pg.on("pageerror", lambda e: errores.append(f"pageerror: {e}"))
        pg.goto(HTML.as_uri())
        pg.wait_for_timeout(800)
        pg.set_input_files("#archivo", str(video))
        pg.wait_for_function("() => video.readyState >= 2", timeout=15000)

        cont = pg.text_content("#fpsContenedor")
        caso(
            "contenedor",
            "fps variables detectados y numerados por la tabla de tiempos",
            "VARIABLE" in cont and "tabla de tiempos" in cont,
            cont,
        )
        caso(
            "contenedor",
            "control: el campo fps no se queda en 30 (muestra la media)",
            abs(float(pg.input_value("#fps")) - 30) > 1,
            pg.input_value("#fps"),
        )

        # paso de +-1 fotograma por TODO el video: cada pulsacion de > avanza exactamente uno desde el 0 hasta el
        # ultimo, y cada pulsacion de < retrocede uno hasta el 0, sin repetir ni saltar fotogramas
        n = len(pts) - 1
        recorrido = pg.evaluate(
            """async ([t0, n]) => { const r = { sig: [], ant: [] }; video.pause(); await RP.irA(video, t0);
              const marca = async (l) => l.push({ fot: +document.getElementById('fotVideo').textContent.split(' ')[1],
                pts: RP.ptsPresentado, sha: (await RP.capturar(video, null)).sha256Pixeles });
              await marca(r.sig); for (let k = 0; k < n; k++) { await document.getElementById('btnFotSig').onclick(); await marca(r.sig); }
              for (let k = 0; k < n; k++) { await document.getElementById('btnFotAnt').onclick(); await marca(r.ant); }
              return r; }""",
            [centro[0], n],
        )
        paso, atras = recorrido["sig"], recorrido["ant"]
        caso(
            "paso",
            f"> x{n}: el indicador va de 0 a {n} (todos los fotogramas) de uno en uno",
            [x["fot"] for x in paso] == list(range(n + 1)),
            [x["fot"] for x in paso],
        )
        caso(
            "paso",
            f"control: los {n + 1} fotogramas visitados con > son distintos (pixeles)",
            len({x["sha"] for x in paso}) == n + 1,
            len({x["sha"] for x in paso}),
        )
        caso(
            "paso",
            f"< x{n}: el indicador vuelve de {n - 1} a 0 de uno en uno",
            [x["fot"] for x in atras] == list(range(n - 1, -1, -1)),
            [x["fot"] for x in atras],
        )
        caso(
            "paso",
            "con < cada fotograma presenta los mismos pixeles que con > (no repite ni salta)",
            [x["sha"] for x in atras] == [x["sha"] for x in paso[n - 1 :: -1]],
            sum(a["sha"] != b["sha"] for a, b in zip(atras, paso[n - 1 :: -1])),
        )
        ref = pg.evaluate(
            """async (ts) => { const r = []; for (const t of ts) { await RP.irA(video, t); r.push((await RP.capturar(video, null)).sha256Pixeles); } return r; }""",
            centro[:n] + [pts[n] + 1e-3],
        )
        caso(
            "paso",
            "cada paso presenta el fotograma k de ffprobe (mismos pixeles que buscar el instante de k)",
            [x["sha"] for x in paso] == ref,
            sum(a["sha"] != b for a, b in zip(paso, ref)),
        )
        if NAV == "chromium":  # Chromium da el pts del fotograma presentado; Firefox, el instante buscado
            err = max(abs(x["pts"] - pts[k]) for k, x in enumerate(paso) if x["pts"] is not None)
            caso(
                "paso",
                "el pts que presenta el navegador es el de ffprobe para ese numero (todos los fotogramas)",
                err < 2e-3,
                f"error max {err * 1000:.2f} ms",
            )

        # captura suelta: rotulo y registro
        k = 9
        org = pg.evaluate(
            """async (t) => { await RP.irA(video, t); await document.getElementById('btnCapturar').onclick(); return F0().origen; }""",
            centro[k],
        )
        caso("captura", f"captura en el fotograma {k}: el registro dice {k}", org["fotograma"] == k, org)
        caso("captura", "el registro marca los fps como variables", org.get("fpsVariable") is True, org)

        # rango por tiempo (desde/hasta, cada 2 fotogramas)
        rango = pg.evaluate(
            """async ([a, b]) => { const n0 = fuentes.length, s = (id, v) => { document.getElementById(id).value = v; };
              s('rDesde', a); s('rHasta', b); s('rPaso', 2); await document.getElementById('btnRango').onclick();
              return fuentes.slice(n0).map((F) => F.origen.fotograma); }""",
            [pts[3], pts[9]],
        )
        caso("rango", "rango de los fotogramas 3 a 9 cada 2 -> 3, 5, 7, 9", rango == [3, 5, 7, 9], rango)
        caso("errores", "sin errores de JS", not errores, errores[:5])
        nav.close()
    fallos = [x for x in res if not x["ok"]]
    (SALIDA / "REPORTE.md").write_text(
        f"# QA fps variables — {NAV}\n\n{len(res)} casos, {len(fallos)} fallos\n\n| grupo | control | resultado | detalle |\n|---|---|---|---|\n"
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
