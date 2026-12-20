#!/usr/bin/env python3
"""Випробування тіла. python tests.py НАЗВА [--pin 20] [--arg X]: рахує, пише runs/НАЗВА*.npz і рядок підсумку.

  off       мотори вимкнено, стоїть на підлозі        balance   мій балансир тримає рівновагу 6 с
  push      балансир + поштовх у спину, --arg Н·с     nophone   балансир, налаштований з телефоном, але без нього
  table     з'їзд зі столу 75 см                       wall      розгін і удар об стіну
  speeding  розгін до 0,45 м/с, майже межа мотора
  drop      впустили з рук рівно на колеса, --arg м
"""
import argparse, json, math, pathlib, sys
import mujoco, numpy as np, scipy.linalg
import robot
HERE = pathlib.Path(__file__).parent; RUNS = HERE/'runs'/f'v{robot.bb.V}'; RUNS.mkdir(parents=True, exist_ok=True)
FLOOR = dict(friction=[.8, .005, .0001], solref=[.004, 1], condim=4)

def gains(s):
    """LQR для маятника на колесах. Стан: шлях, швидкість, нахил, кутова швидкість."""
    m, d = s.m, s.d; tot = m.body_subtreemass[0]; wid = [s.bid[f'Колесо {x}'] for x in ('лівий', 'правий')]; r = .0344
    mw = sum(m.body_mass[w] for w in wid); mb = tot - mw; ax = d.xpos[wid].mean(0)
    com = sum(m.body_mass[i]*d.xipos[i] for i in range(1, m.nbody) if i not in wid)/mb - ax; l = math.hypot(com[0], com[2]); I = 0
    for i in range(1, m.nbody):
        if i in wid: continue
        R = d.ximat[i].reshape(3, 3); q = d.xipos[i] - ax - com; I += (R @ np.diag(m.body_inertia[i]) @ R.T)[1, 1] + m.body_mass[i]*(q[0]**2 + q[2]**2)
    Iw = sum(m.body_inertia[w].max() for w in wid); g = 9.81; a11 = mb + mw + Iw/r**2; a12 = mb*l; a22 = I + mb*l*l
    Mi = np.linalg.inv([[a11, a12], [a12, a22]]); G = Mi @ [[0], [mb*g*l]]; U = Mi @ [[1/r], [-1]]
    A = np.array([[0, 1, 0, 0], [0, 0, G[0, 0], 0], [0, 0, 0, 1], [0, 0, G[1, 0], 0]]); Bm = np.array([[0], [U[0, 0]], [0], [U[1, 0]]])
    P = scipy.linalg.solve_continuous_are(A, Bm, np.diag([20, 8, 60, 1.]), [[60.]]); K = (Bm.T @ P)[0]/60
    return K, math.atan2(com[0], com[2]), l

def scene(name, pin, arg, breakable=True, phone=True):
    z = .75 if name == 'table' else (arg or .3) if name == 'drop' else 0
    s = robot.Sim(pin_n=pin, breakable=breakable, start_z=z*1e3, phone=phone and name != 'nophone'); w = s.S.worldbody
    w.add_geom(name='floor', type=mujoco.mjtGeom.mjGEOM_PLANE, size=[4, 4, .1], **FLOOR)
    if name == 'table': w.add_geom(name='table', type=mujoco.mjtGeom.mjGEOM_BOX, size=[.3, .4, .0125], pos=[-.12, 0, .75-.0125], **FLOOR)
    if name == 'wall': w.add_geom(name='wall', type=mujoco.mjtGeom.mjGEOM_BOX, size=[.02, .5, .25], pos=[.5, 0, .25], **FLOOR)
    return s

def run(name, pin, arg, slow=1, breakable=True, secs=None, phone=True):
    s = scene(name, pin, arg, breakable, phone)
    s.compile(); m, d = s.m, s.d; K, lean0, l = gains(s); T = secs or dict(off=2.5, balance=6, push=4, nophone=4, table=2.5, wall=3.4, speeding=3, drop=2)[name]
    if name == 'nophone': K, lean0, l = K0
    wh = [s.bid[f'Колесо {x}'] for x in ('лівий', 'правий')]; x0 = d.xpos[wh].mean(0)[0]; rng = np.random.default_rng(1)
    fr, N, u, hist, fell, xr = [], int(T/m.opt.timestep), np.zeros(2), [], None, 0.0; mb = s.bid['Мотор лівий']; block = s.bid['Блок']
    for i in range(N):
        t = d.time
        if i % 20 == 0 and name not in ('off', 'drop'):               # 100 разів на секунду, із шумом і запізненням 10 мс
            th = s.pitch() + lean0 + rng.normal(0, math.radians(.15)); wy = d.cvel[mb][1] + rng.normal(0, .02)
            q = np.array([d.qpos[m.jnt_qposadr[j]] for j in s.wj]); qd = np.array([d.qvel[m.jnt_dofadr[j]] for j in s.wj])
            x = (q.mean() + s.pitch())*.0344; v = (qd.mean() + wy)*.0344
            vr = min(dict(wall=.25).get(name, .45), max(0, t - .6)*.5) if name in ('wall', 'table', 'speeding') else 0; xr += vr*.01
            hist.append(np.full(2, -(K @ [x - xr, v - vr, th, wy])/2))
            u = hist[-2] if len(hist) > 1 else np.zeros(2)
        if fell: u = np.zeros(2)                                       # як у прошивці: впала, мотори стоп
        s.drive(u); d.xfrc_applied[block] = 0
        if name == 'push' and 1.5 <= t < 1.55: d.xfrc_applied[block][0] = (arg or .1)/.05
        if i % 8 == 0: fr.append(np.concatenate([[t], d.qpos, d.eq_active]))
        s.step()
        if fell is None and abs(s.pitch()) > math.radians(45): fell = round(d.time, 3)
    top = sorted(((v[0], k) + v[1:] for k, v in s.peak.items()), reverse=True)[:8]
    out = 1e3*np.linalg.norm(d.xpos[s.bid['Телефон']] - d.xpos[s.bid['Рамка ніг, перед']]) if 'Телефон' in s.bid else None
    res = dict(test=name, pin=pin, arg=arg, fell=fell, end_tilt=round(math.degrees(s.pitch()), 1), broken=s.broken, phone_gap_mm=out and round(float(out)), peak=top)
    tag = f'{name}_p{pin:g}' + (f'_a{arg:g}' if arg else ''); np.savez_compressed(RUNS/tag, frames=np.array(fr, np.float32)); json.dump(res, open(RUNS/(tag+'.json'), 'w'), ensure_ascii=False, indent=1, default=float)
    return s, res
def k_with_phone():
    s = robot.Sim(); s.compile(); return gains(s)
K0 = k_with_phone() if 'nophone' in sys.argv else None
if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('name'); ap.add_argument('--pin', type=float, default=robot.PIN_N); ap.add_argument('--arg', type=float); a = ap.parse_args()
    _, r = run(a.name, a.pin, a.arg); print(f"{r['test']} pin={r['pin']} arg={r['arg']}: впала={r['fell']} нахил={r['end_tilt']} телефон={r['phone_gap_mm']}мм зламано={len(r['broken'])}"); [print('    ЗЛАМ', *map(str, b)) for b in r['broken'][:6]]; [print('    пік', *map(str, x)) for x in r['peak'][:5]]
