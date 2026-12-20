import robot, mujoco, numpy as np, time
s = robot.Sim(breakable=False)
s.S.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_PLANE, size=[2, 2, .1], friction=[.8, .005, .0001], solref=[.004, 1]); s.compile(); m, d = s.m, s.d
print('тіл', m.nbody-1, 'вузлів', len(s.eq), 'пінів', sum(len(p) for *_, p in s.eq), 'маса г', round(m.body_subtreemass[0]*1e3, 1))
com = d.subtree_com[0]*1e3 - [0, 0, 34.4]; print('центр мас від осі, мм', com.round(1), 'нахил°', round(np.degrees(np.arctan2(com[0], com[2])), 2))
for k, (e, a, b, p) in enumerate(s.eq): print(' ', a, '—', b, len(p))
print('стартові контакти:', [(m.body(m.geom_bodyid[c.geom1]).name, m.body(m.geom_bodyid[c.geom2]).name, round(c.dist*1e3, 2)) for c in d.contact])
t = time.time()
for _ in range(400): s.step()
print('0,2 с за', round(time.time()-t, 2), 'с; нахил°', round(np.degrees(s.pitch()), 2)); print(sorted(((round(v[0], 2), round(v[1], 1), k) for k, v in s.peak.items()), reverse=True)[:8])
# накладання: сусідів із пінами симулятор не стикає, тому перевіряю окремо
P = [(g, lo, hi) for g, v in s.G.items() for lo, hi in v['boxes']]; bad = {}
for i, (a, l1, h1) in enumerate(P):
    for b, l2, h2 in P[:i]:
        o = np.minimum(h1, h2) - np.maximum(l1, l2)
        if a != b and o.min() > .3: bad[(a, b)] = o.round(1).tolist()
tyre = min((np.hypot(np.clip(0, lo[0], hi[0]), np.clip(0, lo[2], hi[2])) - 34.4, g) for g, lo, hi in P if max(abs(lo[1]), abs(hi[1])) > 55.5)
print('НАКЛАДАННЯ:', bad or 'нема'); print('до шини мм (за прямокутником):', round(tyre[0], 1), tyre[1])
