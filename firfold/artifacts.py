"""Build self-contained design directories. Existing work is never overwritten."""

from pathlib import Path
import json
import subprocess
from tempfile import TemporaryDirectory
import shutil

from .design import rtl, coeff_csv
from .model import bench, stimulus, vectors


def write_design(dest, d, *, x=None):
    dest = Path(dest)
    if x is None:
        x = stimulus(d)
    data = {
        "design.json": json.dumps(d, indent=2, allow_nan=False) + "\n",
        "firfold.v": rtl(d),
        "coefficients.csv": coeff_csv(d),
        "tb_fir.sv": bench(d),
        "vectors.txt": vectors(d, x),
    }
    dest.mkdir(exist_ok=False, parents=True)
    for file, content in data.items():
        (dest / file).write_bytes(content.encode("ascii"))


def simulate(dest, *, capture=False):
    with TemporaryDirectory(prefix="firfold-") as tmp:
        tmp = Path(tmp)
        for name in ["firfold.v", "tb_fir.sv", "vectors.txt"]:
            shutil.copyfile(Path(dest) / name, tmp / name)
        commands = [
            [
                "iverilog",
                "-g2012",
                "-Wall",
                "-s",
                "tb_fir",
                "-o",
                "sim",
                "firfold.v",
                "tb_fir.sv",
            ],
            ["vvp", "-n", "sim"] + (["+capture"] if capture else []),
        ]
        for command in commands:
            run = subprocess.run(command, cwd=tmp, capture_output=True, text=True, timeout=180)
            if run.returncode:
                raise RuntimeError(run.stderr[-600:] + "\n" + run.stdout[-600:])
        rows = [r for r in run.stdout.splitlines() if r.startswith("FIR_CHECK_PASS ")]
        if len(rows) != 1:
            raise RuntimeError("Incomplete RTL test: " + run.stdout[-500:])
        return rows[0], (
            [int(v) for v in (tmp / "samples.txt").read_text().splitlines()] if capture else None
        )
