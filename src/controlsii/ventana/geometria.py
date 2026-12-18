"""Dónde y de qué tamaño se abre la ventana.

La primera vez, a la medida de la pantalla principal: 1440 × 900 centrada, sin pasar del 90 % de lo que deja libre la
barra de tareas, y maximizada si eso se queda pequeño (un portátil con el zoom de Windows al 150 %, una pantalla de
1366 × 768). Al cerrarla se apuntan su tamaño y su sitio sin maximizar, y si estaba maximizada: la próxima vez se abre
igual, si ese sitio sigue estando en alguna pantalla (si no, por ejemplo un portátil que ya no está con su monitor, como
la primera vez).

Todo va en píxeles lógicos, como en pywebview: Windows los multiplica por su zoom.
"""
import ctypes
import json
import os

from controlsii import config as C

IDEAL = (1440, 900)
MINIMO = (980, 640)    # lo que necesita el diseño; cabe incluso en un portátil de 1920 × 1080 con el zoom al 150 %
PEQUENA = (1200, 700)  # si el 90 % del área útil no llega a esto, se abre maximizada
SIN_PANTALLAS = {'width': 1280, 'height': 800, 'x': None, 'y': None, 'maximized': True}  # sin saber cómo es: cabe seguro
FICHERO = 'ventana.json'  # en la carpeta de la configuración


def ruta():
    return os.path.join(C.DIR_APP, FICHERO)


# ------------------------------------------------------------------ al abrir
def _escala_sistema():
    user32 = ctypes.windll.user32
    hdc = user32.GetDC(0)
    try:
        return ctypes.windll.gdi32.GetDeviceCaps(hdc, 88) / 96  # LOGPIXELSX
    finally:
        user32.ReleaseDC(0, hdc)


def areas():
    """Las áreas útiles de las pantallas (sin la barra de tareas) en píxeles lógicos, la principal primero:
    [(x, y, ancho, alto), ...]; [] si no se pueden saber. Se piden antes de abrir la ventana: el proceso aún no se ha
    declarado consciente del DPI (lo hace pywebview al arrancar) y Windows las da ya divididas por su zoom."""
    try:
        import webview
        escala = _escala_sistema() if ctypes.windll.user32.IsProcessDPIAware() else 1.0  # si no, vienen en físicos
        out = []
        for s in webview.screens:
            f = s.frame
            out.append((not (s.x == 0 and s.y == 0), tuple(int(round(v / escala)) for v in (f.X, f.Y, f.Width, f.Height))))
        return [a for _, a in sorted(out, key=lambda p: p[0])]  # la principal es la que empieza en (0, 0)
    except Exception:  # noqa: BLE001 (sin pantallas que mirar, se abre de forma que quepa seguro)
        return []


def _encajar(g, areas):
    """El sitio guardado, metido entero en la pantalla donde estaba (la que tiene el centro de su barra de título).
    None si ya no está en ninguna o lo guardado no vale."""
    try:
        ancho, alto, x, y = (int(g[k]) for k in ('ancho', 'alto', 'x', 'y'))
    except (KeyError, TypeError, ValueError):
        return None
    cx, cy = x + ancho // 2, y + 16
    for ax, ay, aw, ah in areas:
        if ax <= cx < ax + aw and ay <= cy < ay + ah:
            ancho, alto = max(MINIMO[0], min(ancho, aw)), max(MINIMO[1], min(alto, ah))
            return {'width': ancho, 'height': alto, 'x': min(max(x, ax), max(ax, ax + aw - ancho)),
                    'y': min(max(y, ay), max(ay, ay + ah - alto))}
    return None


def inicial(areas, guardada=None):
    """Cómo abrir la ventana, con los nombres de webview.create_window: width, height, x, y y maximized.
    areas: las de areas(); guardada: lo apuntado al cerrarla la última vez (cargar()) o None."""
    if not areas:
        return dict(SIN_PANTALLAS)
    if guardada:
        sitio = _encajar(guardada, areas)
        if sitio:
            return dict(sitio, maximized=bool(guardada.get('maximizada')))
    x0, y0, w, h = areas[0]
    ancho, alto = min(IDEAL[0], int(w * 0.9)), min(IDEAL[1], int(h * 0.9))
    pequena = ancho < PEQUENA[0] or alto < PEQUENA[1]
    ancho, alto = max(ancho, MINIMO[0]), max(alto, MINIMO[1])  # el tamaño al dejar de estar maximizada
    return {'width': ancho, 'height': alto, 'x': x0 + max(0, (w - ancho) // 2), 'y': y0 + max(0, (h - alto) // 2),
            'maximized': pequena}


def cargar():
    """Lo apuntado al cerrar la ventana la última vez, o None."""
    try:
        with open(ruta(), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


# ------------------------------------------------------------------ al cerrar
class _Colocacion(ctypes.Structure):  # WINDOWPLACEMENT
    _fields_ = [('length', ctypes.c_uint), ('flags', ctypes.c_uint), ('showCmd', ctypes.c_uint),
                ('ptMinPosition', ctypes.c_long * 2), ('ptMaxPosition', ctypes.c_long * 2),
                ('rcNormalPosition', ctypes.c_long * 4)]


def _vuelve_maximizada(nativa):
    """Si una ventana minimizada estaba maximizada antes (Windows lo recuerda: WPF_RESTORETOMAXIMIZED)."""
    try:
        p = _Colocacion()
        p.length = ctypes.sizeof(p)
        if ctypes.windll.user32.GetWindowPlacement(ctypes.c_void_p(nativa.Handle.ToInt64()), ctypes.byref(p)):
            return bool(p.flags & 2)
    except Exception:  # noqa: BLE001
        pass
    return False


def leer(ventana):
    """Cómo está la ventana: {'ancho', 'alto', 'x', 'y', 'maximizada'}, con el tamaño y el sitio que tiene sin
    maximizar ni minimizar (Windows los guarda aunque esté maximizada: RestoreBounds). None si no se puede saber."""
    nativa = getattr(ventana, 'native', None)  # el formulario de Windows que pone pywebview
    if nativa is None:
        return None
    escala = float(getattr(nativa, '_scale', 1.0) or 1.0)
    b = nativa.RestoreBounds  # en píxeles físicos
    estado = str(nativa.WindowState)
    return {'ancho': round(b.Width / escala), 'alto': round(b.Height / escala), 'x': round(b.X / escala),
            'y': round(b.Y / escala),
            'maximizada': estado == 'Maximized' or (estado == 'Minimized' and _vuelve_maximizada(nativa))}


def guardar(d):
    try:
        os.makedirs(C.DIR_APP, exist_ok=True)
        tmp = ruta() + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f)
        os.replace(tmp, ruta())
    except OSError:
        pass


def al_cerrar(ventana):
    """Manejador para ventana.events.closing: apunta cómo queda la ventana. Nunca impide cerrarla (devuelve None).
    pywebview lo llama en el hilo de la ventana, antes de cerrarla, que es cuando se puede preguntar a Windows."""
    def apuntar():
        try:
            d = leer(ventana)
            if d and d['ancho'] >= MINIMO[0] // 2 and d['alto'] >= MINIMO[1] // 2:
                guardar(d)
        except Exception:  # noqa: BLE001 (lo que pase aquí no puede estorbar al cierre)
            pass
    return apuntar
