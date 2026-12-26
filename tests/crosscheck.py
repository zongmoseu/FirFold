"""Check the release's browser generator against Python for every UI configuration."""

from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from firfold import Spec, evaluate, rtl  # noqa: E402
from firfold.design import coeff_csv, layout  # noqa: E402
from firfold.model import bench  # noqa: E402

script = """
const F=require('./firfold/ui/logic.js')
const fs=require('node:fs')
const {createHash}=require('node:crypto')
const data=JSON.parse(fs.readFileSync(0,'utf8'))
const digest=s=>createHash('sha256').update(s).digest('hex')
let hashes=[]
for(const preset of data.groups)for(const bank of preset.choices)for(const option of bank.options){
  for(let w=8;w<=24;w++)hashes.push(digest(F.rtl(data.rtl,option,w,preset.spec)+F.tb(data.tb,option,w)+F.csv(option)))
}
console.log(JSON.stringify(hashes))
"""


def main():
    page = (root / "FirFold.html").read_text(encoding="utf8")
    fixtures = re.search(
        r'<script id="fixtures" type="application/json">\s*(.*?)\s*</script>', page, re.S
    ).group(1)
    data = json.loads(fixtures)
    expected = json.loads(
        subprocess.run(
            ["node", "-e", script],
            cwd=root,
            input=fixtures,
            text=True,
            capture_output=True,
            check=True,
            timeout=90,
        ).stdout
    )
    tested = 0
    for preset in data["groups"]:
        spec = Spec(**preset["spec"])
        for choice in preset["choices"]:
            for opt in choice["options"]:
                d = evaluate(spec, choice["taps"], opt["width"])
                assert list(d["coefficients"][: d["layout"]["pairs"]]) == opt["q"]
                for key in ("stop_db", "ripple_db"):
                    assert abs(opt[key] - d["metrics"][key]) < 1e-5
                assert opt["response_ok"] == d["metrics"]["response_ok"]
                for sample in range(8, 25):
                    d["spec"]["sample"] = replace(spec, sample=sample).sample
                    d["layout"] = layout(d["coefficients"], sample, opt["width"])
                    body = rtl(d) + bench(d) + coeff_csv(d)
                    assert hashlib.sha256(body.encode()).hexdigest() == expected[tested], (
                        choice["taps"],
                        opt["width"],
                        sample,
                    )
                    tested += 1
    assert len(expected) == tested == 2805
    print(
        "CROSSCHECK_PASS",
        tested,
        "browser/Python configurations, RTL + testbench + CSV, 165 measured responses",
    )


if __name__ == "__main__":
    main()
