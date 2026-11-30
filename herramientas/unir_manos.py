# Difumina la union entre las manos modeladas y el brazo del escaneo: suaviza la forma alrededor del corte
# e iguala el color a los dos lados con un degrade. No toca la cara, la ropa ni el esqueleto.
# Se corre una sola vez sobre el FBX del avatar:
# blender --background --factory-startup --python herramientas/unir_manos.py

import bpy
import os
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

ANCHO_FORMA = 0.06     # franja que se suaviza a cada lado del corte (m)
ANCHO_COLOR = 0.14     # largo del degrade sobre el brazo del escaneo (m)
TAM = 1024


def suave(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ruido(P, escala, semilla):
    """ruido de valores en 3D, para que la piel no quede de un color plano"""
    r = np.random.RandomState(semilla).rand(4096)
    q = P / escala
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)
    total = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = ((i[:, 0] + dx) * 73 + (i[:, 1] + dy) * 179 + (i[:, 2] + dz) * 283) % 4096
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                total = total + r[h] * w
    return total - 0.5


def texeles(me, uv, caras, ancho, alto):
    """para cada pixel de la textura cubierto por las caras: su posicion 3D"""
    filas, columnas, puntos = [], [], []
    for t in me.loop_triangles:
        if t.polygon_index not in caras:
            continue
        q = np.array([uv[l].uv[:] for l in t.loops]) * (ancho, alto)
        p = np.array([me.vertices[v].co[:] for v in t.vertices])
        x0, y0 = np.floor(q.min(0) - 1).astype(int)
        x1, y1 = np.ceil(q.max(0) + 1).astype(int)
        xs, ys = np.meshgrid(np.arange(max(x0, 0), min(x1, ancho)), np.arange(max(y0, 0), min(y1, alto)))
        if xs.size == 0:
            continue
        a, b, c = q
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-9:
            continue
        px, py = xs + 0.5, ys + 0.5
        u = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / den
        v = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / den
        w = 1 - u - v
        dentro = (u > -0.08) & (v > -0.08) & (w > -0.08)
        filas.append(ys[dentro])
        columnas.append(xs[dentro])
        puntos.append(np.stack([u[dentro], v[dentro], w[dentro]], 1) @ p)
    return np.concatenate(filas), np.concatenate(columnas), np.concatenate(puntos)


def unir(nombre):
    carpeta = os.path.abspath("GemeloDigital/recursos/avatares/" + nombre)
    ruta = os.path.join(carpeta, nombre + ".fbx")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=ruta)
    ob = next(o for o in bpy.data.objects if o.type == 'MESH')
    me = ob.data
    i_piel = next(i for i, m in enumerate(me.materials) if m.name.startswith("Piel"))
    caras_mano = {p.index for p in me.polygons if p.material_index == i_piel}
    caras_cuerpo = {p.index for p in me.polygons} - caras_mano
    v_mano = sorted({v for i in caras_mano for v in me.polygons[i].vertices})
    V = np.array([v.co[:] for v in me.vertices])
    escala = np.linalg.norm(np.array(ob.matrix_world)[:3, 0])    # metros por unidad de la malla
    arbol_cuerpo = BVHTree.FromPolygons(V.tolist(), [list(me.polygons[i].vertices) for i in sorted(caras_cuerpo)])
    arbol_mano = BVHTree.FromPolygons(V.tolist(), [list(me.polygons[i].vertices) for i in sorted(caras_mano)])

    # distancia de cada vertice de la mano al brazo del escaneo (y al reves)
    d_mano = {}
    for i in v_mano:
        d_mano[i] = arbol_cuerpo.find_nearest(Vector(V[i]))[3] * escala
    d_cuerpo = np.full(len(V), 9.0)
    for i in range(len(V)):
        if i not in d_mano:
            d_cuerpo[i] = arbol_mano.find_nearest(Vector(V[i]))[3] * escala

    # 1. forma: la mano se pega a la superficie del brazo cerca del corte y luego se suaviza la franja
    W = V.copy()
    for i in v_mano:
        punto = arbol_cuerpo.find_nearest(Vector(V[i]))[0]
        k = 0.65 * (1 - suave(0.0, 0.03, d_mano[i]))
        W[i] = V[i] + (np.array(punto) - V[i]) * k
    peso = np.zeros(len(V))
    for i in v_mano:
        peso[i] = 1 - suave(0.015, ANCHO_FORMA, d_mano[i])
    cerca = d_cuerpo < ANCHO_FORMA
    peso[cerca] = 0.7 * (1 - suave(0.0, ANCHO_FORMA * 0.7, d_cuerpo[cerca]))
    aristas = np.array([e.vertices[:] for e in me.edges])
    for _ in range(14):
        suma, n = np.zeros_like(W), np.zeros(len(W))
        for a, b in ((0, 1), (1, 0)):
            np.add.at(suma, aristas[:, a], W[aristas[:, b]])
            np.add.at(n, aristas[:, a], 1)
        prom = suma / np.maximum(n, 1)[:, None]
        W += (prom - W) * (0.5 * peso)[:, None]
    for i, v in enumerate(me.vertices):
        v.co = W[i]
    me.update()
    me.calc_loop_triangles()

    # 2. color: tono de piel del brazo junto al corte, uno por lado
    mat_cuerpo = next(m for i, m in enumerate(me.materials) if i != i_piel)
    img = next(n.image for n in mat_cuerpo.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image)
    ancho, alto = img.size
    tex = np.array(img.pixels[:], np.float32).reshape(alto, ancho, 4)
    uv = me.uv_layers.active.data
    filas, cols, P = texeles(me, uv, caras_cuerpo, ancho, alto)
    kd = KDTree(len(v_mano))
    for i in v_mano:
        kd.insert(Vector(W[i]), i)
    kd.balance()
    minimo, maximo = W[v_mano].min(0) - ANCHO_COLOR / escala, W[v_mano].max(0) + ANCHO_COLOR / escala
    cand = np.nonzero(np.all((P > minimo) & (P < maximo), 1))[0]
    filas, cols, P = filas[cand], cols[cand], P[cand]
    dist = np.array([arbol_mano.find_nearest(Vector(p))[3] for p in P]) * escala
    # el degrade se mide a lo largo del antebrazo, dentro de un cilindro que sale del corte (no alcanza la ropa)
    recorrido = np.full(len(P), 9.0)
    for sg in (-1, 1):
        mano = W[[i for i in v_mano if W[i, 0] * sg > 0]]
        hombro = np.array([sg * 0.18 / escala, 0, W[:, 2].max() * 0.82])
        lejos = np.linalg.norm(mano - hombro, axis=1)
        inicio = mano[lejos <= np.percentile(lejos, 8)].mean(0)      # donde la mano empalma con el brazo
        eje = inicio - mano.mean(0)
        eje /= np.linalg.norm(eje)                                   # hacia el codo
        t = ((P - inicio) @ eje) * escala
        radio = np.linalg.norm((P - inicio) - np.outer((P - inicio) @ eje, eje), axis=1) * escala
        dentro = (t > -0.07) & (t < ANCHO_COLOR) & (radio < 0.062) & (P[:, 0] * sg > 0)
        recorrido[dentro] = np.maximum(t[dentro], 0)
    color = tex[filas, cols, :3]
    luz = color @ np.array([0.3, 0.59, 0.11])
    claro = suave(0.22, 0.32, luz) * (color[:, 0] >= color[:, 2] * 0.97)    # piel, aun lavada; no la manga oscura
    lado = P[:, 0] > 0
    tonos = {}
    for s in (False, True):
        zona = (lado == s) & (recorrido < 0.04) & (claro > 0.8)
        tonos[s] = np.median(color[zona], 0) if zona.sum() >= 80 else None
    validos = [t for t in tonos.values() if t is not None]
    mats = me.materials[i_piel].node_tree.nodes
    bsdf = next(n for n in mats if n.type == 'BSDF_PRINCIPLED')
    plano = np.array(bsdf.inputs["Base Color"].default_value[:3]) ** (1 / 2.2)
    base = np.mean(validos, 0) if validos else plano
    for s in tonos:
        tonos[s] = base if tonos[s] is None else tonos[s] * 0.85 + base * 0.15

    # el brazo del escaneo se va fundiendo con ese tono (solo la piel; la manga queda igual)
    objetivo = np.where(lado[:, None], tonos[True], tonos[False])
    grano = 1 + ruido(P * escala, 0.012, 1) * 0.10 + ruido(P * escala, 0.004, 2) * 0.06
    k = (1 - suave(0.01, ANCHO_COLOR, recorrido)) * claro
    tex[filas, cols, :3] = np.clip(color + (objetivo * grano[:, None] - color) * k[:, None], 0, 1)
    img.pixels.foreach_set(tex.ravel())
    img.filepath_raw = os.path.join(carpeta, nombre + "_textura.jpg")
    img.file_format = 'JPEG'
    img.save()
    # se vuelve a cargar del archivo: si no, el FBX se lleva adentro la textura de antes
    fresca = bpy.data.images.load(img.filepath_raw)
    fresca.name = img.name + "_unida"
    fresca.pack()
    for nodo_tex in mat_cuerpo.node_tree.nodes:
        if nodo_tex.type == 'TEX_IMAGE' and nodo_tex.image == img:
            nodo_tex.image = fresca

    # 3. la mano pasa a tener textura: el mismo tono y el mismo grano que el brazo
    bpy.context.view_layer.objects.active = ob
    for o in bpy.data.objects:
        o.select_set(o == ob)
    for p in me.polygons:
        p.select = p.index in caras_mano
        p.use_smooth = True
    for e in me.edges:
        e.select = False
    for v in me.vertices:
        v.select = False
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.01)
    bpy.ops.object.mode_set(mode='OBJECT')
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    filas, cols, P = texeles(me, uv, caras_mano, TAM, TAM)
    lado = P[:, 0] > 0
    c = np.where(lado[:, None], tonos[True], tonos[False])
    grano = 1 + ruido(P * escala, 0.012, 1) * 0.10 + ruido(P * escala, 0.004, 2) * 0.06
    c = c * grano[:, None]
    c[:, 0] *= 1 + np.clip(ruido(P * escala, 0.025, 3), 0, 1) * 0.10     # zonas un poco mas rosadas
    lienzo = np.ones((TAM, TAM, 4), np.float32)
    lienzo[:, :, :3] = base
    lienzo[filas, cols, :3] = np.clip(c, 0, 1)
    nueva = bpy.data.images.new(nombre + "_manos", TAM, TAM, alpha=True)
    nueva.pixels.foreach_set(lienzo.ravel())
    nueva.filepath_raw = os.path.join(carpeta, nombre + "_manos.jpg")
    nueva.file_format = 'JPEG'
    nueva.save()
    nueva = bpy.data.images.load(nueva.filepath_raw, check_existing=False)
    nueva.pack()
    nt = me.materials[i_piel].node_tree
    nodo = nt.nodes.new("ShaderNodeTexImage")
    nodo.image = nueva
    nt.links.new(nodo.outputs["Color"], bsdf.inputs["Base Color"])

    for o in bpy.data.objects:
        o.select_set(o.type in ('MESH', 'ARMATURE'))
    bpy.ops.export_scene.fbx(filepath=ruta, use_selection=True, object_types={'ARMATURE', 'MESH'},
                             add_leaf_bones=False, bake_anim=False, path_mode='COPY', embed_textures=True,
                             primary_bone_axis='Y', secondary_bone_axis='X', mesh_smooth_type='FACE')
    print("UNIDO %s: tono %s, %.0f %% del brazo repintado" % (nombre, np.round(base, 2), 100 * (k > 0.05).mean()))


for n in ("Alonso", "Sanguinetti", "Fernando", "Charlie"):
    unir(n)
