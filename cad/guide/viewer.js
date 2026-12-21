import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
const { STEPS, META } = window, $ = s => document.querySelector(s), BG = new THREE.Color('#a9d2cd')
const still = matchMedia('(prefers-reduced-motion: reduce)').matches

const bin = Uint8Array.from(atob(window.BLOB), c => c.charCodeAt(0))
const raw = new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()

function pinGeo(num) {
  const L = num === '010002' ? 16 : 24, prof = (a, b) => new THREE.LatheGeometry(
    [[1.6, a], [2.4, a], [2.4, 7.2], [3, 7.2], [3, 8.8], [2.4, 8.8], [2.4, b], [1.6, b], [1.6, a]].map(p => new THREE.Vector2(...p)), 20)
  if (num !== '010202') return [prof(0, L)]
  return [prof(7.2, L), new THREE.BoxGeometry(4.8, 8, 1.8).translate(0, 4, 0), new THREE.BoxGeometry(1.8, 8, 4.8).translate(0, 4, 0)]
}
const flat = g => { const f = g.index ? g.toNonIndexed() : g; f.computeVertexNormals(); return f }
// ---- обличчя блока: блок стоїть задом наперед, порти спереду, кнопка ззаду, заєць згори (фото 4760-4764). Лише малюнок, не геометрія
const RED = '#c4161c', INK = '#12403f', K = 16
function paint(w, h, draw) {
  const c = document.createElement('canvas'); c.width = w * K; c.height = h * K
  const g = c.getContext('2d'); g.scale(K, K); g.textAlign = 'center'; g.textBaseline = 'middle'; draw(g)
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t
}
const rr = (g, c, x, y, w, h, r) => { g.fillStyle = c; g.beginPath(); g.roundRect(x, y, w, h, r); g.fill() }
const dot = (g, x, y, a, b = a, t = 0) => { g.beginPath(); g.ellipse(x, y, a, b, t, 0, 7); g.fill() }
function faces() {
  const X0 = -59.2, X1 = 27.2, Z0 = 124.9, out = []
  const put = (w, h, draw, p, right, up) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: paint(w, h, draw), transparent: true, toneMapped: false }))
    const a = new THREE.Vector3(...right), b = new THREE.Vector3(...up)
    m.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(a, b, a.clone().cross(b))); m.position.set(...p); out.push(m)
  }
  put(24, 28, g => {
    rr(g, '#f2f2ef', .5, 0, 23, 18, [0, 0, 4, 4]); rr(g, '#8d0f14', 3.4, 3.4, 17.2, 11.7, 1.6); rr(g, RED, 3.9, 3.9, 16.2, 10.7, 1.3)
    g.strokeStyle = '#2a0507'; g.lineWidth = .8; g.lineCap = 'round'
    g.beginPath(); g.arc(12, 9.5, 2.7, -Math.PI / 2 + .6, Math.PI * 1.5 - .6); g.stroke(); g.beginPath(); g.moveTo(12, 5.8); g.lineTo(12, 9); g.stroke()
  }, [X0 - .4, 0, Z0 + 14], [0, -1, 0], [0, 0, 1])
  put(56, 20, g => [...'ABCD'].forEach((l, i) => {
    const x = 28 + (i - 1.5) * 14.4
    rr(g, '#e9e9e6', x - 5.2, 10.6, 10.4, 4.6, 1.6); rr(g, '#111', x - 4.6, 11.2, 9.2, 3.4, 1.1)
    g.fillStyle = '#1c1c1f'; g.font = '700 6.5px Arial'; g.fillText(l, x, 4.4)
  }), [X1 + .4, 0, Z0 + 22], [0, 1, 0], [0, 0, 1])
  put(24, 34, g => {
    g.fillStyle = RED; dot(g, 7, 4.5, 1.7, 4, -.45); dot(g, 17, 4.5, 1.7, 4, .45); dot(g, 12, 11, 6, 5)
    rr(g, RED, 8, 15, 8, 8, 2.5); dot(g, 6.8, 17.5, 1.3, 3, .6); dot(g, 17.2, 17.5, 1.3, 3, -.6)
    g.fillStyle = '#333'; for (let i = 0; i < 5; i++) for (let j = 0; j < 4; j++) dot(g, 8 + i * 2, 26 + j * 2, .45)
  }, [(X0 + X1) / 2 - 2, 0, Z0 + 39], [0, -1, 0], [1, 0, 0])
  return out
}
function sign(text) {
  const m = new THREE.Sprite(new THREE.SpriteMaterial({ toneMapped: false, map: paint(40, 12, g => { rr(g, INK, 0, 0, 40, 12, 3); g.fillStyle = '#fff'; g.font = '700 8px Arial'; g.fillText(text, 20, 6.4) }) }))
  m.scale.set(40, 12, 1); return m
}
const parts = {}, scene = new THREE.Scene()
scene.background = BG
scene.add(new THREE.HemisphereLight('#ffffff', '#7fa5a2', 2.1))
const sun = new THREE.DirectionalLight('#fff', 1.9); sun.position.set(300, 180, 500); scene.add(sun)

raw.then(buf => {
  const pg = {}
  for (const [n, m] of Object.entries(META)) {
    const o = new THREE.Group()
    let geos
    if (m.pin) {
      geos = pg[m.pin] ||= pinGeo(m.pin).map(flat)
      o.userData.home = new THREE.Vector3(...m.p)
      o.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...m.d))
    } else {
      const v = new Int16Array(buf, m.o, m.v * 3), p = new Float32Array(v.length)
      for (let i = 0; i < v.length; i++) p[i] = v[i] / 100
      const g = new THREE.BufferGeometry()
      g.setAttribute('position', new THREE.BufferAttribute(p, 3))
      g.setIndex(new THREE.BufferAttribute(new Uint16Array(buf, m.o + m.v * 6, m.f * 3), 1))
      geos = [flat(g)]; o.userData.home = new THREE.Vector3()
    }
    const base = new THREE.Color(m.c), mat = new THREE.MeshStandardMaterial({ color: base, roughness: .6, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 })
    const dark = base.getHSL({}).l < .25, ln = new THREE.LineBasicMaterial({ color: dark ? '#9aa6a6' : '#27383a' })
    for (const g of geos) {
      g.userData.e ||= new THREE.EdgesGeometry(g, 32)
      o.add(new THREE.Mesh(g, mat), new THREE.LineSegments(g.userData.e, ln))
    }
    const art = n === 'Блок, верх' ? faces() : []; if (art.length) o.add(...art)
    Object.assign(o.userData, { base, mat, ln, art, lc: ln.color.clone() })
    o.position.copy(o.userData.home); scene.add(o); parts[n] = o
  }
  start()
})

function start() {
  const canvas = $('canvas'), R = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true })
  const cam = new THREE.PerspectiveCamera(30, 1, 5, 3000); cam.up.set(0, 0, 1)
  const ctl = new OrbitControls(cam, canvas); ctl.enableDamping = true; ctl.minDistance = 90; ctl.maxDistance = 1200
  const arrows = new THREE.Group(); scene.add(arrows)
  const signs = [sign('ПЕРЕД'), sign('ЗАД')]; scene.add(...signs)
  let cur = 0, t0 = 0, apart = false, fly = [], thumbs = {}, from, to, tc = 0
  const counted = n => !/^Диск|, диск$|^Блок, верх/.test(n)

  // ---- картинки деталей для лотка
  function thumb(l) {
    if (thumbs[l]) return thumbs[l]
    const all = Object.keys(META).filter(n => META[n].l === l), side = /лівий/.test(all[0]) ? /лівий/ : /правий/.test(all[0]) ? /правий/ : null
    const multi = /^(мотор|колесо|блок)$/.test(l), set = multi ? all.filter(n => !side || side.test(n)) : [all[0]]
    const box = new THREE.Box3()
    for (const n in parts) { const o = parts[n], on = set.includes(n); o.visible = on; o.position.copy(o.userData.home); o.userData.mat.color.copy(o.userData.base); o.userData.ln.color.copy(o.userData.lc); o.userData.art.forEach(a => { a.material.opacity = 1 }); if (on) { o.updateMatrixWorld(true); box.expandByObject(o) } }
    arrows.visible = false; signs.forEach(x => { x.visible = false })
    const s = box.getBoundingSphere(new THREE.Sphere()), c = new THREE.PerspectiveCamera(20, 1.5, 1, 3000); c.up.set(0, 0, 1)
    c.position.copy(s.center).add(new THREE.Vector3(.75, .6, .5).normalize().multiplyScalar(s.radius / Math.sin(Math.PI / 18) * 1.0)); c.lookAt(s.center)
    R.setPixelRatio(1); R.setSize(252, 168, false); R.render(scene, c); arrows.visible = true; signs.forEach(x => { x.visible = true })
    return thumbs[l] = canvas.toDataURL()
  }
  const tray = ns => {
    const k = {}; for (const n of ns) if (counted(n)) k[META[n].l] = (k[META[n].l] || 0) + 1
    $('#tray').innerHTML = Object.entries(k).map(([l, c]) => `<div><img alt="" src="${thumb(l)}"><b>${c}×</b>${l}</div>`).join('')
    size()
  }
  function size() {
    const b = $('#view').getBoundingClientRect(); R.setPixelRatio(Math.min(devicePixelRatio, 2)); R.setSize(b.width, b.height, false)
    cam.aspect = b.width / b.height; cam.updateProjectionMatrix()
  }
  const seenBefore = k => { const s = new Set(); for (let i = 0; i < k - 1; i++) for (const st of STEPS[i].stages) for (const p of st) s.add(p.n); return s }
  const centre = n => new THREE.Box3().setFromObject(parts[n]).getCenter(new THREE.Vector3())

  // кадр сам підбирає відстань: усе видиме, і зібране, і розсунуте, влазить під лоток
  function fit(dir, moving) {
    const pts = [], add = (o, off) => { const b = new THREE.Box3().setFromObject(o); for (let i = 0; i < 8; i++) pts.push(new THREE.Vector3(i & 1 ? b.max.x : b.min.x, i & 2 ? b.max.y : b.min.y, i & 4 ? b.max.z : b.min.z).add(off)) }
    const O = new THREE.Vector3(); for (const f of fly) { add(f.o, O); add(f.o, f.v) }
    for (const n in parts) if (parts[n].visible && !moving.has(parts[n])) add(parts[n], O)
    const all = new THREE.Box3().setFromPoints(pts), my = (all.min.y + all.max.y) / 2             // підписи на підлозі, перед = +X
    signs[0].position.set(all.max.x + 26, my, all.min.z); signs[1].position.set(all.min.x - 26, my, all.min.z); signs.forEach(x => add(x, O))
    const r = new THREE.Vector3(0, 0, 1).cross(dir).normalize(), u = dir.clone().cross(r)
    const H = $('#view').clientHeight, tr = $('#tray').childElementCount ? $('#tray').getBoundingClientRect().height + 28 : 64, bot = 92
    const ty = Math.tan(Math.PI / 12), tx = ty * cam.aspect * .94, hi = 1 - 2 * tr / H, lo = -1 + 2 * bot / H
    const c = new THREE.Vector3(); let d = 500
    for (let k = 0; k < 30; k++) {
      let x0 = 9, x1 = -9, y0 = 9, y1 = -9
      for (const p of pts) { const q = p.clone().sub(c), w = d - q.dot(dir), x = q.dot(r) / w / tx, y = q.dot(u) / w / ty; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y) }
      c.addScaledVector(r, (x0 + x1) / 2 * tx * d).addScaledVector(u, ((y0 + y1) / 2 - (hi + lo) / 2) * ty * d)
      d *= Math.max((x1 - x0) / 2, (y1 - y0) / (hi - lo)) ** .7
    }
    return { tgt: c, d }
  }
  function show(k, keep) {
    cur = Math.max(0, Math.min(STEPS.length, k)); document.body.classList.toggle('lay', !cur)
    $('#prev').disabled = !cur; $('#next').disabled = cur === STEPS.length; $('#jump').value = cur
    try { localStorage.guide = cur } catch {}
    history.replaceState(0, '', '#' + cur)
    if (!cur) {
      $('#text').innerHTML = `<h1>Розклади деталі</h1><ol><li>Знайди все, що справа, і розклади купками.</li><li>Число в назві балки це кількість дірок.</li><li>Тисни «Далі». Модель крути мишкою, наближай колесом.</li></ol><div class="note ok"><strong>Де право, де ліво</strong>Завжди з боку робота, не твого. Перед там, де кнопка блока, зад там, де порти A B C D.</div><div class="note ok"><strong>Як ставити синій пін</strong>У нього один кінець коротший. Першим усюди йде короткий.</div><div class="note bad"><strong>Спершу камера</strong>Це п'ята серія. Увімкни зйомку до першого піна.</div>`
      fly = []; tray(Object.keys(META)); return
    }
    const s = STEPS[cur - 1], before = seenBefore(cur), moving = new Set(s.stages.flat().map(p => p.n))
    $('#text').innerHTML = `<h1><b>${cur}</b><span>${s.title}</span></h1><ol>${s.do.map(x => `<li>${x}</li>`).join('')}</ol>` + (s.warn ? `<div class="note bad"><strong>Увага</strong>${s.warn}</div>` : '') + (s.check ? `<div class="note ok"><strong>Перевір</strong>${s.check}</div>` : '')
    $('#text').scrollTop = 0
    tray([...moving].filter(n => !before.has(n)))
    arrows.clear(); fly = []
    for (const n in parts) {
      const o = parts[n], u = o.userData, old = before.has(n) && !moving.has(n)
      o.visible = old && (!s.only || s.only.includes(n)); o.position.copy(u.home)
      const fade = old && STEPS.length !== cur
      u.mat.color.copy(u.base); u.ln.color.copy(u.lc)
      u.art.forEach(a => { a.material.opacity = fade ? .6 : 1 })
      if (fade) { u.mat.color.lerp(BG, .42); u.ln.color.lerp(BG, .55) }
    }
    let i = 0
    for (const st of s.stages) {
      const gone = st.some(p => p.v.some(Boolean))
      for (const p of st) fly.push({ o: parts[p.n], v: new THREE.Vector3(...p.v), i: gone ? i : -1 })
      if (gone) i++
      const ar = {}
      for (const p of st) {                                       // одна стрілка на напрям: велике летить разом
        const v = new THREE.Vector3(...p.v), len = v.length(); if (!len) continue
        const c = centre(p.n), big = st.length > 8, key = big ? p.v.join() : p.n
        ;(ar[key] ||= { v, len, c: new THREE.Vector3(), k: 0 }).c.add(c); ar[key].k++
      }
      for (const a of Object.values(ar)) {
        const d = a.v.clone().normalize().negate(), p = a.c.divideScalar(a.k).add(a.v)
        const w = new THREE.ArrowHelper(d, p, a.len * .8, '#c4161c', 6, 3.4); w.traverse(x => { if (x.material) { x.material.depthTest = false; x.renderOrder = 9 } }); arrows.add(w)
      }
    }
    const [az, el] = s.cam, a = az * Math.PI / 180, e = el * Math.PI / 180
    const dir = new THREE.Vector3(Math.cos(a) * Math.cos(e), Math.sin(a) * Math.cos(e), Math.sin(e))
    const { tgt, d } = fit(dir, new Set(fly.map(f => f.o))), pos = dir.clone().multiplyScalar(d).add(tgt)
    from = { p: cam.position.clone(), t: ctl.target.clone() }; to = { p: pos, t: tgt }; tc = performance.now()
    if (still || !keep) { cam.position.copy(pos); ctl.target.copy(tgt); to = null }
    t0 = performance.now() + (to ? 500 : 150)
  }
  ctl.addEventListener('start', () => { to = null })
  const ease = t => 1 - (1 - t) ** 3
  function pose(now) {
    for (const f of fly) {
      const q = f.i < 0 ? 1 : still ? 1 : Math.min(1, Math.max(0, (now - t0 - f.i * 1100) / 900))
      const off = apart ? 1 : 1 - ease(q)
      f.o.visible = apart || f.i < 0 || still || now > t0 + f.i * 1100
      f.o.position.copy(f.o.userData.home).addScaledVector(f.v, off)
    }
    arrows.visible = apart
  }
  function loop(now) {
    if (cur) {
      if (to) { const q = Math.min(1, (now - tc) / 600), k = ease(q); cam.position.lerpVectors(from.p, to.p, k); ctl.target.lerpVectors(from.t, to.t, k); if (q === 1) to = null }
      pose(now); ctl.update(); R.render(scene, cam)
    }
    requestAnimationFrame(loop)
  }
  const setApart = v => { apart = v; $('#apart').setAttribute('aria-pressed', v); $('#apart').textContent = v ? 'Зібрати' : 'Розсунути'; t0 = performance.now() }
  const go = k => { if (apart) setApart(false); show(k, cur > 0) }
  $('#jump').innerHTML = ['Розклади деталі', ...STEPS.map((s, i) => `${i + 1}. ${s.title}`)].map((t, i) => `<option value="${i}">${t}</option>`).join('')
  $('#jump').onchange = e => go(+e.target.value); $('#prev').onclick = () => go(cur - 1); $('#next').onclick = () => go(cur + 1)
  $('#again').onclick = () => setApart(false); $('#apart').onclick = () => setApart(!apart)
  addEventListener('keydown', e => { if (e.target.tagName === 'SELECT') return; if (e.key === 'ArrowRight') go(cur + 1); if (e.key === 'ArrowLeft') go(cur - 1) })
  new ResizeObserver(size).observe($('#view'))
  let k0 = location.hash.slice(1); if (k0 === '') { try { k0 = localStorage.guide } catch {} }
  size(); show(+k0 || 0); requestAnimationFrame(loop)
  window.__guide = { go, setApart, pose: () => pose(1e12), fit: () => R.info.render }
}
