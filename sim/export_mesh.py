#!/usr/bin/env python3
"""Форми деталей із cad/body*.sc у sim/meshes: один STL на тіло, метри, осі як у моделі (X вперед, Z вгору)."""
import json, os, pathlib, subprocess
import trimesh
HERE = pathlib.Path(__file__).parent; CAD = HERE.parent/'cad'; V = os.environ.get('BODY_V', '3'); OUT = HERE/'meshes'/f'v{V}'; OUT.mkdir(parents=True, exist_ok=True); SRC = {'2': 'body.sc', '3': 'body_v3.sc'}[V]
p = subprocess.Popen(['/Applications/SolidCraft.app/Contents/MacOS/SolidCraft', '--cli', 'mcp', '--headless', '--compact', '--in', str(CAD/SRC),
                      '--allow-path', str(HERE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
n = 0
def send(m): p.stdin.write(json.dumps(m) + '\n'); p.stdin.flush()
def rpc(method, **k):
    global n; n += 1; send(dict(jsonrpc='2.0', id=n, method=method, params=k))
    for l in p.stdout:
        m = json.loads(l)
        if m.get('id') == n: return m['result']
rpc('initialize', protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='dzyga-sim', version='1'))
send(dict(jsonrpc='2.0', method='notifications/initialized'))
r = rpc('tools/call', name='call_command', arguments=dict(id='file.export', params=dict(path=str(HERE/f'body{V}.glb'), format='glb')))
if r.get('isError'): raise SystemExit(r['content'][0]['text'][:600])
p.kill()
sc = trimesh.load(HERE/f'body{V}.glb'); index = []
for node in sc.graph.nodes_geometry:
    T, g = sc.graph[node]; m = sc.geometry[g].copy(); m.apply_transform(T)
    m.vertices = m.vertices[:, [0, 2, 1]] * [1, -1, 1]                      # glTF: Y вгору -> Z вгору
    if m.volume < 0: m.invert()
    m.merge_vertices(); f = f'{len(index):03d}.stl'; m.export(OUT/f)
    index.append(dict(file=f, name=node, volume_cm3=round(abs(m.volume)*1e6, 4), lo=[round(v*1e3, 2) for v in m.bounds[0]], hi=[round(v*1e3, 2) for v in m.bounds[1]]))
json.dump(index, open(OUT/'index.json', 'w'), ensure_ascii=False, indent=0); (HERE/f'body{V}.glb').unlink()
print(len(index), 'тіл,', round(sum(i['volume_cm3'] for i in index), 1), 'см³')
