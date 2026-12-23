"""Відстань по підлозі: одна камера, відома висота, рівна підлога.

Точка підлоги в рядку v кадру лежить на відстані d = h / tan(нахил + atan((v - cy) / f)).
Край вільної підлоги: від низу кадру вгору, доки колір схожий на підлогу під носом.

Калібрування: аркуш А4 на підлозі за 40-80 см перед камерою, весь у кадрі.
  uv run --no-project --with opencv-python-headless --with scipy python scripts/floor.py --a4 eye.jpg
Пише scripts/floor.json. Без нього числа з креслення, приблизні.

Чого не вміє: сходи вниз і скло. Спуск того самого кольору для неї теж підлога.
"""
import argparse
import json
import math
import os
import time
from collections import deque

import cv2
import numpy as np

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "floor.json")
CAD = {"f": 0.695, "h": 0.08, "pitch": 0.0, "src": "креслення"}   # f у ширинах кадру, h у метрах, pitch у радіанах (+ = вниз)
W, H = 192, 108
HALF = 0.13            # пів ширини тіла з запасом, м
FAR = 4.0


class Floor:
    def __init__(self):
        self.c = json.load(open(FILE)) if os.path.exists(FILE) else dict(CAD)
        self.ref, self.last = None, deque(maxlen=5)   # рішення за медіаною п'яти кадрів: відблиск не стоп
        a = self.c["pitch"] + np.arctan((np.arange(H) + 0.5 - H / 2) / (self.c["f"] * W))
        self.d = np.where(a > self.c["h"] / FAR, self.c["h"] / np.tan(np.maximum(a, 1e-3)), FAR).clip(0, FAR)
        self.near = float(self.d[-1])                                  # ближче камера підлоги не бачить

    def dist(self, v):
        """v = рядок у частках висоти кадру (0..1) -> метри вперед, None якщо низ об'єкта поза кадром."""
        return None if v > 0.985 else float(self.d[int(min(max(v, 0), 0.999) * H)])

    def learn(self):
        self.ref = None

    @staticmethod
    def stat(p):
        m = np.median(p, 0)
        return m, np.maximum(np.median(np.abs(p - m), 0) * 1.48, [7, 2.5, 2.5])

    def look(self, img):
        """-> {ahead, left, right (м), new: підлога під носом не схожа на знайому, edge: рядки краю}"""
        L = cv2.cvtColor(cv2.GaussianBlur(cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA), (5, 5), 0),
                         cv2.COLOR_BGR2LAB).astype(np.float32)
        m, s = self.stat(L[94:107, 50:142].reshape(-1, 3))
        if self.ref is None and m[0] < 12:      # камера ще прокидається: чорний кадр не підлога
            return {"ahead": 0.0, "left": 0.0, "right": 0.0, "new": True, "edge": np.ones(W)}
        if self.ref is None:
            self.ref = m, s
        rm, rs = self.ref
        gap = np.abs(m - rm) / np.array([45, 9, 9])                    # світло гуляє, колір підлоги майже ні
        new = bool(gap.max() > 1 or s[0] > 28)
        ok = (np.abs(L - rm) / (rs * [2.2, 1.2, 1.2])).max(2) < 3.6
        if not new:
            ok |= (np.abs(L - m) / (s * [2.2, 1.2, 1.2])).max(2) < 3.6
            self.ref = rm * 0.98 + m * 0.02, rs * 0.98 + s * 0.02
        bad = cv2.erode((~ok).astype(np.uint8), np.ones((3, 3), np.uint8))   # цятки й відблиски не рахуємо
        bad[:20] = 1
        edge = H - 1 - np.argmax(bad[::-1], 0)
        d = self.d[np.minimum(edge + 1, H - 1)]
        if new:
            d = np.full(W, 0.0)
        x = d * (np.arange(W) + 0.5 - W / 2) / (self.c["f"] * W)
        mid = d[np.abs(x) < HALF]
        self.last.append((float(np.percentile(mid, 15)) if len(mid) else 0.0, float(np.median(d[:W // 3])),
                          float(np.median(d[-(W // 3):])), new))
        a, l, r, n = np.median(np.array(self.last, float), 0)
        return {"ahead": round(a, 2), "left": round(l, 2), "right": round(r, 2), "new": bool(n > 0.5), "edge": (edge + 1) / H}


def project(p, xy):
    """p = f, h, pitch, yaw, x, z; точки аркуша -> частки ширини від центру кадру."""
    f, h, a, yaw, x0, z0 = p
    X = x0 + xy[:, 0] * math.cos(yaw) - xy[:, 1] * math.sin(yaw)
    Z = z0 + xy[:, 0] * math.sin(yaw) + xy[:, 1] * math.cos(yaw)
    y, z = h * math.cos(a) - Z * math.sin(a), Z * math.cos(a) + h * math.sin(a)
    return np.stack([f * X / z, f * y / z], 1)


def solve(q, w, hh):
    """q = 4 кути аркуша в пікселях -> калібрування і похибка в пікселях."""
    from scipy.optimize import least_squares
    q = (np.asarray(q, float) - [w / 2, hh / 2]) / w
    q = q[np.argsort(np.arctan2(*(q - q.mean(0)).T[::-1]))]
    best = None
    for a, b in ((0.297, 0.21), (0.21, 0.297)):
        s = np.array([[-a, b], [a, b], [a, -b], [-a, -b]]) / 2           # зліва вгорі, далі за годинниковою
        for yaw in (-0.5, 0, 0.5):
            fun = lambda p: np.r_[(project(p, s) - q).ravel(), (p[0] - CAD["f"]) * 0.004]   # noqa: E731
            r = least_squares(fun, [CAD["f"], CAD["h"], 0, yaw, 0, 0.6], bounds=([0.4, 0.05, -0.3, -0.8, -1, 0.2], [1.1, 0.25, 0.4, 0.8, 1, 3]))
            if best is None or r.cost < best[0].cost:
                best = r, s
    r, s = best
    return {"f": round(r.x[0], 4), "h": round(r.x[1], 4), "pitch": round(r.x[2], 4), "src": "аркуш А4"}, \
        float(np.abs(project(r.x, s) - q).max() * w), float(r.x[5])


def paper(img):
    """Найбільший білий чотирикутник у нижній половині кадру."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    best = None
    for v in (235, 220, 200, 180, 160):
        m = ((g[..., 2] > v) & (g[..., 1] < 60)).astype(np.uint8)
        for c in cv2.findContours(cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5))), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]:
            p = cv2.approxPolyDP(c, 0.03 * cv2.arcLength(c, True), True)
            a = cv2.contourArea(c)
            y = p[:, 0, 1]
            if len(p) == 4 and cv2.isContourConvex(p) and a > 0.004 * m.size and y.min() > 0.5 * m.shape[0] and y.max() < m.shape[0] - 3 \
                    and (best is None or a > best[0]):
                best = a, p[:, 0].astype(np.float32)
    if best is None:
        return None
    return cv2.cornerSubPix(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), best[1].reshape(-1, 1, 2), (5, 5), (-1, -1),
                            (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.01)).reshape(-1, 2)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--a4", required=True, help="кадр з аркушем А4 на підлозі")
    ap.add_argument("--n", type=int, default=20, help="скільки свіжих кадрів зміряти; 1 = одне фото")
    ap.add_argument("--out", default=FILE)
    a = ap.parse_args()
    got, t0, seen = [], time.time(), 0
    while len(got) < a.n and time.time() - t0 < a.n * 1.5 + 3:          # тіло хитається: міряю багато кадрів, беру середину
        m = os.path.getmtime(a.a4)
        if m == seen:
            time.sleep(0.05)
            continue
        seen = m
        im = cv2.imread(a.a4)
        q = paper(im) if im is not None else None
        if q is not None:
            c, err, z = solve(q, im.shape[1], im.shape[0])
            if err < 4:
                got.append((c["f"], c["h"], c["pitch"], z))
    if len(got) < max(1, a.n // 3):
        raise SystemExit(f"аркуш видно лише в {len(got)} кадрах: поклади його за 40-80 см, цілком у кадрі, на темнішу підлогу")
    g = np.array(got)
    f, h, pitch, z = np.median(g, 0)
    sway = float(np.percentile(np.abs(g[:, 2] - pitch), 90))
    c = {"f": round(f, 4), "h": round(h, 4), "pitch": round(pitch, 4), "src": "аркуш А4"}
    print(c, f"кадрів {len(g)}, до центру аркуша {z * 100:.0f} см, хитає на ±{math.degrees(sway):.1f}°: "
          f"метр виглядає як {h / math.tan(math.atan(h) + sway):.2f}..{h / math.tan(max(math.atan(h) - sway, h / FAR)):.2f}")
    json.dump(c, open(a.out, "w"), ensure_ascii=False)
