# Cara del avatar desde fotos reales (Python + OpenCV + MediaPipe). Pasos:
# 1. puntos 2D de la cara en cada foto con MediaPipe (esquinas de los ojos, nariz, boca, menton);
# 2. los mismos puntos en 3D: se renderiza la cabeza de frente con su profundidad, MediaPipe los busca en el
#    render y cada uno se lleva a 3D con la profundidad y la inversa de la proyeccion;
# 3. camara de cada foto con solvePnP (3D de la malla <-> 2D de la foto) y refinada con solvePnPRefineLM;
# 4. cada texel de la cara se ubica en 3D con coordenadas baricentricas en el espacio UV, se proyecta en la
#    foto y toma su color si la camara lo ve (prueba con la profundidad renderizada desde esa camara);
# 5. peso max(0, n.v)^2 por una mascara del ovalo de la cara con el borde difuminado; las fotos se combinan
#    por peso;
# 6. antes de mezclar, el color de cada foto se lleva al de la piel del escaneo (media y desviacion en LAB,
#    medidas en las mejillas).
# Si la persona usa lentes, se borran de la foto (relleno con la piel de alrededor) y se guarda su forma para
# modelarlos aparte (lentes.py).
# py herramientas/proyectar_cara.py Alonso v1
# Necesita: pip install mediapipe, y el modelo face_landmarker.task de Google en herramientas/modelos/
# (https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task)
# Entrada: <N>_cabeza.npz (exportar_cabeza.py), <N>_cara_escaneo.jpg, <N>_textura.jpg, referencias/cara_<N>.json
# Salida:  recursos/escaneos/<N>/intentos/<v>/: <N>_cara.jpg, <N>_lentes.json y vistas para revisar

import json
import os
import sys
import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

# se fijan con preparar() (tambien los usa retro_textura.py)
NOMBRE = AVATAR = SALIDA = None


def preparar(nombre, version):
    global NOMBRE, AVATAR, SALIDA
    NOMBRE = nombre
    AVATAR = os.path.join("GemeloDigital", "recursos", "avatares", nombre)
    SALIDA = os.path.join("GemeloDigital", "recursos", "escaneos", nombre, "intentos", version)
MODELO_MP = os.path.join("herramientas", "modelos", "face_landmarker.task")

# indices de la malla de MediaPipe (468 puntos); derecho/izquierdo de la persona
PUNTOS = {
    "ojo derecho afuera": 33, "ojo derecho adentro": 133,
    "ojo izquierdo adentro": 362, "ojo izquierdo afuera": 263,
    "punta de la nariz": 1, "base de la nariz": 2,
    "comisura derecha": 61, "comisura izquierda": 291,
    "labio de arriba": 0, "labio de abajo": 17, "menton": 152,
}
OVALO = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148,
         176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
OJO_DER = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
OJO_IZQ = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
CEJA_DER = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
CEJA_IZQ = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
MEJILLAS = [50, 280]


def suave(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- rasterizado

def rasterizar(p2, tris, ancho, alto, z=None):
    """para cada pixel (centro en coordenadas enteras): que triangulo lo cubre (-1 si ninguno) y sus coordenadas
    baricentricas. Con z se queda el triangulo mas cercano y devuelve tambien la profundidad."""
    tri = np.full((alto, ancho), -1, np.int32)
    bar = np.zeros((alto, ancho, 3))
    zbuf = np.full((alto, ancho), np.inf)
    for k, (a, b, c) in enumerate(tris):
        if z is not None and min(z[a], z[b], z[c]) < 0.05:      # detras de la camara o casi
            continue
        A, B, C = p2[a], p2[b], p2[c]
        x0 = max(int(np.ceil(min(A[0], B[0], C[0]))), 0)
        x1 = min(int(np.floor(max(A[0], B[0], C[0]))), ancho - 1)
        y0 = max(int(np.ceil(min(A[1], B[1], C[1]))), 0)
        y1 = min(int(np.floor(max(A[1], B[1], C[1]))), alto - 1)
        if x1 < x0 or y1 < y0:
            continue
        det = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1])
        if abs(det) < 1e-12:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        l0 = ((B[1] - C[1]) * (xs - C[0]) + (C[0] - B[0]) * (ys - C[1])) / det
        l1 = ((C[1] - A[1]) * (xs - C[0]) + (A[0] - C[0]) * (ys - C[1])) / det
        l2 = 1 - l0 - l1
        dentro = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
        zona = (slice(y0, y1 + 1), slice(x0, x1 + 1))
        if z is not None:
            zz = l0 * z[a] + l1 * z[b] + l2 * z[c]
            dentro &= zz < zbuf[zona]
            zbuf[zona][dentro] = zz[dentro]
        tri[zona][dentro] = k
        bar[zona][dentro] = np.stack([l0, l1, l2], -1)[dentro]
    return tri, bar, zbuf


def muestrear(img, x, y):
    """color de img en las posiciones (x, y) con interpolacion bilineal (remap en bloques de 1024)"""
    n, w = len(x), 1024
    if n == 0:
        return np.zeros((0,) + img.shape[2:], img.dtype)
    h = (n + w - 1) // w
    mx = np.zeros(h * w, np.float32)
    my = np.zeros(h * w, np.float32)
    mx[:n], my[:n] = x, y
    return cv2.remap(img, mx.reshape(h, w), my.reshape(h, w), cv2.INTER_LINEAR).reshape(h * w, -1)[:n]


def a_camara(K, R, t, X):
    """puntos del mundo a pixeles y profundidad"""
    c = X @ R.T + t
    return (c[:, :2] / c[:, 2:]) * (K[0, 0], K[1, 1]) + (K[0, 2], K[1, 2]), c[:, 2]


# ---------------------------------------------------------------- MediaPipe

DETECTOR = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=MODELO_MP), num_faces=1))


def detectar(img, con_z=False):
    """los 478 puntos de MediaPipe en pixeles, o None si no encuentra la cara. Con con_z tambien la
    profundidad de cada punto (en pixeles, mas chica = mas cerca de la camara)"""
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    res = DETECTOR.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    if not res.face_landmarks:
        return None
    alto, ancho = img.shape[:2]
    if con_z:
        return np.array([(p.x * ancho, p.y * alto, p.z * ancho) for p in res.face_landmarks[0]])
    return np.array([(p.x * ancho, p.y * alto) for p in res.face_landmarks[0]])


def marcar_a_mano(img, titulo):
    """respaldo: se hace clic en los puntos, en el orden de PUNTOS"""
    pts = []
    vista = img.copy()

    def clic(ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN and len(pts) < len(PUNTOS):
            pts.append((x, y))
            cv2.circle(vista, (x, y), 4, (0, 0, 255), -1)
    cv2.namedWindow(titulo)
    cv2.setMouseCallback(titulo, clic)
    nombres = list(PUNTOS)
    while len(pts) < len(PUNTOS):
        v = vista.copy()
        cv2.putText(v, "clic: " + nombres[len(pts)], (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
        cv2.imshow(titulo, v)
        if cv2.waitKey(20) == 27:
            sys.exit("cancelado")
    cv2.destroyWindow(titulo)
    malla = np.zeros((478, 2))
    for n, p in zip(nombres, pts):
        malla[PUNTOS[n]] = p
    return malla


# ---------------------------------------------------------------- render de frente

def render_frente(cab, texturas, lado=1024, dist=0.6):
    """cabeza de frente con camara en perspectiva; color de la textura y profundidad por pixel"""
    cara = json.load(open(os.path.join(AVATAR, NOMBRE + "_medidas.json")))["cara"]
    objetivo = np.array([cara["x0"], cara["ym"], cara["boca"] + 0.04])
    C = objetivo + (0, -dist, 0)
    R = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])      # el avatar mira hacia -y
    t = -R @ C
    f = lado * dist / 0.30
    K = np.array([[f, 0, lado / 2], [0, f, lado / 2], [0, 0, 1]])
    p2, z = a_camara(K, R, t, cab["V"])
    tri, bar, zbuf = rasterizar(p2, cab["tris"], lado, lado, z)
    img = np.zeros((lado, lado, 3), np.uint8)
    hay = tri >= 0
    k = tri[hay]
    uv = (cab["uv"][k] * bar[hay][:, :, None]).sum(1)
    for i, tex in enumerate(texturas):
        sel = cab["de_cara"][k] == (i == 0)
        th, tw = tex.shape[:2]
        mx = (uv[sel, 0] * tw - 0.5).astype(np.float32)
        my = ((1 - uv[sel, 1]) * th - 0.5).astype(np.float32)
        col = muestrear(tex, mx, my)
        img[np.nonzero(hay)[0][sel], np.nonzero(hay)[1][sel]] = col
    return img, (K, R, t), tri, bar


def a_3d(cab, tri, bar, uv):
    """punto 3D bajo el pixel uv del render (con la profundidad: el triangulo visible y sus baricentricas)"""
    x, y = int(round(uv[0])), int(round(uv[1]))
    k = tri[y, x]
    if k < 0:
        return None
    return (cab["V"][cab["tris"][k]] * bar[y, x][:, None]).sum(0)


# ---------------------------------------------------------------- camara de la foto

def camara(p3, p2, ancho, alto):
    """solvePnP con focal inicial = ancho de la imagen y centro optico en el centro; despues refinado con LM.
    Se prueban varios metodos y solo valen las poses con la cara delante de la camara (la otra solucion,
    detras de la cabeza, tambien puede dar poco error)"""
    K = np.array([[ancho, 0, ancho / 2], [0, ancho, alto / 2], [0, 0, 1]], dtype=np.float64)
    mejor = None
    for metodo in (cv2.SOLVEPNP_SQPNP, cv2.SOLVEPNP_EPNP, cv2.SOLVEPNP_ITERATIVE):
        ok, r, t = cv2.solvePnP(p3, p2, K, None, flags=metodo)
        if not ok:
            continue
        r, t = cv2.solvePnPRefineLM(p3, p2, K, None, r, t)
        R = cv2.Rodrigues(r)[0]
        if ((p3 @ R.T + t.ravel())[:, 2] < 0.1).any():
            continue
        pr, _ = cv2.projectPoints(p3, r, t, K, None)
        err = np.sqrt(((pr.reshape(-1, 2) - p2) ** 2).sum(1))
        if mejor is None or err.mean() < mejor[3].mean():
            mejor = (K, R, t.ravel(), err)
    return mejor


def informar(fotos, camaras, nombres):
    for (foto, lm, nom), (K, R, t, err) in zip(fotos, camaras):
        print("%s: focal %.0f px, error de reproyeccion medio %.1f px (maximo %.1f px en '%s')%s" %
              (nom, K[0, 0], err.mean(), err.max(), nombres[int(err.argmax())],
               "  AVISO: mayor a 8 px" if err.mean() > 8 else ""))


def focal_comun(fotos, camaras, p3, nombres):
    """una sola focal para todas las fotos, refinada con LM junto con las poses (calibrateCamera con el centro
    optico fijo en el centro de la imagen y sin distorsion)"""
    alto, ancho = fotos[0][0].shape[:2]
    obj = [p3.astype(np.float32)] * len(fotos)
    img = [lm[[PUNTOS[n] for n in nombres]].astype(np.float32) for _, lm, _ in fotos]
    K0 = camaras[0][0].copy()
    banderas = (cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_PRINCIPAL_POINT | cv2.CALIB_FIX_ASPECT_RATIO |
                cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_K1 | cv2.CALIB_FIX_K2 | cv2.CALIB_FIX_K3)
    _, K, _, rs, ts = cv2.calibrateCamera(obj, img, (ancho, alto), K0, np.zeros(5), flags=banderas)
    nuevas = []
    for (foto, lm, nom), r, t, p2 in zip(fotos, rs, ts, img):
        r, t = cv2.solvePnPRefineLM(p3, p2.astype(np.float64), K, None, r, t)
        pr, _ = cv2.projectPoints(p3, r, t, K, None)
        nuevas.append((K, cv2.Rodrigues(r)[0], t.ravel(), np.sqrt(((pr.reshape(-1, 2) - p2) ** 2).sum(1))))
    return nuevas


# ---------------------------------------------------------------- lentes en la foto

def quitar_lentes(foto, lm, con_vidrio):
    """borra el marco negro de los lentes. En una caja que va de sien a sien y de las cejas a la mitad de la
    nariz, el marco es lo oscuro (sin ojos ni cejas) que forma una pieza grande; el vidrio es lo que queda
    encerrado por los aros. El marco se rellena con la piel de alrededor (promedio pesado de cerca a lejos).
    Devuelve la foto limpia, la mascara del marco y la de los vidrios."""
    alto, ancho = foto.shape[:2]
    ojos = np.linalg.norm(lm[33] - lm[263])
    gris = cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY).astype(np.float64)
    mejillas = cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[[50, 101, 36, 205]].astype(np.int32),
                                                                 lm[[280, 330, 266, 425]].astype(np.int32)], 1) > 0
    piel = np.median(gris[mejillas])
    cejas = min(lm[CEJA_DER][:, 1].min(), lm[CEJA_IZQ][:, 1].min())
    ojo_y = 0.5 * (lm[OJO_DER][:, 1].mean() + lm[OJO_IZQ][:, 1].mean())
    caja = np.zeros((alto, ancho), np.uint8)
    caja[int(cejas - 0.05 * ojos):int(ojo_y + 0.65 * ojos),
         int(min(lm[234][0], lm[454][0]) - 0.1 * ojos):int(max(lm[234][0], lm[454][0]) + 0.1 * ojos)] = 255
    protegido = np.zeros((alto, ancho), np.uint8)
    for idx in (OJO_DER, OJO_IZQ):
        cv2.fillPoly(protegido, [cv2.convexHull(lm[idx].astype(np.int32))], 255)
    protegido = cv2.dilate(protegido, np.ones((int(0.06 * ojos) | 1,) * 2, np.uint8))
    for idx in (CEJA_DER, CEJA_IZQ):
        cv2.fillPoly(protegido, [cv2.convexHull(lm[idx].astype(np.int32))], 255)
    cara = cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[OVALO].astype(np.int32)], 255)
    caja &= cv2.dilate(cara, np.ones((int(0.12 * ojos) | 1,) * 2, np.uint8))
    oscuro = ((gris < 0.55 * piel).astype(np.uint8) * 255) & caja
    # la pieza grande y oscura (el marco); se cierra a traves de ojos y cejas para no cortarla
    n, etiquetas, est, _ = cv2.connectedComponentsWithStats(cv2.dilate(oscuro, np.ones((5, 5), np.uint8)))
    grandes = [k for k in range(1, n) if est[k, cv2.CC_STAT_WIDTH] > 0.35 * ojos]
    marco = (np.isin(etiquetas, grandes).astype(np.uint8) * 255) & oscuro & ~protegido
    # vidrio: lo que encierran los aros
    cerrado = cv2.morphologyEx(np.isin(etiquetas, grandes).astype(np.uint8) * 255, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    vidrio = np.zeros((alto, ancho), np.uint8)
    cont, jer = cv2.findContours(cerrado, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if jer is not None:
        for c, h in zip(cont, jer[0]):
            if h[3] >= 0 and cv2.contourArea(c) > 0.03 * ojos * ojos:
                cv2.fillPoly(vidrio, [c], 255)
    vidrio = cv2.erode(vidrio, np.ones((5, 5), np.uint8))
    # brillos de colores en el vidrio (la piel nunca es verde ni azul)
    lab = cv2.cvtColor(foto, cv2.COLOR_BGR2LAB).astype(np.int16)
    brillo = (vidrio > 0) & (lab[:, :, 0] > 90) & ((lab[:, :, 1] < 124) | (lab[:, :, 2] < 122))
    marco |= brillo.astype(np.uint8) * 255
    marco = cv2.dilate(marco, np.ones((int(0.035 * ojos) | 1,) * 2, np.uint8))
    if con_vidrio:
        marco |= vidrio & ~protegido
    print("  lentes: marco %d px, vidrio %d px" % ((marco > 0).sum(), (vidrio > 0).sum()))
    if not con_vidrio:
        # el velo se saca antes de rellenar el marco, asi el relleno toma la piel ya corregida
        foto = quitar_velo(foto, lm, vidrio, cv2.dilate(vidrio, np.ones((int(0.08 * ojos) | 1,) * 2, np.uint8)))
    limpia = rellenar(foto, marco > 0)
    return limpia, marco, vidrio


def rellenar(img, hueco):
    """el hueco toma el promedio de lo bueno de alrededor, de cerca y, donde no alcanza, cada vez mas lejos"""
    bueno = (~hueco).astype(np.float32)
    capa = img.astype(np.float32)
    out = capa.copy()
    falta = hueco.copy()
    for sigma in (2, 4, 8, 16, 32, 64):
        num = cv2.GaussianBlur(capa * bueno[:, :, None], (0, 0), sigma)
        den = cv2.GaussianBlur(bueno, (0, 0), sigma)
        alcanza = falta & (den > 0.2)
        out[alcanza] = num[alcanza] / den[alcanza][:, None]
        falta &= ~alcanza
    # un poco de textura de piel encima del relleno liso
    borde = cv2.GaussianBlur(hueco.astype(np.float32), (0, 0), 1.5)[:, :, None]
    return np.clip(capa * (1 - borde) + out * borde, 0, 255).astype(np.uint8)


def quitar_velo(foto, lm, vidrio, zona):
    """el vidrio suma un reflejo (blanco, azul o del color de lo que tiene enfrente) que cambia despacio. Se
    estima ese color de fondo dentro del vidrio (promedio difuminado, sin ojos ni cejas) y el de la piel de
    afuera llevada hacia adentro; la diferencia se resta y quedan los detalles (ojo, pestanas)."""
    alto, ancho = foto.shape[:2]
    ojos = np.linalg.norm(lm[33] - lm[263])
    F = foto.astype(np.float32)
    protegido = np.zeros((alto, ancho), np.uint8)
    for idx in (OJO_DER, OJO_IZQ, CEJA_DER, CEJA_IZQ):
        cv2.fillPoly(protegido, [cv2.convexHull(lm[idx].astype(np.int32))], 255)
    protegido = cv2.dilate(protegido, np.ones((int(0.05 * ojos) | 1,) * 2, np.uint8)) > 0
    dentro = zona > 0
    sigma = 0.07 * ojos
    sel = (dentro & ~protegido).astype(np.float32)
    fondo = cv2.GaussianBlur(F * sel[:, :, None], (0, 0), sigma) / (cv2.GaussianBlur(sel, (0, 0), sigma)[:, :, None] + 1e-6)
    # la piel de afuera (sin el marco: es oscuro) hacia adentro
    oscuro = cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY) < 0.6 * np.median(cv2.cvtColor(foto, cv2.COLOR_BGR2GRAY)[~dentro & (cv2.dilate(zona, np.ones((41, 41), np.uint8)) > 0)])
    piel = rellenar(foto, dentro | protegido | cv2.dilate(oscuro.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0).astype(np.float32)
    piel = cv2.GaussianBlur(piel, (0, 0), sigma)
    f = cv2.GaussianBlur(zona, (0, 0), 0.03 * ojos).astype(np.float32)[:, :, None] / 255.0
    # el velo tambien baja el contraste: se compara el detalle fino de la piel adentro y afuera
    gris = F.mean(2)
    fino = np.abs(gris - cv2.GaussianBlur(gris, (0, 0), 3))
    afuera = ~dentro & ~protegido & (cv2.dilate(zona, np.ones((61, 61), np.uint8)) > 0) & ~oscuro
    g = float(np.clip(np.median(fino[afuera]) / (np.median(fino[dentro & ~protegido]) + 1e-6), 1.0, 1.8))
    print("  velo de los vidrios: color de fondo %s -> piel %s, contraste x%.2f" %
          (np.round(np.median(fondo[dentro], 0)), np.round(np.median(piel[dentro], 0)), g))
    limpio = piel + (F - fondo) * g
    return np.clip(F * (1 - f) + limpio * f, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- lentes en 3D

def lentes_3d(lm, vidrio, K, R, t, lm3d, cab, nube, orejas):
    """lentes 3D: el tamano de cada aro sale de la foto de frente (caja del vidrio mas el ancho del marco) y se
    lleva a 3D con los rayos de la camara; la parte de atras del marco queda 12 mm delante de los ojos (sin
    tocar cejas ni mejillas), con la inclinacion de unos lentes puestos. Las patillas van de la bisagra a
    encima de la oreja y bajan detras de ella, a 4 mm de la cabeza."""
    ANCHO, FONDO, SEPARA = 0.004, 0.004, 0.004
    ojos2 = np.linalg.norm(lm[33] - lm[263])
    xc = 0.5 * (lm3d["ojo derecho adentro"][0] + lm3d["ojo izquierdo adentro"][0])
    zc = np.mean([lm3d[k][2] for k in lm3d if k.startswith("ojo")])
    y_ojos = np.mean([lm3d[k][1] for k in lm3d if k.startswith("ojo")])
    C = -R.T @ t

    def plano(yb, x, z):
        return yb + (zc - z) * 0.14 + 0.09 * max(0.0, abs(x - xc) - 0.03)

    def llevar(uv, yb):
        d = R.T @ np.linalg.inv(K) @ np.array([uv[0], uv[1], 1.0])
        q = C + d * ((yb - C[1]) / d[1])
        for _ in range(6):
            q = C + d * ((plano(yb, q[0], q[2]) - C[1]) / d[1])
        return q

    def distancia(p):
        d = np.linalg.norm(nube - p, axis=1)
        k = int(d.argmin())
        return d[k], nube[k]

    # caja de cada vidrio en la foto, mas el ancho del marco
    cajas = {}
    n, etiquetas = cv2.connectedComponents((vidrio > 0).astype(np.uint8))
    for lado, ojo in (("derecho", OJO_DER), ("izquierdo", OJO_IZQ)):
        c2 = lm[ojo].mean(0).astype(int)
        k = etiquetas[c2[1], c2[0]]
        if k == 0:
            ys, xs = np.nonzero(etiquetas > 0)
            k = etiquetas[ys, xs][np.argmin(np.hypot(xs - c2[0], ys - c2[1]))]
        x, y, w, h = cv2.boundingRect((etiquetas == k).astype(np.uint8))
        prof = (R @ lm3d["ojo %s afuera" % lado] + t)[2]
        m = ANCHO * K[0, 0] / prof
        cajas[lado] = (x - m, y - m, x + w + m, y + h + m)
    # esquinas: derecho = arriba afuera, arriba adentro, abajo adentro, abajo afuera (afuera es -x en el
    # derecho); izquierdo = arriba adentro, arriba afuera, abajo afuera, abajo adentro
    def esquinas(yb):
        x0, y0, x1, y1 = cajas["derecho"]
        der = [llevar(p, yb) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        x0, y0, x1, y1 = cajas["izquierdo"]
        izq = [llevar(p, yb) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        return der, izq
    yb = y_ojos - 0.012 - FONDO
    # la parte de atras del marco no toca la cara (sin contar el costado de la nariz)
    for _ in range(3):
        der, izq = esquinas(yb)
        peor = 0.0
        for pts in (der, izq):
            for i in range(4):
                for s in np.linspace(0, 1, 8, endpoint=False):
                    q = pts[i] * (1 - s) + pts[(i + 1) % 4] * s
                    if abs(q[0] - xc) < 0.018:
                        continue
                    cerca = (np.abs(nube[:, 0] - q[0]) < 0.003) & (np.abs(nube[:, 2] - q[2]) < 0.003)
                    if cerca.any():
                        peor = max(peor, (q[1] + FONDO) - (nube[cerca, 1].min() - 0.002))
        if peor <= 0:
            break
        yb -= peor
    der, izq = esquinas(yb)
    print("  lentes: aros de %.0f x %.0f mm, atras del marco %.0f mm delante de los ojos" %
          (1000 * np.linalg.norm(der[0] - der[1]), 1000 * np.linalg.norm(der[1] - der[2]), 1000 * (y_ojos - yb - FONDO)))
    # patillas
    patillas = []
    for sx, arriba, oreja in ((-1, der[0], orejas[0]), (1, izq[1], orejas[1])):
        h = arriba + (0, FONDO, -0.004)
        o = np.array(oreja) + (0, 0, 0.004)
        camino = [h + (o - h) * s for s in np.linspace(0, 1, 12)]
        camino += [o + np.array((-sx * 0.004, 0.022, -0.022)) * s for s in np.linspace(0.2, 1, 5)]
        for i in range(1, len(camino)):
            p = camino[i]
            for _ in range(8):
                d, q = distancia(p)
                if d >= SEPARA:
                    break
                p = p + (p - q) / (d + 1e-9) * (SEPARA - d + 0.0005)
            camino[i] = p
        # suavizado del camino (sin mover las puntas)
        c = np.array(camino)
        for _ in range(3):
            c[1:-1] = 0.25 * c[:-2] + 0.5 * c[1:-1] + 0.25 * c[2:]
        patillas.append(c.tolist())
    return {"ancho": ANCHO, "fondo": FONDO, "color": [0.03, 0.03, 0.035],
            "derecho": [p.tolist() for p in der], "izquierdo": [p.tolist() for p in izq], "patillas": patillas}


# ---------------------------------------------------------------- principal

def main():
    os.makedirs(SALIDA, exist_ok=True)
    datos = json.load(open(os.path.join("referencias", "cara_%s.json" % NOMBRE), encoding="utf-8"))
    z = np.load(os.path.join(AVATAR, NOMBRE + "_cabeza.npz"))
    cab = {k: z[k] for k in z.files}
    tex_escaneo = cv2.imread(os.path.join(AVATAR, NOMBRE + "_cara_escaneo.jpg"))
    tex_cuerpo = cv2.imread(os.path.join(AVATAR, NOMBRE + "_textura.jpg"))
    usa_lentes = datos.get("usa_lentes", True)

    # 2. puntos 3D: render de frente con profundidad y MediaPipe sobre el render
    img, (Kr, Rr, tr), tri, bar = render_frente(cab, [tex_escaneo, tex_cuerpo])
    lm_r = detectar(img)
    if lm_r is None:
        print("MediaPipe no encontro la cara en el render: marcar a mano")
        lm_r = marcar_a_mano(img, "render de " + NOMBRE)
    lm3d = {n: a_3d(cab, tri, bar, lm_r[i]) for n, i in PUNTOS.items()}
    v = img.copy()
    for i in PUNTOS.values():
        cv2.circle(v, tuple(lm_r[i].astype(int)), 4, (0, 0, 255), -1)
    cv2.imwrite(os.path.join(SALIDA, "puntos_render.jpg"), v)

    # 4. texeles de la cara: triangulos de la cara en el espacio UV, posicion y normal por baricentricas
    th, tw = tex_escaneo.shape[:2]
    caras = np.nonzero(cab["de_cara"])[0]
    t_uv, b_uv, _ = rasterizar_uv(cab, caras, tw, th)
    hay = t_uv >= 0
    filas, cols = np.nonzero(hay)
    T = cab["tris"][t_uv[hay]]
    B = b_uv[hay]
    P = (cab["V"][T] * B[:, :, None]).sum(1)
    Nn = (cab["N"][T] * B[:, :, None]).sum(1)
    Nn /= np.linalg.norm(Nn, axis=1, keepdims=True) + 1e-12
    print("%d texeles de la cara" % len(P))
    escaneo = tex_escaneo[filas, cols].astype(np.float64)

    colores, pesos, tapas = [], [], []
    geo_lentes = None
    # 1 y 3. puntos de cada foto y su camara
    fotos, camaras = [], []
    nombres = [n for n in PUNTOS if lm3d[n] is not None]
    p3 = np.array([lm3d[n] for n in nombres])
    for f in datos["fotos"]:
        foto = cv2.imread(f["archivo"])
        if f.get("espejo"):
            foto = foto[:, ::-1].copy()
        nom = os.path.basename(f["archivo"])
        lm = detectar(foto)
        if lm is None:
            print(nom + ": MediaPipe no encontro la cara: marcar a mano")
            lm = marcar_a_mano(foto, nom)
        fotos.append((foto, lm, nom))
        camaras.append(camara(p3, lm[[PUNTOS[n] for n in nombres]], foto.shape[1], foto.shape[0]))
    informar(fotos, camaras, nombres)
    if len(fotos) > 1 and max(c[3].mean() for c in camaras) > 8:
        print("refinando la focal con todas las fotos juntas (son del mismo celular):")
        camaras = focal_comun(fotos, camaras, p3, nombres)
        informar(fotos, camaras, nombres)

    for i, ((foto, lm, nom), (K, R, t, err)) in enumerate(zip(fotos, camaras)):
        alto, ancho = foto.shape[:2]
        if err.mean() > 8:
            print("%s: no se usa (los puntos no calzan con la malla)" % nom)
            continue
        p2 = lm[[PUNTOS[n] for n in nombres]]
        # para revisar: en rojo lo que encontro MediaPipe, en verde los puntos 3D vistos con la camara calculada
        v = foto.copy()
        pr, _ = a_camara(K, R, t, p3)
        for a, b in zip(p2, pr):
            cv2.circle(v, tuple(a.astype(int)), 5, (0, 0, 255), -1)
            cv2.circle(v, tuple(b.astype(int)), 5, (0, 255, 0), 2)
        cv2.imwrite(os.path.join(SALIDA, "puntos_foto_%d.jpg" % i), v)
        # 4. lentes fuera
        marco = np.zeros((alto, ancho), np.uint8)
        if usa_lentes:
            foto, marco, vidrio = quitar_lentes(foto, lm, con_vidrio=i > 0)
            if i == 0:
                geo_lentes = lentes_3d(lm, vidrio, K, R, t, lm3d, cab, P[::5], orejas(datos, cab))
        # recorte de la cabeza, en su resolucion original, para revisar
        x0, y0, w, h = cv2.boundingRect(lm[OVALO].astype(np.int32))
        m = int(0.35 * w)
        cv2.imwrite(os.path.join(SALIDA, "foto_%d_sin_lentes.jpg" % i),
                    foto[max(0, y0 - m):y0 + h + m, max(0, x0 - m):x0 + w + m])
        # 4. proyeccion con prueba de profundidad
        p2c, zc = a_camara(K, R, t, cab["V"])
        _, _, zbuf = rasterizar(p2c, cab["tris"], ancho, alto, zc)
        uv, prof = a_camara(K, R, t, P)
        x = np.clip(uv[:, 0], 0, ancho - 2)
        y = np.clip(uv[:, 1], 0, alto - 2)
        xi, yi = np.round(x).astype(int), np.round(y).astype(int)
        dentro = (uv[:, 0] >= 0) & (uv[:, 0] < ancho - 1) & (uv[:, 1] >= 0) & (uv[:, 1] < alto - 1)
        visible = dentro & (prof <= zbuf[yi, xi] + 0.003)
        color = muestrear(foto, x, y).astype(np.float64)
        # 5. peso: cuanto mira el texel a la camara, por la mascara del ovalo de la cara
        centro = -R.T @ t
        vista = centro - P
        vista /= np.linalg.norm(vista, axis=1, keepdims=True)
        nv = np.maximum(0.0, (Nn * vista).sum(1))
        ovalo = cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[OVALO].astype(np.int32)], 1)
        en_ovalo = ovalo[yi, xi] * visible
        mascara = np.zeros((th, tw), np.float32)
        mascara[filas, cols] = en_ovalo
        # borde difuminado (~20 texeles); se promedia solo dentro de las islas UV para no oscurecer las costuras
        isla = hay.astype(np.float32)
        mascara = (cv2.GaussianBlur(mascara, (0, 0), 7) / (cv2.GaussianBlur(isla, (0, 0), 7) + 1e-6))[filas, cols]
        mascara = suave(0.15, 0.85, mascara)
        sin_marco = 1.0 - cv2.GaussianBlur(marco, (0, 0), 3).astype(np.float64)[yi, xi] / 255.0 if i > 0 else 1.0
        peso = nv ** 2 * mascara * visible * sin_marco
        # cuanto tapa la foto al escaneo: la mascara entera, salvo donde la foto ve la piel muy de canto
        # (n.v solo reparte entre fotos; si no, el escaneo con sus lentes pintados se trasluce)
        tapa = mascara * visible * sin_marco * suave(0.1, 0.4, nv)
        # 6. color de la foto llevado al de la piel del escaneo. En el escaneo las mejillas salieron quemadas
        # (mas claras que el cuello y las orejas), asi que se mide en la franja donde la foto se junta con el
        # escaneo: ahi es donde se notaria el corte. Solo cuenta la piel (no pelo ni cejas).
        ycc = cv2.cvtColor(np.clip(escaneo, 0, 255).astype(np.uint8)[None], cv2.COLOR_BGR2YCrCb)[0]
        piel = (ycc[:, 1] > 133) & (ycc[:, 1] < 180) & (ycc[:, 2] > 77) & (ycc[:, 2] < 135) & (ycc[:, 0] > 60)
        sel = (mascara > 0.05) & (mascara < 0.6) & visible & (nv > 0.3) & piel
        color = igualar_lab(color, escaneo, sel)
        print("  ve %d texeles con peso > 0.5; color medido en %d texeles del borde" % ((peso > 0.5).sum(), sel.sum()))
        colores.append(color)
        pesos.append(peso)
        tapas.append(tapa)

    W = np.array(pesos)
    suma = W.sum(0)
    mezcla = (np.array(colores) * W[:, :, None]).sum(0) / np.maximum(suma, 1e-9)[:, None]
    alfa = np.array(tapas).max(0)[:, None]
    nuevo = escaneo * (1 - alfa) + mezcla * alfa

    tex = tex_escaneo.copy()
    tex[filas, cols] = np.clip(nuevo, 0, 255).astype(np.uint8)
    tex = margen(tex, hay)
    cv2.imwrite(os.path.join(SALIDA, NOMBRE + "_cara.jpg"), tex, [cv2.IMWRITE_JPEG_QUALITY, 93])
    # para revisar: render de frente con la textura nueva y con el peso de las fotos (blanco = foto)
    mapa = np.zeros_like(tex)
    mapa[filas, cols] = np.clip(255 * alfa, 0, 255).astype(np.uint8)
    vistas = [render_frente(cab, [tex_escaneo, tex_cuerpo])[0], render_frente(cab, [tex, tex_cuerpo])[0],
              render_frente(cab, [mapa, np.zeros_like(tex_cuerpo)])[0]]
    cv2.imwrite(os.path.join(SALIDA, "frente_antes_despues_peso.jpg"), np.hstack(vistas)[150:900])
    if geo_lentes is not None:
        json.dump(geo_lentes, open(os.path.join(SALIDA, NOMBRE + "_lentes.json"), "w"), indent=1)
    print("textura nueva en", SALIDA)


def orejas(datos, cab):
    """parte de arriba de cada oreja: (y, z) marcados en el render de costado; la x es la del borde de la malla
    de ese lado"""
    V = cab["V"]
    out = []
    for nom in ("oreja derecha arriba", "oreja izquierda arriba"):
        o = datos["modelo"][nom]
        y, z = o["yz"]
        cerca = (np.abs(V[:, 1] - y) < 0.006) & (np.abs(V[:, 2] - z) < 0.006)
        x = V[cerca, 0].max() if o["lado"] > 0 else V[cerca, 0].min()
        out.append([float(x), y, z])
    return out


def rasterizar_uv(cab, caras, tw, th):
    """triangulos de la cara en la textura: pixel (fila 0 arriba) y baricentricas"""
    uv = cab["uv"][caras]
    p2 = np.stack([uv[:, :, 0] * tw - 0.5, (1 - uv[:, :, 1]) * th - 0.5], -1).reshape(-1, 2)
    tris_locales = np.arange(len(caras) * 3).reshape(-1, 3)
    tri, bar, _ = rasterizar(p2, tris_locales, tw, th)
    hay = tri >= 0
    tri[hay] = caras[tri[hay]]
    return tri, bar, None


def igualar_lab(color, ref, sel):
    """lleva el color a la media y desviacion de ref en LAB, medidas en los texeles sel (mejillas)"""
    if sel.sum() < 100:
        return color
    a = cv2.cvtColor(np.clip(color, 0, 255).astype(np.uint8)[None], cv2.COLOR_BGR2LAB)[0].astype(np.float64)
    b = cv2.cvtColor(np.clip(ref, 0, 255).astype(np.uint8)[None], cv2.COLOR_BGR2LAB)[0].astype(np.float64)
    ma, sa = a[sel].mean(0), a[sel].std(0) + 1e-6
    mb, sb = b[sel].mean(0), b[sel].std(0) + 1e-6
    k = np.clip(sb / sa, 0.75, 1.33)
    print("  color: media LAB %s -> %s, escala %s" % (np.round(ma), np.round(mb), np.round(k, 2)))
    a = (a - ma) * k + mb
    return cv2.cvtColor(np.clip(a, 0, 255).astype(np.uint8)[None], cv2.COLOR_LAB2BGR)[0].astype(np.float64)


def margen(tex, hay, pasos=6):
    """los texeles junto al borde de las islas UV copian a su vecino de la isla (si no, al filtrar la textura
    se ve una linea con el color viejo)"""
    lleno = hay.astype(np.uint8)
    out = tex.astype(np.float32)
    for _ in range(pasos):
        suma = cv2.blur(out * lleno[:, :, None], (3, 3))
        cuenta = cv2.blur(lleno.astype(np.float32), (3, 3))
        nuevo = (cuenta > 0) & (lleno == 0)
        out[nuevo] = suma[nuevo] / cuenta[nuevo][:, None]
        lleno[nuevo] = 1
    return np.clip(out, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    preparar(sys.argv[1], sys.argv[2])
    main()
