# Medidas del cuerpo escaneado (las usan modelar_avatar.py y rig_escaneo.py): rebanadas, centro de las
# piernas, ancho del pecho, brazos, perfil y color de la cara.

import math
import numpy as np
from mathutils import Vector, geometry

LADOS = (("Left", 1.0), ("Right", -1.0))
CADERA_MIXAMO = 1.100 / 2.05      # altura de la articulacion de la cadera / altura total, esqueleto original
HOMBRO_MIXAMO = 1.670 / 2.05      # altura del hombro / altura total


class Cuerpo:
    def __init__(self, V, arb):
        self.V = V
        self.arb = arb
        self.H = V[:, 2].max()

    def rebanada(self, z, banda=0.008):
        return np.abs(self.V[:, 2] - z) < banda

    def centro_y(self, z, ancho=0.06):
        s = self.rebanada(z) & (np.abs(self.V[:, 0]) < ancho)
        if not s.any():
            return 0.0
        y = self.V[s, 1]
        return 0.5 * (y.min() + y.max())

    def entrepierna(self):
        """la altura donde las dos piernas se juntan"""
        for z in np.arange(0.30 * self.H, 0.58 * self.H, 0.004):
            if (self.rebanada(z, 0.003) & (np.abs(self.V[:, 0]) < 0.012)).sum() >= 3:
                return z
        return None

    def pierna(self, z, lado, fuera):
        """centro (x, y) de una pierna a la altura z; fuera marca vertices de los brazos"""
        s = self.rebanada(z, 0.012) & (self.V[:, 0] * lado > 0.01) & ~fuera
        if s.sum() < 5:
            return None
        p = self.V[s]
        return Vector((0.5 * (p[:, 0].min() + p[:, 0].max()), 0.5 * (p[:, 1].min() + p[:, 1].max()), z))

    def ancho_pecho(self, z, lado):
        """del centro hacia un lado, hasta el primer hueco de 1.5 cm (separa el torso del brazo)"""
        s = self.rebanada(z, 0.01) & (self.V[:, 0] * lado > 0)
        x = np.sort(self.V[s, 0] * lado)
        if len(x) < 10:
            return None
        saltos = np.where(np.diff(x) > 0.015)[0]
        return x[saltos[0]] if len(saltos) else x[-1]

    def brazo(self, S0, lado):
        """punta de los dedos y centro del brazo a lo largo del eje hombro-punta"""
        V = self.V
        rel = V - np.array(S0)
        dist = np.linalg.norm(rel, axis=1)
        cono = (V[:, 0] * lado > 0) & (rel[:, 0] * lado > 0.15 * dist) & (dist < 1.0) & (V[:, 2] > 0.3 * self.H)
        F = V[np.argmax(np.where(cono, dist, 0))]
        return Vector(F), cono

    def anillo(self, S, F, f, cono):
        eje = np.array(F - S)
        L = np.linalg.norm(eje)
        eje /= L
        rel = self.V - np.array(S)
        p = rel @ eje
        perp = np.linalg.norm(rel - np.outer(p, eje), axis=1)
        s = cono & (np.abs(p - f * L) < 0.015) & (perp < 0.09)
        if s.sum() < 4:
            return S + (F - S) * f
        return Vector(self.V[s].mean(axis=0))

    def frente(self, z, x=0.0):
        """y de la superficie de adelante (la cara mira hacia -Y), con un rayo"""
        hit = self.arb.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
        return hit[0].y if hit[0] is not None else None


class Color:
    """lee el color del escaneo donde pega un rayo (cara del triangulo -> UV -> pixel)"""
    def __init__(self, ob, arb):
        img = next(n.image for m in ob.data.materials for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image)
        self.w, self.h = img.size
        px = np.empty(self.w * self.h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        self.px = px.reshape(self.h, self.w, 4)
        self.me = ob.data
        self.uv = ob.data.uv_layers.active.data
        self.arb = arb

    def luz(self, x, z):
        """luminancia del punto de la cara en (x, z), mirando desde adelante"""
        hit = self.arb.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
        if hit[0] is None:
            return np.nan
        ls = list(self.me.polygons[hit[2]].loop_indices)[:3]
        tri = [self.me.vertices[self.me.loops[l].vertex_index].co for l in ls]
        uvs = [self.uv[l].uv.to_3d() for l in ls]
        u = geometry.barycentric_transform(hit[0], *tri, *uvs)
        r, g, b, _ = self.px[int(u.y * self.h) % self.h, int(u.x * self.w) % self.w]
        return 0.299 * r + 0.587 * g + 0.114 * b


def medir_cara(c, col, boca_fija=None, ancho_fijo=None):
    """Menton: debajo del menton el perfil avanza de golpe (en 3 cm de altura, mas que en la nariz o en el
    cuello de la camisa). Boca: primero por proporcion entre menton y punta de la nariz; despues se busca la
    linea oscura entre los labios cerca de esa altura, si la hay. Comisuras: donde esa linea se aclara."""
    perfil = lambda z: c.frente(z) if c.frente(z) is not None else np.nan
    zs = np.arange(c.H - 0.33, c.H - 0.16, 0.002)
    ys = np.array([perfil(z) for z in zs])
    salto = ys[:-15] - ys[15:]
    menton = zs[int(np.nanargmax(salto)) + 15]

    nz = np.arange(menton + 0.045, menton + 0.085, 0.002)       # mas arriba estarian los lentes
    nariz = nz[int(np.nanargmin([perfil(z) for z in nz]))]
    # centro de la cara: la punta de la nariz (el escaneo no siempre queda centrado en x = 0)
    xs = np.arange(-0.04, 0.0401, 0.002)
    yn = [c.frente(nariz, x) for x in xs]
    x0 = float(xs[int(np.nanargmin([y if y is not None else np.nan for y in yn]))])
    geo = menton + 0.52 * (nariz - menton)
    zb = np.arange(geo - 0.012, geo + 0.0081, 0.001)
    lb = np.array([np.nanmean([col.luz(x0 + x, z) for x in (-0.004, 0.0, 0.004)]) for z in zb])
    lb = np.convolve(np.nan_to_num(lb, nan=1.0), np.ones(3) / 3, mode='same')
    k = int(np.argmin(lb[1:-1])) + 1
    linea = lb[k]
    piel = np.nanmedian([col.luz(x0 + sx * 0.045, zb[k]) for sx in (1, -1)] + [col.luz(x0, zb[k] + 0.014)])
    boca = zb[k] if linea < 0.85 * piel else geo
    metodo = "linea de los labios" if boca != geo else "proporcion"
    if boca_fija:
        boca, metodo = boca_fija, "medida a mano"
    com = []
    for sx in (1.0, -1.0):
        x = 0.016
        for xx in np.arange(0.010, 0.036, 0.001):
            l = min(col.luz(x0 + sx * xx, boca + dz) for dz in (-0.002, 0.0, 0.002))
            x = xx
            if l > linea + 0.55 * (piel - linea):
                break
        com.append(x)
    # la luz sobre la cara puede cortar una de las dos lineas antes de tiempo: ancho simetrico
    a = min(max(float(np.median([com[0], com[1], 0.025])), 0.023), 0.03)
    if ancho_fijo:
        a = ancho_fijo
    com = [x0 + a, x0 - a]
    print("  cara: centro x %.3f, menton %.3f, nariz %.3f, boca %.3f (%s), comisuras a %.3f" %
          (x0, menton, nariz, boca, metodo, a))
    return {"x0": x0, "menton": menton, "boca": boca, "comisuras": com,
            "yb": c.frente(boca, x0), "ym": c.frente(menton + 0.008, x0)}


def cadera(c):
    """altura de la articulacion de la cadera y altura debajo de la cual se separan las piernas"""
    zU0 = CADERA_MIXAMO * c.H
    e = c.entrepierna()
    zU = e + 0.045 * c.H if e and 0.38 * c.H < e < 0.55 * c.H else zU0
    corte = min(zU - 0.09 * c.H, e - 0.03) if e and 0.33 * c.H < e < 0.45 * c.H else zU - 0.09 * c.H
    return zU, zU0, e, corte


def medir_brazo(c, sx, zS):
    """hombro S, codo E, muneca W, punta F y direccion de la mano d de un brazo. zS: altura aproximada
    del hombro. Proporciones del brazo humano: hombro-codo 0.186 H, codo-muneca 0.146 H, mano 0.108 H."""
    ap = c.ancho_pecho(zS - 0.13, sx)
    xS = min(max(ap, 0.15), 0.21) if ap else 0.105 * c.H
    S = Vector((sx * xS, c.centro_y(zS), zS))
    F, cono = c.brazo(S, sx)
    a1, a2 = c.anillo(S, F, 0.2, cono), c.anillo(S, F, 0.4, cono)
    u = (a2 - a1).normalized()
    if abs(u.x) > 0.2:
        t = (S.x - a1.x) / u.x
        if abs(t) < 0.35:
            S = a1 + u * t
    L = (F - S).length
    corto = L < 0.85 * 0.44 * c.H
    if not corto:
        E = c.anillo(S, F, 0.423, cono)
        W = c.anillo(S, F, 0.755, cono)
        d = (F - W).normalized()
    else:
        # el escaneo perdio la mano: codo a su distancia normal y muneca siguiendo el antebrazo
        E = c.anillo(S, F, min(0.186 * c.H, 0.8 * L) / L, cono)
        d = (F - E).normalized() if (F - E).length > 0.05 else (F - S).normalized()
        W = E + d * 0.146 * c.H
    return {"S": S, "E": E, "W": W, "F": F, "d": d, "cono": cono, "corto": corto, "L": L}


def radio_brazo(c, P, d, cono, banda=0.012):
    """radio medio del brazo en el plano que pasa por P con normal d"""
    rel = c.V - np.array(P)
    p = rel @ np.array(d)
    perp = np.linalg.norm(rel - np.outer(p, np.array(d)), axis=1)
    s = cono & (np.abs(p) < banda) & (perp < 0.08)
    return float(np.median(perp[s])) if s.sum() > 5 else None


