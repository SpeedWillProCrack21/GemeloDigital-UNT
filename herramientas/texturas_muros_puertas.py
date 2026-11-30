# Texturas de las puertas (madera) y de las paredes (pintura) del pabellon. La veta y el color de la madera
# salen de la puerta de foto_04; la pintura es un enlucido con los tonos de las paredes del pabellon.
# py herramientas/texturas_muros_puertas.py

import cv2
import numpy as np

TAM = 1024
DESTINO = "GemeloDigital/recursos/texturas/"
azar = np.random.RandomState(7)


def ruido(sigma_x, sigma_y):
    """ruido suave que se repite sin costura (filtrado en frecuencia), con desviacion 1"""
    f = np.fft.fft2(azar.randn(TAM, TAM))
    fy = np.fft.fftfreq(TAM)[:, None]
    fx = np.fft.fftfreq(TAM)[None, :]
    f *= np.exp(-2 * (np.pi ** 2) * ((fx * sigma_x) ** 2 + (fy * sigma_y) ** 2))
    r = np.real(np.fft.ifft2(f))
    return (r - r.mean()) / r.std()


def guardar(nombre, color, altura, fuerza, rugosidad):
    cv2.imwrite(DESTINO + nombre + "_diff.jpg", np.clip(color, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
    dx = (np.roll(altura, -1, 1) - np.roll(altura, 1, 1)) * fuerza
    dy = (np.roll(altura, -1, 0) - np.roll(altura, 1, 0)) * fuerza
    n = np.dstack([-dx, dy, np.ones_like(dx)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    cv2.imwrite(DESTINO + nombre + "_nor.jpg", ((n[:, :, ::-1] * 0.5 + 0.5) * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
    cv2.imwrite(DESTINO + nombre + "_rough.jpg", np.full((256, 256), int(rugosidad * 255), np.uint8))


# ---- madera: se toman franjas de las tablas de la foto (sin las juntas, que van modeladas)
foto = cv2.imread("referencias/pabellon/foto_04.jpg")
tablas = foto[660:1060, 474:668]
gris = cv2.cvtColor(tablas, cv2.COLOR_BGR2GRAY).astype(np.float32)
columnas = gris.mean(0)
limpias = np.nonzero(columnas > np.percentile(columnas, 30))[0]       # fuera las columnas oscuras de las juntas
franja = tablas[:, limpias].astype(np.float32)
detalle = franja - cv2.GaussianBlur(franja, (0, 0), 18)               # veta, sin la iluminacion de la foto
tono = np.median(franja.reshape(-1, 3), 0) * 1.45
veta = np.concatenate([detalle, detalle[::-1]], 0)                    # espejada: repite sin costura
veta = cv2.resize(veta, (veta.shape[1] * 3, TAM), interpolation=cv2.INTER_CUBIC)
while veta.shape[1] < TAM:
    veta = np.concatenate([veta, veta[:, ::-1]], 1)
veta = veta[:, :TAM]
fina = ruido(1.2, 40)                                                 # fibras largas verticales
ancha = ruido(10, 160)
madera = tono[None, None, :] * (1 + 0.075 * fina + 0.09 * ancha)[:, :, None] + veta * 1.4
guardar("madera_puerta", madera, fina * 0.35 + veta.mean(2) * 0.02, 0.25, 0.35)
guardar("madera_cabina", madera * 0.45, fina * 0.35, 0.25, 0.55)

# ---- paredes: pintura sobre enlucido, con manchas muy suaves y grano
manchas, grano = ruido(55, 55), ruido(2.2, 2.2)
for nombre, rgb in (("pared", (222, 216, 190)), ("zocalo", (178, 164, 130))):
    c = np.array(rgb[::-1], np.float32)[None, None, :] * (1 + 0.012 * manchas + 0.007 * grano)[:, :, None]
    guardar(nombre, c, grano + 0.4 * ruido(9, 9), 0.07, 0.75)

# ---- guardapolvo de granito al pie de los muros
c = 78 + 20 * ruido(1.5, 1.5) + 8 * ruido(14, 14)
guardar("granito", np.dstack([c, c * 1.01, c * 1.02]), ruido(1.5, 1.5), 0.1, 0.3)
print("texturas guardadas en", DESTINO)
