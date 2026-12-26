"""Read a separate, trusted SynthLab checkout. No writes to it or hardware access."""

from pathlib import Path
import argparse
import json
import shutil
import subprocess
import sys
import wave
import hashlib
from tempfile import TemporaryDirectory
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from firfold.model import process  # noqa: E402


def save_wav(path, samples):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(48000)
        f.writeframes(np.asarray(samples, dtype="<i2").tobytes())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("synthlab", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new output directory")
    design = json.loads((ROOT / "example/design.json").read_bytes())
    with TemporaryDirectory(prefix="synthlab-fir-") as tmp:
        d = Path(tmp)
        sources = [HERE / "chain.v", ROOT / "example/firfold.v"]
        for name in (
            "synth_engine.v",
            "attack.mem",
            "fall.mem",
            "pitch.mem",
            "tone.mem",
            "waves.mem",
        ):
            sources.append(args.synthlab / "rtl" / name)
        for file in sources:
            shutil.copyfile(file, d / file.name)
        subprocess.run(
            [
                "iverilog",
                "-g2005",
                "-s",
                "chain",
                "-o",
                "sim",
                "synth_engine.v",
                "firfold.v",
                "chain.v",
            ],
            cwd=d,
            check=True,
            timeout=60,
        )
        sim = subprocess.run(
            ["vvp", "-n", "sim"], cwd=d, check=True, capture_output=True, text=True, timeout=600
        )
        print(sim.stdout.splitlines()[0])
        if "SYNTHLAB_CHAIN_PASS" not in sim.stdout:
            raise ValueError("Incomplete integration")
        pcm = np.loadtxt(d / "stream.txt", dtype=np.int64)
        if pcm.shape != (24000, 3):
            raise ValueError("Unexpected sample count")
        x, y, clip = pcm.T
        want, flag = process(design, x)
        if not np.array_equal(y, want) or not np.array_equal(clip, flag):
            raise ValueError("Sample or clipping mismatch")
        args.out.mkdir(parents=True)
        save_wav(args.out / "dry.wav", x)
        save_wav(args.out / "filtered.wav", y)
        summary = {
            "format": "firfold-synthlab/1",
            "rate": 48000,
            "matched": len(x),
            "clipped": int(clip.sum()),
            "input_peak": int(np.abs(x).max()),
            "output_peak": int(np.abs(y).max()),
            "source_sha256": {
                file.name: hashlib.sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                for file in sources
            },
        }
        (args.out / "summary.json").write_bytes((json.dumps(summary, indent=2) + "\n").encode())
        print("REFERENCE_PASS", summary["matched"], "samples, peak", summary["output_peak"])


if __name__ == "__main__":
    main()
