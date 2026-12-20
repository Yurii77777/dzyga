#!/usr/bin/env python3
"""Кіно з runs/*.npz. python film.py ТЕГ out.mp4 --t0 1.9 --t1 2.5 --slow 8 --cam AZ,EL,DIST --look x,y,z [--track]"""
import argparse, pathlib, subprocess, re
import mujoco, numpy as np, tests
def dress(s):
    """Світло, підлога, кольори."""
    S = s.S
    S.add_texture(name='sky', type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT, rgb1=[.20, .24, .30], rgb2=[.07, .08, .11], width=512, height=3072)
    t = S.add_texture(name='grid', type=mujoco.mjtTexture.mjTEXTURE_2D, builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER, rgb1=[.17, .20, .25], rgb2=[.20, .235, .29], width=512, height=512)
    g = S.add_material(name='grid', texrepeat=[20, 20], reflectance=.12, texuniform=False); g.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = 'grid'
    w = S.worldbody; S.geom('floor').material = 'grid'
    for n, c in (('table', [.55, .36, .2, 1]), ('wall', [.95, .77, .2, 1])):
        if S.geom(n): S.geom(n).rgba = c
    w.add_light(pos=[.6, -.8, 1.9], dir=[-.3, .4, -1], type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL, castshadow=True, diffuse=[.75, .75, .72], specular=[.25]*3)
    w.add_light(pos=[-1, 1, 1.5], dir=[.5, -.5, -.8], type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL, castshadow=False, diffuse=[.28, .3, .36], specular=[0]*3)
    S.visual.headlight.ambient = [.32]*3; S.visual.headlight.diffuse = [.15]*3; S.visual.map.znear = .02

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('tag'); ap.add_argument('out'); ap.add_argument('--t0', type=float, default=0); ap.add_argument('--t1', type=float, default=99)
    ap.add_argument('--slow', type=float, default=1); ap.add_argument('--cam', default='130,-14,0.75'); ap.add_argument('--look', default='0,0,0.09'); ap.add_argument('--track', action='store_true'); ap.add_argument('--still', action='store_true'); a = ap.parse_args()
    m_ = re.match(r'([a-z]+)_p([\d.]+)(?:_a([\d.]+))?', a.tag); name, pin, arg = m_[1], float(m_[2]), m_[3] and float(m_[3].rstrip('.'))
    s = tests.scene(name, pin, arg); dress(s)
    s.compile(); m, d = s.m, s.d; F = np.load(tests.RUNS/f'{a.tag}.npz')['frames']; F = F[(F[:, 0] >= a.t0) & (F[:, 0] <= a.t1)]
    r = mujoco.Renderer(m, 1080, 1920); opt = mujoco.MjvOption(); opt.geomgroup[:] = [1, 1, 1, 0, 0, 0]
    cam = mujoco.MjvCamera(); cam.azimuth, cam.elevation, cam.distance = map(float, a.cam.split(',')); look = np.array([float(v) for v in a.look.split(',')])
    times = np.arange(F[0, 0], F[-1, 0], 1/30/a.slow); ff = None if a.still else subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '1920x1080', '-r', '30', '-i', '-', '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', a.out], stdin=subprocess.PIPE)
    p = None
    for t in times:
        k = min(np.searchsorted(F[:, 0], t), len(F)-1); d.qpos[:] = F[k, 1:1+m.nq]; mujoco.mj_forward(m, d)
        if a.track: q = d.xpos[s.bid['Блок']].copy(); p = q if p is None else p + (q - p)*min(1, .12); cam.lookat[:] = [p[0] + look[0], p[1]*.3 + look[1], look[2]]
        else: cam.lookat[:] = look
        r.update_scene(d, cam, opt); img = r.render()
        if a.still:
            from PIL import Image; Image.fromarray(img).save(a.out); break
        ff.stdin.write(img.tobytes())
    if ff: ff.stdin.close(); ff.wait()

if __name__ == '__main__': main()
