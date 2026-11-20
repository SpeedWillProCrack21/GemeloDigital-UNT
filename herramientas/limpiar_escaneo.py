# Limpieza de un escaneo de KIRI Engine: piso y restos sueltos, giro al frente, pies en el suelo y altura real.
# Despues: huecos tapados, reduccion si pasa de 60 mil triangulos y textura a 2K con el color corregido.
# Se conservan malla y UV del escaneo.
# blender --background --factory-startup --python herramientas/limpiar_escaneo.py -- referencias/avatares.json Alonso salida_dir [--vista docs/img]

import bpy
import bmesh
import json
import math
import numpy as np
import os
import sys

args = sys.argv[sys.argv.index("--") + 1:]
CONFIG, NOMBRE, SALIDA = args[0], args[1], args[2]
VISTA = args[args.index("--vista") + 1] if "--vista" in args else None
SOLO_FORMA = "--solo-forma" in args     # para ajustar el giro sin esperar el horneado

cfg = json.load(open(CONFIG, encoding="utf-8"))
A = next(a for a in cfg["avatares"] if a["nombre"] == NOMBRE)
TRIANGULOS = 55000
TEXTURA = 2048


def limpiar_escena():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)


def importar(ruta):
    bpy.ops.wm.obj_import(filepath=os.path.abspath(ruta), forward_axis='NEGATIVE_Z', up_axis='Y')
    obs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    bpy.context.view_layer.objects.active = obs[0]
    for o in obs:
        o.select_set(True)
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return ob


def quitar_piso_y_restos(ob, corte):
    """recorta desde abajo y deja solo la pieza conectada mas grande (el cuerpo)"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    zs = [v.co.z for v in bm.verts]
    zmin, zmax = min(zs), max(zs)
    if corte > 0:
        # el piso del escaneo puede venir inclinado: en la franja de abajo se borran las caras casi
        # horizontales; asi los pies se despegan del piso y el piso queda como pieza suelta
        z_corte = zmin + corte * (zmax - zmin)
        bm.normal_update()
        piso = [f for f in bm.faces if f.calc_center_median().z < z_corte and abs(f.normal.z) > 0.8]
        bmesh.ops.delete(bm, geom=piso, context='FACES')
    # piezas conectadas: recorrido por vecinos desde cada vertice no visitado
    visto = set()
    mayor = []
    for v in bm.verts:
        if v.index in visto:
            continue
        pila, pieza = [v], []
        visto.add(v.index)
        while pila:
            u = pila.pop()
            pieza.append(u)
            for e in u.link_edges:
                w = e.other_vert(u)
                if w.index not in visto:
                    visto.add(w.index)
                    pila.append(w)
        if len(pieza) > len(mayor):
            mayor = pieza
    quedan = set(id(v) for v in mayor)
    sueltos = [v for v in bm.verts if id(v) not in quedan]
    bmesh.ops.delete(bm, geom=sueltos, context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()
    print("  restos quitados: %d vertices" % len(sueltos))


def orientar_y_escalar(ob, giro, altura):
    """gira en Z, pone los pies en z = 0, centra la cadera en el origen y lleva a la altura real"""
    ob.rotation_euler = (0, 0, math.radians(giro))
    bpy.ops.object.transform_apply(rotation=True)
    vs = [v.co for v in ob.data.vertices]
    zmin = min(v.z for v in vs)
    zmax = max(v.z for v in vs)
    h = zmax - zmin
    # la cadera: promedio de los vertices entre el 45 y el 55 % de la altura
    cad = [v for v in vs if zmin + 0.45 * h < v.z < zmin + 0.55 * h]
    cx = sum(v.x for v in cad) / len(cad)
    cy = sum(v.y for v in cad) / len(cad)
    s = altura / h
    for v in ob.data.vertices:
        v.co.x = (v.co.x - cx) * s
        v.co.y = (v.co.y - cy) * s
        v.co.z = (v.co.z - zmin) * s
    ob.data.update()
    print("  altura cruda %.3f -> %.2f m (escala %.3f)" % (h, altura, s))


def rellenar_huecos(ob):
    """tapa los huecos del escaneo (arriba de la cabeza, plantas de los pies); cada vertice de la tapa toma
    la UV que ya tenia en el borde, asi la tapa sale del color del pelo o del zapato"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uv = bm.loops.layers.uv.verify()
    borde = [e for e in bm.edges if e.is_boundary]
    viejas = set(bm.faces)
    bmesh.ops.holes_fill(bm, edges=borde, sides=0)
    nuevas = [f for f in bm.faces if f not in viejas]
    bmesh.ops.triangulate(bm, faces=[f for f in nuevas if len(f.verts) > 3])
    for f in bm.faces:
        if f in viejas:
            continue
        for l in f.loops:
            otro = next((m for m in l.vert.link_loops if m.face in viejas), None)
            if otro:
                l[uv].uv = otro[uv].uv
    bm.to_mesh(ob.data)
    bm.free()
    print("  huecos rellenados (%d aristas de borde)" % len(borde))


def reducir(ob, objetivo):
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    md = ob.modifiers.new("reducir", 'DECIMATE')
    md.ratio = min(1.0, objetivo / tris)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=md.name)
    print("  reducido a %d triangulos" % sum(len(p.vertices) - 2 for p in ob.data.polygons))


def desenfocar(a, r):
    """desenfoque gaussiano separable de una imagen (alto, ancho, canales)"""
    x = np.arange(-3 * r, 3 * r + 1)
    k = np.exp(-x * x / (2.0 * r * r))
    k /= k.sum()
    for eje in (0, 1):
        a = np.apply_along_axis(lambda f: np.convolve(f, k, mode='same'), eje, a)
    return a


def corregir_color(img):
    """El escaneo sale opaco: se estiran los niveles (igual en los tres canales, asi no cambia el tono),
    se levantan un poco las sombras, se sube la saturacion y se enfoca."""
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    rgb = px[:, :, :3].astype(np.float64)
    lum = rgb @ np.array([0.299, 0.587, 0.114])
    usado = lum > 0.03                                  # el fondo del atlas es negro
    lo, hi = np.percentile(lum[usado], (0.5, 99.7))
    rgb = np.clip((rgb - lo) / (hi - lo), 0, 1) ** 0.92
    gris = (rgb @ np.array([0.299, 0.587, 0.114]))[:, :, None]
    rgb = np.clip(gris + (rgb - gris) * 1.12, 0, 1)
    rgb = np.clip(rgb + 0.45 * (rgb - desenfocar(rgb, 1.2)), 0, 1)
    rgb[~usado] = 0
    px[:, :, :3] = rgb
    img.pixels.foreach_set(px.ravel())
    print("  color: niveles %.2f-%.2f, sombras levantadas, saturacion +12 %%, enfoque" % (lo, hi))


def textura_2k(ob, ruta):
    """la textura del escaneo, llevada a 2048 x 2048 si era mas grande y con el color corregido"""
    for m in ob.data.materials:
        for n in m.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                img = n.image
                if img.size[0] > TEXTURA:
                    img.scale(TEXTURA, TEXTURA)
                corregir_color(img)
                img.filepath_raw = ruta
                img.file_format = 'JPEG'
                img.save()
                print("  textura %dx%d -> %s" % (img.size[0], img.size[1], ruta))
                return


def camara(nombre, pos, rot, orto):
    cd = bpy.data.cameras.new(nombre)
    cd.type = 'ORTHO'
    cd.ortho_scale = orto
    c = bpy.data.objects.new(nombre, cd)
    c.location = pos
    c.rotation_euler = rot
    bpy.context.scene.collection.objects.link(c)
    return c


def vistas(ob, carpeta, sufijo):
    """frente (desde -Y), costado (desde +X) y espalda, en una sola imagen"""
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'FLAT'
    sc.display.shading.color_type = 'TEXTURE'
    sc.render.resolution_x, sc.render.resolution_y = 600, 900
    sc.render.image_settings.file_format = 'JPEG'
    h = A["altura"]
    rutas = []
    for nom, pos, rot in (("frente", (0, -5, h / 2), (math.pi / 2, 0, 0)),
                          ("costado", (5, 0, h / 2), (math.pi / 2, 0, math.pi / 2)),
                          ("espalda", (0, 5, h / 2), (math.pi / 2, 0, math.pi))):
        sc.camera = camara("Cam_" + nom, pos, rot, h * 1.15)
        ruta = os.path.join(os.path.abspath(carpeta), "_%s_%s_%s.jpg" % (NOMBRE, sufijo, nom))
        sc.render.filepath = ruta
        bpy.ops.render.render(write_still=True)
        rutas.append(ruta)
    return rutas


def main():
    limpiar_escena()
    print("Avatar", NOMBRE)
    ob = importar(A["obj"])
    ob.name = NOMBRE + "_escaneo"
    quitar_piso_y_restos(ob, A.get("corte_piso", 0.0))
    orientar_y_escalar(ob, A.get("giro", 0), A["altura"])
    print("  %d vertices, %d caras" % (len(ob.data.vertices), len(ob.data.polygons)))
    os.makedirs(SALIDA, exist_ok=True)
    if VISTA:
        os.makedirs(VISTA, exist_ok=True)
        vistas(ob, VISTA, "escaneo")
    if SOLO_FORMA:
        return

    # Un remallado por voxeles con UV automaticas partia la superficie en miles de islas y el color
    # re-horneado salia como ruido; por eso se conservan la malla y la UV de KIRI.
    rellenar_huecos(ob)
    if sum(len(p.vertices) - 2 for p in ob.data.polygons) > 60000:
        reducir(ob, TRIANGULOS)
    ob.name = NOMBRE
    textura_2k(ob, os.path.abspath(os.path.join(SALIDA, NOMBRE + "_color.jpg")))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.path.join(SALIDA, NOMBRE + "_limpio.blend")))
    if VISTA:
        vistas(ob, VISTA, "limpio")


main()
