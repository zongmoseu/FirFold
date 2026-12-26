"""Constrained low-pass FIR generation and RTL regression commands."""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from .artifacts import simulate, write_design
from .design import Spec, choose
from .workbench import render


def main(args=None):
    parser = ArgumentParser(prog="firfold", description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser(
        "design", help="Generate low-pass FIR, verification kit and offline report"
    )
    create.add_argument("--rate", type=int, default=48000, help="Sample rate in Hz")
    create.add_argument("--pass-hz", type=int, default=3000)
    create.add_argument("--stop-hz", type=int, default=6000)
    create.add_argument(
        "--attenuation", type=float, default=60, help="Minimum stopband attenuation in dB"
    )
    create.add_argument(
        "--ripple", type=float, default=0.1, help="Maximum peak-to-peak passband variation, dB"
    )
    create.add_argument("--sample", type=int, default=16, help="Signed sample width, 8..24")
    create.add_argument("--clock", type=int, default=50000000, help="Logic clock frequency in Hz")
    create.add_argument("--coeff", type=int, help="Fixed coefficient precision in bits, 8..18")
    create.add_argument("--taps", type=int, help="Fixed odd number of taps, 3..255")
    create.add_argument("--out", type=Path, required=True)
    create.add_argument("--verify", action="store_true", help="Also run Icarus Verilog")
    sim = sub.add_parser("simulate", help="Simulate a generated directory, trusted RTL only")
    sim.add_argument("path", type=Path)
    demo = sub.add_parser("demo", help="Repackage the bundled offline workbench")
    demo.add_argument("--out", type=Path, required=True)
    a = parser.parse_args(args)
    try:
        if a.action == "simulate":
            print(simulate(a.path)[0])
            return 0
        if a.out.exists():
            raise ValueError("Choose a new output name")
        if a.action == "demo":
            page = render().encode("utf8")
            with a.out.open("xb") as f:
                f.write(page)
            return 0
        spec = Spec(a.rate, a.pass_hz, a.stop_hz, a.attenuation, a.ripple, a.clock, a.sample)
        design = choose(spec, a.taps, a.coeff)
        page = render(design)
        write_design(a.out, design)
        (a.out / "report.html").write_bytes(page.encode("utf8"))
        print(
            "MEETS_TARGET" if design["meets_target"] else "MISSES_TARGET",
            "bits",
            design["coeff_bits"],
            "taps",
            design["layout"]["taps"],
            "rate_ok",
            design["rate_ok"],
            json.dumps(design["metrics"]),
        )
        print("Initiation interval:", design["layout"]["initiation_interval"], "cycles")
        if a.verify:
            print(simulate(a.out)[0])
        return 0 if design["meets_target"] else 1
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print("firfold:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
