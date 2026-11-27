# Seis formas de la boca (blend shapes) para hablar: cada una guarda cuanto se mueve cada vertice desde la
# cara en reposo. En el motor se mezclan: posicion = base + suma(peso_i * delta_i), antes del esqueleto.
# Cada forma se arma con tres movimientos simples:
#   mandibula: los vertices de abajo de la linea de la boca giran alrededor de la articulacion (delante de la
#              oreja); el labio de abajo y los dientes de abajo giran enteros;
#   comisuras: se corren hacia afuera (sonrisa) o hacia adentro (O, U);
#   labios:    se adelantan (O, U) o el de abajo sube (M, B, P y F, V).
# Lo usa rig_escaneo.py (con --visemas) despues de poner los pesos.

import numpy as np

# nombre: (grados de mandibula, comisuras afuera m, labios adelante m, labio de abajo arriba m, labio de abajo atras m)
FORMAS = [
    ("MBP", 0.0, -0.001, 0.001, 0.0015, 0.0),
    ("A", 10.0, 0.002, 0.0, 0.0, 0.0),
    ("E_I", 5.0, 0.007, 0.0, 0.0, 0.0),
    ("O", 9.0, -0.006, 0.004, 0.0, 0.0),
    ("U", 4.0, -0.009, 0.007, 0.0, 0.0),
    ("F_V", 3.0, 0.0, 0.0, 0.003, 0.004),
]


def suave(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def pesos_boca(ob, cara):
    """peso de cada vertice para la mandibula, cada comisura y los labios"""
    me = ob.data
    V = np.array([v.co[:] for v in me.vertices])
    n = len(V)

    def grupo(nombre):
        w = np.zeros(n)
        if nombre in ob.vertex_groups:
            gi = ob.vertex_groups[nombre].index
            for v in me.vertices:
                for g in v.groups:
                    if g.group == gi:
                        w[v.index] = g.weight
        return w
    nombres = [m.name.split(".")[0] for m in me.materials]
    interior = np.zeros(n, bool)
    for p in me.polygons:
        if nombres[p.material_index] in ("Boca", "Dientes"):
            interior[list(p.vertices)] = True
    labio = np.maximum(grupo("labio_inf"), grupo("dientes_inf"))

    x0, yb, boca, menton = cara.get("x0", 0.0), cara["yb"], cara["boca"], cara["menton"]
    x, y, z = V[:, 0], V[:, 1], V[:, 2]
    # mandibula: abajo de la boca, adelante, sin el cuello ni los costados
    mand = (suave(boca + 0.004, boca - 0.004, z) * suave(menton - 0.035, menton - 0.005, z)
            * suave(0.075, 0.045, np.abs(x - x0)) * suave(yb + 0.10, yb + 0.06, y))
    # junto al corte de los labios manda el grupo del labio de abajo (si no, se arrastra el de arriba)
    ancho = 0.5 * abs(cara["comisuras"][0] - cara["comisuras"][1]) + 0.006
    cerca = (np.abs(x - x0) < ancho) & (np.abs(z - boca) < 0.012) & (y < yb + 0.03)
    # la linea del corte sale de los vertices del labio de abajo; los del labio de arriba estan en el mismo
    # lugar pero no son del grupo, asi que solo baja lo que esta debajo de esa linea o es del grupo
    linea = labio > 0.5
    if linea.sum() >= 2:
        orden = np.argsort(x[linea])
        z_linea = np.interp(x, x[linea][orden], z[linea][orden])
    else:
        z_linea = np.full(n, boca)
    mand[cerca] = np.maximum(labio[cerca], (z[cerca] < z_linea[cerca] - 0.001).astype(float))
    mand = np.maximum(mand, labio)
    comisuras = []
    for xc in cara["comisuras"]:
        d2 = (x - xc) ** 2 + (y - (yb + 0.012)) ** 2 + (z - boca) ** 2
        comisuras.append((np.exp(-d2 / (2 * 0.012 ** 2)) * (y < yb + 0.04), np.sign(xc - x0)))
    labios = np.exp(-((x - x0) / 0.03) ** 2 - ((z - boca) / 0.015) ** 2) * (y < yb + 0.03)
    return V, mand, comisuras, labios, labio, x0, yb, boca


def poner_visemas(ob, cara):
    V, mand, comisuras, labios, labio, x0, yb, boca = pesos_boca(ob, cara)
    giro = np.array([x0, yb + 0.085, boca + 0.022])          # articulacion (la misma que el hueso)
    ob.shape_key_add(name="Basis", from_mix=False)
    for nombre, grados, afuera, adelante, sube, atras in FORMAS:
        a = np.radians(grados)
        d = V - giro
        rot = np.stack([d[:, 0], d[:, 1] * np.cos(a) - d[:, 2] * np.sin(a), d[:, 1] * np.sin(a) + d[:, 2] * np.cos(a)], 1)
        delta = (rot - d) * mand[:, None]
        for w, lado in comisuras:
            delta[:, 0] += w * lado * afuera
        # adelante es -y; al adelantar, los labios tambien se juntan hacia el centro
        delta[:, 1] -= labios * adelante
        delta[:, 0] -= labios * (V[:, 0] - x0) * (adelante * 8)
        delta[:, 2] += labio * sube
        delta[:, 1] += labio * atras
        kb = ob.shape_key_add(name=nombre, from_mix=False)
        co = (V + delta).ravel()
        kb.data.foreach_set("co", co)
        print("  visema %-4s: se mueven %d vertices (hasta %.1f mm)" %
              (nombre, int((np.linalg.norm(delta, axis=1) > 1e-4).sum()), 1000 * np.linalg.norm(delta, axis=1).max()))
