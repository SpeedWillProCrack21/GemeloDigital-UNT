# Exterior de la Ciudad Universitaria (escena 3) a partir del plano trazado en referencias/campus/plano.py.
# blender --background --factory-startup --python herramientas/generar_campus.py [-- --render carpeta]
# Salida: GemeloDigital/recursos/campus/campus.glb (una malla por material)

import bpy
import bmesh
import math
import os
import random
import sys
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, os.path.abspath("referencias/campus"))
import plano as P

CENTRO = (905.0, 406.5)      # centro de la vista (1810 x 813)
PISO_M = 3.5
ENTORNO = "--entorno" in sys.argv       # el campus como paisaje alrededor del pabellon (mismas coordenadas)
ANCHO_CAMPUS = 620.0         # metros de lado a lado del terreno (escala del plano)
azar = random.Random(21)


def a_vista(r, x, y):
    ox, oy = P.RECORTES[r]
    return x / 3.0 + ox, y / 3.0 + oy


def rayo(u, v, f, inc):
    """punto del suelo (altura de camara = 1) visto en el pixel (u, v): camara inclinada 'inc' hacia abajo"""
    dx, dy = (u - CENTRO[0]) / f, (v - CENTRO[1]) / f
    abajo = math.sin(inc) + dy * math.cos(inc)
    fondo = math.cos(inc) - dy * math.sin(inc)
    abajo = max(abajo, 0.03)
    return dx / abajo, fondo / abajo


def calibrar():
    """focal e inclinacion con las que los rectangulos del suelo tienen esquinas de 90 grados"""
    mejor = None
    for f in range(1100, 4001, 50):
        for g in range(18, 56):
            inc = math.radians(g)
            error = 0.0
            for r, quad in P.RECTANGULOS:
                q = [Vector(rayo(*a_vista(r, *p), f, inc)) for p in quad]
                for i in range(4):
                    a, b = q[i - 1] - q[i], q[(i + 1) % 4] - q[i]
                    error += (a.dot(b) / (a.length * b.length)) ** 2
            if mejor is None or error < mejor[0]:
                mejor = (error, f, inc)
    return mejor


error, FOCAL, INCL = calibrar()
print("CAMARA: focal %d px, inclinacion %.0f grados, error %.3f" % (FOCAL, math.degrees(INCL), error))
_t = [Vector(rayo(*a_vista(r, x, y), FOCAL, INCL)) for r, x, y in P.TERRENO]
ALTURA_CAM = ANCHO_CAMPUS / (max(p.x for p in _t) - min(p.x for p in _t))
_cx = (max(p.x for p in _t) + min(p.x for p in _t)) / 2
_cy = (max(p.y for p in _t) + min(p.y for p in _t)) / 2


def suelo(r, x, y, altura=0.0):
    """metros (x al este, y al norte) del punto de la vista que esta a 'altura' sobre el suelo"""
    gx, gy = rayo(*a_vista(r, x, y), FOCAL, INCL)
    k = ALTURA_CAM - altura
    return Vector((gx * k - _cx * ALTURA_CAM, gy * k - _cy * ALTURA_CAM))


# ---------------- mallas por material ----------------
COLORES = {     # tonos apagados, parecidos a los de las fotos
    "Tierra": (0.43, 0.37, 0.30), "Campus": (0.50, 0.44, 0.34), "Cesped": (0.30, 0.36, 0.22),
    "Losa": (0.45, 0.43, 0.41), "Camino": (0.68, 0.66, 0.61), "Pista": (0.56, 0.31, 0.23), "Agua": (0.28, 0.46, 0.50),
    "Ladrillo": (0.50, 0.21, 0.19), "Crema": (0.62, 0.56, 0.45), "Techo": (0.66, 0.63, 0.57), "Franja": (0.74, 0.71, 0.62),
    "Ventana": (0.14, 0.17, 0.20), "VentanaClara": (0.62, 0.64, 0.62), "Casa": (0.62, 0.56, 0.49),
    "Copa1": (0.23, 0.31, 0.17), "Copa2": (0.18, 0.27, 0.17), "Copa3": (0.29, 0.34, 0.19), "Tronco": (0.25, 0.18, 0.12),
    "Letrero": (0.86, 0.86, 0.83), "Texto": (0.07, 0.10, 0.22), "Vidrio": (0.40, 0.50, 0.56), "Portico": (0.70, 0.62, 0.50),
}
MALLAS = {n: bmesh.new() for n in COLORES}


def cara(mat, puntos):
    bm = MALLAS[mat]
    try:
        bm.faces.new([bm.verts.new(p) for p in puntos])
    except ValueError:
        pass


def poligono(mat, pts, z):
    """superficie horizontal (triangulada: sirve para contornos concavos)"""
    tris = tessellate_polygon([[Vector((p.x, p.y, 0)) for p in pts]])
    for t in tris:
        q = [(pts[i].x, pts[i].y, z) for i in t]
        a, b, c = [Vector(v) for v in q]
        if (b - a).cross(c - a).z < 0:
            q.reverse()
        cara(mat, q)


def antihorario(pts):
    area = sum(pts[i - 1].x * pts[i].y - pts[i].x * pts[i - 1].y for i in range(len(pts)))
    return pts if area > 0 else list(reversed(pts))


def caja(mat, c, ex, ey, z0, z1):
    """caja de centro c (en planta) con semiejes ex, ey (vectores en planta)"""
    q = [c - ex - ey, c + ex - ey, c + ex + ey, c - ex + ey]
    q = antihorario(q)
    for i in range(4):
        a, b = q[i - 1], q[i]
        cara(mat, [(a.x, a.y, z0), (b.x, b.y, z0), (b.x, b.y, z1), (a.x, a.y, z1)])
    cara(mat, [(p.x, p.y, z1) for p in q])


hueco = None        # en el modo entorno: funcion que dice si un punto cae donde va el pabellon


def tapa(pts):
    return hueco is not None and any(hueco(p) for p in pts)


def edificio(pts, pisos, muro):
    if tapa(list(pts) + [sum(pts, Vector((0, 0))) / len(pts)]):
        return
    pts = antihorario(pts)
    h = pisos * PISO_M
    for i in range(len(pts)):
        a, b = pts[i - 1], pts[i]
        d = b - a
        largo = d.length
        if largo < 0.3:
            continue
        d /= largo
        n = Vector((d.y, -d.x))                       # hacia afuera
        cara(muro, [(a.x, a.y, 0), (b.x, b.y, 0), (b.x, b.y, h), (a.x, a.y, h)])

        def tira(mat, s0, s1, z0, z1, sale):
            p, q = a + d * s0 + n * sale, a + d * s1 + n * sale
            cara(mat, [(p.x, p.y, z0), (q.x, q.y, z0), (q.x, q.y, z1), (p.x, p.y, z1)])
        vanos = int((largo - 0.8) // 3.0)
        for piso in range(pisos):
            z = piso * PISO_M
            tira("Franja", 0, largo, z + PISO_M - 0.35, z + PISO_M - 0.05, 0.06)
            if vanos < 1:
                continue
            paso = largo / vanos
            for k in range(vanos):
                s = k * paso + paso * 0.16
                mat = "VentanaClara" if azar.random() < 0.28 else "Ventana"
                tira(mat, s, s + paso * 0.68, z + 1.0, z + 2.6, 0.08)
    poligono("Techo", pts, h)
    for i in range(len(pts)):                          # parapeto
        a, b = pts[i - 1], pts[i]
        cara("Techo", [(a.x, a.y, h), (b.x, b.y, h), (b.x, b.y, h + 0.5), (a.x, a.y, h + 0.5)])


def arbol(p, escala=1.0):
    if tapa([p]):
        return
    r = azar.uniform(2.2, 3.3) * escala
    alto = azar.uniform(2.2, 3.4) * escala
    caja("Tronco", p, Vector((0.28, 0)), Vector((0, 0.28)), 0, alto)
    mat = azar.choice(("Copa1", "Copa1", "Copa2", "Copa3"))
    fi = (1 + 5 ** 0.5) / 2
    V = [Vector(v).normalized() * r for v in ((-1, fi, 0), (1, fi, 0), (-1, -fi, 0), (1, -fi, 0), (0, -1, fi), (0, 1, fi),
                                              (0, -1, -fi), (0, 1, -fi), (fi, 0, -1), (fi, 0, 1), (-fi, 0, -1), (-fi, 0, 1))]
    for _ in range(4):
        c = Vector((p.x + azar.uniform(-0.55, 0.55) * r, p.y + azar.uniform(-0.55, 0.55) * r, alto + r * azar.uniform(0.4, 1.15)))
        bola(mat, c, [v * azar.uniform(0.45, 0.8) for v in V])


def bola(mat, c, V):
    for t in ((0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
              (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
              (8, 6, 7), (9, 8, 1)):
        cara(mat, [c + V[i] + Vector((azar.uniform(-0.3, 0.3), azar.uniform(-0.3, 0.3), azar.uniform(-0.3, 0.3))) for i in t])


def camino(pts, ancho, z):
    for a, b in zip(pts[:-1], pts[1:]):
        if tapa([a, b, (a + b) / 2]):
            continue
        d = b - a
        if d.length < 0.1:
            continue
        d.normalize()
        n = Vector((-d.y, d.x)) * ancho / 2
        a2, b2 = a - d * ancho * 0.4, b + d * ancho * 0.4
        cara("Camino", [(p.x, p.y, z + azar.uniform(0, 0.01)) for p in (a2 - n, b2 - n, b2 + n, a2 + n)])


def dentro(p, pol):
    hay = False
    for i in range(len(pol)):
        a, b = pol[i - 1], pol[i]
        if (a.y > p.y) != (b.y > p.y) and p.x < a.x + (b.x - a.x) * (p.y - a.y) / (b.y - a.y):
            hay = not hay
    return hay


def marco_entorno():
    """transformacion que pone la entrada de la facultad del plano en la salida del pabellon (0, -3.4) mirando a -Y"""
    P_ = antihorario([suelo(r, x, y, p * PISO_M) for r, p, pts in P.FACULTAD[:1] for x, y in pts])
    lados = [(P_[i - 1], P_[i]) for i in range(len(P_))]
    largos = sorted(lados, key=lambda l: -(l[1] - l[0]).length)[:2]
    a, b = min(largos, key=lambda l: l[0].y + l[1].y)
    d_ = (b - a).normalized()
    n = Vector((d_.y, -d_.x))
    centro = a.lerp(b, 0.5)
    giro = math.atan2(-1.0, 0.0) - math.atan2(n.y, n.x)
    c, s = math.cos(giro), math.sin(giro)

    def al_pabellon(p):
        q = p - centro
        return Vector((c * q.x - s * q.y, s * q.x + c * q.y - 3.4))
    return al_pabellon


if ENTORNO:
    al_pabellon = marco_entorno()

    def hueco(p):
        q = al_pabellon(p)
        # la huella del pabellon, su patio y un margen
        return (-38.0 < q.x < 38.0 and -66.0 < q.y < 64.0)

# ---------------- el campus ----------------
terreno = [suelo(r, x, y) for r, x, y in P.TERRENO]
poligono("Campus", terreno, 0.0)
x0, x1 = min(p.x for p in terreno), max(p.x for p in terreno)
y0, y1 = min(p.y for p in terreno), max(p.y for p in terreno)
poligono("Tierra", [Vector((x0 - 260, y0 - 160)), Vector((x1 + 260, y0 - 160)), Vector((x1 + 260, y1 + 330)), Vector((x0 - 260, y1 + 330))], -0.6)

plantas = []        # huellas de los edificios, para no sembrar arboles encima
for r, pisos, color, pts in P.EDIFICIOS:
    q = [suelo(r, x, y, pisos * PISO_M) for x, y in pts]
    edificio(q, pisos, "Ladrillo" if color == "ladrillo" else "Crema")
    plantas.append(q)
facultad = []
for r, pisos, pts in P.FACULTAD:
    q = [suelo(r, x, y, pisos * PISO_M) for x, y in pts]
    edificio(q, pisos, "Ladrillo")
    plantas.append(q)
    facultad.append(q)

for r, pts in P.JARDINES:
    poligono("Cesped", [suelo(r, x, y) for x, y in pts], 0.04)
for r, pts in P.LOSAS:
    poligono("Losa", [suelo(r, x, y) for x, y in pts], 0.06)
poligono("Agua", [suelo(P.PISCINA[0], x, y) for x, y in P.PISCINA[1]], 0.10)
poligono("Pista", [suelo(P.PISTA[0], x, y) for x, y in P.PISTA[1]], 0.08)
poligono("Cesped", [suelo(P.CESPED_PISTA[0], x, y) for x, y in P.CESPED_PISTA[1]], 0.12)
for r, pts in P.CAMINOS:
    camino([suelo(r, x, y) for x, y in pts], 2.6, 0.14)
for r, (cx, cy), radio in P.GLORIETAS:
    camino([suelo(r, cx + radio * math.cos(a * math.pi / 12), cy + radio * 0.6 * math.sin(a * math.pi / 12)) for a in range(25)], 2.2, 0.17)

for r, pts, n in P.ARBOLEDAS:
    pol = [suelo(r, x, y) for x, y in pts]
    puestos = []
    for _ in range(n * 40):
        if len(puestos) >= n:
            break
        p = Vector((azar.uniform(min(q.x for q in pol), max(q.x for q in pol)), azar.uniform(min(q.y for q in pol), max(q.y for q in pol))))
        if dentro(p, pol) and not any(dentro(p, e) for e in plantas) and all((p - o).length > 3.2 for o in puestos):
            puestos.append(p)
            arbol(p)
for r, lista in P.ARBOLES:
    for x, y in lista:
        arbol(suelo(r, x, y))

for r, (x, y) in P.PORTICOS:
    c = suelo(r, x, y)
    for s in (-5.0, 5.0):
        caja("Portico", c + Vector((s, 0)), Vector((0.9, 0)), Vector((0, 1.2)), 0, 10)
    caja("Portico", c, Vector((6.6, 0)), Vector((0, 1.5)), 10, 12)

# casas de la ciudad alrededor, fuera del terreno
gx = x0 - 230
while gx < x1 + 230:
    gy = y0 - 130
    while gy < y1 + 300:
        c = Vector((gx + azar.uniform(-2, 2), gy + azar.uniform(-2, 2)))
        lejos = all(not dentro(c + Vector((dx, dy)), terreno) for dx in (-16, 0, 16) for dy in (-16, 0, 16))
        if lejos and azar.random() < 0.72:
            caja("Casa", c, Vector((azar.uniform(4, 8.5), 0)), Vector((0, azar.uniform(4, 7))), 0, azar.choice((3.5, 4.0, 6.5, 7.0, 9.5)))
        gy += 19.0
    gx += 22.0


# ---------------- entrada de la facultad: portal de ladrillo con su letrero (como en la foto de la ficha) ----------------
def entrada_facultad():
    barra = antihorario(facultad[0])
    # la fachada principal es el lado largo que mira al sur (hacia el jardin de las glorietas)
    lados = [(barra[i - 1], barra[i]) for i in range(len(barra))]
    largos = sorted(lados, key=lambda l: -(l[1] - l[0]).length)[:2]

    def despejado(lado):
        """cuantos puntos delante de esa fachada caen fuera de otros edificios"""
        a_, b_ = lado
        d_ = (b_ - a_).normalized()
        n_ = Vector((d_.y, -d_.x))
        return sum(1 for k in range(3, 50, 3) for s_ in (-8, 0, 8)
                   if not any(dentro(a_.lerp(b_, 0.5) + n_ * k + d_ * s_, e) for e in plantas))
    a, b = max(largos, key=despejado)
    d = (b - a).normalized()
    n = Vector((d.y, -d.x))
    c = a.lerp(b, 0.5) + n * 1.6
    for s in (-5.2, 5.2):
        caja("Ladrillo", c + d * s, d * 1.1, n * 1.6, 0, 9.6)
    caja("Franja", c, d * 6.5, n * 1.9, 7.2, 7.8)
    caja("Letrero", c + n * 0.15, d * 6.5, n * 1.9, 7.8, 9.8)
    caja("Vidrio", a.lerp(b, 0.5) + n * 0.2, d * 3.2, n * 0.1, 0.1, 5.8)
    for s in (-1.6, 0.0, 1.6):
        caja("Texto", a.lerp(b, 0.5) + n * 0.34 + d * s, d * 0.06, n * 0.06, 0.1, 5.8)
    for k in range(3):
        caja("Camino", c + n * (2.6 + k * 0.55), d * 5.5, n * 0.3, 0, 0.45 - k * 0.15)
    for texto, z in (("FACULTAD DE CIENCIAS", 9.2), ("FÍSICAS Y MATEMÁTICAS", 8.35)):
        cu = bpy.data.curves.new("rotulo", 'FONT')
        cu.body, cu.size, cu.align_x, cu.align_y = texto, 0.82, 'CENTER', 'CENTER'
        ob = bpy.data.objects.new("rotulo", cu)
        bpy.context.scene.collection.objects.link(ob)
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(ob)
        frente = c + n * 2.1
        for pol in me.polygons:
            q = [me.vertices[i].co for i in pol.vertices]
            cara("Texto", [(frente.x + d.x * v.x, frente.y + d.y * v.x, z + v.y) for v in q])
    return c, n


bpy.ops.wm.read_factory_settings(use_empty=True)
if ENTORNO:
    pos_entrada, frente_entrada = Vector((0, 0)), Vector((0, -1))
    for bm in MALLAS.values():
        for v in bm.verts:
            q = al_pabellon(Vector((v.co.x, v.co.y)))
            # las capas del suelo se separan mas (de lejos parpadean) y quedan bajo el patio (z = -10.9)
            z = v.co.z * 2.5 - 0.5 if v.co.z < 0.3 else v.co.z - 0.2
            v.co = (q.x, q.y, z - 10.9)
else:
    pos_entrada, frente_entrada = entrada_facultad()

for nombre, bm in MALLAS.items():
    if not bm.faces:
        continue
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    m = bpy.data.materials.new(nombre)
    color = tuple(c ** 2.2 for c in COLORES[nombre]) + (1.0,)
    m.diffuse_color = color
    if m.node_tree is None:
        m.use_nodes = True
    bsdf = next(x for x in m.node_tree.nodes if x.type == 'BSDF_PRINCIPLED')
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = 0.8
    me.materials.append(m)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new(nombre, me))

destino = os.path.abspath("GemeloDigital/recursos/campus")
os.makedirs(destino, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(destino, "entorno.glb" if ENTORNO else "campus.glb"),
                          export_format='GLB', export_yup=True)
if ENTORNO:
    print("ENTORNO listo")
    sys.exit(0)
# punto de vista inicial: frente a la entrada de la facultad (coordenadas del motor: x, y arriba, z = -norte)
mira = Vector((pos_entrada.x, 5.0, -pos_entrada.y))
ojo = pos_entrada + frente_entrada * 48
with open(os.path.join(destino, "campus_datos.txt"), "w") as f:
    f.write("# camara frente a la Facultad de Ciencias Fisicas y Matematicas: ojo y punto al que mira\n")
    f.write("camara %.2f %.2f %.2f %.2f %.2f %.2f\n" % (ojo.x, 14.0, -ojo.y, mira.x, mira.y, mira.z))
tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')
print("CAMPUS: %d edificios, %d triangulos" % (len(plantas), tris))

if "--render" in sys.argv:
    carpeta = os.path.abspath(sys.argv[sys.argv.index("--render") + 1])
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'
    sc.display.shading.color_type = 'MATERIAL'
    sc.display.shading.show_shadows = True
    sc.display.light_direction = (0.35, 0.45, 0.82)
    sc.view_settings.view_transform = 'Standard'
    sc.world = bpy.data.worlds.new("cielo")
    sc.world.color = (0.35, 0.5, 0.65)
    sc.display.shading.background_type = 'WORLD'

    def foto(nombre, pos, mira, lente, ancho=1810, alto=813):
        cd = bpy.data.cameras.new(nombre)
        cd.lens, cd.sensor_width, cd.clip_end = lente, 36.0, 5000
        cam = bpy.data.objects.new(nombre, cd)
        cam.location = pos
        cam.rotation_euler = (Vector(mira) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
        sc.collection.objects.link(cam)
        sc.camera = cam
        sc.render.resolution_x, sc.render.resolution_y = ancho, alto
        sc.render.filepath = os.path.join(carpeta, nombre + ".png")
        bpy.ops.render.render(write_still=True)
    # la misma camara que la captura de referencia
    base = Vector((-_cx * ALTURA_CAM, -_cy * ALTURA_CAM, ALTURA_CAM))
    foto("campus_general", base, base + Vector((0, math.cos(INCL), -math.sin(INCL))), FOCAL * 36.0 / 1810)
    p = Vector((pos_entrada.x, pos_entrada.y, 0))
    n3 = Vector((frente_entrada.x, frente_entrada.y, 0))
    foto("campus_facultad", p + n3 * 46 + Vector((14, 0, 15)), p + Vector((0, 0, 5)), 32)
    foto("campus_aerea", p + n3 * 130 + Vector((70, 0, 85)), p + Vector((0, 0, 0)), 30)
