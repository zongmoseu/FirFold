"""Independent cycle schedule + direct convolution for tools/harness.v."""

from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from firfold.model import process  # noqa: E402

spec_file = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "example/design.json"
design = json.loads(spec_file.read_bytes())
width = design["spec"]["sample"]
limit = 1 << (width - 1)
mask = 2 * limit - 1
cycles = 100000
state = 0x6751E9B3
sink = pending = False
value = 0
due = None
samples = []
schedule = []
for tick in range(cycles):
    reset = tick < 3
    valid = due is not None and tick >= due
    if valid and sink:
        due = None
    ready = not reset and due is None
    schedule.append((pending, ready, valid, sink, value))
    if pending and ready:
        samples.append(value)
        due = tick + design["layout"]["initiation_interval"]
    if not pending or ready:
        value = state & mask
        if value >= limit:
            value -= 2 * limit
        pending = bool(state & (1 << 27))
    if reset:
        pending = False
    sink = bool(state & 129)
    bit = ((state >> 31) ^ (state >> 21) ^ (state >> 1) ^ state) & 1
    state = ((state << 1) | bit) & 0xFFFFFFFF

out, clip = process(design, samples)
signature = 0
position = 0
with Path("bus.hex").open("x", encoding="ascii", newline="\n") as f:
    for pending, ready, valid, sink, value in schedule:
        y = int(out[position]) & mask if valid else 0
        flag = int(clip[position]) if valid else 0
        controls = (pending << 3) | (ready << 2) | (valid << 1) | sink
        if valid and sink:
            bit = (signature >> 15) ^ (y.bit_count() & 1) ^ flag
            signature = ((signature << 1) & 65535) | bit
            position += 1
        # 60 bits. Interface just before the edge, then top LED just after it.
        f.write(f"{controls:x}{value & mask:06x}{flag:x}{y:06x}{signature >> 12:x}\n")
assert len(samples) - position == int(due is not None)
print(
    "EXPECTED",
    cycles,
    "clocks,",
    len(samples),
    "accepted,",
    position,
    "consumed, final signature",
    hex(signature),
)
