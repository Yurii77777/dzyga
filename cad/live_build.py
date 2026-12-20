#!/usr/bin/env python3
"""Збирає тіло у SolidCraft наживо (версія 3, або BODY_V=2 для другої): деталі креслються розкладеними в повітрі, потім злітаються на місця.

  python3 live_build.py            # у відкрите вікно SolidCraft (Preferences → Assistant → Agents through MCP)
  python3 live_build.py --test     # без вікна, лише перевірка і час
  --pause 0.25   пауза між деталями, с      --frames 14   кадрів на політ      --save ШЛЯХ
"""
import argparse, json, math, subprocess, sys, time
import build_body as B

ap = argparse.ArgumentParser(); ap.add_argument('--test', action='store_true'); ap.add_argument('--pause', type=float, default=0.25)
ap.add_argument('--frames', type=int, default=14); ap.add_argument('--save'); a = ap.parse_args()
if a.test: a.pause = 0

class Mcp:
    def __init__(s):
        s.p = subprocess.Popen(['/Applications/SolidCraft.app/Contents/MacOS/SolidCraft', '--cli', 'mcp', '--compact', '--allow-path', str(B.HERE)] + (['--headless'] if a.test else []),
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True); s.n = 0
        s.rpc('initialize', protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='dzyga-live-build', version='1'))
        s.send(dict(jsonrpc='2.0', method='notifications/initialized'))
    def send(s, m): s.p.stdin.write(json.dumps(m) + '\n'); s.p.stdin.flush()
    def rpc(s, method, **params):
        s.n += 1; s.send(dict(jsonrpc='2.0', id=s.n, method=method, params=params))
        for line in s.p.stdout:
            m = json.loads(line)
            if m.get('id') == s.n:
                if 'error' in m: sys.exit(f'MCP: {m["error"]}')
                return m['result']
        sys.exit('SolidCraft закрив зʼєднання')
    def tool(s, name, **args):
        r = s.rpc('tools/call', name=name, arguments=args); t = ' '.join(c.get('text', '') for c in r['content'])
        if r.get('isError'): sys.exit(f'{name}: {t[:1500]}')
        s.headless = a.test or 'headless session' in t
        return t
    def batch(s, cmds): return s.tool('batch', commands=cmds, verbose=False)

# --- ділю готовий запис команд на деталі: нова деталь починається з ескізу після фарбування
parts, cur = [], []
for c in B.b.cmd:
    if c['command'] == 'sketch.create' and cur and cur[-1]['command'] == 'appearance.assign': parts.append(cur); cur = []
    cur.append(c)
parts.append(cur)
def info(seg):
    names = list(dict.fromkeys(n for c in seg if c['command'] == 'appearance.assign' for n in c['params']['bodies']))
    o = [c['params']['plane']['origin'] for c in seg if c['command'] == 'sketch.create']
    return names, [sum(p[i] for p in o)/len(o) for i in range(3)]
MID = (0, 0, 80)
def offset(name, p):
    """Куди відлітає деталь: від середини тіла, піни трохи далі."""
    k = 1.9 if name.startswith('Пін') else 1.25
    v = [(p[0]-MID[0])*k*1.6, (p[1]-MID[1])*k, (p[2]-MID[2])*k*0.9]
    if name == 'Телефон': v[0] += 190
    if name == 'Блок': v[2] += 60
    return [round(x, 2) for x in v]
ORDER = ['Мотор', 'Вузол колеса', 'Диск', 'Шина', 'Рамка ніг', 'Балка 11', 'Опора', 'Рамка блока', 'Блок', 'Стійка', 'Стяжка', 'Пін', 'Кишеня, звʼязка', 'Кишеня, полиця', 'Кишеня, бік', 'Кишеня, губа', 'Телефон', 'Кишеня']
rank = lambda n: next(i for i, o in enumerate(ORDER) if n.startswith(o))

items = []
for seg in parts:
    names, p = info(seg); off = offset(names[0], p)
    for c in seg:
        if c['command'] == 'sketch.create':
            o = c['params']['plane']['origin']; c['params']['plane']['origin'] = [round(o[i] + off[i], 4) for i in range(3)]
    items.append(dict(names=names, off=off, seg=seg))
items.sort(key=lambda i: rank(i['names'][0]))

m = Mcp(); t0 = time.time()
d = m.tool('call_command', id='document.list'); d = json.loads(d[:d.rindex('}') + 1])
act = next((x for x in d.get('documents', []) if x['active']), {})
empty = act.get('name') == 'Untitled' and not act.get('dirty') and not act.get('path')
if not m.headless and not empty: m.tool('new_design', new_tab=True)      # чужу вкладку не чіпаю, порожню беру як є
if m.headless and not a.test: sys.exit('Вікно SolidCraft недоступне: увімкніть Preferences → Assistant → Agents through MCP → Let AI agents connect')
cam = lambda yaw, d, pitch=0.28: dict(command='view.apply', params=dict(camera=dict(target=[0, 0, 85], yaw=yaw, pitch=pitch, distance=d, fov=0.6)))
m.batch([cam(0.6, 1000)])
for i, it in enumerate(items):
    m.batch(it['seg'] + ([] if a.test else [cam(0.6 + i*0.012, 1000)])); time.sleep(a.pause)
print('накреслено деталей:', len(items), round(time.time() - t0, 1), 'с', flush=True)
m.batch([dict(command='component.from_bodies', params=dict(bodies=[n for it in items for n in it['names']]))]); t1 = time.time()
stages = {}
for it in items: stages.setdefault(rank(it['names'][0]), []).append(it)
yaw = 0.6 + len(items)*0.012; done = 0; total = len(stages)*a.frames
for k in sorted(stages):
    prev = 0
    for f in range(1, a.frames + 1):
        e = 1 if f == a.frames else 1 - (1 - f/a.frames)**3; d = e - prev; prev = e; done += 1
        mv = [dict(command='occurrence.move', params=dict(occurrence=n, translate=[-x*d for x in it['off']], space='world', move_grounded=True)) for it in stages[k] for n in it['names']]
        m.batch(mv + [cam(yaw + done*0.012, 1000 - 420*done/total)])
    time.sleep(a.pause)
print('злетілося:', round(time.time() - t1, 1), 'с', flush=True)
if a.save: m.tool('save', path=a.save)
m.p.stdin.close()
