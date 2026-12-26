"""Direct, unfolded integer reference; no circular-buffer addressing or multiplier schedule."""

from pathlib import Path
import random
import numpy as np


def round_sat(acc, frac, sample):
    magnitude = (np.abs(acc) + (1 << (frac - 1))) >> frac
    signed = np.where(acc < 0, -magnitude, magnitude)
    limit = 1 << (sample - 1)
    clipped = (signed < -limit) | (signed >= limit)
    return np.clip(signed, -limit, limit - 1), clipped


def process(d, values):
    x = np.asarray(values)
    width = d["spec"]["sample"]
    maximum = 1 << (width - 1)
    if (
        x.ndim != 1
        or x.dtype.kind not in ("i", "u")
        or not len(x)
        or int(min(x)) < -maximum
        or int(max(x)) >= maximum
    ):
        raise ValueError("Supply nonempty 1-D integer PCM in the selected signed range")
    y = np.convolve(
        x.astype(np.int64), np.asarray(d["coefficients"], dtype=np.int64), mode="full"
    )
    return round_sat(y[: len(x)], d["fractional_bits"], width)


def stimulus(d, n_random=1500, seed=7741):
    if not 0 <= n_random <= 60000:
        raise ValueError("Use 0..60000 random samples")
    rng = random.Random(seed)
    n = d["layout"]["taps"]
    s = d["spec"]["sample"]
    hi = (1 << (s - 1)) - 1
    lo = -(1 << (s - 1))
    samples = [0, hi] + [0] * n + [lo] + [0] * n
    samples.extend([hi] * (n + 3) + [lo] * (n + 3) + [lo, hi] * n)
    # Reach both sides of the L1 bound when the kernel contains negative lobes.
    for sign in (1, -1):
        samples.extend(hi if sign * k >= 0 else lo for k in reversed(d["coefficients"]))
    # Excite half-way cases wherever the amplitude fits the signed interface.
    half = 1 << (d["fractional_bits"] - 1)
    if half <= hi:
        samples.extend([half] + [0] * n + [-half] + [0] * n)
    samples.extend(rng.randrange(lo, hi + 1) for _ in range(n_random))
    samples.extend([0] * n)
    return samples


def vectors(d, x):
    if not 1 <= len(x) <= 65536:
        raise ValueError("Use 1..65536 samples")
    y, clip = process(d, x)
    return "".join(f"{int(a)} {int(b)} {int(c)}\n" for a, b, c in zip(x, y, clip))


def bench(d):
    text = (Path(__file__).parent / "tb.sv.in").read_text(encoding="ascii")
    return text.replace("@SAMPLE@", str(d["spec"]["sample"])).replace(
        "@II@", str(d["layout"]["initiation_interval"])
    )
