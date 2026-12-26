"""Design, integer and hardware regressions. Hardware tests use Icarus in temporary directories."""

from dataclasses import asdict
from fractions import Fraction
from pathlib import Path
import json
import shutil
from tempfile import TemporaryDirectory
import unittest
import wave
import numpy as np
from scipy import signal
from firfold.design import Spec, choose, evaluate, quantize, floating, layout, rtl, coeff_csv
from firfold.artifacts import simulate, write_design
from firfold.model import process, round_sat, stimulus, vectors, bench

ROOT = Path(__file__).resolve().parents[1]
TOOLS = bool(shutil.which("iverilog") and shutil.which("vvp"))


class Tests(unittest.TestCase):
    def test_default(self):
        d = choose(Spec())
        self.assertEqual((d["layout"]["taps"], d["coeff_bits"]), (65, 14))
        self.assertTrue(d["meets_target"])
        self.assertLess(d["metrics"]["ripple_db"], 0.012)
        self.assertGreater(d["metrics"]["stop_db"], 60.3)
        self.assertEqual(d["layout"]["latency"], 37)
        self.assertEqual(d["layout"]["initiation_interval"], 38)
        self.assertEqual(d["layout"]["group_delay"], 32)
        self.assertEqual(asdict(Spec()), d["spec"])

    def test_example_artifacts(self):
        root = ROOT / "example"
        d = choose(Spec())
        for name, data in [
            ("firfold.v", rtl(d)),
            ("coefficients.csv", coeff_csv(d)),
            ("tb_fir.sv", bench(d)),
            ("vectors.txt", vectors(d, stimulus(d))),
        ]:
            self.assertEqual((root / name).read_text(), data)
        obj = json.loads((root / "design.json").read_bytes())
        self.assertEqual(list(d["coefficients"]), obj["coefficients"])

    def test_invalid(self):
        for args in [
            dict(rate=0),
            dict(pass_hz=7000),
            dict(stop_hz=24000),
            dict(ripple=0),
            dict(attenuation=float("nan")),
            dict(sample=25),
            dict(clock=500),
        ]:
            with self.assertRaises(ValueError):
                choose(Spec(**args))
        for n, c in [(62, 16), (257, 18), (1, 9), (33, 19), (33, 7)]:
            self.assertRaises(ValueError, evaluate, Spec(), n, c)
        self.assertRaises(ValueError, choose, Spec(pass_hz=5999))
        self.assertRaises(ValueError, quantize, [0.2, 0.3, 0.5], 12)
        self.assertRaises(ValueError, process, choose(Spec()), [32768])
        self.assertRaises(ValueError, process, choose(Spec()), [0.5])

    def test_exact_dc_across_odd_lengths(self):
        for n in range(3, 256, 2):
            h = floating(Spec(), n)
            for bits in [8, 9, 12, 16, 18]:
                q = quantize(h, bits)
                gain = 1 << (bits - 1)
                self.assertEqual(q, q[::-1])
                self.assertEqual(sum(q), gain)
                self.assertLess(max(q), gain)
                self.assertGreaterEqual(min(q), -gain)
                size = layout(q, 24, bits)
                self.assertGreater(
                    1 << (size["accumulator_bits"] - 1), size["max_biased_magnitude"]
                )
                self.assertLessEqual(n, size["depth"])

    def test_dc_constants(self):
        d = choose(Spec())
        for value in [32767, -32768, 0, 1, -1, 2711]:
            y, flag = process(d, [value] * 150)
            self.assertTrue(all(y[64:] == value))
            self.assertFalse(any(flag[64:]))

    def test_round_half_ties_and_clip(self):
        # Include the first out-of-range positive integer, which must clip to +32767.
        grid = np.array(
            [-65539, -65537, -65536, -5, -3, -2, -1, 0, 1, 2, 3, 5, 65534, 65535, 65536],
            dtype=np.int64,
        )
        y, flag = round_sat(grid, 1, 16)
        self.assertEqual(
            y.tolist(),
            [-32768, -32768, -32768, -3, -2, -1, -1, 0, 1, 1, 2, 3, 32767, 32767, 32767],
        )
        self.assertEqual(np.flatnonzero(flag).tolist(), [0, 1, 13, 14])

    def test_unfolded_fraction_oracle(self):
        for s, c, n in [(8, 8, 9), (16, 14, 65), (24, 18, 127)]:
            d = evaluate(Spec(sample=s), n, c)
            x = stimulus(d, 50)
            y, flag = process(d, x)
            q = d["coefficients"]
            for i in range(0, len(x), 5):
                value = Fraction(
                    sum(v * x[i - j] for j, v in enumerate(q) if j <= i), 1 << (c - 1)
                )
                nearest = int(abs(value) + Fraction(1, 2)) * (-1 if value < 0 else 1)
                bound = 1 << (s - 1)
                self.assertEqual(y[i], max(-bound, min(bound - 1, nearest)))
                self.assertEqual(flag[i], not -bound <= nearest < bound)

    def test_nonpassing_targets(self):
        fast = Spec(clock=1_000_000)
        bad = evaluate(fast, 65, 16)
        self.assertFalse(bad["rate_ok"])
        self.assertTrue(bad["metrics"]["response_ok"])
        self.assertFalse(bad["meets_target"])
        self.assertFalse(evaluate(Spec(), 31, 16)["metrics"]["response_ok"])
        self.assertRaises(ValueError, choose, fast, taps=65)
        self.assertEqual(choose(Spec(), taps=65, width=8)["coeff_bits"], 8)

    def test_response_independent_dense_grid(self):
        d = choose(Spec())
        f, h = signal.freqz(
            np.array(d["coefficients"]) / 8192, worN=262145, fs=48000, include_nyquist=True
        )
        mag = 20 * np.log10(np.maximum(abs(h), 1e-14))
        self.assertLess(np.ptp(mag[f <= 3000]), 0.1)
        self.assertLess(max(mag[f >= 6000]), -60)

    def test_synthlab_audio(self):
        source = ROOT / "evidence/synthlab"

        def pcm(name):
            with wave.open(str(source / name), "rb") as f:
                self.assertEqual(
                    (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()),
                    (1, 2, 48000, 24000),
                )
                return np.frombuffer(f.readframes(24000), dtype="<i2")

        x = pcm("dry.wav")
        y = pcm("filtered.wav")
        want, clip = process(choose(Spec()), x)
        self.assertTrue(np.array_equal(want, y))
        self.assertEqual(
            clip.sum(), json.loads((source / "summary.json").read_bytes())["clipped"]
        )
        self.assertFalse(np.array_equal(x, y))


@unittest.skipUnless(TOOLS, "requires iverilog and vvp")
class Hardware(unittest.TestCase):
    def test_example(self):
        result, observed = simulate(ROOT / "example", capture=True)
        self.assertIn("samples=2226", result)
        want = [
            int(s.split()[1]) for s in (ROOT / "example/vectors.txt").read_text().splitlines()
        ]
        self.assertEqual(observed, want)

    def test_corrupt_expectation_is_rejected(self):
        with TemporaryDirectory() as work:
            dest = Path(work) / "dut"
            write_design(dest, choose(Spec()))
            path = dest / "vectors.txt"
            lines = path.read_text().splitlines()
            lines[0] = "0 32767 0"
            path.write_text("\n".join(lines) + "\n")
            with self.assertRaisesRegex(RuntimeError, "sample 0"):
                simulate(dest)

    def test_reset_and_backpressure_at_extremes(self):
        for n, c, s in [(3, 8, 8), (31, 12, 20), (255, 18, 24)]:
            with self.subTest(n=n), TemporaryDirectory() as work:
                d = evaluate(Spec(sample=s), n, c)
                x = stimulus(d, n_random=300)
                dest = Path(work) / "test"
                write_design(dest, d, x=x)
                line, observed = simulate(dest, capture=True)
                self.assertIn("stalls=", line)
                self.assertEqual(observed, process(d, x)[0].tolist())


if __name__ == "__main__":
    unittest.main()
