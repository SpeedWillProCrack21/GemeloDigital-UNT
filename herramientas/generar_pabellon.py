# Pabellon de Informatica generado desde referencias/medidas.json
# blender --background --factory-startup --python herramientas/generar_pabellon.py -- referencias/medidas.json GemeloDigital/recursos/pabellon [--render docs/img]
#
# Ejes en Blender: X a lo ancho, Y a lo largo del pasillo (Y=0 en la entrada), Z arriba.
# El exportador glTF pasa a Y arriba: (x, y, z) -> (x, z, -y).

import bpy
import bmesh
from mathutils import Vector
import json
import math
import os
import sys

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RUTA_MEDIDAS = args[0] if len(args) > 0 else "referencias/medidas.json"
SALIDA = args[1] if len(args) > 1 else "GemeloDigital/recursos/pabellon"
CARPETA_RENDER = args[args.index("--render") + 1] if "--render" in args else None

M = json.load(open(RUTA_MEDIDAS, encoding="utf-8"))
G = M["general"]
H = G["altura_techo"]
T = G["grosor_muro"]
ZOC = G["alto_zocalo"]
A = M["pasillo"]["ancho"]
L = M["pasillo"]["largo"]
F = M["fondo_ambientes"]
PUERTA = M["puerta"]
PSIMPLE = M["puerta_simple"]
VENT = M["ventana"]
VALTA = M["ventana_alta"]
TAR = M["tarima"]
CON_PUERTA_GRANDE = ("aula", "laboratorio")


def x_de(lado, d):
    """x de un punto a profundidad d desde el muro del pasillo (asi los cuartos siguen al ancho del pasillo)"""
    return (-1 if lado == "izq" else 1) * (A / 2 + d)


for _r in M.get("subambientes", []) + M.get("cabinas", []):
    if "d" in _r:
        _r["x"] = sorted(x_de(_r["lado"], d) for d in _r["d"])
    if "x_pasillo" in _r:
        _r["x"] = [-A / 2 + v for v in _r["x_pasillo"]]
for _w in M.get("muros_internos", []):
    if "lado" in _w:
        _w["de"] = [x_de(_w["lado"], _w["de"][0]), _w["de"][1]]
        _w["a"] = [x_de(_w["lado"], _w["a"][0]), _w["a"][1]]

datos = []          # lineas para el motor (coordenadas del motor: x, y arriba, z = -Y)
luminarias = []


def motor(x, y):
    return x, -y


# ---------------- materiales ----------------
COLORES = {
    "Piso": ((0.62, 0.61, 0.58, 1), 0.35),
    "Vereda": ((0.55, 0.55, 0.53, 1), 0.9),
    "Pared": ((0.86, 0.83, 0.72, 1), 0.8),
    "Zocalo": ((0.70, 0.64, 0.50, 1), 0.6),
    "Techo": ((0.90, 0.90, 0.88, 1), 0.9),
    "Viga": ((0.64, 0.66, 0.68, 1), 0.9),
    "Columna": ((0.82, 0.82, 0.80, 1), 0.8),
    "Puerta": ((0.40, 0.13, 0.06, 1), 0.5),
    "Marco": ((0.55, 0.56, 0.58, 1), 0.4),
    "Vidrio": ((0.75, 0.85, 0.90, 0.25), 0.05),
    "Pizarra": ((0.95, 0.95, 0.95, 1), 0.2),
    "Ecran": ((0.97, 0.97, 0.96, 1), 0.9),
    "Madera": ((0.42, 0.18, 0.09, 1), 0.6),
    "Carpeta": ((0.88, 0.85, 0.78, 1), 0.5),
    "Metal": ((0.10, 0.10, 0.11, 1), 0.4),
    "Monitor": ((0.03, 0.03, 0.035, 1), 0.3),
    "Mesa": ((0.80, 0.80, 0.80, 1), 0.6),
    "Tarima": ((0.56, 0.56, 0.54, 1), 0.5),
    "Luminaria": ((0.95, 0.95, 0.90, 1), 0.5),
    "Sanitario": ((0.95, 0.95, 0.97, 1), 0.2),
    "Tabique": ((0.60, 0.62, 0.60, 1), 0.5),
    "Panel": ((0.20, 0.11, 0.07, 1), 0.6),
    "Espejo": ((0.80, 0.83, 0.85, 1), 0.02),
    "Texto": ((0.05, 0.05, 0.05, 1), 1.0),
    "Letrero": ((0.05, 0.55, 0.22, 1), 0.5),
    "Bronce": ((0.72, 0.56, 0.24, 1), 0.3),
    "Cesped": ((0.32, 0.37, 0.23, 1), 0.95),
    "ZonaSegura": ((0.13, 0.36, 0.23, 1), 0.8),
    "ZonaSeguraFondo": ((0.72, 0.86, 0.66, 1), 0.8),
    # facultad por fuera y escalera (fotos de referencias/facultad)
    "Ladrillo": ((0.62, 0.24, 0.23, 1), 0.85),
    "CremaFachada": ((0.74, 0.69, 0.55, 1), 0.85),
    "Mayolica": ((0.68, 0.53, 0.33, 1), 0.25),
    "GranitoEscalera": ((0.62, 0.59, 0.54, 1), 0.35),
    "Aluminio": ((0.60, 0.61, 0.62, 1), 0.3),
    "Cemento": ((0.76, 0.74, 0.69, 1), 0.8),
    "MaderaEntrada": ((0.50, 0.22, 0.15, 1), 0.55),
    "Losetas": ((0.66, 0.62, 0.55, 1), 0.85),
    "Junta": ((0.36, 0.33, 0.29, 1), 0.9),
    "TechoMetal": ((0.28, 0.30, 0.32, 1), 0.4),
    "VidrioOscuro": ((0.13, 0.17, 0.20, 1), 0.1),
    "MaderaMesa": ((0.66, 0.42, 0.18, 1), 0.6),
    "CartelEscuela": ((0.75, 0.75, 0.75, 1), 0.7),
    "CartelBicentenario": ((0.25, 0.30, 0.65, 1), 0.7),
    "CartelHorario": ((0.80, 0.72, 0.20, 1), 0.7),
    "Hojas": ((0.33, 0.45, 0.22, 1), 0.9),
    "Tronco": ((0.35, 0.26, 0.18, 1), 0.9),
    "Flor": ((0.82, 0.22, 0.40, 1), 0.8),
    "HojasFlor": ((0.40, 0.45, 0.30, 1), 0.9),
    "Tierra": ((0.42, 0.34, 0.26, 1), 0.95),
    "Reja": ((0.10, 0.10, 0.11, 1), 0.5),
    "Baranda": ((0.20, 0.14, 0.15, 1), 0.35),
    "ConcretoViejo": ((0.66, 0.64, 0.59, 1), 0.9),
    "Maceta": ((0.55, 0.27, 0.18, 1), 0.8),
    "ZonaPintada": ((0.20, 0.42, 0.27, 1), 0.9),
    "BlancoViejo": ((0.80, 0.78, 0.72, 1), 0.85),
    "Guardapolvo": ((0.30, 0.30, 0.31, 1), 0.3),
}


def material(nombre):
    if nombre in bpy.data.materials:
        return bpy.data.materials[nombre]
    color, rug = COLORES[nombre]
    # los colores de la tabla estan en sRGB (como en una foto); glTF y Blender trabajan en lineal
    color = tuple(c ** 2.2 for c in color[:3]) + (color[3],)
    m = bpy.data.materials.new(nombre)
    m.diffuse_color = color
    m.roughness = rug
    if m.node_tree is None:
        m.use_nodes = True
    bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        bsdf = m.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
        salida = next(n for n in m.node_tree.nodes if n.type == 'OUTPUT_MATERIAL')
        m.node_tree.links.new(bsdf.outputs[0], salida.inputs[0])
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rug
    if color[3] < 1:
        bsdf.inputs["Alpha"].default_value = color[3]
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = 'BLENDED'
    if nombre == "Luminaria":
        bsdf.inputs["Emission Color"].default_value = color
        bsdf.inputs["Emission Strength"].default_value = 2.0
    return m


# ---------------- mallas ----------------
def caja(bm, x0, y0, z0, x1, y1, z1, mat=0):
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    v = [bm.verts.new((x, y, z)) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    for c in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
        bm.faces.new([v[i] for i in c]).material_index = mat


def uv_caja(bm):
    # proyeccion por el eje dominante de la normal, 1 unidad UV = 1 m
    capa = bm.loops.layers.uv.verify()
    bm.normal_update()
    for f in bm.faces:
        ax = max(range(3), key=lambda i: abs(f.normal[i]))
        u, v = ((1, 2), (0, 2), (0, 1))[ax]
        for l in f.loops:
            l[capa].uv = (l.vert.co[u], l.vert.co[v])


def malla(nombre, bm, mats):
    uv_caja(bm)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(material(m))
    return me


def objeto(nombre, me, pos=(0, 0, 0), rot=0.0):
    ob = bpy.data.objects.new(nombre, me)
    ob.location = pos
    ob.rotation_euler[2] = rot
    bpy.context.scene.collection.objects.link(ob)
    return ob


def bloque(nombre, x0, y0, z0, x1, y1, z1, mat):
    bm = bmesh.new()
    caja(bm, x0, y0, z0, x1, y1, z1)
    return objeto(nombre, malla(nombre, bm, [mat]))


def restar(ob, cortador):
    md = ob.modifiers.new("vanos", 'BOOLEAN')
    md.operation = 'DIFFERENCE'
    md.object = cortador
    try:
        md.solver = 'EXACT'
    except TypeError:
        pass
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    nueva = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    if len(nueva.polygons) == 0:
        print("AVISO: el booleano de %s quedo vacio, se repite con el solver rapido" % ob.name)
        bpy.data.meshes.remove(nueva)
        md.solver = 'FLOAT' if 'FLOAT' in [i.identifier for i in md.bl_rna.properties['solver'].enum_items] else 'FAST'
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        nueva = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    mats = list(ob.data.materials)
    vieja = ob.data
    ob.modifiers.remove(md)
    ob.data = nueva
    bpy.data.meshes.remove(vieja)
    nueva.name = ob.name
    if len(nueva.materials) == 0:
        for m in mats:
            nueva.materials.append(m)
    me_c = cortador.data
    bpy.data.objects.remove(cortador)
    bpy.data.meshes.remove(me_c)
    bm = bmesh.new()
    bm.from_mesh(nueva)
    uv_caja(bm)
    bm.to_mesh(nueva)
    bm.free()


# ---------------- muros con vanos ----------------
def solido_muro(bm, x0, y0, x1, y1):
    # un solo solido con tres franjas: zocalo (material 0), pared (1) y guardapolvo (2)
    anillos = []
    for z in (0.0, 0.1, ZOC, H):
        anillos.append([bm.verts.new((x0, y0, z)), bm.verts.new((x1, y0, z)),
                        bm.verts.new((x1, y1, z)), bm.verts.new((x0, y1, z))])
    bm.faces.new(list(reversed(anillos[0]))).material_index = 2
    bm.faces.new(anillos[3]).material_index = 1
    for k in range(3):
        a, b = anillos[k], anillos[k + 1]
        for i in range(4):
            j = (i + 1) % 4
            bm.faces.new([a[i], a[j], b[j], b[i]]).material_index = (2, 0, 1)[k]


def muro(nombre, x0, y0, x1, y1, vanos=()):
    """Muro recto de (x0,y0) a (x1,y1). vanos: (desde, hasta, z0, z1) medidos desde el extremo menor."""
    horizontal = abs(y1 - y0) < 1e-6
    e = T / 2
    bm = bmesh.new()
    if horizontal:
        solido_muro(bm, min(x0, x1) - e, y0 - e, max(x0, x1) + e, y0 + e)
    else:
        solido_muro(bm, x0 - e, min(y0, y1) - e, x0 + e, max(y0, y1) + e)
    ob = objeto(nombre, malla(nombre, bm, ["Zocalo", "Pared", "Guardapolvo"]))
    if vanos:
        ini = min(x0, x1) if horizontal else min(y0, y1)
        bc = bmesh.new()
        for a, b, z0, z1 in vanos:
            if horizontal:
                caja(bc, ini + a, y0 - T, z0, ini + b, y0 + T, z1, 1)
            else:
                caja(bc, x0 - T, ini + a, z0, x0 + T, ini + b, z1, 1)
        restar(ob, objeto(nombre + "_vanos", malla(nombre + "_vanos", bc, ["Zocalo", "Pared", "Guardapolvo"])))
    return ob


def panel(nombre, horizontal, fijo, a, b, z0, z1, grosor, mat):
    if horizontal:
        return bloque(nombre, a, fijo - grosor / 2, z0, b, fijo + grosor / 2, z1, mat)
    return bloque(nombre, fijo - grosor / 2, a, z0, fijo + grosor / 2, b, z1, mat)


def marco(nombre, horizontal, fijo, a, b, z0, z1, divisiones=1, travesano=None, mat="Marco"):
    # marco de aluminio: perimetro, parantes y travesano opcional
    bm = bmesh.new()
    g, p = 0.05, T * 0.6

    def tramo(u0, u1, v0, v1):
        if horizontal:
            caja(bm, u0, fijo - p / 2, v0, u1, fijo + p / 2, v1)
        else:
            caja(bm, fijo - p / 2, u0, v0, fijo + p / 2, u1, v1)
    tramo(a, b, z0, z0 + g)
    tramo(a, b, z1 - g, z1)
    for k in range(divisiones + 1):
        u = a + (b - a) * k / divisiones
        tramo(u - g / 2, u + g / 2, z0, z1)
    if travesano:
        tramo(a, b, travesano - g / 2, travesano + g / 2)
    objeto(nombre, malla(nombre, bm, [mat]))


def ventana(nombre, horizontal, fijo, a, b, z0, z1, divisiones=2, travesano=None):
    panel("Vidrio_" + nombre, horizontal, fijo, a, b, z0, z1, 0.012, "Vidrio")
    marco("Marco_" + nombre, horizontal, fijo, a, b, z0, z1, divisiones, travesano)


def hojas(nombre, horizontal, fijo, c, ancho, alto, lado, n, mirilla=None):
    """n hojas abiertas 90 grados hacia 'lado' (+1/-1 sobre la normal del muro); cada una gira en su marco.
    Construccion de foto_04: bastidor (largueros y travesanos), tablas verticales machihembradas con la junta
    hundida, mirilla con moldura, chapa, jalador y bisagras de bronce. mirilla = (desde la bisagra, ancho, z0, z1)"""
    w = ancho / n
    g = 0.045                  # grosor del bastidor
    larguero, arriba, abajo = 0.065, 0.085, 0.13
    junta = 0.007
    d0 = fijo + lado * T / 2
    for k in range(n):
        bisagra = c - ancho / 2 if k == 0 else c + ancho / 2
        u0, u1 = (bisagra, bisagra + g) if k == 0 else (bisagra - g, bisagra)
        um = (u0 + u1) / 2
        nom = "Puerta_%s_%d" % (nombre, k + 1)
        bm = bmesh.new()

        def pieza(t0, t1, z0_, z1_, grueso, mat=0):
            """caja en coordenadas de la hoja: distancia desde la bisagra, altura y grosor"""
            if t1 - t0 < 1e-3 or z1_ - z0_ < 1e-3:
                return
            p0, p1 = d0 + lado * t0, d0 + lado * t1
            if horizontal:
                caja(bm, um - grueso / 2, p0, z0_, um + grueso / 2, p1, z1_, mat)
            else:
                caja(bm, p0, um - grueso / 2, z0_, p1, um + grueso / 2, z1_, mat)

        def con_hueco(t0, t1, z0_, z1_, grueso):
            """la pieza, recortada si la cruza la mirilla"""
            if mirilla:
                ma, mw, mz0, mz1 = mirilla
                if t0 < ma + mw and t1 > ma and z0_ < mz1 and z1_ > mz0:
                    pieza(t0, t1, z0_, mz0, grueso)
                    pieza(t0, t1, mz1, z1_, grueso)
                    pieza(t0, min(t1, ma), mz0, mz1, grueso)
                    pieza(max(t0, ma + mw), t1, mz0, mz1, grueso)
                    return
            pieza(t0, t1, z0_, z1_, grueso)

        pieza(0.0, larguero, 0.0, alto, g)
        pieza(w - larguero, w, 0.0, alto, g)
        pieza(larguero, w - larguero, 0.0, abajo, g)
        pieza(larguero, w - larguero, alto - arriba, alto, g)
        con_hueco(larguero, w - larguero, abajo, alto - arriba, g - 0.03)           # fondo de las juntas
        util = w - 2 * larguero
        tablas = max(2, int(round(util / 0.062)))
        paso = util / tablas
        for i in range(tablas):
            t = larguero + i * paso
            con_hueco(t + junta / 2, t + paso - junta / 2, abajo, alto - arriba, g - 0.012)
        if mirilla:
            ma, mw, mz0, mz1 = mirilla
            m = 0.022
            pieza(ma - m, ma, mz0 - m, mz1 + m, g + 0.012)
            pieza(ma + mw, ma + mw + m, mz0 - m, mz1 + m, g + 0.012)
            pieza(ma, ma + mw, mz0 - m, mz0, g + 0.012)
            pieza(ma, ma + mw, mz1, mz1 + m, g + 0.012)
        # bronce: bocallave y jalador junto al canto libre, tres bisagras
        pieza(w - 0.05, w - 0.015, 1.04, 1.10, g + 0.016, 1)
        pieza(w - 0.047, w - 0.022, 0.80, 0.92, g + 0.02, 1)
        for zh in (0.22, alto / 2, alto - 0.28):
            pieza(0.0, 0.014, zh, zh + 0.11, g + 0.012, 1)
        objeto(nom, malla(nom, bm, ["Puerta", "Bronce"]))
        if mirilla:
            ma, mw, mz0, mz1 = mirilla
            p0, p1 = d0 + lado * ma, d0 + lado * (ma + mw)
            if horizontal:
                bloque("Vidrio_Mirilla_%s_%d" % (nombre, k + 1), um - 0.004, p0, mz0, um + 0.004, p1, mz1, "Vidrio")
            else:
                bloque("Vidrio_Mirilla_%s_%d" % (nombre, k + 1), p0, um - 0.004, mz0, p1, um + 0.004, mz1, "Vidrio")


def marco_puerta(nombre, horizontal, fijo, a, b, alto, tope):
    """jambas y dintel de madera sobre las dos caras del muro, por fuera del vano (no angostan el paso);
    con sobreluz, tambien el travesano sobre las hojas"""
    bm = bmesh.new()
    m, p = 0.07, T + 0.036

    def tramo(u0, u1, v0, v1, fondo=p):
        if horizontal:
            caja(bm, u0, fijo - fondo / 2, v0, u1, fijo + fondo / 2, v1)
        else:
            caja(bm, fijo - fondo / 2, u0, v0, fijo + fondo / 2, u1, v1)
    meto = 0.004      # la madera asoma dentro del vano: en el mismo plano que el canto del muro se ven rayas
    tramo(a - m, a + meto, 0.0, tope + m)
    tramo(b - meto, b + m, 0.0, tope + m)
    tramo(a + meto, b - meto, tope - meto, tope + m)
    if tope > alto + 0.1:
        tramo(a, b, alto, alto + 0.06, T * 0.7)
    objeto(nombre, malla(nombre, bm, ["Puerta"]))


def vano_puerta(nombre, horizontal, fijo, ini, c, tipo, lado, ambiente, ancho=None, n_hojas=None):
    """devuelve el vano para el muro y crea hojas y sobreluz"""
    grande = tipo in CON_PUERTA_GRANDE
    ancho = ancho or (PUERTA["ancho"] if grande else PSIMPLE["ancho"])
    alto = PUERTA["alto"] if grande else PSIMPLE["alto"]
    # el sobreluz no debe tocar la ventana alta: cortes que se tocan rompen el booleano exacto
    tope = min(alto + (PUERTA["sobreluz"] if grande else 0.0), VALTA["desde"] - 0.15)
    a, b = ini + c - ancho / 2, ini + c + ancho / 2
    hojas(nombre, horizontal, fijo, ini + c, ancho, alto, lado, n_hojas or (PUERTA["hojas"] if grande else 1),
          PUERTA.get("mirilla") if grande else None)
    if grande:
        panel("Vidrio_Sobreluz_" + nombre, horizontal, fijo, a + 0.012, b - 0.012, alto + 0.012, tope - 0.012, 0.012, "Vidrio")
        marco("Sobreluz_Marco_" + nombre, horizontal, fijo, a, b, alto, tope, 2, mat="Puerta")
    marco_puerta("Jambas_" + nombre, horizontal, fijo, a, b, alto, tope)
    px, py = (ini + c, fijo) if horizontal else (fijo, ini + c)
    mx, mz = motor(px, py)
    datos.append("puerta %s %.3f %.3f %.2f" % (ambiente, mx, mz, ancho))
    return (c - ancho / 2, c + ancho / 2, -0.1, tope)


# ---------------- mobiliario (mallas compartidas) ----------------
MALLAS = {}


def malla_compartida(nombre, construir, mats):
    if nombre not in MALLAS:
        bm = bmesh.new()
        construir(bm)
        MALLAS[nombre] = malla(nombre, bm, mats)
    return MALLAS[nombre]


def m_carpeta(bm):
    # la persona mira hacia +Y; respaldo atras (-Y), tablero adelante a la derecha
    caja(bm, -0.21, -0.21, 0.42, 0.21, 0.21, 0.45, 0)
    caja(bm, -0.21, -0.24, 0.48, 0.21, -0.21, 0.85, 0)
    caja(bm, -0.05, 0.10, 0.72, 0.30, 0.48, 0.74, 0)
    for x in (-0.19, 0.17):
        for y in (-0.19, 0.17):
            caja(bm, x, y, 0.0, x + 0.025, y + 0.025, 0.42, 1)
    caja(bm, 0.20, 0.20, 0.42, 0.225, 0.225, 0.72, 1)


def m_mesa_pc(bm):
    caja(bm, -0.6, -0.3, 0.72, 0.6, 0.3, 0.75, 0)
    for x in (-0.58, 0.56):
        caja(bm, x, -0.28, 0.0, x + 0.02, 0.28, 0.72, 1)
    caja(bm, -0.27, 0.12, 0.80, 0.27, 0.16, 1.12, 2)
    caja(bm, -0.04, 0.14, 0.75, 0.04, 0.18, 0.80, 1)
    caja(bm, -0.22, -0.17, 0.75, 0.14, -0.03, 0.77, 1)       # teclado y sus teclas
    for f in range(4):
        for k in range(12):
            caja(bm, -0.21 + k * 0.029, -0.16 + f * 0.031, 0.77, -0.188 + k * 0.029, -0.138 + f * 0.031, 0.778, 0)
    caja(bm, 0.21, -0.14, 0.75, 0.27, -0.05, 0.78, 1)        # raton


def m_silla(bm):
    caja(bm, -0.22, -0.22, 0.44, 0.22, 0.22, 0.47, 0)
    caja(bm, -0.22, -0.25, 0.50, 0.22, -0.22, 0.88, 0)
    for x in (-0.2, 0.18):
        for y in (-0.2, 0.18):
            caja(bm, x, y, 0.0, x + 0.02, y + 0.02, 0.44, 0)


def m_escritorio(bm):
    caja(bm, -0.7, -0.35, 0.72, 0.7, 0.35, 0.75, 0)
    for x in (-0.7, 0.67):
        caja(bm, x, -0.35, 0.0, x + 0.03, 0.35, 0.72, 0)
    caja(bm, -0.67, 0.30, 0.25, 0.67, 0.33, 0.72, 0)


def m_estante(bm):
    caja(bm, -0.45, -0.2, 0.0, 0.45, 0.2, 1.8, 0)


def m_luminaria(bm):
    caja(bm, -0.6, -0.15, -0.06, 0.6, 0.15, 0.0, 0)


def m_proyector(bm):
    caja(bm, -0.17, -0.15, -0.12, 0.17, 0.15, 0.0, 0)
    caja(bm, -0.02, -0.02, 0.0, 0.02, 0.02, 0.9, 0)


def m_inodoro(bm):
    caja(bm, -0.2, -0.3, 0.0, 0.2, 0.3, 0.42, 0)
    caja(bm, -0.2, -0.38, 0.42, 0.2, -0.22, 0.8, 0)


def m_lavamanos(bm):
    # pedestal y lavatorio; mira hacia +Y
    caja(bm, -0.09, -0.09, 0.0, 0.09, 0.09, 0.78, 0)
    caja(bm, -0.27, -0.2, 0.78, 0.27, 0.2, 0.88, 0)


def mirar(dx, dy):
    # angulo en Z para que +Y local apunte a (dx, dy)
    return math.atan2(-dx, dy)


def poner(nombre, tipo, x, y, rot=0.0, z=0.0):
    fabricas = {
        "carpeta": (m_carpeta, ["Carpeta", "Metal"]),
        "mesa_pc": (m_mesa_pc, ["Mesa", "Metal", "Monitor"]),
        "silla": (m_silla, ["Metal"]),
        "escritorio": (m_escritorio, ["Madera"]),
        "estante": (m_estante, ["Madera"]),
        "luminaria": (m_luminaria, ["Luminaria"]),
        "proyector": (m_proyector, ["Metal"]),
        "inodoro": (m_inodoro, ["Sanitario"]),
        "lavamanos": (m_lavamanos, ["Sanitario"]),
    }
    f, mats = fabricas[tipo]
    return objeto(nombre, malla_compartida(tipo, f, mats), (x, y, z), rot)


def luminaria(ambiente, nombre, x, y, z=H):
    poner(nombre, "luminaria", x, y, 0.0, z)
    mx, mz = motor(x, y)
    luminarias.append("luminaria %s %.3f %.3f %.3f" % (ambiente, mx, z - 0.1, mz))


# ---------------- ambientes ----------------
def interior(x0, x1, y0, y1):
    e = T / 2
    return min(x0, x1) + e, max(x0, x1) - e, y0 + e, y1 - e


def amoblar_aula(nom, xi0, xi1, yi0, yi1, frente, cupo):
    # carpetas en 4 pares de columnas, mirando a la pizarra; se llenan filas desde adelante
    adelante = 1 if frente == "fin" else -1
    y_frente = (yi1 - TAR["fondo"] - 1.0) if adelante > 0 else (yi0 + TAR["fondo"] + 1.0)
    y_fondo = yi0 + 0.6 if adelante > 0 else yi1 - 0.6
    paso_par, dentro, paso_fila = 2.1, 0.65, 0.95
    x_ini = (xi0 + xi1) / 2 - (3 * paso_par + dentro) / 2
    n, f = 0, 0
    while n < cupo:
        y = y_frente - adelante * f * paso_fila
        if (y - y_fondo) * adelante < 0:
            break
        for p in range(4):
            for k in range(2):
                if n < cupo:
                    n += 1
                    poner("Carpeta_%s_%02d" % (nom, n), "carpeta", x_ini + p * paso_par + k * dentro, y, mirar(0, adelante))
        f += 1
    print("  %s: %d carpetas" % (nom, n))


def amoblar_laboratorio(nom, s, xi0, xi1, yi0, yi1, frente, puertas_y):
    # computadoras contra las paredes y el centro libre (fotos 45-63)
    adelante = 1 if frente == "fin" else -1
    ya, yb = (yi0 + 1.2, yi1 - 2.0) if adelante > 0 else (yi0 + 2.0, yi1 - 1.2)
    xe_in, xc_in = (xi1, xi0) if s > 0 else (xi0, xi1)
    n = 0

    def puesto(x, y, dx, dy):
        nonlocal n
        n += 1
        poner("Mesa_%s_%02d" % (nom, n), "mesa_pc", x, y, mirar(dx, dy))
        poner("Silla_%s_%02d" % (nom, n), "silla", x - dx * 0.6, y - dy * 0.6, mirar(dx, dy))

    y = ya + 0.6
    while y <= yb - 0.6 + 1e-6:
        puesto(xe_in - s * 0.3, y, s, 0)
        if all(abs(y - p) > 1.3 for p in puertas_y):
            puesto(xc_in + s * 0.3, y, -s, 0)
        y += 1.25
    # fila contra el muro del fondo
    y_pared = yi0 + 0.3 if adelante > 0 else yi1 - 0.3
    x = min(xi0, xi1) + 1.9
    while x <= max(xi0, xi1) - 1.9 + 1e-6:
        puesto(x, y_pared, 0, -adelante)
        x += 1.25


def frente_aula(nom, s, xi0, xi1, yi0, yi1, frente, con_tarima):
    adelante = 1 if frente == "fin" else -1
    prof = TAR["fondo"] if con_tarima else 1.6
    if adelante > 0:
        t0, t1, yp = yi1 - prof, yi1, yi1 - 0.02
    else:
        t0, t1, yp = yi0, yi0 + prof, yi0 + 0.02
    zt = TAR["alto"] if con_tarima else 0.0
    if con_tarima:
        # la tarima no llega a la entrada: junto al muro del pasillo el piso es normal
        bloque("Tarima_" + nom, xi0 + (1.7 if s > 0 else 0.0), t0, 0.0, xi1 - (1.7 if s < 0 else 0.0), t1, zt, "Tarima")
    xm = (xi0 + xi1) / 2
    # pizarra larga y ecran del lado de las ventanas (fotos 64-68)
    bloque("Pizarra_" + nom, xm - 2.2, yp, 0.95, xm + 2.2, yp - adelante * 0.03, 2.15, "Pizarra")
    xec = xm + s * 1.0
    bloque("Ecran_" + nom, xec - 1.2, yp - adelante * 0.05, 2.0, xec + 1.2, yp - adelante * 0.07, 4.0, "Ecran")
    xe_in = xi1 if s > 0 else xi0
    poner("Escritorio_" + nom, "escritorio", xe_in - s * 1.2, (t0 + t1) / 2, mirar(0, -adelante), zt)
    poner("Silla_Profesor_" + nom, "silla", xe_in - s * 1.2, (t0 + t1) / 2 + adelante * 0.6, mirar(0, -adelante), zt)
    poner("Proyector_" + nom, "proyector", xm, (t0 + t1) / 2 - adelante * 3.5, 0.0, H - 1.0)


def amoblar_oficina(nom, xi0, xi1, yi0, yi1, tipo):
    xm, ym = (xi0 + xi1) / 2, (yi0 + yi1) / 2
    if tipo == "bano":
        # bano de profesores: un inodoro, un lavamanos y su espejo
        poner("Inodoro_" + nom, "inodoro", xi0 + 0.45, yi0 + 0.6, mirar(1, 0))
        poner("Lavamanos_" + nom, "lavamanos", xm, yi1 - 0.25, mirar(0, -1))
        bloque("Espejo_" + nom, xm - 0.3, yi1 - 0.02, 1.2, xm + 0.3, yi1, 1.9, "Espejo")
        return
    if tipo == "paso":
        return
    if tipo == "deposito":
        for k in range(int((xi1 - xi0) / 1.0)):
            poner("Estante_%s_%d" % (nom, k + 1), "estante", xi0 + 0.6 + k * 1.0, yi1 - 0.25, 0.0)
        return
    if tipo == "reuniones":
        bloque("Mesa_" + nom, xm - 1.5, ym - 0.6, 0.72, xm + 1.5, ym + 0.6, 0.75, "Madera")
        for k in range(3):
            for d in (-1, 1):
                poner("Silla_%s_%d%d" % (nom, k, d + 1), "silla", xm - 1.0 + k, ym + d * 0.95, mirar(0, -d))
        return
    if tipo == "soporte":
        n = 0
        x = xi0 + 0.8
        while x < xi1 - 0.6:
            n += 1
            poner("Mesa_%s_%d" % (nom, n), "mesa_pc", x, yi1 - 0.3, 0.0)
            poner("Silla_%s_%d" % (nom, n), "silla", x, yi1 - 0.9, 0.0)
            x += 1.4
        return
    largo = yi1 - yi0
    n = 2 if (largo >= 4.5 and tipo in ("oficina", "secretaria")) else 1
    for k in range(n):
        y = yi0 + largo * (k + 0.5) / n
        poner("Escritorio_%s_%d" % (nom, k + 1), "escritorio", xm, y, mirar(1, 0))
        poner("Silla_%s_%d" % (nom, k + 1), "silla", xm - 0.7, y, mirar(1, 0))
    poner("Estante_" + nom, "estante", xi1 - 0.25, yi0 + 0.6, mirar(-1, 0))


def luces_ambiente(nom, xi0, xi1, yi0, yi1, bahias):
    if (xi1 - xi0) * (yi1 - yi0) < 20 or not bahias:
        luminaria(nom, "Luminaria_%s_1" % nom, (xi0 + xi1) / 2, (yi0 + yi1) / 2)
        return
    k = 0
    for yb0, yb1 in bahias:
        for fr in (1 / 6, 1 / 2, 5 / 6):
            k += 1
            luminaria(nom, "Luminaria_%s_%d" % (nom, k), xi0 + (xi1 - xi0) * fr, (yb0 + yb1) / 2)


columnas = set()
vigas = set()
ys_columnas = set()


def ambiente(R):
    nom, tipo = R["nombre"], R["tipo"]
    s = -1 if R["lado"] == "izq" else 1
    xc, xe = s * A / 2, s * (A / 2 + F)
    y0, y1 = R["desde"], R["desde"] + R["largo"]
    nb = R.get("bahias", max(1, int(round(R["largo"] / G["vano_columnas"]))))
    ys = [y0 + R["largo"] * k / nb for k in range(nb + 1)]
    # una columna nunca cae dentro de un vano: se corre al borde mas cercano de la puerta
    ancho_p = R.get("ancho_puerta") or (PUERTA["ancho"] if tipo in CON_PUERTA_GRANDE else PSIMPLE["ancho"])
    vanos_y = [(y0 + p - ancho_p / 2, y0 + p + ancho_p / 2) for p in R.get("puertas", [])]
    if "vano" in R:
        vanos_y.append((y0 + R["vano"][0], y0 + R["vano"][1]))
    holgura = G["columna"] / 2 + 0.05
    for k in range(1, nb):
        for a, b in vanos_y:
            if a - holgura < ys[k] < b + holgura:
                ys[k] = a - holgura if ys[k] - a < b - ys[k] else b + holgura
    bahias = list(zip(ys[:-1], ys[1:]))
    hacia_pasillo = -s        # las puertas abren hacia el pasillo (foto_03, foto_11)

    # muro al pasillo: puerta y ventanas altas
    vanos = [vano_puerta("%s_%d" % (nom, i + 1), False, xc, y0, p, tipo, hacia_pasillo, nom,
                         R.get("ancho_puerta"), R.get("hojas"))
             for i, p in enumerate(R.get("puertas", []))]
    if "vano" in R:
        # paso abierto sin puerta
        a, b = R["vano"]
        vanos.append((a, b, -0.1, PUERTA["alto"] + 0.6))
        mx, mz = motor(xc, y0 + (a + b) / 2)
        datos.append("puerta %s %.3f %.3f %.2f" % (nom, mx, mz, b - a))
    if tipo not in ("zona", "bano", "abierta", "cerrado"):
        for k, (a, b) in enumerate(bahias):
            vanos.append((a - y0 + 0.35, b - y0 - 0.35, VALTA["desde"], VALTA["hasta"]))
            ventana("Alta_%s_%d" % (nom, k + 1), False, xc, a + 0.35, b - 0.35, VALTA["desde"], VALTA["hasta"],
                    max(1, int(round((b - a) / 1.2))))
    # un espacio abierto (fondo de cabinas) no tiene muro hacia el pasillo, solo sus columnas
    if tipo != "abierta":
        muro("Muro_Pasillo_" + nom, xc, y0, xc, y1, vanos)

    # muro exterior: ventanas grandes
    vanos = []
    if tipo == "cerrado":
        tramos = []          # tramo sin uso detras del muro del pasillo: muros lisos
    elif tipo == "zona":
        # una ventana por cada subambiente que toca el muro exterior
        tramos = [(r["y"][0], r["y"][1]) for r in M.get("subambientes", [])
                  if abs((min(r["x"]) if s < 0 else max(r["x"])) - xe) < 1e-6]
        tramos = [t for t in tramos if t[0] >= y0 - 1e-6 and t[1] <= y1 + 1e-6]
    else:
        tramos = bahias
    for k, (a, b) in enumerate(tramos):
        w = min(VENT["ancho"], (b - a) - 1.0)
        if w < 0.8:
            continue
        c = (a + b) / 2
        z0, z1 = VENT["alfeizar"], VENT["alfeizar"] + VENT["alto"]
        vanos.append((c - w / 2 - y0, c + w / 2 - y0, z0, z1))
        ventana("Ventana_%s_%d" % (nom, k + 1), False, xe, c - w / 2, c + w / 2, z0, z1, 2, z0 + VENT["alto"] * 0.7)
    muro("Muro_Exterior_" + nom, xe, y0, xe, y1, vanos)

    # division con el ambiente anterior (los extremos los hacen los muros de fachada)
    if y0 > 1e-6:
        muro("Muro_Division_%s" % nom, xc, y0, xe, y0)

    for y in ys:
        columnas.add((round(xc, 3), round(y, 3)))
        columnas.add((round(xe, 3), round(y, 3)))
        vigas.add((s, round(y, 3)))
        ys_columnas.add(round(y, 3))

    if tipo == "cerrado":
        return
    xi0, xi1, yi0, yi1 = interior(xc, xe, y0, y1)
    mx0, mz0 = motor(min(xc, xe), y1)
    mx1, mz1 = motor(max(xc, xe), y0)
    datos.append("ambiente %s %s %.3f %.3f %.3f %.3f" % (nom, tipo, mx0, mz0, mx1, mz1))

    frente = R.get("frente", "fin")
    if tipo in ("aula", "laboratorio"):
        frente_aula(nom, s, xi0, xi1, yi0, yi1, frente, tipo == "aula")
        if tipo == "aula":
            amoblar_aula(nom, xi0, xi1, yi0, yi1, frente, R.get("carpetas", 48))
        else:
            amoblar_laboratorio(nom, s, xi0, xi1, yi0, yi1, frente, [y0 + p for p in R.get("puertas", [])])
        luces_ambiente(nom, xi0, xi1, yi0, yi1, bahias)
    elif tipo == "abierta":
        luces_ambiente(nom, xi0, xi1, yi0, yi1, bahias)
    elif tipo != "zona":
        amoblar_oficina(nom, xi0, xi1, yi0, yi1, tipo)
        luces_ambiente(nom, xi0, xi1, yi0, yi1, None)


def subambiente(r):
    nom, tipo = r["nombre"], r["tipo"]
    x0, x1 = r["x"]
    y0, y1 = r["y"]
    xi0, xi1, yi0, yi1 = interior(x0, x1, y0, y1)
    amoblar_oficina(nom, xi0, xi1, yi0, yi1, tipo)
    luces_ambiente(nom, xi0, xi1, yi0, yi1, None)
    mx0, mz0 = motor(min(x0, x1), y1)
    mx1, mz1 = motor(max(x0, x1), y0)
    datos.append("ambiente %s %s %.3f %.3f %.3f %.3f" % (nom, tipo, mx0, mz0, mx1, mz1))


def muro_interno(i, w):
    (x0, y0), (x1, y1) = w["de"], w["a"]
    horizontal = abs(y1 - y0) < 1e-6
    fijo = y0 if horizontal else x0
    ini = min(x0, x1) if horizontal else min(y0, y1)
    vanos = [vano_puerta("Interna_%d_%d" % (i + 1, k + 1), horizontal, fijo, ini, p, "oficina", 1, "Administracion")
             for k, p in enumerate(w.get("puertas", []))]
    muro("Muro_Interno_%d" % (i + 1), x0, y0, x1, y1, vanos)


def cabina(c):
    """cuarto de tabiques de madera que no llega al techo (fotos 01-05)"""
    nom = "Cabina_" + c["nombre"]
    x0, x1 = c["x"]
    y0, y1 = c["y"]
    h, g = c["alto"], 0.06
    cara, pos = c["puerta"]
    wp, hp = PSIMPLE["ancho"], PSIMPLE["alto"]
    bm = bmesh.new()
    lados = {"x0": (False, x0, y0, y1), "x1": (False, x1, y0, y1), "y0": (True, y0, x0, x1), "y1": (True, y1, x0, x1)}
    for k, (horizontal, fijo, a, b) in lados.items():
        tramos = [(a, b, 0.0, h)]
        if k == cara:
            p = a + pos
            tramos = [(a, p - wp / 2, 0.0, h), (p + wp / 2, b, 0.0, h), (p - wp / 2, p + wp / 2, hp, h)]
        for u0, u1, z0, z1 in tramos:
            if horizontal:
                caja(bm, u0, fijo - g / 2, z0, u1, fijo + g / 2, z1)
            else:
                caja(bm, fijo - g / 2, u0, z0, fijo + g / 2, u1, z1)
    caja(bm, x0, y0, h, x1, y1, h + 0.04)
    objeto(nom, malla(nom, bm, ["Panel"]))

    horizontal, fijo, a, b = lados[cara]
    afuera = 1 if cara in ("x1", "y1") else -1
    hojas(nom, horizontal, fijo, a + pos, wp, hp, afuera, 1)
    px, py = (a + pos, fijo) if horizontal else (fijo, a + pos)
    mx, mz = motor(px, py)
    datos.append("puerta %s %.3f %.3f %.2f" % (nom, mx, mz, wp))
    xi0, xi1, yi0, yi1 = x0 + g, x1 - g, y0 + g, y1 - g
    poner("Escritorio_" + nom, "escritorio", (xi0 + xi1) / 2, yi1 - 0.6, mirar(0, 1))
    poner("Silla_" + nom, "silla", (xi0 + xi1) / 2, yi1 - 1.2, mirar(0, 1))
    mx0, mz0 = motor(x0, y1)
    mx1, mz1 = motor(x1, y0)
    datos.append("ambiente %s oficina %.3f %.3f %.3f %.3f" % (nom, mx0, mz0, mx1, mz1))


def puertas_vidrio(nombre, y, x, ancho, alto, lado):
    """dos hojas de vidrio con marco de aluminio, abiertas hacia afuera"""
    for k, bisagra in enumerate((x - ancho / 2, x + ancho / 2)):
        w = ancho / 2
        y0, y1 = y + lado * T / 2, y + lado * (T / 2 + w)
        u = bisagra + (0.02 if k == 0 else -0.02)
        marco("Puerta_%s_%d" % (nombre, k + 1), False, u, min(y0, y1), max(y0, y1), 0.02, alto, 1, 1.0)
        panel("Vidrio_%s_%d" % (nombre, k + 1), False, u, min(y0, y1) + 0.03, max(y0, y1) - 0.03, 0.06, alto - 0.04, 0.008, "Vidrio")


def fachada(nombre, y, muro_id):
    xa, xb = -(A / 2 + F), A / 2 + F
    lado = -1 if muro_id == "inicio" else 1      # las puertas abren hacia afuera
    vanos = []
    for sal in M["salidas"]:
        if sal["muro"] != muro_id:
            continue
        w, h = sal["ancho"], sal["alto"]
        # un solo vano para puerta y mampara (vanos que se tocan rompen el booleano)
        u0 = min(sal["x"] - w / 2, -(A / 2 - 0.25))
        u1 = max(sal["x"] + w / 2, A / 2 - 0.25)
        vanos.append((u0 - xa, u1 - xa, -0.1, h + PUERTA["sobreluz"]))
        puertas_vidrio("Salida_" + sal["nombre"], y, sal["x"], w, h, lado)
        ventana("Sobreluz_Salida_" + sal["nombre"], True, y, sal["x"] - w / 2, sal["x"] + w / 2, h, h + PUERTA["sobreluz"], 2)
        # mampara de vidrio a los lados de la puerta, dentro del ancho del pasillo
        for d in (-1, 1):
            a = sal["x"] + d * w / 2
            b = d * (A / 2 - 0.25)
            if abs(b - a) > 0.1:
                u0, u1 = min(a, b), max(a, b)
                panel("Base_Mampara_%s_%d" % (sal["nombre"], d + 2), True, y, u0, u1, 0.0, 0.3, T, "Marco")
                ventana("Mampara_%s_%d" % (sal["nombre"], d + 2), True, y, u0, u1, 0.3, h + PUERTA["sobreluz"], 1, h)
        mx, mz = motor(sal["x"], y)
        datos.append("puerta Entrada_%s %.3f %.3f %.2f" % (sal["nombre"], mx, mz, w))
    muro(nombre, xa, y, xb, y, vanos)


def escalera():
    """descanso frente a la entrada y escalera de dos tramos por piso que baja por el lado izquierdo, del tercer
    piso al primero; en el primero esta la salida de la facultad"""
    E = M["escalera"]
    fd, w = E["fondo_descanso"], E["ancho_tramo"]
    pisos = E["pisos_abajo"]
    alto = E["alto_piso"]
    n = int(round(alto / 2 / E["contrahuella"]))
    r = alto / 2 / n
    h = E["huella"]
    xi = -A / 2                              # borde del descanso donde empieza la escalera
    xl = xi - (n - 1) * h                    # inicio del descanso intermedio
    xf = xl - E["descanso_intermedio"]       # muro del fondo de la caja de escalera
    e = T / 2
    t1 = (-fd + e, -fd + e + w)              # tramo que baja desde el descanso
    t2 = (-e - w, -e)                        # tramo de regreso al piso de abajo
    zb = -pisos * alto                       # nivel del primer piso

    bloque("Descanso_Granito_3", xi, -fd, -0.2, A / 2, 0.0, 0.0, "GranitoEscalera")
    remates = bmesh.new()        # cantoneras de aluminio (0) y borde de cemento junto al muro (1)
    bm = bmesh.new()
    for k in range(pisos):
        z = -k * alto
        for i in range(n - 1):
            top = z - (i + 1) * r
            caja(bm, xi - (i + 1) * h, t1[0], top - 0.25, xi - i * h, t1[1], top)
            nariz = xi - (i + 1) * h
            caja(remates, nariz - 0.004, t1[0] + 0.1, top - 0.012, nariz + 0.05, t1[1], top + 0.006, 0)
            caja(remates, nariz, t1[0], top, nariz + h, t1[0] + 0.1, top + 0.012, 1)
        for j in range(n - 1):
            top = z - n * r - (j + 1) * r
            caja(bm, xl + j * h, t2[0], top - 0.25, xl + (j + 1) * h, t2[1], top)
            nariz = xl + (j + 1) * h
            caja(remates, nariz - 0.05, t2[0], top - 0.012, nariz + 0.004, t2[1] - 0.1, top + 0.006, 0)
            caja(remates, nariz - h, t2[1] - 0.1, top, nariz, t2[1], top + 0.012, 1)
        caja(bm, xf, -fd + e, z - n * r - 0.2, xl, -e, z - n * r)
    objeto("Escalera", malla("Escalera", bm, ["GranitoEscalera"]))
    objeto("Remates_Escalera", malla("Remates_Escalera", remates, ["Aluminio", "Cemento"]))

    # pasamanos de madera inclinado en cada tramo, a los dos lados del ojo
    def barra(bm_, y, xa, za, xb, zb_):
        v = [bm_.verts.new((x, y + dy, z + dz)) for x, z in ((xa, za), (xb, zb_)) for dy, dz in ((-0.035, 0), (0.035, 0), (0.035, 0.07), (-0.035, 0.07))]
        for c in ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            bm_.faces.new([v[i] for i in c])
    bmp = bmesh.new()
    for k in range(pisos):
        z = -k * alto
        barra(bmp, t1[1] - 0.07, xi, z + 0.95, xl, z - n * r + 0.95)
        barra(bmp, t2[0] + 0.07, xl, z - n * r + 0.95, xi, z - alto + 0.95)
        for y, za, zc in ((t1[1] - 0.07, z, z - n * r), (t2[0] + 0.07, z - alto, z - n * r)):
            for i in range(9):                       # parantes del pasamanos, de la grada a la madera
                f = (i + 0.5) / 9
                x = xi + (xl - xi) * f
                pz = za + (zc - za) * f
                caja(bmp, x - 0.015, y - 0.015, pz - 0.05, x + 0.015, y + 0.015, pz + 0.97)
    objeto("Pasamanos", malla("Pasamanos", bmp, ["MaderaEntrada"]))

    # descansos de los pisos de abajo; el del primero cubre toda la caja
    for k in range(1, pisos + 1):
        z = -k * alto
        x0 = xf if k == pisos else xi
        bloque("Descanso_Granito_%d" % (3 - k), x0, -fd, z - 0.2, A / 2, 0.0, z, "GranitoEscalera")
        luminaria("Descanso_Piso%d" % (3 - k), "Luminaria_Descanso_%d" % (3 - k), 0.0, -fd / 2, z + 3.2)

    reja_escalera(xi, -fd + e, t1[1], -e, H)
    bloque("Muro_Escalera_Lado", xf - T, -fd, zb, xf, 0.0, H, "Mayolica")
    bloque("Muro_Descanso_Lado", A / 2, -fd, zb, A / 2 + T, 0.0, 0.0, "Mayolica")
    bloque("Techo_Escalera", xf - T, -fd - T, H, xi, -e, H + G["grosor_losa"], "Techo")
    luminaria("Descanso", "Luminaria_Descanso", 0.0, -fd / 2)

    # muro del lado de los pasillos de abajo (arriba lo cierra la fachada del tercer piso)
    bloque("Muro_Escalera_Frente", xf - T, -e, zb, A / 2 + T, e, -0.2, "Mayolica")
    # puerta cerrada al pasillo del segundo piso (ese pasillo no se modela)
    for k in range(1, pisos):
        z = -k * alto
        for d in (-1, 1):
            bloque("Puerta_Piso%d_%d" % (3 - k, d + 2), min(d * 0.01, d * 0.8), -e - 0.04, z,
                   max(d * 0.01, d * 0.8), -e, z + 2.4, "Puerta")

    # muro del fondo con el vano de la salida en el primer piso
    s = E["salida_calle"]
    u0, u1 = s["x"] - s["ancho"] / 2, s["x"] + s["ancho"] / 2
    zd = zb + s["alto"]
    xb = xi                   # desde aqui hacia la derecha el tercer piso es balcon: el muro no sube
    for nom, a, b, z0, z1 in (("Alto", xf - T, xb, zb, H), ("Izq", xb, u0, zb, 0.0), ("Der", u1, A / 2 + T, zb, 0.0),
                              ("Dintel", u0, u1, zd, 0.0)):
        bloque("Muro_Escalera_Fondo_" + nom, a, -fd - T, z0, b, -fd, z1, "Mayolica")
    bloque("Letrero_Salida", s["x"] - 0.4, -fd, zd + 0.15, s["x"] + 0.4, -fd + 0.03, zd + 0.45, "Letrero")
    # patio de afuera: losetas de concreto, jardin y las zonas seguras donde se reune la gente
    bloque("Vereda_Salida", -18.0, -fd - 11.0, zb - 0.2, A / 2 + 10.0, -fd - T, zb, "Losetas")
    fachada_exterior(xf, fd, zb, s)
    for k, z_seg in enumerate(E["zonas_seguras"]):
        zona_segura(k + 1, z_seg["x"], -fd - z_seg["distancia"], zb, z_seg["radio"])

    # el punto de evacuacion es el inicio del tramo que baja
    mx, mz = motor(xi + 0.4, (t1[0] + t1[1]) / 2)
    datos.append("salida Escalera %.3f %.3f %.2f" % (mx, mz, w))
    # recorrido de bajada (x altura z en el motor), para la escena de la escalera
    def punto(x, y, z):
        px, pz = motor(x, y)
        datos.append("bajada %.3f %.3f %.3f" % (px, z, pz))
    y1, y2 = (t1[0] + t1[1]) / 2, (t2[0] + t2[1]) / 2
    for k in range(pisos):
        z = -k * alto
        if k > 0:
            punto(xi + 0.55, y2, z)
        punto(xi + 0.55, y1, z)
        punto(xi, y1, z)
        punto(xl, y1, z - n * r)
        punto((xf + xl) / 2, y1, z - n * r)
        punto((xf + xl) / 2, y2, z - n * r)
        punto(xl, y2, z - n * r)
        punto(xi, y2, z - alto)
    punto(s["x"], -fd / 2, zb)
    punto(s["x"], -fd - 2.0, zb)
    punto(s["x"], -fd - 5.0, zb)
    mx0, mz0 = motor(xi, 0.0)
    mx1, mz1 = motor(A / 2, -fd)
    datos.append("ambiente Descanso_Escalera paso %.3f %.3f %.3f %.3f" % (mx0, mz0, mx1, mz1))
    return xf, fd


def reja_escalera(x, y_ini, y_puerta, y_fin, alto):
    """reja de fierro entre el balcon y la escalera, con su puerta de dos hojas abierta (foto del balcon): el paso
    es el del tramo que baja (de y_ini a y_puerta); el resto es reja fija sobre un zocalo blanco"""
    bm = bmesh.new()

    def barras(y0, y1, z0, z1, xx=x, paso=0.17, travesanos=(), marco=0.035):
        y = y0
        k = 0
        while y <= y1 + 1e-6:
            caja(bm, xx - 0.009, y - 0.009, z0, xx + 0.009, y + 0.009, z1, 0)
            if y + paso <= y1:                    # travesanos cortos alternados, el dibujo de la reja
                z = z0 + 0.25 + (k % 3) * 0.16
                while z < z1 - 0.1:
                    caja(bm, xx - 0.007, y, z, xx + 0.007, y + paso, z + 0.014, 0)
                    z += 0.48
            y += paso
            k += 1
        for z in (z0, z1) + tuple(travesanos):
            caja(bm, xx - 0.02, y0, z - marco / 2, xx + 0.02, y1, z + marco / 2, 0)
        for yy in (y0, y1):
            caja(bm, xx - 0.02, yy - 0.025, z0, xx + 0.02, yy + 0.025, z1, 0)
    barras(y_ini, y_puerta, 2.3, alto - 0.35)                   # sobre la puerta
    barras(y_puerta + 0.2, y_fin, 0.85, alto - 0.35)            # reja fija
    caja(bm, x - 0.06, y_puerta + 0.2, 0.0, x + 0.06, y_fin, 0.85, 1)
    caja(bm, x - 0.1, y_puerta, 0.0, x + 0.1, y_puerta + 0.2, alto - 0.35, 1)      # columna
    caja(bm, x - 0.1, y_ini, alto - 0.35, x + 0.1, y_fin, alto, 2)                 # viga de concreto
    objeto("Reja_Escalera", malla("Reja_Escalera", bm, ["Reja", "BlancoViejo", "ConcretoViejo"]))
    # hojas de la puerta abiertas hacia el balcon, pegadas a los bordes del paso
    for k, y in enumerate((y_ini + 0.04, y_puerta - 0.04)):
        bm = bmesh.new()

        def p(x0, x1, z0, z1, g=0.025):
            caja(bm, x + x0, y - g / 2, z0, x + x1, y + g / 2, z1)
        ancho = 0.72
        for i in range(6):
            u = 0.03 + i * (ancho - 0.06) / 5
            p(u - 0.009, u + 0.009, 0.05, 2.25)
        for z0, z1 in ((0.05, 0.22), (1.02, 1.18), (2.1, 2.25)):
            p(0.02, ancho, z0, z1, 0.035)
        p(0.02, 0.05, 0.05, 2.25, 0.035)
        p(ancho - 0.03, ancho, 0.05, 2.25, 0.035)
        objeto("Reja_Hoja_%d" % (k + 1), malla("Reja_Hoja_%d" % (k + 1), bm, ["Reja"]))


def zona_segura(n, x, y, z, radio):
    """circulo pintado en el piso con su poste y letrero"""
    nom = "Zona_Segura_%d" % n
    bloque(nom + "_Losa", x - radio - 0.3, y - radio - 0.3, z - 0.2, x + radio + 0.3, y + radio + 0.3, z + 0.006, "Losetas")
    bm = bmesh.new()
    lados = 56
    for i in range(lados):                   # aro pintado, angosto y gastado
        a0, a1 = 2 * math.pi * i / lados, 2 * math.pi * (i + 1) / lados
        pts = [(x + rr * math.cos(aa), y + rr * math.sin(aa)) for rr, aa in
               ((radio, a0), (radio, a1), (radio - 0.14, a1), (radio - 0.14, a0))]
        bm.faces.new([bm.verts.new((px, py, z + 0.014)) for px, py in pts])
    objeto(nom, malla(nom, bm, ["ZonaPintada"]))
    yp = y - radio - 0.2
    bloque(nom + "_Poste", x - 0.03, yp - 0.03, z, x + 0.03, yp + 0.03, z + 1.75, "Metal")
    bloque(nom + "_Tablero", x - 0.75, yp - 0.03, z + 1.75, x + 0.75, yp + 0.03, z + 2.15, "ZonaSegura")
    cu = bpy.data.curves.new(nom + "_texto", 'FONT')
    cu.body, cu.size, cu.align_x, cu.align_y = "ZONA SEGURA", 0.18, 'CENTER', 'CENTER'
    ob = bpy.data.objects.new(nom + "_texto", cu)
    bpy.context.scene.collection.objects.link(ob)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    bm = bmesh.new()
    for pol in me.polygons:            # el texto mira hacia el edificio (+Y)
        q = [me.vertices[i].co for i in pol.vertices]
        bm.faces.new([bm.verts.new((x - v.x, yp + 0.045, z + 1.95 + v.y)) for v in q])
    objeto(nom + "_Letras", malla(nom + "_Letras", bm, ["Luminaria"]))
    mx, mz = motor(x, y)
    datos.append("zona_segura %.3f %.3f %.3f %.3f" % (mx, z, mz, radio - 0.5))


def cartel(nombre, x0, x1, y, z0, z1, mat):
    """plano con su imagen completa, mirando hacia afuera (-Y)"""
    me = bpy.data.meshes.new(nombre)
    me.from_pydata([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], [], [(0, 1, 2, 3)])
    capa = me.uv_layers.new()
    for i, uv in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        capa.data[i].uv = uv
    me.materials.append(material(mat))
    objeto(nombre, me)


def ventana_fachada(bm, x0, x1, y, z0, z1, hojas_v=2, rejas=0):
    """ventana de la fachada: vidrio (0), marco claro (1) y rejas de fierro (2); sale hacia -Y"""
    caja(bm, x0, y - 0.02, z0, x1, y, z1, 0)
    for k in range(hojas_v + 1):
        u = x0 + (x1 - x0) * k / hojas_v
        caja(bm, u - 0.03, y - 0.05, z0, u + 0.03, y - 0.02, z1, 1)
    for z in (z0, z0 + (z1 - z0) * 0.68, z1):
        caja(bm, x0, y - 0.05, z - 0.03, x1, y - 0.02, z + 0.03, 1)
    for k in range(1, rejas):
        u = x0 + (x1 - x0) * k / rejas
        caja(bm, u - 0.008, y - 0.1, z0, u + 0.008, y - 0.08, z1, 2)
    if rejas:
        for z in (z0 + 0.04, (z0 + z1) / 2, z1 - 0.04):
            caja(bm, x0, y - 0.1, z - 0.008, x1, y - 0.08, z + 0.008, 2)


def puerta_tableros(nombre, x, y0, ancho, alto, z, hacia):
    """hoja abierta de la puerta de ingreso (foto 01): bastidor con cinco tableros en relieve"""
    bm = bmesh.new()

    def pieza(t0, t1, a0, a1, g):
        caja(bm, x - g / 2, y0 + hacia * t0, z + a0, x + g / 2, y0 + hacia * t1, z + a1)
    pieza(0, ancho, 0, alto, 0.04)
    margen = 0.1
    paso = (alto - 0.1) / 5
    for k in range(5):
        a0 = 0.07 + k * paso
        pieza(margen, ancho - margen, a0 + 0.03, a0 + paso - 0.05, 0.062)          # moldura
        pieza(margen + 0.045, ancho - margen - 0.045, a0 + 0.07, a0 + paso - 0.09, 0.078)
    objeto(nombre, malla(nombre, bm, ["MaderaEntrada"]))


def techo_calamina(nombre, x0, x1, y_muro, y_borde, z_muro, z_borde):
    bm = bmesh.new()

    def lamina(a, b, sube, grosor):
        v = [bm.verts.new((xx, yy, zz + sube + dz)) for dz in (0, grosor) for xx, yy, zz in
             ((a, y_borde, z_borde), (b, y_borde, z_borde), (b, y_muro, z_muro), (a, y_muro, z_muro))]
        for c in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm.faces.new([v[i] for i in c])
    lamina(x0, x1, 0.0, 0.03)
    u = x0
    while u < x1 - 0.05:                      # las ondas de la calamina
        lamina(u, u + 0.06, 0.03, 0.025)
        u += 0.2
    objeto(nombre, malla(nombre, bm, ["TechoMetal"]))


def tubo(bm, a, b, radio, mat=0, lados=8):
    """tubo recto entre dos puntos"""
    a, b = Vector(a), Vector(b)
    d_ = (b - a).normalized()
    u = d_.orthogonal().normalized()
    v = d_.cross(u)
    aros = [[bm.verts.new(p + (u * math.cos(k * 2 * math.pi / lados) + v * math.sin(k * 2 * math.pi / lados)) * radio)
             for k in range(lados)] for p in (a, b)]
    for k in range(lados):
        bm.faces.new((aros[0][k], aros[0][(k + 1) % lados], aros[1][(k + 1) % lados], aros[1][k])).material_index = mat


def balcon(ys, yf, fd, zb):
    """el balcon del tercer piso (fotos del balcon): piso de granito, antepecho de concreto con baranda de tubo,
    estructura de fierro negro y techo de calamina abierto por los lados, macetas y fierros que asoman"""
    xa, xc = -2.1, A / 2 + T
    bloque("Fachada_Corte_Balcon_Piso", -A / 2, ys - 0.07, -0.2, xc, -fd + 0.002, 0.004, "GranitoEscalera")
    # antepecho del frente, de lado a lado (detras del letrero)
    bloque("Fachada_Corte_Antepecho_Frente", -A / 2, ys - 0.08, -0.2, xc, ys + 0.1, 0.35, "CremaFachada")
    # antepecho: el frente lo hace la franja del letrero; a la derecha, un muro bajo
    bloque("Antepecho_Balcon_Der", xc - 0.2, ys - 0.08, 0.0, xc, -1.3, 0.62, "ConcretoViejo")
    bm = bmesh.new()
    recorrido = [(-A / 2 + 0.1, ys + 0.01), (xc - 0.1, ys + 0.01), (xc - 0.1, -1.32)]
    for (ax, ay), (bx, by) in zip(recorrido[:-1], recorrido[1:]):
        base = 0.62 if abs(ax - (xc - 0.1)) < 1e-6 and abs(bx - (xc - 0.1)) < 1e-6 else 0.35
        tubo(bm, (ax, ay, 1.02), (bx, by, 1.02), 0.045)
        n = max(1, int(math.hypot(bx - ax, by - ay) / 1.1))
        for k in range(n + 1):
            px, py = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            tubo(bm, (px, py, base), (px, py, 1.02), 0.03)
    objeto("Fachada_Corte_Baranda", malla("Fachada_Corte_Baranda", bm, ["Baranda"]))

    # estructura del techo: dos parantes, vigas y correas de fierro, y la celosia de los costados
    y_alto, y_bajo, z_alto, z_bajo = 0.0, ys - 0.75, H + 0.95, H + 0.25
    x0, x1 = -2.25, A / 2 + 0.35

    def z_en(y):
        return z_bajo + (z_alto - z_bajo) * (y - y_bajo) / (y_alto - y_bajo)
    bm = bmesh.new()
    for px in (x0 + 0.25, 2.0):
        tubo(bm, (px, ys + 0.12, 0.35), (px, ys + 0.12, z_en(ys + 0.12)), 0.055)
    for px in (x0 + 0.1, -0.1, x1 - 0.1):
        tubo(bm, (px, y_bajo + 0.05, z_en(y_bajo + 0.05) - 0.06), (px, y_alto, z_alto - 0.06), 0.045, 0, 4)
    for k in range(6):
        y = y_bajo + 0.08 + k * (y_alto - y_bajo - 0.16) / 5
        tubo(bm, (x0, y, z_en(y) - 0.05), (x1, y, z_en(y) - 0.05), 0.035, 0, 4)
    for px in (x0 + 0.1, x1 - 0.1):
        tubo(bm, (px, y_bajo + 0.05, z_en(y_bajo + 0.05) - 0.5), (px, y_alto, z_alto - 0.5), 0.02, 0, 4)
        for k in range(15):
            y = y_bajo + 0.05 + k * (y_alto - y_bajo - 0.05) / 14
            tubo(bm, (px, y, z_en(y) - 0.5), (px, y, z_en(y) - 0.07), 0.012, 0, 4)
    objeto("Fachada_Corte_Estructura", malla("Fachada_Corte_Estructura", bm, ["Reja"]))
    techo_calamina("Fachada_Corte_Techo", x0 - 0.1, x1 + 0.1, y_alto, y_bajo, z_alto, z_bajo)

    bm = bmesh.new()                       # fierros de construccion que asoman sobre la entrada
    for k in range(14):
        px = -1.7 + k * 0.34
        tubo(bm, (px, -0.1, H + 0.05), (px + 0.12, -0.55 - (k % 3) * 0.12, H + 0.2 + (k % 4) * 0.05), 0.008, 0, 4)
    objeto("Fierros_Balcon", malla("Fierros_Balcon", bm, ["Baranda"]))

    def maceta(nombre, mx, my):
        bm = bmesh.new()
        for z0, r0, z1, r1 in ((0.0, 0.14, 0.3, 0.22), (0.3, 0.24, 0.35, 0.24)):
            aros = [[bm.verts.new((mx + r * math.cos(k * 0.524), my + r * math.sin(k * 0.524), z)) for k in range(12)]
                    for z, r in ((z0, r0), (z1, r1))]
            for k in range(12):
                bm.faces.new((aros[0][k], aros[0][(k + 1) % 12], aros[1][(k + 1) % 12], aros[1][k]))
            bm.faces.new(aros[1])
        objeto(nombre, malla(nombre, bm, ["Maceta"]))
    maceta("Maceta_Balcon_1", xc - 0.5, -2.7)
    maceta("Maceta_Balcon_2", -1.8, -0.4)


def jardin(fd, zb):
    """lo que se ve afuera (foto 27 y vistas del balcon): el caminito de concreto con gradas, pasto a un lado,
    tierra al otro, arbustos con flores y arboles grandes de copa tupida"""
    import random
    azar = random.Random(5)
    yp = -fd - 11.0                # donde termina la plaza de losas
    bloque("Suelo_Tierra", -34.0, -fd - 46.0, zb - 0.45, 34.0, -fd - 10.9, zb - 0.06, "Tierra")
    bloque("Pasto_Patio", -33.0, -fd - 45.0, zb - 0.4, -5.2, yp, zb - 0.025, "Cesped")
    bloque("Pasto_Patio_2", -0.9, -fd - 21.0, zb - 0.4, 12.0, yp, zb - 0.045, "Cesped")
    # caminito que sale de la plaza: sube la lomita por una escalera de concreto y sigue arriba
    sube, huella, ng = 0.16, 0.36, 7
    y0 = yp - 3.6
    bloque("Camino_Patio", -4.7, y0, zb - 0.3, -1.5, yp, zb + 0.012, "Losetas")
    for k in range(ng):
        bloque("Grada_%d" % k, -4.7, y0 - (k + 1) * huella, zb - 0.3, -1.5, y0 - k * huella, zb + (k + 1) * sube, "ConcretoViejo")
    ya = y0 - ng * huella
    alto_l = zb + ng * sube
    bloque("Camino_Alto", -4.7, -fd - 44.0, zb - 0.3, -1.5, ya, alto_l, "Losetas")
    bm = bmesh.new()                    # laderas de tierra a los dos lados
    for borde, fuera in ((-4.7, -7.4), (-1.5, 1.2)):
        pts = [(borde, y0, zb - 0.05), (borde, ya, alto_l - 0.04), (borde, -fd - 44.0, alto_l - 0.04),
               (fuera, y0, zb - 0.05), (fuera, ya, zb - 0.05), (fuera, -fd - 44.0, zb - 0.05)]
        v = [bm.verts.new(p) for p in pts]
        for cara_ in ((0, 1, 4, 3), (1, 2, 5, 4)):
            bm.faces.new([v[i] for i in cara_])
    objeto("Lomita", malla("Lomita", bm, ["Tierra"]))
    bloque("Camino_Lateral", -23.0, -fd - 7.4, zb - 0.3, -15.0, 18.0, zb + 0.008, "Losetas")
    bloque("Camino_Cruce", -33.0, -fd - 33.0, zb - 0.3, 30.0, -fd - 30.5, zb + 0.004, "Losetas")

    hojas_bm, flores_bm, tronco_bm = bmesh.new(), bmesh.new(), bmesh.new()
    for bm_ in (hojas_bm, flores_bm):
        bm_.loops.layers.uv.new()

    def racimo(bm_, p, tam):
        """un cuadro con la foto de un racimo de hojas, girado al azar"""
        eje = Vector((azar.uniform(-1, 1), azar.uniform(-1, 1), azar.uniform(-0.45, 0.45))).normalized()
        otro = eje.orthogonal().normalized()
        cara = bm_.faces.new([bm_.verts.new(p + (eje * a + otro * b) * tam) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        capa = bm_.loops.layers.uv.active
        for l, uv in zip(cara.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            l[capa].uv = uv

    def copa(bm_, c, radio, aplana, cuantos, tam):
        for _ in range(cuantos):
            while True:
                v = Vector((azar.uniform(-1, 1), azar.uniform(-1, 1), azar.uniform(-1, 1)))
                if 0.12 < v.length <= 1:
                    break
            racimo(bm_, Vector(c) + Vector((v.x * radio, v.y * radio, v.z * radio * aplana)), tam * azar.uniform(0.75, 1.25))

    def rama(a, b, g0, g1):
        a, b = Vector(a), Vector(b)
        d_ = (b - a).normalized()
        u = d_.orthogonal().normalized()
        v = d_.cross(u)
        aros = [[tronco_bm.verts.new(p + (u * math.cos(k * 1.047) + v * math.sin(k * 1.047)) * g) for k in range(6)]
                for p, g in ((a, g0), (b, g1))]
        for k in range(6):
            tronco_bm.faces.new((aros[0][k], aros[0][(k + 1) % 6], aros[1][(k + 1) % 6], aros[1][k]))

    def arbol(x, y, esc):
        base = Vector((x, y, zb - 0.2))
        nudo = base + Vector((azar.uniform(-0.4, 0.4), azar.uniform(-0.4, 0.4), 2.4 * esc))
        rama(base, nudo, 0.30 * esc, 0.2 * esc)
        for k in range(5):
            ang = k * 1.26 + azar.uniform(-0.3, 0.3)
            fin = nudo + Vector((math.cos(ang) * 2.3 * esc, math.sin(ang) * 2.3 * esc, azar.uniform(1.8, 4.2) * esc))
            rama(nudo, fin, 0.15 * esc, 0.04)
            copa(hojas_bm, fin, 2.0 * esc, 0.75, int(180 * esc), 0.3)
        copa(hojas_bm, nudo + Vector((0, 0, 3.6 * esc)), 2.7 * esc, 0.8, int(300 * esc), 0.32)

    sitios = [(13.5, -6.0, 1.0), (17.5, -13.0, 1.25), (19.5, -22.0, 1.1), (21.0, -29.0, 1.3), (25.0, -7.0, 1.1),
              (24.0, -18.0, 1.0), (-18.0, -22.0, 0.9), (-19.0, -12.0, 1.2),
              (-25.0, -21.0, 1.35), (-15.5, -28.0, 1.2), (-27.0, -9.0, 1.1), (-30.0, -31.0, 1.2),
              (18.0, -39.0, 1.3), (27.0, -35.0, 1.2), (-24.0, -40.0, 1.1), (28.0, 6.0, 1.2),
              (23.0, 17.0, 1.1), (-29.0, 12.0, 1.25), (22.0, 32.0, 1.2), (-27.0, 30.0, 1.1), (24.0, 48.0, 1.3)]
    # arboleda donde antes estaban las zonas seguras: ahi van plantas
    sitios += [(-9.5, -19.0, 0.9), (-14.0, -17.5, 1.0), (-11.0, -25.0, 1.1), (-17.0, -33.0, 1.0), (-9.0, -34.0, 0.9),
               (3.5, -19.0, 0.9), (8.0, -18.0, 1.0), (5.5, -24.0, 1.1), (11.0, -21.0, 0.9), (2.5, -35.0, 1.0),
               (10.0, -33.0, 1.1), (12.5, -28.0, 0.9), (-22.0, -18.0, 1.0), (-14.0, -38.0, 1.0)]
    for x, y, esc in sitios:
        arbol(x, y - (fd - 3.4), esc)
    # adelfas con flores rosadas, como la de la foto 27
    for x, y, r in ((-0.1, -23.5, 1.0), (13.2, -19.0, 1.0), (-13.4, -19.5, 0.8)):
        for k in range(7):
            ang = k * 0.9
            punta = Vector((x + math.cos(ang) * r * 0.7, y + math.sin(ang) * r * 0.7, zb + r * azar.uniform(0.9, 1.6)))
            rama((x, y, zb - 0.1), punta, 0.035, 0.008)
            copa(flores_bm, punta, r * 0.45, 0.8, 11, 0.2)
    for k in range(90):                     # matas bajas al borde del pasto y la tierra
        x = azar.choice((azar.uniform(-14.0, -5.4), azar.uniform(10.0, 22.0)))
        y = azar.uniform(-fd - 26.0, -fd - 12.0)
        if -13.0 < x < -3.0 and -fd - 18.0 < y:
            continue
        copa(hojas_bm, (x, y, zb + 0.1), 0.35, 0.6, 7, 0.17)
    for bm_, nom, mat in ((hojas_bm, "Arboles_Hojas", "Hojas"), (flores_bm, "Arbustos_Flores", "HojasFlor")):
        me = bpy.data.meshes.new(nom)
        bm_.to_mesh(me)
        bm_.free()
        me.materials.append(material(mat))
        objeto(nom, me)
    objeto("Arboles_Troncos", malla("Arboles_Troncos", tronco_bm, ["Tronco"]))

    # al fondo, otra facultad: ladrillo con reticula blanca; y al costado, el pabellon bajo de al lado
    vecino("Vecino_Frente", -8.0, -fd - 52.0, 26.0, 9.0, zb, 3)
    vecino("Vecino_Frente_2", 27.0, -fd - 57.0, 20.0, 9.0, zb, 3)
    vecino("Vecino_Lado", -31.0, 3.0, 12.0, 8.0, zb, 2)


def vecino(nombre, cx, y1, ancho, fondo, zb, pisos):
    """facultad vecina: bloque de ladrillo con franjas y pilastras blancas; su frente mira hacia +Y"""
    x0, x1, alto = cx - ancho / 2, cx + ancho / 2, 3.4 * pisos
    bloque(nombre, x0, y1 - fondo, zb - 0.2, x1, y1, zb + alto, "Ladrillo")
    for k in range(pisos + 1):
        z = zb + k * 3.4
        bloque("%s_Franja_%d" % (nombre, k), x0 - 0.1, y1 - fondo - 0.1, z - 0.2, x1 + 0.1, y1 + 0.14, z + 0.3, "BlancoViejo")
    bm = bmesh.new()
    n = int(ancho / 3.2)
    for i in range(n + 1):
        u = x0 + i * ancho / n
        caja(bm, u - 0.2, y1, zb, u + 0.2, y1 + 0.2, zb + alto, 0)
    for k in range(pisos):
        for i in range(n):
            u = x0 + (i + 0.5) * ancho / n
            z = zb + k * 3.4 + 1.45
            caja(bm, u - 0.9, y1, z, u + 0.9, y1 + 0.04, z + 1.35, 1)
            for s in (-0.9, -0.3, 0.3, 0.9):
                caja(bm, u + s - 0.025, y1, z, u + s + 0.025, y1 + 0.07, z + 1.35, 0)
    # cuerpo de la escalera, saliente, y el tanque de agua
    caja(bm, cx - 2.0, y1, zb, cx + 2.0, y1 + 1.3, zb + 0.15, 0)
    for k in range(1, pisos):
        caja(bm, cx - 2.0, y1, zb + k * 3.4 - 0.1, cx + 2.0, y1 + 1.3, zb + k * 3.4 + 1.0, 2)
    caja(bm, cx - 0.9, y1 - fondo * 0.6, zb + alto + 0.3, cx + 0.9, y1 - fondo * 0.3, zb + alto + 1.9, 3)
    objeto(nombre + "_Detalle", malla(nombre + "_Detalle", bm, ["BlancoViejo", "VidrioOscuro", "Ladrillo", "TechoMetal"]))


def fachada_exterior(xf, fd, zb, salida):
    """la facultad por fuera como en las fotos 15 y 19 a 22. Lo que tapa la escalera se llama Fachada_Corte_*
    (la vista de corte lo oculta)"""
    yf = -fd - T                 # cara exterior del muro de la salida
    piso = -zb / 2
    techo = H + 0.35
    # paño ciego de ladrillo a la izquierda, con su remate y la gigantografia
    bloque("Fachada_Corte_Pano", xf - T, yf - 0.04, zb, -A / 2, yf - 0.002, techo, "Ladrillo")
    bloque("Fachada_Corte_Pano_Bajo", -A / 2, yf - 0.04, zb, -2.1, yf - 0.002, 0.0, "Ladrillo")
    bloque("Fachada_Corte_Remate", xf - T - 0.05, yf - 0.1, techo - 0.55, -A / 2, yf - 0.002, techo + 0.1, "CremaFachada")
    cartel("Fachada_Corte_Bicentenario", -6.9, -3.6, yf - 0.11, techo - 4.9, techo - 0.35, "CartelBicentenario")
    bloque("Fachada_Corte_Zocalo", xf - T, yf - 0.07, zb, -2.1, yf - 0.04, zb + 0.18, "Ladrillo")
    bloque("Fachada_Corte_Farol_Brazo", -2.9, yf - 0.35, zb + 7.55, -2.84, yf - 0.04, zb + 7.62, "Metal")
    bloque("Fachada_Corte_Farol", -3.0, yf - 0.55, zb + 7.45, -2.74, yf - 0.32, zb + 7.65, "Aluminio")

    # los costados de la caja de escalera por fuera tambien son de ladrillo
    bloque("Fachada_Corte_Pano_Der", 2.15, yf - 0.04, zb, A / 2 + T + 0.035, yf - 0.002, 0.0, "Ladrillo")
    bloque("Fachada_Corte_Costado_Der", A / 2 + T + 0.002, yf - 0.04, zb, A / 2 + T + 0.035, -1.3, 0.0, "Ladrillo")
    bloque("Fachada_Costado_Izq", xf - T - 0.035, yf - 0.04, zb, xf - T - 0.002, -0.1, techo, "Ladrillo")

    # volumen saliente del ingreso
    ys = yf - 0.35
    bloque("Fachada_Corte_Pilar_Izq", -2.1, ys, zb, -1.5, yf, zb + 10.0, "Ladrillo")
    bloque("Fachada_Corte_Pilar_Der", 1.05, ys, zb, 2.15, yf, zb + 10.0, "Ladrillo")
    bloque("Fachada_Corte_Medio", -1.1, ys, zb + 3.9, -0.95, yf, zb + 10.0, "Ladrillo")
    bloque("Fachada_Corte_Jamba", -1.1, ys, zb, -0.95, yf, zb + 3.9, "Ladrillo")
    bm = bmesh.new()
    bloque("Fachada_Corte_Dintel", -0.95, ys, zb + 2.42, 1.05, ys + 0.25, zb + 2.55, "MaderaEntrada")
    bloque("Fachada_Corte_Sobre_Puerta", -0.95, ys + 0.06, zb + 3.7, 1.05, ys + 0.3, zb + 3.9, "Ladrillo")
    ventana_fachada(bm, -0.9, 1.0, ys + 0.14, zb + 2.55, zb + 3.7, 2, 14)             # ventana con reja sobre la puerta
    ventana_fachada(bm, -1.46, -1.14, ys + 0.18, zb + 0.9, zb + 3.7, 1, 3)            # ventanas angostas
    ventana_fachada(bm, -1.46, -1.14, ys + 0.18, zb + 6.3, zb + 9.2, 1, 0)
    ventana_fachada(bm, -0.9, 1.0, ys + 0.14, zb + 6.55, zb + 9.35, 2, 0)             # ventana del segundo piso
    objeto("Fachada_Corte_Ventanas", malla("Fachada_Corte_Ventanas", bm, ["VidrioOscuro", "Aluminio", "Metal"]))
    for nom, a, b, z0, z1 in (("a", -1.5, -1.1, zb, zb + 0.9), ("b", -1.5, -1.1, zb + 4.7, zb + 6.3),
                              ("c", -0.95, 1.05, zb + 4.7, zb + 6.55), ("d", -1.5, -1.1, zb + 9.2, zb + 10.0),
                              ("e", -0.95, 1.05, zb + 9.35, zb + 10.0)):
        bloque("Fachada_Corte_Antepecho_" + nom, a, ys + 0.1, z0, b, ys + 0.3, z1, "CremaFachada")
    bloque("Fachada_Corte_Franja_1", -2.2, ys - 0.07, zb + 3.9, 2.22, yf, zb + 4.7, "CremaFachada")
    bloque("Fachada_Corte_Franja_2", -2.2, ys - 0.07, zb + 10.0, 2.22, yf, -0.2, "CremaFachada")
    cartel("Fachada_Corte_Cartel_Escuela", -1.75, 1.95, ys - 0.09, zb + 10.08, zb + 11.18, "CartelEscuela")
    cartel("Fachada_Corte_Horario", 1.3, 1.78, ys - 0.012, zb + 1.35, zb + 2.2, "CartelHorario")
    bloque("Fachada_Corte_Grada", -1.25, ys - 0.45, zb, 1.35, ys, zb + 0.12, "Cemento")
    u0, u1 = salida["x"] - salida["ancho"] / 2, salida["x"] + salida["ancho"] / 2
    puerta_tableros("Fachada_Corte_Puerta_1", u0 - 0.02, ys, 0.9, salida["alto"], zb, -1)
    puerta_tableros("Fachada_Corte_Puerta_2", u1 + 0.02, ys, 0.9, salida["alto"], zb, -1)

    balcon(ys, yf, fd, zb)

    # ala derecha, retirada: ladrillo, franjas, ventanas, toldo y mesas (foto 21)
    ya, x0, x1 = -1.3, A / 2 + T, A / 2 + F + T
    bloque("Ala_Muro", x0, ya, zb, x1, ya + 0.2, techo, "Ladrillo")
    bloque("Ala_Costado", x1 - 0.2, ya, zb, x1, 0.1, techo, "Ladrillo")
    bloque("Ala_Costado_Balcon", x0, ya + 0.2, zb, x0 + 0.2, -0.1, techo - 0.15, "Ladrillo")
    bloque("Ala_Techo", x0, ya, techo - 0.15, x1, -0.1, techo, "Cemento")
    for z0 in (zb + piso - 0.75, zb + 2 * piso - 0.75, techo - 0.55):
        bloque("Ala_Franja_%d" % int((z0 - zb) * 10), x0, ya - 0.08, z0, x1 + 0.05, ya, z0 + 0.8 if z0 < techo - 1 else techo + 0.1, "CremaFachada")
    bm = bmesh.new()
    for k, cx in enumerate((x0 + 1.9, x0 + 4.7, x0 + 7.5)):
        ventana_fachada(bm, cx - 0.85, cx + 0.85, ya - 0.01, zb + piso + 1.9, zb + 2 * piso - 0.85, 2)
        ventana_fachada(bm, cx - 0.85, cx + 0.85, ya - 0.01, zb + 2 * piso + 1.5, zb + 3 * piso - 0.9, 2)
        ventana_fachada(bm, cx - 0.4, cx + 0.4, ya - 0.01, zb + 1.1, zb + 2.5, 2, 6)
        for z0 in (zb + piso + 0.05, zb + 2 * piso + 0.05):
            bloque("Ala_Antepecho_%d_%d" % (k, int((z0 - zb))), cx - 0.85, ya - 0.04, z0, cx + 0.85, ya, z0 + (1.85 if z0 < zb + 2 * piso else 1.45), "CremaFachada")
    objeto("Ala_Ventanas", malla("Ala_Ventanas", bm, ["VidrioOscuro", "Aluminio", "Metal"]))
    bloque("Ala_Piso", x0, -fd - T, zb - 0.2, x1 + 0.4, ya + 0.02, zb + 0.002, "Losetas")     # piso bajo las bancas
    techo_calamina("Ala_Toldo", x0 + 0.3, x1 - 0.6, ya, ya - 2.3, zb + 3.05, zb + 2.75)
    bm = bmesh.new()
    for x in (x0 + 0.4, (x0 + x1) / 2, x1 - 0.7):
        caja(bm, x - 0.03, ya - 2.25, zb, x + 0.03, ya - 2.19, zb + 2.76)
    objeto("Ala_Parantes", malla("Ala_Parantes", bm, ["Metal"]))
    bm = bmesh.new()
    for cx in (x0 + 2.0, x0 + 6.4):
        caja(bm, cx - 0.8, ya - 1.55, zb + 0.72, cx + 0.8, ya - 0.95, zb + 0.78)
        for lado in (-0.5, 0.5):
            caja(bm, cx - 0.8, ya - 1.25 + lado - 0.14, zb + 0.42, cx + 0.8, ya - 1.25 + lado + 0.14, zb + 0.47)
        for u in (-0.65, 0.65):
            caja(bm, cx + u - 0.04, ya - 1.75, zb, cx + u + 0.04, ya - 0.75, zb + 0.08)
            caja(bm, cx + u - 0.04, ya - 1.29, zb, cx + u + 0.04, ya - 1.21, zb + 0.74)
    objeto("Ala_Mesas", malla("Ala_Mesas", bm, ["MaderaMesa"]))

    jardin(fd, zb)

    # los dos pisos de abajo del pabellon: la caja del edificio, para que el tercero no quede en el aire
    xa, xb = -(A / 2 + F) - T / 2, A / 2 + F + T / 2
    muros = (("Base_Frente", xa, -0.1, xf - T, 0.1), ("Base_Izq", xa, -0.1, xa + 0.2, L + 0.1),
             ("Base_Der", xb - 0.2, -0.1, xb, L + 0.1), ("Base_Fondo", xa, L - 0.1, xb, L + 0.1))
    for nom, ax, ay, bx, by in muros:
        bloque("Cuerpo_" + nom, ax, ay, zb, bx, by, -0.1, "Ladrillo")
    for k, z0 in enumerate((zb + piso - 0.75, -0.65, H - 0.1)):
        alto_f = 0.75 if k < 2 else 0.55
        for nom, ax, ay, bx, by in (("f", xa - 0.06, -0.16, xf - T, -0.1), ("i", xa - 0.06, -0.16, xa, L + 0.16),
                                    ("d", xb, -0.16, xb + 0.06, L + 0.16), ("t", xa, L + 0.1, xb, L + 0.16)):
            bloque("Cuerpo_Franja_%s%d" % (nom, k), ax, ay, z0, bx, by, z0 + alto_f, "CremaFachada")
    bm = bmesh.new()
    for z0 in (zb + 1.4, zb + piso + 1.4):
        y = 2.0
        while y < L - 1.5:
            for x, sale in ((xa, -0.03), (xb, 0.03)):
                caja(bm, x, y - 1.1, z0, x + sale, y + 1.1, z0 + 2.2, 0)
                for u in (-1.1, 0.0, 1.1):
                    caja(bm, x, y + u - 0.03, z0, x + sale * 2, y + u + 0.03, z0 + 2.2, 1)
            y += 4.0
        cx = xa + 1.6
        while cx < xf - 1.4:
            ventana_fachada(bm, cx - 0.9, cx + 0.9, -0.12, z0, z0 + 2.2, 2)
            cx += 2.8
    objeto("Cuerpo_Ventanas", malla("Cuerpo_Ventanas", bm, ["VidrioOscuro", "Aluminio", "Metal"]))


def ladrillo_por_fuera():
    """las caras de los muros del tercer piso que dan a la calle van en ladrillo"""
    borde_x = A / 2 + F
    for ob in list(bpy.context.scene.collection.objects):
        if not ob.name.startswith(("Muro_Exterior", "Muro_Fachada", "Columna")):
            continue
        me = ob.data
        i = len(me.materials)
        me.materials.append(material("Ladrillo"))
        for p in me.polygons:
            c = ob.matrix_world @ p.center
            fuera = (abs(c.x) > borde_x + 0.05 and p.normal.x * c.x > 0.9 * abs(c.x)) \
                or (c.y > L + 0.05 and p.normal.y > 0.9) \
                or (ob.name.startswith("Muro_Fachada_Inicio") and p.normal.y < -0.9 and abs(c.x) > A / 2 + T)
            if fuera:
                p.material_index = i


def estructura():
    xa, xb = -(A / 2 + F) - T, A / 2 + F + T
    bloque("Piso", xa, -T, -0.1, xb, L + T, 0.0, "Piso")
    bloque("Techo", xa, -T, H, xb, L + T, H + G["grosor_losa"], "Techo")
    c = G["columna"] / 2
    for i, (x, y) in enumerate(sorted(columnas)):
        bloque("Columna_%02d" % (i + 1), x - c, y - c, 0.0, x + c, y + c, H, "Columna")
    v = G["ancho_viga"] / 2
    zv = H - G["alto_viga"]
    for i, (s, y) in enumerate(sorted(vigas)):
        x0, x1 = s * A / 2, s * (A / 2 + F)
        bloque("Viga_%02d" % (i + 1), x0, y - v, zv, x1, y + v, H, "Viga")
    for i, y in enumerate(sorted(ys_columnas)):
        bloque("Viga_Pasillo_%02d" % (i + 1), -A / 2, y - v, zv, A / 2, y + v, H, "Viga")
    # luminarias del pasillo en el centro de cada tramo entre vigas
    ys = sorted(ys_columnas)
    for i in range(len(ys) - 1):
        luminaria("Pasillo", "Luminaria_Pasillo_%02d" % (i + 1), 0.0, (ys[i] + ys[i + 1]) / 2)


# ---------------- render de comprobacion ----------------
def camara(nombre, pos, rot, orto=None, lente=18):
    cd = bpy.data.cameras.new(nombre)
    if orto:
        cd.type = 'ORTHO'
        cd.ortho_scale = orto
    else:
        cd.lens = lente
    cd.clip_end = 300
    ob = bpy.data.objects.new(nombre, cd)
    ob.location = pos
    ob.rotation_euler = rot
    bpy.context.scene.collection.objects.link(ob)
    return ob


def rotulo(texto, x, y, tam):
    cu = bpy.data.curves.new("Rotulo_" + texto, 'FONT')
    cu.body = texto.replace("_", " ")
    cu.size = tam
    cu.align_x = 'CENTER'
    cu.align_y = 'CENTER'
    ob = bpy.data.objects.new("Rotulo_" + texto, cu)
    ob.location = (x, y, H + 1.0)
    ob.rotation_euler[2] = math.pi / 2
    ob.data.materials.append(material("Texto"))
    bpy.context.scene.collection.objects.link(ob)


def renders(carpeta):
    carpeta = os.path.abspath(carpeta)
    os.makedirs(carpeta, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'
    sc.display.shading.color_type = 'MATERIAL'
    sc.display.shading.show_shadows = True
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.exposure = 0.4

    # el piso de las vistas lleva la textura sacada de las fotos (1 repeticion = 2x2 baldosas)
    ruta_piso = os.path.join(os.path.dirname(os.path.abspath(SALIDA)), "texturas", "piso_terrazo_diff.jpg")
    if os.path.exists(ruta_piso):
        mp = material("Piso")
        nodo = mp.node_tree.nodes.new("ShaderNodeTexImage")
        nodo.image = bpy.data.images.load(ruta_piso)
        bsdf = next(n for n in mp.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        mp.node_tree.links.new(nodo.outputs["Color"], bsdf.inputs["Base Color"])
        mp.node_tree.nodes.active = nodo
        esc = 1.0 / (2 * G["baldosa"])
        for ob in sc.objects:
            if ob.type == 'MESH' and ob.data.materials and ob.data.materials[0] == mp:
                for d in ob.data.uv_layers.active.data:
                    d.uv = (d.uv[0] * esc, d.uv[1] * esc)
        sc.display.shading.color_type = 'TEXTURE'
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 88

    def ocultar_techo(ocultar):
        for ob in sc.objects:
            if ob.name.startswith(("Techo", "Viga", "Luminaria", "Proyector")):
                ob.hide_render = ocultar

    for R in M["ambientes"]:
        if R["tipo"] in ("zona", "cerrado"):
            continue
        s = -1 if R["lado"] == "izq" else 1
        rotulo(R["nombre"], s * (A / 2 + F / 2), R["desde"] + R["largo"] / 2, 0.75)
    for r in M.get("subambientes", []):
        if r["tipo"] != "paso":
            rotulo(r["nombre"], sum(r["x"]) / 2, sum(r["y"]) / 2, 0.35)
    for c in M.get("cabinas", []):
        rotulo(c["nombre"], sum(c["x"]) / 2, sum(c["y"]) / 2, 0.4)
    fd = M["escalera"]["fondo_descanso"]
    rotulo("ENTRADA", 0.0, -fd / 2, 0.55)
    rotulo("ESCALERA", -(A / 2 + 3.0), -fd / 2, 0.55)

    ocultar_techo(True)
    sc.render.resolution_x, sc.render.resolution_y = 2600, 1100
    yc = (L - fd) / 2
    sc.camera = camara("Cam_Planta", (0, yc, 40), (0, 0, math.pi / 2), orto=L + fd + 8)
    sc.render.filepath = os.path.join(carpeta, "pabellon_planta.jpg")
    bpy.ops.render.render(write_still=True)

    # planta de cerca de la zona de secretaria
    adm = next((R for R in M["ambientes"] if R["tipo"] == "zona"), None)
    if adm:
        s = -1 if adm["lado"] == "izq" else 1
        sc.render.resolution_x, sc.render.resolution_y = 1600, 1200
        sc.camera = camara("Cam_Admin", (s * (A / 2 + F / 2), adm["desde"] + adm["largo"] / 2, 30), (0, 0, math.pi / 2),
                           orto=max(adm["largo"], F) + 3)
        sc.render.filepath = os.path.join(carpeta, "pabellon_secretaria.jpg")
        bpy.ops.render.render(write_still=True)

    for ob in sc.objects:
        if ob.name.startswith("Rotulo_"):
            ob.hide_render = True
    ocultar_techo(False)
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    # recien entrando, a la altura de los ojos
    sc.camera = camara("Cam_Pasillo", (-0.8, 1.2, 1.65), (math.radians(88), 0, math.radians(-4)), lente=18)
    sc.render.filepath = os.path.join(carpeta, "pabellon_pasillo.jpg")
    bpy.ops.render.render(write_still=True)

    # puerta del primer aula vista desde el pasillo
    aula = next((R for R in M["ambientes"] if R["tipo"] == "aula"), None)
    if aula and aula.get("puertas"):
        s = -1 if aula["lado"] == "izq" else 1
        sc.camera = camara("Cam_Puerta", (-s * 0.5, aula["desde"] + aula["puertas"][0] - 0.6, 1.6),
                           (math.radians(90), 0, -s * math.pi / 2), lente=22)
        sc.render.filepath = os.path.join(carpeta, "pabellon_puerta.jpg")
        bpy.ops.render.render(write_still=True)

    # pasillo de profesores, mirando hacia la entrada de la zona
    pp = next((r for r in M.get("subambientes", []) if r["nombre"] == "Pasillo_Profesores"), None)
    if pp:
        sc.camera = camara("Cam_Profes", (sum(pp["x"]) / 2, pp["y"][1] - 0.4, 1.6), (math.radians(88), 0, math.pi), lente=14)
        sc.render.filepath = os.path.join(carpeta, "pabellon_profesores.jpg")
        bpy.ops.render.render(write_still=True)

    # mitad del pasillo mirando al fondo (cabinas de madera)
    sc.camera = camara("Cam_Fondo", (1.2, L - 22, 1.65), (math.radians(88), 0, math.radians(3)), lente=18)
    sc.render.filepath = os.path.join(carpeta, "pabellon_fondo.jpg")
    bpy.ops.render.render(write_still=True)

    e = M["escalera"]
    # desde arriba de la caja de escalera, mirando hacia abajo
    sc.camera = camara("Cam_Escalera", (-A / 2 - 1.0, -fd / 2, H - 0.4),
                       (math.radians(30), 0, math.pi / 2), lente=12)
    for ob in sc.objects:
        if ob.name.startswith("Techo_Escalera"):
            ob.hide_render = True
    sc.render.filepath = os.path.join(carpeta, "pabellon_escalera.jpg")
    bpy.ops.render.render(write_still=True)

    aula = next((R for R in M["ambientes"] if R["tipo"] == "aula"), None)
    if aula:
        s = -1 if aula["lado"] == "izq" else 1
        y = aula["desde"] + 0.6 if aula.get("frente", "fin") == "fin" else aula["desde"] + aula["largo"] - 0.6
        giro = 0 if aula.get("frente", "fin") == "fin" else math.pi
        sc.camera = camara("Cam_Aula", (s * (A / 2 + F / 2), y, 1.7), (math.radians(85), 0, giro), lente=14)
        sc.render.filepath = os.path.join(carpeta, "pabellon_aula.jpg")
        bpy.ops.render.render(write_still=True)

    lab = next((R for R in M["ambientes"] if R["tipo"] == "laboratorio"), None)
    if lab:
        s = -1 if lab["lado"] == "izq" else 1
        y = lab["desde"] + 0.6 if lab.get("frente", "fin") == "fin" else lab["desde"] + lab["largo"] - 0.6
        giro = 0 if lab.get("frente", "fin") == "fin" else math.pi
        sc.camera = camara("Cam_Lab", (s * (A / 2 + F / 2), y, 1.7), (math.radians(85), 0, giro), lente=14)
        sc.render.filepath = os.path.join(carpeta, "pabellon_laboratorio.jpg")
        bpy.ops.render.render(write_still=True)


# ---------------- principal ----------------
def main():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)

    for R in M["ambientes"]:
        ambiente(R)
    for r in M.get("subambientes", []):
        subambiente(r)
    for i, w in enumerate(M.get("muros_internos", [])):
        muro_interno(i, w)
    for c in M.get("cabinas", []):
        cabina(c)
    fachada("Muro_Fachada_Inicio", 0.0, "inicio")
    fachada("Muro_Fachada_Fin", L, "fin")
    estructura()
    escalera()
    ladrillo_por_fuera()

    mx0, mz0 = motor(-A / 2, L)
    mx1, mz1 = motor(A / 2, 0)
    datos.insert(0, "pasillo %.3f %.3f %.3f %.3f" % (mx0, mz0, mx1, mz1))
    datos.insert(0, "techo %.3f" % H)

    os.makedirs(SALIDA, exist_ok=True)
    ruta = os.path.join(SALIDA, "pabellon.glb")
    try:
        bpy.ops.export_scene.gltf(filepath=ruta, export_format='GLB', export_yup=True, export_apply=True,
                                  export_cameras=False, export_lights=False)
    except TypeError:
        bpy.ops.export_scene.gltf(filepath=ruta, export_format='GLB')
    with open(os.path.join(SALIDA, "pabellon_datos.txt"), "w", encoding="utf-8") as f:
        f.write("# generado por herramientas/generar_pabellon.py (coordenadas del motor, metros)\n")
        f.write("\n".join(datos + luminarias) + "\n")

    tris = sum(sum(len(p.vertices) - 2 for p in ob.data.polygons) for ob in bpy.data.objects if ob.type == 'MESH')
    print("PABELLON: %d objetos, %d triangulos, %d luminarias -> %s" %
          (len(bpy.data.objects), tris, len(luminarias), ruta))

    if CARPETA_RENDER:
        renders(CARPETA_RENDER)


main()
