# Rig de un avatar escaneado: el esqueleto de Mixamo se ajusta al cuerpo, los pesos se calculan aqui
# (distancia a cada hueso con prueba de visibilidad) y se agregan huesos de boca para los visemas.
# blender --background --factory-startup --python herramientas/rig_escaneo.py -- referencias/avatares.json Alonso [--vista dir]
# Entrada: recursos/avatares/<Nombre>/<Nombre>_limpio.blend (sale de limpiar_escaneo.py)
# Salida:  recursos/avatares/<Nombre>/<Nombre>.fbx con la textura adentro

import bpy
import bmesh
import json
import math
import os
import sys
import numpy as np
from mathutils import Vector, Quaternion, geometry
from mathutils.bvhtree import BVHTree

args = sys.argv[sys.argv.index("--") + 1:]
CONFIG, NOMBRE = args[0], args[1]
VISTA = args[args.index("--vista") + 1] if "--vista" in args else None

cfg = json.load(open(CONFIG, encoding="utf-8"))
A = next(a for a in cfg["avatares"] if a["nombre"] == NOMBRE)
CARPETA = os.path.abspath(os.path.join("GemeloDigital", "recursos", "avatares", NOMBRE))
ESQUELETO = os.path.abspath(cfg["esqueleto"])
TRIANGULOS = 30000
P = "mixamorig:"
LADOS = (("Left", 1.0), ("Right", -1.0))

# huesos que mueven la piel; los dedos quedan en el esqueleto pero sin pesos (la mano escaneada es un bloque)
DEFORMAN = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"] + \
    [l + h for l, _ in LADOS for h in ("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase")]
BOCA = ["Mandibula", "ComisuraIzq", "ComisuraDer"]


def suave(a, b, x):
    """0 en a, 1 en b, curva suave entre ambos (sirve tambien con a > b)"""
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- malla

def preparar_malla():
    ob = bpy.data.objects[NOMBRE]
    me = ob.data
    contar = lambda: sum(len(p.vertices) - 2 for p in me.polygons)
    h = max(v.co.z for v in me.vertices)
    bpy.context.view_layer.objects.active = ob
    for paso in range(3):
        tris = contar()
        if tris <= TRIANGULOS * 1.03:
            break
        md = ob.modifiers.new("reducir", 'DECIMATE')
        md.ratio = TRIANGULOS / tris
        if paso == 0:
            # la cabeza se reduce menos (ahi van la boca y los visemas): en Blender el grupo marca lo que
            # SI se reduce, por eso se invierte
            g = ob.vertex_groups.new(name="cabeza")
            g.add([v.index for v in me.vertices if v.co.z > h - 0.32], 1.0, 'REPLACE')
            md.vertex_group = "cabeza"
            md.invert_vertex_group = True
            md.vertex_group_factor = 4.0
        bpy.ops.object.modifier_apply(modifier=md.name)
        if "cabeza" in ob.vertex_groups:
            ob.vertex_groups.remove(ob.vertex_groups["cabeza"])
    alto = max(v.co.z for v in me.vertices)
    if alto < h - 0.005:
        print("  AVISO: la reduccion bajo la altura de %.3f a %.3f m" % (h, alto))
    me.shade_smooth()
    print("  malla: %d triangulos" % sum(len(p.vertices) - 2 for p in me.polygons))
    return ob


def vertices(ob):
    n = len(ob.data.vertices)
    V = np.empty(n * 3)
    ob.data.vertices.foreach_get("co", V)
    return V.reshape(n, 3)


def aristas(ob):
    n = len(ob.data.edges)
    E = np.empty(n * 2, dtype=np.int64)
    ob.data.edges.foreach_get("vertices", E)
    return E.reshape(n, 2)


def arbol(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    t = BVHTree.FromBMesh(bm)
    bm.free()
    return t


# ---------------------------------------------------------------- esqueleto

def importar_esqueleto():
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=ESQUELETO, automatic_bone_orientation=False)
    nuevos = [o for o in bpy.data.objects if o not in antes]
    arm = next(o for o in nuevos if o.type == 'ARMATURE')
    alto = 0.0
    for o in nuevos:
        if o.type == 'MESH':
            M = o.matrix_world
            alto = max(alto, max((M @ v.co).z for v in o.data.vertices))
            bpy.data.objects.remove(o)
    # el FBX viene en centimetros y con Y arriba: se aplica para trabajar en metros
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    arm.name = "Armature"
    print("  esqueleto: %d huesos, personaje original de %.2f m" % (len(arm.data.bones), alto))
    return arm, alto


def ajustar(arm, objetivos):
    """objetivos: hueso -> (cabeza, cola). Cada hueso gira con la rotacion minima que lleva su direccion
    vieja a la nueva, asi conserva el giro propio (roll) de Mixamo. Los huesos sin objetivo (dedos)
    siguen al padre con la misma rotacion y escala."""
    eb = arm.data.edit_bones
    for b in eb:
        b.use_connect = False
    viejo = {b.name: (b.head.copy(), b.tail.copy(), b.matrix.to_3x3().normalized(), b.length) for b in eb}
    cambio = {}

    def mover(b):
        h0, t0, R0, l0 = viejo[b.name]
        if b.name in objetivos:
            h1, t1 = objetivos[b.name]
            q = (t0 - h0).normalized().rotation_difference((t1 - h1).normalized())
            k = (t1 - h1).length / l0
            cambio[b.name] = (q, k, h0, h1)
        else:
            q, k, a0, a1 = cambio[b.parent.name]
            h1 = a1 + k * (q @ (h0 - a0))
            t1 = a1 + k * (q @ (t0 - a0))
            cambio[b.name] = cambio[b.parent.name]
        M = (q.to_matrix() @ R0).to_4x4()
        M.translation = h1
        b.matrix = M
        b.length = (t1 - h1).length
        for c in b.children:
            mover(c)

    for b in [b for b in eb if b.parent is None]:
        mover(b)


# ---------------------------------------------------------------- medidas del escaneo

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


def medir_cara(c, col):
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
    geo = menton + 0.52 * (nariz - menton)
    zb = np.arange(geo - 0.012, geo + 0.0081, 0.001)
    lb = np.array([np.nanmean([col.luz(x, z) for x in (-0.004, 0.0, 0.004)]) for z in zb])
    lb = np.convolve(np.nan_to_num(lb, nan=1.0), np.ones(3) / 3, mode='same')
    k = int(np.argmin(lb[1:-1])) + 1
    linea = lb[k]
    piel = np.nanmedian([col.luz(sx * 0.045, zb[k]) for sx in (1, -1)] + [col.luz(0, zb[k] + 0.014)])
    boca = zb[k] if linea < 0.85 * piel else geo
    com = []
    for sx in (1.0, -1.0):
        x = 0.016
        for xx in np.arange(0.010, 0.036, 0.001):
            l = min(col.luz(sx * xx, boca + dz) for dz in (-0.002, 0.0, 0.002))
            x = xx
            if l > linea + 0.55 * (piel - linea):
                break
        com.append(x)
    # la luz sobre la cara puede cortar una de las dos lineas antes de tiempo: ancho simetrico
    a = min(max(float(np.median([com[0], com[1], 0.025])), 0.02), 0.03)
    com = [a, -a]
    print("  cara: menton %.3f, nariz %.3f, boca %.3f (%s), comisuras a %.3f" %
          (menton, nariz, boca, "linea de los labios" if boca != geo else "proporcion", a))
    return {"menton": menton, "boca": boca, "comisuras": com,
            "yb": perfil(boca), "ym": perfil(menton + 0.008)}


def objetivos_cuerpo(arm, c, alto0):
    """posiciones de las articulaciones para este cuerpo"""
    s = c.H / alto0
    eb = arm.data.edit_bones
    Z = {b.name[len(P):]: b.head * s for b in eb}           # esqueleto original escalado a la altura

    # cadera: la entrepierna medida manda; tronco y cabeza se estiran entre la cadera y la coronilla
    zU0 = Z["LeftUpLeg"].z
    e = c.entrepierna()
    zU = e + 0.045 * c.H if e and 0.38 * c.H < e < 0.55 * c.H else zU0
    tronco = lambda z: zU + (z - zU0) * (c.H - zU) / (c.H - zU0)
    pie = lambda z: z * zU / zU0
    # las piernas se separan debajo de la entrepierna (si se juntaban mas abajo, desde ahi)
    corte = min(zU - 0.09 * c.H, e - 0.03) if e and 0.33 * c.H < e < 0.45 * c.H else zU - 0.09 * c.H
    print("  entrepierna %s, cadera %.3f m" % ("%.3f" % e if e else "-", zU))

    # El tronco conserva las direcciones del esqueleto original (solo se traslada y se estira): las
    # animaciones de Mixamo dan rotaciones absolutas, y si la columna se inclinara siguiendo la panza o la
    # espalda del escaneo, al animar la cadera y el pecho girarian hacia la postura del original.
    k = (c.H - zU) / (c.H - zU0)
    y0 = c.centro_y(tronco(Z["Hips"].z))
    J = {}
    for n in ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "HeadTop_End"):
        J[n] = Vector((0, y0 + (Z[n].y - Z["Hips"].y) * k, tronco(Z[n].z)))

    obj = {}
    cadena = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "HeadTop_End"]
    for a, b in zip(cadena, cadena[1:]):
        obj[a] = (J[a], J[b])
    obj["HeadTop_End"] = (J["HeadTop_End"], J["HeadTop_End"] + Vector((0, 0, 0.08)))

    fuera = np.zeros(len(c.V), dtype=bool)
    manos = {}
    for lado, sx in LADOS:
        # hombro: x desde el ancho del pecho; altura y profundidad desde la linea del brazo
        zS = tronco(Z[lado + "Arm"].z)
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
        # proporciones del brazo humano (hombro-codo 0.186 H, codo-muneca 0.146 H, mano 0.108 H).
        # Si el escaneo perdio la mano (brazo mucho mas corto que 0.44 H), codo y muneca van a su
        # distancia normal del hombro, sin pasar la punta
        L = (F - S).length
        if L > 0.85 * 0.44 * c.H:
            fc, fm = 0.423, 0.755
        else:
            fc, fm = min(0.186 * c.H, 0.8 * L) / L, min(0.332 * c.H, 0.95 * L) / L
            print("  brazo %s corto (%.2f m): codo y muneca a su distancia normal del hombro" % (lado, L))
        Ecodo = c.anillo(S, F, fc, cono)
        W = c.anillo(S, F, fm, cono)
        manos[lado] = (W, F)
        cl = Vector((sx * abs(Z[lado + "Shoulder"].x), c.centro_y(tronco(Z[lado + "Shoulder"].z)), tronco(Z[lado + "Shoulder"].z)))
        mano0 = (Z[lado + "Hand"], Z[lado + "HandMiddle4"])
        largo = (eb[P + lado + "Hand"].tail - eb[P + lado + "Hand"].head).length * s
        k = (F - W).length / (mano0[1] - mano0[0]).length
        obj[lado + "Shoulder"] = (cl, S)
        obj[lado + "Arm"] = (S, Ecodo)
        obj[lado + "ForeArm"] = (Ecodo, W)
        obj[lado + "Hand"] = (W, W + (F - W).normalized() * largo * k)
        # los vertices del brazo no cuentan al buscar el centro de las piernas
        rel = c.V - np.array(S)
        eje = np.array((F - S).normalized())
        p = rel @ eje
        fuera |= cono & (p > 0.25 * (F - S).length) & (np.linalg.norm(rel - np.outer(p, eje), axis=1) < 0.1)
        print("  brazo %s: hombro (%.2f %.2f %.2f), punta a %.2f m" % (lado, S.x, S.y, S.z, (F - S).length))

    for lado, sx in LADOS:
        zK, zA = pie(Z[lado + "Leg"].z), pie(Z[lado + "Foot"].z)
        muslo = c.pierna(zU - 0.12, sx, fuera)
        cad = Vector((muslo.x if muslo else sx * abs(Z[lado + "UpLeg"].x), muslo.y if muslo else 0.0, zU))
        rod = c.pierna(zK, sx, fuera) or Vector((cad.x, 0, zK))
        tob = c.pierna(zA, sx, fuera) or Vector((cad.x, 0, zA))
        pies = (c.V[:, 2] < 0.06) & (c.V[:, 0] * sx > 0.01)
        ypunta = c.V[pies, 1].min()
        xpunta = c.V[pies & (c.V[:, 1] < ypunta + 0.03), 0].mean()
        punta = Vector((xpunta, ypunta, 0.025))
        base = Vector((tob.x + 0.63 * (xpunta - tob.x), tob.y + 0.63 * (ypunta - tob.y), 0.025))
        obj[lado + "UpLeg"] = (cad, rod)
        obj[lado + "Leg"] = (rod, tob)
        obj[lado + "Foot"] = (tob, base)
        obj[lado + "ToeBase"] = (base, punta)
        obj[lado + "Toe_End"] = (punta, punta + Vector((0, -0.04, 0)))
    return {P + k: v for k, v in obj.items()}, manos, corte


def huesos_boca(arm, cara):
    eb = arm.data.edit_bones
    cabeza = eb[P + "Head"]
    # articulacion de la mandibula: delante de la oreja, un poco arriba de la linea de la boca
    giro = Vector((0, cara["yb"] + 0.085, cara["boca"] + 0.022))
    m = eb.new("Mandibula")
    m.head, m.tail = giro, Vector((0, cara["ym"] + 0.01, cara["menton"]))
    m.parent = cabeza
    m.align_roll(Vector((0, 0, 1)))
    for nom, x in zip(("ComisuraIzq", "ComisuraDer"), cara["comisuras"]):
        b = eb.new(nom)
        b.head = Vector((x, cara["yb"] + 0.012, cara["boca"]))
        b.tail = b.head + Vector((0, -0.015, 0))
        b.parent = cabeza
        b.align_roll(Vector((0, 0, 1)))
    return giro


def separar_piernas(ob, corte):
    """Donde las rodillas o los muslos se tocaban en el escaneo, la malla une una pierna con la otra y al
    caminar se estira como una falda. Se borran las caras que tocan una franja de 8 mm en el medio, por
    debajo de la entrepierna."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    malas = [f for f in bm.faces if f.calc_center_median().z < corte
             and min(v.co.x for v in f.verts) < 0.004 and max(v.co.x for v in f.verts) > -0.004]
    bmesh.ops.delete(bm, geom=malas, context='FACES')
    bm.to_mesh(ob.data)
    bm.free()
    print("  piernas separadas: %d caras borradas debajo de %.2f m" % (len(malas), corte))


def lado_piernas(V, E, corte):
    """debajo del corte, cada pieza conectada es una pierna: +1 izquierda, -1 derecha, 0 el resto"""
    n = len(V)
    padre = np.arange(n)

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i
    abajo = V[:, 2] < corte
    for a, b in E[abajo[E[:, 0]] & abajo[E[:, 1]]]:
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            padre[ra] = rb
    r = np.array([raiz(i) for i in range(n)])
    lado = np.zeros(n)
    for g in np.unique(r[abajo]):
        m = (r == g) & abajo
        lado[m] = 1.0 if V[m, 0].mean() > 0 else -1.0
        if m.sum() > 200 and V[m, 0].min() < -0.03 and V[m, 0].max() > 0.03:
            print("  AVISO: una pieza de %d vertices sigue uniendo las dos piernas" % m.sum())
    return lado


# ---------------------------------------------------------------- pesos

def segmento(V, a, b):
    """distancia de cada vertice al segmento a-b y el punto mas cercano"""
    a, b = np.array(a), np.array(b)
    ab = b - a
    t = np.clip(((V - a) @ ab) / (ab @ ab), 0.0, 1.0)
    c = a + t[:, None] * ab
    return np.linalg.norm(V - c, axis=1), c


def calcular_pesos(arm, c, E, manos, cara, giro, pieza):
    V = c.V
    eb = arm.data.edit_bones
    hd = lambda n: eb[P + n].head.copy()
    seg = {}
    for n in DEFORMAN:
        seg[n] = (hd(n), eb[P + n].tail.copy())
    seg["Hips"] = (Vector((0, hd("Hips").y, hd("LeftUpLeg").z - 0.04)), hd("Spine"))
    seg["Head"] = (hd("Head"), hd("HeadTop_End") - Vector((0, 0, 0.04)))
    for lado, _ in LADOS:
        seg[lado + "Hand"] = manos[lado]
        seg[lado + "Foot"] = (hd(lado + "Foot"), hd(lado + "ToeBase"))
        seg[lado + "ToeBase"] = (hd(lado + "ToeBase"), hd(lado + "Toe_End"))

    n, B = len(V), len(DEFORMAN)
    D = np.full((n, B), np.inf)
    C = np.zeros((B, n, 3))
    for j, nom in enumerate(DEFORMAN):
        d, cc = segmento(V, *seg[nom])
        # sin cruces izquierda-derecha: en las piernas manda la pieza, arriba el lado (salvo en el medio)
        if nom.startswith("Left"):
            d[(pieza < 0) | ((pieza == 0) & (V[:, 0] < -0.02))] = np.inf
        elif nom.startswith("Right"):
            d[(pieza > 0) | ((pieza == 0) & (V[:, 0] > 0.02))] = np.inf
        D[:, j] = d
        C[j] = cc

    # visibilidad: el rayo del hueso al vertice no debe cruzar otra superficie (brazo pegado al torso,
    # mano junto al muslo); se prueba con los 4 huesos mas cercanos
    cand = np.argsort(D, axis=1)[:, :4]
    W = np.zeros((n, B))
    tapados = 0
    for i in range(n):
        v = Vector(V[i])
        for j in cand[i]:
            d = D[i, j]
            if not np.isfinite(d):
                continue
            if d > 0.025:
                o = Vector(C[j, i])
                if c.arb.ray_cast(o, (v - o) / d, d - 0.015)[0] is not None:
                    tapados += 1
                    continue
            W[i, j] = 1.0 / (d + 0.01) ** 4
        if W[i].sum() == 0:
            W[i, cand[i, 0]] = 1.0
    W /= W.sum(axis=1, keepdims=True)

    # suavizado sobre la malla: cada vertice se acerca al promedio de sus vecinos
    grado = np.bincount(E.ravel(), minlength=n).astype(float)[:, None]
    for _ in range(6):
        suma = np.zeros_like(W)
        np.add.at(suma, E[:, 0], W[E[:, 1]])
        np.add.at(suma, E[:, 1], W[E[:, 0]])
        W = 0.5 * W + 0.5 * suma / np.maximum(grado, 1)
    W[~np.isfinite(D)] = 0.0

    # boca: mandibula bajo la linea de los labios y comisuras; le quitan peso a la cabeza y al cuello
    menton, boca, yb = cara["menton"], cara["boca"], cara["yb"]
    x, y, z = V[:, 0], V[:, 1], V[:, 2]
    mand = suave(boca + 0.002, boca - 0.010, z) * suave(giro.y + 0.01, giro.y - 0.02, y) \
        * suave(menton - 0.045, menton - 0.012, z) * suave(0.068, 0.048, np.abs(x)) * (z > menton - 0.06)
    com = np.zeros((n, 2))
    for k, cx in enumerate(cara["comisuras"]):
        p = np.array((cx, yb + 0.012, boca))
        com[:, k] = np.clip(1 - np.linalg.norm(V - p, axis=1) / 0.022, 0, 1) ** 2 * 0.8 * (y < yb + 0.03)
    resto = 1.0 - com.sum(axis=1)
    mand *= resto
    W *= (resto - mand)[:, None]
    W = np.hstack([W, mand[:, None], com])

    # se quedan los 4 pesos mayores y se normalizan
    orden = np.argsort(-W, axis=1)
    W[np.arange(n)[:, None], orden[:, 4:]] = 0.0
    W[W.sum(axis=1) == 0, 0] = 1.0
    W /= W.sum(axis=1, keepdims=True)
    print("  pesos: %d rayos tapados, %d vertices con mandibula, %d con comisuras" %
          (tapados, (W[:, B] > 0.05).sum(), (W[:, B + 1:].max(axis=1) > 0.05).sum()))
    return W, [P + h for h in DEFORMAN] + BOCA


def poner_pesos(ob, arm, W, nombres):
    for j, nom in enumerate(nombres):
        idx = np.nonzero(W[:, j] > 1e-4)[0]
        if len(idx) == 0:
            continue
        g = ob.vertex_groups.new(name=nom)
        for i in idx:
            g.add([int(i)], float(W[i, j]), 'REPLACE')
    md = ob.modifiers.new("Armature", 'ARMATURE')
    md.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()


# ---------------------------------------------------------------- prueba visual

def girar(arm, nombre, eje, grados):
    """gira un hueso alrededor de un eje del mundo (para las poses de prueba)"""
    b = arm.data.bones[nombre]
    R = b.matrix_local.to_quaternion()
    pb = arm.pose.bones[nombre]
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = R.inverted() @ Quaternion(eje, math.radians(grados)) @ R


def camara(nombre, pos, rot, orto):
    cd = bpy.data.cameras.new(nombre)
    cd.type = 'ORTHO'
    cd.ortho_scale = orto
    c = bpy.data.objects.new(nombre, cd)
    c.location = pos
    c.rotation_euler = rot
    bpy.context.scene.collection.objects.link(c)
    return c


def foto(carpeta, sufijo, h, cerca=False, color='TEXTURE'):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'FLAT'
    sc.display.shading.color_type = color
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.resolution_x, sc.render.resolution_y = (500, 500) if cerca else (600, 900)
    zc, orto = (h - 0.13, 0.36) if cerca else (h / 2, h * 1.25)
    for nom, pos, rot in (("frente", (0, -5, zc), (math.pi / 2, 0, 0)),
                          ("costado", (5, 0, zc), (math.pi / 2, 0, math.pi / 2))):
        sc.camera = camara("Cam_" + nom, pos, rot, orto)
        sc.render.filepath = os.path.join(os.path.abspath(carpeta), "_%s_%s_%s.jpg" % (NOMBRE, sufijo, nom))
        bpy.ops.render.render(write_still=True)


def foto_deformada(ob, carpeta, sufijo, h, cerca=False):
    """el render en segundo plano no aplica el esqueleto: se fotografia una copia ya deformada"""
    dg = bpy.context.evaluated_depsgraph_get()
    m = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    tmp = bpy.data.objects.new("pose_tmp", m)
    bpy.context.scene.collection.objects.link(tmp)
    ob.hide_render = True
    foto(carpeta, sufijo, h, cerca)
    ob.hide_render = False
    bpy.data.objects.remove(tmp)
    bpy.data.meshes.remove(m)


def ver_esqueleto(arm, ob, h, carpeta):
    """esferas rojas en cada articulacion sobre la malla semitransparente"""
    sc = bpy.context.scene
    rojo = bpy.data.materials.new("art")
    rojo.diffuse_color = (1, 0, 0, 1)
    bolas = []
    for b in arm.data.bones:
        if "Hand" in b.name and not b.name.endswith("Hand"):
            continue
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.018, location=b.head_local, segments=10, ring_count=6)
        o = bpy.context.active_object
        o.data.materials.append(rojo)
        bolas.append(o)
    sc.display.shading.show_xray = True
    sc.display.shading.xray_alpha = 0.35
    foto(carpeta, "esqueleto", h, color='MATERIAL')
    sc.display.shading.show_xray = False
    for o in bolas:
        bpy.data.objects.remove(o)


def probar(arm, ob, h, carpeta):
    """pose de caminata con brazos abajo y boca abierta, para revisar los pesos"""
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    for lado, sx in LADOS:
        b = arm.data.bones[P + lado + "Arm"]
        d = (b.tail_local - b.head_local).normalized()
        abajo = math.degrees(math.atan2(-d.z, abs(d.x)))
        girar(arm, P + lado + "Arm", (0, 1, 0), sx * (72 - abajo))
        girar(arm, P + lado + "UpLeg", (1, 0, 0), -25 * sx)
        girar(arm, P + lado + "Leg", (1, 0, 0), 35 if sx > 0 else 5)
    girar(arm, P + "Spine1", (0, 0, 1), 12)
    bpy.ops.object.mode_set(mode='OBJECT')
    foto_deformada(ob, carpeta, "pose", h)
    foto(carpeta, "cara", h, cerca=True)
    bpy.ops.object.mode_set(mode='POSE')
    girar(arm, "Mandibula", (1, 0, 0), 20)
    for nom, sx in (("ComisuraIzq", 1.0), ("ComisuraDer", -1.0)):
        arm.pose.bones[nom].location = (0, 0, 0)
    bpy.ops.object.mode_set(mode='OBJECT')
    foto_deformada(ob, carpeta, "boca", h, cerca=True)
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    bpy.ops.object.mode_set(mode='OBJECT')


# ---------------------------------------------------------------- principal

def main():
    print("Rig", NOMBRE)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(CARPETA, NOMBRE + "_limpio.blend"))
    for o in [o for o in bpy.data.objects if o.type == 'CAMERA']:
        bpy.data.objects.remove(o)
    ob = preparar_malla()
    c = Cuerpo(vertices(ob), arbol(ob))
    arm, alto0 = importar_esqueleto()

    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    for b in [b for b in eb if "Cloth" in b.name]:      # telas del zombi de Mixamo
        eb.remove(b)
    obj, manos, corte = objetivos_cuerpo(arm, c, alto0)
    ajustar(arm, obj)
    separar_piernas(ob, corte)
    c = Cuerpo(vertices(ob), arbol(ob))
    E = aristas(ob)
    cara = medir_cara(c, Color(ob, c.arb))
    giro = huesos_boca(arm, cara)
    W, nombres = calcular_pesos(arm, c, E, manos, cara, giro, lado_piernas(c.V, E, corte))
    bpy.ops.object.mode_set(mode='OBJECT')
    poner_pesos(ob, arm, W, nombres)

    if VISTA:
        os.makedirs(VISTA, exist_ok=True)
        ver_esqueleto(arm, ob, c.H, VISTA)
        probar(arm, ob, c.H, VISTA)

    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = arm
    ruta = os.path.join(CARPETA, NOMBRE + ".fbx")
    bpy.ops.export_scene.fbx(filepath=ruta, use_selection=True, object_types={'ARMATURE', 'MESH'},
                             add_leaf_bones=False, bake_anim=False, path_mode='COPY', embed_textures=True,
                             primary_bone_axis='Y', secondary_bone_axis='X', mesh_smooth_type='FACE')
    print("  %d huesos -> %s (%.1f MB)" % (len(arm.data.bones), ruta, os.path.getsize(ruta) / 1e6))


main()
