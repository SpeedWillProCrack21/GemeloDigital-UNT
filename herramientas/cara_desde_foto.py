# Primera parte de la cara desde fotos: en Blender se saca, para cada pixel de la textura de la cabeza, su
# posicion y su normal en el modelo, y la posicion 3D de los puntos marcados a mano (referencias/cara_<N>.json):
# los de la cara con un rayo desde adelante; los de las orejas con un rayo desde el costado.
# blender --background --factory-startup --python herramientas/cara_desde_foto.py -- Alonso
# Salida: recursos/avatares/<N>/<N>_mapas.npz (no se sube; lo usa proyectar_foto.py)

import bpy
import bmesh
import json
import os
import sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

NOMBRE = sys.argv[sys.argv.index("--") + 1]
CARPETA = os.path.abspath(os.path.join("GemeloDigital", "recursos", "avatares", NOMBRE))
TEX = 2048


def hornear_mapa(ob, tipo, mat_cara):
    """posicion o normal de cada pixel de la textura de la cabeza (horneado sobre la propia malla)"""
    img = bpy.data.images.new("mapa_" + tipo, TEX, TEX, float_buffer=True)
    otras = bpy.data.images.new("sobra", 8, 8, float_buffer=True)
    for m in ob.data.materials:
        nt = m.node_tree
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = img if m == mat_cara else otras
        nt.nodes.active = n
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 1
    sc.render.bake.normal_space = 'OBJECT'
    bpy.ops.object.bake(type=tipo, margin=4, use_selected_to_active=False)
    px = np.empty(TEX * TEX * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    for m in ob.data.materials:
        m.node_tree.nodes.remove(m.node_tree.nodes.active)
    return px.reshape(TEX, TEX, 4)


def main():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(CARPETA, NOMBRE + "_modelo.blend"))
    ob = bpy.data.objects[NOMBRE]
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    mat_cara = next(m for m in ob.data.materials if m.name.startswith(NOMBRE + "_cara"))
    pos = hornear_mapa(ob, 'POSITION', mat_cara)
    nor = hornear_mapa(ob, 'NORMAL', mat_cara)

    datos = json.load(open(os.path.join("referencias", "cara_%s.json" % NOMBRE), encoding="utf-8"))
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    arb = BVHTree.FromBMesh(bm)
    nombres, p3 = [], []
    for nom, v in datos["modelo"].items():
        if isinstance(v, dict):
            sx = v["lado"]
            y, z = v["yz"]
            hit = arb.ray_cast(Vector((sx * 1.0, y, z)), Vector((-sx, 0, 0)), 2.0)
        else:
            x, z = v
            hit = arb.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
        nombres.append(nom)
        p3.append(list(hit[0]))
    np.savez_compressed(os.path.join(CARPETA, NOMBRE + "_mapas.npz"), pos=pos[:, :, :3], nor=nor[:, :, :3],
                        nombres=np.array(nombres), puntos3d=np.array(p3))
    print("mapas de la cabeza y %d puntos 3D -> %s_mapas.npz" % (len(p3), NOMBRE))


main()
