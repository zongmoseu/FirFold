'use strict'
const $ = (id) => document.getElementById(id)
const set = (id, t) => ($(id).textContent = t)
const el = (tag, text = '', cls = '') => {
  const e = document.createElement(tag)
  e.textContent = text
  e.className = cls
  return e
}
const color = {
  green: '#88e5b8',
  blue: '#90b6ff',
  gold: '#ffc28c',
  grid: '#334149',
  text: '#a9bac6',
}
const data = JSON.parse($('fixtures').textContent)
const F = FirFold
const audioBytes = Uint8Array.from(atob(data.input), (c) => c.charCodeAt(0))
const original = new Int16Array(audioBytes.length / 2)
const view = new DataView(audioBytes.buffer)
for (let i = 0; i < original.length; i++) original[i] = view.getInt16(2 * i, true)
let preset,
  choice,
  option,
  spec,
  sample,
  layout,
  filtered,
  clipCount,
  frame,
  mouse = null,
  audio,
  player,
  pending = 0
const db = (x) => x.toFixed(2) + ' dB'
const frequency = (x) => (x >= 1000 ? Number((x / 1000).toFixed(3)) + ' kHz' : x + ' Hz')
function line(label, text) {
  const row = el('div', label, 'limit')
  row.append(el('span', text))
  return row
}
function kpi(label, value, unit = '', color = '') {
  const box = el('div', label, 'kpi'),
    n = el('b', value, color)
  n.append(el('small', unit))
  box.append(n)
  return box
}
function select(id, name, value) {
  const o = el('option', name)
  o.value = value
  $(id).append(o)
}
function save(filename, value, type = 'text/plain') {
  const a = el('a')
  a.download = filename
  a.href = URL.createObjectURL(new Blob([value], { type }))
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}
function prepare(id) {
  const c = $(id),
    w = c.clientWidth,
    h = c.clientHeight,
    s = Math.min(3, devicePixelRatio || 1)
  c.width = Math.round(w * s)
  c.height = Math.round(h * s)
  const g = c.getContext('2d')
  g.scale(s, s)
  return { g, w, h }
}
function graph() {
  const { g, w, h } = prepare('response')
  const l = 41,
    r = w - 11,
    t = 20,
    b = h - 25,
    nyq = spec.rate / 2
  const bottom = Math.max(100, Math.ceil((spec.attenuation + 28) / 20) * 20)
  const x = (f) => l + (f / nyq) * (r - l),
    y = (d) => t - (d / bottom) * (b - t)
  g.fillStyle = '#81e1b209'
  g.fillRect(l, t, x(spec.pass_hz) - l, b - t)
  g.fillStyle = '#ffb86a07'
  g.fillRect(x(spec.stop_hz), y(-spec.attenuation), r - x(spec.stop_hz), b - y(-spec.attenuation))
  g.strokeStyle = color.grid
  g.fillStyle = color.text
  g.lineWidth = 1
  g.textAlign = 'right'
  g.font = '11px Consolas, monospace'
  for (let d = 0; d <= bottom; d += 20) {
    g.fillText(String(-d), l - 8, y(-d) + 4)
    g.beginPath()
    g.moveTo(l, y(-d))
    g.lineTo(r, y(-d))
    g.stroke()
  }
  const ticks = w < 500 ? 4 : 8
  for (let i = 0; i <= ticks; i++) {
    const f = (i * nyq) / ticks
    g.textAlign = i === ticks ? 'right' : 'center'
    g.fillText(Number((f / 1000).toFixed(2)) + (i === ticks ? 'kHz' : ''), x(f), b + 17)
    g.beginPath()
    g.moveTo(x(f), t)
    g.lineTo(x(f), b)
    g.stroke()
  }
  g.fillText('dB', l - 8, 10)
  g.fillStyle = color.gold
  g.strokeStyle = color.gold
  g.setLineDash([4, 5])
  g.beginPath()
  g.moveTo(x(spec.pass_hz), t)
  g.lineTo(x(spec.pass_hz), b)
  g.moveTo(x(spec.stop_hz), t)
  g.lineTo(x(spec.stop_hz), b)
  g.moveTo(x(spec.stop_hz), y(-spec.attenuation))
  g.lineTo(r, y(-spec.attenuation))
  g.stroke()
  g.setLineDash([])
  g.textAlign = 'right'
  g.fillText('−' + spec.attenuation + ' dB', r - 4, y(-spec.attenuation) - 6)
  g.save()
  g.beginPath()
  g.rect(l, t - 5, r - l, b - t + 5)
  g.clip()
  const steps = Math.max(1100, Math.ceil(w * 1.7))
  for (const [co, scale, stroke, width] of [
    [choice.floating, 1, color.blue, 1.3],
    [option.q, 2 ** (option.width - 1), color.green, 1.8],
  ]) {
    g.strokeStyle = stroke
    g.lineWidth = width
    g.beginPath()
    for (let i = 0; i <= steps; i++) {
      const f = (i / steps) * nyq
      const v = F.response(co, f, spec.rate, scale)
      if (!i) g.moveTo(x(f), y(v))
      else g.lineTo(x(f), y(v))
    }
    g.stroke()
  }
  g.restore()
  if (mouse !== null) {
    const px = Math.max(l, Math.min(r, mouse)),
      f = (nyq * (px - l)) / (r - l)
    const v = F.response(option.q, f, spec.rate, 2 ** (option.width - 1)),
      fl = F.response(choice.floating, f, spec.rate)
    g.strokeStyle = '#d5e1e9'
    g.lineWidth = 1
    g.beginPath()
    g.moveTo(px, t)
    g.lineTo(px, b)
    g.stroke()
    g.fillStyle = color.green
    g.beginPath()
    g.arc(px, Math.min(b, y(v)), 4, 0, Math.PI * 2)
    g.fill()
    set('tip', Math.round(f) + ' Hz\n定点  ' + db(v) + '\n浮点  ' + db(fl))
    $('tip').hidden = false
    $('tip').style.left = Math.max(0, Math.min(w - 148, px + 12)) + 'px'
    $('tip').style.top = '26px'
  } else $('tip').hidden = true
}
function wave() {
  const { g, w, h } = prepare('wave')
  for (const [index, signal] of [original, filtered].entries()) {
    const center = ((index + 0.5) * h) / 2
    g.fillStyle = index ? color.green : color.blue
    for (let col = 0; col < w; col++) {
      const lo = Math.floor((signal.length * col) / w),
        end = Math.min(signal.length, Math.max(lo + 1, Math.floor((signal.length * (col + 1)) / w)))
      let peak = 0
      for (let i = lo; i < end; i++) peak = Math.max(peak, Math.abs(signal[i]))
      const height = (h * 0.45 * peak) / 32768
      g.fillRect(col, center - height / 2, 1, Math.max(1, height))
    }
  }
}
function impulse() {
  if (!document.querySelector('.kernel').open) return
  const { g, w, h } = prepare('impulse')
  const q = F.expand(option.q),
    peak = Math.max(1, ...q.map(Math.abs))
  g.fillStyle = color.grid
  g.fillRect(0, h * 0.6, w, 1)
  q.forEach((v, i) => {
    g.fillStyle = v >= 0 ? color.green : color.gold
    const width = w / q.length
    g.fillRect(width * i, h * 0.6, Math.max(1, width * 0.7), (-v / peak) * h * 0.57)
  })
}
function repaint() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    graph()
    wave()
    impulse()
  })
}
function stopAudio() {
  pending++
  if (player) {
    player.onended = null
    player.stop()
    player = null
  }
  for (const id of ['dry', 'wet']) $(id).classList.remove('playing')
}
async function play(id) {
  stopAudio()
  const token = pending
  try {
    if (spec.rate < 8000 || spec.rate > 96000) throw Error('此采样率请直接导出 WAV。')
    if (!audio) audio = new AudioContext()
    await audio.resume()
    if (token !== pending) return
    const pcm = id === 'dry' ? original : filtered
    const buffer = audio.createBuffer(1, pcm.length, spec.rate)
    const dest = buffer.getChannelData(0)
    for (let i = 0; i < pcm.length; i++) {
      const ramp = Math.min(1, i / (spec.rate * 0.008), (pcm.length - 1 - i) / (spec.rate * 0.008))
      dest[i] = ((0.55 * pcm[i]) / 32768) * ramp
    }
    player = audio.createBufferSource()
    player.buffer = buffer
    player.loop = true
    player.connect(audio.destination)
    player.onended = () => {
      if (token === pending) {
        $(id).classList.remove('playing')
        player = null
      }
    }
    $(id).classList.add('playing')
    player.start()
    player.stop(audio.currentTime + 2)
  } catch (err) {
    set('note', '播放不可用 · ' + err.message)
  }
}
function processAudio() {
  const k = 2 ** (sample - 16)
  const x = Int32Array.from(original, (v) => Math.floor(v * k))
  const { y, clip } = F.filter(x, option, sample)
  filtered = Int16Array.from(y, (v) => Math.min(32767, Math.max(-32768, Math.round(v / k))))
  clipCount = clip.reduce((a, b) => a + b, 0)
  set('note', '试听循环 2 秒 · ' + clipCount + ' 个样本削顶')
}
function drawSweep() {
  const chosen = choice.options
  const height = Math.max(1, ...chosen.map((item) => item.stop_db))
  $('sweep').replaceChildren()
  for (const o of chosen) {
    const button = el(
      'button',
      '',
      '' + (o.response_ok ? 'met ' : '') + (o === option ? 'active' : ''),
    )
    const bar = el('i')
    bar.style.height = Math.max(3, Math.min(96, (o.stop_db / height) * 96)) + 'px'
    button.title = o.width + ' bit · ' + db(o.stop_db) + ' · 波动 ' + o.ripple_db.toFixed(4) + ' dB'
    button.setAttribute('aria-pressed', String(o === option))
    button.setAttribute('aria-label', button.title)
    button.append(bar, el('span', o.width))
    button.onclick = () => {
      $('width').value = o.width
      refresh()
    }
    $('sweep').append(button)
  }
  const first = chosen.find((o) => o.response_ok)
  set(
    'sweepNote',
    first
      ? '此长度下，' + first.width + ' 位是扫描中首个满足频响的选项。'
      : '此长度下没有达标位宽，可尝试增加抽头数。',
  )
}
function refresh() {
  stopAudio()
  sample = Number($('sample').value)
  choice = preset.choices.find((c) => c.taps === Number($('length').value))
  option = choice.options.find((o) => o.width === Number($('width').value))
  layout = F.layout(option, sample)
  const rateOK = spec.clock >= layout.interval * spec.rate,
    met = rateOK && option.response_ok
  set('verdict', met ? '✓ 频响和吞吐预算达标' : !rateOK ? '吞吐预算不足' : '频率响应未达标')
  $('verdict').className = met ? '' : 'warn'
  set('widthValue', option.width + ' bit')
  set('order', layout.n - 1 + ' 阶')
  set('edges', frequency(spec.pass_hz) + ' → ' + frequency(spec.stop_hz))
  set('meta', frequency(spec.rate) + ' PCM   /   ' + spec.clock / 1e6 + ' MHz CLOCK')
  $('target').replaceChildren(
    line('通带波动', '≤ ' + spec.ripple + ' dB'),
    line('阻带衰减', '≥ ' + spec.attenuation + ' dB'),
    line('小数位', option.width - 1 + ' bit'),
  )
  $('meters').replaceChildren(
    kpi(
      '通带波动',
      option.ripple_db.toFixed(4),
      'dB',
      option.ripple_db <= spec.ripple ? 'green' : 'amber',
    ),
    kpi(
      '阻带衰减',
      option.stop_db.toFixed(2),
      'dB',
      option.stop_db >= spec.attenuation ? 'green' : 'amber',
    ),
    kpi('群延迟', (((layout.pairs - 1) / spec.rate) * 1000).toFixed(3), 'ms'),
    kpi('接收间隔', layout.interval, '周期', rateOK ? '' : 'amber'),
  )
  $('costGrid').replaceChildren(
    kpi('乘法 / 样本', layout.pairs, '次'),
    kpi('累加器', layout.acc, 'bit'),
    kpi('循环缓冲区', layout.depth + ' × ' + sample, 'bit'),
    kpi('结果有效', layout.latency, '周期后'),
  )
  $('flow').replaceChildren()
  for (let i = 0; i < layout.interval; i++)
    $('flow').append(el('i', '', i >= layout.pairs ? 'extra' : ''))
  set(
    'rate',
    layout.pairs +
      ' 对称项 + 5 周期 · 无反压时上限 ' +
      (spec.clock / layout.interval / 1000).toFixed(1) +
      ' kS/s',
  )
  const coeff = F.expand(option.q)
  set(
    'dc',
    '整数和 ' +
      coeff.reduce((a, b) => a + b, 0) +
      ' / ' +
      2 ** (option.width - 1) +
      ' · 直流增益 1',
  )
  set('q', coeff.join('  '))
  set(
    'command',
    'python -m firfold design --rate ' +
      spec.rate +
      ' --pass-hz ' +
      spec.pass_hz +
      ' --stop-hz ' +
      spec.stop_hz +
      ' --attenuation ' +
      spec.attenuation +
      ' --ripple ' +
      spec.ripple +
      ' --clock ' +
      spec.clock +
      ' --sample ' +
      sample +
      ' --taps ' +
      choice.taps +
      ' --coeff ' +
      option.width +
      ' --verify --out my_filter',
  )
  drawSweep()
  processAudio()
  repaint()
}
function change() {
  preset = data.groups[Number($('preset').value)]
  spec = preset.spec
  $('length').replaceChildren()
  for (const group of preset.choices)
    select(
      'length',
      group.taps + ' taps' + (group.taps === preset.initial ? ' · 默认' : ''),
      group.taps,
    )
  $('length').value = preset.initial
  $('width').value = preset.width
  $('sample').value = spec.sample
  refresh()
}
$('dry').onclick = () => play('dry')
$('wet').onclick = () => play('wet')
$('stop').onclick = stopAudio
$('audioFile').onclick = () => save('filtered.wav', F.wav(filtered, spec.rate), 'audio/wav')
$('rtl').onclick = $('rtl2').onclick = () =>
  save('firfold.v', F.rtl(data.rtl, option, sample, spec))
$('csv').onclick = () => save('coefficients.csv', F.csv(option), 'text/csv')
$('tb').onclick = () => save('tb_fir.sv', F.tb(data.tb, option, sample))
$('vectors').onclick = () => save('vectors.txt', F.vectors(option, sample))
$('explain').onclick = () => $('how').showModal()
$('files').onclick = () => $('kit').showModal()
$('preset').onchange = change
$('sample').onchange = $('length').onchange = $('width').oninput = refresh
$('reset').onclick = () => {
  $('preset').value = '0'
  change()
}
$('response').onpointermove = (e) => {
  mouse = e.offsetX
  repaint()
}
$('response').onpointerleave = () => {
  mouse = null
  repaint()
}
document.querySelector('.kernel').ontoggle = impulse
window.addEventListener('resize', repaint)
set('clip', data.clip)
data.groups.forEach((g, i) => select('preset', g.name, i))
for (let i = 8; i <= 24; i++) select('sample', i + ' bit', i)
change()
