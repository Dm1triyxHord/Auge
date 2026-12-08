# -*- coding: utf-8 -*-
"""
ASCII-глаз в консоли, который плавно следит за курсором мыши.
Запуск:  python eye.py        Выход: q / Esc / Ctrl+C
"""
import ctypes
import math
import os
import random
import shutil
import sys
import time

IS_WIN = os.name == "nt"

# ---------------------------------------------------------------- WinAPI ----
if IS_WIN:
    import msvcrt
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    def enable_vt():
        h = kernel32.GetStdHandle(-11)
        mode = wintypes.DWORD()
        if kernel32.GetConsoleMode(h, ctypes.byref(mode)):
            kernel32.SetConsoleMode(h, mode.value | 0x0004)  # VT processing

    def mouse_pos():
        p = POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def win_rect(hwnd):
        r = RECT()
        if hwnd and user32.GetWindowRect(hwnd, ctypes.byref(r)):
            return r.left, r.top, r.right, r.bottom
        return None

    def find_terminal_window():
        hwnd = kernel32.GetConsoleWindow()
        if hwnd and user32.IsWindowVisible(hwnd):
            r = win_rect(hwnd)
            if r and r[2] - r[0] > 100:
                return hwnd
        # Windows Terminal / VS Code: консольное окно скрыто, берём активное
        return user32.GetForegroundWindow()

    def key_pressed():
        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            return ch
        return None

    def screen_size():
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
else:
    def enable_vt():
        pass

    def mouse_pos():
        return 0, 0

    def find_terminal_window():
        return None

    def win_rect(hwnd):
        return None

    def key_pressed():
        return None

    def screen_size():
        return 1920, 1080


# ----------------------------------------------------------------- noise ----
def _hash(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + seed * 2246822519) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


def vnoise(x, y, seed):
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    fx = fx * fx * (3 - 2 * fx)
    fy = fy * fy * (3 - 2 * fy)
    a = _hash(ix, iy, seed)
    b = _hash(ix + 1, iy, seed)
    c = _hash(ix, iy + 1, seed)
    d = _hash(ix + 1, iy + 1, seed)
    return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy


def fbm(x, y, seed, octaves=4):
    s, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        s += vnoise(x, y, seed + o * 17) * amp
        norm += amp
        x *= 2.03
        y *= 2.03
        amp *= 0.5
    return s / norm


# ------------------------------------------------------------------ eye -----
ASPECT = 2.05            # высота символа / ширина символа
IRIS_CH = "$8&M@W%B#88$$&"
SCLERA_CH = "WM@&%W8M"
LID_CH = "=-~+*=-~%#"
CREASE_CH = "-=~*+^'"
BG_CH = "/\\|-_=+<>~^)(*"
CLUSTER_CH = "&W&8W&"
HIGHLIGHT_RAMP = " .:-=+*?#%@"

RED = (190, 38, 42)
RED_DARK = (110, 22, 26)
WHITE = (225, 222, 218)
GRAY = (150, 148, 145)


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


class Eye:
    def __init__(self, cols, rows):
        self.W = cols
        self.H = rows
        self.cx = (cols - 1) / 2.0
        self.cy = (rows - 1) / 2.0
        half_w = cols / 2.0
        half_h = rows * ASPECT / 2.0
        # размеры глаза в "квадратных" единицах (1 = ширина символа)
        self.A = min(half_w * 0.80, half_h * 0.92 / 0.62)
        self.B = self.A * 0.62
        self.R = self.A * 0.56                # радиус радужки
        self.RP = self.A * 0.25               # радиус зрачка
        rnd = random.Random(7)
        self.rnd = [rnd.random() for _ in range(4096)]
        # радиальные прожилки радужки (512 угловых секторов)
        raw = [rnd.random() for _ in range(512)]
        st = []
        for i in range(512):
            v = (raw[i] * 0.5 + raw[(i - 1) % 512] * 0.25 + raw[(i + 1) % 512] * 0.25)
            st.append(v)
        self.streak = st
        self._precompute()

    def _precompute(self):
        W, H, A, B = self.W, self.H, self.A, self.B
        # контуры век по колонкам (для открытого глаза)
        self.px = [c - self.cx for c in range(W)]
        self.top0, self.bot0, self.mid = [], [], []
        for px in self.px:
            xt = px / A
            if abs(xt) < 1:
                q = 1 - xt * xt
                top = -B * q ** 0.72 - B * 0.06 * xt
                bot = B * 0.86 * q ** 0.9 + B * 0.04 * xt
            else:
                top = bot = 0.0
            self.top0.append(top)
            self.bot0.append(bot)
            self.mid.append(top * 0.25 + bot * 0.75 if abs(xt) < 1 else 0.0)

        # статичный фон (вены, мусор, белые скопления, внешняя складка)
        self.bg = []
        A2, B2 = A * 1.13, B * 1.45
        for r in range(H):
            py = (r - self.cy) * ASPECT
            row = []
            for c in range(W):
                px = self.px[c]
                ch, col = " ", None
                h = self.rnd[(r * 131 + c * 7) & 4095]
                # внешняя складка века (дуга вокруг глаза)
                e = (px / A2) ** 2 + (py / B2) ** 2
                if 0.86 < e < 1.0 and abs(px) > A * 0.55:
                    k = 1 - abs(e - 0.93) / 0.07
                    if h < 0.55 + 0.4 * k:
                        ch = CLUSTER_CH[int(h * 97) % len(CLUSTER_CH)] if h < 0.7 else "MW@%*#"[int(h * 53) % 6]
                        col = mix(GRAY, RED, 0.5 if h > 0.45 else 0.0)
                        col = mix((0, 0, 0), col, 0.45 + 0.5 * k)
                else:
                    n = fbm(px * 0.045, py * 0.045, 3)
                    ridge = 1 - abs(n - 0.5) * 2
                    patch = fbm(px * 0.03 + 40, py * 0.03 - 10, 11)
                    cluster = fbm(px * 0.07 + 90, py * 0.07, 23, 3)
                    dist = math.sqrt((px / A) ** 2 + (py / B) ** 2)
                    far = min(1.0, max(0.0, (dist - 1.05) / 0.5))
                    if cluster > 0.64 and h < 0.75 and far > 0.2:
                        ch = CLUSTER_CH[int(h * 211) % len(CLUSTER_CH)]
                        g = 130 + 100 * h
                        col = mix((g, g, g), RED, 0.25 if h > 0.6 else 0.0)
                        col = mix((0, 0, 0), col, far)
                    elif ridge > 0.9 and h < 0.85:
                        ch = BG_CH[int(h * 977) % len(BG_CH)]
                        col = mix(RED_DARK, RED, (ridge - 0.9) * 10)
                        col = mix((0, 0, 0), col, 0.35 + 0.65 * far)
                    elif patch > 0.58 and h < (patch - 0.55) * 2.2:
                        ch = BG_CH[int(h * 541) % len(BG_CH)]
                        col = mix((40, 8, 10), RED_DARK, h)
                        col = mix((0, 0, 0), col, 0.3 + 0.7 * far)
                row.append((ch, col))
            self.bg.append(row)

        # вены на белке
        self.vein = []
        for r in range(H):
            py = (r - self.cy) * ASPECT
            row = []
            for c in range(W):
                n = fbm(self.px[c] * 0.09, py * 0.09, 51, 3)
                row.append(1 - abs(n - 0.5) * 2)
            self.vein.append(row)

    # --------------------------------------------------------------------
    def render(self, gx, gy, blink, t):
        W, H, A, B, R = self.W, self.H, self.A, self.B, self.R
        rnd, streak, vein, bg = self.rnd, self.streak, self.vein, self.bg
        sqrt, atan2, pi = math.sqrt, math.atan2, math.pi
        RP = self.RP * (1 + 0.05 * math.sin(t * 0.9) + 0.03 * math.sin(t * 2.3))

        icx = gx * A * 0.40
        icy = gy * B * 0.42
        R2 = R * R
        RP2 = RP * RP
        # блики (относительно центра зрачка, светятся не двигаясь вместе с ним полностью)
        h1x, h1y, h1r = icx - RP * 0.38 - gx * 2, icy - RP * 0.40 - gy * 2, RP * 0.30
        h2x, h2y, h2r = icx + RP * 0.48, icy + RP * 0.42, RP * 0.15

        k = blink
        tops = [m + (t0 - m) * k for t0, m in zip(self.top0, self.mid)]
        bots = [m + (b0 - m) * k for b0, m in zip(self.bot0, self.mid)]
        lid_w = 2.6
        sh_span = B * 0.45

        out = ["\x1b[H"]
        last = None
        for r in range(H):
            py = (r - self.cy) * ASPECT
            dy = py - icy
            dy2 = dy * dy
            bgrow = bg[r]
            vrow = vein[r]
            for c in range(W):
                px = self.px[c]
                top = tops[c]
                bot = bots[c]
                ch, col = " ", None
                if top != bot or self.top0[c] != 0.0:
                    if top < py < bot:
                        # ---------- внутри глаза
                        dx = px - icx
                        d2 = dx * dx + dy2
                        shade = (py - top) / sh_span
                        if shade > 1:
                            shade = 1.0
                        shade = 0.25 + 0.75 * shade
                        lo = (bot - py) / 3.0
                        if lo < 1:
                            shade *= 0.5 + 0.5 * lo
                        h = rnd[(r * 37 + c * 11) & 4095]
                        if d2 < RP2:
                            # зрачок + блики
                            v = 0.0
                            ex, ey = px - h1x, py - h1y
                            dd = sqrt(ex * ex + ey * ey) / h1r
                            if dd < 1:
                                v = (1 - dd) ** 0.6
                            ex, ey = px - h2x, py - h2y
                            dd = sqrt(ex * ex + ey * ey) / h2r
                            if dd < 1:
                                v = max(v, (1 - dd) ** 0.6)
                            if v > 0.05:
                                v *= 0.75 + 0.25 * h
                                ch = HIGHLIGHT_RAMP[min(10, int(v * 11))]
                                g = 50 + 190 * v
                                col = (g, g, g * 1.02)
                            elif d2 > RP2 * 0.86 and h < 0.35:
                                ch = "."
                                col = (70, 14, 16)
                        elif d2 < R2:
                            # радужка
                            d = sqrt(d2)
                            tt = (d - RP) / (R - RP)
                            ab = int((atan2(dy, dx) + pi) * 81.48733) & 511
                            s = streak[ab]
                            rb = int(d * 0.8)
                            hh = rnd[(ab * 31 + rb * 17) & 4095]
                            ch = IRIS_CH[int(hh * 14) % 14]
                            ring = 0.5 + 0.5 * math.cos(tt * 9.0 + s * 3)
                            w = s * 0.75 + ring * 0.25
                            if tt < 0.10:
                                w += 0.25
                            if w > 0.56 + hh * 0.12:
                                base = mix(GRAY, WHITE, hh)
                            else:
                                base = mix(RED_DARK, RED, 0.5 + 0.5 * hh)
                            if tt > 0.90:  # лимбальное кольцо
                                base = mix(base, (60, 10, 12), (tt - 0.9) * 8)
                                if hh < 0.3:
                                    ch = "%"
                            if tt < 0.04 and hh < 0.4:
                                ch = "*"
                            col = (base[0] * shade, base[1] * shade, base[2] * shade)
                        else:
                            # белок
                            if h < 0.78:
                                ch = SCLERA_CH[int(h * 101) % 8]
                                vv = vrow[c]
                                if vv > 0.86:
                                    base = mix(RED_DARK, RED, (vv - 0.86) * 7)
                                else:
                                    g = 95 + 90 * h
                                    base = (g, g * 0.97, g * 0.96)
                                sc = shade * 0.85
                                col = (base[0] * sc, base[1] * sc, base[2] * sc)
                    else:
                        # ---------- веки
                        up = top - py
                        dn = py - bot
                        h = rnd[(r * 53 + c * 29) & 4095]
                        if 0 <= up < lid_w or 0 <= dn < lid_w * 0.8:
                            ch = LID_CH[int(h * 61) % len(LID_CH)]
                            col = mix(GRAY, RED, 0.75) if h < 0.6 else mix(GRAY, WHITE, h)
                        elif lid_w <= up < lid_w + 5 and h < 0.45:
                            ch = CREASE_CH[int(h * 71) % len(CREASE_CH)]
                            col = mix(RED_DARK, RED, h * 2) if h < 0.3 else (110, 105, 100)
                        else:
                            ch, col = bgrow[c]
                else:
                    ch, col = bgrow[c]

                if ch == " ":
                    out.append(" ")
                    continue
                q = (int(col[0]) & 0xF8, int(col[1]) & 0xF8, int(col[2]) & 0xF8)
                if q != last:
                    out.append("\x1b[38;2;%d;%d;%dm" % q)
                    last = q
                out.append(ch)
            if r < H - 1:
                out.append("\n")
        return "".join(out)


# ------------------------------------------------------------------ main ----
def main():
    enable_vt()
    out = sys.stdout
    hwnd = find_terminal_window()
    sw, sh = screen_size()

    def term_size():
        s = shutil.get_terminal_size((100, 35))
        return max(20, s.columns), max(10, s.lines - 1)

    cols, rows = term_size()
    eye = Eye(cols, rows)
    out.write("\x1b[?25l\x1b[48;2;0;0;0m\x1b[2J")
    out.flush()

    gx = gy = 0.0
    t0 = time.perf_counter()
    prev = t0
    next_blink = t0 + random.uniform(2.5, 5.5)
    blink_start = None
    BLINK_DUR = 0.22
    # микро-движения (саккады)
    jx = jy = 0.0
    next_jit = t0 + 0.5
    FPS = 40

    try:
        while True:
            now = time.perf_counter()
            dt = min(0.1, now - prev)
            prev = now

            key = key_pressed()
            if key and key.lower() in ("q", "\x1b", "й"):
                break

            nc, nr = term_size()
            if (nc, nr) != (cols, rows):
                cols, rows = nc, nr
                eye = Eye(cols, rows)
                out.write("\x1b[48;2;0;0;0m\x1b[2J")

            # куда смотреть
            mx, my = mouse_pos()
            rect = win_rect(hwnd)
            if rect:
                wcx = (rect[0] + rect[2]) / 2
                wcy = (rect[1] + rect[3]) / 2 + 15
                ww = max(200, rect[2] - rect[0])
                wh = max(150, rect[3] - rect[1])
            else:
                wcx, wcy, ww, wh = sw / 2, sh / 2, sw, sh
            tx = (mx - wcx) / (ww * 0.45)
            ty = (my - wcy) / (wh * 0.45)
            m = math.hypot(tx, ty)
            if m > 1:
                tx, ty = tx / m, ty / m

            if now > next_jit:
                jx = random.uniform(-0.03, 0.03)
                jy = random.uniform(-0.03, 0.03)
                next_jit = now + random.uniform(0.4, 1.4)

            a = 1 - math.exp(-dt * 7.0)        # плавность
            gx += (tx + jx - gx) * a
            gy += (ty + jy - gy) * a

            # моргание
            blink = 1.0
            if blink_start is None and now > next_blink:
                blink_start = now
            if blink_start is not None:
                ph = (now - blink_start) / BLINK_DUR
                if ph >= 1:
                    blink_start = None
                    next_blink = now + random.uniform(2.5, 6.5)
                    if random.random() < 0.2:   # иногда двойное моргание
                        next_blink = now + 0.25
                else:
                    blink = abs(math.cos(math.pi * ph))

            frame = eye.render(gx, gy, blink, now - t0)
            out.write(frame)
            out.flush()

            spent = time.perf_counter() - now
            wait = 1.0 / FPS - spent
            if wait > 0:
                time.sleep(wait)
    except KeyboardInterrupt:
        pass
    finally:
        out.write("\x1b[0m\x1b[2J\x1b[H\x1b[?25h")
        out.flush()


if __name__ == "__main__":
    main()
