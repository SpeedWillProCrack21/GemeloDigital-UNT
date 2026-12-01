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
ladrillo *= np.array([0.80, 0.78, 0.84])          # mas oscuro y apagado, como en la foto 27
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


# ---------------- piso de afuera: dos losas del caminito de la foto 27 vistas desde arriba ----------------
def rectificar(img, esquinas, ancho, alto):
    H = cv2.getPerspectiveTransform(np.float32(esquinas), np.float32([(0, 0), (ancho, 0), (ancho, alto), (0, alto)]))
    return cv2.warpPerspective(img, H, (ancho, alto), flags=cv2.INTER_CUBIC)


calle = foto(27)
losa_a = parejo(rectificar(calle, [(112, 1062), (302, 1060), (252, 1236), (24, 1240)], 500, 500), 70)
losa_b = parejo(rectificar(calle, [(336, 1060), (524, 1058), (556, 1230), (290, 1236)], 500, 500), 70)
tono_losa = (losa_a.reshape(-1, 3).mean(0) + losa_b.reshape(-1, 3).mean(0)) / 2 * np.array([0.94, 0.95, 0.96])
concreto = np.zeros((lado, lado, 3), np.float32)
for i in range(2):
    for j in range(2):
        pieza = (losa_a, losa_b)[(i + j) % 2]
        if i:
            pieza = pieza[::-1]
        if j:
            pieza = pieza[:, ::-1]
        pieza = cv2.resize(pieza.astype(np.float32), (512, 512))
        pieza = pieza - pieza.reshape(-1, 3).mean(0) + tono_losa * (0.95 + 0.1 * azar.rand())
        concreto[i * 512:(i + 1) * 512, j * 512:(j + 1) * 512] = pieza
for k in (0, 512):                                    # juntas entre losas
    concreto[k:k + 5, :] *= 0.62
    concreto[:, k:k + 5] *= 0.62
guardar("concreto", concreto, None, 0.2, 0.85)

tierra = parejo(calle[1150:1275, 668:793], 25)
tierra = cv2.resize(tierra.astype(np.float32), (512, 512), interpolation=cv2.INTER_CUBIC)
guardar("tierra", sin_costura(tierra, 70) * 0.94, None, 0.4, 0.95)


# ---------------- pasto, corteza y racimos de hojas (tonos apagados) ----------------
def grano_suave(tam, sigma, sigma_y=None):
    """ruido que repite sin costura (filtrado en frecuencia), con desviacion 1"""
    sy = sigma_y or sigma
    fy, fx = np.fft.fftfreq(tam)[:, None], np.fft.fftfreq(tam)[None, :]
    f = np.fft.fft2(azar.randn(tam, tam)) * np.exp(-2 * np.pi ** 2 * ((fx * sigma) ** 2 + (fy * sy) ** 2))
    r = np.real(np.fft.ifft2(f)).astype(np.float32)
    return (r - r.mean()) / r.std()


pasto = np.zeros((lado, lado, 3), np.float32) + np.array([54, 94, 82], np.float32)
pasto *= (1 + 0.10 * grano_suave(lado, 30) + 0.12 * grano_suave(lado, 1.2))[:, :, None]
seco = np.clip(grano_suave(lado, 55) - 0.4, 0, 1)[:, :, None]
pasto = pasto * (1 - seco * 0.6) + np.array([92, 122, 138], np.float32) * seco * 0.6      # manchas secas
for _ in range(9000):                                   # briznas
    x, y = azar.randint(lado), azar.randint(lado)
    c = (40 + azar.randint(30), 88 + azar.randint(50), 80 + azar.randint(40))
    cv2.line(pasto, (x, y), (x + azar.randint(-4, 5), y - azar.randint(3, 11)), c, 1, cv2.LINE_AA)
guardar("pasto", pasto, None, 0.3, 0.95)

fibra = grano_suave(512, 1.5, 14)
guardar("corteza", np.array([66, 82, 96], np.float32)[None, None, :] * (1 + 0.22 * fibra)[:, :, None], fibra, 0.6, 0.95)


def racimo(nombre, colores, cuantas, largo, flores=None):
    """muchas hojas sueltas sobre fondo transparente: con esto las copas se ven caladas"""
    color = np.zeros((512, 512, 3), np.uint8)
    color[:] = colores[0]
    alfa = np.zeros((512, 512), np.uint8)

    def hoja(cx, cy, l, ang, c):
        eje = (int(l), int(l * 0.46))
        cv2.ellipse(color, (cx, cy), eje, ang, 0, 360, c, -1, cv2.LINE_AA)
        cv2.ellipse(alfa, (cx, cy), eje, ang, 0, 360, 255, -1, cv2.LINE_AA)
        dx, dy = np.cos(np.radians(ang)) * l, np.sin(np.radians(ang)) * l
        cv2.line(color, (int(cx - dx), int(cy - dy)), (int(cx + dx), int(cy + dy)), tuple(int(v * 1.25) for v in c), 1, cv2.LINE_AA)
    for _ in range(cuantas):
        r, a = 225 * np.sqrt(azar.rand()), azar.rand() * 2 * np.pi
        base = colores[azar.randint(len(colores))]
        k = 0.8 + 0.4 * azar.rand()
        hoja(int(256 + r * np.cos(a)), int(256 + r * np.sin(a)), largo * (0.7 + 0.6 * azar.rand()), azar.rand() * 180,
             tuple(int(min(255, v * k)) for v in base))
    if flores:
        for _ in range(38):
            r, a = 200 * np.sqrt(azar.rand()), azar.rand() * 2 * np.pi
            cx, cy = int(256 + r * np.cos(a)), int(256 + r * np.sin(a))
            for p in range(5):
                hoja(cx + int(9 * np.cos(p * 1.256)), cy + int(9 * np.sin(p * 1.256)), 10, p * 72, flores)
    cv2.imwrite(DESTINO + nombre + ".png", np.dstack([color, alfa]))


racimo("hojas", [(38, 72, 58), (46, 86, 68), (30, 60, 46), (52, 96, 86)], 460, 25)
racimo("hojas_flor", [(58, 92, 78), (68, 104, 88), (48, 80, 66)], 190, 22, flores=(128, 92, 190))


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
