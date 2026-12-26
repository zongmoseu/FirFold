"""Keep the routed fixtures reproducible and reject a deliberately bad sample."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from firfold import Spec, evaluate, rtl

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def run(directory, *cmd):
    return subprocess.run(
        cmd, cwd=directory, text=True, check=True, capture_output=True, timeout=90
    ).stdout


class Fixture(unittest.TestCase):
    def test_implementation_inputs(self):
        info = json.loads((ROOT / "evidence/implementation.json").read_bytes())
        self.assertEqual(digest((TOOLS / "harness.v").read_bytes()), info["harness_sha256"])
        synth = json.loads((ROOT / "evidence/synthlab/summary.json").read_bytes())
        self.assertEqual(
            digest((ROOT / "example/firfold.v").read_bytes()), synth["source_sha256"]["firfold.v"]
        )
        self.assertEqual(
            digest((ROOT / "integrations/synthlab/chain.v").read_bytes()),
            synth["source_sha256"]["chain.v"],
        )
        for case in info["examples"]:
            design = evaluate(Spec(sample=case["sample_bits"]), case["taps"], case["coeff_bits"])
            self.assertEqual(digest(rtl(design).encode()), case["firfold_sha256"])
            with TemporaryDirectory() as tmp:
                ref = Path(tmp) / "design.json"
                ref.write_text(json.dumps(design), encoding="ascii")
                run(tmp, sys.executable, TOOLS / "signature.py", ref)
                stream = (Path(tmp) / "bus.hex").read_bytes()
                sim = case["xsim_functional"]
                self.assertEqual(digest(stream), sim["bus_sha256"])
                controls = [int(line[:1], 16) for line in stream.splitlines()]
                self.assertEqual(len(controls), sim["cycles"])
                self.assertEqual(sum(x >> 2 == 3 for x in controls), sim["accepted"])
                self.assertEqual(sum(x & 3 == 3 for x in controls), sim["consumed"])
                self.assertEqual(sum(x & 3 == 2 for x in controls), sim["stalled"])

    @unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "Icarus required")
    def test_cycle_checker_and_bad_sample(self):
        with TemporaryDirectory() as tmp:
            run(tmp, sys.executable, TOOLS / "signature.py")
            run(
                tmp,
                "iverilog",
                "-g2012",
                "-s",
                "tb_signature",
                "-o",
                "sim",
                TOOLS / "tb_signature.sv",
                TOOLS / "harness.v",
                ROOT / "example/firfold.v",
            )
            good = run(tmp, "vvp", "-n", "sim")
            self.assertIn("SIGNATURE_PASS cycles=100000", good)
            self.assertNotIn("SIGNATURE_MISMATCH", good)
            path = Path(tmp) / "bus.hex"
            data = path.read_text().splitlines()
            # The second consumed sample must be -2. Substitute zero at the
            # same cycle as the discarded address-mux implementation.
            self.assertEqual(data[80][-7:-1], "00fffe")
            data[80] = data[80][:-7] + "000000" + data[80][-1]
            path.write_text("\n".join(data) + "\n", encoding="ascii")
            bad = run(tmp, "vvp", "-n", "sim")
            self.assertRegex(bad, r"SIGNATURE_MISMATCH cycle=\s*80\b")
            self.assertNotIn("SIGNATURE_PASS", bad)


if __name__ == "__main__":
    unittest.main()
