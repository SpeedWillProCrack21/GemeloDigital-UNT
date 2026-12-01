# Arma el archivo de Blender para presentar el modelado: el pabellon, el campus y los 4 avatares, con texturas.
# blender --background --factory-startup --python herramientas/armar_blend.py
# Salida: modelos_blender/GemeloDigital_UNT.blend (con las texturas empaquetadas)

import bpy
import os

R = os.path.abspath("GemeloDigital/recursos")
# material -> (textura, metros que cubre): los mismos valores que usa el motor (Escena.h)
ACABADOS = {
    "Pared": ("pared_diff.jpg", 2.0), "Zocalo": ("zocalo_diff.jpg", 2.0), "Puerta": ("madera_puerta_diff.jpg", 0.9),
    "Panel": ("madera_cabina_diff.jpg", 0.9), "Guardapolvo": ("granito_diff.jpg", 0.8), "Piso": ("piso_terrazo_diff.jpg", 0.8),
    "Ladrillo": ("ladrillo_diff.jpg", 1.2), "Mayolica": ("mayolica_diff.jpg", 1.2), "GranitoEscalera": ("granito_escalera_diff.jpg", 0.45),
    "Losetas": ("concreto_diff.jpg", 2.4), "ConcretoViejo": ("concreto_diff.jpg", 3.7), "Tierra": ("tierra_diff.jpg", 1.6),
    "Cesped": ("pasto_diff.jpg", 3.5), "Tronco": ("corteza_diff.jpg", 0.7),
}
CON_UV = {"Hojas": "hojas.png", "HojasFlor": "hojas_flor.png", "CartelEscuela": "cartel_escuela.jpg",
          "CartelBicentenario": "cartel_bicentenario.jpg", "CartelHorario": "cartel_horario.jpg"}


def coleccion(nombre, antes):
    c = bpy.data.collections.new(nombre)
    bpy.context.scene.collection.children.link(c)
    for o in set(bpy.data.objects) - antes:
        for v in list(o.users_collection):
            v.objects.unlink(o)
        c.objects.link(o)


def texturizar(m):
    nombre = m.name.split(".")[0]
    archivo, metros = ACABADOS.get(nombre, (CON_UV.get(nombre), None))
    if not archivo or not os.path.exists(os.path.join(R, "texturas", archivo)):
        return
    nt = m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf:
        return
    img = nt.nodes.new("ShaderNodeTexImage")
    img.image = bpy.data.images.load(os.path.join(R, "texturas", archivo), check_existing=True)
    if metros:                                  # proyeccion de caja en coordenadas del mundo, como en el motor
        geo, esc = nt.nodes.new("ShaderNodeNewGeometry"), nt.nodes.new("ShaderNodeMapping")
        esc.inputs["Scale"].default_value = (1 / metros,) * 3
        img.projection, img.projection_blend = 'BOX', 0.2
        nt.links.new(geo.outputs["Position"], esc.inputs["Vector"])
        nt.links.new(esc.outputs["Vector"], img.inputs["Vector"])
    nt.links.new(img.outputs["Color"], bsdf.inputs["Base Color"])
    if archivo.endswith(".png"):
        nt.links.new(img.outputs["Alpha"], bsdf.inputs["Alpha"])


bpy.ops.wm.read_factory_settings(use_empty=True)
antes = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=os.path.join(R, "pabellon", "pabellon.glb"))
coleccion("Pabellon", antes)
for m in list(bpy.data.materials):
    texturizar(m)

antes = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=os.path.join(R, "campus", "entorno.glb"))
coleccion("Campus_Entorno", antes)

for i, n in enumerate(("Alonso", "Sanguinetti", "Fernando", "Charlie")):
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(R, "avatares", n, n + ".fbx"))
    for o in set(bpy.data.objects) - antes:
        if o.parent is None:
            o.location = (-3.0 + i * 1.3, -9.0, -10.9)     # en el patio, uno al lado del otro
    coleccion("Avatar_" + n, antes)

sol = bpy.data.objects.new("Sol", bpy.data.lights.new("Sol", 'SUN'))
sol.data.energy, sol.rotation_euler = 3.0, (0.8, 0.2, 0.5)
bpy.context.scene.collection.objects.link(sol)
for area in (a for s in bpy.data.screens for a in s.areas if a.type == 'VIEW_3D'):
    area.spaces[0].shading.type = 'MATERIAL'
    area.spaces[0].clip_end = 2000
destino = os.path.abspath("modelos_blender")
os.makedirs(destino, exist_ok=True)
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(destino, "GemeloDigital_UNT.blend"), compress=True)
print("BLEND listo:", len(bpy.data.objects), "objetos")
