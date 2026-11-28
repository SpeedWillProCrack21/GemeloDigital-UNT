# Estilo retro, parte 2 (Python + OpenCV + MediaPipe): de la textura horneada a colores planos y una cara
# dibujada. Pasos:
# 1. filtro bilateral (quita el ruido y respeta los bordes de la ropa);
# 2. k-means en LAB: cada texel toma el color de uno de K grupos; despues se borran las manchas chicas;
# 3. en la cabeza solo quedan dos grupos: pelo y piel (asi desaparecen los restos de los lentes pintados);
# 4. la cara: la foto de frente da la camara (MediaPipe + solvePnP), el color de la piel, de los ojos y de los
#    labios, y donde va cada rasgo. Los rasgos se dibujan sobre el plano de la foto (ojos grandes, cejas,
#    nariz con sombra, boca) y se llevan a la textura proyectando cada texel con esa camara;
# 5. si usa lentes, se borran de la foto; con --lentes, ademas su forma para modelarlos aparte.
# py herramientas/retro_textura.py Alonso retro_v1
# Entrada: <N>_horneado.png y <N>_malla.npz (estilo_retro.py), referencias/cara_<N>.json (fotos)
# Salida:  <N>_retro.png y <N>_lentes.json en la misma carpeta

import json
import os
import sys
import cv2
import numpy as np

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import proyectar_cara as pc
import forma_cara

GRUPOS = 8
SATURACION = 1.25
LABIOS = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]
LINEA_BOCA = [61, 78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 291]
CEJA_DER = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
CEJA_IZQ = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]


def lab(c):
    return cv2.cvtColor(np.clip(c, 0, 255).astype(np.uint8).reshape(-1, 1, 3), cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)


def bgr(c):
    return cv2.cvtColor(np.clip(c, 0, 255).astype(np.uint8).reshape(-1, 1, 3), cv2.COLOR_LAB2BGR).reshape(-1, 3).astype(np.float32)


def colores_planos(tex, hay):
    """bilateral, k-means en LAB y limpieza de manchas; devuelve la etiqueta de cada texel, los centros (BGR)
    y la textura filtrada"""
    f = cv2.bilateralFilter(tex, 9, 40, 7)
    f = cv2.bilateralFilter(f, 9, 40, 7)
    filas, cols = np.nonzero(hay)
    L = lab(f[filas, cols])
    # la luminosidad pesa la mitad: asi las sombras del escaneo sobre la ropa no forman grupos aparte, pero
    # los colores distintos (estampados, piel, pelo) si
    Lp = L * np.array([0.5, 1.0, 1.0], np.float32)
    muestra = Lp[np.random.default_rng(0).choice(len(Lp), min(len(Lp), 150000), replace=False)]
    _, _, centros = cv2.kmeans(muestra, GRUPOS, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.5),
                               4, cv2.KMEANS_PP_CENTERS)
    # grupos casi iguales se juntan (diferencia menor a 12): menos manchas en la ropa oscura
    for _ in range(GRUPOS):
        d = np.sqrt(((centros[:, None] - centros[None]) ** 2).sum(2)) + np.eye(len(centros)) * 1e9
        i, j = np.unravel_index(d.argmin(), d.shape)
        if d[i, j] > 12:
            break
        centros[i] = 0.5 * (centros[i] + centros[j])
        centros = np.delete(centros, j, 0)
    etiqueta = np.argmin(((Lp[:, None, :] - centros[None]) ** 2).sum(2), 1)
    # manchas chicas: cada texel toma el grupo que mas aparece a su alrededor (dos pasadas)
    mapa = np.full(hay.shape, -1, np.int32)
    mapa[filas, cols] = etiqueta
    for _ in range(3):
        votos = np.stack([cv2.blur((mapa == k).astype(np.float32), (15, 15)) for k in range(len(centros))], -1)
        mapa[filas, cols] = votos[filas, cols].argmax(1)
    print("k-means: %d grupos, quedan %d" % (GRUPOS, len(centros)))
    # el color de cada grupo: el promedio real (con su luminosidad) de sus texeles
    etiqueta = mapa[filas, cols]
    reales = np.array([L[etiqueta == k].mean(0) if (etiqueta == k).any() else centros[k] for k in range(len(centros))])
    return mapa, bgr(reales), f


def saturar(c, k):
    hsv = cv2.cvtColor(np.clip(c, 0, 255).astype(np.uint8)[None], cv2.COLOR_BGR2HSV)[0].astype(np.float32)
    hsv[:, 1] = np.clip(hsv[:, 1] * k, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8)[None], cv2.COLOR_HSV2BGR)[0].astype(np.float32)


def foto_de_juego(foto, lm):
    """la foto como textura de juego de esa epoca: piel lisa (filtro que conserva los bordes), los rasgos un
    poco mas marcados, mas color, y los ojos con mas contraste (detras del vidrio se ven lavados)"""
    f = cv2.edgePreservingFilter(foto, flags=1, sigma_s=30, sigma_r=0.22)
    borroso = cv2.GaussianBlur(f, (0, 0), 3)
    f = cv2.addWeighted(f, 1.35, borroso, -0.35, 0)
    f = saturar(f.reshape(-1, 3), 1.12).reshape(f.shape).astype(np.uint8)
    ojos = np.linalg.norm(lm[33] - lm[263])
    zona = np.zeros(foto.shape[:2], np.uint8)
    for idx in (pc.OJO_DER, pc.OJO_IZQ):
        cv2.fillPoly(zona, [cv2.convexHull(lm[idx].astype(np.int32))], 255)
    zona = cv2.GaussianBlur(cv2.dilate(zona, np.ones((int(0.08 * ojos) | 1,) * 2, np.uint8)), (0, 0), 4)
    lab_f = cv2.cvtColor(f, cv2.COLOR_BGR2LAB)
    L = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(lab_f[:, :, 0])
    m = zona.astype(np.float32) / 255.0
    lab_f[:, :, 0] = (lab_f[:, :, 0] * (1 - m) + (L * 0.85) * m).astype(np.uint8)
    f = cv2.cvtColor(lab_f, cv2.COLOR_LAB2BGR).astype(np.float32)
    # ojos con proporciones reales: el blanco un poco mas claro, iris cafe, pupila, un brillo y la linea del
    # parpado de arriba (detras del vidrio la foto los deja lavados)
    def capa_de(dibujo):
        m = np.zeros(foto.shape[:2], np.uint8)
        dibujo(m)
        return cv2.GaussianBlur(m, (0, 0), 1.0).astype(np.float32)[:, :, None] / 255.0

    def mezclar(m, color, a):
        return f * (1 - a * m) + np.array(color, np.float32) * a * m
    for idx, c_iris in ((pc.OJO_DER, 468), (pc.OJO_IZQ, 473)):
        hull = cv2.convexHull(lm[idx].astype(np.int32))
        ojo = capa_de(lambda m: cv2.fillPoly(m, [hull], 255, cv2.LINE_AA))
        f = mezclar(ojo, (225, 228, 232), 0.45)
        r = 0.055 * ojos
        ci = tuple(lm[c_iris].astype(int))
        f = mezclar(capa_de(lambda m: cv2.circle(m, ci, int(r), 255, -1, cv2.LINE_AA)) * ojo, (40, 60, 85), 0.85)
        f = mezclar(capa_de(lambda m: cv2.circle(m, ci, max(1, int(0.45 * r)), 255, -1, cv2.LINE_AA)) * ojo, (15, 12, 12), 0.9)
        br = (int(ci[0] - 0.35 * r), int(ci[1] - 0.35 * r))
        f = mezclar(capa_de(lambda m: cv2.circle(m, br, max(1, int(0.22 * r)), 255, -1, cv2.LINE_AA)) * ojo, (250, 250, 250), 0.9)
        linea = lm[[idx[8]] + idx[9:] + [idx[0]]].astype(np.int32)
        f = mezclar(capa_de(lambda m: cv2.polylines(m, [linea], False, 255, max(2, int(0.018 * ojos)), cv2.LINE_AA)),
                    (25, 20, 20), 0.75)
    return np.clip(f, 0, 255).astype(np.uint8)


def pintar_cara(foto, lm, piel, pelo, escala=2):
    """rasgos pintados con bordes suaves, en su lugar y tamano real: cuencas un poco oscuras, ojos (blanco
    apagado, iris oscuro grande, pupila y brillo, linea del parpado), cejas, fosas nasales, labios y la linea
    de la boca. Devuelve color y opacidad sobre el plano de la foto (a doble resolucion)."""
    alto, ancho = foto.shape[:2]
    H, W = alto * escala, ancho * escala
    capa = np.zeros((H, W, 3), np.float32)
    opaco = np.zeros((H, W), np.float32)
    P = lm * escala
    ojos = np.linalg.norm(P[33] - P[263])
    piel = np.array(piel, np.float32)

    def poner(dibujo, color, fuerza=1.0, blur=1.5):
        m = np.zeros((H, W), np.uint8)
        dibujo(m)
        m = cv2.GaussianBlur(m, (0, 0), blur).astype(np.float32) / 255.0 * fuerza
        capa[:] = capa * (1 - m[:, :, None]) + np.array(color, np.float32) * m[:, :, None]
        opaco[:] = np.maximum(opaco, m)

    def poli(idx, k=1.0, k_alto=None):
        """el contorno agrandado k veces (y k_alto veces en lo alto, perpendicular a la linea de las esquinas)"""
        q = P[idx]
        c = q.mean(0)
        d = q - c
        if k_alto is not None:
            e = P[idx[8]] - P[idx[0]]
            e /= np.linalg.norm(e)
            n = np.array([-e[1], e[0]])
            d = np.outer(d @ e, e) * k + np.outer(d @ n, n) * k_alto
            return (c + d).astype(np.int32)
        return (c + d * k).astype(np.int32)
    # cuencas de los ojos: una sombra muy suave
    for idx in (pc.OJO_DER, pc.OJO_IZQ):
        poner(lambda m, i=idx: cv2.fillPoly(m, [poli(i, 1.6, 2.6)], 255), piel * 0.8, 0.6, 0.06 * ojos)
    # cejas
    for ceja in (CEJA_DER, CEJA_IZQ):
        poner(lambda m, c=ceja: cv2.fillPoly(m, [poli(c, 1.05)], 255, cv2.LINE_AA), np.array(pelo) * 1.1 + 8, 0.95, 2.0)
    # ojos
    for idx, c_iris in ((pc.OJO_DER, 468), (pc.OJO_IZQ, 473)):
        forma_ojo = poli(idx, 1.3, 2.1)
        blanco = np.zeros((H, W), np.uint8)
        cv2.fillPoly(blanco, [forma_ojo], 255, cv2.LINE_AA)
        poner(lambda m: cv2.fillPoly(m, [forma_ojo], 255, cv2.LINE_AA), (200, 205, 210), 1.0, 1.2)
        largo = np.linalg.norm(P[idx[0]] - P[idx[8]])
        r = 0.28 * largo
        ci = tuple(P[c_iris].astype(int))

        def recortado(dib):
            def f(m):
                dib(m)
                m[:] = np.minimum(m, blanco)
            return f
        poner(recortado(lambda m: cv2.circle(m, ci, int(r), 255, -1, cv2.LINE_AA)), (35, 45, 60), 1.0, 1.0)
        poner(recortado(lambda m: cv2.circle(m, ci, int(0.45 * r), 255, -1, cv2.LINE_AA)), (12, 10, 10), 1.0, 0.8)
        br = (int(ci[0] - 0.3 * r), int(ci[1] - 0.3 * r))
        poner(recortado(lambda m: cv2.circle(m, br, max(2, int(0.2 * r)), 255, -1, cv2.LINE_AA)), (235, 235, 235), 0.9, 0.6)
        linea = P[[idx[8]] + idx[9:] + [idx[0]]].astype(np.int32)
        poner(lambda m: cv2.polylines(m, [linea], False, 255, max(2, int(0.022 * ojos)), cv2.LINE_AA), (30, 25, 25), 0.9, 1.2)
    # nariz: las fosas y una sombra debajo
    for a in (98, 327):
        c = (0.55 * P[a] + 0.45 * P[2]).astype(int)
        poner(lambda m, c=c: cv2.ellipse(m, tuple(c), (int(0.045 * ojos), int(0.022 * ojos)), 0, 0, 360, 255, -1),
              piel * 0.55, 0.8, 0.015 * ojos)
    poner(lambda m: cv2.ellipse(m, tuple((P[2] + (0, 0.03 * ojos)).astype(int)), (int(0.12 * ojos), int(0.03 * ojos)),
                                0, 0, 360, 255, -1), piel * 0.8, 0.5, 0.03 * ojos)
    # boca: labios algo mas rojos y oscuros que la piel, y la linea entre ellos
    labio = piel * np.array([0.78, 0.72, 0.9], np.float32)
    poner(lambda m: cv2.fillPoly(m, [P[LABIOS].astype(np.int32)], 255, cv2.LINE_AA), labio, 0.9, 2.0)
    poner(lambda m: cv2.polylines(m, [P[LINEA_BOCA].astype(np.int32)], False, 255, max(2, int(0.02 * ojos)), cv2.LINE_AA),
          labio * 0.55, 0.9, 1.2)
    return capa, opaco


def dibujar_cara(foto, lm, piel, pelo, escala=2, sobre_foto=False):
    """los rasgos estilizados sobre el plano de la foto (a doble resolucion): color y opacidad"""
    alto, ancho = foto.shape[:2]
    W, H = ancho * escala, alto * escala
    capa = np.zeros((H, W, 3), np.float32)
    opaco = np.zeros((H, W), np.float32)
    P = lm * escala

    def poner(mascara, color):
        m = mascara.astype(np.float32) / 255.0
        capa[:] = capa * (1 - m[:, :, None]) + np.array(color, np.float32) * m[:, :, None]
        opaco[:] = np.maximum(opaco, m)

    def nueva():
        return np.zeros((H, W), np.uint8)

    ojos = np.linalg.norm(P[33] - P[263])
    # color de los ojos y de los labios en la foto
    iris_px = []
    for c in (468, 473):
        r = max(2, int(0.02 * ojos / escala))
        x, y = lm[c].astype(int)
        iris_px.append(foto[y - r:y + r + 1, x - r:x + r + 1].reshape(-1, 3))
    # a traves de los lentes el ojo se ve mas claro: se oscurece y se acerca a un cafe oscuro
    iris = 0.5 * np.median(np.vstack(iris_px), 0) * 0.6 + 0.5 * np.array([30, 45, 70])
    labios = cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[LABIOS].astype(np.int32)], 255)
    labios &= ~cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[LINEA_BOCA].astype(np.int32)], 255)
    labio = np.median(foto[labios > 0], 0)
    # los labios: entre la piel y el color de la foto, algo mas rojos
    labio = 0.5 * piel + 0.5 * labio * np.array([0.9, 0.85, 1.1])
    contorno = np.array(pelo) * 0.6

    # boca: labios y la linea entre ellos (sobre la foto, los labios ya estan)
    m = nueva()
    cv2.fillPoly(m, [P[LABIOS].astype(np.int32)], 255, cv2.LINE_AA)
    if not sobre_foto:
        poner(cv2.GaussianBlur(m, (0, 0), 1.5), labio)
    m = nueva()
    cv2.polylines(m, [P[LINEA_BOCA].astype(np.int32)], False, 255, max(2, int(0.035 * ojos)), cv2.LINE_AA)
    poner(m, np.array(labio) * 0.45)
    # nariz: sombra debajo de la punta y a los costados de las fosas
    m = nueva()
    if sobre_foto:
        m[:] = 0
    # un arco corto debajo de la punta de la nariz
    c = P[2] - (0, 0.03 * ojos)
    cv2.ellipse(m, tuple(c.astype(int)), (int(0.13 * ojos), int(0.05 * ojos)), 0, 15, 165, 255,
                max(2, int(0.028 * ojos)), cv2.LINE_AA)
    if not sobre_foto:
        poner(cv2.GaussianBlur(m, (0, 0), 0.015 * ojos), np.array(piel) * 0.75)
    # cejas: el contorno de cada ceja, un poco engrosado
    for ceja in (CEJA_DER, CEJA_IZQ):
        m = nueva()
        cv2.fillPoly(m, [P[ceja].astype(np.int32)], 255, cv2.LINE_AA)
        m = cv2.dilate(m, np.ones((int(0.025 * ojos) | 1,) * 2, np.uint8))
        poner(cv2.GaussianBlur(m, (0, 0), 1.0) // (2 if sobre_foto else 1), pelo)
    # ojos grandes: blanco, iris del color de la foto, pupila negra y un brillo
    for ojo, c_iris in ((pc.OJO_DER, 468), (pc.OJO_IZQ, 473)):
        a, b = P[ojo[0]], P[ojo[8]]                       # esquinas
        centro = P[ojo].mean(0)
        largo = np.linalg.norm(a - b) * (1.12 if sobre_foto else 1.25)
        alto_ojo = largo * 0.52
        ang = np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0]))
        eje = (int(largo / 2), int(alto_ojo / 2))
        cen = tuple(centro.astype(int))
        blanco = nueva()
        cv2.ellipse(blanco, cen, eje, ang, 0, 360, 255, -1, cv2.LINE_AA)
        poner(blanco, (235, 238, 240))
        ci = P[c_iris]
        r = alto_ojo * 0.42
        for radio, color in ((r, iris), (r * 0.5, (15, 12, 12))):
            m = nueva()
            cv2.circle(m, tuple(ci.astype(int)), int(radio), 255, -1, cv2.LINE_AA)
            poner(np.minimum(m, blanco), color)
        m = nueva()
        cv2.circle(m, tuple((ci + (-0.35 * r, -0.35 * r)).astype(int)), max(2, int(0.22 * r)), 255, -1, cv2.LINE_AA)
        poner(np.minimum(m, blanco), (250, 250, 250))
        # contorno: fino abajo, grueso arriba (el parpado)
        m = nueva()
        k = 0.6 if sobre_foto else 1.0
        cv2.ellipse(m, cen, eje, ang, 0, 360, 255, max(2, int(0.03 * k * ojos)), cv2.LINE_AA)
        cv2.ellipse(m, cen, eje, ang, 180, 360, 255, max(3, int(0.06 * k * ojos)), cv2.LINE_AA)
        poner(m, contorno)
    return capa, opaco


def main():
    nombre, version = sys.argv[1], sys.argv[2]
    pc.preparar(nombre, version)
    carpeta = pc.SALIDA
    z = np.load(os.path.join(carpeta, nombre + "_malla.npz"))
    cab = {k: z[k] for k in z.files}
    tex = cv2.imread(os.path.join(carpeta, nombre + "_horneado.png"))
    th, tw = tex.shape[:2]
    medidas = json.load(open(os.path.join(pc.AVATAR, nombre + "_medidas.json")))["cara"]

    # texeles: posicion y normal por baricentricas
    t_uv, b_uv, _ = pc.rasterizar_uv(cab, np.nonzero(cab["de_cara"])[0], tw, th)
    hay = t_uv >= 0
    filas, cols = np.nonzero(hay)
    T = cab["tris"][t_uv[hay]]
    B = b_uv[hay]
    P = (cab["V"][T] * B[:, :, None]).sum(1)
    Nn = (cab["N"][T] * B[:, :, None]).sum(1)
    Nn /= np.linalg.norm(Nn, axis=1, keepdims=True) + 1e-12

    # 0. forma de la cara desde la foto (los vertices de la cara se corrigen en profundidad)
    ruta_datos = os.path.join("referencias", "cara_%s.json" % nombre)
    datos = json.load(open(ruta_datos, encoding="utf-8")) if os.path.exists(ruta_datos) else None
    if datos:
        f = datos["fotos"][0]
        foto0 = cv2.imread(f["archivo"])
        if f.get("espejo"):
            foto0 = foto0[:, ::-1].copy()
        q3 = pc.detectar(foto0, con_z=True)
        img0, _, tri0, bar0 = pc.render_frente(cab, [tex, tex])
        lm0 = pc.detectar(img0)
        if q3 is not None and lm0 is not None:
            S = [pc.a_3d(cab, tri0, bar0, lm0[i]) for i in range(len(lm0))]
            V_nuevo, movidos = forma_cara.rehacer(cab, S, q3[:len(lm0)], medidas)
            cab["V"] = V_nuevo
            cab["N"] = forma_cara.normales(V_nuevo, cab["tris"])
            np.savez_compressed(os.path.join(carpeta, nombre + "_forma.npz"), indices=movidos, posiciones=V_nuevo[movidos])
            P = (cab["V"][T] * B[:, :, None]).sum(1)
            Nn = (cab["N"][T] * B[:, :, None]).sum(1)
            Nn /= np.linalg.norm(Nn, axis=1, keepdims=True) + 1e-12

    # 1 y 2. colores planos
    mapa, centros, filtrada = colores_planos(tex, hay)
    etiqueta = mapa[filas, cols]

    # 4. camara de la foto de frente (si no hay foto, la del render)
    img, cam_r, tri, bar = pc.render_frente(cab, [tex, tex])
    lm_r = pc.detectar(img)
    if lm_r is None:
        print("MediaPipe no encontro la cara en el render: marcar a mano")
        lm_r = pc.marcar_a_mano(img, "render de " + nombre)
    lm3d = {n: pc.a_3d(cab, tri, bar, lm_r[i]) for n, i in pc.PUNTOS.items()}
    nombres = [n for n in pc.PUNTOS if lm3d[n] is not None]
    p3 = np.array([lm3d[n] for n in nombres])
    if datos:
        f = datos["fotos"][0]
        foto = cv2.imread(f["archivo"])
        if f.get("espejo"):
            foto = foto[:, ::-1].copy()
        lm = pc.detectar(foto)
        if lm is None:
            lm = pc.marcar_a_mano(foto, os.path.basename(f["archivo"]))
        K, R, t, err = pc.camara(p3, lm[[pc.PUNTOS[n] for n in nombres]], foto.shape[1], foto.shape[0])
        print("%s: error de reproyeccion medio %.1f px" % (os.path.basename(f["archivo"]), err.mean()))
    else:
        print("sin foto de la cara: se usa el render como guia")
        foto, lm = img, lm_r
        K, R, t = cam_r
    alto, ancho = foto.shape[:2]
    juego = None
    if datos:
        if datos.get("usa_lentes", "lentes" in datos):
            foto_limpia, marco, vidrio = pc.quitar_lentes(foto, lm, False)
        else:
            foto_limpia = foto
        juego = foto_de_juego(foto_limpia, lm)
        if datos.get("usa_lentes", "lentes" in datos):
            # detras del vidrio queda un tinte (rosado o azul): se lleva al tono de la mejilla con su misma luz
            mej0 = cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[[50, 101, 36, 205]].astype(np.int32),
                                                                     lm[[280, 330, 266, 425]].astype(np.int32)], 1) > 0
            ref = np.median(juego[mej0], 0).astype(np.float32)
            # donde estaban los vidrios y el marco queda un velo claro y el borde del aro: ahi va el tono de la
            # mejilla con solo un poco de la luz de la foto (los ojos y las cejas se respetan)
            zona = cv2.dilate(vidrio | marco, np.ones((31, 31), np.uint8))
            ojos_px = np.linalg.norm(lm[33] - lm[263])
            for idx in (pc.OJO_DER, pc.OJO_IZQ, CEJA_DER, CEJA_IZQ):
                h = np.zeros_like(zona)
                cv2.fillPoly(h, [cv2.convexHull(lm[idx].astype(np.int32))], 255)
                zona &= ~cv2.dilate(h, np.ones((int(0.04 * ojos_px) | 1,) * 2, np.uint8))
            f = cv2.GaussianBlur(zona, (0, 0), 5).astype(np.float32)[:, :, None] / 255.0
            J = juego.astype(np.float32)
            luz = cv2.GaussianBlur(J.mean(2), (0, 0), 8)[:, :, None] / ref.mean()
            tono = ref * np.clip(luz, 0.85, 1.05)
            juego = np.clip(J * (1 - f) + tono * f, 0, 255).astype(np.uint8)
        cv2.imwrite(os.path.join(carpeta, "foto_de_juego.jpg"), juego)

    # 3. en la cabeza solo pelo y piel. La piel es el grupo mas parecido a la piel de la foto (mejillas)
    mej = cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[[50, 101, 36, 205]].astype(np.int32),
                                                            lm[[280, 330, 266, 425]].astype(np.int32)], 1) > 0
    piel_foto = np.median(foto[mej], 0)
    Lc = lab(centros)
    g_piel = int(np.argmin(((Lc - lab(piel_foto)) ** 2).sum(1)))
    # los grupos parecidos a la piel (brazos con otra luz, manos) pasan a ser piel
    for k in range(len(centros)):
        if k != g_piel and np.linalg.norm(Lc[k] - Lc[g_piel]) < 35 and Lc[k][1] > 132:
            etiqueta[etiqueta == k] = g_piel
    cabeza = P[:, 2] > medidas["menton"] - 0.02
    cuentas = np.bincount(etiqueta[cabeza & (P[:, 2] > medidas["boca"] + 0.09)], minlength=len(centros))
    cuentas[g_piel] = 0
    g_pelo = int(cuentas.argmax())
    otro = cabeza & (etiqueta != g_piel) & (etiqueta != g_pelo)
    L_tex = lab(filtrada[filas, cols])
    cerca_piel = ((L_tex - Lc[g_piel]) ** 2).sum(1) < ((L_tex - Lc[g_pelo]) ** 2).sum(1)
    # debajo de la boca no hay pelo (lo oscuro bajo el menton es sombra del escaneo)
    cuello = (P[:, 2] > medidas["menton"] - 0.045) & (np.abs(P[:, 0] - medidas["x0"]) < 0.08)
    abajo = (cabeza | cuello) & (P[:, 2] < medidas["boca"] + 0.01) & (etiqueta != g_piel)
    otro |= abajo
    cerca_piel |= abajo
    etiqueta[otro] = np.where(cerca_piel[otro], g_piel, g_pelo)
    print("grupo de piel %d %s, de pelo %d %s" % (g_piel, np.round(centros[g_piel]), g_pelo, np.round(centros[g_pelo])))

    # textura de juego: el color del escaneo filtrado (liso pero con su detalle y sus sombras), mas saturado
    real = filtrada[filas, cols].astype(np.float32)
    color = saturar(real, SATURACION)
    lum = real.mean(1)
    piel = centros[g_piel]
    pelo = centros[g_pelo] * 0.8
    if juego is not None:
        # el tono de la piel y del pelo salen de la foto
        piel = np.median(juego[mej], 0).astype(np.float32)
        gris = cv2.cvtColor(juego, cv2.COLOR_BGR2GRAY)
        arriba = np.zeros((alto, ancho), bool)
        y_cejas = int(min(lm[CEJA_DER][:, 1].min(), lm[CEJA_IZQ][:, 1].min()))
        x0c, x1c = int(lm[234][0]), int(lm[454][0])
        arriba[max(0, y_cejas - int(0.6 * (x1c - x0c))):y_cejas, x0c:x1c] = True
        pelo_px = arriba & (gris < 0.45 * np.median(gris[mej]))
        if pelo_px.sum() > 100:
            pelo = np.median(juego[pelo_px], 0).astype(np.float32)

    def recolor(sel, objetivo, rango):
        """el color objetivo con la luz y el detalle del escaneo (cuanto mas claro u oscuro es cada texel)"""
        k = np.clip(lum[sel] / (np.median(lum[sel]) + 1e-6), *rango)
        return objetivo[None] * k[:, None]
    es_piel = etiqueta == g_piel
    # brazos y manos (afuera de los hombros): lo que tiene color de piel tambien toma el tono de la cara
    L_real = lab(real)
    es_piel |= (np.abs(P[:, 0] - medidas["x0"]) > 0.2) & (L_real[:, 1] > 133) & (L_real[:, 0] > 80)
    es_pelo = (etiqueta == g_pelo) & ~es_piel
    # en la cara no hay pelo debajo de los ojos salvo detras de las orejas (lo gris de las mejillas eran
    # los lentes pintados del escaneo)
    z_ojos = 0.5 * (lm3d["ojo derecho afuera"][2] + lm3d["ojo izquierdo afuera"][2])
    cara_baja = cabeza & es_pelo & (P[:, 2] < z_ojos - 0.005) & (P[:, 1] < -0.005)
    es_pelo &= ~cara_baja
    es_piel |= cara_baja
    if es_piel.any():
        color[es_piel] = recolor(es_piel, piel, (0.8, 1.15))
    if es_pelo.any():
        # pelo como casco con textura: la variacion del escaneo y unas vetas finas
        vetas = np.random.default_rng(1).normal(0, 1, (th, tw)).astype(np.float32)
        vetas = cv2.GaussianBlur(vetas, (0, 0), sigmaX=0.6, sigmaY=5)
        vetas /= vetas.std() + 1e-6
        color[es_pelo] = recolor(es_pelo, pelo, (0.6, 1.7)) * (1 + 0.3 * vetas[filas, cols][es_pelo])[:, None]

    # 4. la cara: texeles que la camara de la foto ve dentro del ovalo de la cara
    p2c, zc = pc.a_camara(K, R, t, cab["V"])
    _, _, zbuf = pc.rasterizar(p2c, cab["tris"], ancho, alto, zc)
    uv, prof = pc.a_camara(K, R, t, P)
    x = np.clip(uv[:, 0], 0, ancho - 2)
    y = np.clip(uv[:, 1], 0, alto - 2)
    xi, yi = np.round(x).astype(int), np.round(y).astype(int)
    visible = (prof <= zbuf[yi, xi] + 0.003) & (uv[:, 0] > 0) & (uv[:, 1] > 0) & (uv[:, 0] < ancho - 1) & (uv[:, 1] < alto - 1)
    ovalo = cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[pc.OVALO].astype(np.int32)], 255)
    ovalo = cv2.GaussianBlur(ovalo, (0, 0), 6).astype(np.float32) / 255.0
    C = -R.T @ t
    vista = C - P
    vista /= np.linalg.norm(vista, axis=1, keepdims=True)
    en_cara = ovalo[yi, xi] * visible * pc.suave(0.35, 0.6, (Nn * vista).sum(1))
    if juego is not None:
        # la cara es la foto como textura de juego; en la frente, lo oscuro de la foto es el flequillo
        de_foto = pc.muestrear(juego, x, y).astype(np.float32)
        flequillo = visible & (P[:, 2] > lm3d["ojo derecho afuera"][2] + 0.015) & (de_foto.mean(1) < 0.45 * piel.mean()) &             (pc.suave(0.15, 0.35, (Nn * vista).sum(1)) > 0.5)
        color[flequillo] = pelo
        # cara pintada como en los juegos de la epoca: piel pareja (la forma la dan la malla y la luz), solo una
        # sombra muy suave sacada de la foto, y los rasgos pintados con bordes suaves donde estan en la foto
        color = color * (1 - en_cara[:, None]) + piel[None] * en_cara[:, None]
        # toda la piel de la cabeza y del cuello con el mismo tono: la sombra suave sale de la foto en la cara y
        # del escaneo (muy difuminado) en los costados; asi no quedan cortes ni restos del escaneo
        cuello = (P[:, 2] > medidas["menton"] - 0.08) & (np.abs(P[:, 0] - medidas["x0"]) < 0.075) & (L_real[:, 0] > 70)
        z_ojo = 0.5 * (lm3d["ojo derecho afuera"][2] + lm3d["ojo izquierdo afuera"][2])
        y_ojo = 0.5 * (lm3d["ojo derecho afuera"][1] + lm3d["ojo izquierdo afuera"][1])
        sien = cabeza & (en_cara < 0.3) & (P[:, 2] > z_ojo + 0.01) & (P[:, 1] > y_ojo + 0.025)
        # dentro del ovalo de la cara no hay pelo (salvo el flequillo): lo oscuro de los ojos y las cejas del
        # escaneo no es pelo, los rasgos se pintan despues
        es_pelo &= ~(en_cara > 0.3)
        toda = (cabeza | cuello) & ~es_pelo & ~flequillo & ~sien
        # la piel va pareja: la sombra la pone la luz del motor sobre la forma de la cara
        color[toda] = piel[None]
        capa, opaco = pintar_cara(foto, lm, piel, pelo)
        rasgo = pc.muestrear(capa, x * 2, y * 2).astype(np.float32)
        # los rasgos no se apagan en las cuencas de los ojos (ahi la piel mira un poco de costado)
        a = pc.muestrear(opaco, x * 2, y * 2).reshape(-1) * visible * (ovalo[yi, xi] > 0.5)
        color = color * (1 - a[:, None]) + rasgo * a[:, None]
        # sienes: entre la ceja y la oreja va pelo (en las fotos de costado el pelo baja hasta la oreja)
        z_ojo = 0.5 * (lm3d["ojo derecho afuera"][2] + lm3d["ojo izquierdo afuera"][2])
        y_ojo = 0.5 * (lm3d["ojo derecho afuera"][1] + lm3d["ojo izquierdo afuera"][1])
        sien = cabeza & (en_cara < 0.3) & (P[:, 2] > z_ojo + 0.01) & (P[:, 1] > y_ojo + 0.025)
        color[sien] = recolor(sien, pelo, (0.6, 1.7))
    else:
        # sin foto: la cara del escaneo con los rasgos dibujados encima
        capa, opaco = dibujar_cara(foto, lm, piel, pelo)
        rasgo = pc.muestrear(capa, x * 2, y * 2).astype(np.float32)
        a = pc.muestrear(opaco, x * 2, y * 2).reshape(-1) * visible * (en_cara > 0.2)
        color = color * (1 - a[:, None]) + rasgo * a[:, None]

    out = tex.copy()
    out[filas, cols] = np.clip(color, 0, 255).astype(np.uint8)
    # el borde del pelo sin escalones: ahi el color se promedia con sus vecinos (sin salir de la isla UV)
    if juego is not None:
        pelo_m = np.zeros((th, tw), np.uint8)
        pelo_m[filas, cols] = (es_pelo | flequillo | sien).astype(np.uint8) * 255
        borde = (cv2.dilate(pelo_m, np.ones((7, 7), np.uint8)) > 0) & (cv2.erode(pelo_m, np.ones((7, 7), np.uint8)) == 0) & hay
        isla0 = hay.astype(np.float32)
        prom = cv2.GaussianBlur(out.astype(np.float32) * isla0[:, :, None], (0, 0), 3) /             (cv2.GaussianBlur(isla0, (0, 0), 3)[:, :, None] + 1e-6)
        out[borde] = np.clip(prom[borde], 0, 255).astype(np.uint8)
    # bordes suaves entre zonas (pelo y piel, ropa), como una textura filtrada de la epoca
    isla = hay.astype(np.float32)
    suave_tex = cv2.GaussianBlur(out.astype(np.float32) * isla[:, :, None], (0, 0), 1.2) /         (cv2.GaussianBlur(isla, (0, 0), 1.2)[:, :, None] + 1e-6)
    out[filas, cols] = np.clip(suave_tex[filas, cols], 0, 255).astype(np.uint8)
    out = pc.margen(out, hay, 8)
    # el resto de la textura (fuera de las islas) toma el color de la isla mas cercana: al alejarse, la
    # tarjeta usa versiones reducidas de la textura (mipmaps) y el negro de afuera se meteria por las costuras
    vacio = ~(cv2.dilate(hay.astype(np.uint8), np.ones((17, 17), np.uint8)) > 0)
    _, etiquetas_px = cv2.distanceTransformWithLabels(vacio.astype(np.uint8), cv2.DIST_L2, 5,
                                                       labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(~vacio)
    cerca = np.zeros(etiquetas_px.max() + 1, np.int64)
    cerca[etiquetas_px[ys, xs]] = ys * tw + xs
    plano = out.reshape(-1, 3)
    out[vacio] = plano[cerca[etiquetas_px[vacio]]]
    cv2.imwrite(os.path.join(carpeta, nombre + "_retro.png"), out)

    # 5. lentes
    # los lentes 3D solo si se piden con --lentes (en el estilo retro van sin lentes: se borran de la foto)
    if datos and "--lentes" in sys.argv and datos.get("usa_lentes", "lentes" in datos):
        _, marco, vidrio = pc.quitar_lentes(foto, lm, False)
        geo = pc.lentes_3d(lm, vidrio, K, R, t, lm3d, cab, P[::5], pc.orejas(datos, cab))
        geo["color"] = [0.02, 0.02, 0.025]
        # marco grueso y con las esquinas redondeadas, como el de la foto
        geo["ancho"], geo["fondo"], geo["radio"] = 0.0065, 0.005, 0.016
        json.dump(geo, open(os.path.join(carpeta, nombre + "_lentes.json"), "w"), indent=1)
    # para revisar: de frente antes y despues
    vistas = [img, pc.render_frente(cab, [out, out])[0]]
    cv2.imwrite(os.path.join(carpeta, "frente_retro.jpg"), np.hstack(vistas)[100:900])
    print("textura retro en", carpeta)


main()
