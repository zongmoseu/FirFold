"""Embed SciPy coefficient sweeps and waveform fixtures in a portable HTML workbench."""

import base64
import json
import wave
import numpy as np
from .design import Spec, evaluate, choose, ROOT


def bank(design, name):
    spec = Spec(**design["spec"])
    n = design["layout"]["taps"]
    lengths = sorted(
        {max(3, ((n * 2 // 3) | 1)), max(3, n - 8), n, min(255, n + 12), min(255, n * 3 // 2 | 1)}
    )
    choices = []
    for count in lengths:
        variants = []
        for width in range(8, 19):
            candidate = evaluate(spec, count, width)
            variants.append(
                {
                    "width": width,
                    "q": candidate["coefficients"][: (count + 1) // 2],
                    **candidate["metrics"],
                }
            )
        choices.append(
            {
                "taps": count,
                "floating": candidate["floating"][: (count + 1) // 2],
                "options": variants,
            }
        )
    return {
        "name": name,
        "spec": design["spec"],
        "initial": n,
        "width": design["coeff_bits"],
        "choices": choices,
    }


def audio(spec, path=None):
    if path is None:
        # Half a second of two test tones, one in the passband and one in the stopband.
        t = np.arange(spec.rate // 2) / spec.rate
        a = 0.67 * spec.pass_hz
        b = spec.stop_hz + 0.39 * (spec.rate / 2 - spec.stop_hz)
        x = np.rint(7500 * (np.sin(2 * np.pi * a * t) + np.sin(2 * np.pi * b * t))).astype("<i2")
        raw = x.tobytes()
    else:
        with wave.open(str(path), "rb") as f:
            if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (spec.rate, 1, 2):
                raise ValueError("Expected 16-bit mono input at the kernel sample rate")
            raw = f.readframes(f.getnframes())
    return base64.b64encode(raw).decode("ascii")


def render(design=None):
    def read(file):
        return (ROOT / file).read_text(encoding="utf8")

    if design is None:
        presets = [
            (Spec(), "标准低通"),
            (Spec(pass_hz=1600, stop_hz=3400, attenuation=68), "柔和低通"),
            (Spec(pass_hz=7800, stop_hz=10300, attenuation=72), "宽带低通"),
        ]
        groups = [bank(choose(spec), name) for spec, name in presets]
        clip = audio(presets[0][0], ROOT.parent / "evidence/synthlab/dry.wav")
        title = "SynthLab RTL · 0.5 s"
    else:
        groups = [bank(design, "自定义低通")]
        clip = audio(Spec(**design["spec"]))
        title = "通带 + 阻带测试音 · 0.5 s"
    payload = json.dumps(
        {
            "groups": groups,
            "input": clip,
            "clip": title,
            "rtl": read("rtl.v.in"),
            "tb": read("tb.sv.in"),
        },
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).replace("<", r"\u003c")
    return (
        read("ui/template.html")
        .replace("/*@license*/", read("../LICENSE").strip())
        .replace("/*@css*/", read("ui/style.css"))
        .replace("/*@logic*/", read("ui/logic.js"))
        .replace("/*@js*/", read("ui/ui.js"))
        .replace("/*@data*/", payload)
    )
