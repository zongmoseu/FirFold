"""SciPy design, symmetric integer quantization, frequency measurements and RTL rendering."""

from dataclasses import asdict, dataclass
from decimal import Decimal
from functools import lru_cache
from math import ceil, floor, log10
from pathlib import Path
import re
import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Spec:
    rate: int = 48000
    pass_hz: int = 3000
    stop_hz: int = 6000
    attenuation: float = 60.0
    ripple: float = 0.10
    clock: int = 50000000
    sample: int = 16

    def validate(self):
        if not all(
            type(n) is int
            for n in [self.rate, self.pass_hz, self.stop_hz, self.clock, self.sample]
        ):
            raise ValueError("Frequencies and sample width must be integers")
        if (
            not 1000 <= self.rate <= 1000000
            or not 0 < self.pass_hz < self.stop_hz < self.rate / 2
        ):
            raise ValueError("Require 0 < pass < stop < rate/2, sample rate 1 kHz..1 MHz")
        if not 8 <= self.sample <= 24 or not 1000 <= self.clock <= 1000000000:
            raise ValueError("Use 8..24 bit samples and clock 1 kHz..1 GHz")
        if not 20 <= self.attenuation <= 120 or not 0.0001 <= self.ripple <= 3:
            raise ValueError("Use 20..120 dB stop attenuation and 0.0001..3 dB passband ripple")
        return self

    def estimate(self):
        self.validate()
        # Reserve a small margin. The final integer response is measured separately.
        delta = (10 ** (self.ripple / 20) - 1) / (10 ** (self.ripple / 20) + 1)
        db = max(self.attenuation, -20 * log10(delta)) + 4
        n, beta = signal.kaiserord(db, (self.stop_hz - self.pass_hz) / (self.rate / 2))
        return max(3, int(n) | 1), float(beta)


@lru_cache(maxsize=32)
def floating(spec, n):
    if type(n) is not int or not 3 <= n <= 255 or n % 2 != 1:
        raise ValueError("Use an odd tap count in 3..255")
    _, beta = spec.estimate()
    taps = signal.firwin(
        n, (spec.pass_hz + spec.stop_hz) / 2, fs=spec.rate, scale=True, window=("kaiser", beta)
    )
    return tuple(map(float, taps))


def quantize(taps, width):
    """Round symmetric pairs and enforce exact integer DC gain.

    Try the adjacent even center values. For a fixed center, give the remaining
    unit increments to the largest fractional remainders of the half kernel.
    """
    if type(width) is not int or not 8 <= width <= 18:
        raise ValueError("Use 8..18 coefficient bits")
    n = len(taps)
    if n < 3 or n % 2 == 0 or not np.allclose(taps, taps[::-1], atol=1e-12, rtol=0):
        raise ValueError("An odd symmetric kernel is required")
    scale = 1 << (width - 1)
    target = [float(v) * scale for v in taps]
    m = n // 2
    base = [floor(x) for x in target[:m]]
    order = sorted(range(m), key=lambda i: (-(target[i] - base[i]), i))
    options = []
    low = floor(target[m] / 2) * 2
    for center in (low, low + 2):
        if not -scale <= center < scale:
            continue
        steps = (scale - center) // 2 - sum(base)
        if not 0 <= steps <= m:
            continue
        half = base.copy()
        for i in order[:steps]:
            half[i] += 1
        if not all(-scale <= v < scale for v in half):
            continue
        quant = tuple([*half, center, *reversed(half)])
        cost = sum((x - y) ** 2 for x, y in zip(quant, target))
        options.append((cost, quant))
    if not options:
        raise ValueError("No representable unity-gain kernel for this setting")
    return min(options)[1]


def measure(spec, q, width):
    coeff = np.array(q, dtype=np.float64) / (1 << (width - 1))
    # FFT grid plus exact pass/stop edges and Nyquist.
    freq, response = signal.freqz(coeff, worN=32769, fs=spec.rate, include_nyquist=True)
    _, edges = signal.freqz(coeff, worN=[spec.pass_hz, spec.stop_hz, spec.rate / 2], fs=spec.rate)
    pb = np.append(abs(response[freq <= spec.pass_hz]), abs(edges[0]))
    sb = np.append(abs(response[freq >= spec.stop_hz]), abs(edges[1:]))
    stop = -20 * log10(max(float(max(sb)), 1e-30))
    ripple = 20 * log10(float(max(pb)) / max(float(min(pb)), 1e-30))
    return {
        "ripple_db": round(ripple, 8),
        "stop_db": round(stop, 8),
        "response_ok": bool(stop >= spec.attenuation and ripple <= spec.ripple),
    }


def layout(q, sample, width):
    n = len(q)
    pairs = (n + 1) // 2
    # Max magnitude including rounding bias. Every partial sum is also bounded.
    maximum = sum(abs(x) for x in q) * (1 << (sample - 1)) + (1 << (width - 2))
    acc = max(sample + width + 1, maximum.bit_length() + 1)
    return {
        "taps": n,
        "pairs": pairs,
        "address_bits": (n - 1).bit_length(),
        "depth": 1 << (n - 1).bit_length(),
        "product_bits": sample + 1 + width,
        "accumulator_bits": acc,
        "max_biased_magnitude": maximum,
        "latency": pairs + 4,
        "initiation_interval": pairs + 5,
        "group_delay": (n - 1) // 2,
    }


def evaluate(spec, n, width):
    fl = floating(spec, n)
    q = quantize(fl, width)
    sizes = layout(q, spec.sample, width)
    metrics = measure(spec, q, width)
    budget = spec.clock >= spec.rate * sizes["initiation_interval"]
    return {
        "format": "firfold/1",
        "spec": asdict(spec),
        "coeff_bits": width,
        "fractional_bits": width - 1,
        "coefficients": q,
        "floating": fl,
        "layout": sizes,
        "metrics": metrics,
        "rate_ok": budget,
        "meets_target": metrics["response_ok"] and budget,
        "dc_sum": sum(q),
    }


def choose(spec, taps=None, width=None):
    """Return the first passing setting searched, prioritizing fewer taps then lower precision."""
    estimate, _ = spec.estimate()
    if taps is not None and width is not None:
        return evaluate(spec, taps, width)
    if taps is None:
        if estimate > 255:
            raise ValueError(
                f"Estimated {estimate} taps exceeds 255. Widen the transition or choose an explicit odd tap count."
            )
        taps_to_try = range(estimate, min(estimate + 24, 255) + 1, 2)
    else:
        taps_to_try = [taps]
    for n in taps_to_try:
        for bits in range(8, 19) if width is None else [width]:
            result = evaluate(spec, n, bits)
            if result["meets_target"]:
                return result
    raise ValueError(
        "No passing design in the search range. Select both --taps and --coeff for a measured non-passing candidate."
    )


def rtl(d):
    sizes = d["layout"]
    width = d["coeff_bits"]
    spec = d["spec"]
    rom = []
    for i, value in enumerate(d["coefficients"][: sizes["pairs"]]):
        word = value & ((1 << width) - 1)
        rom.append(f"        kernel[{i}] = {width}'sh{word:0{ceil(width / 4)}x};")
    fields = {
        "TAPS": sizes["taps"],
        "RATE": spec["rate"],
        "PASS": spec["pass_hz"],
        "STOP": spec["stop_hz"],
        "FRAC": width - 1,
        "SAMPLE": spec["sample"],
        "SM": spec["sample"] - 1,
        "COEFF": width,
        "ADDR": sizes["address_bits"],
        "ACC": sizes["accumulator_bits"],
        "ROM": "\n".join(rom),
    }
    return re.sub(
        r"@([A-Z]+)@",
        lambda m: str(fields[m[1]]),
        (ROOT / "rtl.v.in").read_text(encoding="ascii"),
    )


def coeff_csv(d):
    scale = 1 << d["fractional_bits"]
    lines = ["tap,integer,coefficient"]
    for i, k in enumerate(d["coefficients"]):
        # Fractions with power-of-two denominators have exact terminating decimals.
        lines.append(f"{i},{k},{Decimal(k) / Decimal(scale):f}")
    return "\n".join(lines) + "\n"
