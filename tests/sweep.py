"""Verify 12 combinations across sample size, symmetry boundary, and coefficient precision."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from firfold import evaluate, Spec  # noqa: E402
from firfold.artifacts import write_design, simulate  # noqa: E402
from firfold.model import stimulus, process  # noqa: E402


def main():
    matrix = [
        (3, 8, 8),
        (7, 9, 12),
        (15, 10, 16),
        (31, 11, 18),
        (33, 12, 20),
        (63, 13, 24),
        (65, 14, 16),
        (95, 15, 14),
        (127, 16, 10),
        (129, 17, 8),
        (191, 18, 16),
        (255, 18, 24),
    ]
    results = []
    for n, c, s in matrix:
        d = evaluate(Spec(sample=s), n, c)
        values = stimulus(d, n_random=1800, seed=20000 + n)
        with TemporaryDirectory() as work:
            dest = Path(work) / "case"
            write_design(dest, d, x=values)
            msg, actual = simulate(dest, capture=True)
            ref, _ = process(d, values)
            if actual != ref.tolist():
                raise RuntimeError("Incorrect samples")
        record = {
            "taps": n,
            "coeff": c,
            "sample_bits": s,
            **{p.split("=")[0]: int(p.split("=")[1]) for p in msg.split()[1:]},
        }
        print(n, c, s, msg, flush=True)
        results.append(record)
    stats = {
        k: sum(row[k] for row in results) for k in ("samples", "stalls", "clipped", "full_rate")
    }
    print("SWEEP_VERIFIED", stats)
    encoded = json.dumps({"totals": stats, "cases": results}, indent=2) + "\n"
    if "--record" in sys.argv:
        (root / "evidence/matrix.json").write_bytes(encoded.encode())
    else:
        if json.loads((root / "evidence/matrix.json").read_bytes()) != json.loads(encoded):
            raise RuntimeError("Result differs from the recorded regression")


if __name__ == "__main__":
    main()
