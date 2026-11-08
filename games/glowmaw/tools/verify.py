"""Verify GLOWMAW publish files: RTP per mode (target 96.50 +-0.10), hit rate, max win reachability.
Reads only library/publish_files (what Stake receives). Exit 1 on any violation."""
import csv, json, sys
from pathlib import Path

PUB = Path(__file__).resolve().parents[1] / "library" / "publish_files"
TARGET, TOL, WINCAP = 0.965, 0.001, 10000.0
idx = json.loads((PUB / "index.json").read_text())
bad = []
for m in idx["modes"]:
    rows = [(int(w), int(p)) for _, w, p in csv.reader(open(PUB / m["weights"]))]
    tw = sum(w for w, _ in rows)
    rtp = sum(w * p for w, p in rows) / tw / 100 / m["cost"]
    hit = sum(w for w, p in rows if p > 0) / tw
    mx = max(p for _, p in rows) / 100
    pmax = sum(w for w, p in rows if p / 100 >= WINCAP) / tw
    print(f"{m['name']:6s} cost {m['cost']:>6g}  RTP {rtp*100:.3f}%  hit {hit*100:.2f}%  max {mx:g}x  P(max) 1/{1/pmax if pmax else 0:,.0f}  sims {len(rows)}")
    if abs(rtp - TARGET) > TOL: bad.append(f"{m['name']} RTP {rtp:.5f} outside {TARGET}+-{TOL}")
    if mx < WINCAP or pmax == 0: bad.append(f"{m['name']} max win {mx} not reachable")
    if len(rows) < 100_000: bad.append(f"{m['name']} only {len(rows)} sims")
base_hit = None
if bad:
    print("FAIL:\n  " + "\n  ".join(bad)); sys.exit(1)
print("OK: all modes within 96.50% +-0.10, max win 10,000x reachable")
