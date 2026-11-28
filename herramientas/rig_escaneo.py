# Rig de un avatar: el esqueleto de Mixamo se ajusta al cuerpo, los pesos se calculan aqui (distancia a
# cada hueso con prueba de visibilidad; las manos modeladas, a los huesos de los dedos) y se agregan huesos
# de boca para los visemas.
# blender --background --factory-startup --python herramientas/rig_escaneo.py -- referencias/avatares.json Alonso [--vista dir]
# Entrada: recursos/avatares/<Nombre>/<Nombre>_modelo.blend y _medidas.json (salen de modelar_avatar.py)
# Salida:  recursos/avatares/<Nombre>/<Nombre>.fbx con la textura adentro

import bpy
import bmesh
import json
import math
import os
import sys
import numpy as np
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from cuerpo import Cuerpo, Color, medir_cara, LADOS
import lentes
import visemas

args = sys.argv[sys.argv.index("--") + 1:]
CONFIG, NOMBRE = args[0], args[1]
VISTA = args[args.index("--vista") + 1] if "--vista" in args else None
# para probar un intento sin tocar recursos/avatares: otra textura de la cara, otros lentes y otro .fbx de salida
OTRA_CARA = os.path.abspath(args[args.index("--cara") + 1]) if "--cara" in args else None
OTROS_LENTES = os.path.abspath(args[args.index("--lentes") + 1]) if "--lentes" in args else None
OTRA_SALIDA = os.path.abspath(args[args.index("--salida") + 1]) if "--salida" in args else None
# estilo retro: otro modelo (.blend) y su textura, y las formas de la boca como blend shapes
OTRO_MODELO = os.path.abspath(args[args.index("--modelo") + 1]) if "--modelo" in args else None
OTRA_TEXTURA = os.path.abspath(args[args.index("--textura") + 1]) if "--textura" in args else None
VISEMAS = "--visemas" in args
# forma de la cara corregida desde la foto (forma_cara.py): posiciones nuevas de algunos vertices
OTRA_FORMA = os.path.abspath(args[args.index("--forma") + 1]) if "--forma" in args else None

cfg = json.load(open(CONFIG, encoding="utf-8"))
A = next(a for a in cfg["avatares"] if a["nombre"] == NOMBRE)
CARPETA = os.path.abspath(os.path.join("GemeloDigital", "recursos", "avatares", NOMBRE))
ESQUELETO = os.path.abspath(cfg["esqueleto"])
TRIANGULOS = 80000           # el modelo ya viene con su cantidad de caras; no se reduce
P = "mixamorig:"

# huesos que mueven el cuerpo; las manos modeladas van a la mano y a los dedos
DEFORMAN = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head"] + \
    [l + h for l, _ in LADOS for h in ("Shoulder", "Arm", "ForeArm", "Hand", "UpLeg", "Leg", "Foot", "ToeBase")]
BOCA = ["Mandibula", "ComisuraIzq", "ComisuraDer"]
DEDOS = ["Thumb", "Index", "Middle", "Ring", "Pinky"]
MANO = [l + "Hand" + d + str(k) for l, _ in LADOS for d in DEDOS for k in (1, 2, 3)]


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
    adentro = {i for i, m in enumerate(ob.data.materials) if m and m.name.split(".")[0] in ("Boca", "Dientes")}
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in adentro], context='FACES')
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
    # el eje de cada hueso de Mixamo no apunta exactamente al hueso siguiente (el cuello se inclina 18 grados
    # respecto de la linea cuello-cabeza): se conserva el eje original y solo cambia el largo
    for a, b in zip(cadena, cadena[1:]):
        eje = (eb[P + a].tail - eb[P + a].head).normalized()
        obj[a] = (J[a], J[a] + eje * (J[b] - J[a]).length)
    obj["HeadTop_End"] = (J["HeadTop_End"], J["HeadTop_End"] + Vector((0, 0, 0.08)))

    # brazos y manos: los midio modelar_avatar.py (la mano es modelada, sus articulaciones son conocidas)
    med = json.load(open(os.path.join(CARPETA, NOMBRE + "_medidas.json")))
    fuera = np.zeros(len(c.V), dtype=bool)
    manos = {}
    for lado, sx in LADOS:
        b = med["brazos"][lado]
        S, Ecodo, W = Vector(b["S"]), Vector(b["E"]), Vector(b["W"])
        dedos = {k: [Vector(p) for p in pts] for k, pts in b["dedos"].items()}
        cl = Vector((sx * abs(Z[lado + "Shoulder"].x), c.centro_y(tronco(Z[lado + "Shoulder"].z)), tronco(Z[lado + "Shoulder"].z)))
        obj[lado + "Shoulder"] = (cl, S)
        obj[lado + "Arm"] = (S, Ecodo)
        obj[lado + "ForeArm"] = (Ecodo, W)
        obj[lado + "Hand"] = (W, dedos["Middle"][0])
        for d in DEDOS:
            pts = dedos[d]
            for k in range(3):
                obj[lado + "Hand" + d + str(k + 1)] = (pts[k], pts[k + 1])
            obj[lado + "Hand" + d + "4"] = (pts[3], pts[3] + (pts[3] - pts[2]).normalized() * 0.01)
        manos[lado] = (W, dedos["Middle"][0], dedos)
        F = dedos["Middle"][3]
        rel = c.V - np.array(S)
        eje = np.array((F - S).normalized())
        p = rel @ eje
        fuera |= (c.V[:, 0] * sx > 0) & (p > 0.25 * (F - S).length) & (np.linalg.norm(rel - np.outer(p, eje), axis=1) < 0.1)
        print("  brazo %s: hombro (%.2f %.2f %.2f), muneca a %.2f m" % (lado, S.x, S.y, S.z, (W - S).length))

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
    x0 = cara.get("x0", 0.0)
    giro = Vector((x0, cara["yb"] + 0.085, cara["boca"] + 0.022))
    m = eb.new("Mandibula")
    m.head, m.tail = giro, Vector((x0, cara["ym"] + 0.01, cara["menton"]))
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


def calcular_pesos(arm, c, E, manos, cara, giro, pieza, en_mano, labio_inf, interior, dientes_inf):
    V = c.V
    eb = arm.data.edit_bones
    hd = lambda n: eb[P + n].head.copy()
    seg = {}
    for n in DEFORMAN:
        seg[n] = (hd(n), eb[P + n].tail.copy())
    seg["Hips"] = (Vector((0, hd("Hips").y, hd("LeftUpLeg").z - 0.04)), hd("Spine"))
    seg["Head"] = (hd("Head"), hd("HeadTop_End") - Vector((0, 0, 0.04)))
    for lado, _ in LADOS:
        seg[lado + "Hand"] = manos[lado][:2]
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
        # si los rayos dejaron solo un hueso lejano (tela suelta de una manga ancha), mandan los cercanos
        j = int(np.argmax(W[i]))
        if W[i].sum() == 0 or D[i, j] > 2.0 * D[i, cand[i, 0]] + 0.05:
            W[i] = 0.0
            for j in cand[i, :2]:
                if np.isfinite(D[i, j]):
                    W[i, j] = 1.0 / (D[i, j] + 0.01) ** 4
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
    # la cara (del menton para arriba, delante de la articulacion de la mandibula) es solo de la cabeza:
    # si comparte peso con el cuello, al girar la cabeza en la animacion la parte de abajo se tuerce
    cara_v = (z > menton - 0.005) & (y < giro.y + 0.01) & (np.abs(x) < 0.09)
    iH = DEFORMAN.index("Head")
    for nom in ("Neck", "Spine2", "Spine1", "LeftShoulder", "RightShoulder"):
        j = DEFORMAN.index(nom)
        W[cara_v, iH] += W[cara_v, j]
        W[cara_v, j] = 0.0
    # entre las comisuras la boca esta cortada: el borde de abajo es todo de la mandibula y el de arriba nada;
    # hacia los costados la transicion vuelve a ser suave
    x0 = cara.get("x0", 0.0)
    w = 0.5 * (cara["comisuras"][0] - cara["comisuras"][1])
    nitido = ((z < boca - 0.0002) | labio_inf).astype(float)
    blando = suave(boca + 0.002, boca - 0.010, z)
    t = suave(w, w + 0.012, np.abs(x - x0))
    # cerca de los labios la mandibula tira cada vez menos hacia las comisuras: la boca abre en forma de lente,
    # cerrada en las puntas como una boca de verdad, y la piel de la comisura no se estira en un triangulo
    lente = 1.0 - 0.95 * np.clip(np.abs(x - x0) / w, 0, 1) ** 1.6 * suave(boca - 0.014, boca, z)
    nitido = nitido * lente
    mand = ((1 - t) * nitido + t * blando) * suave(giro.y + 0.01, giro.y - 0.02, y) \
        * suave(menton - 0.045, menton - 0.012, z) * suave(0.068, 0.048, np.abs(x - x0)) * (z > menton - 0.06)
    com = np.zeros((n, 2))
    for k, cx in enumerate(cara["comisuras"]):
        p = np.array((cx, yb + 0.012, boca))
        com[:, k] = np.clip(1 - np.linalg.norm(V - p, axis=1) / 0.022, 0, 1) ** 2 * 0.8 * (y < yb + 0.03)
    resto = 1.0 - com.sum(axis=1)
    mand *= resto
    W *= (resto - mand)[:, None]
    W = np.hstack([W, mand[:, None], com, np.zeros((n, len(MANO)))])
    # interior de la boca: la mitad de abajo y los dientes de abajo van con la mandibula, el resto con la cabeza
    W[interior] = 0.0
    abajo = interior & ((z < boca - 0.004) | dientes_inf)
    W[interior & ~abajo, iH] = 1.0
    W[abajo, B] = 1.0

    # manos modeladas: solo antebrazo, mano y falanges de su lado, por distancia (sin prueba de rayos)
    idx = np.nonzero(en_mano)[0]
    for lado, sx in LADOS:
        lv = idx[V[idx, 0] * sx > 0]
        W[lv] = 0.0
        cols, segs = [DEFORMAN.index(lado + "ForeArm"), DEFORMAN.index(lado + "Hand")], [seg[lado + "ForeArm"], seg[lado + "Hand"]]
        dedos = manos[lado][2]
        for d in DEDOS:
            for k in range(3):
                cols.append(B + 3 + MANO.index(lado + "Hand" + d + str(k + 1)))
                segs.append((dedos[d][k], dedos[d][k + 1]))
        Dm = np.stack([segmento(V[lv], *sg)[0] for sg in segs], axis=1)
        Wm = 1.0 / (Dm + 0.003) ** 4
        for a, col in enumerate(cols):
            W[lv, col] = Wm[:, a]

    # se quedan los 4 pesos mayores y se normalizan
    orden = np.argsort(-W, axis=1)
    W[np.arange(n)[:, None], orden[:, 4:]] = 0.0
    W[W.sum(axis=1) == 0, 0] = 1.0
    W /= W.sum(axis=1, keepdims=True)
    print("  pesos: %d rayos tapados, %d vertices con mandibula, %d con comisuras" %
          (tapados, (W[:, B] > 0.05).sum(), (W[:, B + 1:B + 3].max(axis=1) > 0.05).sum()))
    return W, [P + h for h in DEFORMAN] + BOCA + [P + h for h in MANO]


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


def poner_lentes(ob, arm):
    """si el integrante usa lentes (<N>_lentes.json) se modelan como objeto aparte, pesados enteros al hueso de la
    cabeza (la malla del avatar no cambia)"""
    ruta = OTROS_LENTES or os.path.join(CARPETA, NOMBRE + "_lentes.json")
    if not os.path.exists(ruta):
        return
    geo = json.load(open(ruta))
    mat = bpy.data.materials.new("Lentes")
    lin = tuple(float(x) ** 2.2 for x in geo["color"])
    mat.diffuse_color = lin + (1.0,)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs["Base Color"].default_value = lin + (1.0,)
    bsdf.inputs["Roughness"].default_value = 0.3
    lo = lentes.construir("Lentes", geo, mat)
    cabeza = next(g.name for g in ob.vertex_groups if g.name.split(":")[-1] == "Head")
    lo.vertex_groups.new(name=cabeza).add([v.index for v in lo.data.vertices], 1.0, 'REPLACE')
    print("  lentes: %d triangulos" % sum(len(f.vertices) - 2 for f in lo.data.polygons))
    md = lo.modifiers.new("Armature", 'ARMATURE')
    md.object = arm
    lo.parent = arm
    lo.matrix_parent_inverse = arm.matrix_world.inverted()
    return lo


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
    girar(arm, "Mandibula", (1, 0, 0), 12)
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
    bpy.ops.wm.open_mainfile(filepath=OTRO_MODELO or os.path.join(CARPETA, NOMBRE + "_modelo.blend"))
    if OTRA_FORMA:
        f = np.load(OTRA_FORMA)
        me = bpy.data.objects[NOMBRE].data
        for i, p in zip(f["indices"], f["posiciones"]):
            me.vertices[int(i)].co = Vector(p)
        me.update()
        print("  forma de la cara: %d vertices de %s" % (len(f["indices"]), os.path.basename(OTRA_FORMA)))
    if OTRA_TEXTURA:
        for img in bpy.data.images:
            if img.filepath and img.filepath.endswith("_horneado.png"):
                img.filepath = OTRA_TEXTURA
                img.reload()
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
    med = json.load(open(os.path.join(CARPETA, NOMBRE + "_medidas.json")))
    cara = med["cara"] if "cara" in med else medir_cara(c, Color(ob, c.arb))
    giro = huesos_boca(arm, cara)
    nombre_mat = [m.name.split(".")[0] if m else "" for m in ob.data.materials]
    en_mano = np.zeros(len(c.V), dtype=bool)
    interior = np.zeros(len(c.V), dtype=bool)
    for pol in ob.data.polygons:
        if nombre_mat[pol.material_index] == "Piel":
            en_mano[list(pol.vertices)] = True
        elif nombre_mat[pol.material_index] in ("Boca", "Dientes"):
            interior[list(pol.vertices)] = True

    def grupo(nom):
        m = np.zeros(len(c.V), dtype=bool)
        if nom in ob.vertex_groups:
            gi = ob.vertex_groups[nom].index
            for v in ob.data.vertices:
                if any(g.group == gi for g in v.groups):
                    m[v.index] = True
            ob.vertex_groups.remove(ob.vertex_groups[nom])
        return m
    labio_inf, dientes_inf = grupo("labio_inf"), grupo("dientes_inf")
    W, nombres = calcular_pesos(arm, c, E, manos, cara, giro, lado_piernas(c.V, E, corte), en_mano, labio_inf, interior, dientes_inf)
    bpy.ops.object.mode_set(mode='OBJECT')
    poner_pesos(ob, arm, W, nombres)
    lo = poner_lentes(ob, arm)
    if VISEMAS:
        visemas.poner_visemas(ob, cara)
    if OTRA_CARA:
        for img in bpy.data.images:
            if img.filepath and os.path.basename(img.filepath) == NOMBRE + "_cara.jpg":
                img.filepath = OTRA_CARA
                img.reload()

    if VISTA:
        os.makedirs(VISTA, exist_ok=True)
        ver_esqueleto(arm, ob, c.H, VISTA)
        probar(arm, ob, c.H, VISTA)

    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    ob.select_set(True)
    if lo:
        lo.select_set(True)
    bpy.context.view_layer.objects.active = arm
    ruta = OTRA_SALIDA or os.path.join(CARPETA, NOMBRE + ".fbx")
    bpy.ops.export_scene.fbx(filepath=ruta, use_selection=True, object_types={'ARMATURE', 'MESH'},
                             add_leaf_bones=False, bake_anim=False, path_mode='COPY', embed_textures=True,
                             primary_bone_axis='Y', secondary_bone_axis='X', mesh_smooth_type='FACE')
    print("  %d huesos -> %s (%.1f MB)" % (len(arm.data.bones), ruta, os.path.getsize(ruta) / 1e6))


main()
