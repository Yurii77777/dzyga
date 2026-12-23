"""Живі очі й рефлекси Дзиґи: камера на тілі → YOLO на маці кожен кадр → короткі команди мотору.

Claude не дивиться кожен кадр. Вона ставить мету і читає коротку сводку, а цикл тут реагує сам.

Запуск:
  uv run --no-project --with ultralytics --with opencv-python python scripts/reflex.py --cam 1
  uv run ... scripts/reflex.py --source video.mp4 --dry      # без робота, на записаному відео
  uv run ... scripts/reflex.py --cam 1 --record r.mp4 --mic MacBook   # + звук, треба ще --with sounddevice, склейка: scripts/mux.py r.mp4
  uv run ... scripts/reflex.py --list                        # які камери бачить OpenCV

Керування (127.0.0.1:8766, один рядок):
  state                 сводка: що бачу, де, яка мета
  goal follow cat       повернутися до цілі й під'їхати, доки вона не стане великою в кадрі
  goal look cat         тільки повертатися до цілі, не їхати
  goal find cat         крутитися, доки не побачить, під'їхати і стати
  goal roar cat         під'їхати і загарчати (0x19), потім стоп
  goal meet person      познайомитись: під'їхати на 0,7 м і далі тримати погляд
  goal stalk cat        тихо йти за котом, не ближче метра, сам підійшов = завмерти
  goal stroll           прогулянка: їхати туди, де вільніше, перед перешкодою повертати
  goal curious          цікавість: знайти, чого ще не бачила, під'їхати, сфотографувати, шукати далі
  goal guard            варта: стояти і записувати, хто з'явився
  goal hold             тримати напрям: тіло саме поволі крутиться ліворуч, поки Claude думає
  goal stop             нічого не робити
  go X Y С              ручна команда, як drive, але сама стане перед перешкодою
  move СМ               проїхати вперед СМ одним плавним рухом, тримаючи напрям, і стати
  move -СМ              те саме задом
  base [ФОТО]           запам'ятати це місце (або місце з фото) як базу
  back                  стати точно на базу, якщо вона вже поруч (до 20 см і 30 град)
  floor                 під носом нова підлога і вона безпечна: запам'ятати
  quit                  стоп і вихід

Мотори через mibotd.py (127.0.0.1:8765). Він має бути запущений, інакше --dry.
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import socket
import threading
import time
import wave
from multiprocessing import shared_memory

import cv2
import numpy as np
from ultralytics import YOLO

from floor import Floor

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
STILL = 0.02           # середня різниця сусідніх кадрів, нижче = той самий кадр
FROZEN_S = 0.4         # стільки однакових кадрів = камера замерзла, стоп
REOPEN_S = 2           # стільки мертвої камери = відкрити її наново
GAPS = (3, 6, 10)      # тиша перед кожною спробою відкрити камеру наново, с
WAKE_S = 10            # після відкриття айфон кілька секунд шле чорне: дати йому прокинутися
FWD_Y = 146            # на ходу кермо дзеркальне: рівно = 146, більше = праворуч
STOP_D = 0.38          # перешкода ближче = вперед не їхати, м (ближче 0,26 камера підлоги не бачить)
MEET_D, STALK_D = 0.7, 1.0
HAND = (2.5, 1.2, 1.2)  # град за кадр: саме тіло так не смикається, це руки
COAST = 1.1            # після stop котиться ще стільки секунд своєї швидкості: на 9 см/с це 10 см (замір 2026-12-22)
HOLD_M = 0.04          # відхилення від місця, яке терплю, м
HOLD_TOL = 3.0         # відхилення напряму, яке терплю, градуси
FREE = {"stroll", "curious", "guard", "hold"}   # режими без цілі
FREE_S = 300
SAME = 0.75            # схожість кольорів: вище = це я вже бачила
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


def cam_index(cam):
    """Номер камери для OpenCV. cam = число або частина назви: порядок міняється, коли айфон зникає і вертається."""
    if str(cam).isdigit():
        return int(cam)
    import AVFoundation as av
    from Foundation import NSDate, NSRunLoop
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.3))  # оновити список пристроїв
    devs = list(av.AVCaptureDevice.devicesWithMediaType_(av.AVMediaTypeVideo))
    devs += list(av.AVCaptureDevice.devicesWithMediaType_(av.AVMediaTypeMuxed))
    devs.sort(key=lambda d: d.uniqueID())        # так само сортує OpenCV
    for i, d in enumerate(devs):
        if cam.lower() in d.localizedName().lower() and "desk view" not in d.localizedName().lower():
            return i
    return None


def cam_child(cam, name, seq, size):
    """Окремий процес: читає камеру і кладе свіжий кадр у спільну пам'ять."""
    i = cam_index(cam)
    cap = cv2.VideoCapture(i) if i is not None else None
    if not cap or not cap.isOpened():
        return
    mem = shared_memory.SharedMemory(name=name)
    while os.getppid() != 1:
        ok, img = cap.read()
        if not ok:
            time.sleep(0.02)
            continue
        if img.nbytes > mem.size:
            return
        with seq.get_lock():
            mem.buf[:img.nbytes] = img.tobytes()
            size[0], size[1] = img.shape[:2]
            seq.value += 1


class Cam:
    """Камера в окремому процесі. Після паузи на айфоні картинку отримає лише новий процес, і то після кількох
    секунд тиші. Тому restart() вбиває процес, мовчить і піднімає свіжий, а запис і мотори живуть далі."""

    def __init__(self, cam):
        self.cam, self.p = cam, None
        self.mem = shared_memory.SharedMemory(create=True, size=3840 * 2160 * 3)
        self.start()

    def start(self):
        c = mp.get_context("spawn")
        self.seq, self.size, self.seen = c.Value("Q", 0), c.Array("i", 2), 0
        self.p = c.Process(target=cam_child, args=(self.cam, self.mem.name, self.seq, self.size), daemon=True)
        self.p.start()

    def read(self):
        end = time.time() + 0.2
        while time.time() < end:
            if self.seq.value != self.seen:
                with self.seq.get_lock():
                    self.seen = self.seq.value
                    h, w = self.size
                    return True, np.frombuffer(self.mem.buf, np.uint8, h * w * 3).reshape(h, w, 3).copy()
            time.sleep(0.002)
        return False, None

    def restart(self, gap):
        """gap = скільки секунд мовчати. Без тиші айфон вважає це тим самим сеансом і лишає паузу."""
        self.p.kill()
        self.p.join(2)
        time.sleep(gap)
        self.start()

    def release(self):
        self.p.kill()
        self.p.join(2)
        self.mem.close()
        self.mem.unlink()


class Mic:
    """Звук поруч із відео: WAV плюс системний час початку й кінця. ffmpeg avfoundation губить 12 % звуку, тому не він."""

    def __init__(self, name, path):
        import sounddevice as sd
        self.path, self.t0, self.t1, self.lost = path, None, None, 0
        self.w = wave.open(path, "wb")
        self.w.setnchannels(1)
        self.w.setsampwidth(2)
        self.w.setframerate(48000)
        self.s = sd.RawInputStream(samplerate=48000, channels=1, dtype="int16", device=name, blocksize=2400,
                                   latency="high", callback=self.cb)
        self.s.start()

    def cb(self, data, n, t, status):
        now = time.time()
        if self.t0 is None:
            self.t0 = now - n / 48000
        self.t1 = now
        self.lost += bool(status)
        self.w.writeframes(bytes(data))

    def close(self):
        self.s.stop()
        self.s.close()
        self.w.close()
        with open(self.path + ".json", "w") as f:
            json.dump({"t0": self.t0, "t1": self.t1, "overflows": self.lost}, f)


class Compass:
    """Напрям за картинкою: на скільки градусів повернулась від старту (+ = праворуч). Дивлюсь вище підлоги, на далеке."""
    W, H = 480, 270

    def __init__(self, floor):
        self.floor, self.f = floor, floor.c["f"] * self.W
        self.yaw, self.way, self.prev, self.sure = 0.0, 0.0, None, False     # way = проїхала вперед, м
        self.lsd, self.base, self.n, self.on_seam = cv2.createLineSegmentDetector(), None, 0, 0.0
        self.home, self.off = None, None     # картинка дому і зсув від неї (град, м)
        self.tilt = 0.0
        self.jerk, self.t_jerk, self.t_hand = (0, 0, 0), 0.0, 0.0   # рух за кадр (поворот, нахил, крен) і коли востаннє так рухали руки
        self.lie = 0.0          # на скільки градусів компас розійшовся зі швами

    def metres(self, y):
        c = self.floor.c
        return c["h"] / np.tan(np.maximum(c["pitch"] + np.arctan((y - self.H / 2) / self.f), 0.02))

    def pin(self):
        """Запам'ятати картинку цього місця: зсув від неї не накопичує похибку, на відміну від way."""
        self.home, self.off = self.prev, (0.0, 0.0)

    def from_home(self, g):
        """-> (град, м) від картинки дому або None, якщо її вже не впізнати."""
        out = []
        M = None
        for top, bot, q0 in ((20, int(self.H * 0.54), 0.01), (int(self.H * 0.6), self.H - 6, 0.003)):
            m = np.zeros_like(g)
            m[top:bot] = 255
            p = cv2.goodFeaturesToTrack(self.home, 200, q0, 5, mask=m)
            if p is None or len(p) < 12:
                return None
            c = np.float32([self.W / 2, self.H / 2])
            if M is None:
                h = self.home
                _, best, _, at = cv2.minMaxLoc(cv2.matchTemplate(g[:180], h[30:140, 150:330], cv2.TM_CCOEFF_NORMED))
                far = np.float32([at[0] - 150, at[1] - 30]) if best > 0.6 else np.float32([0, 0])
            guess = (p + far).astype(np.float32) if M is None else ((p - c) @ M[:, :2].T + M[:, 2] + c).astype(np.float32)
            q, ok, _ = cv2.calcOpticalFlowPyrLK(self.home, g, p, guess, winSize=(25, 25), maxLevel=4, flags=cv2.OPTFLOW_USE_INITIAL_FLOW)
            back, ok2, _ = cv2.calcOpticalFlowPyrLK(g, self.home, q, p.copy(), winSize=(25, 25), maxLevel=4, flags=cv2.OPTFLOW_USE_INITIAL_FLOW)
            k = (ok[:, 0] == 1) & (ok2[:, 0] == 1) & (np.abs(back - p).max((1, 2)) < 1)
            if k.sum() < 12:
                return None
            a, b = p[k][:, 0], q[k][:, 0]
            if M is None:
                M, _ = cv2.estimateAffinePartial2D(a - c, b - c, ransacReprojThreshold=1.5)
                if M is None:
                    return None
                out.append(-math.degrees(math.atan(M[0, 2] / self.f)))
            else:
                b = (b - c - M[:, 2]) @ np.linalg.inv(M[:, :2] / math.hypot(M[0, 0], M[1, 0])).T + c
                out.append(float(np.median(self.metres(a[:, 1]) - self.metres(b[:, 1]))))
        return out

    def lock(self):
        """Забути шви: тіло могли переставити. Наступний чіткий шов стане новим опорним."""
        self.base = None

    def seam(self, img):
        """Суддя для навчання: шви ламінату нікуди не їдуть, тож видно, наскільки бреше компас. Кермо їх не слухає:
        на іншій підлозі швів нема."""
        W, H = 960, 540
        g = cv2.cvtColor(cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        L = self.lsd.detect(g[320:])[0]
        self.on_seam = 0.0
        if L is None:
            return
        L = L.reshape(-1, 4) + [0, 320, 0, 320]
        w = np.hypot(L[:, 2] - L[:, 0], L[:, 3] - L[:, 1])
        L, w = L[w > 25], w[w > 25]
        if len(w) < 4:
            return
        f, c = self.floor.c["f"] * W, self.floor.c
        z1, z2 = (c["h"] / np.tan(c["pitch"] + np.arctan((L[:, k] - H / 2) / f)) for k in (1, 3))
        a = np.degrees(np.arctan2(z2 * (L[:, 2] - W / 2) / f - z1 * (L[:, 0] - W / 2) / f, z2 - z1))
        a = (a + 90) % 180 - 90
        mid, span = (0.0, 40.0) if self.base is None else (self.base - self.yaw - self.lie, 7.0)
        if abs(mid) > 50:                              # дивлюсь упоперек дощок: торці збивають, вірю компасу
            return
        B = np.arange(mid - span, mid + span, 0.5)
        b = B[(w * np.exp(-((B[:, None] - a) / 2.0) ** 2)).sum(1).argmax()]
        k = abs(a - b) < 4
        conf = float(w[k].sum() / w.sum()) if k.any() else 0.0
        if conf < (0.35 if self.base is None else 0.2):
            return
        b, self.on_seam = float(np.average(a[k], weights=w[k])), conf
        if self.base is None:
            self.base, self.lie = b + self.yaw, 0.0
        else:
            self.lie += 0.15 * (self.base - b - self.yaw - self.lie)

    def step(self, old, g, M):
        """Крок уперед: точки підлоги під носом мінус хитання, яке видно на далекому."""
        m = np.zeros_like(g)
        m[int(self.H * 0.66):self.H - 6] = 255
        p = cv2.goodFeaturesToTrack(old, 120, 0.005, 5, mask=m)
        if p is None or len(p) < 10:
            return
        q, ok, _ = cv2.calcOpticalFlowPyrLK(old, g, p, None, winSize=(21, 21), maxLevel=3)
        k = ok[:, 0] == 1
        if k.sum() < 10:
            return
        c = np.float32([self.W / 2, self.H / 2])
        a, b = p[k][:, 0], q[k][:, 0]
        b = (b - c - M[:, 2]) @ np.linalg.inv(M[:, :2] / math.hypot(M[0, 0], M[1, 0])).T + c
        d = self.metres(a[:, 1]) - self.metres(b[:, 1])
        d = float(np.median(d))
        if abs(d) < 0.04:                              # більше за кадр = мене несуть руками
            self.way += d

    def look(self, img):
        g = cv2.cvtColor(cv2.resize(img, (self.W, self.H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        old, self.prev, self.sure = self.prev, g, False
        self.n += 1
        if self.n % 3 == 0:
            self.seam(img)
            if self.home is not None:
                self.off = self.from_home(g)
        if old is None:
            return
        m = np.zeros_like(g)
        m[20:int(self.H * 0.54)] = 255
        p = cv2.goodFeaturesToTrack(old, 120, 0.01, 6, mask=m)
        if p is None or len(p) < 10:
            return
        q, ok, _ = cv2.calcOpticalFlowPyrLK(old, g, p, None, winSize=(21, 21), maxLevel=3)
        k = ok[:, 0] == 1
        if k.sum() < 10:
            return
        c = np.float32([self.W / 2, self.H / 2])
        M, _ = cv2.estimateAffinePartial2D(p[k] - c, q[k] - c, ransacReprojThreshold=1.0)
        if M is not None:
            self.yaw, self.sure = self.yaw - math.degrees(M[0, 2] / self.f), True
            self.jerk = (math.degrees(M[0, 2] / self.f), math.degrees(M[1, 2] / self.f), math.degrees(math.atan2(M[1, 0], M[0, 0])))
            self.tilt = self.tilt * 0.97 + self.jerk[1]
            if abs(self.tilt) > 4:                         # плавно підняли: саме тіло нахиляється до 1,6 град
                self.t_hand = time.time()
            if abs(self.jerk[0]) > HAND[0] or abs(self.jerk[1]) > HAND[1] or abs(self.jerk[2]) > HAND[2]:
                if time.time() - self.t_jerk < 0.5:          # один стрибок буває й від голої стіни, два поспіль = руки
                    self.t_hand = time.time()
                self.t_jerk = time.time()
            self.step(old, g, M)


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
        self.floor, self.way = Floor(), {"ahead": 0.0, "left": 0.0, "right": 0.0, "new": False}
        self.compass = Compass(self.floor)
        self.order, self.base, self.to_base = 0, None, False
        self.anchor = None                   # (напрям, шлях), де стояти в hold; None = тут
        self.img, self.known = None, []      # свіжий кадр і підписи вже побачених речей
        self.frozen = False     # камера шле той самий кадр: їхати не можна

    # ---- зір ----
    def see(self):
        cap = cv2.VideoCapture(self.a.source) if self.a.source else Cam(self.a.cam)
        out, mic, ts, t_eye = None, None, [], 0.0
        n, t0 = 0, time.time()
        tries = 0
        prev, t_live, t_open = None, time.time(), time.time()
        while self.running:
            ok, img = cap.read()
            if self.a.source:
                if not ok:
                    break
            else:
                # Айфон на паузі шле той самий кадр 30 разів на секунду: жива камера завжди трохи шумить, а ця ні.
                now = time.time()
                small = img[::16, ::16].astype("int16") if ok else None
                if ok and (prev is None or abs(small - prev).mean() > STILL):
                    t_live = now
                    if self.frozen:
                        print(f"{time.strftime('%T')} камера ожила", flush=True)
                        self.note, tries = "", 0
                    self.frozen = False
                prev = small if ok else prev
                if now - t_live > FROZEN_S:
                    if not self.frozen:
                        self.frozen, self.note = True, "камера замерзла, стою"
                        with self.lock:
                            self.dets = []
                        print(f"{time.strftime('%T')} камера замерзла, стоп", flush=True)
                        threading.Thread(target=bot, args=("stop", self.a.dry), daemon=True).start()
                    if now - t_live > REOPEN_S and now - t_open > WAKE_S:
                        gap = GAPS[min(tries, len(GAPS) - 1)]
                        tries += 1
                        print(f"{time.strftime('%T')} перепідключаю камеру, мовчу {gap} с", flush=True)
                        cap.restart(gap)
                        t_open = time.time()
                    continue
                if not ok:
                    continue
            if self.a.eye and time.time() - t_eye > 0.4:   # чистий кадр для Claude, підміна файлу атомарна
                t_eye = time.time()
                cv2.imwrite(self.a.eye + ".tmp.jpg", cv2.resize(img, (960, 540)))
                os.replace(self.a.eye + ".tmp.jpg", self.a.eye)
            r = self.model(img, imgsz=self.a.imgsz, conf=self.a.conf, verbose=False)[0]
            H, W = img.shape[:2]
            dets = []
            for b in r.boxes:
                x1, y1, x2, y2 = b.xyxy[0].tolist()
                dets.append((self.names[int(b.cls)], float(b.conf), (x1 + x2) / 2 / W, (y1 + y2) / 2 / H, (y2 - y1) / H, (x2 - x1) / W))
            way = self.floor.look(img)
            self.compass.look(img)
            now = time.time()
            with self.lock:
                self.dets, self.t_frame, self.way, self.img = dets, now, way, img
                for d in dets:
                    self.last_seen[d[0]] = now
            n += 1
            if now - t0 >= 1:
                self.fps, n, t0 = n / (now - t0), 0, now
            if self.a.record:
                vis = r.plot()
                cv2.putText(vis, f"{self.fps:.0f} fps  goal: {self.goal[0]} {self.goal[1] or ''}  {way['ahead']:.2f} m",
                            (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (77, 201, 255), 2)
                if out is None:
                    out = cv2.VideoWriter(self.a.record, cv2.VideoWriter_fourcc(*"mp4v"), 30, (W, H))
                    if self.a.mic is not None:
                        mic = Mic(self.a.mic, self.a.record + ".wav")
                out.write(vis)
                ts.append(now)
        cap.release()
        if out:
            out.release()
            with open(self.a.record + ".t.json", "w") as f:
                json.dump(ts, f)
        if mic:
            mic.close()
        self.running = False

    # ---- відстань ----
    def dist(self, t):
        """Метри до об'єкта за низом його рамки. Низ за кадром = впритул."""
        return self.floor.dist(t[3] + t[4] / 2) or self.floor.near

    def fwd(self, y=FWD_Y, sec=PULSE, x=FWD):
        """Один імпульс уперед, лише якщо підлога вільна. False = далі не можна."""
        w = self.way
        if self.frozen or time.time() - self.t_frame > LOST_S:
            return False
        if w["ahead"] < STOP_D:
            self.note = "підлога нова, не знаю її" if w["new"] else f"перешкода {w['ahead']:.2f} м"
            return False
        bot(f"drive {x} {y} {sec}", self.a.dry)
        return True

    def turn(self, off):
        """Повернути на місці: off < 0 ліворуч."""
        y = round(128 - max(-STEER_MAX, min(STEER_MAX, off * STEER)))
        bot(f"drive 128 {y} {PULSE}", self.a.dry)
        time.sleep(0.35)

    @staticmethod
    def aim(off):
        return round(FWD_Y + max(-STEER_MAX, min(STEER_MAX, off * STEER)))

    # ---- щоденник і новизна ----
    def crop(self, img, t):
        H, W = img.shape[:2]
        _, _, cx, cy, h, w = t
        return img[max(0, int((cy - h / 2) * H)):int((cy + h / 2) * H), max(0, int((cx - w / 2) * W)):int((cx + w / 2) * W)]

    def sign(self, img, t):
        c = cv2.cvtColor(self.crop(img, t), cv2.COLOR_BGR2HSV)
        s = cv2.calcHist([c], [0, 1, 2], None, [12, 4, 4], [0, 180, 0, 256, 0, 256])
        return cv2.normalize(cv2.GaussianBlur(s.reshape(12, 16), (3, 3), 0), None).flatten()

    def fresh(self, s):
        return all(float(np.dot(s, k)) < SAME for k in self.known)

    def diary(self, what, t=None):
        if not self.a.diary:
            return
        os.makedirs(self.a.diary, exist_ok=True)
        name = time.strftime("%H%M%S") + ".jpg"
        with self.lock:
            img = self.img
        cv2.imwrite(os.path.join(self.a.diary, name), img)
        row = {"t": time.time(), "what": what, "img": name}
        if t:
            row |= {"cls": t[0], "conf": round(t[1], 2), "m": round(self.dist(t), 2)}
        with open(os.path.join(self.a.diary, "diary.jsonl"), "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # ---- режими без цілі ----
    def stroll(self, m):
        w = self.way
        if self.fwd(self.aim(0.15 if w["right"] > w["left"] * 1.5 else -0.15 if w["left"] > w["right"] * 1.5 else 0)):
            self.note, m["n"], m["side"] = f"гуляю, вільно {w['ahead']:.1f} м", 0, 0
            return
        m["side"] = m.get("side") or (1 if w["right"] >= w["left"] else -1)   # почала крутитись = у той самий бік
        m["n"] = m.get("n", 0) + 1
        if m["n"] > 14:
            self.goal, self.note = ("stop", None), "затиснута з усіх боків, поклич Claude"
            return
        self.turn(0.5 * m["side"])

    def curious(self, m):
        with self.lock:
            dets, img = [d for d in self.dets if d[4] > 0.05 and d[5] < 0.7], self.img
        got = [(d, self.sign(img, d)) for d in dets]
        aim = m.get("aim")
        if aim is None:
            new = [g for g in got if self.fresh(g[1])]
            if new:
                m["aim"], m["t"] = max(new, key=lambda g: g[0][4])[1], time.time()
                self.note = "о, щось нове"
                return
            m["look"] = m.get("look", 0) + 1
            if m["look"] % 12 < 8:
                self.note = "озираюсь"
                self.turn(0.5)
                time.sleep(0.4)
            else:
                self.stroll(m)
            return
        hit = max(got, key=lambda g: float(np.dot(g[1], aim)), default=None)
        if hit is None or float(np.dot(hit[1], aim)) < 0.6:
            if time.time() - m["t"] > 2:
                self.note, m["aim"] = "загубила, шукаю інше", None
            time.sleep(0.05)
            return
        t, m["aim"], m["t"] = hit[0], hit[1] * 0.5 + aim * 0.5, time.time()
        m["aim"] /= np.linalg.norm(m["aim"])
        off, d = t[2] - 0.5, self.dist(t)
        if abs(off) > (CENTER_TOL if d < 0.6 else SPIN):
            self.note = f"повертаюсь до {t[0]}"
            self.turn(off)
        elif d < 0.5 or not self.fwd(self.aim(off)):
            self.known += [m["aim"], hit[1]]
            m["aim"], m["look"] = None, 0
            self.diary("роздивилась", t)
            self.note = f"роздивилась: {t[0]} {t[1]:.0%}, {d:.2f} м"
            print(f"{time.strftime('%T')} {self.note}", flush=True)
            time.sleep(2)
        else:
            self.note = f"їду до {t[0]}, {d:.2f} м"

    def hold(self, m):
        """Тримаю напрям і місце. Ліворуч тіло крутиться саме, тож зайвий поворот праворуч здебільшого минає без мене."""
        c = self.compass
        if self.frozen or time.time() - c.t_hand < 0.8:   # у руках: мотори мовчать, поставлять = новий дім
            m.clear()
            self.anchor, self.note = None, "камера замерзла" if self.frozen else "у руках"
            time.sleep(0.05)
            return
        if "home" not in m:                            # дім = картинка тут; після move ціль може бути на кілька см далі
            yaw, way = self.anchor or (c.yaw, c.way)
            if not self.anchor:
                c.lock()
            m["home"], m["abs"], m["seen"], self.anchor = (yaw - c.yaw, way - c.way), yaw, time.time(), None
            c.pin()
            if self.to_base:                           # дім = картинка бази
                self.to_base, c.home = False, self.base
                time.sleep(0.4)
                if c.off is None:
                    self.note = "бази звідси не впізнаю"
                    m.clear()
                    self.goal = ("stop", None)
                    print(self.note, flush=True)
                    return
                m["home"], m["abs"] = (0.0, 0.0), c.yaw - c.off[0]
                print(f"до бази {-c.off[0]:+.1f} град, {-c.off[1] * 100:+.0f} см", flush=True)
            print(f"{time.strftime('%T')} дім тут", flush=True)
        if c.off:
            turn, off = c.off[0] - m["home"][0], c.off[1] - m["home"][1]     # + = віднесло праворуч / вперед
            if abs(off) > 0.22:                        # саме так далеко не тікаю: пересунули, дім тепер тут
                m.clear()
                return
            m["abs"] += 0.1 * (c.yaw - turn - m["abs"])
            m["seen"] = time.time()
        else:                                          # картинку дому загубила: повертаюсь за компасом, місце не чіпаю
            turn, off = c.yaw - m["abs"], 0.0
            if time.time() - m["seen"] > 1.5 and c.sure:       # нова картинка дому тут, але напрям лишаю старий
                m["home"], m["seen"] = (m["abs"] - c.yaw, 0.0), time.time()
                c.pin()
                print(f"{time.strftime('%T')} дім загубила, місце беру тут, напрям старий ({turn:+.0f} град)", flush=True)
        self.note = f"тримаюсь: {turn:+.1f} град, {off * 100:+.0f} см"
        if turn < -HOLD_TOL or turn > 2.5 * HOLD_TOL:
            m["push"] = min(m.get("push", 22) + 6, 60)
            bot(f"drive 128 {128 + m['push'] if turn > 0 else 128 - m['push']} 0.35", self.a.dry)
        elif abs(off) > HOLD_M:
            m["sec"] = min(m.get("sec", 0.4) + 0.2, 1.2)
            bot(f"drive {150 if off > 0 else 100} {128 if off > 0 else FWD_Y} {m['sec']:.1f}", self.a.dry)   # назад на своє місце, тут підлога вже перевірена
            time.sleep(0.5)
        else:
            m["push"], m["sec"] = 22, 0.4
        time.sleep(0.2)

    def guard(self, m):
        with self.lock:
            now = {d[0]: d for d in self.dets if d[1] > 0.5}
        t = time.time()
        for c, d in now.items():
            if t - m.get(c, 0) > 10:
                self.diary("з'явилось", d)
                self.note = f"бачу: {c}, {self.dist(d):.1f} м"
                print(f"{time.strftime('%T')} {self.note}", flush=True)
            m[c] = t
        time.sleep(0.2)

    # ---- рефлекси ----
    def target(self, cls):
        with self.lock:
            a = ALIAS.get(cls, {cls: 0})
            c = [d for d in self.dets if d[1] >= a.get(d[0], 2)]
        return max(c, key=lambda d: d[1]) if c else None

    def act(self):
        roared = False
        memo, t_memo = {}, 0.0         # пам'ять режиму, нова на кожну мету
        t_hit, side = 0.0, 1           # коли й з якого боку востаннє бачила ціль
        while self.running:
            mode, cls = self.goal
            if mode == "stop" or (cls is None and mode not in FREE):
                roared = False
                time.sleep(0.1)
                continue
            if mode != "hold" and time.time() - self.t_goal > (SEEK_S if mode == "find" else FREE_S if mode in FREE else GOAL_S):
                self.goal, self.note = ("stop", None), "час мети вийшов"
                bot("stop", self.a.dry)
                continue
            if time.time() - self.t_frame > LOST_S:
                self.note = "кадр застиг, стою"
                time.sleep(0.1)
                continue
            if t_memo != self.t_goal:
                memo, t_memo = {}, self.t_goal
            if mode in FREE:
                getattr(self, mode)(memo)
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
            _, conf, cx, cy, h, _ = t
            d = self.dist(t)
            off = cx - 0.5
            t_hit, side = time.time(), (off or 1)
            y = round(128 - max(-STEER_MAX, min(STEER_MAX, off * STEER)))
            keep = {"meet": MEET_D, "stalk": STALK_D}.get(mode)
            near = mode == "look" or (d <= keep if keep else h >= NEAR_BY.get(cls, NEAR) or d <= STOP_D)
            if abs(off) > SPIN or (near and abs(off) > CENTER_TOL):
                self.note = f"{cls} {'ліворуч' if off < 0 else 'праворуч'}, кручусь"
                bot(f"drive 128 {y} {PULSE}", self.a.dry)
            elif not near:
                self.note = f"{cls} їду, {d:.2f} м"
                if not self.fwd(self.aim(off)):
                    time.sleep(0.2)
            else:
                self.note = f"{cls} прямо, {d:.2f} м"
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
        for t in sorted(dets, key=lambda d: -d[4])[:8]:
            name, conf, cx, cy, h, _ = t
            side = "ліворуч" if cx < 0.4 else "праворуч" if cx > 0.6 else "прямо"
            parts.append(f"{name} {side} ({cx:.2f}), {self.dist(t):.2f} м, {conf:.0%}")
        w = self.way
        return json.dumps({
            "fps": round(self.fps, 1), "frame_age_s": round(age, 2), "frozen": self.frozen,
            "goal": " ".join(x for x in self.goal if x), "note": self.note,
            "yaw": round(self.compass.yaw, 1), "seam_lie": round(self.compass.lie, 1) if self.compass.on_seam else None, "way_m": round(self.compass.way, 2), "free_m": {k: w[k] for k in ("ahead", "left", "right")}, "new_floor": w["new"], "ruler": self.floor.c["src"],
            "see": parts or ["нічого"],
        }, ensure_ascii=False)

    def go(self, x, y, sec):
        """Ручна команда під наглядом: вперед = раз на 50 мс дивлюсь на підлогу і обриваю."""
        try:
            x, y, sec = int(x), int(y), min(float(sec), 3)
        except ValueError:
            return "err: go X Y С"
        self.goal = ("stop", None)
        if x >= 128:
            return bot(f"drive {x} {y} {sec}", self.a.dry)
        if self.frozen or self.way["ahead"] < STOP_D:
            return f"стою: {'камера замерзла' if self.frozen else 'нова підлога' if self.way['new'] else 'перешкода ' + str(self.way['ahead']) + ' м'}"
        r = []
        th = threading.Thread(target=lambda: r.append(bot(f"drive {x} {y} {sec}", self.a.dry)))
        th.start()
        low = 0
        while th.is_alive():
            low = low + 1 if self.way["ahead"] < STOP_D or time.time() - self.t_frame > LOST_S else 0
            if low >= 2:
                bot("stop", self.a.dry)
                th.join(5)
                return f"стала сама: попереду {self.way['ahead']} м{', нова підлога' if self.way['new'] else ''}"
            time.sleep(0.05)
        return f"{r[0]}, попереду {self.way['ahead']} м"

    def move(self, cm):
        """Плавний хід на cm сантиметрів: швидкість і кермо міняю на ходу, десять разів на секунду."""
        try:
            goal = float(cm) / 100
        except ValueError:
            goal = 0
        side, goal = (1 if goal > 0 else -1), abs(goal)
        if not 0.05 <= goal <= 2:
            return "err: move СМ, 5..200 або -5..-200"
        order, self.goal = self.order, ("stop", None)
        self.compass.lock()
        time.sleep(0.5)
        yaw0, way0, t0 = self.compass.yaw, self.compass.way, time.time()
        push, why, t_sure, past, bias = 22.0, "", t0, [], 0.0
        while True:
            now, gone, err = time.time(), side * (self.compass.way - way0), self.compass.yaw - yaw0
            t_sure = now if self.compass.sure else t_sure
            past = [p for p in past if now - p[0] < 0.6] + [(now, gone)]      # швидкість за пів секунди: гойдання не заважає
            v = (gone - past[0][1]) / max(now - past[0][0], 0.2)
            if gone + v * COAST >= goal:
                why = "доїхала"
            elif self.order != order:
                why = "спинили"
            elif self.frozen or now - self.t_frame > LOST_S or now - t_sure > LOST_S:
                why = "осліпла"
            elif self.compass.t_hand > t0:
                why = "взяли в руки"
            elif side > 0 and self.way["ahead"] < STOP_D:
                why = "нова підлога" if self.way["new"] else f"перешкода {self.way['ahead']:.2f} м"
            elif abs(err) > 25:
                why = "занесло"
            elif now - t0 > 5 + goal / 0.05:
                why = "задовго"
            if why:
                break
            want = min(0.12, 0.05 + (goal - gone) * 0.4)
            push = max(14.0, min(42.0, push + (1.0 if v < want else -1.5)))
            bias = max(-20.0, min(20.0, bias + err * 0.15)) if side < 0 else 0.0
            y = round(FWD_Y - max(-35, min(35, err * 4))) if side > 0 else round(128 + max(-35, min(35, err * 3 + bias)))
            r = bot(f"live {128 - side * round(push)} {y}", self.a.dry)
            if r.startswith("err"):
                why = r
                break
            print(f"  move {now - t0:4.1f} с, {gone * 100:4.0f} см, {v * 100:4.0f} см/с, {err:+.1f} град, X {128 - side * round(push)} Y {y}", flush=True)
            time.sleep(0.1)
        bot("stop", self.a.dry)
        if why == "спинили":
            return why
        time.sleep(1)
        gone, err = side * (self.compass.way - way0), self.compass.yaw - yaw0
        self.anchor = (yaw0, way0 + side * goal) if why == "доїхала" else None
        self.t_goal, self.goal = time.time(), ("hold", None)
        return f"{why}: {gone * 100:.0f} см, {err:+.1f} град, {time.time() - t0:.1f} с" + (
            f", за швом {err + self.compass.lie:+.1f} град" if self.compass.on_seam else "")

    def serve(self):
        srv = socket.create_server(CTRL)
        srv.settimeout(0.5)
        while self.running:
            try:
                c, _ = srv.accept()
            except socket.timeout:
                continue
            threading.Thread(target=self.answer, args=(c,), daemon=True).start()   # move їде довго, а stop чекати не може
        srv.close()

    def answer(self, c):
        with c:
            line = c.recv(256).decode().strip()
            w = line.split()
            if w and w[0] in ("goal", "move", "go", "back", "quit"):
                self.order += 1                    # нова команда скасовує move, який ще їде
            if line == "state":
                msg = self.summary()
            elif len(w) == 3 and w[0] == "goal" and w[1] in ("follow", "look", "roar", "find", "meet", "stalk"):
                self.t_goal, self.goal, msg = time.time(), (w[1], w[2]), f"ok {w[1]} {w[2]}"
            elif len(w) == 2 and w[0] == "goal" and w[1] in FREE:
                self.t_goal, self.goal, msg = time.time(), (w[1], None), f"ok {w[1]}"
            elif line == "floor":
                self.floor = self.compass.floor = Floor()   # заразом перечитує floor.json після калібрування
                msg = "ok запам'ятаю підлогу з наступного кадру"
            elif w and w[0] == "base":
                im = cv2.imread(w[1]) if len(w) > 1 else self.img
                self.base = None if im is None else cv2.cvtColor(cv2.resize(im, (Compass.W, Compass.H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
                msg = "err: нема картинки" if im is None else "ok база"
            elif line == "back":
                self.goal = ("stop", None)
                time.sleep(0.3)
                self.anchor, self.to_base = None, self.base is not None
                self.t_goal, self.goal = time.time(), ("hold", None)
                msg = "ok back" if self.to_base else "err: бази нема"
            elif len(w) == 2 and w[0] == "move":
                msg = self.move(w[1])
            elif len(w) == 4 and w[0] == "go":
                msg = self.go(*w[1:])
            elif line == "goal stop":
                self.goal, msg = ("stop", None), "ok stop"
                bot("stop", self.a.dry)
            elif line == "quit":
                self.goal, self.running, msg = ("stop", None), False, "ok bye"
                bot("stop", self.a.dry)
            else:
                msg = "err: state | goal follow|look|roar|find|meet|stalk КЛАС | goal stroll|curious|guard|hold|stop | go X Y С | move СМ | floor | quit"
            c.sendall((msg + "\n").encode())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cam", default="1", help="номер камери OpenCV або частина назви (iPhone; треба --with pyobjc-framework-AVFoundation)")
    p.add_argument("--source", help="відеофайл замість камери")
    p.add_argument("--model", default="yolo11n.pt")
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--conf", type=float, default=0.35)
    p.add_argument("--record", help="писати відео з рамками сюди (.mp4)")
    p.add_argument("--mic", help="назва мікрофона (частина), писати звук поруч із --record; треба --with sounddevice")
    p.add_argument("--eye", help="двічі на секунду класти сюди свіжий кадр без рамок (.jpg)")
    p.add_argument("--diary", help="тека щоденника: фото і diary.jsonl для curious і guard")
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
