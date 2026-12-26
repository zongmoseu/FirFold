// Numeric routines used for inspection and export. All coefficient banks originate in SciPy.
'use strict'
const FirFold = (() => {
  function expand(half) {
    return [...half, ...half.slice(0, -1).reverse()]
  }
  function layout(option, sample) {
    const pairs = option.q.length,
      n = 2 * pairs - 1
    const maximum =
      expand(option.q).reduce((s, x) => s + Math.abs(x), 0) * 2 ** (sample - 1) +
      2 ** (option.width - 2)
    const addr = (n - 1).toString(2).length
    const acc = Math.max(sample + option.width + 1, maximum.toString(2).length + 1)
    return { pairs, n, depth: 2 ** addr, addr, acc, latency: pairs + 4, interval: pairs + 5 }
  }
  function rtl(template, option, sample, spec) {
    const d = layout(option, sample)
    const w = option.width
    const lines = option.q.map((v, i) => {
      const hex = (v & (2 ** w - 1)).toString(16).padStart(Math.ceil(w / 4), '0')
      return '        kernel[' + i + '] = ' + w + "'sh" + hex + ';'
    })
    const fields = {
      TAPS: d.n,
      RATE: spec.rate,
      PASS: spec.pass_hz,
      STOP: spec.stop_hz,
      FRAC: w - 1,
      SAMPLE: sample,
      SM: sample - 1,
      COEFF: w,
      ADDR: d.addr,
      ACC: d.acc,
      ROM: lines.join('\n'),
    }
    return template.replace(/@([A-Z]+)@/g, (_, key) => fields[key])
  }
  function tb(template, option, sample) {
    return template.replace('@SAMPLE@', sample).replace('@II@', layout(option, sample).interval)
  }
  function csv(option) {
    const scale = 2 ** (option.width - 1)
    return [
      'tap,integer,coefficient',
      ...expand(option.q).map((k, i) => [i, k, k / scale].join(',')),
      '',
    ].join('\n')
  }
  function response(half, freq, rate, scale = 1) {
    const m = half.length - 1
    let value = half[m]
    const f = (2 * Math.PI * freq) / rate
    for (let i = 0; i < m; i++) value += 2 * half[i] * Math.cos((m - i) * f)
    return 20 * Math.log10(Math.max(1e-15, Math.abs(value / scale)))
  }
  function filter(x, option, sample) {
    // Max sum is bounded by 255 * 2^23 * 2^17, within JS exact integers.
    const q = expand(option.q)
    const scale = 2 ** (option.width - 1),
      bound = 2 ** (sample - 1)
    const y = new Int32Array(x.length),
      clip = new Uint8Array(x.length)
    for (let i = 0; i < x.length; i++) {
      let acc = 0
      for (let k = 0; k < q.length && k <= i; k++) acc += q[k] * x[i - k]
      const output = Math.sign(acc) * Math.floor((Math.abs(acc) + scale / 2) / scale)
      clip[i] = Number(output < -bound || output >= bound)
      y[i] = Math.min(bound - 1, Math.max(-bound, output))
    }
    return { y, clip }
  }
  function vectors(o, s) {
    const n = 2 * o.q.length - 1,
      lo = -(2 ** (s - 1)),
      hi = -lo - 1
    const zeros = Array(n).fill(0)
    const x = [0, hi, ...zeros, lo, ...zeros, ...Array(n + 3).fill(hi), ...Array(n + 3).fill(lo)]
    for (let i = 0; i < n; i++) x.push(lo, hi)
    for (const sign of [1, -1]) x.push(...expand(o.q).map((k) => (sign * k >= 0 ? hi : lo)))
    let state = 0x7d3211
    for (let i = 0; i < 1500; i++) {
      state ^= state << 13
      state ^= state >>> 17
      state ^= state << 5
      x.push((state & (2 ** s - 1)) + lo)
    }
    x.push(...zeros)
    const { y, clip } = filter(x, o, s)
    return x.map((v, i) => v + ' ' + y[i] + ' ' + clip[i] + '\n').join('')
  }
  function wav(pcm, rate) {
    const buffer = new ArrayBuffer(44 + pcm.length * 2)
    const v = new DataView(buffer)
    const chars = (i, t) => {
      for (let k = 0; k < t.length; k++) v.setUint8(i + k, t.charCodeAt(k))
    }
    chars(0, 'RIFF')
    v.setUint32(4, buffer.byteLength - 8, true)
    chars(8, 'WAVEfmt ')
    v.setUint32(16, 16, true)
    v.setUint16(20, 1, true)
    v.setUint16(22, 1, true)
    v.setUint32(24, rate, true)
    v.setUint32(28, 2 * rate, true)
    v.setUint16(32, 2, true)
    v.setUint16(34, 16, true)
    chars(36, 'data')
    v.setUint32(40, 2 * pcm.length, true)
    for (let i = 0; i < pcm.length; i++) v.setInt16(44 + 2 * i, pcm[i], true)
    return buffer
  }
  return { layout, rtl, csv, tb, vectors, response, filter, wav, expand }
})()
if (typeof module !== 'undefined' && module.exports) module.exports = FirFold
