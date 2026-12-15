"""Natural shape for the Silver Reels fences (math v6).

The SDK optimizer builds each fence's win distribution from synthetic
gaussian mixtures: it hits the fence's hit rate and average win, but ignores
how the feature really plays. On the "hold" fences that gave a bottom-heavy,
two-humped round (v5 natural round: median 9x for an 18.6x average) and
weighted a handful of books thousands of times more than the rest, which also
hid most of the special canisters.

This step runs after the optimizer and rewrites ONLY the weights of the
"hold" books of a mode, keeping exactly what the optimizer decided for the
fence as a whole:
- the fence's total weight (so its hit rate, and every other fence, is untouched);
- the fence's average win (so the mode RTP is untouched, up to integer rounding).
Inside the fence every book gets the same weight (= the simulated, real odds
of the feature), except for one step: books paying more than the fence
average are all scaled by one factor k so the average lands on the
optimizer's value (k is close to 1 when the raw feature value is close to its
target; the run fails if it is not, tune the feature instead).

Run from math/: PYTHONPATH=.:games/slapstick python games/slapstick/tools/shape_hold.py [modes]
(run.py calls shape_mode() right after the optimizer, before the configs/hashes.)
"""
import csv
import sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
LIB = GAME / "library"
FENCE = "hold"
K_RANGE = (0.6, 1.5)


def shape_mode(mode: str, lib: Path = LIB) -> dict:
    crit = {}
    with open(lib / "lookup_tables" / f"lookUpTableSegmented_{mode}.csv") as f:
        for sid, c, _bw, _fw in csv.reader(f):
            crit[int(sid)] = c
    path = lib / "publish_files" / f"lookUpTable_{mode}_0.csv"
    with open(path) as f:
        rows = [[int(sid), int(w), int(pay)] for sid, w, pay in csv.reader(f)]
    idx = [i for i, r in enumerate(rows) if crit[r[0]] == FENCE]
    if not idx:
        return {}
    total_w = sum(r[1] for r in rows)
    total_pay = sum(r[1] * r[2] for r in rows)
    fence_w = sum(rows[i][1] for i in idx)
    fence_pay = sum(rows[i][1] * rows[i][2] for i in idx)
    avg = fence_pay / fence_w
    lo = [i for i in idx if rows[i][2] <= avg]
    hi = [i for i in idx if rows[i][2] > avg]
    s_lo, s_hi = sum(rows[i][2] for i in lo), sum(rows[i][2] for i in hi)
    k = (avg * len(lo) - s_lo) / (s_hi - avg * len(hi))
    raw_avg = (s_lo + s_hi) / len(idx)
    if not K_RANGE[0] <= k <= K_RANGE[1]:
        raise SystemExit(
            f"[{mode}] hold fence: raw average {raw_avg / 100:.2f}x is too far from the optimizer "
            f"target {avg / 100:.2f}x (k={k:.3f}); retune the feature or its target"
        )
    unit = fence_w / (len(lo) + k * len(hi))
    w_lo, w_hi = max(1, round(unit)), max(1, round(unit * k))
    for i in lo:
        rows[i][1] = w_lo
    for i in hi:
        rows[i][1] = w_hi
    # keep the fence weight exact: the remainder goes to the book closest to the average
    rest = fence_w - (w_lo * len(lo) + w_hi * len(hi))
    anchor = min(idx, key=lambda i: abs(rows[i][2] - avg))
    rows[anchor][1] += rest
    assert rows[anchor][1] > 0 and sum(r[1] for r in rows) == total_w
    with open(path, "w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    new_pay = sum(r[1] * r[2] for r in rows)
    info = {
        "mode": mode,
        "books": len(idx),
        "raw_avg": raw_avg / 100,
        "avg": avg / 100,
        "k": k,
        "rtp_shift": (new_pay - total_pay) / total_w / 100,
    }
    print(
        f"[{mode}] hold fence reshaped: {info['books']} books, raw avg {info['raw_avg']:.2f}x -> {info['avg']:.2f}x "
        f"(k={k:.4f}), mode payout shift {info['rtp_shift']:+.2e}x bet"
    )
    return info


if __name__ == "__main__":
    for m in (sys.argv[1].split(",") if len(sys.argv) > 1 else ["base", "ante", "reels"]):
        shape_mode(m)
