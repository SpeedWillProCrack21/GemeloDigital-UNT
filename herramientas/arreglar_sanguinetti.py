# Dos arreglos sobre el FBX de Sanguinetti (se corre una sola vez):
#  1. brazo izquierdo: el escaneo dejo un munon colgando bajo la manga y la mano modelada empezaba con una bola
#     sobre un antebrazo muy delgado. Se cortan los dos y se pone un antebrazo nuevo de la manga a la muneca.
#  2. la cara se ensancha un poco.
# blender --background --factory-startup --python herramientas/arreglar_sanguinetti.py

import bpy
import bmesh
import math
import os
import numpy as np
from mathutils import Vector

T_MANGA = 0.138      # metros desde el codo donde termina la manga
T_MANO = 0.262       # desde donde se conserva la mano modelada
ANCHO_CARA = 0.09    # cuanto se ensancha la cara (9 %)

carpeta = os.path.abspath("GemeloDigital/recursos/avatares/Sanguinetti")
ruta = os.path.join(carpeta, "Sanguinetti.fbx")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=ruta)
ob = next(o for o in bpy.data.objects if o.type == 'MESH')
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
me = ob.data
M = ob.matrix_world


def hueso(n):
    return M.inverted() @ (arm.matrix_world @ arm.data.bones["mixamorig:" + n].head_local)


codo, muneca = hueso("LeftForeArm"), hueso("LeftHand")
eje = (muneca - codo).normalized()
i_piel = next(i for i, m in enumerate(me.materials) if m.name.startswith("Piel"))
i_cuerpo = next(i for i in range(len(me.materials)) if i != i_piel)


def t_de(p):
    return (p - codo).dot(eje)


def en_brazo(p):
    return p.x > 0.45 and (p - codo - eje * t_de(p)).length < 0.13


# ---- 1. cortes
bm = bmesh.new()
bm.from_mesh(me)
uv = bm.loops.layers.uv.active
for mat, t, quitar_mas_alla in ((i_cuerpo, T_MANGA, True), (i_piel, T_MANO, False)):
    caras = [f for f in bm.faces if f.material_index == mat and all(en_brazo(v.co) for v in f.verts)]
    geo = caras + list({e for f in caras for e in f.edges}) + list({v for f in caras for v in f.verts})
    bmesh.ops.bisect_plane(bm, geom=geo, plane_co=codo + eje * t, plane_no=eje)
    fuera = [f for f in bm.faces if f.material_index == mat and all(en_brazo(v.co) for v in f.verts)
             and ((t_de(f.calc_center_median()) > t) == quitar_mas_alla)]
    bmesh.ops.delete(bm, geom=fuera, context='FACES')

# aro donde empieza la mano que se conserva
aro = [v for v in bm.verts if en_brazo(v.co) and abs(t_de(v.co) - T_MANO) < 1e-4
       and any(f.material_index == i_piel for f in v.link_faces)]
centro_mano = sum((v.co for v in aro), Vector()) / len(aro)
lat = eje.cross(Vector((0, 0, 1))).normalized()       # ancho de la muneca
alto = lat.cross(eje).normalized()                    # grosor
radio_lat = max(abs((v.co - centro_mano).dot(lat)) for v in aro)
radio_alto = max(abs((v.co - centro_mano).dot(alto)) for v in aro)
print("muneca: aro de %d vertices, %.1f x %.1f cm" % (len(aro), 200 * radio_lat, 200 * radio_alto))

# la tapa de la manga: se cierran los huecos del corte
borde = [e for e in bm.edges if e.is_boundary and all(en_brazo(v.co) and t_de(v.co) > 0.05 for v in e.verts)
         and e.link_faces and e.link_faces[0].material_index == i_cuerpo]
nuevas = bmesh.ops.holes_fill(bm, edges=borde, sides=0)["faces"]
for f in nuevas:
    f.material_index = i_cuerpo
    for l in f.loops:
        otra = next((o for o in l.vert.link_loops if o.face not in nuevas), None)
        if otra:
            l[uv].uv = otra[uv].uv

# ---- antebrazo nuevo: anillos elipticos desde dentro de la manga hasta dentro de la muneca
deforma = bm.verts.layers.deform.active
g_brazo = ob.vertex_groups["mixamorig:LeftForeArm"].index
g_mano = ob.vertex_groups["mixamorig:LeftHand"].index
antebrazo = len(me.materials)
LADOS, ANILLOS = 20, 14
inicio = codo + eje * 0.095
anillos = []
for k in range(ANILLOS + 1):
    s = k / ANILLOS
    t = 0.095 + (T_MANO + 0.012 - 0.095) * s
    llega = min(1.0, (t - 0.095) / (T_MANO - 0.095))
    suave = llega * llega * (3 - 2 * llega)
    c = inicio.lerp(centro_mano, llega) + eje * max(0.0, t - T_MANO)
    # grueso al salir de la manga y se afina hacia la muneca
    a = 0.037 + (radio_lat * 0.96 - 0.037) * suave
    b = 0.031 + (radio_alto * 0.96 - 0.031) * suave
    if t > T_MANO:
        a, b = a * 0.9, b * 0.9
    fila = []
    for j in range(LADOS):
        ang = 2 * math.pi * j / LADOS
        v = bm.verts.new(c + lat * (a * math.cos(ang)) + alto * (b * math.sin(ang)))
        w = min(1.0, max(0.0, (t - 0.215) / 0.06))
        if w < 1:
            v[deforma][g_brazo] = 1 - w
        if w > 0:
            v[deforma][g_mano] = w
        fila.append(v)
    anillos.append(fila)
for k in range(ANILLOS):
    for j in range(LADOS):
        j2 = (j + 1) % LADOS
        f = bm.faces.new((anillos[k][j], anillos[k][j2], anillos[k + 1][j2], anillos[k + 1][j]))
        f.material_index = antebrazo
        f.smooth = True
        for l, (u, vv) in zip(f.loops, ((j, k), (j + 1, k), (j + 1, k + 1), (j, k + 1))):
            l[uv].uv = (u / LADOS, vv / ANILLOS)
bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if f.material_index == antebrazo])
bm.to_mesh(me)
bm.free()


# ---- color del antebrazo (el de la mano) y piel suelta dentro de la manga pintada como la camisa
def imagen_de(mat):
    return next(n.image for n in me.materials[mat].node_tree.nodes if n.type == 'TEX_IMAGE' and n.image)


def pixeles(img):
    w, h = img.size
    return np.array(img.pixels[:], np.float32).reshape(h, w, 4)


me.calc_loop_triangles()
capa = me.uv_layers.active.data


def muestras(mat, filtro, margen=0.0):
    """pixeles de la textura cubiertos por los triangulos del material que cumplen el filtro (centro 3D)"""
    w, h = imagen_de(mat).size
    mascara = np.zeros((h, w), bool)
    for tri in me.loop_triangles:
        if tri.material_index != mat or not filtro(sum((me.vertices[v].co for v in tri.vertices), Vector()) / 3):
            continue
        q = np.array([capa[l].uv[:] for l in tri.loops]) * (w, h)
        x0, y0 = np.maximum(np.floor(q.min(0) - 1).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(q.max(0) + 1).astype(int), (w, h))
        if x1 > x0 and y1 > y0:
            xs, ys = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            a, b, c = q
            den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(den) < 1e-9:
                continue
            u = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
            v = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
            mascara[y0:y1, x0:x1] |= (u >= -margen) & (v >= -margen) & (1 - u - v >= -margen)
    return mascara


def guardar(img_pix, nombre, archivo):
    h, w = img_pix.shape[:2]
    n = bpy.data.images.new(nombre, w, h, alpha=True)
    n.pixels.foreach_set(img_pix.ravel())
    n.filepath_raw = os.path.join(carpeta, archivo)
    n.file_format = 'JPEG'
    n.save()
    n = bpy.data.images.load(n.filepath_raw, check_existing=False)    # para que el FBX lleve la nueva
    n.pack()
    return n


def poner(mat, img):
    for nodo in me.materials[mat].node_tree.nodes:
        if nodo.type == 'TEX_IMAGE':
            nodo.image = img


tex = pixeles(imagen_de(i_cuerpo))
# solo los pixeles de esa zona: los que tambien usa otra parte del cuerpo no se tocan
resto = muestras(i_cuerpo, lambda p: not (en_brazo(p) and t_de(p) > 0.03), 0.12)
zona = muestras(i_cuerpo, lambda p: en_brazo(p) and t_de(p) > 0.03, 0.12) & ~resto
luz = tex[:, :, :3] @ np.array([0.3, 0.59, 0.11], np.float32)
oscuro = np.median(tex[zona & (luz < 0.22), :3], 0)
claros = zona & (luz > 0.2)
sombra = np.clip(luz / max(float(np.median(luz[claros])), 0.1), 0.85, 1.15)
tex[claros, :3] = np.clip(oscuro[None, :] * sombra[claros][:, None], 0, 1)
poner(i_cuerpo, guardar(tex, "Sanguinetti_camisa", "Sanguinetti_textura.jpg"))

piel = pixeles(imagen_de(i_piel))
tono = np.median(piel[muestras(i_piel, lambda p: en_brazo(p) and t_de(p) < T_MANO + 0.05), :3], 0)
azar = np.random.RandomState(3)
grano = azar.rand(32, 32).astype(np.float32)
grano = np.kron(grano, np.ones((8, 8), np.float32))
for _ in range(6):
    grano = (grano + np.roll(grano, 3, 0) + np.roll(grano, 3, 1)) / 3
grano = 1 + (grano - grano.mean()) * 0.18 + (azar.rand(256, 256) - 0.5) * 0.05
lienzo = np.ones((256, 256, 4), np.float32)
lienzo[:, :, :3] = np.clip(tono[None, None, :] * grano[:, :, None], 0, 1)
nuevo_mat = me.materials[i_piel].copy()
nuevo_mat.name = "Antebrazo"
me.materials.append(nuevo_mat)
poner(antebrazo, guardar(lienzo, "Sanguinetti_antebrazo", "Sanguinetti_antebrazo.jpg"))
print("tono del antebrazo", np.round(tono, 2))


# ---- 2. cara un poco mas ancha: solo la cabeza, con transicion suave en el cuello
def paso(a, b, x):
    k = min(1.0, max(0.0, (x - a) / (b - a)))
    return k * k * (3 - 2 * k)


movidos = 0
for v in me.vertices:
    p = M @ v.co
    if abs(p.x) < 0.17 and p.z > 1.48:
        k = paso(1.48, 1.56, p.z) * paso(0.17, 0.13, abs(p.x))
        v.co.x *= 1 + ANCHO_CARA * k
        movidos += 1
print("cara: %d vertices ensanchados" % movidos)
me.update()

for o in bpy.data.objects:
    o.select_set(o.type in ('MESH', 'ARMATURE'))
bpy.ops.export_scene.fbx(filepath=ruta, use_selection=True, object_types={'ARMATURE', 'MESH'},
                         add_leaf_bones=False, bake_anim=False, path_mode='COPY', embed_textures=True,
                         primary_bone_axis='Y', secondary_bone_axis='X', mesh_smooth_type='FACE')
print("LISTO", ruta)
