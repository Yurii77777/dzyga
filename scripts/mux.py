"""Склеює запис reflex.py з його звуком: r.mp4 + r.mp4.wav + r.mp4.t.json -> r-av.mp4.

Частота кадрів у поїздці плаває (19-30 fps), тому середня частота розводить картинку і звук на секунди.
Тут кожен кадр стає на свою справжню мітку часу: на виході рівні 30 fps, де на кожен тик береться
останній кадр, знятий до цієї миті. Нуль часу = перший кадр.

  uv run --no-project --with opencv-python-headless python scripts/mux.py r.mp4
"""
import json
import os
import subprocess
import sys
import wave

import cv2

FPS = 30
v = sys.argv[1]
ts = json.load(open(v + ".t.json"))
if os.path.exists(v + ".wav"):       # новий запис: sounddevice, поруч час першого й останнього семплу
    aud = v + ".wav"
    m = json.load(open(aud + ".json"))
    a0, real = m["t0"], m["t1"] - m["t0"]
    with wave.open(aud) as w:
        have = w.getnframes() / w.getframerate()
else:                                # старий: ffmpeg avfoundation губить близько 12 % пакетів, рівномірно
    aud = v + ".mka"
    pk = [x.split(",") for x in subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "packet=pts_time,size",
         "-of", "csv=p=0", aud], text=True).split()]
    a0 = float(pk[0][0])
    have = sum(int(x[1]) for x in pk) / 2 / 48000
    real = float(pk[-1][0]) - a0 + int(pk[-1][1]) / 2 / 48000
tempo = have / real                  # <1: частина звуку загублена, розтягнути до справжньої довжини без зміни висоти
off = a0 - ts[0]  # >0: звук почався пізніше за перший кадр
out = v[:-4] + "-av.mp4"
cap = cv2.VideoCapture(v)
W, H = int(cap.get(3)), int(cap.get(4))
af = f"asetpts=N/SR/TB,atempo={tempo:.6f}," + (f"adelay={off * 1000:.0f}:all=1" if off >= 0 else f"atrim=start={-off:.3f},asetpts=PTS-STARTPTS")
ff = subprocess.Popen(
    ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
     "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", aud,
     "-map", "0:v", "-map", "1:a", "-c:v", "h264_videotoolbox", "-b:v", "12M", "-pix_fmt", "yuv420p",
     "-c:a", "aac", "-b:a", "160k", "-af", af, "-shortest", out], stdin=subprocess.PIPE)
tick = 0
ok, img = cap.read()
for i in range(len(ts)):
    if not ok:
        break
    end = ts[i + 1] - ts[0] if i + 1 < len(ts) else ts[i] - ts[0] + 1 / FPS
    while tick / FPS < end:
        ff.stdin.write(img.data)
        tick += 1
    ok, img = cap.read()
ff.stdin.close()
if ff.wait():
    raise SystemExit("ffmpeg впав")
print(f"{out}  {tick / FPS:.1f} с, кадрів знято {len(ts)}, звук стартував на {off:+.2f} с від першого кадру, темп звуку {tempo:.4f}")
