#!/usr/bin/env python3
"""Каталог деталей Xiaomi Mi Robot Builder (JMJQR01IQI) для SolidCraft.

Джерело: буклет, с. 141-142. Номер = 4 цифри форми + 2 цифри кольору.
Розміри DIM: звичайний модуль 8 мм. Балку 110501 звірено наживо 2026-12-20
(39,4 × 7,4 × 7,8, отвір 4,9). Осі, піни, втулки й пластини окремо не міряли.

  python3 build_catalog.py          # catalog.json, parts.json, PARTS.md
  solidcraft-cli run catalog.json --save catalog.sc
"""
import json, math, pathlib

HERE = pathlib.Path(__file__).parent
DIM = dict(M=8.0, W=7.4, T=7.8, THIN=3.9, HOLE=4.9, CB=6.2, CBD=0.9,
           AX=4.8, ARM=1.8, AXH=4.9, ARMH=1.9, PIN=4.8, BORE=3.2,
           STUD=4.8, STUDH=1.8, PLATE=3.2, BRICK=9.6, WALL=1.5, GAP=0.2, BRICKHOLE=5.8)
D = DIM; M = D['M']
# Блок MITUBUILDER-C1, знято з фото з лінійкою, похибка близько ±0,5 мм.
# Отвори: сітка 8 мм, ряд 0-1-2 _ 4-5-6. DEPTH (глибина отворів) і R це припущення.
BLOCK = dict(L=86.4, W=70.4, H=38.6, SEAM=24.9, R=9.0, TOPROW=3.5, ENDROWS=80.0, DEPTH=8.0,
             MASS_G=189)  # трекпад, TrackWeight, 2026-12-20; ваги звірено айфоном 240 г
# Мотор, знято з фото 4766-4774. Початок координат: вісь диска, X до коробки, Z уздовж осі колеса.
# Сітка вушок (EAR1, EAR2 = x першого отвору, y) з підгонки двох фото: сер. відхилення ~0,3 мм, найбільше ~0,9.
# BOX, NECK, COVER ±1,5 мм; x1 = 100 уточнено складанням 2026-12-20: без трійника стійка 15 сіла точно. HUB (від диска до диска) і DEPTH це оцінка, треба заміряти.
MOTOR = dict(DISC=23.6, HUB=23.0, HEAD=10.5, NECK=15.2, COVER=21.0, EARS=23.8,
             BOX=dict(x0=58.0, x1=100.0, y0=-3.0, y1=27.7, t=34.5, R=4.0),
             EAR1=(48.0, -8.0), EAR2=(16.0, 24.0), REAR_Y=8.0, DEPTH=8.0,
             COM_X=57.0,  # центр маси від осі диска: центр обʼєму моделі, не замір (кабель незнімний)
             MASS_G=80)  # трекпад, TrackWeight, 2026-12-20, разом з кабелем, приблизно
# Колесо, фото 4775-4778. Шина 68,8×36 з напису. Діаметр диска ±1,5 мм. IN_A, IN_B: наскільки маточина
# втоплена від краю шини з боку A (хрест у рівень з отворами) і з боку B, з перспективи, ±2 мм.
WHEEL = dict(TYRE=68.8, TW=36.0, RIM=56.0, OPEN=47.0, RW=34.0, HOLES_R=8.0, HOLES_N=6, IN_A=8.0, IN_B=12.0,
             MASS_G=40)  # диск разом із шиною, 2026-12-20
COLOR = {'01': ('білий', '#f2f2ef'), '02': ('чорний', '#1c1c1f'), '09': ('сірий', '#9aa0a6'),
         '10': ('синій', '#2b3f9e'), '18': ('червоний', '#c4161c'), '00': ('прозорий', '#dfe8ee')}

# (форма, назва, {колір: кількість}, рецепт або None, чого бракує)
P = 'p'; A = 'a'
def beam(n): return ('flat', [((0, 0), (n - 1, 0))], [(i, 0, P) for i in range(n)], 'T')
c, s = math.cos(math.radians(53.13)), math.sin(math.radians(53.13))
SHAPES = [
 ('1100', 'балка 2', {'02': 2}, beam(2), ''),
 ('1101', 'балка 2, вісь + пін', {'09': 9}, ('flat', [((0,0),(1,0))], [(0,0,A),(1,0,P)], 'T'), ''),
 ('1104', 'балка 3', {'01': 7, '18': 8, '02': 2, '09': 11}, beam(3), ''),
 ('1105', 'балка 5', {'01': 12, '18': 1, '09': 16}, beam(5), ''),
 ('1106', 'балка 7', {'01': 3, '09': 12, '02': 1}, beam(7), ''),
 ('1107', 'балка 9', {'01': 3, '09': 1}, beam(9), ''),
 ('1108', 'балка 11', {'01': 4, '02': 2, '18': 7}, beam(11), ''),
 ('1110', 'балка 15', {'09': 2}, beam(15), ''),
 ('1112', 'кутова балка 4×2', {'01': 6, '09': 14, '18': 6},
  ('flat', [((0,0),(3,0)),((3,0),(3,1))], [(0,0,A),(1,0,P),(2,0,P),(3,0,P),(3,1,P)], 'T'), ''),
 ('1111', 'кутова балка 5×3', {'09': 2},
  ('flat', [((0,0),(4,0)),((4,0),(4,2))], [(i,0,P) for i in range(5)]+[(4,1,P),(4,2,P)], 'T'), ''),
 ('1103', 'гнута балка 4×4', {'01': 2},
  ('flat', [((0,0),(3,0)),((3,0),(3+3*c,3*s))],
   [(0,0,A),(1,0,P),(2,0,P),(3,0,P),(3+c,s,P),(3+2*c,2*s,P),(3+3*c,3*s,A)], 'T'), 'кут згину (взято 53,13°)'),
 ('0202', 'тонка балка 2, осі', {'02': 4}, ('flat', [((0,0),(1,0))], [(0,0,A),(1,0,A)], 'THIN'), ''),
 ('0203', 'тонка балка 3', {'09': 5}, ('flat', [((0,0),(2,0))], [(0,0,A),(1,0,P),(2,0,A)], 'THIN'), ''),
 ('0201', 'тонкий кутник 3×3', {'18': 4, '01': 2},
  ('flat', [((0,0),(2,0)),((2,0),(2,2))], [(0,0,A),(1,0,P),(2,0,A),(2,1,P),(2,2,A)], 'THIN'), ''),
 ('0200', 'тонкий трійник 5×3', {'02': 4},
  ('flat', [((0,0),(4,0)),((2,0),(2,2))], [(0,0,A),(1,0,P),(2,0,P),(3,0,P),(4,0,A),(2,1,P),(2,2,P)], 'THIN'), ''),
 ('1102', 'рамка 5×7', {'09': 4}, ('frame',), ''),
 ('0112', 'вісь 2', {'18': 12}, ('axle', 2, 0), ''),
 ('0113', 'вісь 3', {'09': 12}, ('axle', 3, 0), ''),
 ('0114', 'вісь 4', {'02': 4}, ('axle', 4, 0), ''),
 ('0105', 'вісь 4 з упором', {'02': 6}, ('axle', 4, 1), ''),
 ('0115', 'вісь 5', {'09': 5}, ('axle', 5, 0), ''),
 ('0106', 'вісь 5 з упором', {'09': 2}, ('axle', 5, 1), ''),
 ('0116', 'вісь 6', {'02': 2}, ('axle', 6, 0), ''),
 ('0103', 'вісь 7', {'09': 5}, ('axle', 7, 0), ''),
 ('0119', 'вісь 9', {'09': 4}, ('axle', 9, 0), ''),
 ('0100', 'пін 2', {'02': 205}, ('pin', 1, 1, 0), ''),
 ('0101', 'пін 3', {'10': 116}, ('pin', 1, 2, 0), ''),
 ('0107', 'вісь-пін 2', {'10': 60}, ('pin', 1, 1, 1), ''),
 ('0102', 'вісь-пін 3', {'02': 10}, ('pin', 1, 2, 1), ''),
 ('0109', 'піввтулка', {'09': 12}, ('tube', 0.5, A), 'зовнішній діаметр і товщина'),
 ('0108', 'втулка', {'02': 10}, ('tube', 1, A), 'форма фланців'),
 ('0606', 'зʼєднувач осей 2', {'09': 12}, ('tube', 2, A), ''),
 ('0601', 'зʼєднувач пінів 2', {'09': 16, '18': 12}, ('tube', 2, P), ''),
 ('0900', 'пластина 1×1', {'01': 3}, ('plate', 1, 1), ''),
 ('0901', 'пластина 1×2', {'18': 4, '01': 2}, ('plate', 2, 1), ''),
 ('0902', 'пластина 1×3', {'01': 7}, ('plate', 3, 1), ''),
 ('0903', 'пластина 1×4', {'01': 4}, ('plate', 4, 1), ''),
 ('0904', 'пластина 1×6', {'01': 10}, ('plate', 6, 1), ''),
 ('0905', 'пластина 2×4', {'01': 4}, ('plate', 4, 2), ''),
 ('0302', 'цеглина 1×4, 3 отвори', {'01': 2}, ('brick', 4), ''),
 ('0303', 'цеглина 1×10, 9 отворів', {'09': 1}, ('brick', 10), ''),
 ('BLOCK', 'блок керування', {'01': 1}, ('block',), 'глибина отворів (взято 8 мм)'),
 ('MOTOR', 'мотор', {'01': 2}, ('motor',), 'товщина від диска до диска (взято 23 мм), глибина задніх отворів (взято 8 мм)'),
 ('0511', 'диск колеса', {'09': 2}, ('rim',), 'глибина маточини (з фото, ±2 мм)'),
 ('0512', 'шина 68.8×36', {'02': 2}, ('tyre',), ''),
 # Нижче форм не моделюємо: розмірів нема, вигадувати не можна
 ('0510', 'мале колесо', {'01': 2}, None, 'діаметр, ширина'),
 ('0700', 'велика шестерня', {'09': 4}, None, 'зуби, діаметр, товщина'),
 ('0701', 'конічна шестерня, сіра', {'09': 6}, None, 'зуби, діаметр, товщина'),
 ('0702', 'конічна шестерня, чорна', {'02': 2}, None, 'зуби, діаметр, товщина'),
 ('1200', 'ланка ланцюга', {'02': 30}, None, 'крок між ланками, ширина'),
 ('0612', 'перехресник 2', {'01': 16}, None, 'фото з 2 боків'),
 ('0613', 'перехресник 3, вісь + 2 піни', {'09': 1, '02': 6}, None, 'фото з 2 боків'),
 ('0614', 'перехресник 3, 2 осі + пін', {'02': 2}, None, 'фото з 2 боків'),
 ('0608', 'зʼєднувач з піном', {'02': 23}, None, 'фото з 2 боків'),
 ('0615', 'кутовий зʼєднувач, тип 1', {'02': 6}, None, 'фото з 2 боків'),
 ('0616', 'кутовий зʼєднувач, тип 2', {'02': 8}, None, 'фото збоку, щоб зняти кут'),
 ('0604', 'пін 3 з отвором', {'09': 9}, None, 'фото з 2 боків'),
 ('0605', 'трійник з віссю', {'02': 2}, None, 'фото з 2 боків'),
 ('0602', 'вилка', {'02': 1}, None, 'фото з 2 боків'),
 ('0603', 'балка з 2 пінами й вушками', {'02': 2}, None, 'фото з 2 боків'),
 ('0607', 'балка з 4 пінами', {'09': 2}, None, 'фото з 2 боків'),
 ('0617', 'П-подібна балка', {'02': 2}, None, 'фото з 2 боків'),
 ('0611', 'карданний шарнір', {'09': 4}, None, 'загальна довжина'),
 ('0110', 'пін зі штирем', {'09': 13}, None, 'довжина'),
 ('0111', 'короткий пін', {'18': 3}, None, 'довжина, де бортик'),
 ('0117', 'пін 3 з упором', {'02': 9}, None, 'довжина, де бортик'),
 ('0501', 'панель довга, ліва', {'09': 1}, None, 'ДхШхВ, фото'),
 ('0502', 'панель довга, права', {'09': 1}, None, 'ДхШхВ, фото'),
 ('0503', 'панель середня, права', {'01': 5}, None, 'ДхШхВ, фото'),
 ('0504', 'панель середня, ліва', {'01': 5}, None, 'ДхШхВ, фото'),
 ('0505', 'панель мала, права', {'01': 18}, None, 'ДхШхВ, фото'),
 ('0506', 'панель мала, ліва', {'01': 18}, None, 'ДхШхВ, фото'),
 ('0507', 'піддон з отворами', {'09': 2}, None, 'ДхШхВ, фото'),
 ('0508', 'вигнута панель', {'01': 4}, None, 'ДхШхВ; номер і кількість засвічені, 4 вийшло з суми 978'),
 ('0509', 'прозорий ковпак', {'00': 1}, None, 'ДхШхВ'),
 ('0513', 'корпус турбіни', {'09': 4}, None, 'ДхШхВ'),
 ('0514', 'півкуля', {'09': 2}, None, 'діаметр'),
 ('0515', 'круглий диск з шипами', {'00': 2}, None, 'діаметр'),
 ('0516', 'кришка зі штирем', {'09': 4}, None, 'ДхШхВ'),
 ('0800', 'гофра коротка', {'09': 4}, None, 'довжина, діаметр'),
 ('0801', 'гофра довга', {'09': 2}, None, 'довжина, діаметр'),
 ('0400', 'квадратик 1×1', {'01': 6, '18': 3}, None, 'фото з 2 боків'),
 ('0906', 'пластина з петлями', {'18': 1}, None, 'фото з 2 боків'),
 ('0907', 'пластина 2×2 з отвором', {'01': 2}, None, 'фото знизу'),
 ('1000', 'дуга довга', {'09': 2, '01': 6}, None, 'ДхШхВ; номер білої засвічений'),
 ('1001', 'дуга середня', {'18': 2, '01': 5}, None, 'ДхШхВ'),
 ('1002', 'дуга коротка', {'18': 10}, None, 'ДхШхВ'),
 ('1003', 'скіс з решіткою', {'18': 8, '01': 2}, None, 'ДхШхВ'),
]

class B:
    """Записує команди SolidCraft і рахує очікуваний обʼєм."""
    def __init__(s): s.cmd = []; s.n = 0
    def add(s, c, **p): s.cmd.append({'command': c, 'params': p})
    def sketch(s, origin, draw, x=(1,0,0), y=(0,1,0)):
        s.n += 1; nm = f'S{s.n}'
        s.add('sketch.create', plane={'origin': list(origin), 'x_dir': list(x), 'y_dir': list(y)}, name=nm)
        for c, p in draw: s.add(c, **p)
        s.add('sketch.finish'); return nm
    def ext(s, sk, dist, op, body, start=0):
        s.n += 1
        p = dict(sketch=sk, distance=dist, operation=op, name=f'E{s.n}')
        if start: p['start_offset'] = start
        p.update({'body_name': body} if op == 'new' else {'targets': [body]})
        s.add('solid.extrude', **p)

def circle(x, y, d): return ('sketch.circle.center', dict(center=[x, y], radius=d / 2))
def cross(x, y, dia, arm):
    r, a = dia / 2, arm / 2
    pts = [(a,r),(a,a),(r,a),(r,-a),(a,-a),(a,-r),(-a,-r),(-a,-a),(-r,-a),(-r,a),(-a,a),(-a,r)]
    return ('sketch.line', dict(points=[[x+px, y+py] for px, py in pts], closed=True))
def rect(x0, y0, x1, y1): return ('sketch.rectangle.two_point', dict(p0=[x0, y0], p1=[x1, y1]))

def build(b, nm, r, ox, oy):
    """Будує деталь у точці (ox, oy). Повертає ширину і глибину комірки."""
    k = r[0]
    X = dict(x=(0,1,0), y=(0,0,1))            # ескіз поперек осі X, нормаль +X
    if k == 'flat':
        _, segs, holes, t = r; T = D[t]
        for i, (p, q) in enumerate(segs):
            sk = b.sketch((ox, oy, 0), [('sketch.slot.center_to_center',
                 dict(p0=[p[0]*M, p[1]*M], p1=[q[0]*M, q[1]*M], width=D['W']))])
            b.ext(sk, T, 'join' if i else 'new', nm)
        pins = [(x*M, y*M) for x, y, h in holes if h == P]; ax = [(x*M, y*M) for x, y, h in holes if h == A]
        if pins:
            b.ext(b.sketch((ox, oy, -1), [circle(x, y, D['HOLE']) for x, y in pins]), T+2, 'cut', nm)
            if t == 'T':
                for z in (-1, T - D['CBD']):
                    b.ext(b.sketch((ox, oy, z), [circle(x, y, D['CB']) for x, y in pins]), D['CBD']+1, 'cut', nm)
        if ax: b.ext(b.sketch((ox, oy, -1), [cross(x, y, D['AXH'], D['ARMH']) for x, y in ax]), T+2, 'cut', nm)
        pts = [p for sg in segs for p in sg]
        return max(p[0] for p in pts)*M + M, max(p[1] for p in pts)*M + M
    if k == 'frame':                          # 7×5 модулів, стінка 1 модуль
        T, e = D['T'], (M - D['W']) / 2; L, W = 7*M, 5*M
        b.ext(b.sketch((ox-M/2, oy-M/2, 0), [rect(e, e, L-e, W-e), rect(M-e, M-e, L-M+e, W-M+e)]), T, 'new', nm)
        tops = [(x*M, y*M) for x in (0, 2, 4, 6) for y in (0, 4)]
        b.ext(b.sketch((ox, oy, -1), [circle(x, y, D['HOLE']) for x, y in tops]), T+2, 'cut', nm)
        b.ext(b.sketch((ox, oy+W, T/2), [circle(x*M, 0, D['HOLE']) for x in (1, 3, 5)], x=(1,0,0), y=(0,0,1)), W+2*M, 'cut', nm)
        b.ext(b.sketch((ox-M, oy, T/2), [circle(y*M, 0, D['HOLE']) for y in (1, 2, 3)], **X), L+2*M, 'cut', nm)
        return L, W
    if k == 'axle':
        n, stop = r[1], r[2]
        b.ext(b.sketch((ox, oy, D['AX']/2), [cross(0, 0, D['AX'], D['ARM'])], **X), n*M, 'new', nm)
        if stop: b.ext(b.sketch((ox, oy, D['AX']/2), [circle(0, 0, 5.9)], **X), 1.5, 'join', nm)
        return n*M, M
    if k == 'pin':
        _, l, rr, axle = r; z = 3.0
        if axle: b.ext(b.sketch((ox, oy, z), [cross(0, 0, D['AX'], D['ARM'])], **X), l*M+0.4, 'new', nm)
        st = l*M if axle else 0
        b.ext(b.sketch((ox+st, oy, z), [circle(0, 0, D['PIN']), circle(0, 0, D['BORE'])], **X), (l+rr)*M-st, 'join' if axle else 'new', nm)
        b.ext(b.sketch((ox+l*M-0.8, oy, z), [circle(0, 0, 6.0)] + ([] if axle else [circle(0, 0, D['BORE'])]), **X), 1.6, 'join', nm)
        return (l+rr)*M, M
    if k == 'tube':
        _, n, h = r
        inner = cross(0, 0, D['AXH'], D['ARMH']) if h == A else circle(0, 0, D['HOLE'])
        b.ext(b.sketch((ox, oy, D['W']/2), [circle(0, 0, D['W']), inner], **X), n*M, 'new', nm)
        return n*M, M
    if k in ('plate', 'brick'):
        nx, ny = (r[1], r[2]) if k == 'plate' else (r[1], 1)
        H = D['PLATE'] if k == 'plate' else D['BRICK']; g = D['GAP']/2
        L, W = nx*M, ny*M; o = (ox-M/2, oy-M/2)
        b.ext(b.sketch((*o, 0), [rect(g, g, L-g, W-g)]), H, 'new', nm)
        b.ext(b.sketch((*o, H-0.5), [circle((i+.5)*M, (j+.5)*M, D['STUD']) for i in range(nx) for j in range(ny)]), D['STUDH']+0.5, 'join', nm)
        if k == 'plate':
            w = D['WALL']; b.ext(b.sketch((*o, -1), [rect(w, w, L-w, W-w)]), H, 'cut', nm)
        else:
            b.ext(b.sketch((*o[:1], oy+M, D['BRICKHOLE']), [circle((i+1)*M, 0, D['HOLE']) for i in range(nx-1)],
                           x=(1,0,0), y=(0,0,1)), 3*M, 'cut', nm)
        return L, W

def build_wheel(b, nm, kind, ox, oy):
    """Лежить на боці B, вісь вертикальна. Шина і диск окремі тіла на спільних висотах. Протектор не моделюємо."""
    k = WHEEL; R = k['TYRE'] / 2; cx, cy = ox - M/2 + R, oy - M/2 + R
    at = lambda z: (cx, cy, z)
    if kind == 'tyre':
        b.ext(b.sketch(at(0), [circle(0, 0, k['TYRE']), circle(0, 0, k['RIM'])]), k['TW'], 'new', nm)
        return k['TYRE'], k['TYRE']
    z0 = (k['TW'] - k['RW']) / 2; h = k['TW'] - k['IN_A'] - k['IN_B']; rr = k['HOLES_R']
    b.ext(b.sketch(at(z0), [circle(0, 0, k['RIM']), circle(0, 0, k['OPEN'])]), k['RW'], 'new', nm)
    angs = [2*math.pi*i/k['HOLES_N'] for i in range(k['HOLES_N'])]
    for a in angs[:3]:                                  # три наскрізні спиці = шість
        c_, s_ = math.cos(a), math.sin(a); q = k['OPEN'] / 2 + 1
        b.ext(b.sketch(at(k['IN_B']), [('sketch.slot.center_to_center', dict(p0=[-q*c_, -q*s_], p1=[q*c_, q*s_], width=2.0))]), h, 'join', nm)
    b.ext(b.sketch(at(k['IN_B']), [circle(0, 0, 2*rr + 7.4)]), h, 'join', nm)
    b.ext(b.sketch(at(k['IN_B'] - 1), [circle(rr*math.cos(a), rr*math.sin(a), D['HOLE']) for a in angs]), h + 2, 'cut', nm)
    b.ext(b.sketch(at(k['IN_B'] - 1), [cross(0, 0, D['AXH'], D['ARMH'])]), h + 2, 'cut', nm)
    return k['TYRE'], k['TYRE']

def build_block(b, nm, ox, oy):
    """Довжина вздовж X, кнопка на кінці +X. Верх білий, низ червоний: два тіла."""
    k = BLOCK; L, W, H = k['L'], k['W'], k['H']; lo, hi = nm + ', низ', nm + ', верх'
    cx, cy = ox - M/2 + L/2, oy - M/2 + W/2
    out = ('sketch.rectangle.rounded', dict(p0=[-L/2, -W/2], p1=[L/2, W/2], radius=k['R']))
    b.ext(b.sketch((cx, cy, 0), [out]), k['SEAM'], 'new', lo)
    b.ext(b.sketch((cx, cy, k['SEAM']), [out]), H - k['SEAM'], 'new', hi)
    six = [-24, -16, -8, 8, 16, 24]; z0 = H - k['TOPROW']
    def drill(origin, pts, x, y, names):
        for body in names:
            b.ext(b.sketch(origin, [circle(*p, D['HOLE']) for p in pts[body]], x=x, y=y), k['DEPTH'], 'cut', body)
            b.ext(b.sketch(origin, [circle(*p, D['CB']) for p in pts[body]], x=x, y=y), D['CBD'], 'cut', body)
    side = [(x, z0) for x in six] + [(x, z0 - M*i) for x in (-8, 8) for i in (1, 2)]
    # отвір на z 27,1 перетинає шов, тому ріже обидва тіла
    pts = {hi: [p for p in side if p[1] + 3.1 > k['SEAM']], lo: [p for p in side if p[1] - 3.1 < k['SEAM']]}
    drill((cx, cy + W/2, 0), pts, (1,0,0), (0,0,1), (lo, hi))                                   # нормаль -Y
    drill((cx, cy - W/2, 0), {q: [(-x, z) for x, z in v] for q, v in pts.items()}, (-1,0,0), (0,0,1), (lo, hi))  # +Y
    e = k['ENDROWS'] / 2
    drill((cx, cy, 0), {lo: [(sx*e, y) for sx in (-1, 1) for y in six]}, (1,0,0), (0,1,0), (lo,))
    b.add('appearance.assign', bodies=[lo], color=COLOR['18'][1]); b.add('appearance.assign', bodies=[hi], color=COLOR['01'][1])
    return L, W

def build_motor(b, nm, ox, oy):
    """Лежить на боці: вісь колеса вертикальна. Корпус білий, диски з обох боків червоні (одне тіло)."""
    k = MOTOR; q = k['BOX']; rd = k['DISC'] / 2; body, hub = nm + ', корпус', nm + ', диск'
    cx, cy, cz = ox - M/2 + rd, oy - M/2 + rd, q['t'] / 2
    at = lambda z: (cx, cy, cz + z)
    h = k['NECK'] / 2
    b.ext(b.sketch(at(-h), [('sketch.line', dict(points=[[0,-10],[17,-4],[60,-4],[60,20],[10.5,20],[0,11.8]], closed=True))]), 2*h, 'new', body)
    for z in (-h - 1, k['HEAD'] / 2):                   # місце під диски
        b.ext(b.sketch(at(z), [circle(0, 0, k['DISC'] + 0.6)]), h + 1 - k['HEAD'] / 2, 'cut', body)
    b.ext(b.sketch(at(-k['HEAD']/2), [circle(0, 0, k['DISC'])]), k['HEAD'], 'join', body)
    b.ext(b.sketch(at(-k['COVER']/2), [rect(23.4, -3, 60, 15)]), k['COVER'], 'join', body)
    b.ext(b.sketch((cx + q['x0'], cy + (q['y0']+q['y1'])/2, cz), [('sketch.rectangle.rounded', dict(
        p0=[-(q['y1']-q['y0'])/2, -q['t']/2], p1=[(q['y1']-q['y0'])/2, q['t']/2], radius=q['R']))],
        x=(0,1,0), y=(0,0,1)), q['x1'] - q['x0'], 'join', body)
    T = D['T']; e = k['EARS'] / 2
    # переднє вушко (EAR1) подвійне, заднє (EAR2) одне, посередині мотора: фото 4774 і збирання 2026-12-20
    for (x, y), inner, zs in ((k['EAR1'], -2.0, (-e, e - T)), (k['EAR2'], 18.0, (-T/2,))):
        w = D['W'] / 2
        for z in zs:
            b.ext(b.sketch(at(z), [('sketch.slot.center_to_center', dict(p0=[x, y], p1=[x+2*M, y], width=D['W']))]), T, 'join', body)
            b.ext(b.sketch(at(z), [rect(x - w, min(y, inner), x + 2*M + w, max(y, inner))]), T, 'join', body)
        ends = [circle(x, y, D['HOLE']), circle(x + 2*M, y, D['HOLE'])]
        b.ext(b.sketch(at(-e - 1), ends), 2*e + 2, 'cut', body)
        b.ext(b.sketch(at(-e - 1), [cross(x + M, y, D['AXH'], D['ARMH'])]), 2*e + 2, 'cut', body)
    b.ext(b.sketch((cx + q['x1'], cy + k['REAR_Y'], cz), [circle(i*M, 0, D['HOLE']) for i in (-1, 0, 1)],
                   x=(0,0,1), y=(0,1,0)), k['DEPTH'], 'cut', body)
    b.ext(b.sketch(at(-k['HUB']/2), [circle(0, 0, 8.0)]), k['HUB'], 'new', hub)     # вал, зʼєднує диски
    b.ext(b.sketch(at(-k['HEAD']/2 - 1), [circle(0, 0, 8.4)]), k['HEAD'] + 2, 'cut', body)
    t = (k['HUB'] - k['HEAD']) / 2
    for z in (-k['HUB']/2, k['HEAD']/2):
        b.ext(b.sketch(at(z), [circle(0, 0, k['DISC'])]), t, 'join', hub)
        b.ext(b.sketch(at(z), [circle(x, y, D['HOLE']) for x, y in ((M,0),(-M,0),(0,M),(0,-M))]), t, 'cut', hub)
    b.ext(b.sketch(at(-k['HUB']/2 - 1), [cross(0, 0, D['AXH'], D['ARMH'])]), k['HUB'] + 2, 'cut', hub)
    b.add('appearance.assign', bodies=[body], color=COLOR['01'][1]); b.add('appearance.assign', bodies=[hub], color=COLOR['18'][1])
    return q['x1'] + rd, 28 + rd

def main():
    b = B(); ox = oy = rowh = 0; last = None; parts = []
    for shape, name, cols, r, need in SHAPES:
        for col, q in cols.items():
            num = shape + col if shape.isdigit() else shape
            parts.append(dict(number=num, shape=shape, name=name, color=COLOR[col][0], qty=q,
                              modelled=bool(r), need=need))
            if not r: continue
            fam = r[0] + (r[3] if r[0] == 'flat' else '')
            if last and (fam != last or ox > 230): ox = 0; oy += rowh + 10; rowh = 0
            last = fam
            body = f'{num} {name}'
            if r[0] == 'block': w, d = build_block(b, body, ox, oy)
            elif r[0] == 'motor': w, d = build_motor(b, body, ox, oy)
            else:
                w, d = build_wheel(b, body, r[0], ox, oy) if r[0] in ('rim', 'tyre') else build(b, body, r, ox, oy)
                b.add('appearance.assign', bodies=[body], color=COLOR[col][1])
            ox += w + 10; rowh = max(rowh, d)
    json.dump({'commands': b.cmd}, open(HERE/'catalog.json', 'w'), ensure_ascii=False, indent=0)
    json.dump(dict(source='буклет, с. 141-142', dims_mm=DIM, block_mm=BLOCK, motor_mm=MOTOR, wheel_mm=WHEEL, dims_status='балку 110501 звірено 2026-12-20; блок знято з фото, ±0,5 мм; мотор з фото, ±1,5 мм', parts=parts),
              open(HERE/'parts.json', 'w'), ensure_ascii=False, indent=1)
    tot = sum(p['qty'] for p in parts); mod = [p for p in parts if p['modelled']]
    with open(HERE/'PARTS.md', 'w') as f:
        f.write('# Каталог деталей\n\nГенерує `build_catalog.py` з буклета (с. 141-142). Руками не правити.\n\n'
                f'Разом {tot} шт., {len(parts)} позицій. Змодельовано {len(mod)} позицій, {sum(p["qty"] for p in mod)} шт.\n\n'
                'Балку 110501 звірено з живою деталлю 2026-12-20. Блок знято з фото з лінійкою, ±0,5 мм, мотор ±1,5 мм. Решта форм за модулем 8 мм.\n\n'
                '| Номер | Деталь | Колір | Шт. | Модель | Бракує |\n|---|---|---|---|---|---|\n')
        for p in parts: f.write(f"| {p['number']} | {p['name']} | {p['color']} | {p['qty']} | {'так' if p['modelled'] else 'ні'} | {p['need']} |\n")
    print(tot, 'шт,', len(parts), 'позицій; модель:', len(mod), 'поз.,', sum(p['qty'] for p in mod), 'шт; форм без моделі:',
          len({p['shape'] for p in parts if not p['modelled']}))
if __name__ == '__main__': main()
