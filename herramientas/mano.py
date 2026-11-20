# Mano modelada para los avatares: el escaneo no capta bien los dedos (salen como bloques o puntas).
# Se arma con piezas simples (palma redondeada y una capsula por falange) y se unen con un remallado
# por voxeles. Medidas de una mano adulta de una persona de 1.70 m.
#
# Marco de la mano izquierda en T: x hacia los dedos, y hacia el menique (atras), z hacia el dorso
# (la palma mira hacia -z y el pulgar hacia -y, adelante). Es el mismo marco de la mano de Mixamo en T.

import math
import bmesh
import bpy
from mathutils import Vector, Matrix

# dedo: nombre en Mixamo, nudillo (x, y, z), largo de las 3 falanges, radio, abertura (grados)
DEDOS = [
    ("Index",  (0.088, -0.025,  0.000), (0.042, 0.024, 0.020), 0.0096, -4.0),
    ("Middle", (0.092, -0.007,  0.001), (0.046, 0.028, 0.021), 0.0099,  0.0),
    ("Ring",   (0.088,  0.011,  0.000), (0.043, 0.026, 0.020), 0.0093,  4.0),
    ("Pinky",  (0.079,  0.027, -0.002), (0.033, 0.019, 0.018), 0.0083,  9.0),
]
CURVA = (12.0, 20.0, 12.0)       # flexion relajada de cada falange hacia la palma
PULGAR = [(0.016, -0.022, -0.008), (0.75, -0.45, -0.40), (0.85, -0.30, -0.36), (0.92, -0.15, -0.30)]
PULGAR_LARGO = (0.036, 0.028, 0.024)
PULGAR_RADIO = (0.0130, 0.0112, 0.0102, 0.0090)


def articulaciones():
    """posiciones de cada articulacion en el marco de la mano (escala 1.70 m)"""
    J = {}
    for nom, base, largos, r, abre in DEDOS:
        a = math.radians(abre)
        d0 = Vector((math.cos(a), math.sin(a), 0))
        lat = Vector((-math.sin(a), math.cos(a), 0))
        p = Vector(base)
        puntos, giro = [p.copy()], 0.0
        for L, c in zip(largos, CURVA):
            giro += math.radians(c)
            d = d0 * math.cos(giro) + lat.cross(d0) * math.sin(giro)
            p = p + d * L
            puntos.append(p.copy())
        J[nom] = (puntos, r)
    p = Vector(PULGAR[0])
    puntos = [p.copy()]
    for d, L in zip(PULGAR[1:], PULGAR_LARGO):
        p = p + Vector(d).normalized() * L
        puntos.append(p.copy())
    J["Thumb"] = (puntos, PULGAR_RADIO)
    return J


def capsula(bm, a, b, ra, rb, seg=14, tapa=4):
    """cilindro de a a b con tapas semiesfericas; ra y rb son (radio lateral, radio de grosor)"""
    d = (b - a).normalized()
    u = Vector((0, 1, 0)) - d * d.y
    if u.length < 1e-4:
        u = Vector((1, 0, 0)) - d * d.x
    u.normalize()
    v = d.cross(u)
    anillos = []
    for k in range(tapa, 0, -1):                      # tapa de a
        f = math.radians(90.0 * k / tapa)
        anillos.append((a - d * math.sin(f) * (ra[0] + ra[1]) * 0.5, ra[0] * math.cos(f), ra[1] * math.cos(f)))
    anillos.append((a, ra[0], ra[1]))
    anillos.append((b, rb[0], rb[1]))
    for k in range(1, tapa + 1):                      # tapa de b
        f = math.radians(90.0 * k / tapa)
        anillos.append((b + d * math.sin(f) * (rb[0] + rb[1]) * 0.5, rb[0] * math.cos(f), rb[1] * math.cos(f)))
    vs = []
    for c, r1, r2 in anillos:
        ring = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            ring.append(bm.verts.new(c + u * math.cos(t) * max(r1, 1e-5) + v * math.sin(t) * max(r2, 1e-5)))
        vs.append(ring)
    for r0, r1 in zip(vs, vs[1:]):
        for i in range(seg):
            bm.faces.new((r0[i], r0[(i + 1) % seg], r1[(i + 1) % seg], r1[i]))
    bm.faces.new(list(reversed(vs[0])))
    bm.faces.new(vs[-1])


def anillo_eliptico(c, ancho, grueso, n=16):
    return [Vector((c[0], c[1] + 0.5 * ancho * math.cos(2 * math.pi * k / n), c[2] + 0.5 * grueso * math.sin(2 * math.pi * k / n)))
            for k in range(n)]


def palma(bm):
    """envolvente convexa entre la muneca (elipse angosta) y la linea de nudillos (mas ancha y plana);
    el remallado y el suavizado la redondean"""
    pts = anillo_eliptico((0.004, 0.0, -0.001), 0.056, 0.032)
    pts += anillo_eliptico((0.045, -0.002, -0.002), 0.074, 0.032)
    pts += anillo_eliptico((0.084, -0.001, -0.001), 0.076, 0.024)
    pts += [Vector((0.030, -0.034, -0.012)), Vector((0.020, -0.030, -0.016))]   # tenar
    vs = [bm.verts.new(p) for p in pts]
    bmesh.ops.convex_hull(bm, input=vs)


def construir(nombre, escala=1.0, muneca=(0.026, 0.019), antebrazo=None, voxel=0.0012, triangulos=1800):
    """Crea la mano izquierda en su marco (muneca en el origen). antebrazo = (largo, radio inicial) agrega
    un tramo de antebrazo hacia -x (para escaneos que perdieron la mano). Devuelve el objeto y las
    articulaciones (en el marco, ya escaladas)."""
    bm = bmesh.new()
    capsula(bm, Vector((-0.035, 0, 0.001)), Vector((0.012, 0, 0.001)),
            (muneca[0] * 0.88, muneca[1] * 0.88), muneca)
    if antebrazo:
        largo, r0 = antebrazo
        capsula(bm, Vector((-largo, 0, 0.001)), Vector((-0.02, 0, 0.001)), (r0, r0 * 0.85), muneca)
    palma(bm)
    J = articulaciones()
    pts, rs = J["Thumb"]
    capsula(bm, pts[0], pts[1], (rs[0] * 1.15, rs[0]), (rs[1], rs[1]))        # base del pulgar (tenar)
    for i in (1, 2):
        capsula(bm, pts[i], pts[i + 1], (rs[i], rs[i]), (rs[i + 1], rs[i + 1]))
    for nom, base, largos, r, abre in DEDOS:
        pts, r = J[nom]
        radios = (r, r * 0.93, r * 0.86, r * 0.78)
        capsula(bm, pts[0] - (pts[1] - pts[0]).normalized() * 0.012, pts[0], (r * 1.05, r), (r, r))
        for i in range(3):
            capsula(bm, pts[i], pts[i + 1], (radios[i], radios[i]), (radios[i + 1], radios[i + 1]))
    bmesh.ops.scale(bm, vec=(escala, escala, escala), verts=bm.verts)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    # union de todas las piezas en una sola superficie, suavizada
    me.remesh_voxel_size = voxel * escala
    me.remesh_voxel_adaptivity = 0.0
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.ops.object.voxel_remesh()
    md = ob.modifiers.new("suavizar", 'SMOOTH')
    md.factor = 0.8
    md.iterations = 14
    bpy.ops.object.modifier_apply(modifier=md.name)
    # el suavizado encoge un poco: se recupera inflando por la normal
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * 0.0004 * escala
    bm.to_mesh(me)
    bm.free()
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    md = ob.modifiers.new("reducir", 'DECIMATE')
    md.ratio = min(1.0, triangulos / max(tris, 1))
    bpy.ops.object.modifier_apply(modifier=md.name)
    me.shade_smooth()
    Jesc = {k: ([p * escala for p in pts], r) for k, (pts, r) in J.items()}
    return ob, Jesc


def colocar(ob, J, muneca, q, espejo):
    """lleva la mano de su marco al cuerpo: espejo para la derecha, giro q y muneca en su lugar"""
    S = Matrix.Diagonal((-1.0 if espejo else 1.0, 1.0, 1.0, 1.0))
    M = Matrix.Translation(muneca) @ q.to_matrix().to_4x4() @ S
    ob.data.transform(M)
    if espejo:
        ob.data.flip_normals()
    ob.data.update()
    return {k: ([M @ p for p in pts], r) for k, (pts, r) in J.items()}
