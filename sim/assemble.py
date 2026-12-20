#!/usr/bin/env python3
"""Політ деталей: тіло злітається докупи. Не фізика, а анімація тієї самої моделі. python assemble.py out.mp4 [--still T]"""
import argparse, math, subprocess
import mujoco, numpy as np, film, tests
ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--still', type=float); a = ap.parse_args()
s = tests.scene('balance', 20, None); film.dress(s); s.compile(); m, d = s.m, s.d
home = d.qpos.copy(); ORDER = ['Мотор', 'Рамка ніг', 'Балка 11', 'Опора 1', 'Опора 2', 'Опора 3', 'Рамка блока', 'Стяжка', 'Блок', 'Кишеня, полиця', 'Кишеня, звʼязка', 'Кишеня, губа', 'Кишеня, бік', 'Телефон', 'Кишеня, прокладка', 'Кишеня, гак', 'Стійка', 'Кишеня, підпора', 'Кишеня, щока']
B = []
for g in s.G:
    if g.startswith('Колесо'): continue
    ad = m.jnt_qposadr[m.body_jntadr[s.bid[g]]]; p = home[ad:ad+3] - [0, 0, .115]; st = next(i for i, o in enumerate(ORDER) if g.startswith(o))
    v = np.array([p[0]*4.2, p[1]*2.2, p[2]*1.0]); n = np.linalg.norm(v[:2])
    if g.startswith('Стійка'): v = np.array([.17 if 'перед' in g else -.2, np.sign(p[1])*.13, .03])
    if g == 'Телефон': v = np.array([.2, 0, .02])
    if g == 'Блок': v = np.array([-.03, 0, .12])
    if 'підпора' in g: v = np.array([.2, 0, .02])
    if 'щока' in g: v = np.array([.2, np.sign(p[1])*.09, .05])
    if g.startswith('Мотор'): v = np.array([0, np.sign(p[1])*.09, .01])
    v[2] = max(v[2], -(p[2] + .115) + .03); B.append((ad, v, st))
HOLD, STEP, FLY, END = 1.0, .34, .8, 5.5; T = HOLD + STEP*(len(ORDER)-1) + FLY + END; ease = lambda u: 1 - (1 - min(1, max(0, u)))**3
r = mujoco.Renderer(m, 1080, 1920); opt = mujoco.MjvOption(); opt.geomgroup[:] = [1, 1, 1, 0, 0, 0]; cam = mujoco.MjvCamera()
ff = None if a.still is not None else subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1920x1080', '-r', '30', '-i', '-', '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', a.out], stdin=subprocess.PIPE)
for t in ([a.still] if a.still is not None else np.arange(0, T, 1/30)):
    d.qpos[:] = home
    for ad, v, st in B:
        k = 1 - ease((t - HOLD - STEP*st)/FLY); d.qpos[ad:ad+3] = home[ad:ad+3] + v*k; d.qpos[ad+2] += .006*k*math.sin(2*t + st)
    mujoco.mj_forward(m, d); u = ease(t/(T - END)); cam.azimuth = -60 + 205*min(1, t/(T - END)) + 11*max(0, t - (T - END)); cam.elevation = -14; cam.distance = .86 - .36*u; cam.lookat[:] = [0, 0, .115]
    r.update_scene(d, cam, opt); img = r.render()
    if a.still is not None:
        from PIL import Image; Image.fromarray(img).save(a.out)
    else: ff.stdin.write(img.tobytes())
if ff: ff.stdin.close(); ff.wait()
print('тривалість', round(T, 2), 'злетілось на', round(T - END, 2))
