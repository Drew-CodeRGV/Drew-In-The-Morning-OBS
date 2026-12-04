// UI test for the Waves chyron and the Waves studio controls.
//   node tools/ui_test_waves_chyron.js <chyron.html> <studio.html> <chyron-items.json>
// Needs puppeteer-core and /usr/bin/google-chrome. Exits 1 on any failure.
const puppeteer = require('puppeteer-core')
const http = require('http')
const fs = require('fs')
const [CHY, STU, ITEMSJ] = process.argv.slice(2)
if (!CHY || !STU || !ITEMSJ) {
  console.error('usage: node tools/ui_test_waves_chyron.js <chyron.html> <studio.html> <chyron-items.json>')
  process.exit(1)
}
const REAL = JSON.parse(fs.readFileSync(ITEMSJ, 'utf8'))
let pass = 0, fail = 0
function ok(c, m) { if (c) pass++; else { fail++; console.log('FAIL', m) } }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

function mock() {
  const msgs = {}, cl = {}, items = { doc: REAL }
  let n = 0
  const srv = http.createServer((q, r) => {
    r.setHeader('Access-Control-Allow-Origin', '*')
    r.setHeader('Access-Control-Allow-Headers', '*')
    r.setHeader('Access-Control-Allow-Methods', '*')
    if (q.method === 'OPTIONS') { r.writeHead(204); return r.end() }
    if (q.method === 'GET' && q.url.startsWith('/chyron-items.json')) {
      r.writeHead(200, { 'Content-Type': 'application/json' })
      return r.end(JSON.stringify(items.doc))
    }
    const m = /^\/([^/?]+)(\/sse)?/.exec(q.url)
    const t = m && m[1]
    if (q.method === 'POST') {
      let b = ''
      q.on('data', (d) => { b += d })
      q.on('end', () => {
        const o = { id: 'm' + (++n), time: Math.floor(Date.now() / 1000) + 864000, event: 'message', topic: t, message: b }
        ;(msgs[t] = msgs[t] || []).push(o)
        ;(cl[t] || []).forEach((c) => c.write('data: ' + JSON.stringify(o) + '\n\n'))
        r.end('{}')
      })
      return
    }
    if (m && m[2]) {
      r.writeHead(200, { 'Content-Type': 'text/event-stream' })
      r.write('data: {"event":"open"}\n\n')
      ;(msgs[t] || []).forEach((o) => r.write('data: ' + JSON.stringify(o) + '\n\n'))
      ;(cl[t] = cl[t] || []).push(r)
      q.on('close', () => { cl[t] = cl[t].filter((x) => x !== r) })
      return
    }
    r.writeHead(404); r.end()
  })
  return new Promise((res) => srv.listen(0, '127.0.0.1', () => {
    const port = srv.address().port
    res({
      port, base: 'http://127.0.0.1:' + port, msgs,
      close() { Object.values(cl).forEach((a) => a.forEach((c) => c.end())); srv.close() },
      push(t, obj) {
        const o = { id: 'x' + (++n), time: Math.floor(Date.now() / 1000) + 864000, event: 'message', topic: t, message: JSON.stringify(obj) }
        ;(msgs[t] = msgs[t] || []).push(o)
        ;(cl[t] || []).forEach((c) => c.write('data: ' + JSON.stringify(o) + '\n\n'))
      },
      cmds(t) {
        return (msgs[t] || []).map((o) => { try { return JSON.parse(o.message) } catch (e) { return null } }).filter((x) => x && x.k === 'cmd')
      },
    })
  }))
}

;(async () => {
  const b = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox', '--disable-gpu', '--allow-file-access-from-files'], headless: 'new' })
  const errs = []
  async function open(file, qs, w, h) {
    const p = await b.newPage()
    await p.setViewport({ width: w, height: h })
    p.on('pageerror', (e) => errs.push('pageerror ' + e.message))
    p.on('console', (m) => { if (m.type() === 'error' && !/ERR_|Failed to load resource/.test(m.text())) errs.push('console ' + m.text()) })
    await p.evaluateOnNewDocument(() => {
      const RD = Date
      let off = 0
      window.__adv = (ms) => { off += ms }
      window.Date = class extends RD {
        constructor(...a) { if (a.length) super(...a); else super(RD.now() + off) }
        static now() { return RD.now() + off }
      }
    })
    await p.goto('file://' + file + (qs || ''))
    return p
  }
  const MIN = 60000
  let p = await open(CHY, '?debug', 1920, 1080)
  const blocks = await p.evaluate(() => window.WAVES.blocks())
  const total = blocks.reduce((s, x) => s + x.dur, 0)
  ok(blocks.length >= 2 && blocks.length <= 16, 'block count ' + blocks.length)
  ok(blocks[0].offset === 0 && total > 0 && total !== 60, 'rundown is not the 60-minute morning show (total ' + total + ')')
  ok(await p.evaluate(() => !window.DITM && !!window.WAVES), 'WAVES api only')
  const bg = await p.evaluate(() => getComputedStyle(document.body).backgroundColor)
  ok(bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent', 'transparent ' + bg)
  ok(await p.evaluate(() => document.getElementById('lg').src.startsWith('data:image/png')), 'waves logo embedded')
  await p.evaluate(() => window.WAVES.cmd({ cmd: 'goto', idx: 0 }))
  await sleep(700)
  let st = await p.evaluate(() => window.WAVES.state())
  ok(st.idx === 0 && st.visible, 'goto 0 shows the bar')
  const before = JSON.stringify(st)
  await p.evaluate(() => window.dispatchEvent(new CustomEvent('ditm', { detail: { cmd: 'goto', idx: 1 } })))
  st = await p.evaluate(() => window.WAVES.state())
  ok(JSON.stringify(st) === before, 'a ditm event does not drive the Waves chyron')
  await p.evaluate(() => window.dispatchEvent(new CustomEvent('waves', { detail: { cmd: 'next' } })))
  st = await p.evaluate(() => window.WAVES.state())
  ok(st.idx === 1, 'waves event next')
  await p.evaluate(() => window.WAVES.cmd({ cmd: 'start' }))
  st = await p.evaluate(() => window.WAVES.state())
  ok(st.running && st.idx === 0 && st.visible, 'start')
  await p.evaluate(() => window.WAVES.cmd({ cmd: 'hold' }))
  const held = await p.evaluate(() => window.WAVES.state())
  await p.evaluate(() => window.__adv(10 * 60000))
  await sleep(400)
  st = await p.evaluate(() => window.WAVES.state())
  ok(st.held && st.idx === held.idx && Math.abs(st.elapsedMin - held.elapsedMin) < 0.05, 'hold freezes the clock')
  await p.evaluate(() => window.WAVES.cmd({ cmd: 'resume' }))
  st = await p.evaluate(() => window.WAVES.state())
  ok(!st.held && st.running, 'resume')
  await p.evaluate((t) => window.__adv((t + 1) * 60000), total)
  await sleep(500)
  st = await p.evaluate(() => window.WAVES.state())
  ok(!st.running && !st.visible, 'show ends at the rundown length, not at 60 minutes')
  await p.evaluate(() => window.WAVES.cmd({ cmd: 'guest', name: 'Ada Guest', title: 'Engineer', blurb: 'On the show' }))
  await sleep(400)
  st = await p.evaluate(() => window.WAVES.state())
  const guestText = await p.evaluate(() => document.getElementById('head').textContent)
  ok(st.guest === 'Ada Guest' && guestText === 'Ada Guest', 'guest lower third')
  await p.evaluate(() => window.WAVES.cmd({ cmd: 'caller', name: 'Pat Caller', title: 'Listener', photo: 'http://photos.test/x.jpg' }))
  const caller = await p.evaluate(() => window.WAVES.caller())
  ok(caller && caller.name === 'Pat Caller' && caller.photo === '', 'caller photo must be https')
  await p.close()

  const M = await mock()
  const TOPIC = 'waves-ui-test-topic01'
  p = await open(CHY, '?debug&topic=' + TOPIC + '&ntfy=' + encodeURIComponent(M.base), 1920, 1080)
  await sleep(1200)
  M.push(TOPIC, { k: 'cmd', cmd: 'goto', idx: 1 })
  await sleep(500)
  st = await p.evaluate(() => window.WAVES.state())
  ok(st.idx === 1 && st.visible, 'ntfy goto on the waves topic')
  await p.close()

  const DITM_TOPIC = 'ditm-ros-shouldnotlink1'
  p = await open(STU, '?ctl=' + DITM_TOPIC + '&ntfy=' + encodeURIComponent(M.base), 1180, 820)
  await sleep(400)
  const keys = await p.evaluate(() => Object.keys(localStorage))
  ok(keys.every((k) => !k.startsWith('ditm-')), 'studio does not write ditm- keys: ' + keys.join(','))
  ok(!keys.includes('waves-chyron-topic-v1') || (await p.evaluate(() => localStorage.getItem('waves-chyron-topic-v1'))) !== DITM_TOPIC, 'a ?ctl= link is not stored as the Waves topic')
  await p.click('#ssbtn')
  await sleep(300)
  ok(M.cmds(DITM_TOPIC).length === 0, 'Start with only ?ctl= does not publish to a morning-show topic')
  await p.close()

  p = await open(STU, '?wctl=' + TOPIC + '&ntfy=' + encodeURIComponent(M.base), 1180, 820)
  await sleep(500)
  const linked = await p.evaluate(() => ({ topic: localStorage.getItem('waves-chyron-topic-v1'), url: location.href, keys: Object.keys(localStorage) }))
  ok(linked.topic === TOPIC, 'wctl stored as waves-chyron-topic-v1')
  ok(!/wctl=/.test(linked.url), 'link code removed from the address bar')
  ok(linked.keys.every((k) => !k.startsWith('ditm-')), 'linked studio still has no ditm- keys')
  await p.click('#ssbtn')
  await sleep(400)
  ok(M.cmds(TOPIC).some((c) => c.cmd === 'start'), 'Start publishes start on the Waves topic')
  await p.click('#chhold')
  await sleep(300)
  ok(M.cmds(TOPIC).some((c) => c.cmd === 'hold'), 'Hold publishes hold')
  await p.evaluate(() => { document.querySelector('details.sec').open = true })
  const id = await p.evaluate(() => { const b = document.querySelector('.chysend'); return b && b.getAttribute('data-chyid') })
  ok(/^i-[0-9a-f]{10}$/.test(id || ''), 'story chyron id ' + id)
  if (id && REAL.items[id]) {
    await p.evaluate((i) => document.querySelector('.chysend[data-chyid="' + i + '"]').click(), id)
    await sleep(300)
    const items = M.cmds(TOPIC).filter((c) => c.cmd === 'item')
    ok(items.some((c) => c.id === id && !c.headline), 'story button sends the id and not the words')
  } else {
    ok(false, 'published items json has no id from the studio page')
  }
  await p.click('#mc-guest')
  await sleep(200)
  const dlg = await p.evaluate(() => document.getElementById('g-dlg').open)
  ok(dlg, 'guest dialog opens')
  await p.evaluate(() => { const d = document.getElementById('g-dlg'); if (d.close) d.close() })

  // password unlock: a throwaway seal (low iterations) proves decrypt; the published seal stays opaque
  const seal = await p.evaluate(async () => {
    const password = 'ui-test-password'
    const topic = 'waves-ui-seal-topic1'
    const iter = 100000
    const salt = crypto.getRandomValues(new Uint8Array(16))
    const iv = crypto.getRandomValues(new Uint8Array(12))
    const mat = await crypto.subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveKey'])
    const key = await crypto.subtle.deriveKey({ name: 'PBKDF2', salt, iterations: iter, hash: 'SHA-256' }, mat, { name: 'AES-GCM', length: 256 }, false, ['encrypt'])
    const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(topic)))
    const b64 = (u) => btoa(String.fromCharCode.apply(null, u))
    const blob = { iter, hash: 'SHA-256', salt: b64(salt), iv: b64(iv), ct: b64(ct) }
    const got = await window.wavesAuth.openSeal(blob, password)
    let rejected = false
    try { await window.wavesAuth.openSeal(blob, 'wrong-password') } catch (e) { rejected = true }
    return { got, rejected, id: window.wavesAuth.id, liveIter: (document.body.innerHTML.match(/"iter":(\d+)/) || [])[1] }
  })
  ok(seal.got === 'waves-ui-seal-topic1' && seal.rejected, 'openSeal round-trips a password seal and rejects the wrong password')
  ok(seal.id === 'password' && Number(seal.liveIter) >= 600000, 'published seal uses a high PBKDF2 count (' + seal.liveIter + ')')
  let liveRejected = false
  try {
    await p.evaluate(() => window.wavesAuth.unlock({ password: 'not-the-studio-password' }))
  } catch (e) { liveRejected = true }
  ok(liveRejected, 'the published seal rejects a wrong password')
  await p.evaluate(() => { window.wavesAuth.unlock = async () => 'waves-ui-test-topic01' })
  await p.click('#ch-release')
  await sleep(200)
  await p.click('#ch-take')
  await sleep(200)
  ok(await p.evaluate(() => document.getElementById('auth-dlg').open), 'Take control opens the password dialog')
  await p.type('#auth-pw', 'anything')
  await p.click('#auth-go')
  await sleep(300)
  const took = await p.evaluate(() => ({ topic: localStorage.getItem('waves-chyron-topic-v1'), linked: window.wavesChy.linked(), takeHidden: document.getElementById('ch-take').hidden, relHidden: document.getElementById('ch-release').hidden }))
  ok(took.topic === 'waves-ui-test-topic01' && took.linked && took.takeHidden && !took.relHidden, 'Take control stores the topic from unlock() ' + JSON.stringify(took))
  await p.click('#ch-release')
  await sleep(200)
  const released = await p.evaluate(() => ({ topic: localStorage.getItem('waves-chyron-topic-v1'), linked: window.wavesChy.linked() }))
  ok(released.topic === null && !released.linked, 'Release control forgets the topic')
  const realErr = errs.filter((e) => !/net::ERR_FAILED|ERR_BLOCKED|Failed to load resource/.test(e))
  ok(realErr.length === 0, 'no page errors ' + realErr.join(' | '))
  await p.close()
  M.close()
  await b.close()
  console.log(pass + ' passed, ' + fail + ' failed')
  process.exit(fail ? 1 : 0)
})().catch((e) => { console.error(e); process.exit(1) })
