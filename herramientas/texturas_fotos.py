# Texturas desde las fotos del pabellon: perspectiva, color, repeticion y mapas de normales y rugosidad.
# py herramientas/texturas_fotos.py referencias/pabellon GemeloDigital/recursos/texturas
import os
import sys

import cv2
import numpy as np

FOTOS = sys.argv[1] if len(sys.argv) > 1 else "referencias/pabellon"
SALIDA = sys.argv[2] if len(sys.argv) > 2 else "GemeloDigital/recursos/texturas"

# esquinas de baldosas (sup-izq, sup-der, inf-der, inf-izq) marcadas a mano sobre foto_34
BALDOSAS = [
    ("foto_34.jpg", [(197, 185), (625, 195), (670, 585), (197, 590)]),
    ("foto_34.jpg", [(197, 590), (670, 585), (722, 1050), (195, 1075)]),
]


def rectificar(foto, esquinas, lado, borde=8):
    """lleva el cuadrilatero de la baldosa a un cuadrado (homografia) sin la junta"""
    img = cv2.imread(os.path.join(FOTOS, foto))
    src = np.float32(esquinas)
    dst = np.float32([[-borde, -borde], [lado + borde, -borde], [lado + borde, lado + borde], [-borde, lado + borde]])
    H = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(img, H, (lado, lado), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)


def aplanar_luz(img):
    """divide entre la iluminacion de baja frecuencia para quitar reflejos y degradados"""
    f = img.astype(np.float32) + 1.0
    luz = cv2.GaussianBlur(f, (0, 0), img.shape[0] / 8)
    return f / luz * luz.reshape(-1, 3).mean(0)


def igualar(img, media, desv):
    f = img.astype(np.float32)
    m, d = f.reshape(-1, 3).mean(0), f.reshape(-1, 3).std(0) + 1e-3
    return np.clip((f - m) / d * desv + media, 0, 255)


def junta(lado_tex, n, ancho):
    """mascara 1 en la baldosa, 0 en la junta; las juntas caen en los bordes para que repita sin costura"""
    m = np.ones((lado_tex, lado_tex), np.float32)
    paso = lado_tex // n
    for k in range(n + 1):
        c = k * paso
        m[max(0, c - ancho // 2):c + ancho // 2, :] = 0
        m[:, max(0, c - ancho // 2):c + ancho // 2] = 0
    return cv2.GaussianBlur(m, (0, 0), ancho / 4)


def normales(altura, fuerza):
    # diferencias centrales con vuelta en los bordes (la textura se repite)
    gx = (np.roll(altura, -1, 1) - np.roll(altura, 1, 1)) * 0.5
    gy = (np.roll(altura, -1, 0) - np.roll(altura, 1, 0)) * 0.5
    n = np.dstack([-gx * fuerza, gy * fuerza, np.ones_like(altura)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    # OpenCV guarda en BGR: z, y, x
    return ((n[:, :, ::-1] * 0.5 + 0.5) * 255).astype(np.uint8)


def piso_terrazo(lado_tex=2048):
    lado = lado_tex // 2
    tiles = [aplanar_luz(rectificar(f, e, lado)) for f, e in BALDOSAS]
    ref = np.concatenate([t.reshape(-1, 3) for t in tiles])
    media, desv = ref.mean(0), ref.std(0)
    a, b = [igualar(t, media, desv) for t in tiles]
    # 2x2 baldosas, giradas para que no se note la repeticion
    tex = np.vstack([np.hstack([a, b]), np.hstack([np.rot90(b, 2), np.rot90(a, 1)])])

    m = junta(lado_tex, 2, 8)
    color_junta = np.array([118, 124, 122], np.float32)      # BGR, gris de la junta en foto_34
    tex = tex * m[:, :, None] + color_junta * (1 - m[:, :, None])
    cv2.imwrite(os.path.join(SALIDA, "piso_terrazo_diff.jpg"), tex.astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 90])

    lum = cv2.cvtColor(tex.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    altura = 0.85 * m + 0.15 * lum
    cv2.imwrite(os.path.join(SALIDA, "piso_terrazo_nor.jpg"), normales(altura, 4.0), [cv2.IMWRITE_JPEG_QUALITY, 92])
    # terrazo pulido: poco rugoso; la junta y los granos oscuros, mas
    rug = 0.25 + 0.55 * (1 - m) + 0.1 * (1 - lum)
    cv2.imwrite(os.path.join(SALIDA, "piso_terrazo_rough.jpg"), (np.clip(rug, 0, 1) * 255).astype(np.uint8),
                [cv2.IMWRITE_JPEG_QUALITY, 92])
    print("piso_terrazo: %dx%d px = 2x2 baldosas de 0.4 m" % (lado_tex, lado_tex))


if __name__ == "__main__":
    os.makedirs(SALIDA, exist_ok=True)
    piso_terrazo()
