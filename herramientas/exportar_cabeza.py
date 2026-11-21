# Saca de <N>_modelo.blend la malla de la cabeza para proyectar_cara.py: vertices (en metros, mundo), normales,
# triangulos con sus UV y cuales usan la textura de la cara. No cambia nada del modelo.
# blender --background --factory-startup --python herramientas/exportar_cabeza.py -- Alonso
# Salida: recursos/avatares/<N>/<N>_cabeza.npz

import bpy
import os
import sys
import numpy as np

NOMBRE = sys.argv[sys.argv.index("--") + 1]
CARPETA = os.path.abspath(os.path.join("GemeloDigital", "recursos", "avatares", NOMBRE))

bpy.ops.wm.open_mainfile(filepath=os.path.join(CARPETA, NOMBRE + "_modelo.blend"))
ob = bpy.data.objects[NOMBRE]
me = ob.data
me.calc_loop_triangles()
mw = ob.matrix_world
V = np.array([tuple(mw @ v.co) for v in me.vertices])
N = np.array([tuple((mw.to_3x3() @ v.normal).normalized()) for v in me.vertices])
uv = me.uv_layers.active.data
cara = [i for i, m in enumerate(me.materials) if m and m.name.startswith(NOMBRE + "_cara")][0]

tris, uvs, de_cara = [], [], []
for t in me.loop_triangles:
    if V[list(t.vertices), 2].max() < 1.25:      # solo de los hombros para arriba
        continue
    tris.append(tuple(t.vertices))
    uvs.append([tuple(uv[l].uv) for l in t.loops])
    de_cara.append(t.material_index == cara)

ruta = os.path.join(CARPETA, NOMBRE + "_cabeza.npz")
np.savez_compressed(ruta, V=V, N=N, tris=np.array(tris), uv=np.array(uvs), de_cara=np.array(de_cara))
print("cabeza: %d vertices, %d triangulos (%d de la cara) -> %s" % (len(V), len(tris), sum(de_cara), ruta))
