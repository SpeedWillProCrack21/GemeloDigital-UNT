# Pabellon de Informatica generado desde referencias/medidas.json
# blender --background --factory-startup --python herramientas/generar_pabellon.py -- referencias/medidas.json GemeloDigital/recursos/pabellon [--render docs/img]
#
# Ejes en Blender: X a lo ancho, Y a lo largo del pasillo (Y=0 en la entrada), Z arriba.
# El exportador glTF pasa a Y arriba: (x, y, z) -> (x, z, -y).

import bpy
import bmesh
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
    "Cesped": ((0.28, 0.48, 0.22, 1), 0.9),
    "ZonaSegura": ((0.05, 0.62, 0.25, 1), 0.7),
    "ZonaSeguraFondo": ((0.72, 0.86, 0.66, 1), 0.8),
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
        bloque("Tarima_" + nom, xi0, t0, 0.0, xi1, t1, zt, "Tarima")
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
        hojas("Salida_" + sal["nombre"], True, y, sal["x"], w, h, lado, 2)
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

    bloque("Piso_Descanso", xi, -fd, -0.2, A / 2, 0.0, 0.0, "Piso")
    bm = bmesh.new()
    for k in range(pisos):
        z = -k * alto
        for i in range(n - 1):
            top = z - (i + 1) * r
            caja(bm, xi - (i + 1) * h, t1[0], top - 0.25, xi - i * h, t1[1], top)
        for j in range(n - 1):
            top = z - n * r - (j + 1) * r
            caja(bm, xl + j * h, t2[0], top - 0.25, xl + (j + 1) * h, t2[1], top)
        caja(bm, xf, -fd + e, z - n * r - 0.2, xl, -e, z - n * r)
    objeto("Escalera", malla("Escalera", bm, ["Tarima"]))

    # descansos de los pisos de abajo; el del primero cubre toda la caja
    for k in range(1, pisos + 1):
        z = -k * alto
        x0 = xf if k == pisos else xi
        bloque("Piso_Descanso_%d" % (3 - k), x0, -fd, z - 0.2, A / 2, 0.0, z, "Piso")
        luminaria("Descanso_Piso%d" % (3 - k), "Luminaria_Descanso_%d" % (3 - k), 0.0, -fd / 2, z + 3.2)

    bloque("Muro_Escalera_Ojo", xl, t1[1], zb, xi, t2[0], 1.0, "Pared")
    bloque("Baranda_Descanso", xi - 0.05, t2[0], 0.0, xi + 0.05, 0.0, 1.0, "Metal")
    bloque("Muro_Escalera_Lado", xf - T, -fd, zb, xf, 0.0, H, "Pared")
    bloque("Muro_Descanso_Lado", A / 2, -fd, zb, A / 2 + T, 0.0, H, "Pared")
    bloque("Techo_Escalera", xf - T, -fd - T, H, A / 2 + T, -e, H + G["grosor_losa"], "Techo")
    luminaria("Descanso", "Luminaria_Descanso", 0.0, -fd / 2)

    # muro del lado de los pasillos de abajo (arriba lo cierra la fachada del tercer piso)
    bloque("Muro_Escalera_Frente", xf - T, -e, zb, A / 2 + T, e, -0.2, "Pared")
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
    for nom, a, b, z0, z1 in (("Izq", xf - T, u0, zb, H), ("Der", u1, A / 2 + T, zb, H), ("Dintel", u0, u1, zd, H)):
        bloque("Muro_Escalera_Fondo_" + nom, a, -fd - T, z0, b, -fd, z1, "Pared")
    # dos hojas abiertas hacia afuera
    for d, bis in ((-1, u0), (1, u1)):
        bloque("Puerta_Calle_%d" % (d + 2), bis, -fd - T - s["ancho"] / 2, zb, bis - d * 0.05, -fd - T, zd, "Puerta")
    marco("Marco_Salida_Calle", True, -fd - T / 2, u0, u1, zb, zd, 1)
    bloque("Letrero_Salida", s["x"] - 0.4, -fd, zd + 0.15, s["x"] + 0.4, -fd + 0.03, zd + 0.45, "Letrero")
    # patio de afuera: vereda, jardin y las zonas seguras donde se reune la gente
    bloque("Vereda_Salida", xf - 5.0, -fd - 5.0, zb - 0.2, A / 2 + 9.0, -fd - T, zb, "Vereda")
    bloque("Jardin_Patio", xf - 5.0, -fd - 24.0, zb - 0.22, A / 2 + 9.0, -fd - 5.0, zb - 0.01, "Cesped")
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


def zona_segura(n, x, y, z, radio):
    """circulo pintado en el piso con su poste y letrero"""
    nom = "Zona_Segura_%d" % n
    bm = bmesh.new()
    lados = 40
    for r0, r1, alto, mat in ((radio - 0.35, radio, 0.04, 0), (0.0, radio - 0.35, 0.02, 1)):
        for i in range(lados):
            a0, a1 = 2 * math.pi * i / lados, 2 * math.pi * (i + 1) / lados
            pts = [(x + r1 * math.cos(a0), y + r1 * math.sin(a0)), (x + r1 * math.cos(a1), y + r1 * math.sin(a1)),
                   (x + r0 * math.cos(a1), y + r0 * math.sin(a1)), (x + r0 * math.cos(a0), y + r0 * math.sin(a0))]
            if r0 == 0.0:
                pts = pts[:2] + [(x, y)]
            bm.faces.new([bm.verts.new((px, py, z + alto)) for px, py in pts]).material_index = mat
    objeto(nom, malla(nom, bm, ["ZonaSegura", "ZonaSeguraFondo"]))
    yp = y - radio - 0.2
    bloque(nom + "_Poste", x - 0.05, yp - 0.05, z, x + 0.05, yp + 0.05, z + 1.9, "Metal")
    bloque(nom + "_Tablero", x - 1.15, yp - 0.04, z + 1.9, x + 1.15, yp + 0.04, z + 2.6, "ZonaSegura")
    cu = bpy.data.curves.new(nom + "_texto", 'FONT')
    cu.body, cu.size, cu.align_x, cu.align_y = "ZONA SEGURA", 0.28, 'CENTER', 'CENTER'
    ob = bpy.data.objects.new(nom + "_texto", cu)
    bpy.context.scene.collection.objects.link(ob)
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(ob)
    bm = bmesh.new()
    for pol in me.polygons:            # el texto mira hacia el edificio (+Y)
        q = [me.vertices[i].co for i in pol.vertices]
        bm.faces.new([bm.verts.new((x - v.x, yp + 0.06, z + 2.25 + v.y)) for v in q])
    objeto(nom + "_Letras", malla(nom + "_Letras", bm, ["Luminaria"]))
    mx, mz = motor(x, y)
    datos.append("zona_segura %.3f %.3f %.3f %.3f" % (mx, z, mz, radio - 0.5))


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
