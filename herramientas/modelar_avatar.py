# Modelo limpio de un avatar a partir de su escaneo: retopologia, manos modeladas, UV nuevas y la textura
# del escaneo pasada a la malla nueva (horneado).
# blender --background --factory-startup --python herramientas/modelar_avatar.py -- referencias/avatares.json Alonso [--vista dir]
# Entrada: recursos/avatares/<N>/<N>_limpio.blend (sale de limpiar_escaneo.py)
# Salida:  <N>_modelo.blend, <N>_textura.jpg y <N>_medidas.json (los usa rig_escaneo.py)

import bpy
import bmesh
import json
import math
import os
import sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from cuerpo import Cuerpo, Color, LADOS, HOMBRO_MIXAMO, cadera, medir_brazo, radio_brazo, medir_cara
import mano

args = sys.argv[sys.argv.index("--") + 1:]
CONFIG, NOMBRE = args[0], args[1]
VISTA = args[args.index("--vista") + 1] if "--vista" in args else None
cfg = json.load(open(CONFIG, encoding="utf-8"))
A = next(a for a in cfg["avatares"] if a["nombre"] == NOMBRE)
CARPETA = os.path.abspath(os.path.join("GemeloDigital", "recursos", "avatares", NOMBRE))
CARAS = 10000          # cuadrilateros de la retopologia (25 agentes deben pasar los 100 fps)
TEX = 2048             # una textura para el cuerpo y otra para la cabeza


def vertices(ob):
    n = len(ob.data.vertices)
    V = np.empty(n * 3)
    ob.data.vertices.foreach_get("co", V)
    return V.reshape(n, 3)


def arbol(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    t = BVHTree.FromBMesh(bm)
    bm.free()
    return t


def activo(ob):
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def aplicar(ob, tipo, **props):
    activo(ob)
    md = ob.modifiers.new(tipo.lower(), tipo)
    for k, v in props.items():
        setattr(md, k, v)
    bpy.ops.object.modifier_apply(modifier=md.name)


def caras(ob):
    return len(ob.data.polygons)


def normales_afuera(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


# ---------------------------------------------------------------- limpieza de la fuente

def recortar_manos(ob, c, brazos):
    """borra la mano escaneada desde un poco antes de la muneca: se recorre la malla desde la punta de los
    dedos solo por vertices que estan pasado el corte (asi no se toca el muslo que esta al lado)"""
    V = c.V
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    borrar = set()
    for lado, sx in LADOS:
        b = brazos[lado]
        W, d, F = np.array(b["W"]), np.array(b["d"]), np.array(b["F"])
        tc = b["tcorte"]
        dentro = ((V - W) @ d > tc) & (V[:, 0] * sx > 0.05)
        ini = int(np.argmin(np.linalg.norm(V - F, axis=1)))
        pila, visto = [ini], {ini}
        while pila:
            v = bm.verts[pila.pop()]
            for e in v.link_edges:
                w = e.other_vert(v).index
                if w not in visto and dentro[w]:
                    visto.add(w)
                    pila.append(w)
        borrar |= visto
        print("  mano %s escaneada: %d vertices borrados" % (lado, len(visto)))
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in borrar], context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()


def borrar_membranas(ob, corte):
    """Debajo de la entrepierna el escaneo deja telas sueltas entre las piernas. Una cara de un volumen
    solido tiene, hacia adentro, el otro lado del volumen (un rayo que choca por detras). Las telas no."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    arb = BVHTree.FromBMesh(bm)
    malas = []
    for f in bm.faces:
        p = f.calc_center_median()
        if p.z >= corte or abs(p.x) > 0.15:
            continue
        solido = False
        for d in (-f.normal, f.normal):
            hit = arb.ray_cast(p + d * 0.002, d, 0.35)
            if hit[0] is not None and hit[1].dot(d) > 0 and hit[3] > 0.012:
                solido = True
                break
        if not solido:
            malas.append(f)
    bmesh.ops.delete(bm, geom=malas, context='FACES')
    # restos sueltos
    sueltos, visto = [], set()
    for v in bm.verts:
        if v in visto:
            continue
        pieza, pila = [], [v]
        visto.add(v)
        while pila:
            u = pila.pop()
            pieza.append(u)
            for e in u.link_edges:
                w = e.other_vert(u)
                if w not in visto:
                    visto.add(w)
                    pila.append(w)
        if len(pieza) < 400:
            sueltos += pieza
    bmesh.ops.delete(bm, geom=sueltos, context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()
    print("  membranas: %d caras sueltas entre las piernas, %d vertices de restos" % (len(malas), len(sueltos)))


def separar_piernas(ob, corte):
    """caras que cruzan una franja de 12 mm en el medio, debajo de la entrepierna (rodillas que se tocaban)"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    malas = [f for f in bm.faces if f.calc_center_median().z < corte
             and min(v.co.x for v in f.verts) < 0.006 and max(v.co.x for v in f.verts) > -0.006]
    bmesh.ops.delete(bm, geom=malas, context='FACES')
    bm.to_mesh(ob.data)
    bm.free()
    print("  piernas separadas: %d caras" % len(malas))


def solo_piezas_grandes(ob, fraccion=0.05):
    """el remallado deja burbujas y restos sueltos; QuadriFlow necesita solo las superficies del cuerpo"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    visto, piezas = set(), []
    for v in bm.verts:
        if v in visto:
            continue
        pieza, pila = [], [v]
        visto.add(v)
        while pila:
            u = pila.pop()
            pieza.append(u)
            for e in u.link_edges:
                w = e.other_vert(u)
                if w not in visto:
                    visto.add(w)
                    pila.append(w)
        piezas.append(pieza)
    mayor = max(len(p) for p in piezas)
    sobra = [v for p in piezas if len(p) < fraccion * mayor for v in p]
    bmesh.ops.delete(bm, geom=sobra, context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()


def cerrar(ob):
    """Tapa los huecos de a uno. Un hueco que va de una pierna a la otra no se tapa: seria una cortina
    entre las piernas (queda del corte de las membranas)."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    libres = {e for e in bm.edges if e.is_boundary}
    tapados = saltados = 0
    while libres:
        e0 = libres.pop()
        lazo, pila = {e0}, [e0]
        while pila:
            e = pila.pop()
            for v in e.verts:
                for f in v.link_edges:
                    if f in libres:
                        libres.discard(f)
                        lazo.add(f)
                        pila.append(f)
        xs = [v.co.x for e in lazo for v in e.verts]
        if min(xs) < -0.01 and max(xs) > 0.01 and len(lazo) > 40:
            saltados += 1
            continue
        bmesh.ops.holes_fill(bm, edges=list(lazo), sides=0)
        tapados += 1
    bm.to_mesh(ob.data)
    bm.free()
    print("  huecos: %d tapados, %d entre las piernas sin tapar" % (tapados, saltados))


# ---------------------------------------------------------------- malla nueva

def retopologia(fuente, cara):
    """Malla nueva: la superficie del escaneo (una sola capa) cerrada, reducida por colapso de aristas a
    una malla pareja y con los triangulos unidos de a dos en cuadrilateros. (Un remallado por voxeles
    envuelve la superficie en una capa doble, por dentro y por fuera, y al proyectarla se ven rayas.)"""
    ob = fuente.copy()
    ob.data = fuente.data.copy()
    ob.name = NOMBRE
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.clear()
    cerrar(ob)
    # la cabeza (del cuello para arriba) casi no se reduce ni se suaviza: ahi estan nariz, labios y ojos.
    # En Blender el grupo marca lo que SI se reduce, por eso se invierte.
    zc = cara["menton"] - 0.06
    g = ob.vertex_groups.new(name="cabeza")
    g.add([v.index for v in ob.data.vertices if v.co.z > zc], 1.0, 'REPLACE')
    aplicar(ob, 'DECIMATE', ratio=min(1.0, 2.0 * CARAS / caras(ob)), vertex_group="cabeza",
            invert_vertex_group=True, vertex_group_factor=6.0)
    activo(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.tris_convert_to_quads(face_threshold=math.radians(40), shape_threshold=math.radians(40))
    bpy.ops.object.mode_set(mode='OBJECT')
    # suavizado leve: quita los bultos chicos del escaneo sin perder la forma
    aplicar(ob, 'SMOOTH', factor=0.5, iterations=3, vertex_group="cabeza", invert_vertex_group=True)
    ob.vertex_groups.remove(ob.vertex_groups["cabeza"])
    # material 0: cuerpo; material 1: cabeza y cuello, con su propia textura (la cara queda nitida)
    for pol in ob.data.polygons:
        pol.material_index = 1 if pol.center.z > zc else 0
    n_cab = sum(1 for pol in ob.data.polygons if pol.material_index == 1)
    print("  retopologia: %d caras (%d de la cabeza)" % (caras(ob), n_cab))
    # UV sobre una copia suavizada: con los bultos del escaneo el corte automatico hace miles de islas
    # chicas que pierden el color; suavizada salen pocas islas grandes. Las UV se copian de vuelta
    # (misma topologia), sin deformar la malla.
    lisa = ob.copy()
    lisa.data = ob.data.copy()
    bpy.context.scene.collection.objects.link(lisa)
    aplicar(lisa, 'SMOOTH', factor=1.0, iterations=40)
    uv_nuevas(lisa)
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UVMap")
    uv = np.empty(len(lisa.data.loops) * 2)
    lisa.data.uv_layers.active.data.foreach_get("uv", uv)
    ob.data.uv_layers.active.data.foreach_set("uv", uv)
    bpy.data.objects.remove(lisa)
    normales_afuera(ob)
    ob.data.shade_smooth()
    return ob


def uv_nuevas(ob):
    """cada material llena su propia textura: se cortan y empaquetan por separado"""
    activo(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    for m in (0, 1):
        bm = bmesh.from_edit_mesh(ob.data)
        for f in bm.faces:
            f.select = f.material_index == m
        bmesh.update_edit_mesh(ob.data)
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.003, area_weight=0.0)
        bpy.ops.uv.pack_islands(margin=0.003, rotate=True)
    bpy.ops.object.mode_set(mode='OBJECT')


def usar_gpu():
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'CUDA'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        bpy.context.scene.cycles.device = 'GPU'
        return True
    except Exception:
        return False


def hornear(fuente, ob, rutas):
    """el color del escaneo pasa a las UV nuevas: rayos desde la malla nueva hacia la del escaneo.
    La fuente se pone como emision para leer el color tal cual, sin luces."""
    normales_afuera(fuente)
    normales_afuera(ob)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    gpu = usar_gpu()
    sc.cycles.samples = 1
    for m in fuente.data.materials:
        nt = m.node_tree
        tex = next(n for n in nt.nodes if n.type == 'TEX_IMAGE')
        salida = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(tex.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], salida.inputs["Surface"])
    imgs = []
    for k, nom in enumerate((NOMBRE, NOMBRE + "_cara")):
        img = bpy.data.images.new(nom + "_textura", TEX, TEX)
        mat = bpy.data.materials.new(nom)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        bsdf.inputs["Roughness"].default_value = 0.8
        nodo = nt.nodes.new("ShaderNodeTexImage")
        nodo.image = img
        nt.links.new(nodo.outputs["Color"], bsdf.inputs["Base Color"])
        nt.nodes.active = nodo
        ob.data.materials.append(mat)
        imgs.append(img)
    bpy.ops.object.select_all(action='DESELECT')
    fuente.select_set(True)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type='EMIT', use_selected_to_active=True, cage_extrusion=0.01, max_ray_distance=0.03, margin=8)
    for img, ruta in zip(imgs, rutas):
        px = np.empty(TEX * TEX * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        negro = (px.reshape(-1, 4)[:, :3].sum(axis=1) < 0.02).mean()
        rellenar(img, px)
        img.filepath_raw = ruta
        img.file_format = 'JPEG'
        img.save()
        print("  textura horneada %dx%d (%s), %.0f %% del atlas sin color -> %s" % (TEX, TEX, "GPU" if gpu else "CPU", negro * 100, os.path.basename(ruta)))


def rellenar(img, px, pasadas=48):
    """Donde el rayo no encontro escaneo (las tapas de los cortes entre las piernas y en las munecas) el
    horneado deja negro: se rellena con el promedio de los pixeles vecinos que si tienen color."""
    a = px.reshape(TEX, TEX, 4)
    rgb = a[:, :, :3].copy()
    lleno = rgb.sum(axis=2) > 0.02
    for _ in range(pasadas):
        suma = np.zeros_like(rgb)
        n = np.zeros(lleno.shape)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            m = np.roll(lleno, (dy, dx), axis=(0, 1))
            suma += np.roll(rgb, (dy, dx), axis=(0, 1)) * m[:, :, None]
            n += m
        nuevo = ~lleno & (n > 0)
        if not nuevo.any():
            break
        rgb[nuevo] = suma[nuevo] / n[nuevo][:, None]
        lleno |= nuevo
    a[:, :, :3] = rgb
    a[:, :, 3] = 1.0
    img.pixels.foreach_set(a.ravel())


# ---------------------------------------------------------------- boca

def abrir_boca(ob, cara):
    """Corta la malla en la linea de los labios (entre las comisuras): asi la mandibula puede bajar el labio
    de abajo sin estirar la piel. Los vertices del borde de abajo quedan en el grupo labio_inf."""
    x0, zb, yb = cara["x0"], cara["boca"], cara["yb"]
    w = 0.5 * (cara["comisuras"][0] - cara["comisuras"][1])
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    # todas las caras de la zona de los labios, miren adelante o de costado (en las comisuras el labio dobla)
    zona = [f for f in bm.faces if abs(f.calc_center_median().x - x0) < w + 0.01
            and abs(f.calc_center_median().z - zb) < 0.012 and f.calc_center_median().y < yb + 0.035]
    geom = list({v for f in zona for v in f.verts}) + list({e for f in zona for e in f.edges}) + zona
    res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, zb), plane_no=(0, 0, 1), dist=0.000001)
    cortes = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)
              and all(abs(v.co.x - x0) < w and v.co.y < yb + 0.035 for v in e.verts)]
    bmesh.ops.split_edges(bm, edges=cortes)
    bm.verts.index_update()
    abajo = []
    for v in bm.verts:
        if abs(v.co.z - zb) < 0.0005 and abs(v.co.x - x0) < w and v.co.y < yb + 0.035 and v.link_faces:
            if np.mean([f.calc_center_median().z for f in v.link_faces]) < zb:
                abajo.append(v.index)
    bm.to_mesh(ob.data)
    bm.free()
    ob.vertex_groups.new(name="labio_inf").add(abajo, 1.0, 'REPLACE')
    print("  boca abierta: corte de %d aristas, %d vertices del labio de abajo" % (len(cortes), len(abajo)))


def material_solido(nombre, srgb, rugosidad=0.6):
    mat = bpy.data.materials.new(nombre)
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    lin = tuple(float(x) ** 2.2 for x in srgb)
    bsdf.inputs["Base Color"].default_value = lin + (1.0,)
    bsdf.inputs["Roughness"].default_value = rugosidad
    mat.diffuse_color = lin + (1.0,)
    return mat


def interior_boca(ob, cara):
    """detras de los labios: la boca por dentro (oscura) y los dientes de arriba y de abajo"""
    x0, zb, yb = cara["x0"], cara["boca"], cara["yb"]
    w = 0.5 * (cara["comisuras"][0] - cara["comisuras"][1])
    piezas = []
    for nom, centro, radios, mat, grupo in (
            ("Boca", (x0, yb + 0.036, zb - 0.002), (w * 0.72, 0.022, 0.012), material_solido("Boca", (0.22, 0.06, 0.06), 0.9), None),
            ("DientesSup", (x0, yb + 0.021, zb + 0.0025), (w * 0.55, 0.010, 0.0045), material_solido("Dientes", (0.86, 0.83, 0.76), 0.4), None),
            ("DientesInf", (x0, yb + 0.022, zb - 0.0060), (w * 0.50, 0.009, 0.0040), None, "dientes_inf")):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, location=centro)
        o = bpy.context.active_object
        o.scale = radios
        bpy.ops.object.transform_apply(scale=True)
        o.data.materials.append(mat or bpy.data.materials["Dientes"])
        if grupo:
            o.vertex_groups.new(name=grupo).add([v.index for v in o.data.vertices], 1.0, 'REPLACE')
        o.data.shade_smooth()
        piezas.append(o)
    bpy.ops.object.select_all(action='DESELECT')
    for p in piezas:
        p.select_set(True)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.join()


# ---------------------------------------------------------------- manos

def color_piel(fuente, c, brazos):
    """color de la piel: el antebrazo junto al corte si es piel; si hay manga, las mejillas"""
    me = fuente.data
    img = next(n.image for m in me.materials for n in m.node_tree.nodes if n.type == 'TEX_IMAGE')
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    uv = me.uv_layers.active.data
    color_v = {}
    for l in me.loops:
        if l.vertex_index not in color_v:
            u = uv[l.index].uv
            color_v[l.vertex_index] = px[int(u.y * h) % h, int(u.x * w) % w, :3]

    def piel(idx):
        cs = np.array([color_v[i] for i in idx if i in color_v])
        if len(cs) < 10:
            return None
        m = np.median(cs, axis=0)
        es = m[0] > m[1] > m[2] and m[0] - m[2] > 0.08 and 0.25 < m @ (0.299, 0.587, 0.114) < 0.9
        return m if es else None

    cara = np.nonzero((c.V[:, 2] > c.H - 0.19) & (c.V[:, 2] < c.H - 0.14) & (np.abs(c.V[:, 0]) > 0.02)
                      & (np.abs(c.V[:, 0]) < 0.05) & (c.V[:, 1] < c.centro_y(c.H - 0.16, 0.05)))[0]
    tono_cara = piel(cara)
    tonos = []
    for lado, sx in LADOS:
        b = brazos[lado]
        W, d = np.array(b["W"]), np.array(b["d"])
        t = (c.V - W) @ d
        ring = np.nonzero(b["cono"] & (t > b["tcorte"] - 0.06) & (t < b["tcorte"] - 0.01))[0]
        m = piel(ring)
        if m is not None:
            tonos.append(m)
    # el antebrazo suele quedar en sombra en el escaneo: se mezcla con el tono de la cara
    if tono_cara is not None:
        # la cara sale mas iluminada que las manos en el escaneo
        tonos.append(tono_cara * (0.88 if not tonos else 1.0))
    if not tonos:
        tonos.append(np.array([0.72, 0.52, 0.42]))
    m = np.mean(tonos, axis=0)
    print("  color de piel (sRGB) %.2f %.2f %.2f" % tuple(m))
    return m


def poner_manos(ob, c, brazos, piel):
    s = A["altura"] / 1.70
    mat = bpy.data.materials.new("Piel")
    if mat.node_tree is None:
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    lin = tuple(float(x) ** 2.2 for x in piel)
    bsdf.inputs["Base Color"].default_value = lin + (1.0,)
    bsdf.inputs["Roughness"].default_value = 0.6
    mat.diffuse_color = lin + (1.0,)
    piezas = []
    for lado, sx in LADOS:
        b = brazos[lado]
        W, d = Vector(b["W"]), Vector(b["d"])
        r = radio_brazo(c, W + d * b["tcorte"], d, b["cono"]) or 0.03
        if b["corto"]:
            rw = 0.030 * s
            ante = (-b["tcorte"] + 0.03, min(max(r * 1.1, 0.038), 0.048))
        else:
            rw = min(max(r * 0.92, 0.021 * s), 0.029 * s)
            ante = None
        ob_m, J = mano.construir("Mano" + lado, s, muneca=(rw, rw * 0.74), antebrazo=ante)
        q = Vector((sx, 0, 0)).rotation_difference(d)
        b["dedos"] = mano.colocar(ob_m, J, W, q, espejo=sx < 0)
        ob_m.data.materials.append(mat)
        piezas.append(ob_m)
        print("  mano %s: muneca %.3f m de radio%s" % (lado, rw, ", con antebrazo de %.2f m" % ante[0] if ante else ""))
    # todo en un solo objeto: cuerpo (material 0) y manos (material 1)
    bpy.ops.object.select_all(action='DESELECT')
    for p in piezas:
        p.select_set(True)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.join()


# ---------------------------------------------------------------- vistas

def vistas(ob, carpeta):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.color_type = 'TEXTURE'
    sc.render.image_settings.file_format = 'JPEG'
    H = A["altura"]
    tomas = (("frente", (0, -5, H / 2), (math.pi / 2, 0, 0), H * 1.1, (900, 1300), 'FLAT'),
             ("espalda", (0, 5, H / 2), (math.pi / 2, 0, math.pi), H * 1.1, (900, 1300), 'FLAT'),
             ("estudio", (0, -5, H / 2), (math.pi / 2, 0, 0), H * 1.1, (900, 1300), 'STUDIO'),
             ("costado", (5, 0, H / 2), (math.pi / 2, 0, math.pi / 2), H * 1.1, (900, 1300), 'FLAT'),
             ("cara", (0, -5, H - 0.13), (math.pi / 2, 0, 0), 0.32, (700, 700), 'FLAT'))
    for nom, pos, rot, orto, res, luz in tomas:
        sc.display.shading.light = luz
        cd = bpy.data.cameras.new(nom)
        cd.type = 'ORTHO'
        cd.ortho_scale = orto
        cam = bpy.data.objects.new(nom, cd)
        cam.location = pos
        cam.rotation_euler = rot
        sc.collection.objects.link(cam)
        sc.camera = cam
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.filepath = os.path.join(os.path.abspath(carpeta), "_%s_modelo_%s.jpg" % (NOMBRE, nom))
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(cam)


# ---------------------------------------------------------------- principal

def a_lista(v):
    return [float(x) for x in v]


def main():
    print("Modelo", NOMBRE)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(CARPETA, NOMBRE + "_limpio.blend"))
    for o in [o for o in bpy.data.objects if o.type == 'CAMERA']:
        bpy.data.objects.remove(o)
    fuente = bpy.data.objects[NOMBRE]
    fuente.name = NOMBRE + "_escaneo"
    c = Cuerpo(vertices(fuente), arbol(fuente))
    cara = medir_cara(c, Color(fuente, c.arb), A.get("boca"), A.get("boca_ancho"))
    zU, zU0, e, corte = cadera(c)
    brazos = {}
    for lado, sx in LADOS:
        brazos[lado] = medir_brazo(c, sx, zU + (HOMBRO_MIXAMO * c.H - zU0) * (c.H - zU) / (c.H - zU0))

    for lado, sx in LADOS:
        b = brazos[lado]
        b["tcorte"] = min(-0.01, float((b["F"] - b["W"]) @ b["d"]) - 0.04)
    piel = color_piel(fuente, c, brazos)
    recortar_manos(fuente, c, brazos)
    borrar_membranas(fuente, corte)
    separar_piernas(fuente, corte)
    ob = retopologia(fuente, cara)
    abrir_boca(ob, cara)
    hornear(fuente, ob, [os.path.join(CARPETA, NOMBRE + "_textura.jpg"), os.path.join(CARPETA, NOMBRE + "_cara.jpg")])
    poner_manos(ob, c, brazos, piel)
    interior_boca(ob, cara)

    bpy.data.objects.remove(fuente)
    medidas = {"cadera": zU, "corte": corte, "brazos": {},
               "cara": {k: (a_lista(v) if isinstance(v, list) else float(v)) for k, v in cara.items()}}
    for lado, sx in LADOS:
        b = brazos[lado]
        medidas["brazos"][lado] = {"S": a_lista(b["S"]), "E": a_lista(b["E"]), "W": a_lista(b["W"]),
                                   "d": a_lista(b["d"]), "corto": bool(b["corto"]),
                                   "dedos": {k: [a_lista(p) for p in pts] for k, (pts, r) in b["dedos"].items()}}
    json.dump(medidas, open(os.path.join(CARPETA, NOMBRE + "_medidas.json"), "w"), indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(CARPETA, NOMBRE + "_modelo.blend"))
    print("  %d caras en total -> %s_modelo.blend" % (caras(ob), NOMBRE))
    if VISTA:
        os.makedirs(VISTA, exist_ok=True)
        vistas(ob, VISTA)


main()
