"""Тіло Дзиґи в MuJoCo. Кожна балка окреме тіло, тримається на своїх пінах; пін, навантажений понад PIN_N, вискакує.

ВИМІРЯНО: маси блока, мотора, колеса, телефона; розміри балки, шини.
З ОГОЛОШЕНЬ: мотор 24 Н·см, 133 об/хв (інші продавці: 25 і 170).
ПРИПУЩЕННЯ: PIN_N, тертя, жорсткість удару, балансир (у прошивці свій PID, ми його коду не бачимо).
"""
import json, math, pathlib, sys
import mujoco, numpy as np
HERE = pathlib.Path(__file__).parent; sys.path.insert(0, str(HERE.parent/'cad'))
import build_catalog as cat
REC = []; _orig = cat.build
def _rec(b, nm, r, ox, oy): REC.append((nm, r, np.array([b.ex, b.ey, b.ez], float).T, np.array(b.t, float))); return _orig(b, nm, r, ox, oy)
cat.build = _rec
import build_body as bb
MESH = HERE/'meshes'/f'v{bb.V}'; M = 8.0; W = cat.DIM['W']; TH = cat.DIM
PIN_N = 20.0                 # сила, з якою пін висмикується вздовж осі, Н. ПРИПУЩЕННЯ, треба заміряти
BEND_NM = 0.20               # вигин одного піна, Н·м. ЗАМІР 2026-12-20: чорний пін тримає баклагу 5 л за стирчачий кінець:
                             # 49 Н × 4 мм (середина кінця). Це нижня межа: пін не здався. Синій вважаю таким самим.
SHEAR_N = 200.0              # зріз піна, Н. ПРИПУЩЕННЯ: пластик міцніший за тертя
STALL, W0 = 0.24, 133*2*math.pi/60
ABS = 1.05                   # г/см³
MASS = {'Телефон': 240, 'Шина': 40*0.6, 'Диск': 40*0.4}      # г; колесо разом 40, поділ шина/диск приблизний
SHRINK = 0.25                # мм з кожного боку, щоб сусідні грані не терлися

def boxes_of(name, r, R, t):
    """Прямокутники деталі у світі, мм: (lo, hi)."""
    if r[0] == 'flat':
        T = TH[r[3]]; loc = [((min(p[0], q[0])*M - W/2, min(p[1], q[1])*M - W/2, 0), (max(p[0], q[0])*M + W/2, max(p[1], q[1])*M + W/2, T)) for p, q in r[1]]
    elif r[0] == 'frame':
        T, e, L, Wd = TH['T'], .3, 7*M, 5*M; o = -M/2
        loc = [((o+e, o+e, 0), (o+L-e, o+M-e, T)), ((o+e, o+Wd-M+e, 0), (o+L-e, o+Wd-e, T)), ((o+e, o+e, 0), (o+M-e, o+Wd-e, T)), ((o+L-M+e, o+e, 0), (o+L-e, o+Wd-e, T))]
    else: return []
    out = []
    for lo, hi in loc:
        a, b = R @ np.array(lo) + t, R @ np.array(hi) + t; out.append((np.minimum(a, b), np.maximum(a, b)))
    return out

def build(phone=True, start_z=0.0, pin_n=PIN_N, scene='', shell=(0, 0)):
    idx = {i['name']: i for i in json.load(open(MESH/'index.json'))}
    rec = {n: boxes_of(n, r, R, t) for n, r, R, t in REC}
    kind = {n: r for n, r, R, t in REC}
    G = {}                                                    # тіло -> dict(names, boxes, mass)
    def add(g, name, boxes=()): d = G.setdefault(g, dict(names=[], boxes=[])); d['names'].append(name); d['boxes'] += list(boxes)
    B = lambda *v: (np.array(v[:3], float), np.array(v[3:], float))
    for s, side in ((1, 'лівий'), (-1, 'правий')):
        c = s*32.0; yy = lambda a, b: sorted((c+a, c+b))
        m = [B(-27.7, yy(-17.25, 17.25)[0], 58, 3, yy(-17.25, 17.25)[1], 100), B(-20, yy(-7.6, 7.6)[0], 14, 4, yy(-7.6, 7.6)[1], 58)]
        for a, b in ((-11.9, -4.1), (4.1, 11.9)):
            lo, hi = yy(a, b); m.append(B(4.3, lo, 44.3, 11.7, hi, 67.7))
        lo, hi = yy(-3.9, 3.9); m.append(B(-27.7, lo, 12.3, -20.3, hi, 35.7))       # заднє вушко одне, посередині
        add(f'Мотор {side}', f'Мотор {side}, корпус', m)
        for n in idx:
            if n.startswith(f'Вузол колеса {side}') or n in (f'Диск {side}', f'Шина {side}', f'Мотор {side}, диск'): add(f'Колесо {side}', n)
    add('Блок', 'Блок, низ', [B(-59.2, -35.2, 124.9, 27.2, 35.2, 163.5)]); add('Блок', 'Блок, верх')
    if phone: add('Телефон', 'Телефон', [B(12, -80.35, 43.8, 19.85, 80.35, 121.4)])
    used = {n for g in G.values() for n in g['names']} | {'Телефон'}
    for n in idx:
        if n not in used and not n.startswith('Пін'): add(n, n, rec[n])
    # піни: які деталі прошиває кожен
    links = {}
    for i, (num, p, d) in enumerate(bb.pins, 1):
        L = sum(kind[f'Пін {i:02d} {num}'][1:3])*M; p, d = np.array(p, float), np.array(d, float); seq = []
        for u in np.arange(0.5, L, 0.5):
            q = p + d*u
            for g, v in G.items():
                if g.startswith('Колесо') or g == 'Телефон': continue
                if any(np.all(q >= lo - .05) and np.all(q <= hi + .05) for lo, hi in v['boxes']):
                    if not seq or seq[-1][0] != g: seq.append([g, u, u])
                    seq[-1][2] = u
        add(seq[0][0], f'Пін {i:02d} {num}')
        seq = [x for j, x in enumerate(seq) if x[0] not in [y[0] for y in seq[:j]]]
        for a, b in zip(seq, seq[1:]): links.setdefault(tuple(sorted((a[0], b[0]))), []).append((p + d*(a[2]+b[1])/2, d if a[0] < b[0] else -d))     # напрям від першої деталі ключа до другої
    # маси
    def mass(n):
        for k, v in MASS.items():
            if n.startswith(k): return v
        if n == 'Блок, низ': return 189*.65
        if n == 'Блок, верх': return 189*.35
        if n.endswith('корпус'): return 80 - 5
        return idx[n]['volume_cm3']*ABS
    S = mujoco.MjSpec(); S.modelname = 'dzyga'; S.meshdir = str(MESH)
    S.option.timestep = 5e-4; S.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST; S.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC; S.option.impratio = 5
    S.option.iterations = 60; S.visual.global_.offwidth, S.visual.global_.offheight = 1920, 1080; S.visual.quality.shadowsize = 8192; S.visual.quality.offsamples = 8
    COL = {'Телефон': '3a6ea5', 'Шина': '1c1c1f', 'Диск': '9aa0a6', 'Блок, низ': 'c4161c', 'Блок, верх': 'f2f2ef'}
    numof = {n: x for x, n in bb.parts}
    def rgba(n):
        h = next((v for k, v in COL.items() if n.startswith(k)), None) or ('c4161c' if n.endswith('диск') else 'f2f2ef' if n.endswith('корпус') else cat.COLOR[(numof.get(n) or n.split()[-1])[4:]][1][1:])
        return [int(h[i:i+2], 16)/255 for i in (0, 2, 4)] + [1]
    wb = S.worldbody; z0 = 34.4 + start_z; bodies = {}
    def geoms(b, g, org):
        for n in G[g]['names']:
            i = idx[n]; S.add_mesh(name=i['file'], file=i['file'], scale=[1]*3, inertia=mujoco.mjtMeshInertia.mjMESH_INERTIA_CONVEX)
            x = b.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=i['file'], pos=list(-org/1e3), contype=0, conaffinity=0, mass=mass(n)/1e3, rgba=rgba(n), group=1)
        for lo, hi in G[g]['boxes']:
            lo, hi = lo + SHRINK, hi - SHRINK
            b.add_geom(type=mujoco.mjtGeom.mjGEOM_BOX, size=list((hi-lo)/2e3), pos=list(((lo+hi)/2 - org)/1e3), mass=0, group=3, friction=[.4, .003, .0001], solref=[.004, 1], solimp=[.95, .99, .0005, .5, 2], rgba=[0, 1, 0, .3])
    for g in G:
        if g.startswith('Колесо'): continue
        bx = G[g]['boxes']; org = np.mean([(lo+hi)/2 for lo, hi in bx], axis=0)
        b = wb.add_body(name=g, pos=[org[0]/1e3, org[1]/1e3, (org[2]+z0)/1e3]); b.add_freejoint(); bodies[g] = org; geoms(b, g, org)
        if g.startswith('Мотор'):
            side = g.split()[1]; s = 1 if side == 'лівий' else -1; wg = f'Колесо {side}'; wo = np.array([0, s*73.5, 0.]); bodies[wg] = wo
            w = b.add_body(name=wg, pos=list((wo-org)/1e3)); w.add_joint(name=wg, type=mujoco.mjtJoint.mjJNT_HINGE, axis=[0, 1, 0], damping=2e-4, armature=2e-5); geoms(w, wg, wo)
            w.add_geom(type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[.0344, .018, 0], quat=[math.sqrt(.5), math.sqrt(.5), 0, 0], mass=0, group=3, friction=[.9, .003, .0001], solref=[.006, 1], condim=4, rgba=[0, 1, 0, .3])
            a = S.add_actuator(name=f'm{side}', target=wg, trntype=mujoco.mjtTrn.mjTRN_JOINT); a.gainprm[0] = 1
    for i, ((a, b), pins) in enumerate(links.items()):
        c = np.mean([p for p, _ in pins], axis=0)
        e = S.add_equality(name=f'L{i}', type=mujoco.mjtEq.mjEQ_WELD, name1=a, name2=b, objtype=mujoco.mjtObj.mjOBJ_BODY, solref=[.002, 1], solimp=[.98, .999, .0002, .5, 2])
        e.data[:3] = (c - bodies[b])/1e3; rel = (bodies[b] - bodies[a])/1e3; e.data[3:6] = (c - bodies[a])/1e3; e.data[6:10] = [1, 0, 0, 0]; e.data[10] = 1
        S.add_exclude(bodyname1=a, bodyname2=b)
    for s in ('лівий', 'правий'):                              # колесо не треться об власне тіло
        for g in G:
            if not g.startswith('Колесо') and g != f'Мотор {s}': S.add_exclude(bodyname1=f'Колесо {s}', bodyname2=g)
    return S, links, G

class Sim:
    def __init__(s, pin_n=PIN_N, breakable=True, **k):
        s.S, s.links, s.G = build(pin_n=pin_n, **k); s.pin_n, s.breakable = pin_n, breakable; s.setup = None
    def compile(s):
        s.m = s.S.compile(); s.d = mujoco.MjData(s.m); m = s.m; mujoco.mj_forward(m, s.d)
        s.bid = {g: m.body(g).id for g in s.G}; s.wj = [m.joint(f'Колесо {x}').id for x in ('лівий', 'правий')]
        s.eq = [(m.equality(f'L{i}').id, a, b, pins) for i, ((a, b), pins) in enumerate(s.links.items())]
        s.local = [[(s.d.xmat[s.bid[b]].reshape(3, 3).T @ ((p + [0, 0, s.z_off()])/1e3 - s.d.xpos[s.bid[b]]), dr) for p, dr in pins] for _, a, b, pins in s.eq]
        s.broken = []; s.peak = {}; s.J = np.zeros((0,)); return s
    def z_off(s): return s.d.xpos[s.bid['Мотор лівий']][2]*1e3 - np.mean([(lo+hi)[2]/2 for lo, hi in s.G['Мотор лівий']['boxes']])
    def pitch(s):
        R = s.d.xmat[s.bid['Мотор лівий']].reshape(3, 3); return math.atan2(R[0, 2], R[2, 2])
    def loads(s):
        """Найбільша осьова сила на пін у кожному вузлі: розтяг плюс згин, як жорстка група пінів."""
        m, d = s.m, s.d; nefc = d.nefc; J = d.efc_J.reshape(nefc, m.nv) if not mujoco.mj_isSparse(m) else None
        if J is None: J = np.zeros((nefc, m.nv)); mujoco.mju_sparse2dense(J, d.efc_J, d.efc_J_rownnz, d.efc_J_rowadr, d.efc_J_colind)
        ids = d.efc_id[:nefc]; ty = d.efc_type[:nefc]; out = []
        for k, (e, a, b, pins) in enumerate(s.eq):
            if not d.eq_active[e]: continue
            rows = (ty == mujoco.mjtConstraint.mjCNSTR_EQUALITY) & (ids == e); bi = s.bid[b]; R = d.xmat[bi].reshape(3, 3)
            da = m.jnt_dofadr[m.body_jntadr[bi]]; q = J[rows][:, da:da+6].T @ d.efc_force[:nefc][rows]
            F = R.T @ q[:3]; T = q[3:6]; loc = [l for l, _ in s.local[k]]; c = np.mean(loc, axis=0); T = T - np.cross(c, F); n = len(pins); u = np.array(pins[0][1], float)
            r = [l - c - ((l - c) @ u)*u for l in loc]; rr = sum(x @ x for x in r); Tb = T - (T @ u)*u; h2 = .004**2
            Kt = n*h2*np.eye(3) + sum((x @ x)*np.eye(3) - np.outer(x, x) for x in r); th = np.linalg.solve(Kt, Tb)   # розтяг пар пінів + вигин кожного
            f = max(0, *(-((F @ u)/n + np.cross(th, x) @ u) for x in r), 0)   # лише розтяг: притиснуті балки пін не виривають
            bend = h2*np.linalg.norm(th)
            sh = np.linalg.norm(F - (F @ u)*u)/n + abs(T @ u)*max([np.linalg.norm(x) for x in r] + [.0024])/(rr + n*.0024**2)
            out.append((k, max(f/s.pin_n, bend/BEND_NM, sh/SHEAR_N), f, bend, sh))
        return out
    def step(s):
        mujoco.mj_step(s.m, s.d)
        for k, use, f, bend, sh in s.loads():                  # use: частка від межі, 1 = вискочив
            e, a, b, pins = s.eq[k]; key = f'{a} — {b}'; row = (round(use, 2), round(f, 1), round(bend, 3), round(sh, 1), len(pins), round(s.d.time, 4))
            if use > s.peak.get(key, (0,))[0]: s.peak[key] = row
            if s.breakable and use > 1: s.d.eq_active[e] = 0; s.broken.append((key,) + row)
    def drive(s, u):
        for i, j in enumerate(s.wj):
            w = s.d.qvel[s.m.jnt_dofadr[j]]; lim = STALL*max(0, 1 - max(0, w*np.sign(u[i]))/W0); s.d.ctrl[i] = np.clip(u[i], -lim, lim)
