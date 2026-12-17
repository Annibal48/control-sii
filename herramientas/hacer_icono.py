"""Genera el icono de Control SII sin librerías externas.

    python herramientas/hacer_icono.py

Escribe src/controlsii/ventana/icono.ico (16 a 256 píxeles, el de la ventana y los accesos directos) y docs/icono.png
(el del README). La marca es un libro registro: una tabla con su fila de cabecera, en blanco sobre un cuadrado azul
tinta, y una señal verde de «cuadra». Es la misma que la de la barra lateral de la ventana (web/index.html).

Se dibuja en una rejilla de 28 unidades, como el SVG de la barra lateral. En los tamaños pequeños las líneas se ajustan
a píxeles enteros para que se vean nítidas; en los grandes, el borde se suaviza con varias muestras por píxel.
"""
import math
import os
import struct
import zlib

TINTA = (31, 78, 121)
BLANCO = (255, 255, 255)
VERDE = (46, 125, 79)
TAMANOS = (16, 20, 24, 32, 40, 48, 64, 128, 256)
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _redondeado(x0, y0, x1, y1, r):
    def dentro(x, y):
        if x < x0 or x > x1 or y < y0 or y > y1:
            return False
        cx, cy = min(max(x, x0 + r), x1 - r), min(max(y, y0 + r), y1 - r)
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
    return dentro


def _rect(x0, y0, x1, y1):
    return lambda x, y: x0 <= x <= x1 and y0 <= y <= y1


def _circulo(cx, cy, r):
    return lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def _trazo(puntos, grosor):
    """Línea quebrada de ese grosor con los extremos redondeados (la señal de «cuadra»)."""
    tramos = list(zip(puntos, puntos[1:]))
    medio = grosor / 2

    def dentro(x, y):
        for (ax, ay), (bx, by) in tramos:
            dx, dy = bx - ax, by - ay
            t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
            if math.hypot(x - ax - t * dx, y - ay - t * dy) <= medio:
                return True
        return False
    return dentro


def escena(s):
    """Capas (color, prueba de punto, caja) en coordenadas de píxel para un icono de s × s."""
    u = s / 28.0
    pequeno = s <= 48

    def px(v):  # en los tamaños pequeños, a píxel entero
        return round(v * u) if pequeno else v * u

    def grosor(v):
        return max(1, round(v * u)) if pequeno else v * u
    capas = [(TINTA, _redondeado(0, 0, s, s, 6.2 * u), (0, 0, s, s))]
    # la tabla: marco, fila de cabecera rellena y, si hay sitio, una raya entre filas y la columna de la izquierda
    x0, y0, x1, y1 = px(4), px(5), px(19), px(18)
    g = grosor(1.6)
    r = (round(1.8 * u) if s >= 24 else 0) if pequeno else 1.8 * u
    cab = y0 + (max(2, round(3.4 * u)) if pequeno else 3.4 * u)
    fuera, dentro = _redondeado(x0, y0, x1, y1, r), _redondeado(x0 + g, y0 + g, x1 - g, y1 - g, max(0, r - g))
    capas.append((BLANCO, lambda x, y: fuera(x, y) and not dentro(x, y), (x0, y0, x1, y1)))
    capas.append((BLANCO, _rect(x0, y0, x1, cab), (x0, y0, x1, cab)))
    if s > 20:
        if pequeno:  # rayas de píxeles enteros: el borde de arriba en una frontera de píxel
            fila, col = round((cab + y1 - g) / 2), x0 + round(4.5 * u)
            rayas = [(x0, fila, x1, fila + g), (col, cab, col + g, y1)]
        else:
            fila, col = (cab + y1) / 2, x0 + 4.5 * u
            rayas = [(x0, fila - g / 2, x1, fila + g / 2), (col - g / 2, cab, col + g / 2, y1)]
        for rc in rayas:
            capas.append((BLANCO, _rect(*rc), rc))
    # la señal verde de «cuadra», con un aro del color del fondo que la separa de la tabla; en los tamaños más
    # pequeños, algo mayor para que se vea la marca de dentro
    cx = cy = 19.6 * u
    rr, aro, trazo = (6.0 * u, 1.0 * u, 2.0 * u) if s <= 20 else (5.4 * u, 1.3 * u, 1.5 * u)
    caja = (cx - rr - aro - 1, cy - rr - aro - 1, cx + rr + aro + 1, cy + rr + aro + 1)
    capas.append((TINTA, _circulo(cx, cy, rr + aro), caja))
    capas.append((VERDE, _circulo(cx, cy, rr), caja))
    k = rr / (5.4 * u)  # la marca, a la escala del círculo
    puntos = [(cx - 2.5 * k * u, cy + 0.1 * k * u), (cx - 0.7 * k * u, cy + 1.9 * k * u), (cx + 2.6 * k * u, cy - 1.6 * k * u)]
    capas.append((BLANCO, _trazo(puntos, max(1.0, trazo)), caja))
    return capas


def pintar(s):
    """Imagen RGBA de s × s píxeles: lista de filas de tuplas (r, g, b, a)."""
    capas = escena(s)
    sub = 8 if s <= 64 else 4
    muestras = [((i + .5) / sub, (j + .5) / sub) for i in range(sub) for j in range(sub)]
    img = []
    for py in range(s):
        fila = []
        for px in range(s):
            col, alfa = [0.0, 0.0, 0.0], 0.0
            for color, dentro, (bx0, by0, bx1, by1) in capas:
                if px + 1 < bx0 or px > bx1 or py + 1 < by0 or py > by1:
                    continue
                esquinas = (dentro(px, py) and dentro(px + 1, py) and dentro(px, py + 1) and dentro(px + 1, py + 1)
                            and dentro(px + .5, py + .5))
                c = 1.0 if esquinas else sum(dentro(px + a, py + b) for a, b in muestras) / len(muestras)
                if c:
                    col = [color[k] * c + col[k] * (1 - c) for k in range(3)]
                    alfa = c + alfa * (1 - c)
            fila.append(tuple(round(v) for v in col) + (round(255 * alfa),))
        img.append(fila)
    return img


def png(img):
    alto, ancho = len(img), len(img[0])
    crudo = b''.join(b'\x00' + bytes(v for p in fila for v in p) for fila in img)

    def trozo(tipo, datos):
        return struct.pack('>I', len(datos)) + tipo + datos + struct.pack('>I', zlib.crc32(tipo + datos) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + trozo(b'IHDR', struct.pack('>IIBBBBB', ancho, alto, 8, 6, 0, 0, 0)) +
            trozo(b'IDAT', zlib.compress(crudo, 9)) + trozo(b'IEND', b''))


def dib(img):
    """Imagen en el formato BMP de los iconos (32 bits BGRA de abajo arriba y máscara AND), la que lee todo Windows."""
    s = len(img)
    cab = struct.pack('<IiiHHIIiiII', 40, s, s * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    pix = b''.join(bytes((p[2], p[1], p[0], p[3])) for fila in reversed(img) for p in fila)
    ancho_mascara = ((s + 31) // 32) * 4
    mascara = b''
    for fila in reversed(img):
        bits = bytearray(ancho_mascara)
        for x, p in enumerate(fila):
            if p[3] == 0:
                bits[x // 8] |= 0x80 >> (x % 8)
        mascara += bytes(bits)
    return cab + pix + mascara


def ico(imagenes):
    """Fichero .ico: BMP para los tamaños pequeños y PNG para 256 (lo normal desde Windows Vista)."""
    datos, entradas = [], []
    desplaz = 6 + 16 * len(imagenes)
    for img in imagenes:
        s = len(img)
        d = png(img) if s >= 256 else dib(img)
        entradas.append(struct.pack('<BBBBHHII', s % 256, s % 256, 0, 0, 1, 32, len(d), desplaz))
        datos.append(d)
        desplaz += len(d)
    return struct.pack('<HHH', 0, 1, len(imagenes)) + b''.join(entradas) + b''.join(datos)


def main():
    imagenes = [pintar(s) for s in TAMANOS]
    destino = os.path.join(RAIZ, 'src', 'controlsii', 'ventana', 'icono.ico')
    with open(destino, 'wb') as f:
        f.write(ico(imagenes))
    os.makedirs(os.path.join(RAIZ, 'docs'), exist_ok=True)
    with open(os.path.join(RAIZ, 'docs', 'icono.png'), 'wb') as f:
        f.write(png(imagenes[-1]))
    print('icono:', destino, os.path.getsize(destino), 'bytes ·', ', '.join(map(str, TAMANOS)))


if __name__ == '__main__':
    main()
