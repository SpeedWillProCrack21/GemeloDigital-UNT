# Estilo retro (low-poly de fines de los 90), parte 1 en Blender: malla lisa y con pocos poligonos a partir del
# modelo limpio del escaneo, UV nuevas y el color del escaneo horneado en una sola textura de 1024.
# blender --background --factory-startup --python herramientas/estilo_retro.py -- Alonso v1
# Entrada: recursos/avatares/<N>/<N>_modelo.blend (escaneo limpio, retopologia y manos de modelar_avatar.py)
# Salida:  recursos/escaneos/<N>/intentos/<v>/: <N>_retro.blend, <N>_horneado.png y <N>_malla.npz (para
#          retro_textura.py)

import bpy
import os
import sys
import numpy as np

args = sys.argv[sys.argv.index("--") + 1:]
NOMBRE, VERSION = args[0], args[1]
AVATAR = os.path.abspath(os.path.join("GemeloDigital", "recursos", "avatares", NOMBRE))
SALIDA = os.path.abspath(os.path.join("GemeloDigital", "recursos", "escaneos", NOMBRE, "intentos", VERSION))
TRIANGULOS = 10000      # objetivo de toda la malla
TEX = 1024
ESCALA_CABEZA = 3.0     # la cabeza ocupa mas lugar en la textura (ahi va la cara dibujada)


def grupo(ob, nombre, pesos):
    g = ob.vertex_groups.new(name=nombre)
    for i, w in enumerate(pesos):
        if w > 0:
            g.add([i], float(w), 'REPLACE')
    return g


def zonas(ob):
    """por vertice: si es de la cabeza, de las manos o de la boca (estas no se suavizan ni se reducen)"""
    me = ob.data
    V = np.array([v.co[:] for v in me.vertices])
    alto = V[:, 2].max()
    cabeza = V[:, 2] > alto - 0.30
    nombres = [m.name for m in me.materials]
    mano = np.zeros(len(V), bool)
    boca = np.zeros(len(V), bool)
    for p in me.polygons:
        n = nombres[p.material_index]
        if n == "Piel":
            mano[list(p.vertices)] = True
        elif n in ("Boca", "Dientes"):
            boca[list(p.vertices)] = True
    if "labio_inf" in ob.vertex_groups:
        gi = ob.vertex_groups["labio_inf"].index
        for v in me.vertices:
            if any(g.group == gi for g in v.groups):
                boca[v.index] = True
    # alrededor de la boca y la nariz tampoco (4 cm del centro de la boca)
    if boca.any():
        c = V[boca].mean(0)
        boca |= np.linalg.norm(V - c, axis=1) < 0.04
    return V, cabeza, mano, boca


def aplicar(ob, md):
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_apply(modifier=md.name)


def main():
    os.makedirs(SALIDA, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(AVATAR, NOMBRE + "_modelo.blend"))
    for o in [o for o in bpy.data.objects if o.type != 'MESH']:
        bpy.data.objects.remove(o)
    ob = bpy.data.objects[NOMBRE]
    # copia intacta con la textura del escaneo: de ahi se hornea el color
    fuente = ob.copy()
    fuente.data = ob.data.copy()
    fuente.name = "fuente"
    bpy.context.scene.collection.objects.link(fuente)
    t0 = sum(len(p.vertices) - 2 for p in ob.data.polygons)

    # 1. suavizado laplaciano fuerte (conserva el volumen): sin manos ni boca, la cara a la mitad
    V, cabeza, mano, boca = zonas(ob)
    peso = np.where(cabeza, 0.5, 1.0) * ~mano * ~boca
    grupo(ob, "suavizar", peso)
    md = ob.modifiers.new("suavizar", 'LAPLACIANSMOOTH')
    md.iterations = 12
    md.lambda_factor = 0.8
    md.use_volume_preserve = True
    md.use_normalized = True
    md.vertex_group = "suavizar"
    aplicar(ob, md)

    # 2. simplificar: el cuerpo se reduce entero, la cabeza poco y las manos y la boca nada
    for paso in range(3):
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        if tris <= TRIANGULOS * 1.05:
            break
        V, cabeza, mano, boca = zonas(ob)
        if "reducir" in ob.vertex_groups:
            ob.vertex_groups.remove(ob.vertex_groups["reducir"])
        grupo(ob, "reducir", np.where(cabeza, 0.4, np.where(mano, 0.6, 1.0)) * ~boca)
        md = ob.modifiers.new("reducir", 'DECIMATE')
        md.ratio = TRIANGULOS / tris
        md.vertex_group = "reducir"
        md.vertex_group_factor = 2.0
        aplicar(ob, md)
    for g in ("suavizar", "reducir"):
        if g in ob.vertex_groups:
            ob.vertex_groups.remove(ob.vertex_groups[g])
    ob.data.shade_smooth()
    t1 = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    print("malla: %d -> %d triangulos" % (t0, t1))

    # 3. UV nuevas: proyeccion inteligente, la cabeza agrandada antes de acomodar las islas
    me = ob.data
    for uv in list(me.uv_layers):
        me.uv_layers.remove(uv)
    me.uv_layers.new(name="retro")
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    V, cabeza, _, _ = zonas(ob)
    es_cabeza = [bool(cabeza[list(p.vertices)].all()) for p in me.polygons]
    # cabeza y cuerpo se despliegan por separado y despues se igualan las densidades (la cabeza x3)
    for parte in (True, False):
        for p, c in zip(me.polygons, es_cabeza):
            p.select = (c == parte)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)
        bpy.ops.object.mode_set(mode='OBJECT')
    uvd = me.uv_layers["retro"].data

    def densidad(parte):
        a3 = sum(p.area for p, c in zip(me.polygons, es_cabeza) if c == parte)
        a2 = 0.0
        for p, c in zip(me.polygons, es_cabeza):
            if c == parte:
                q = [uvd[l].uv for l in p.loop_indices]
                a2 += 0.5 * abs(sum(q[i].x * q[i - 1].y - q[i - 1].x * q[i].y for i in range(len(q))))
        return a2 / a3
    k = (ESCALA_CABEZA ** 2 * densidad(False) / densidad(True)) ** 0.5
    for p, c in zip(me.polygons, es_cabeza):
        if c:
            for l in p.loop_indices:
                uvd[l].uv = uvd[l].uv * k
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, margin=0.003)
    bpy.ops.object.mode_set(mode='OBJECT')

    # 4. una textura para piel, ropa y pelo; boca y dientes quedan con su color
    img = bpy.data.images.new(NOMBRE + "_retro", TEX, TEX)
    # materiales propios (la copia de la que se hornea sigue con los del escaneo)
    for i, m in enumerate(me.materials):
        nombre = m.name
        m.name = nombre + "_escaneo"
        me.materials[i] = m.copy()
        me.materials[i].name = nombre
    for m in me.materials:
        if m.name.split(".")[0] in ("Boca", "Dientes"):
            continue
        nt = m.node_tree
        for n in [n for n in nt.nodes if n.type == 'TEX_IMAGE']:
            nt.nodes.remove(n)
        nodo = nt.nodes.new("ShaderNodeTexImage")
        nodo.image = img
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        nt.links.new(nodo.outputs["Color"], bsdf.inputs["Base Color"])
        nt.nodes.active = nodo
    for m in me.materials:
        if m.name.split(".")[0] in ("Boca", "Dientes"):
            m.node_tree.nodes.active = m.node_tree.nodes.new("ShaderNodeTexImage")
            m.node_tree.nodes.active.image = bpy.data.images.new("sobra", 8, 8)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 1
    sc.render.bake.use_pass_direct = False
    sc.render.bake.use_pass_indirect = False
    sc.render.bake.use_selected_to_active = True
    sc.render.bake.cage_extrusion = 0.02
    sc.render.bake.max_ray_distance = 0.06
    sc.render.bake.margin = 8
    for o in sc.objects:
        o.select_set(o in (ob, fuente))
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'})
    img.filepath_raw = os.path.join(SALIDA, NOMBRE + "_horneado.png")
    img.file_format = 'PNG'
    img.save()
    bpy.data.objects.remove(fuente)
    for m in me.materials:
        if m.name.split(".")[0] in ("Boca", "Dientes"):
            m.node_tree.nodes.remove(m.node_tree.nodes.active)

    # 5. la malla para el paso en Python: vertices, normales, triangulos, UV y si es cabeza
    me.calc_loop_triangles()
    uvd = me.uv_layers["retro"].data
    V = np.array([v.co[:] for v in me.vertices])
    Nn = np.array([v.normal[:] for v in me.vertices])
    tris = np.array([t.vertices[:] for t in me.loop_triangles])
    uv = np.array([[uvd[l].uv[:] for l in t.loops] for t in me.loop_triangles])
    nombres = [m.name.split(".")[0] for m in me.materials]
    textura = np.array([nombres[t.material_index] not in ("Boca", "Dientes") for t in me.loop_triangles])
    np.savez_compressed(os.path.join(SALIDA, NOMBRE + "_malla.npz"), V=V, N=Nn, tris=tris, uv=uv, de_cara=textura)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(SALIDA, NOMBRE + "_retro.blend"))
    print("listo en", SALIDA)


main()
