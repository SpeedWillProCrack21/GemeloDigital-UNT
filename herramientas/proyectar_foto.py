# Segunda parte de la cara desde fotos (Python con OpenCV, fuera de Blender). Con varias fotos (frente y tres
# cuartos de cada lado) la cara, las mejillas y las orejas salen de fotos reales y no queda una "mascara":
# 1. por cada foto, con los puntos marcados se calcula donde estaba la camara (solvePnP, una focal para todas);
# 2. cada pixel de la textura de la cabeza se proyecta en cada foto; su peso es cuanto mira esa parte a la
#    camara, si no la tapa otra (prueba de profundidad) y si cae en la piel de la cara en la foto;
# 3. los lentes: con su contorno marcado en la foto de frente se ubican en 3D (apoyados en la nariz) y se
#    guardan para modelarlos (rig_escaneo.py); en cada foto se borra el marco, asi no queda pintado en la piel,
#    y lo que ninguna foto ve sin marco se rellena con la piel de alrededor;
# 4. el color de cada foto de costado se iguala al de la foto de frente donde las dos ven lo mismo;
# 5. se mezclan dando prioridad a la foto que mejor ve cada punto (peso al cubo) y el resultado se acerca un
#    poco al color del escaneo para que no se note el borde con el pelo y el cuello.
# py herramientas/proyectar_foto.py Sanguinetti
# Entrada: <N>_mapas.npz (cara_desde_foto.py), <N>_cara.jpg (modelar_avatar.py), referencias/cara_<N>.json
# Salida:  <N>_cara.jpg con la cara de las fotos (la del escaneo queda en <N>_cara_escaneo.jpg)
#          <N>_lentes.json con la forma de los lentes, si estan marcados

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


def proyectar(foto, cam, p2, P, n, sin_marco):
    """color de la foto en cada punto P y su peso"""
    alto, ancho = foto.shape[:2]
    err, K, r, t = cam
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
    return color, peso, peso * sin_marco[y0, x0], np.linalg.norm(centro - P.mean(0))


def igualar(c, ref, sel):
    """lleva los colores c a la media y desviacion de ref (por canal) usando los pixeles sel"""
    mc, sc = c[sel].mean(0), c[sel].std(0) + 1e-6
    mr, sr = ref[sel].mean(0), ref[sel].std(0) + 1e-6
    return (c - mc) / sc * sr + mr


# ---------------------------------------------------------------- lentes

def rayo(cam, uv):
    """origen y direccion (mundo) del rayo de la camara por el pixel uv"""
    _, K, r, t = cam
    R, _ = cv2.Rodrigues(r)
    o = (-R.T @ t).ravel()
    d = R.T @ np.linalg.inv(K) @ np.array([uv[0], uv[1], 1.0])
    return o, d / np.linalg.norm(d)


def superficie_y(P, x, z, radio=0.003):
    """la y mas adelantada de la cara en (x, z) (adelante es -y)"""
    cerca = (np.abs(P[:, 0] - x) < radio) & (np.abs(P[:, 2] - z) < radio)
    return P[cerca, 1].min() if cerca.any() else None


def ubicar_lentes(L, cam, P, p3):
    """los puntos marcados de cada aro se llevan a un plano frente a los ojos. El plano tiene la inclinacion
    de unos lentes puestos (la parte de abajo mas cerca de la cara) y se curva un poco hacia las sienes. La
    parte de atras del marco queda 12 mm delante de los ojos, sin que el puente se meta en la nariz ni los
    aros en las mejillas."""
    xc = 0.5 * (p3["pupila derecha"][0] + p3["pupila izquierda"][0])
    zc = 0.5 * (p3["pupila derecha"][2] + p3["pupila izquierda"][2])
    fondo = L["fondo"]

    def plano(y0, x, z):
        return y0 + (zc - z) * 0.14 + 0.09 * max(0.0, abs(x - xc) - 0.03)

    def llevar(uv, y0):
        o, d = rayo(cam, uv)
        q = o + d * ((y0 - o[1]) / d[1])
        for _ in range(6):
            q = o + d * ((plano(y0, q[0], q[2]) - o[1]) / d[1])
        return q

    ojos = 0.5 * (p3["pupila derecha"][1] + p3["pupila izquierda"][1])
    y0 = ojos - 0.015
    for _ in range(3):
        puente = 0.5 * (llevar(L["derecho"][1], y0) + llevar(L["izquierdo"][0], y0))
        yn = superficie_y(P, puente[0], puente[2] - 0.004)
        y0 += min(ojos - 0.012, yn - 0.001) - (puente[1] + fondo)
    # la parte de atras del marco no se mete en la cara: se recorre el contorno y se adelanta si hace falta
    empuje = 0.0
    for lado in ("derecho", "izquierdo"):
        pts = L[lado]
        for i in range(len(pts)):
            for f in np.linspace(0, 1, 8, endpoint=False):
                uv = np.array(pts[i]) * (1 - f) + np.array(pts[(i + 1) % len(pts)]) * f
                q = llevar(uv, y0)
                ys = superficie_y(P, q[0], q[2])
                # el costado de la nariz no cuenta: ahi el marco pasa por delante de las almohadillas
                if ys is not None and 0.018 < abs(q[0] - xc) < 0.055:
                    empuje = max(empuje, q[1] + fondo - (ys - 0.001))
    empuje = min(empuje, 0.006)
    y0 -= empuje
    geo = {"ancho": L["ancho"], "fondo": fondo, "color": L.get("color", [0.03, 0.03, 0.035])}
    for lado in ("derecho", "izquierdo"):
        geo[lado] = [llevar(uv, y0).tolist() for uv in L[lado]]
    geo["bisagras"] = [llevar(uv, y0).tolist() for uv in L["bisagras"]]
    geo["orejas"] = [p3["oreja derecha arriba"].tolist(), p3["oreja izquierda arriba"].tolist()]
    print("lentes: adelantados %.1f mm por las mejillas, %.0f mm de bisagra a bisagra" %
          (1000 * empuje, 1000 * (geo["bisagras"][1][0] - geo["bisagras"][0][0])))
    return geo


def contorno(pts, radio=0.011, pasos=8):
    """poligono cerrado con las esquinas redondeadas (curva de radio ~'radio' en cada esquina); los lados quedan
    donde se marcaron"""
    p = np.array(pts, dtype=np.float64)
    out = []
    for i in range(len(p)):
        a, b, c = p[i - 1], p[i], p[(i + 1) % len(p)]
        u = b + (a - b) * min(radio / np.linalg.norm(a - b), 0.45)
        v = b + (c - b) * min(radio / np.linalg.norm(c - b), 0.45)
        for s in np.linspace(0, 1, pasos):
            out.append((1 - s) ** 2 * u + 2 * (1 - s) * s * b + s * s * v)
    return np.array(out)


def mascara_lentes(foto, cam, geo, extra, con_vidrio):
    """donde esta el marco en la foto (aros, puente y patillas proyectados), un poco agrandado. Dentro de esa
    franja solo cuentan los pixeles oscuros, para no perder ojos ni cejas. En las fotos de costado tambien se
    saca lo que se ve a traves del vidrio (reflejos y el ojo corrido por el lente): los ojos salen de la de frente."""
    alto, ancho = foto.shape[:2]
    _, K, r, t = cam
    R, _ = cv2.Rodrigues(r)

    def px(pts):
        return cv2.projectPoints(np.array(pts, dtype=np.float64), r, t, K, None)[0].reshape(-1, 2)

    def grueso(p):
        prof = (R @ np.array(p) + t.ravel())[2]
        return K[0, 0] / prof

    franja = np.zeros((alto, ancho), np.uint8)
    w = geo["ancho"]
    for lado in ("derecho", "izquierdo"):
        c = contorno(geo[lado])
        k = grueso(c.mean(0))
        cv2.polylines(franja, [px(c).astype(np.int32)], True, 255, max(2, int(k * w * 1.6)))
    for a, b in (geo["derecho"][1], geo["izquierdo"][0]), (geo["derecho"][0], geo["bisagras"][0]), \
            (geo["izquierdo"][1], geo["bisagras"][1]):
        q = px([a, b]).astype(np.int32)
        cv2.line(franja, tuple(q[0]), tuple(q[1]), 255, max(2, int(grueso(a) * w * 1.6)))
    # puente y almohadillas: todo lo que queda entre los dos aros sobre la nariz (solo cuenta lo oscuro)
    cv2.fillPoly(franja, [px([geo["derecho"][1], geo["izquierdo"][0], geo["izquierdo"][4], geo["derecho"][2]]).astype(np.int32)], 255)
    franja = cv2.dilate(franja, np.ones((2 * extra + 1, 2 * extra + 1), np.uint8))
    # patillas: sobre el pelo no se notan (oscuro sobre oscuro); solo se borran donde pasan por la piel
    patillas = np.zeros_like(franja)
    for h, o in zip(geo["bisagras"], geo["orejas"]):
        q = px([h, o]).astype(np.int32)
        cv2.line(patillas, tuple(q[0]), tuple(q[1]), 255, max(2, int(grueso(h) * 0.004)))
    ycc = cv2.cvtColor(foto, cv2.COLOR_BGR2YCrCb)
    piel = cv2.dilate(cv2.inRange(ycc, (40, 133, 77), (255, 175, 130)), np.ones((15, 15), np.uint8))
    franja |= cv2.dilate(patillas, np.ones((2 * extra + 1, 2 * extra + 1), np.uint8)) & piel
    gris = cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY)
    oscuro = (gris < 0.6 * np.median(gris[franja > 0])).astype(np.uint8) * 255
    # agrandado: el borde del vidrio junto al marco tiene un brillo claro
    marco = cv2.dilate(oscuro & franja, np.ones((13, 13), np.uint8))
    # brillos del vidrio (verdes o azules, la piel nunca lo es): ese pedazo lo pone otra foto o el relleno
    lab = cv2.cvtColor(foto, cv2.COLOR_BGR2LAB).astype(np.int16)
    vidrio = np.zeros_like(franja)
    for lado in ("derecho", "izquierdo"):
        cv2.fillPoly(vidrio, [px(contorno(geo[lado])).astype(np.int32)], 255)
    brillo = (vidrio > 0) & (lab[:, :, 0] > 90) & ((lab[:, :, 1] < 124) | (lab[:, :, 2] < 122))
    marco |= cv2.dilate(brillo.astype(np.uint8) * 255, np.ones((11, 11), np.uint8))
    if con_vidrio:
        for lado in ("derecho", "izquierdo"):
            cv2.fillPoly(marco, [px(contorno(geo[lado])).astype(np.int32)], 255)
        marco = cv2.dilate(marco, np.ones((2 * extra + 1, 2 * extra + 1), np.uint8))
    return 1.0 - np.minimum(1.0, 1.5 * cv2.GaussianBlur(marco, (0, 0), 4).astype(np.float64) / 255.0)


def quitar_reflejo(foto, cam, geo):
    """a traves del vidrio se suma el reflejo del lente y baja el contraste: foto = t * piel + (1 - t) * R.
    Se compara la piel vista por el vidrio (sin lo oscuro: ojo y pestanas) con la mejilla debajo del marco: el
    contraste (desviacion robusta, para que no influyan sombras) y el color dan t, las medianas dan el reflejo R; despues
    se despeja la piel en todo el vidrio."""
    _, K, r, t = cam
    alto, ancho = foto.shape[:2]
    F = foto.astype(np.float64)
    gris = F.mean(2)

    def desvio(v):
        return 1.4826 * np.median(np.abs(v - np.median(v))) + 1e-6

    for lado in ("derecho", "izquierdo"):
        poly = cv2.projectPoints(contorno(geo[lado]), r, t, K, None)[0].reshape(-1, 2).astype(np.int32)
        aro = np.zeros((alto, ancho), np.uint8)
        cv2.fillPoly(aro, [poly], 255)
        x0, y0, w, h = cv2.boundingRect(poly)
        vidrio = cv2.erode(aro, np.ones((21, 21), np.uint8))
        # la piel del vidrio: todo menos lo oscuro (ojo, pestanas, cejas)
        adentro = vidrio > 0
        adentro &= gris > np.percentile(gris[adentro], 35)
        filas = np.zeros_like(aro)
        filas[y0 + h:y0 + h + int(0.25 * h), x0 + w // 6:x0 + w - w // 6] = 255
        afuera = (filas & ~cv2.dilate(aro, np.ones((15, 15), np.uint8))) > 0
        if adentro.sum() < 200 or afuera.sum() < 200:
            continue
        # el reflejo es casi gris: ademas del contraste, baja el color de la piel en la misma proporcion
        lab = cv2.cvtColor(foto, cv2.COLOR_BGR2LAB).astype(np.float64)[:, :, 1:] - 128
        croma = np.linalg.norm(np.median(lab[adentro], axis=0)) / (np.linalg.norm(np.median(lab[afuera], axis=0)) + 1e-6)
        tt = float(np.clip(0.5 * (desvio(gris[adentro]) / desvio(gris[afuera]) + croma), 0.55, 1.0))
        if tt > 0.97:
            continue
        mi, mo = np.median(F[adentro], axis=0), np.median(F[afuera], axis=0)
        R = (mi - tt * mo) / (1 - tt)
        limpio = (F - (1 - tt) * R) / tt
        f = cv2.GaussianBlur(cv2.erode(aro, np.ones((9, 9), np.uint8)), (0, 0), 3).astype(np.float64)[:, :, None] / 255.0
        F = F * (1 - f) + limpio * f
    return np.clip(F, 0, 255).astype(np.uint8)


def detras_lentes(P, geo):
    """1 en los puntos de la cara que quedan detras de los aros (vistos de frente) o debajo de las patillas"""
    t = np.zeros(len(P))
    cerca = P[:, 1] < geo["derecho"][0][1] + 0.05
    # los aros se dibujan en una grilla (x, z) de medio milimetro, un poco agrandados
    x0, z0, k = -0.15, 1.40, 2000.0
    grilla = np.zeros((600, 600), np.uint8)
    for lado in ("derecho", "izquierdo"):
        c = contorno(geo[lado])[:, [0, 2]]
        cv2.fillPoly(grilla, [((c - (x0, z0)) * k).astype(np.int32)], 255)
    grilla = cv2.dilate(grilla, np.ones((9, 9), np.uint8))
    gx = np.clip(((P[:, 0] - x0) * k).astype(int), 0, 599)
    gz = np.clip(((P[:, 2] - z0) * k).astype(int), 0, 599)
    t[cerca & (grilla[gz, gx] > 0)] = 1.0
    for h, o in zip(geo["bisagras"], geo["orejas"]):
        a, b = np.array(h), np.array(o)
        d = b - a
        u = np.clip(((P - a) @ d) / (d @ d), 0, 1)
        dist = np.linalg.norm(P - (a + u[:, None] * d), axis=1)
        t = np.maximum(t, suave(0.006, 0.003, dist))
    return t


# ---------------------------------------------------------------- principal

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
    camaras = []
    for foto, p3, p2, f, noms in entradas:
        alto, ancho = foto.shape[:2]
        camaras.append(camara(p3, p2, ancho, alto, [fc * max(ancho, alto)]))

    geo = None
    if "lentes" in datos:
        geo = ubicar_lentes(datos["lentes"], camaras[0], P, p3todos)
        json.dump(geo, open(os.path.join(CARPETA, NOMBRE + "_lentes.json"), "w"), indent=1)

    colores, pesos, limpios = [], [], []
    for i, ((foto, p3, p2, f, noms), cam) in enumerate(zip(entradas, camaras)):
        sin_marco = np.ones(foto.shape[:2]) if geo is None else mascara_lentes(foto, cam, geo, 6 if i == 0 else 22, i > 0)
        if geo is not None:
            foto = quitar_reflejo(foto, cam, geo)
        c, w, wl, dist = proyectar(foto, cam, p2, P, n, sin_marco)
        print("%s: %d puntos, focal %.0f px, error medio %.1f px, camara a %.2f m, ve %.0f %% de la cabeza" %
              (os.path.basename(f["archivo"]), len(noms), cam[1][0, 0], cam[0], dist, 100.0 * (w > 0.5).mean()))
        colores.append(c)
        pesos.append(w)
        limpios.append(wl)

    # cada foto de costado se iguala a la de frente donde las dos ven bien lo mismo
    for i in range(1, len(colores)):
        sel = (limpios[0] > 0.3) & (limpios[i] > 0.3)
        if sel.sum() > 2000:
            colores[i] = igualar(colores[i], colores[0], sel)
    W3 = np.array(limpios) ** 3
    suma = W3.sum(0)
    color = (np.array(colores) * W3[:, :, None]).sum(0) / np.maximum(suma, 1e-9)[:, None]
    peso = np.array(pesos).max(0)
    # hueco: lo que alguna foto ve, pero en todas lo tapa el marco
    limpio = np.array(limpios).max(0)
    hueco = (peso > 0.1) & (limpio < 0.5 * peso) & (limpio < 0.15)

    # solo la cara y las orejas: del menton para arriba, hasta un poco arriba de las cejas, sin la nuca
    cejas = [v for k, v in p3todos.items() if k.startswith("ceja")]
    zc = max(v[2] for v in cejas)
    menton = json.load(open(os.path.join(CARPETA, NOMBRE + "_medidas.json")))["cara"]["menton"]
    zona = (suave(menton - 0.034, menton - 0.014, P[:, 2]) * suave(zc + 0.035, zc + 0.012, P[:, 2])
            * suave(0.015, -0.008, P[:, 1]))
    peso *= zona
    # detras de los lentes y bajo las patillas el escaneo tiene los lentes pintados (blancos): ahi siempre va
    # la foto, y si ninguna lo ve limpio, el relleno
    if geo is not None:
        tapado = detras_lentes(P, geo)
        peso = np.maximum(peso, tapado)
        # detras del vidrio solo vale la foto de frente y bien de frente; de canto se ve el reflejo
        hueco |= (tapado > 0.5) & (limpio < 0.3)

    viejo = tex[usado]
    sel = (peso > 0.6) & ~hueco
    # el resultado se acerca un poco al color del escaneo (cuello y pelo) para que no se note el borde
    mf, sf = color[sel].mean(0), color[sel].std(0) + 1e-6
    mt, st = viejo[sel].mean(0), viejo[sel].std(0) + 1e-6
    ajuste = (color - mf) / sf * (0.7 * sf + 0.3 * st) + (0.6 * mf + 0.4 * mt)

    # el hueco del marco se rellena con la piel buena de alrededor: promedio pesado en la textura, primero de
    # cerca y, donde no alcanza, cada vez mas lejos (asi no se arrastran rayas como con un relleno por bordes)
    # solo es buena la piel que alguna foto ve bien y sin marco; donde las fotos la ven poco (borde de la
    # mascara, de canto) su color se va fundiendo con el relleno
    filas, cols = np.nonzero(usado)
    bueno = np.zeros(tex.shape[:2], np.float32)
    bueno[filas, cols] = (limpio > 0.5).astype(np.float32)
    capa = np.zeros(tex.shape, np.float32)
    capa[filas, cols] = np.clip(ajuste, 0, 255)
    relleno = viejo.copy()
    falta = np.ones(len(P), dtype=bool)
    for sigma in (3, 6, 12, 24, 48):
        num = cv2.GaussianBlur(capa * bueno[:, :, None], (0, 0), sigma)
        den = cv2.GaussianBlur(bueno, (0, 0), sigma)
        alcanza = falta & (den[filas, cols] > 0.15)
        relleno[alcanza] = num[filas, cols][alcanza] / den[filas, cols][alcanza][:, None]
        falta &= ~alcanza
    a = suave(0.2, 0.6, limpio)[:, None]
    final = np.clip(ajuste, 0, 255) * a + relleno * (1 - a)
    nuevo = viejo * (1 - peso[:, None]) + final * peso[:, None]
    tex[usado] = nuevo
    cv2.imwrite(tex_ruta, np.clip(tex, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 93])
    print("cara de las fotos en %d pixeles de la textura (%.0f %% de la cabeza), %d rellenados bajo el marco -> %s" %
          ((peso > 0.5).sum(), 100.0 * (peso > 0.5).mean(), int(hueco.sum()), tex_ruta))


main()
