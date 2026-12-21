"""Живі очі й рефлекси Дзиґи: камера на тілі → YOLO на маці кожен кадр → короткі команди мотору.

Claude не дивиться кожен кадр. Вона ставить мету і читає коротку сводку, а цикл тут реагує сам.

Запуск:
  uv run --no-project --with ultralytics --with opencv-python python scripts/reflex.py --cam 1
  uv run ... scripts/reflex.py --source video.mp4 --dry      # без робота, на записаному відео
  uv run ... scripts/reflex.py --list                        # які камери бачить OpenCV

Керування (127.0.0.1:8766, один рядок):
  state                 сводка: що бачу, де, яка мета
  goal follow cat       повернутися до цілі й під'їхати, доки вона не стане великою в кадрі
  goal look cat         тільки повертатися до цілі, не їхати
  goal find cat         крутитися, доки не побачить, під'їхати і стати
  goal roar cat         під'їхати і загарчати (0x19), потім стоп
  goal stop             нічого не робити
  quit                  стоп і вихід

Мотори через mibotd.py (127.0.0.1:8765). Він має бути запущений, інакше --dry.
"""
import argparse
import json
import socket
import threading
import time

import cv2
from ultralytics import YOLO

BOT = ("127.0.0.1", 8765)
CTRL = ("127.0.0.1", 8766)

# Тіло v3, блок розвернутий на 180°: X < 128 вперед (до камери), Y > 128 ліворуч, Y < 128 праворуч.
FWD = 100
TURN_L, TURN_R = 180, 70
STEER = 110            # кермо = зсув цілі від центру (−0.5..0.5) × STEER, їде й кермує разом
STEER_MAX = 50
SPIN = 0.28            # ціль далі від центру = спершу крутитися на місці, не їхати
CENTER_TOL = 0.12      # ціль у межах ±12 % ширини від центру = прямо
NEAR = 0.62            # висота рамки > 62 % кадру = приїхали
LOST_S = 0.5           # стільки секунд без цілі або без свіжого кадру = стоп
GOAL_S = 45            # довше за раз не їде: мета сама скидається
NEAR_BY = {"cat": 0.38}  # кіт низький: зупинитися раніше
# YOLO плутає сірого кота з собакою і плюшевим ведмедиком; смугаста ковдра дає «cat» до 0.44, тому поріг вищий
ALIAS = {"cat": {"cat": 0.5, "dog": 0.6, "teddy bear": 0.6}}
SEEK_S = 70            # find: стільки секунд на все полювання
PULSE = 0.3            # с, одна команда; кермо перераховується після кожної


def bot(cmd, dry):
    if dry:
        return "dry"
    try:
        with socket.create_connection(BOT, timeout=10) as s:
            s.sendall((cmd + "\n").encode())
            return s.recv(256).decode().strip()
    except OSError as e:
        return f"err {e}"


class Eyes:
    def __init__(self, a):
        self.a = a
        self.model = YOLO(a.model)
        self.names = self.model.names
        self.lock = threading.Lock()
        self.dets = []          # (клас, впевненість, cx 0..1, cy 0..1, h 0..1)
        self.t_frame = 0.0
        self.fps = 0.0
        self.goal = ("stop", None)
        self.t_goal = 0.0
        self.last_seen = {}
        self.note = ""
        self.running = True

    # ---- зір ----
    def see(self):
        src = self.a.source if self.a.source else self.a.cam
        cap = cv2.VideoCapture(src)
        if not cap.isOpened():
            raise SystemExit(f"камера/файл {src} не відкрилась")
        out = None
        n, t0 = 0, time.time()
        while self.running:
            ok, img = cap.read()
            if not ok:
                if self.a.source:
                    break
                time.sleep(0.05)
                continue
            r = self.model(img, imgsz=self.a.imgsz, conf=self.a.conf, verbose=False)[0]
            H, W = img.shape[:2]
            dets = []
            for b in r.boxes:
                x1, y1, x2, y2 = b.xyxy[0].tolist()
                dets.append((self.names[int(b.cls)], float(b.conf), (x1 + x2) / 2 / W, (y1 + y2) / 2 / H, (y2 - y1) / H))
            now = time.time()
            with self.lock:
                self.dets, self.t_frame = dets, now
                for d in dets:
                    self.last_seen[d[0]] = now
            n += 1
            if now - t0 >= 1:
                self.fps, n, t0 = n / (now - t0), 0, now
            if self.a.record:
                vis = r.plot()
                cv2.putText(vis, f"{self.fps:.0f} fps  goal: {self.goal[0]} {self.goal[1] or ''}  {self.note}",
                            (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (77, 201, 255), 2)
                if out is None:
                    out = cv2.VideoWriter(self.a.record, cv2.VideoWriter_fourcc(*"mp4v"), 30, (W, H))
                out.write(vis)
        cap.release()
        if out:
            out.release()
        self.running = False

    # ---- рефлекси ----
    def target(self, cls):
        with self.lock:
            a = ALIAS.get(cls, {cls: 0})
            c = [d for d in self.dets if d[1] >= a.get(d[0], 2)]
        return max(c, key=lambda d: d[1]) if c else None

    def act(self):
        roared = False
        t_hit, side = 0.0, 1           # коли й з якого боку востаннє бачила ціль
        while self.running:
            mode, cls = self.goal
            if mode == "stop" or cls is None:
                roared = False
                time.sleep(0.1)
                continue
            if time.time() - self.t_goal > (SEEK_S if mode == "find" else GOAL_S):
                self.goal, self.note = ("stop", None), "час мети вийшов"
                bot("stop", self.a.dry)
                continue
            if time.time() - self.t_frame > LOST_S:
                self.note = "кадр застиг, стою"
                time.sleep(0.1)
                continue
            t = self.target(cls)
            if t is None:
                if mode == "find":
                    if time.time() - t_hit > 0.8:      # спершу дати йому повернутися в кадр
                        self.note = f"шукаю {cls}, кручусь"
                        bot(f"drive 128 {TURN_L if side < 0 else TURN_R} 0.3", self.a.dry)
                        time.sleep(0.6)                # постояти, щоб кадр не мазався
                    else:
                        time.sleep(0.05)
                    continue
                seen = self.last_seen.get(cls)
                lost = time.time() - seen if seen else float("inf")
                self.note = f"{cls} не бачу {lost:.1f} с" if seen else f"{cls} ще не бачила"
                if lost > LOST_S:
                    bot("stop", self.a.dry)
                time.sleep(0.2)
                continue
            _, conf, cx, cy, h = t
            off = cx - 0.5
            t_hit, side = time.time(), (off or 1)
            y = round(128 - max(-STEER_MAX, min(STEER_MAX, off * STEER)))
            near = mode == "look" or h >= NEAR_BY.get(cls, NEAR)
            if abs(off) > SPIN or (near and abs(off) > CENTER_TOL):
                self.note = f"{cls} {'ліворуч' if off < 0 else 'праворуч'}, кручусь"
                bot(f"drive 128 {y} {PULSE}", self.a.dry)
            elif not near:
                self.note = f"{cls} їду, кермо {y} (висота {h:.0%})"
                bot(f"drive {FWD} {y} {PULSE}", self.a.dry)
            else:
                self.note = f"{cls} прямо, поруч (висота {h:.0%})"
                if mode == "find":
                    self.goal, self.note = ("stop", None), f"знайшла {cls}! (висота {h:.0%})"
                    bot("stop", self.a.dry)
                if mode == "roar" and not roared:
                    bot("sound 0x19 1.5", self.a.dry)
                    roared = True
                    self.goal = ("stop", None)
                time.sleep(0.1)

    # ---- сводка для Claude ----
    def summary(self):
        with self.lock:
            dets, age = list(self.dets), time.time() - self.t_frame
        parts = []
        for name, conf, cx, cy, h in sorted(dets, key=lambda d: -d[4])[:8]:
            side = "ліворуч" if cx < 0.4 else "праворуч" if cx > 0.6 else "прямо"
            parts.append(f"{name} {side} ({cx:.2f}), висота {h:.0%}, {conf:.0%}")
        return json.dumps({
            "fps": round(self.fps, 1), "frame_age_s": round(age, 2),
            "goal": " ".join(x for x in self.goal if x), "note": self.note,
            "see": parts or ["нічого"],
        }, ensure_ascii=False)

    def serve(self):
        srv = socket.create_server(CTRL)
        srv.settimeout(0.5)
        while self.running:
            try:
                c, _ = srv.accept()
            except socket.timeout:
                continue
            with c:
                line = c.recv(256).decode().strip()
                w = line.split()
                if line == "state":
                    msg = self.summary()
                elif len(w) == 3 and w[0] == "goal" and w[1] in ("follow", "look", "roar", "find"):
                    self.t_goal, self.goal, msg = time.time(), (w[1], w[2]), f"ok {w[1]} {w[2]}"
                elif line == "goal stop":
                    self.goal, msg = ("stop", None), "ok stop"
                    bot("stop", self.a.dry)
                elif line == "quit":
                    self.goal, self.running, msg = ("stop", None), False, "ok bye"
                    bot("stop", self.a.dry)
                else:
                    msg = "err: state | goal follow|look|roar|find КЛАС | goal stop | quit"
                c.sendall((msg + "\n").encode())
        srv.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cam", type=int, default=1, help="номер камери OpenCV")
    p.add_argument("--source", help="відеофайл замість камери")
    p.add_argument("--model", default="yolo11n.pt")
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--conf", type=float, default=0.35)
    p.add_argument("--record", help="писати відео з рамками сюди (.mp4)")
    p.add_argument("--dry", action="store_true", help="не слати команди робота")
    p.add_argument("--list", action="store_true")
    a = p.parse_args()
    if a.list:
        for i in range(6):
            cap = cv2.VideoCapture(i)
            if cap.isOpened():
                print(i, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), "x", int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
            cap.release()
        return
    e = Eyes(a)
    for f in (e.act, e.serve):
        threading.Thread(target=f, daemon=True).start()
    print(f"LISTEN {CTRL[0]}:{CTRL[1]}", flush=True)
    try:
        e.see()
    finally:
        e.running = False
        bot("stop", a.dry)


if __name__ == "__main__":
    main()
