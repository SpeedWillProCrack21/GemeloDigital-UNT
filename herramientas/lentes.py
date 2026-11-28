# Lentes del avatar, modelados a partir de <N>_lentes.json (lo escribe proyectar_foto.py con el contorno de los
# aros marcado en la foto de frente y llevado a 3D). Cada aro es un anillo con las esquinas redondeadas, el
# puente une los dos aros por arriba y las patillas van de la bisagra a la oreja y bajan un poco detras de ella.
# Lo usa rig_escaneo.py: la pieza va entera al hueso de la cabeza.

import bpy
import bmesh
import numpy as np
from mathutils import Vector

PUNTOS_ARO = 48


def redondear(pts, radio=0.011, pasos=8):
    """igual que en proyectar_foto.py: poligono cerrado con las esquinas redondeadas (curva de radio ~'radio' en cada esquina); los lados quedan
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


def repartir(p, n):
    """n puntos a igual distancia sobre el contorno cerrado p"""
    q = np.vstack([p, p[:1]])
    largo = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    s = np.linspace(0, largo[-1], n, endpoint=False)
    return np.stack([np.interp(s, largo, q[:, k]) for k in range(3)], 1)


def aro(bm, pts, ancho, fondo, radio=0.011):
    """anillo: contorno de afuera, el mismo achicado 'ancho' hacia adentro, y su copia 'fondo' hacia la cara"""
    ext = repartir(redondear(pts, radio), PUNTOS_ARO)
    centro = ext.mean(0)
    _, _, vt = np.linalg.svd(ext - centro)
    normal = vt[2] if vt[2][1] > 0 else -vt[2]          # hacia la cara (+y)
    tang = np.roll(ext, -1, axis=0) - np.roll(ext, 1, axis=0)
    adentro = np.cross(normal, tang)
    adentro /= np.linalg.norm(adentro, axis=1, keepdims=True)
    if ((centro - ext) * adentro).sum() < 0:
        adentro = -adentro
    inte = ext + adentro * ancho
    capas = [ext, inte, inte + normal * fondo, ext + normal * fondo]
    vs = [[bm.verts.new(Vector(p)) for p in c] for c in capas]
    for k in range(4):
        a, b = vs[k], vs[(k + 1) % 4]
        for i in range(PUNTOS_ARO):
            j = (i + 1) % PUNTOS_ARO
            bm.faces.new((a[i], a[j], b[j], b[i]))


def barra(bm, camino, alto, grueso):
    """seccion rectangular (alto x grueso) llevada por el camino, con las puntas cerradas"""
    c = [np.array(p, dtype=np.float64) for p in camino]
    anillos = []
    for i, p in enumerate(c):
        t = c[min(i + 1, len(c) - 1)] - c[max(i - 1, 0)]
        t /= np.linalg.norm(t)
        lado = np.cross(t, (0, 0, 1))
        if np.linalg.norm(lado) < 1e-6:
            lado = np.cross(t, (0, 1, 0))
        lado /= np.linalg.norm(lado)
        arriba = np.cross(lado, t)
        anillos.append([bm.verts.new(Vector(p + lado * sx * grueso / 2 + arriba * sz * alto / 2))
                        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    for a, b in zip(anillos, anillos[1:]):
        for k in range(4):
            bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    bm.faces.new(anillos[0][::-1])
    bm.faces.new(anillos[-1])


def construir(nombre, geo, material):
    """objeto con los lentes; geo es el contenido de <N>_lentes.json"""
    bm = bmesh.new()
    w, f = geo["ancho"], geo["fondo"]
    der, izq = np.array(geo["derecho"]), np.array(geo["izquierdo"])
    aro(bm, der, w, f, geo.get("radio", 0.011))
    aro(bm, izq, w, f, geo.get("radio", 0.011))
    # puente: de la esquina de adentro de un aro a la del otro, un poco arqueado
    a, b = der[1] + (0, f / 2, -w / 2), izq[0] + (0, f / 2, -w / 2)
    medio = 0.5 * (a + b) + (0, -0.001, 0.0015)
    barra(bm, [a, 0.5 * (a + medio), medio, 0.5 * (medio + b), b], w * 0.8, f)
    # patillas: de la bisagra hacia atras, por encima de la oreja, y bajan detras de ella
    if "patillas" in geo:          # camino ya calculado a 4 mm de la cabeza (proyectar_cara.py)
        for camino in geo["patillas"]:
            barra(bm, camino, w * 0.8, 0.003)
    for h, o, sx in [] if "patillas" in geo else ((geo["bisagras"][0], geo["orejas"][0], -1), (geo["bisagras"][1], geo["orejas"][1], 1)):
        h = np.array(h) + (0, f, 0)
        o = np.array(o)
        sobre = np.array([o[0] - sx * 0.006, o[1] + 0.006, o[2] + 0.004])
        atras = sobre + (-sx * 0.003, 0.022, -0.020)
        camino = [h + (sobre - h) * t for t in np.linspace(0, 1, 6)]
        camino += [sobre + (atras - sobre) * t + (0, 0, 0.004 * np.sin(np.pi * t)) for t in np.linspace(0.25, 1, 4)]
        barra(bm, camino, w * 0.8, 0.0025)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    ob = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob
