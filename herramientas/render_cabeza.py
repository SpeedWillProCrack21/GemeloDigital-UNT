# Render de la cabeza de un avatar desde tres vistas (frente, 45 grados a su izquierda y 45 a su derecha), fondo
# negro y luz pareja, en una sola tira. Sirve para ver la cara antes y despues de cada cambio.
# blender --background --factory-startup --python herramientas/render_cabeza.py -- Alonso [modelo.fbx] [salida.png]
# Por defecto toma recursos/avatares/<N>/<N>.fbx y deja recursos/escaneos/<N>/intentos/diagnostico_<N>.png

import bpy
import json
import math
import os
import sys
import numpy as np
from mathutils import Vector

LADO = 600          # pixeles de cada vista
DISTANCIA = 0.75    # metros de la camara al centro de la cabeza

todo = sys.argv[sys.argv.index("--") + 1:]
# opciones: --angulos 0,45,90 (90 = perfil), --cuerpo (cuerpo entero), --forma A (blend shape de la boca al 100 %)
ANGULOS = [float(a) for a in todo[todo.index("--angulos") + 1].split(",")] if "--angulos" in todo else [0, 45, -45]
CUERPO = "--cuerpo" in todo
FORMA = todo[todo.index("--forma") + 1] if "--forma" in todo else None
JUEGO = "--juego" in todo      # luz de juego: principal calida, relleno azulado, luz de borde y brillo en la piel
arg = [a for i, a in enumerate(todo) if not a.startswith("--") and not (i > 0 and todo[i - 1] in ("--angulos", "--forma"))]
N = arg[0]
base = os.path.abspath("GemeloDigital/recursos")
fbx = os.path.abspath(arg[1]) if len(arg) > 1 else os.path.join(base, "avatares", N, N + ".fbx")
salida = os.path.abspath(arg[2]) if len(arg) > 2 else os.path.join(base, "escaneos", N, "intentos", "diagnostico_%s.png" % N)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx)
cara = json.load(open(os.path.join(base, "avatares", N, N + "_medidas.json")))["cara"]
centro = Vector((cara["x0"], cara["yb"] + 0.09, cara["boca"] + 0.06))
if CUERPO:
    centro = Vector((0, 0, 0.88))
    DISTANCIA = 5.2
# al importar el FBX los blend shapes quedan al 100 %: se ponen en 0 salvo el pedido
for o in bpy.data.objects:
    if o.type == 'MESH' and o.data.shape_keys:
        for k in o.data.shape_keys.key_blocks[1:]:
            k.value = 1.0 if k.name == FORMA else 0.0

sc = bpy.context.scene
sc.render.engine = 'BLENDER_WORKBENCH'
sc.display.shading.color_type = 'TEXTURE'
sc.display.shading.light = 'STUDIO'
sc.display.shading.show_specular_highlight = False
sc.world = bpy.data.worlds.new("fondo")
sc.world.color = (0, 0, 0)
sc.render.resolution_x = sc.render.resolution_y = LADO
sc.render.image_settings.file_format = 'PNG'
sc.view_settings.view_transform = 'Standard'
if JUEGO:
    for motor in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            sc.render.engine = motor
            break
        except TypeError:
            pass
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.06, 0.09, 1)
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    for o in bpy.data.objects:
        if o.type != 'MESH':
            continue
        for m in o.data.materials:
            b = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if m and m.use_nodes else None
            if b:
                b.inputs["Roughness"].default_value = 0.15 if "Lentes" in m.name else 0.55
                b.inputs["Specular IOR Level"].default_value = 0.35
    for nombre, pos, color, fuerza in (("principal", (-1.2, -2.0, 2.4), (1.0, 0.93, 0.85), 55),
                                       ("relleno", (1.8, -1.6, 1.4), (0.75, 0.82, 1.0), 18),
                                       ("borde", (0.6, 2.2, 2.2), (1.0, 1.0, 1.0), 70)):
        ld = bpy.data.lights.new(nombre, 'AREA')
        ld.size, ld.color, ld.energy = 1.5, color, fuerza
        lo = bpy.data.objects.new(nombre, ld)
        lo.location = Vector(pos) + Vector((0, 0, centro.z - 1.4))
        lo.rotation_euler = (Vector((0, 0, centro.z)) - lo.location).to_track_quat('-Z', 'Y').to_euler()
        sc.collection.objects.link(lo)

# el avatar mira hacia -y; su izquierda es +x
vistas = []
for ang in ANGULOS:
    nombre = "v%d" % len(vistas)
    a = math.radians(ang)
    pos = centro + Vector((math.sin(a), -math.cos(a), 0)) * DISTANCIA
    cd = bpy.data.cameras.new(nombre)
    cd.lens = 85
    cam = bpy.data.objects.new(nombre, cd)
    cam.location = pos
    cam.rotation_euler = (centro - pos).to_track_quat('-Z', 'Y').to_euler()
    sc.collection.objects.link(cam)
    sc.camera = cam
    archivo = salida[:-4] + "_" + nombre + ".png"
    sc.render.filepath = archivo
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(archivo)
    vistas.append(np.array(img.pixels[:]).reshape(LADO, LADO, 4))
    bpy.data.images.remove(img)
    os.remove(archivo)

tira = np.concatenate(vistas, axis=1)
img = bpy.data.images.new("tira", len(vistas) * LADO, LADO, alpha=True)
img.pixels[:] = tira.ravel()
img.filepath_raw = salida
img.file_format = 'PNG'
img.save()
print("vistas guardadas en", salida)
