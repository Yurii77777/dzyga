#!/usr/bin/env python3
"""Покрокова 3D-інструкція збирання тіла версії 3: guide.html, один файл, працює без інтернету.

  ../../sim/.venv/bin/python build_guide.py --check    # лише перевірка порядку: деталі ні в що не врізаються дорогою
  ../../sim/.venv/bin/python build_guide.py            # перевірка + guide.html

Форми бере з sim/meshes/v3 (їх робить sim/export_mesh.py). Порядок збирання тут, у STEPS.
"""
import base64, gzip, json, pathlib, re, subprocess, sys
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT/'sim'), str(ROOT/'cad')]
import numpy as np, trimesh
import robot, build_body as B
M = 8.0
SIDE = {'лівий': 1, 'правий': -1}
F, U, D_ = (1, 0, 0), (0, 0, 1), (0, 0, -1)

# ---------- піни: номер, початок, напрям. Короткий кінець піна 3 перший.
PINS = {f'Пін {i:02d} {n}': (n, p, d) for i, (n, p, d) in enumerate(B.pins, 1)}
for side, s in SIDE.items():                                     # піни вузла колеса, у CAD їх не намальовано
    for z, w in ((8, 'верх'), (-8, 'низ')):
        PINS[f'Пін колеса {side}, {w} 010110'] = ('010110', (0, s*35.5, z), (0, s, 0))
        PINS[f'Пін колеса {side}, {w} 010002'] = ('010002', (0, s*59.5, z), (0, s, 0))
BODY = [n for n in robot.MESH and [i['name'] for i in json.load(open(robot.MESH/'index.json'))] if not n.startswith('Пін')]
NUM = dict((n, num) for num, n in B.parts)
COLOR = {}
for c in B.b.cmd:
    if c['command'] == 'appearance.assign':
        for n in c['params']['bodies']: COLOR[n] = c['params']['color']
TITLE = {f + col: nm for f, nm, cols, _, _ in B.c.SHAPES for col in cols}
HUE = {'01': 'біла', '02': 'чорна', '09': 'сіра', '10': 'синя', '18': 'червона'}

def label(n):
    """Підпис деталі для лотка."""
    if n in PINS:
        return {'010002': 'чорний пін 2', '010110': 'синій пін 3', '010202': 'чорний вісь-пін 3'}[PINS[n][0]]
    if n.startswith('Мотор'): return 'мотор'
    if n.startswith(('Шина', 'Диск')): return 'колесо'
    if n.startswith('Блок'): return 'блок'
    if n == 'Телефон': return 'айфон'
    num = NUM[n]; h = HUE[num[4:]]
    return {'011909': 'сіра вісь 9', '060109': 'сіра трубка 2', '010909': 'сіра піввтулка', '020002': 'чорний тонкий трійник', '111109': 'сірий кутник 5×3', '111209': 'сірий кутник 4×2'}.get(num) or f'{h} {TITLE[num]}'

names = list(PINS) + BODY
def pick(rx): r = [n for n in names if re.search(rx, n)]; assert r, rx; return r
def pin_at(**k):
    """Піни за координатами початку: x, y (модуль), z."""
    r = [n for n, (_, p, _) in PINS.items() if 'колеса' not in n and all(abs((abs(p[i]) if a == 'y' else p[i]) - k[a]) < .1 for i, a in enumerate('xyz') if a in k)]
    assert r, k; return r
out = lambda n: 1 if (PINS[n][1][1] if n in PINS else SIDE[re.search('лівий|правий', n)[0]]) > 0 else -1

STEPS = []
def step(title, do, stages, cam, only=None, check='', warn=''):
    """stages: [(назви, вектор або 'side', відстань)], деталі однієї стадії летять разом."""
    st = []
    for nm, v, dist in stages:
        st.append([dict(n=n, v=[0, out(n)*dist, 0] if v == 'side' else [a*dist for a in v]) for n in nm])
    STEPS.append(dict(title=title, do=do, stages=st, cam=cam, only=only, check=check, warn=warn))

motors = pick('^Мотор'); wheels = pick('^(Вузол колеса|Диск|Шина|Пін колеса)')
step('Колеса на мотори', ['Встав 2 сині піни в червоний диск мотора, один навпроти одного, коротким кінцем у диск.', 'Надінь червону балку 3 на піни.', 'Надінь 2 сірі трубки на ті самі піни.', 'Встав 2 чорні піни в трубки.', 'Надінь колесо: 2 дірки з 6 збігаються з пінами.', 'Проштовхни сіру вісь 9 крізь усе, аж у мотор.', 'На зовнішній кінець осі надінь сіру піввтулку: колесо не злізе.', 'Повтори для другого мотора.'],
     [(motors, F, 0), (pick('Пін колеса .*010110'), 'side', 22), (pick('Вузол колеса .*балка 3'), 'side', 44), (pick('Вузол колеса .*трубка'), 'side', 54), (pick('Пін колеса .*010002'), 'side', 66), (pick('^(Диск|Шина)'), 'side', 100), (pick('Вузол колеса .*вісь'), 'side', 190), (pick('Вузол колеса .*піввтулка'), 'side', 215)],
     [38, 14], only=motors + wheels, check='Колесо сидить щільно і крутиться разом із червоним диском.', warn='Ланцюг, шестерні й базуки зняти. Якщо колесо на моторі вже стоїть так само, крок готовий.')
frames = pick('^Рамка ніг')
legpins = pin_at(x=8, y=12) + pin_at(x=-24, y=20)
step('Дві рамки для ніг', ['Передня рамка 5×7 стоїть сторч. У довгому боці 3 бічні дірки: чорні піни в середню і верхню.', 'Задня рамка 5×7 лежить, довгим боком упоперек робота. У короткому боці теж 3 дірки: чорні піни в обидві крайні.', 'Разом 4 піни на рамку: по 2 зліва і справа.'],
     [(frames, F, 0), (legpins, 'side', 35)], [40, 18], only=frames + legpins, check='Передня: нижні бічні дірки порожні. Задня: середні бічні дірки порожні.')
step('Ноги докупи', ['Постав мотори сторч: червоний диск унизу, коробка вгорі, дріт ззаду.', 'У мотора вушка на двох висотах. Вищі дивляться вперед, туди йде передня рамка. Нижчі ззаду, туди задня.', 'Насунь лівий мотор на 4 піни, потім правий.'],
     [([n for n in motors + wheels if 'лівий' in n], 'side', 75), ([n for n in motors + wheels if 'правий' in n], 'side', 75)], [35, 16], check='Задня рамка сідає впритул між вушками, без щілин. Обидва дроти виходять ззаду.', warn='Спереду у мотора два вушка поруч: піни йдуть лише у внутрішнє. Ззаду вушко одне, посередині мотора.')
step('Балка на мотори', ['Згори в коробці мотора червона вставка з 3 дірками.', 'У внутрішню дірку чорний пін, у зовнішню синій, коротким кінцем вниз.', 'Поклади білу балку 11 на 4 піни.'],
     [(pin_at(x=-8, z=B.TOP - 8), U, 40), (pick('^Балка 11 на моторах'), U, 60)], [40, 28], check='Сині піни стирчать над кінцями балки. Середні дірки вставок порожні.')
step('Опори', ['На кожен синій пін надінь сіру балку 5 середньою діркою, уздовж робота.', 'У її крайні дірки встав 2 чорні піни.', 'Зверху другу сіру балку 5.'],
     [(pick('^Опора 1'), U, 45), (pin_at(y=40, z=B.TOP + 8), U, 45), (pick('^Опора 2'), U, 60)], [40, 28], check='Дві стопки по 2 балки, обидві дивляться рівно вперед.')
block = pick('^Блок'); bf = pick('^Рамка блока'); bp = pin_at(y=28, z=160)
step('Клітка для блока', ['Постав блок білим догори, портами A–D до себе, кнопкою від себе. Так, задом наперед: інакше баланс сам себе розганяє.', 'Збоку у верхньому ряду 6 дірок. Рахуй від портів: займи 1, 3, 4 і 6.', 'У першу від портів синій пін коротким кінцем, у решту чорні.', 'Надінь сіру рамку 5×7 довгим боком на 4 піни. Так само з другого боку.'],
     [(block, F, 0), (bp, 'side', 45), (bf, 'side', 60)], [38, 22], only=block + bp + bf, check='Спереду з рамок стирчать два сині піни, по одному з боку.', warn='Блок вимкнений. Кнопка має лишитися вільною.')
u1 = pin_at(x=-32, y=40); ub = pick('^Стяжка'); u2 = pin_at(y=40, z=132)
step('Низ клітки', ['Переверни клітку. Знизу в кожній рамці 3 дірки.', 'У задню (ближчу до кнопки) чорний пін, у дві інші сині, коротким кінцем у рамку.', 'На чорні піни поклади білу балку 11 поперек.'],
     [(u1 + u2, D_, 35), (ub, D_, 50)], [38, -24], only=block + bp + bf + u1 + ub + u2, check='Вниз стирчать 4 сині піни, по 2 з кожного боку. Під рамками більше нічого нема.')
cage = block + bp + bf + u1 + ub + u2
step('Блок на ноги', ['Постав клітку портами вперед, кнопкою назад, на опори.', 'Сині піни йдуть у 2-гу і 4-ту дірки балок 5.', 'Тисни на рамки згори, не на блок.', 'Підключи дроти спереду: лівий мотор у порт A, правий у порт B.'],
     [(cage, U, 75)], [38, 18], check='Рамки лежать просто на сірих балках, без щілини. Порти C і D порожні.', warn='Дроти я не моделювала. Закріпи їх так, щоб вони не діставали коліс.')
sp = pin_at(y=36); st = pick('^Стійка 15')
step('Стійки', ['У переднє зовнішнє вушко мотора встав 2 чорні піни, у крайні дірки.', 'У нижній передній кут рамки блока чорний пін збоку.', 'Притисни балку 15 до 4 пінів: вона йде від ноги до верху блока.'],
     [(sp, 'side', 40), (st, 'side', 60)], [52, 14], check='Зайняті дірки балки знизу: 1, 3, 11 і 15. Блок більше не хитається.')
sh = pick('полиця'); ln = pick('звʼязка'); cr = pick('Кишеня, бік'); p24 = pin_at(x=4, y=40, z=40) + pin_at(x=4, y=64); p25 = pin_at(x=12, y=32); ap = pin_at(x=28)
step('Полиця для айфона, на столі', ['Поклади 2 сірі балки 5. Спереду в 1-шу дірку від середини синій пін коротким кінцем, у 4-ту чорний.', 'Чорну балку 11 надінь крайніми дірками на сині піни.', 'На чорні піни надінь кутники 5×3 другою діркою від краю, короткий кінець догори.', 'У порожню крайню дірку кутника, ближчу до середини, встав вісь-пін: пін крізь кутник у сіру балку 5, хрест стирчить на тебе.', 'У чорну балку 11 встав 2 чорні піни поряд із синіми, з боку середини.'],
     [(ln, F, 0), (p24, F, 40), (sh + cr, F, 50), (p25 + ap, F, 40)], [32, 24], only=sh + ln + cr + p24 + p25 + ap, check='Вийшла полиця з двома рогами по краях. Роги не крутяться.', warn='Без вісь-піна кутник тримається на одному піні й падає на колесо.')
f1 = pin_at(x=4, y=16); red = pick('підпора'); ch = pick('щока'); shelf = sh + ln + cr + p24 + p25 + ap
step('Полиця на робота', ['У передню рамку ніг встав 4 сині піни коротким кінцем: у нижню і другу знизу дірки.', 'На нижні піни надінь червону балку 5.', 'На верхні надінь полицю: 4-та дірка чорної балки 11 від кожного кінця. Роги догори.', 'Поверх двома червоними балками 3 сторч зший обидва ряди.'],
     [(f1, F, 25), (red, F, 45), (shelf, F, 75), (ch, F, 100)], [35, 16], check='Полиця не гойдається вгору-вниз. Саме вона ламалась у краш-тестах.')
h1 = pin_at(x=4, y=40, z=152) + pin_at(x=4, y=40, z=144) + pin_at(x=4, y=40, z=136); h2 = pick('прокладка')
step('Основа для гаків', ['Спереду в рамці блока 3 дірки одна над одною. Верхня і нижня: сині піни коротким кінцем. Середня: чорний.', 'Надінь на них сіру балку 3. З другого боку так само.'],
     [(h1, F, 40), (h2, F, 45)], [35, 12], check='З кожної балки 3 стирчать два сині піни.')
step('Айфон', ['Постав айфон на полицю спереду. Камерою вперед, екраном до робота.', 'Камера внизу, з правого боку робота (ліворуч, якщо дивишся йому в обличчя).', 'Притримуй рукою до наступного кроку.'],
     [(['Телефон'], F, 90)], [30, 10], check='Бічна кнопка айфона не затиснута полицею.', warn='Кнопку я не моделювала. Якщо полиця її тисне, стоп: скажи мені, я посуну полицю.')
lip = pick('губа'); hk = pick('Кишеня, гак')
step('Замок', ['Знизу надінь 2 кутники 4×2, короткий кінець догори: дві дірки на синій і чорний піни, хрестова на хрест вісь-піна.', 'Згори надінь 2 сірі балки 7 на сині піни: 1-ша і 3-тя дірки згори, довгий кінець вниз.'],
     [(lip, F, 50), (hk, F, 60)], [32, 12], check='Потруси робота над подушкою: айфон не рухається.', warn='Щоб вийняти айфон, зніми лише 2 балки 7, нахили його верх на себе і підніми.')
step('Перший старт', ['Перевір, що колеса нічого не чіпляють. Між шиною і кишенею лише близько 2 мм.', 'Постав робота рівно на підлогу, не на стіл. Тримай двома руками за блок.', 'Натисни кнопку, вона тепер ззаду. Баланс вмикається, тільки коли робот уже стоїть прямо.', 'Відпускай поволі, руки лишай поруч.', 'Стоїть? Пиши мені, я підключаюсь.'],
     [], [35, 14], check='Не тримає рівновагу: вимкни (тримай кнопку 3 секунди) і скажи, куди падає.', warn='Без айфона не вмикай: без нього тіло хилить назад.')

# ---------- перевірка порядку
def boxes():
    r = {n: robot.boxes_of(n, rr, R, t) for n, rr, R, t in robot.REC}
    G = robot.Sim(breakable=False).G
    for s in SIDE: r[f'Мотор {s}, корпус'] = G[f'Мотор {s}']['boxes']
    r['Блок, низ'] = G['Блок']['boxes']; r['Телефон'] = [G['Телефон']['boxes'][0], (np.array([19.8, -77.85, 46.3]), np.array([24.05, -37.85, 86.3]))]
    for s, k in SIDE.items():                                    # шина: пластини вписані в коло
        r[f'Шина {s}'] = [(np.array([-x, min(k*55.5, k*91.5), -z]), np.array([x, max(k*55.5, k*91.5), z])) for x, z in ((34.2, 3), (30, 16.5), (24, 24), (16.5, 30), (3, 34.2))]
    return {n: v for n, v in r.items() if v and not n.startswith('Пін')}
def pin_box(n):
    _, p, d = PINS[n]; L = {'010002': 16, '010110': 24, '010202': 24}[PINS[n][0]]; p, d = np.array(p, float), np.array(d, float); q = p + d*L; r = 2.4*(1 - abs(d))
    return np.minimum(p, q) - r, np.maximum(p, q) + r
def check():
    BX = boxes(); bad = []; placed = []; seen = []
    hit = lambda a, b, off: (np.minimum(a[1]+off, b[1]) - np.maximum(a[0]+off, b[0])).min() > .35
    for k, s in enumerate(STEPS, 1):
        here = [n for n in placed if not s['only'] or n in s['only']]
        for stage in s['stages']:
            mv = {i['n'] for i in stage}
            for i in stage:
                n, v = i['n'], np.array(i['v'], float)
                if not v.any(): continue
                mine = [pin_box(n)] if n in PINS else BX.get(n, [])
                for o in here:
                    if o in mv: continue
                    for b in ([pin_box(o)] if o in PINS else BX.get(o, [])):
                        for a in mine:
                            if (n in PINS or o in PINS) and hit(a, b, 0): continue      # пін у своїй дірці
                            w = [t for t in np.linspace(0, 1, 60) if hit(a, b, v*t)]
                            if w: bad.append((k, n, o, round(max(w), 2)))
            for i in stage:
                seen.append(i['n']) if i['n'] not in seen else None
                if i['n'] not in here: here.append(i['n'])
        for n in here: placed.append(n) if n not in placed else None
    miss = set(names) - set(seen); assert not miss, miss
    need = {}
    for n in seen:
        num = PINS[n][0] if n in PINS else NUM.get(n)
        if num: need[num] = need.get(num, 0) + 1
    bom = {p['number']: p['need'] for p in json.load(open(ROOT/'cad/body_v3_parts.json'))}; assert need == bom, (need, bom)
    print('кроків', len(STEPS), 'тіл', len(seen), 'деталей за списком', sum(bom.values()))
    print('ЗІТКНЕННЯ ДОРОГОЮ:', sorted(set(bad)) or 'нема')
    return bad

def pack():
    blob = bytearray(); meta = {}; idx = {i['name']: i['file'] for i in json.load(open(robot.MESH/'index.json'))}
    for n in BODY:
        m = trimesh.load(robot.MESH/idx[n]); v = np.round(m.vertices*1e5).astype('<i2'); f = m.faces.astype('<u2' if len(v) < 65536 else '<u4')
        assert len(v) < 65536
        meta[n] = dict(o=len(blob), v=len(v), f=len(f), c=COLOR[n], l=label(n)); blob += v.tobytes() + f.tobytes()
        if len(blob) % 4: blob += b'\0'*(4 - len(blob) % 4)
    for n, (num, p, d) in PINS.items(): meta[n] = dict(pin=num, p=p, d=d, c=B.COLOR[num[4:]][1], l=label(n))
    return meta, base64.b64encode(gzip.compress(bytes(blob), 9)).decode()

if __name__ == '__main__':
    bad = check()
    if '--check' in sys.argv: sys.exit(bool(bad))
    meta, blob = pack(); three = next((a[8:] for a in sys.argv if a.startswith('--three=')), None); es = next((a[10:] for a in sys.argv if a.startswith('--esbuild=')), 'esbuild')
    js = subprocess.run([es, str(HERE/'viewer.js'), '--bundle', '--minify', '--format=iife'] + ([f'--alias:three={three}'] if three else []), capture_output=True, text=True, check=True).stdout
    html = (HERE/'template.html').read_text()
    for k, v in (('/*DATA*/', f'window.STEPS={json.dumps(STEPS, ensure_ascii=False)};window.META={json.dumps(meta, ensure_ascii=False)};'), ('/*BLOB*/', blob), ('/*JS*/', js.replace('</script', '<\\/script'))): html = html.replace(k, v)
    (HERE.parent/'guide.html').write_text(html); print('guide.html', round(len(html)/1e6, 1), 'МБ')
