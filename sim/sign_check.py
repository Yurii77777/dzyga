import robot, mujoco, numpy as np
for gz in (-9.81, 9.81):
    s = robot.Sim(breakable=False, start_z=300); s.S.option.gravity = [0, 0, gz]
    for x in ('лівий', 'правий'): s.S.add_equality(type=mujoco.mjtEq.mjEQ_WELD, name1=f'Мотор {x}', name2='world', objtype=mujoco.mjtObj.mjOBJ_BODY).data[10] = 1
    s.compile()
    for _ in range(400): s.step()
    L = {f'{a} — {b}': l[2] for (e, a, b, p), l in zip(s.eq, s.loads())}
    print('вага', 'вниз' if gz < 0 else 'вгору', {k[:60]: round(float(v), 2) for k, v in L.items() if 'Опора' in k and 'лівий' in k})
