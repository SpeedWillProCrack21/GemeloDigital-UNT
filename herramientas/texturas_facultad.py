# Texturas de la facultad sacadas de las fotos de referencias/facultad/: ladrillo caravista y mayolicas armados
# con piezas recortadas de las fotos (asi repiten sin costura), terrazo de la escalera y los carteles.
# py herramientas/texturas_facultad.py

import cv2
import numpy as np

FOTOS = "referencias/facultad/fac_%02d.jpg"
DESTINO = "GemeloDigital/recursos/texturas/"
azar = np.random.RandomState(11)


def foto(n):
    return cv2.imread(FOTOS % n)


def guardar(nombre, color, altura=None, fuerza=0.25, rugosidad=0.75):
    cv2.imwrite(DESTINO + nombre + "_diff.jpg", np.clip(color, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
    if altura is None:
        altura = cv2.cvtColor(np.clip(color, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32) / 40.0
    dx = (np.roll(altura, -1, 1) - np.roll(altura, 1, 1)) * fuerza
    dy = (np.roll(altura, -1, 0) - np.roll(altura, 1, 0)) * fuerza
    n = np.dstack([-dx, dy, np.ones_like(dx)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    cv2.imwrite(DESTINO + nombre + "_nor.jpg", ((n[:, :, ::-1] * 0.5 + 0.5) * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
    cv2.imwrite(DESTINO + nombre + "_rough.jpg", np.full((256, 256), int(rugosidad * 255), np.uint8))


def parejo(img, sigma=40):
    """quita las diferencias de luz de la foto y deja el detalle"""
    f = img.astype(np.float32)
    return f - cv2.GaussianBlur(f, (0, 0), sigma) + f.reshape(-1, 3).mean(0)


# ---------------- ladrillo: 16 hiladas de 7.5 cm, soga (24 cm) y cabeza (12 cm) alternadas ----------------
# la textura cubre 1.2 x 1.2 m
lado = 1024
px = lado / 1.2
base = foto(25)
zona = np.clip(parejo(base[330:760, 150:800], 60), 0, 255).astype(np.uint8)
junta = int(0.010 * px)
mortero = np.percentile(zona.reshape(-1, 3), 88, axis=0)
color_medio = np.median(zona.reshape(-1, 3), 0)
ladrillo = np.zeros((lado, lado, 3), np.float32) + mortero * 0.92
alto_h = lado // 16
relieve = np.zeros((lado, lado), np.float32)
# franjas limpias dentro de una hilada de la foto (para rellenar cada pieza con ladrillo real)
filas_foto = [y for y in range(0, zona.shape[0] - 22, 4)]
puntaje = [zona[y:y + 20].reshape(-1, 3).std(0).mean() for y in filas_foto]
buenas = [filas_foto[i] for i in np.argsort(puntaje)[:30]]
for fila in range(16):
    x = -int(azar.randint(0, 2) * 0.06 * px) - (fila % 2) * int(0.19 * px)
    largo_i = fila % 2
    while x < lado:
        ancho = int((0.24 if largo_i % 2 == 0 else 0.12) * px)
        largo_i += 1
        y0, y1 = fila * alto_h + junta // 2, (fila + 1) * alto_h - junta // 2
        w = ancho - junta
        yf = buenas[azar.randint(len(buenas))]
        xf = azar.randint(0, zona.shape[1] - 150)
        parche = cv2.resize(zona[yf:yf + 20, xf:xf + int(150 * w / int(0.23 * px))], (w, y1 - y0)).astype(np.float32)
        parche = parche - parche.reshape(-1, 3).mean(0) + color_medio * (0.92 + 0.14 * azar.rand())
        for dx_ in range(w):
            cx = (x + junta // 2 + dx_) % lado
            ladrillo[y0:y1, cx] = parche[:, dx_]
            relieve[y0:y1, cx] = 3.0
        x += ancho
guardar("ladrillo", ladrillo, cv2.GaussianBlur(relieve, (0, 0), 1.5), 0.6, 0.85)

# ---------------- mayolica: piezas de 15 x 30 cm en columnas trabadas; la textura cubre 1.2 x 1.2 m ----------------
origen = foto(17)
cajas = [(249, 408, 354, 627), (365, 412, 472, 630), (592, 415, 708, 635),
         (249, 525, 354, 740), (362, 640, 470, 850), (477, 530, 586, 745)]
piezas = [parejo(origen[y0 + 8:y1 - 8, x0 + 6:x1 - 6], 50) for x0, y0, x1, y1 in cajas]
medio = np.median(np.concatenate([p.reshape(-1, 3) for p in piezas]), 0)
aw, ah = lado // 8, lado // 4
mayolica = np.zeros((lado, lado, 3), np.float32) + np.array([118, 122, 128], np.float32)
alt = np.zeros((lado, lado), np.float32)
for col in range(8):
    corrimiento = (col % 2) * ah // 2
    for fila in range(4):
        p = piezas[azar.randint(len(piezas))]
        p = cv2.resize(p, (aw - 3, ah - 3)).astype(np.float32)
        p = p - p.reshape(-1, 3).mean(0) + medio * (0.93 + 0.14 * azar.rand())
        ys = (np.arange(ah - 3) + fila * ah + corrimiento + 1) % lado
        mayolica[ys[:, None], np.arange(col * aw + 1, col * aw + aw - 2)[None, :]] = p
        alt[ys[:, None], np.arange(col * aw + 1, col * aw + aw - 2)[None, :]] = 2.0 + cv2.cvtColor(p.astype(np.float32), cv2.COLOR_BGR2GRAY) / 25.0
guardar("mayolica", mayolica * np.array([1.06, 1.2, 1.28]), alt, 0.35, 0.25)


# ---------------- terrazo granitico de la escalera: de la foto del descanso, sin costura ----------------
def sin_costura(img, borde):
    """mezcla los bordes con la imagen desplazada media textura, para que repita sin que se note"""
    f = img.astype(np.float32)
    h, w = f.shape[:2]
    corrida = np.roll(np.roll(f, h // 2, 0), w // 2, 1)
    y, x = np.mgrid[0:h, 0:w]
    k = np.clip(np.minimum(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y)) / borde, 0, 1)[:, :, None]
    return f * k + corrida * (1 - k)


g = foto(4)
h, w = g.shape[:2]
l = int(min(h, w) * 0.72)
corte = g[(h - l) // 2:(h + l) // 2, (w - l) // 2:(w + l) // 2]
granito = sin_costura(cv2.resize(parejo(corte, 45).astype(np.float32), (lado, lado)), 90)
guardar("granito_escalera", granito, None, 0.12, 0.35)


# ---------------- carteles: recorte corrigiendo la perspectiva ----------------
def cartel(nombre, n, esquinas, ancho, alto):
    """esquinas: arriba-izq, arriba-der, abajo-der, abajo-izq en la foto"""
    H = cv2.getPerspectiveTransform(np.float32(esquinas), np.float32([(0, 0), (ancho, 0), (ancho, alto), (0, alto)]))
    cv2.imwrite(DESTINO + nombre + ".jpg", cv2.warpPerspective(foto(n), H, (ancho, alto), flags=cv2.INTER_CUBIC),
                [cv2.IMWRITE_JPEG_QUALITY, 93])


cartel("cartel_escuela", 22, [(350, 413), (628, 339), (630, 436), (350, 497)], 1024, 300)
cartel("cartel_bicentenario", 19, [(186, 38), (512, 44), (505, 492), (150, 481)], 512, 720)
cartel("cartel_horario", 22, [(398, 889), (449, 889), (449, 980), (398, 978)], 256, 450)
print("texturas de la facultad guardadas en", DESTINO)
