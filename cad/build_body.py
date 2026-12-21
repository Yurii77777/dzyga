#!/usr/bin/env python3
"""Мінімальне тіло: колеса, мотори, блок, кишеня для телефона. Без обвісу.

Осі: X вперед, Y вбік, Z вгору; нуль на осі коліс посередині. Деталі з build_catalog.py.

  python3 build_body.py             # версія 3: body_v3.json, body_v3_parts.json
  BODY_V=2 python3 build_body.py    # версія 2: body.json, body_parts.json
  solidcraft-cli run body_v3.json --save body_v3.sc

Версія 3 проти 2: полиця телефона тримається на двох рядах пінів (z 24 і 40), а не на одному. У краш-тесті (sim/)
падіння з 30 см відривало полицю вигином. Передня рамка ніг на 2 модулі нижче, додано 3 червоні балки.
"""
import json, os, pathlib
import build_catalog as c
from build_catalog import D, M, MOTOR, WHEEL, BLOCK, COLOR

HERE = pathlib.Path(__file__).parent
V = int(os.environ.get('BODY_V', 3)); OUT = {2: 'body', 3: 'body_v3'}[V]
R = {f: r for f, _, _, r, _ in c.SHAPES}
X, Y, Z = (1,0,0), (0,1,0), (0,0,1)
neg = lambda v: tuple(-a for a in v)
cross = lambda a, b: (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
TOP = 100.0                             # верх мотора від осі. З фото було 94-97; на живому тілі стійка 15 сідає, коли рамка лежить просто на опорах
BX = -16.0                              # центр блока відносно осі: бокові дірки блока стають над вушками
SIDE = 160.0                            # верхній ряд бокових дірок блока
PHONE = dict(L=160.7, H=77.6, T=7.85, MASS_G=240)
LEG = 32.0                              # середина мотора вбік, буклет с. 96: між ногами 8 модулів
HUBY = LEG + MOTOR['HUB']/2 + 3*M       # маточина колеса: балка 1 модуль + трубка 2 модулі

class T(c.B):
    """Той самий запис команд, але з поворотом і зсувом деталі."""
    ex, ey, ez, t = X, Y, Z, (0,0,0)
    def rot(s, v): return tuple(round(s.ex[i]*v[0]+s.ey[i]*v[1]+s.ez[i]*v[2], 6) for i in range(3))
    def sketch(s, origin, draw, x=X, y=Y):
        o = s.rot(origin); return super().sketch([round(o[i]+s.t[i], 4) for i in range(3)], draw, x=s.rot(x), y=s.rot(y))
    def at(s, pos, ex=X, ez=Z): s.ex, s.ez, s.ey, s.t = ex, ez, cross(ez, ex), pos

b = T(); parts = []
def part(num, name, pos, ex, ez):
    """pos: центр першого отвору на середині товщини; ez: вісь отворів."""
    sh, r = num[:4], R[num[:4]]
    h = {'flat': D.get(r[3], 0)/2 if r[0] == 'flat' else 0, 'frame': D['T']/2}.get(r[0], 0)
    b.at(tuple(pos[i] - ez[i]*h for i in range(3)), ex, ez)
    c.build(b, name, r, 0, 0); b.add('appearance.assign', bodies=[name], color=COLOR[num[4:]][1]); parts.append((num, name))
def rod(num, name, start, d):
    """Пін, вісь або трубка: start = кінець, d = напрям."""
    r = R[num[:4]]; off = {'axle': D['AX']/2, 'pin': 3.0, 'tube': D['W']/2}[r[0]]
    ez = Z if d[2] == 0 else X
    b.at(tuple(start[i] - ez[i]*off for i in range(3)), d, ez)
    c.build(b, name, r, 0, 0); b.add('appearance.assign', bodies=[name], color=COLOR[num[4:]][1]); parts.append((num, name))

for s, side in ((1, 'лівий'), (-1, 'правий')):
    o = M/2 - MOTOR['DISC']/2; sy = (0, s, 0)
    b.at((0, s*LEG + MOTOR['BOX']['t']/2, 0), Z, neg(Y)); c.build_motor(b, f'Мотор {side}', o, o)
    w = M/2 - WHEEL['TYRE']/2; b.at((0, s*(HUBY - WHEEL['IN_B']), 0), Z, sy)
    for kind, col in (('rim', '09'), ('tyre', '02')):
        nm = {'rim': 'Диск ', 'tyre': 'Шина '}[kind] + side
        c.build_wheel(b, nm, kind, w, w); b.add('appearance.assign', bodies=[nm], color=COLOR[col][1])
    y1 = LEG + MOTOR['HUB']/2
    part('110418', f'Вузол колеса {side}, балка 3', (0, s*(y1 + M/2), -M), Z, sy)
    for z in (-M, M): rod('060109', f'Вузол колеса {side}, трубка {"верх" if z > 0 else "низ"}', (0, s*(y1 + M), z), sy)
    rod('011909', f'Вузол колеса {side}, вісь 9', (0, s*(HUBY + 20 - 72), 0), sy)
    rod('010909', f'Вузол колеса {side}, піввтулка', (0, s*(HUBY + 16), 0), sy)      # ідея Юри: колесо не злазить з осі
    # --- кліть блока: рамка на бік, 4 піни в блок; стійка 15 від вушка мотора до верху блока
    part('110209', f'Рамка блока {side}', (BX - 24, s*40, SIDE - 32), X, neg(Y))
    part('111009', f'Стійка 15 {side}', (8, s*48, 48), Z, sy)
    # --- опора рамки на верх мотора
    part('110509', f'Опора 1 {side}, балка 5', (-24, s*40, TOP + 12), X, Z)
    part('110509', f'Опора 2 {side}, балка 5', (-24, s*40, TOP + 20), X, Z)
    # --- кишеня: полиця збоку, упор, нижня губа, верхній гак
    part('110509', f'Кишеня, звʼязка {side}, балка 5', (8, s*40, 40), sy, X)
    part('111109', f'Кишеня, бік {side}, кутник 5x3', (16, s*56, 40), sy, (s, 0, 0))
    part('111209', f'Кишеня, губа {side}, кутник 4x2', (24, s*56, 40), neg(sy), (-s, 0, 0))
    part('110409', f'Кишеня, прокладка гака {side}, балка 3', (16, s*40, SIDE - 24), Z, X)
    part('110609', f'Кишеня, гак {side}, балка 7', (24, s*40, SIDE - 56), Z, X)
b.at((0, 0, SIDE - (BLOCK['H'] - BLOCK['TOPROW']))); c.build_block(b, 'Блок', BX + M/2 - BLOCK['L']/2, M/2 - BLOCK['W']/2)
part('110209', 'Рамка ніг, перед', (8, 16, 40 if V == 2 else 24), Z, X)
if V == 3:
    part('110518', 'Кишеня, підпора, балка 5', (16, -16, 24), Y, X)
    for s, side in ((1, 'ліва'), (-1, 'права')): part('110418', f'Кишеня, щока {side}, балка 3', (24, s*16, 24), Z, X)
part('110209', 'Рамка ніг, зад', (-24, -24, 8), Y, X)            # лежить: між задніми вушками 7 модулів, а не 5
part('110801', 'Балка 11 на моторах', (-8, -40, TOP + 4), Y, Z)
part('110801', 'Стяжка під блоком, балка 11', (-32, -40, SIDE - 40), Y, Z)     # не дає рамкам розійтися
part('110802', 'Кишеня, полиця, балка 11', (16, -40, 40), Y, X)

# піни: (номер, початок, напрям). У піна 3 короткий кінець перший.
pins = []
for s in (1, -1):
    sy = (0, s, 0)
    for z in (48, 64): pins += [('010002', (8, s*12, z), sy), ('010002', (8, s*36, z), sy)]     # рамка ніг + вушко; вушко + стійка
    for z in (16, 32): pins.append(('010002', (-24, s*20, z), sy))                              # задня рамка + вушко
    pins += [('010002', (-8, s*24, TOP - 8), Z), ('010110', (-8, s*40, TOP - 8), Z)]            # мотор + балка 11 (+ опора 1)
    pins += [('010002', (x, s*40, TOP + 8), Z) for x in (-24, 8)]                               # опора 1 + опора 2
    pins += [('010110', (x, s*40, SIDE - 28), neg(Z)) for x in (-16, 0)]                        # рамка блока + обидві опори
    pins.append(('010002', (-32, s*40, SIDE - 44), Z))                                          # рамка блока + стяжка
    pins += [('010002', (x, s*28, SIDE), sy) for x in (BX - 24, BX - 8, BX + 8)]                # блок + рамка
    pins += [('010110', (8, s*28, SIDE), sy), ('010002', (8, s*36, SIDE - 32), sy)]             # блок + рамка + стійка; рамка + стійка
    pins += [('010110', (4, s*40, SIDE - 8), X), ('010110', (4, s*40, SIDE - 24), X), ('010002', (4, s*40, SIDE - 16), X)]  # гак
    if V == 3: pins.append(('010110', (4, s*16, 24), X))                                        # рамка + підпора + щока
    pins += [('010002' if V == 2 else '010110', (4, s*16, 40), X), ('010110', (4, s*40, 40), X), ('010002', (12, s*32, 40), X),
             ('010202', (28, s*56, 40), neg(X)), ('010002', (4, s*64, 40), X)]                  # полиця, губа, упор
for i, (n, p, d) in enumerate(pins, 1): rod(n, f'Пін {i:02d} {n}', p, d)

# телефон: камерою вперед, екраном до рамки, камера внизу з правого боку робота: в айфона вона біля лівого верхнього кута спинки,
# тож інакше телефон не ляже. Виступ камери приблизний.
z0 = 40 + D['W']/2 + 0.1; px = 12.0
b.at((0, 0, 0)); sk = b.sketch((px, 0, z0), [c.rect(-PHONE['L']/2, 0, PHONE['L']/2, PHONE['H'])], x=Y, y=Z)
b.ext(sk, PHONE['T'], 'new', 'Телефон')
sk = b.sketch((px + PHONE['T'], 0, z0), [c.rect(2.5 - PHONE['L']/2, 2.5, 42.5 - PHONE['L']/2, 42.5)], x=Y, y=Z)
b.ext(sk, 4.2, 'join', 'Телефон'); b.add('appearance.assign', bodies=['Телефон'], color='#3a6ea5')

if __name__ == '__main__':
    json.dump({'commands': b.cmd}, open(HERE/f'{OUT}.json', 'w'), ensure_ascii=False, indent=0)
    need = {}
    for n, _ in parts: need[n] = need.get(n, 0) + 1
    for n, k in (('010110', 4), ('010002', 4)): need[n] = need.get(n, 0) + k         # піни вузлів коліс, у моделі не показані
    have = {f + col: (nm, q) for f, nm, cols, _, _ in c.SHAPES for col, q in cols.items()}
    out = [dict(number=n, name=have[n][0], need=k, have=have[n][1]) for n, k in sorted(need.items())]
    json.dump(out, open(HERE/f'{OUT}_parts.json', 'w'), ensure_ascii=False, indent=1)
    for o in out: print(o['number'], o['name'], o['need'], 'з', o['have'], '' if o['need'] <= o['have'] else '<<< НЕ ВИСТАЧАЄ')
