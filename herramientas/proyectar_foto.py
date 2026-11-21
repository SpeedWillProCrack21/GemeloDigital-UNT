# Segunda parte de la cara desde una foto (Python con OpenCV, fuera de Blender):
# 1. con los puntos marcados se calcula donde estaba la camara del celular (solvePnP, probando focales);
# 2. cada pixel de la textura de la cabeza se proyecta en la foto y toma su color si esa parte de la cara
#    mira a la camara y no la tapa otra (prueba de profundidad);
# 3. el color de la foto se iguala al de la textura del escaneo (media y desviacion por canal) para que no
#    se note el borde, y se mezcla con un peso suave.
# py herramientas/proyectar_foto.py Alonso
# Entrada: <N>_mapas.npz (cara_desde_foto.py), <N>_cara.jpg (modelar_avatar.py), referencias/cara_<N>.json
# Salida:  <N>_cara.jpg con la cara de la foto (la del escaneo queda en <N>_cara_escaneo.jpg)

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
    cx = p2[:, 0].mean()
    caja = np.zeros_like(piel)
    caja[max(0, int(p2[:, 1].min() - 120)):int(p2[:, 1].max() + 170), max(0, int(cx - 240)):int(cx + 240)] = 255
    ys, xs = np.nonzero(piel & caja)
    casco = cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32))
    lleno = np.zeros((alto, ancho), np.uint8)
    cv2.fillConvexPoly(lleno, casco, 255)
    lleno = cv2.erode(lleno, np.ones((21, 21), np.uint8))
    return cv2.GaussianBlur(lleno, (0, 0), 9).astype(np.float64) / 255.0


def camara(p3, p2, ancho, alto):
    """pose y focal de la foto: se prueba cada focal y queda la de menor error de reproyeccion"""
    mejor = None
    for f in np.arange(0.5, 2.0, 0.02) * ancho:
        K = np.array([[f, 0, ancho / 2], [0, f, alto / 2], [0, 0, 1]])
        ok, r, t = cv2.solvePnP(p3, p2, K, None, flags=cv2.SOLVEPNP_ITERATIVE)
        if not ok:
            continue
        pr, _ = cv2.projectPoints(p3, r, t, K, None)
        err = np.sqrt(((pr.reshape(-1, 2) - p2) ** 2).sum(1)).mean()
        if mejor is None or err < mejor[0]:
            mejor = (err, K, r, t)
    return mejor


def main():
    datos = json.load(open(os.path.join("referencias", "cara_%s.json" % NOMBRE), encoding="utf-8"))
    foto = cv2.imread(datos["foto"])
    if datos.get("espejo"):
        foto = foto[:, ::-1].copy()
    alto, ancho = foto.shape[:2]
    m = np.load(os.path.join(CARPETA, NOMBRE + "_mapas.npz"))
    pos, nor = m["pos"].astype(np.float64), m["nor"].astype(np.float64) * 2 - 1
    p3 = m["puntos3d"].astype(np.float64)
    p2 = np.array([p["foto"] for p in datos["puntos"]], dtype=np.float64)

    # el modelo esta en Blender (z arriba); la camara de OpenCV mira con y hacia abajo: da igual, solvePnP
    # resuelve la rotacion completa
    err, K, r, t = camara(p3, p2, ancho, alto)
    R, _ = cv2.Rodrigues(r)
    centro = (-R.T @ t).ravel()
    print("camara de la foto: focal %.0f px, error medio %.1f px, a %.2f m de la cara" %
          (K[0, 0], err, np.linalg.norm(centro - p3.mean(0))))

    tex_ruta = os.path.join(CARPETA, NOMBRE + "_cara.jpg")
    copia = os.path.join(CARPETA, NOMBRE + "_cara_escaneo.jpg")
    if not os.path.exists(copia):
        shutil.copy(tex_ruta, copia)
    tex = cv2.imread(copia).astype(np.float64)
    N = tex.shape[0]
    # el atlas de Blender tiene la fila 0 abajo; las imagenes de OpenCV, arriba
    pos, nor = pos[::-1], nor[::-1]

    usado = (np.abs(pos).sum(2) > 0) & (pos[:, :, 2] > 1.38)
    P = pos[usado]
    n = nor[usado]
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    uv, _ = cv2.projectPoints(P, r, t, K, None)
    uv = uv.reshape(-1, 2)
    cam = (R @ P.T + t).T
    prof = cam[:, 2]
    # cuanto mira cada punto a la camara
    vista = centro - P
    vista /= np.linalg.norm(vista, axis=1, keepdims=True)
    frente = (n * vista).sum(1)

    # prueba de profundidad: mapa de la superficie mas cercana a la camara, a media resolucion
    s = 2
    xi = np.clip((uv[:, 0] / s).astype(int), 0, ancho // s - 1)
    yi = np.clip((uv[:, 1] / s).astype(int), 0, alto // s - 1)
    zbuf = np.full((alto // s, ancho // s), np.inf)
    np.minimum.at(zbuf, (yi, xi), prof)
    visible = prof <= zbuf[yi, xi] + 0.004

    dentro = (uv[:, 0] >= 0) & (uv[:, 0] < ancho - 1) & (uv[:, 1] >= 0) & (uv[:, 1] < alto - 1)
    # color bilineal de la foto en cada punto proyectado
    x = np.clip(uv[:, 0], 0, ancho - 2)
    y = np.clip(uv[:, 1], 0, alto - 2)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    F = foto.astype(np.float64)
    color = (F[y0, x0] * (1 - fx) * (1 - fy) + F[y0, x0 + 1] * fx * (1 - fy)
             + F[y0 + 1, x0] * (1 - fx) * fy + F[y0 + 1, x0 + 1] * fx * fy)
    masc = mascara_cara(foto, p2)
    cv2.imwrite(os.path.join(CARPETA, NOMBRE + "_mascara_foto.jpg"), (masc * 255).astype(np.uint8))
    peso = suave(0.35, 0.75, frente) * visible * dentro * masc[y0, x0]
    # solo la cara: del menton para arriba y sin la parte de atras de la cabeza
    x0 = float(np.median(p3[:, 0]))
    zc = float(p3[:, 2].max())                      # altura de las cejas
    peso *= suave(1.43, 1.45, P[:, 2]) * suave(-0.02, -0.07, P[:, 1])
    # de lado y arriba de las cejas la forma de la cabeza no calza con la foto (pelo, sienes): ahi se deja
    # el escaneo, con un borde suave
    peso *= suave(0.078, 0.038, np.abs(P[:, 0] - x0)) * suave(zc + 0.035, zc + 0.012, P[:, 2])

    viejo = tex[usado]
    sel = peso > 0.6
    # igualar el color de la foto al de la textura en la zona de la cara (media y desviacion por canal)
    mf, sf = color[sel].mean(0), color[sel].std(0) + 1e-6
    mt, st = viejo[sel].mean(0), viejo[sel].std(0) + 1e-6
    ajuste = (color - mf) / sf * (0.5 * sf + 0.5 * st) + (0.35 * mf + 0.65 * mt)
    nuevo = viejo * (1 - peso[:, None]) + np.clip(ajuste, 0, 255) * peso[:, None]
    tex[usado] = nuevo
    cv2.imwrite(tex_ruta, np.clip(tex, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])
    print("cara de la foto en %d pixeles de la textura (%.0f %% de la cabeza) -> %s" %
          ((peso > 0.5).sum(), 100.0 * (peso > 0.5).mean(), tex_ruta))


main()
