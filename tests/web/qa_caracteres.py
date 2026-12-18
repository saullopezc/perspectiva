#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# qa_caracteres.py — QA en navegador real de la comparacion por caracter en varios
# fotogramas y de la exclusion de pixeles quemados. Los fotogramas se fabrican en la
# propia pagina con el renderizador de la plantilla (verdad conocida, P838PXN):
#   fot. 10 y 11: mitad superior del texto quemada (255) y ruido distinto;
#   fot. 12: ademas, las letras 6 y 7 quemadas enteras;
#   fot. 13: la placa se desplaza y las letras 6 y 7 quedan fuera de la imagen.
# Comprueba: excluir los quemados sube la NCC de la verdad y la deja primera (o en
# empate) donde la mitad inferior la distingue; las letras quemadas o fuera salen
# «sin datos» solo en sus fotogramas; un clic excluye un fotograma de un caracter;
# la vista (pixeles, media, glifo superpuesto, degradada), el registro JSON y el informe;
# y la zona en los fotogramas: nitidez y quemados, y «ir al mejor» (el nitido y limpio, no el quemado).
#
# Uso:  [QA_NAV=firefox] .venv-qa/bin/python tests/web/qa_caracteres.py
# Author: Saul López
# Date:   2026-12-17
# -----------------------------------------------------------------------------
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
HTML = RAIZ / "tools" / "web" / "perspectiva.html"
CHROME = Path.home() / ".cache/ms-playwright/chromium-1243/chrome-linux64/chrome"
NAV = os.environ.get("QA_NAV", "chromium")
SALIDA = RAIZ / "_local" / "qa" / f"{datetime.now():%Y%m%d_%H%M%S}_web_caracteres_{NAV}"
REAL = "P838PXN"
res = []

# fabrica un fotograma: placa clara con el texto oscuro renderizado a 4x y reducido (integracion del sensor),
# quemados (255 en los tres canales) y ruido; lo carga como fichero y le pone origen de video y esquinas
FABRICAR = """async ([txt, P, n, o]) => {
  await document.fonts.load(`20px "${P.fuente}"`);
  const S = 4, pw = 96, ph = 48, px = o.px || 32, py = 16, W = 160, H = 80;
  const big = document.createElement('canvas'); big.width = W * S; big.height = H * S;
  const b = big.getContext('2d'); b.fillStyle = 'rgb(110,110,110)'; b.fillRect(0, 0, W * S, H * S);
  b.fillStyle = 'rgb(215,215,215)'; b.fillRect(px * S, py * S, pw * S, ph * S);
  const { lienzo, cajas } = RP.renderHipotesis(pw * S, ph * S, txt, P, 'rgb(30,30,30)');
  b.drawImage(lienzo, px * S, py * S);
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const x = c.getContext('2d'); x.imageSmoothingEnabled = true; x.imageSmoothingQuality = 'high';
  if (o.desenfoque) { const m = document.createElement('canvas'); m.width = W / o.desenfoque; m.height = H / o.desenfoque;
    const mx = m.getContext('2d'); mx.imageSmoothingQuality = 'high'; mx.drawImage(big, 0, 0, m.width, m.height); x.drawImage(m, 0, 0, W, H); }
  else x.drawImage(big, 0, 0, W, H);
  const im = x.getImageData(0, 0, W, H); let s = n * 7919 + 1;
  const rnd = () => ((s = (s * 1103515245 + 12345) % 2147483648) / 2147483648);
  for (let i = 0; i < im.data.length; i += 4) { const r = (rnd() - 0.5) * (o.ruido || 12); for (let k = 0; k < 3; k++) im.data[i + k] = Math.min(240, Math.max(0, im.data[i + k] + r)); }
  x.putImageData(im, 0, 0);
  x.fillStyle = 'rgb(255,255,255)';
  const t0 = py + cajas[0].y0 / S, t1 = py + cajas[0].y1 / S;
  if (o.quemarArriba) x.fillRect(px, Math.floor(t0) - 1, pw, Math.round((t1 - t0) * o.quemarArriba) + 1);
  for (const i of o.quemarLetras || []) { const k = cajas[i]; x.fillRect(px + k.x0 / S - 1, py + k.y0 / S - 2, (k.x1 - k.x0) / S + 2, (k.y1 - k.y0) / S + 4); }
  const blob = await new Promise((r) => c.toBlob(r, 'image/png'));
  await cargarArchivo(new File([blob], `placa_${n}.png`, { type: 'image/png' }));
  const F = F0(); F.origen = { video: 'sintetico.mp4', sha256Video: (o.video || 'v').repeat(64), t: n / 30, fotograma: n };
  F.esquinas = [[px, py], [px + pw, py], [px + pw, py + ph], [px, py + ph]];
  return cajas.map((k) => [+(px + k.x0 / S).toFixed(1), +(px + k.x1 / S).toFixed(1)]);
}"""

ANALIZAR = """async (quemados) => {
  const q = document.getElementById('sinQuemados'); q.checked = quemados;
  document.getElementById('btnPorCaracter').click();
  const t0 = performance.now();
  while (performance.now() - t0 < 60000) { await new Promise((r) => setTimeout(r, 100)); if (!/^analizando/.test(document.getElementById('infoCaracteres').textContent)) break; }
  return { info: document.getElementById('infoCaracteres').textContent, r: JSON.parse(JSON.stringify(ultimoPorCaracter)) };
}"""


def caso(grupo, nombre, ok, detalle=""):
    res.append({"grupo": grupo, "control": nombre, "ok": bool(ok), "detalle": str(detalle)[:500]})
    print(f"{'OK   ' if ok else 'FALLO'} [{grupo}] {nombre}  {detalle}")


def puesto(pos, c):
    return next((i + 1 for i, x in enumerate(pos["ranking"]) if x["c"] == c), None)


def ncc_de(pos, c):
    return next((x["ncc"] for x in pos["ranking"] if x["c"] == c), None)


def main():
    SALIDA.mkdir(parents=True)
    with sync_playwright() as p:
        nav = (
            p.firefox.launch(headless=True)
            if NAV == "firefox"
            else p.chromium.launch(
                **({"executable_path": str(CHROME)} if CHROME.exists() else {}), headless=True
            )
        )
        pg = nav.new_context(viewport={"width": 1600, "height": 1000}).new_page()
        errores = []
        pg.on("pageerror", lambda e: errores.append(str(e)))
        pg.goto(HTML.as_uri())
        pg.wait_for_function(
            "() => [...document.querySelectorAll('#fuenteTxt option')].some(o => o.value === 'Barlow Semi Condensed')",
            timeout=20000,
        )
        pg.evaluate("() => document.querySelectorAll('#panel details.bloque').forEach(d => (d.open = true))")
        # los bloques que requieren imagen estan ocultos hasta cargar una: se fijan por codigo
        pg.evaluate(
            "() => { for (const [id, v] of [['fuenteTxt', 'Barlow Semi Condensed'], ['preset', '30x15']]) { const el = document.getElementById(id); el.value = v; el.dispatchEvent(new Event('change')); } }"
        )
        P = pg.evaluate("() => plantillaParams()")
        cajas = None
        for n, o in (
            (10, {"quemarArriba": 0.5}),
            (11, {"quemarArriba": 0.5}),
            (12, {"quemarArriba": 0.5, "quemarLetras": [5, 6]}),
            (13, {"quemarArriba": 0.5, "px": 90}),
        ):
            c = pg.evaluate(FABRICAR, [REAL, P, n, o])
            cajas = cajas or c
        caso(
            "insumos",
            "4 fotogramas fabricados con origen de video y esquinas",
            pg.evaluate("() => fuentes.filter(F => F.origen && F.esquinas.length === 4).length") == 4,
            cajas,
        )
        pg.evaluate("() => { carrusel.ir ? carrusel.ir(0) : null; seleccionar(0); }")
        pg.fill("#plantilla", REAL)
        pg.evaluate(
            "() => { const s = (id, v) => { const el = document.getElementById(id); if (el.type === 'checkbox') el.checked = v; else el.value = v; el.dispatchEvent(new Event('change')); };"
            " s('degTipo', 'gauss'); s('degSigma', '0.5'); s('degFijar', true); s('textoClaro', false); s('candidatos', ''); etiquetasDeg(); }"
        )

        con = pg.evaluate(ANALIZAR, True)
        sin = pg.evaluate(ANALIZAR, False)
        rc, rs = con["r"], sin["r"]
        caso(
            "analisis",
            "analiza los 4 fotogramas del mismo video y las 7 posiciones",
            rc and len(rc["fotogramas"]) == 4 and len(rc["posiciones"]) == 7,
            con["info"][:200],
        )
        # CA1: excluir quemados mejora la NCC de la verdad (los quemados solo restan parecido)
        mejoras = [
            (REAL[i], ncc_de(rc["posiciones"][i], REAL[i]), ncc_de(rs["posiciones"][i], REAL[i]))
            for i in range(7)
        ]
        caso(
            "quemados",
            "con quemados excluidos la NCC de la verdad sube en las 7 posiciones",
            all(a is not None and b is not None and a > b for _, a, b in mejoras),
            mejoras,
        )
        # la verdad, primera o en empate con la primera, cuando se excluyen los quemados
        top = [
            (
                REAL[i],
                puesto(rc["posiciones"][i], REAL[i]),
                rc["posiciones"][i]["ranking"][0]["c"],
                round(
                    rc["posiciones"][i]["ranking"][0]["ncc"] - (ncc_de(rc["posiciones"][i], REAL[i]) or 0), 4
                ),
            )
            for i in range(7)
        ]
        caso(
            "quemados",
            "con quemados excluidos la verdad queda primera o a < 0,01 de la primera en las 7 posiciones",
            all(d < 0.01 for *_, d in top),
            top,
        )
        top_sin = [(REAL[i], puesto(rs["posiciones"][i], REAL[i])) for i in range(7)]
        caso(
            "quemados",
            "medido: puesto de la verdad con y sin exclusion (se informa)",
            True,
            {"con": [t[:2] for t in top], "sin": top_sin},
        )
        caso(
            "quemados",
            "el registro guarda umbral y exclusion",
            rc["quemados"] == {"excluir": True, "umbral": 250} and rs["quemados"]["excluir"] is False,
            rc["quemados"],
        )
        # CA4: sin datos solo donde corresponde
        sd = [p["sinDatos"] for p in rc["posiciones"]]
        caso(
            "sin datos",
            "letras 6 y 7: sin datos en los fotogramas 12 (quemadas) y 13 (fuera); las demas con datos en los 4",
            sd[5] == [12, 13] and sd[6] == [12, 13] and all(x == [] for x in sd[:5]),
            sd,
        )
        caso(
            "sin datos",
            "letras 6 y 7 cuentan 2 de 4 fotogramas; las demas 4 de 4",
            [p["conDatos"] for p in rc["posiciones"]] == [4, 4, 4, 4, 4, 2, 2],
            [p["conDatos"] for p in rc["posiciones"]],
        )
        # CA6: vista
        pg.evaluate(ANALIZAR, True)
        vista = pg.evaluate(
            """() => [...document.querySelectorAll('#vistaCaracteres .posCar')].map((p) => ({
              cab: p.querySelector('.cabCar').textContent,
              fotos: p.querySelector('.filaCar').querySelectorAll('figure:not(.media)').length,
              sinDatos: p.querySelectorAll('figure.sinDatos').length, media: p.querySelectorAll('figure.media canvas').length,
              cands: [...p.querySelectorAll('figure.cand')].map((f) => f.querySelectorAll('canvas').length) }))"""
        )
        caso(
            "vista",
            "una franja por posicion, con una celda por fotograma y la media",
            len(vista) == 7 and all(v["fotos"] == 4 and v["media"] == 1 for v in vista),
            [(v["fotos"], v["media"]) for v in vista],
        )
        caso(
            "vista",
            "celdas sin datos marcadas: 2 en las letras 6 y 7, ninguna en las demas",
            [v["sinDatos"] for v in vista] == [0, 0, 0, 0, 0, 2, 2],
            [v["sinDatos"] for v in vista],
        )
        caso(
            "vista",
            "5 candidatas por posicion, cada una con glifo superpuesto y degradada (2 lienzos)",
            all(v["cands"] == [2] * 5 for v in vista),
            [v["cands"] for v in vista],
        )
        # el glifo superpuesto pinta en cian sobre los pixeles (control: la celda de los pixeles solos no tiene cian)
        cian = pg.evaluate(
            """() => { const cuenta = (cv) => { const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let n = 0;
                for (let i = 0; i < d.length; i += 4) if (d[i + 2] - d[i] > 40 && d[i + 1] - d[i] > 30) n++; return n; };
              const p = document.querySelector('#vistaCaracteres .posCar');
              return { glifo: cuenta(p.querySelector('figure.cand canvas')), pixeles: cuenta(p.querySelector('.filaCar figure canvas')) }; }"""
        )
        caso(
            "vista",
            "el glifo de la candidata se superpone en color; los pixeles solos no lo llevan",
            cian["glifo"] > 10 and cian["pixeles"] == 0,
            cian,
        )
        rojo = pg.evaluate(
            """() => { const p = document.querySelectorAll('#vistaCaracteres .posCar')[1], cv = p.querySelector('.filaCar figure canvas');
              const d = cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; let n = 0;
              for (let i = 0; i < d.length; i += 4) if (d[i] === 190 && d[i + 1] === 30) n++; return { rojos: n, total: d.length / 4 }; }"""
        )
        caso(
            "vista",
            "los pixeles quemados se pintan en rojo en la celda del fotograma",
            rojo["rojos"] > 0.15 * rojo["total"],
            rojo,
        )
        # CA4/CA6: clic en una celda la excluye para ese caracter y vuelve a agregarse
        antes = pg.evaluate("() => ultimoPorCaracter.posiciones[0].conDatos")
        pg.click("#vistaCaracteres .posCar:first-child .filaCar figure:first-child")
        tras = pg.evaluate(
            "() => [ultimoPorCaracter.posiciones[0].conDatos, ultimoPorCaracter.posiciones[0].excluidosPorUsuario, document.querySelectorAll('#vistaCaracteres .posCar:first-child figure.excluido').length]"
        )
        pg.click("#vistaCaracteres .posCar:first-child .filaCar figure:first-child")
        vuelta = pg.evaluate("() => ultimoPorCaracter.posiciones[0].conDatos")
        caso(
            "exclusion",
            "clic: el fotograma 10 se excluye de la letra 1 (4 -> 3) y otro clic lo devuelve",
            antes == 4 and tras[0] == 3 and tras[1] == [10] and tras[2] == 1 and vuelta == 4,
            [antes, tras, vuelta],
        )
        # CA7: registro e informe
        reg = pg.evaluate("() => registro()")
        caso(
            "registro",
            "el registro JSON lleva la comparacion por caracter",
            reg.get("porCaracter") and len(reg["porCaracter"]["posiciones"]) == 7,
            list((reg.get("porCaracter") or {}).keys()),
        )
        html = pg.evaluate(
            "async () => { try { return await generarInforme(); } catch (e) { return 'ERROR ' + e.message; } }"
        )
        caso(
            "informe",
            "el informe incluye la comparacion por caracter con su imagen",
            isinstance(html, str)
            and "Comparacion por caracter" in html
            and html.count("data:image/png") >= 1,
            (html or "")[:120]
            if not isinstance(html, str) or "Comparacion por caracter" not in html
            else "ok",
        )
        # comparacion de cadenas completa: informa los quemados excluidos
        pg.fill("#candidatos", "P83?PXN")
        pg.evaluate("() => { document.getElementById('sinQuemados').checked = true; }")
        pg.click("#btnComparar")
        info = pg.text_content("#infoComparar")
        caso(
            "comparar",
            "comparar candidatas informa los pixeles quemados excluidos",
            "quemados (>= 250) excluidos" in info,
            info[-160:],
        )
        # CA9-CA10: zona en los fotogramas de otro video: 20 nitido y limpio, 21 borroso, 22 nitido con mas ruido pero quemado
        for n, o in (
            (20, {"video": "w"}),
            (21, {"video": "w", "desenfoque": 3}),
            (22, {"video": "w", "ruido": 120, "quemarArriba": 1.0}),
        ):
            pg.evaluate(FABRICAR, [REAL, P, n, o])
        pg.evaluate("() => seleccionar(fuentes.findIndex(F => F.origen.fotograma === 21))")
        pg.click("#btnMejorFot")
        z = pg.evaluate(
            "() => ({ actual: F0().origen.fotograma, zona: ultimaZona, filas: document.querySelectorAll('#tablaZona tr').length, info: document.getElementById('infoZona').textContent })"
        )
        med = {f["fotograma"]: (f["nitidez"], f["quemado"]) for f in z["zona"]["fotogramas"]}
        caso(
            "zona",
            "mide solo los 3 fotogramas de su video",
            sorted(med) == [20, 21, 22] and z["filas"] == 3,
            med,
        )
        caso(
            "zona",
            "el borroso es menos nitido que el nitido; el quemado supera el 20 %",
            med[21][0] < med[20][0] and med[22][1] > 0.2 and med[20][1] == 0,
            med,
        )
        caso(
            "zona",
            "control: el quemado es el mas nitido (ruido), y aun asi no se elige",
            med[22][0] > med[20][0],
            med,
        )
        caso(
            "zona",
            "«ir al mejor» lleva al 20 (nitido y limpio)",
            z["actual"] == 20 and z["zona"]["mejor"]["fotograma"] == 20,
            z["info"][:160],
        )
        pg.click("#tablaZona tr:nth-child(2)")
        caso(
            "zona", "clic en una fila lleva a ese fotograma", pg.evaluate("() => F0().origen.fotograma") == 21
        )
        caso(
            "zona",
            "el registro JSON lleva las medidas de la zona",
            (pg.evaluate("() => registro().zonaFotogramas") or {}).get("mejor", {}).get("fotograma") == 20,
        )
        pg.screenshot(path=str(SALIDA / "vista.png"), full_page=True)
        (SALIDA / "porCaracter.json").write_text(json.dumps({"con": rc, "sin": rs}, indent=1))
        caso("errores", "sin errores de JS", not errores, errores[:5])
        nav.close()
    fallos = [x for x in res if not x["ok"]]
    (SALIDA / "REPORTE.md").write_text(
        f"# QA comparacion por caracter — {NAV}\n\n{len(res)} casos, {len(fallos)} fallos\n\n| grupo | control | resultado | detalle |\n|---|---|---|---|\n"
        + "\n".join(
            f"| {x['grupo']} | {x['control']} | {'OK' if x['ok'] else 'FALLO'} | {x['detalle'].replace('|', '/')} |"
            for x in res
        )
        + "\n"
    )
    print(f"\n{len(res)} casos, {len(fallos)} fallos -> {SALIDA}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
