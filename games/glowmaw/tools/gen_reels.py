"""Generate GLOWMAW reelstrips (seeded, reproducible).

Each strip: 6 reels x LENGTH stops. Paying symbols drawn by weight; S and M placed
with a minimum spacing so a reel never shows two scatters (needed by the SDK's
force_special_board) and orbs never stack.
Usage: python tools/gen_reels.py  (writes reels/*.csv)
"""
import csv
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "reels"
LENGTH = 250
PAY = ["H1", "H2", "H3", "H4", "L1", "L2", "L3", "L4", "L5"]

STRIPS = {
    # name: (paying weights, scatters per reel, orbs per reel)
    "BR0": ([10, 11, 12, 14, 19, 22, 24, 26, 29], [5, 5, 6, 5, 5, 6], 3),
    "BR1": ([9, 10, 11, 13, 19, 22, 24, 26, 29], [7, 7, 7, 6, 7, 6], 3),
    "FR0": ([9, 11, 13, 15, 22, 25, 28, 31, 34], 5, [5, 5, 6, 5, 5, 5]),
    "WCAP": ([14, 14, 14, 14, 20, 20, 20, 20, 20], 2, 9),
}
SEED = {"BR0": 11, "BR1": 23, "FR0": 37, "WCAP": 41}
GAP = {"S": 6, "M": 3}


def build_reel(rng, weights, n_s, n_m):
    while True:
        reel = [None] * LENGTH
        ok = True
        for sym, n in (("S", n_s), ("M", n_m)):
            placed = 0
            tries = 0
            while placed < n and tries < 10000:
                tries += 1
                i = rng.randrange(LENGTH)
                if reel[i] is not None:
                    continue
                if any(reel[(i + d) % LENGTH] in ("S", "M") for d in range(-GAP[sym], GAP[sym] + 1)):
                    continue
                reel[i] = sym
                placed += 1
            ok &= placed == n
        if not ok:
            continue
        free = [i for i in range(LENGTH) if reel[i] is None]
        # exact counts (largest remainder) so a weight change moves the math smoothly
        raw = [w * len(free) / sum(weights) for w in weights]
        counts = [int(x) for x in raw]
        for k in sorted(range(len(raw)), key=lambda k: raw[k] - counts[k], reverse=True)[: len(free) - sum(counts)]:
            counts[k] += 1
        bag = [s for s, c in zip(PAY, counts) for _ in range(c)]
        rng.shuffle(bag)
        for i, s in zip(free, bag):
            reel[i] = s
        return reel


def main():
    OUT.mkdir(exist_ok=True)
    for name, (weights, n_s, n_m) in STRIPS.items():
        rng = random.Random(SEED[name])
        n_s = n_s if isinstance(n_s, list) else [n_s] * 6
        n_m = n_m if isinstance(n_m, list) else [n_m] * 6
        reels = [build_reel(rng, weights, n_s[r], n_m[r]) for r in range(6)]
        with open(OUT / f"{name}.csv", "w", newline="") as f:
            w = csv.writer(f)
            for row in zip(*reels):
                w.writerow(row)
        print(name, "ok")


if __name__ == "__main__":
    main()
