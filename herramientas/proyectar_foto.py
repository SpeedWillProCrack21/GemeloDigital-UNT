# Segunda parte de la cara desde fotos (Python con OpenCV, fuera de Blender). Con varias fotos (frente y tres
# cuartos de cada lado) la cara, las mejillas y las orejas salen de fotos reales y no queda una "mascara":
# 1. por cada foto, con los puntos marcados se calcula donde estaba la camara (solvePnP, probando focales);
# 2. cada pixel de la textura de la cabeza se proyecta en cada foto; su peso es cuanto mira esa parte a la
#    camara, si no la tapa otra (prueba de profundidad) y si cae en la piel de la cara en la foto;
# 3. el color de cada foto de costado se iguala al de la foto de frente donde las dos ven lo mismo;
# 4. se mezclan dando prioridad a la foto que mejor ve cada punto (peso al cubo) y el resultado se acerca un
#    poco al color del escaneo para que no se note el borde con el pelo y el cuello.
# py herramientas/proyectar_foto.py Sanguinetti
# Entrada: <N>_mapas.npz (cara_desde_foto.py), <N>_cara.jpg (modelar_avatar.py), referencias/cara_<N>.json
# Salida:  <N>_cara.jpg con la cara de las fotos (la del escaneo queda en <N>_cara_escaneo.jpg)

import json
import os
import shutil
import sys
import cv2
import numpy as np

NOMBRE = sys.argv[1]
CARPETA = os.path.join("GemeloDigital", "recursos", "avatares", NOMBRE)


def suave(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def mascara_cara(foto, p2):
    """zona de la cara en la foto: envolvente convexa de los pixeles de piel (color en YCrCb) alrededor de los
    puntos marcados; asi quedan adentro ojos, cejas, lentes y boca, y el contorno y el fondo quedan afuera.
    Despues se achica el borde y se suaviza."""
    alto, ancho = foto.shape[:2]
    ycc = cv2.cvtColor(foto, cv2.COLOR_BGR2YCrCb)
    piel = cv2.inRange(ycc, (40, 133, 77), (255, 175, 130))
    piel = cv2.morphologyEx(piel, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    caja = np.zeros_like(piel)
    caja[max(0, int(p2[:, 1].min() - 120)):int(p2[:, 1].max() + 170),
         max(0, int(p2[:, 0].min() - 110)):int(p2[:, 0].max() + 110)] = 255
    ys, xs = np.nonzero(piel & caja)
    casco = cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32))
    lleno = np.zeros((alto, ancho), np.uint8)
    cv2.fillConvexPoly(lleno, casco, 255)
    lleno = cv2.erode(lleno, np.ones((21, 21), np.uint8))
    return cv2.GaussianBlur(lleno, (0, 0), 9).astype(np.float64) / 255.0


def camara(p3, p2, ancho, alto, focales=None):
    """pose y focal de la foto: se prueba cada focal y queda la de menor error de reproyeccion"""
    mejor = None
    for f in (focales if focales is not None else np.arange(0.5, 2.0, 0.02) * max(ancho, alto)):
        K = np.array([[f, 0, ancho / 2], [0, f, alto / 2], [0, 0, 1]])
        ok, r, t = cv2.solvePnP(p3, p2, K, None, flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok:
            continue
        pr, _ = cv2.projectPoints(p3, r, t, K, None)
        err = np.sqrt(((pr.reshape(-1, 2) - p2) ** 2).sum(1)).mean()
        if mejor is None or err < mejor[0]:
            mejor = (err, K, r, t)
    return mejor


def focal_comun(fotos):
    """todas las fotos son del mismo celular: una sola focal, la de menor error sumado"""
    mejor = None
    for f in np.arange(0.5, 2.0, 0.01):
        total = 0.0
        for foto, p3, p2 in fotos:
            alto, ancho = foto.shape[:2]
            total += camara(p3, p2, ancho, alto, [f * max(ancho, alto)])[0]
        if mejor is None or total < mejor[0]:
            mejor = (total, f)
    return mejor[1]


def proyectar(foto, p3, p2, P, n, f):
    """color de la foto en cada punto P y su peso"""
    alto, ancho = foto.shape[:2]
    err, K, r, t = camara(p3, p2, ancho, alto, [f * max(ancho, alto)])
    R, _ = cv2.Rodrigues(r)
    centro = (-R.T @ t).ravel()
    uv, _ = cv2.projectPoints(P, r, t, K, None)
    uv = uv.reshape(-1, 2)
    prof = (R @ P.T + t).T[:, 2]
    vista = centro - P
    vista /= np.linalg.norm(vista, axis=1, keepdims=True)
    frente = (n * vista).sum(1)
    # prueba de profundidad: superficie mas cercana a la camara, a media resolucion
    s = 2
    xi = np.clip((uv[:, 0] / s).astype(int), 0, ancho // s - 1)
    yi = np.clip((uv[:, 1] / s).astype(int), 0, alto // s - 1)
    zbuf = np.full((alto // s, ancho // s), np.inf)
    np.minimum.at(zbuf, (yi, xi), prof)
    visible = prof <= zbuf[yi, xi] + 0.004
    dentro = (uv[:, 0] >= 0) & (uv[:, 0] < ancho - 1) & (uv[:, 1] >= 0) & (uv[:, 1] < alto - 1)
    x = np.clip(uv[:, 0], 0, ancho - 2)
    y = np.clip(uv[:, 1], 0, alto - 2)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    F = foto.astype(np.float64)
    color = (F[y0, x0] * (1 - fx) * (1 - fy) + F[y0, x0 + 1] * fx * (1 - fy)
             + F[y0 + 1, x0] * (1 - fx) * fy + F[y0 + 1, x0 + 1] * fx * fy)
    masc = mascara_cara(foto, p2)
    peso = suave(0.25, 0.75, frente) * visible * dentro * masc[y0, x0]
    return color, peso, err, K[0, 0], np.linalg.norm(centro - p3.mean(0))


def igualar(c, ref, sel):
    """lleva los colores c a la media y desviacion de ref (por canal) usando los pixeles sel"""
    mc, sc = c[sel].mean(0), c[sel].std(0) + 1e-6
    mr, sr = ref[sel].mean(0), ref[sel].std(0) + 1e-6
    return (c - mc) / sc * sr + mr


def main():
    datos = json.load(open(os.path.join("referencias", "cara_%s.json" % NOMBRE), encoding="utf-8"))
    m = np.load(os.path.join(CARPETA, NOMBRE + "_mapas.npz"))
    # el atlas de Blender tiene la fila 0 abajo; las imagenes de OpenCV, arriba
    pos = m["pos"].astype(np.float64)[::-1]
    nor = (m["nor"].astype(np.float64) * 2 - 1)[::-1]
    p3todos = dict(zip([str(s) for s in m["nombres"]], m["puntos3d"].astype(np.float64)))

    tex_ruta = os.path.join(CARPETA, NOMBRE + "_cara.jpg")
    copia = os.path.join(CARPETA, NOMBRE + "_cara_escaneo.jpg")
    if not os.path.exists(copia):
        shutil.copy(tex_ruta, copia)
    tex = cv2.imread(copia).astype(np.float64)

    usado = (np.abs(pos).sum(2) > 0) & (pos[:, :, 2] > 1.38)
    P = pos[usado]
    n = nor[usado]
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9

    entradas = []
    for f in datos["fotos"]:
        foto = cv2.imread(f["archivo"])
        if f.get("espejo"):
            foto = foto[:, ::-1].copy()
        noms = [k for k in f["puntos"] if k in p3todos]
        p3 = np.array([p3todos[k] for k in noms])
        p2 = np.array([f["puntos"][k] for k in noms], dtype=np.float64)
        entradas.append((foto, p3, p2, f, noms))
    fc = focal_comun([(e[0], e[1], e[2]) for e in entradas])
    colores, pesos = [], []
    for foto, p3, p2, f, noms in entradas:
        c, w, err, foco, dist = proyectar(foto, p3, p2, P, n, fc)
        print("%s: %d puntos, focal %.0f px, error medio %.1f px, camara a %.2f m, ve %.0f %% de la cabeza" %
              (os.path.basename(f["archivo"]), len(noms), foco, err, dist, 100.0 * (w > 0.5).mean()))
        colores.append(c)
        pesos.append(w)

    # cada foto de costado se iguala a la de frente donde las dos ven bien lo mismo
    for i in range(1, len(colores)):
        sel = (pesos[0] > 0.3) & (pesos[i] > 0.3)
        if sel.sum() > 2000:
            colores[i] = igualar(colores[i], colores[0], sel)
    W3 = np.array(pesos) ** 3
    suma = W3.sum(0)
    color = (np.array(colores) * W3[:, :, None]).sum(0) / np.maximum(suma, 1e-9)[:, None]
    peso = np.array(pesos).max(0)

    # solo la cara y las orejas: del menton para arriba, hasta un poco arriba de las cejas, sin la nuca
    cejas = [v for k, v in p3todos.items() if k.startswith("ceja")]
    zc = max(v[2] for v in cejas)
    menton = json.load(open(os.path.join(CARPETA, NOMBRE + "_medidas.json")))["cara"]["menton"]
    peso *= (suave(menton - 0.034, menton - 0.014, P[:, 2]) * suave(zc + 0.035, zc + 0.012, P[:, 2])
             * suave(0.015, -0.008, P[:, 1]))

    viejo = tex[usado]
    sel = peso > 0.6
    # el resultado se acerca un poco al color del escaneo (cuello y pelo) para que no se note el borde
    mf, sf = color[sel].mean(0), color[sel].std(0) + 1e-6
    mt, st = viejo[sel].mean(0), viejo[sel].std(0) + 1e-6
    ajuste = (color - mf) / sf * (0.7 * sf + 0.3 * st) + (0.6 * mf + 0.4 * mt)
    nuevo = viejo * (1 - peso[:, None]) + np.clip(ajuste, 0, 255) * peso[:, None]
    tex[usado] = nuevo
    cv2.imwrite(tex_ruta, np.clip(tex, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])
    print("cara de las fotos en %d pixeles de la textura (%.0f %% de la cabeza) -> %s" %
          ((peso > 0.5).sum(), 100.0 * (peso > 0.5).mean(), tex_ruta))


main()
