# Forma de la cara desde la foto de frente: el escaneo deja la cara con bultos (los lentes, el pelo sobre la
# frente) y la nariz y los ojos poco marcados. MediaPipe da 478 puntos de la cara con su profundidad; esos
# puntos se alinean con la cabeza (semejanza de Umeyama: escala, giro y traslado) y la profundidad de cada
# vertice de la cara se corrige para quedar sobre esa superficie. Los vertices solo se mueven hacia adelante o
# hacia atras (no cambian ni la cantidad ni las UV), con un borde suave hacia el resto de la cabeza.
# Lo usa retro_textura.py.

import cv2
import numpy as np
import proyectar_cara as pc

PASO = 0.0005          # grilla de medio milimetro en el plano de la cara (x, z)


def umeyama(A, B):
    """escala s, giro R y traslado t que llevan los puntos A sobre B (minimos cuadrados)"""
    ma, mb = A.mean(0), B.mean(0)
    a, b = A - ma, B - mb
    U, S, Vt = np.linalg.svd(b.T @ a / len(A))
    D = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        D[2, 2] = -1
    R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / (a ** 2).sum(1).mean()
    return s, R, mb - s * R @ ma


def campo(xz, valores, x0, z0, ancho, alto):
    """interpolacion lineal de los valores sobre la grilla (triangulacion de Delaunay de los puntos)"""
    g = (xz - (x0, z0)) / PASO
    sub = cv2.Subdiv2D((0, 0, ancho, alto))
    dentro = (g[:, 0] > 0) & (g[:, 0] < ancho - 1) & (g[:, 1] > 0) & (g[:, 1] < alto - 1)
    idx = np.nonzero(dentro)[0]
    clave = {}
    for i in idx:
        p = (float(g[i, 0]), float(g[i, 1]))
        sub.insert(p)
        clave[(round(p[0], 2), round(p[1], 2))] = i
    tris = []
    for t in sub.getTriangleList():
        v = [clave.get((round(float(t[2 * k]), 2), round(float(t[2 * k + 1]), 2))) for k in range(3)]
        if None not in v:
            tris.append(v)
    tri, bar, _ = pc.rasterizar(g, np.array(tris), ancho, alto)
    hay = tri >= 0
    out = np.zeros((alto, ancho), np.float32)
    T = np.array(tris)
    out[hay] = (valores[T[tri[hay]]] * bar[hay]).sum(1)
    return out, hay


def normales(V, tris):
    n = np.zeros_like(V)
    c = np.cross(V[tris[:, 1]] - V[tris[:, 0]], V[tris[:, 2]] - V[tris[:, 0]])
    for k in range(3):
        np.add.at(n, tris[:, k], c)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def rehacer(cab, S, Q, cara):
    """S: puntos de MediaPipe sobre la malla (render de frente), None donde no hay; Q: los mismos puntos de la
    foto con profundidad (pixeles). Devuelve las posiciones nuevas de los vertices y cuales se movieron."""
    V = cab["V"].copy()
    ok = np.array([s is not None for s in S])
    Sm = np.array([s for s in S if s is not None])
    Qm = Q[ok]
    # alineacion robusta: se repite sin el 15 % de puntos que peor calzan
    usar = np.ones(len(Sm), bool)
    for _ in range(3):
        s, R, t = umeyama(Qm[usar], Sm[usar])
        res = np.linalg.norm((s * (R @ Qm.T)).T + t - Sm, axis=1)
        usar = res < np.percentile(res, 85)
    Qa = (s * (R @ Qm.T)).T + t
    print("  forma de la cara: %d puntos, calce medio %.1f mm" % (len(Sm), 1000 * res[usar].mean()))
    # grilla en el plano de la cara
    x0, z0 = cara["x0"] - 0.13, cara["menton"] - 0.06
    ancho, alto = int(0.26 / PASO), int(0.32 / PASO)
    # superficie objetivo (profundidad de la foto) y cuanto hay que mover cada punto de la malla
    objetivo, hay_o = campo(Qa[:, [0, 2]], Qa[:, 1], x0, z0, ancho, alto)
    g = ((Sm[:, [0, 2]] - (x0, z0)) / PASO).astype(int)
    g[:, 0] = np.clip(g[:, 0], 0, ancho - 1)
    g[:, 1] = np.clip(g[:, 1], 0, alto - 1)
    valido = hay_o[g[:, 1], g[:, 0]]
    D = np.where(valido, objetivo[g[:, 1], g[:, 0]] - Sm[:, 1], 0.0)
    D = np.clip(D, -0.015, 0.015)
    mover, hay_d = campo(Sm[:, [0, 2]], D, x0, z0, ancho, alto)
    # peso: 1 adentro de la cara, baja a 0 en el borde (1 cm)
    w = cv2.erode(hay_d.astype(np.uint8) * 255, np.ones((21, 21), np.uint8))
    w = cv2.GaussianBlur(w, (0, 0), 10).astype(np.float32) / 255.0
    gv = ((V[:, [0, 2]] - (x0, z0)) / PASO).astype(int)
    dentro = (gv[:, 0] >= 0) & (gv[:, 0] < ancho) & (gv[:, 1] >= 0) & (gv[:, 1] < alto)
    adelante = V[:, 1] < cara["yb"] + 0.06                   # mitad de adelante de la cabeza (y la boca)
    sel = dentro & adelante
    k = np.zeros(len(V))
    k[sel] = w[gv[sel, 1], gv[sel, 0]]
    delta = np.zeros(len(V))
    delta[sel] = mover[gv[sel, 1], gv[sel, 0]] * k[sel]
    # la boca (labios, corte e interior) se mueve entera, con el valor del centro: si no, el labio de arriba y
    # el de abajo se corren distinto y la boca se abre
    boca = np.array([cara["x0"], cara["yb"], cara["boca"]])
    gb = ((boca[[0, 2]] - (x0, z0)) / PASO).astype(int)
    d_boca = mover[gb[1], gb[0]] * w[gb[1], gb[0]]
    dist = np.linalg.norm(V - boca, axis=1)
    f = pc.suave(0.018, 0.035, dist)
    delta[sel] = d_boca + (delta[sel] - d_boca) * f[sel]
    V[sel, 1] += delta[sel]
    # un suavizado corto sobre lo que se movio, sin tocar los labios (el corte de la boca tiene que seguir
    # cerrando)
    libre = (k > 0.3) & (dist > 0.03)
    tris = cab["tris"]
    for _ in range(4):
        suma = np.zeros_like(V)
        cuenta = np.zeros(len(V))
        for a, b in ((0, 1), (1, 2), (2, 0)):
            np.add.at(suma, tris[:, a], V[tris[:, b]])
            np.add.at(cuenta, tris[:, a], 1)
            np.add.at(suma, tris[:, b], V[tris[:, a]])
            np.add.at(cuenta, tris[:, b], 1)
        prom = suma / np.maximum(cuenta, 1)[:, None]
        V[libre] = V[libre] * 0.5 + prom[libre] * 0.5
    movidos = np.nonzero(np.linalg.norm(V - cab["V"], axis=1) > 1e-5)[0]
    print("  forma de la cara: %d vertices movidos (hasta %.1f mm)" %
          (len(movidos), 1000 * np.linalg.norm(V - cab["V"], axis=1).max()))
    return V, movidos
