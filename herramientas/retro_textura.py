# Estilo retro, parte 2 (Python + OpenCV + MediaPipe): de la textura horneada a colores planos y una cara
# dibujada. Pasos:
# 1. filtro bilateral (quita el ruido y respeta los bordes de la ropa);
# 2. k-means en LAB: cada texel toma el color de uno de K grupos; despues se borran las manchas chicas;
# 3. en la cabeza solo quedan dos grupos: pelo y piel (asi desaparecen los restos de los lentes pintados);
# 4. la cara: la foto de frente da la camara (MediaPipe + solvePnP), el color de la piel, de los ojos y de los
#    labios, y donde va cada rasgo. Los rasgos se dibujan sobre el plano de la foto (ojos grandes, cejas,
#    nariz con sombra, boca) y se llevan a la textura proyectando cada texel con esa camara;
# 5. si usa lentes, su forma para modelarlos aparte.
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

GRUPOS = 8
DETALLE = 0.2           # cuanto del detalle original queda encima del color plano (textura del pelo y la ropa)
SATURACION = 1.2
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


def foto_de_juego(foto):
    """la foto como textura de juego de esa epoca: piel lisa y plastica (filtro que conserva bordes, dos
    pasadas), pocos tonos por canal y algo mas de color"""
    f = cv2.edgePreservingFilter(foto, flags=1, sigma_s=40, sigma_r=0.3)
    f = cv2.edgePreservingFilter(f, flags=1, sigma_s=40, sigma_r=0.3)
    f = (np.round(f.astype(np.float32) / 6) * 6).clip(0, 255).astype(np.uint8)
    f = cv2.GaussianBlur(f, (0, 0), 1.5)
    hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.15, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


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
    ruta_datos = os.path.join("referencias", "cara_%s.json" % nombre)
    datos = json.load(open(ruta_datos, encoding="utf-8")) if os.path.exists(ruta_datos) else None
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
        juego = foto_de_juego(foto_limpia)
        if datos.get("usa_lentes", "lentes" in datos):
            # detras del vidrio queda un tinte (rosado o azul): se lleva al tono de la mejilla con su misma luz
            mej0 = cv2.fillPoly(np.zeros((alto, ancho), np.uint8), [lm[[50, 101, 36, 205]].astype(np.int32),
                                                                     lm[[280, 330, 266, 425]].astype(np.int32)], 1) > 0
            ref = np.median(juego[mej0], 0).astype(np.float32)
            zona = cv2.dilate(vidrio, np.ones((25, 25), np.uint8))
            for idx in (pc.OJO_DER, pc.OJO_IZQ, CEJA_DER, CEJA_IZQ):
                cv2.fillPoly(zona, [cv2.convexHull(lm[idx].astype(np.int32))], 0)
            f = cv2.GaussianBlur(zona, (0, 0), 6).astype(np.float32)[:, :, None] / 255.0 * 0.6
            J = juego.astype(np.float32)
            tono = ref * (J.mean(2, keepdims=True) / ref.mean())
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

    # color plano con un poco del detalle original y mas saturado
    color = centros[etiqueta] + DETALLE * (filtrada[filas, cols].astype(np.float32) - centros[etiqueta])
    hsv = cv2.cvtColor(np.clip(color, 0, 255).astype(np.uint8)[None], cv2.COLOR_BGR2HSV)[0].astype(np.float32)
    hsv[:, 1] = np.clip(hsv[:, 1] * SATURACION, 0, 255)
    color = cv2.cvtColor(hsv.astype(np.uint8)[None], cv2.COLOR_HSV2BGR)[0].astype(np.float32)
    # toda la piel (cara, cuello, brazos y manos) de un solo tono: el de la piel de la cara
    piel = color[etiqueta == g_piel].mean(0) if (etiqueta == g_piel).any() else centros[g_piel]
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
        color[etiqueta == g_pelo] = pelo + DETALLE * (color[etiqueta == g_pelo] - centros[g_pelo])
    color[etiqueta == g_piel] = piel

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
    en_cara = ovalo[yi, xi] * visible * pc.suave(0.15, 0.35, (Nn * vista).sum(1))
    # piel de un solo tono con sombreado suave (luz de frente y de arriba)
    luz = np.array([0.0, -1.0, 0.6]) / np.linalg.norm([0.0, -1.0, 0.6])
    sombreado = 0.86 + 0.14 * np.clip(Nn @ luz, 0, 1)
    if juego is not None:
        # cara de la foto estilizada; en la frente, lo oscuro de la foto es el flequillo
        de_foto = pc.muestrear(juego, x, y).astype(np.float32)
        gris_t = de_foto.mean(1)
        flequillo = visible & (P[:, 2] > lm3d["ojo derecho afuera"][2] + 0.015) & (gris_t < 0.45 * piel.mean()) &             (pc.suave(0.15, 0.35, (Nn * vista).sum(1)) > 0.5)
        color[flequillo] = pelo
        color = color * (1 - en_cara[:, None]) + de_foto * en_cara[:, None]
        # sienes: entre la ceja y la oreja va pelo (en las fotos de costado el pelo baja hasta la oreja)
        z_ojo = 0.5 * (lm3d["ojo derecho afuera"][2] + lm3d["ojo izquierdo afuera"][2])
        y_ojo = 0.5 * (lm3d["ojo derecho afuera"][1] + lm3d["ojo izquierdo afuera"][1])
        sien = cabeza & (en_cara < 0.3) & (P[:, 2] > z_ojo + 0.01) & (P[:, 1] > y_ojo + 0.025)
        color[sien] = pelo
    else:
        color = color * (1 - en_cara[:, None]) + (piel * sombreado[:, None]) * en_cara[:, None]
    capa, opaco = dibujar_cara(foto, lm, piel, pelo, sobre_foto=juego is not None)
    rasgo = pc.muestrear(capa, x * 2, y * 2).astype(np.float32)
    a = pc.muestrear(opaco, x * 2, y * 2).reshape(-1) * visible * (en_cara > 0.2)
    color = color * (1 - a[:, None]) + rasgo * a[:, None]

    out = tex.copy()
    out[filas, cols] = np.clip(color, 0, 255).astype(np.uint8)
    out = pc.margen(out, hay, 8)
    cv2.imwrite(os.path.join(carpeta, nombre + "_retro.png"), out)

    # 5. lentes
    if datos and datos.get("usa_lentes", "lentes" in datos):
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
