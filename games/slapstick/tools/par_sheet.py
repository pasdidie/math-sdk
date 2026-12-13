"""Write docs/PAR_SHEET.md from the optimized, published lookup tables
(weights = real play odds) joined with the segmented LUT (criteria per book).

v4: all 5 modes; per-feature frequency and RTP split (line wins / free spins /
Silver Reels). v5: canister collect, Premiere upgrade (from the force records),
win bands lower-inclusive ([1,5) = from the bet up to 5x) plus exact 1x. Run from math/: PYTHONPATH=.:games/slapstick python games/slapstick/tools/par_sheet.py
"""
import csv
import json
import math
import sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME))
from game_config import GameConfig  # noqa: E402

LIB = GAME / "library"
OUT = GAME.parents[2] / "docs" / "PAR_SHEET.md"
BUCKETS = [(0, 0), (0, 1), (1, 1), (1, 5), (5, 20), (20, 100), (100, 1000), (1000, 5000), (5000, 1e9)]
NAMES = {
    "base": "Base game",
    "ante": "Double Chance",
    "bonus": "Matinee (free spins buy)",
    "super": "Premiere (sticky Wilds buy)",
    "reels": "Silver Reels (hold & win buy)",
}
FS_CRIT = ("freegame",)
HOLD_CRIT = ("hold",)
COLLECT_CRIT = ("collect", "collectbig")
LINE_CRIT = ("basegame", "line1", "line2", "line3", "0")


def upgrade_ids(mode):
    path = LIB / "forces" / f"force_record_{mode}.json"
    if not path.exists():
        return set()
    ids = set()
    for rec in json.loads(path.read_text()):
        if any(k["name"] == "symbol" and k["value"] == "upgrade" for k in rec["search"]):
            ids.update(rec["bookIds"])
    return ids


def one_in(p):
    return f"1 in {1 / p:,.0f}" if p > 0 else "-"


def mode_section(mode, cost):
    crit = {}
    with open(LIB / "lookup_tables" / f"lookUpTableSegmented_{mode}.csv") as f:
        for sid, c, _bw, _fw in csv.reader(f):
            crit[int(sid)] = c
    rows = []
    upg = upgrade_ids(mode)
    with open(LIB / "publish_files" / f"lookUpTable_{mode}_0.csv") as f:
        for sid, w, pay in csv.reader(f):
            rows.append((crit[int(sid)], int(w), int(pay) / 100, int(sid) in upg))
    up_w = sum(w for _, w, _, u in rows if u) / sum(w for _, w, _, _ in rows)
    up_avg = (sum(w * p for _, w, p, u in rows if u) / sum(w for _, w, _, u in rows if u)) if up_w else 0.0
    rows = [r[:3] for r in rows]
    tw = sum(w for _, w, _ in rows)
    mean = sum(w * p for _, w, p in rows) / tw
    var = sum(w * (p - mean) ** 2 for _, w, p in rows) / tw
    hit = sum(w for _, w, p in rows if p > 0) / tw
    maxwin = max(p for _, _, p in rows)
    maxw = sum(w for _, w, p in rows if p == maxwin) / tw

    def part(names):
        pw = sum(w for c, w, _ in rows if c in names) / tw
        rtp = sum(w * p for c, w, p in rows if c in names) / tw / cost
        avg = rtp * cost / pw if pw else 0.0
        return pw, rtp, avg

    out = [f"## `{mode}` — {NAMES.get(mode, mode)} (cost {cost:g}x)", "", "| Metric | Value |", "|---|---|"]
    out += [
        f"| RTP | {mean / cost * 100:.2f} % |",
        f"| Hit rate | {hit * 100:.2f} % ({one_in(hit)}) |",
        f"| Volatility (std dev of win / cost) | {math.sqrt(var) / cost:.1f} |",
        f"| Max win | {maxwin:g}x bet, {one_in(maxw)} |",
    ]
    if mode in ("base", "ante"):
        fs_p, fs_rtp, fs_avg = part(FS_CRIT + ("wincap",))
        h_p, h_rtp, h_avg = part(HOLD_CRIT)
        c_p, c_rtp, c_avg = part(COLLECT_CRIT)
        bg_p, bg_rtp, bg_avg = part(LINE_CRIT)
        out += [
            f"| Free spins (Matinee) frequency | {one_in(fs_p)} — avg {fs_avg:.1f}x bet |",
            f"| Matinee upgraded to the Premiere | {one_in(up_w)} spins ({up_w / fs_p * 100:.1f} % of Matinees) — avg {up_avg:.0f}x bet |",
            f"| Silver Reels (4+ canisters) frequency | {one_in(h_p)} — avg {h_avg:.1f}x bet |",
            f"| Canister collect frequency | {one_in(c_p)} — avg {c_avg:.1f}x bet (round incl. lines) |",
            f"| Any feature (free spins, Silver Reels, collect) | {one_in(fs_p + h_p + c_p)} |",
            f"| RTP split lines / collect / free spins / Silver Reels | {bg_rtp * 100:.1f} % / {c_rtp * 100:.1f} % / {fs_rtp * 100:.1f} % / {h_rtp * 100:.1f} % |",
        ]
    else:
        out.append(f"| Average feature win | {mean:.1f}x bet ({mean / cost:.3f}x cost) |")
        out.append(f"| Rounds returning less than a quarter of the cost ({cost / 4:g}x) | {sum(w for _, w, p in rows if p < cost / 4) / tw * 100:.1f} % |")
        out.append(f"| Rounds returning less than the cost | {sum(w for _, w, p in rows if p < cost) / tw * 100:.1f} % |")
        if mode == "bonus":
            out.append(f"| Upgraded to the Premiere (retrigger) | {up_w * 100:.2f} % ({one_in(up_w)}) — avg {up_avg:.0f}x bet |")
    out += ["", "| Win (x bet) | Probability |", "|---|---|"]
    for lo, hi in BUCKETS:
        if hi == 0:
            pw, label = sum(w for _, w, p in rows if p == 0), "0"
        elif lo == hi:
            pw, label = sum(w for _, w, p in rows if p == lo), f"exactly {lo:g} (the bet)"
        elif lo == 0:
            pw, label = sum(w for _, w, p in rows if 0 < p < hi), "under 1 (sub-bet)"
        elif lo >= 5000:
            pw, label = sum(w for _, w, p in rows if p >= lo), "5000 (max win)"
        else:
            pw = sum(w for _, w, p in rows if lo < p < hi) if lo == 1 else sum(w for _, w, p in rows if lo <= p < hi)
            label = f"over {lo:g} to under {hi:g}" if lo == 1 else f"{lo:g} to under {hi:g}"
        out.append(f"| {label} | {pw / tw * 100:.4f} % |")
    out.append("")
    return out


if __name__ == "__main__":
    cfg = GameConfig()
    lines = [
        "# PAR SHEET — SLAPSTICK (math v5)",
        "",
        "Generated by `math/games/slapstick/tools/par_sheet.py` from the optimized, published lookup tables "
        "(weights = real play odds). Win amounts are multiples of the base bet; RTP is relative to each mode's cost. "
        "Volatility = standard deviation of the round win divided by the cost.",
        "",
    ]
    for bm in cfg.bet_modes:
        lines += mode_section(bm.get_name(), bm.get_cost())
    OUT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
