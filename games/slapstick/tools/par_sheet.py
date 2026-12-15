"""Write docs/PAR_SHEET.md from the optimized, published lookup tables
(weights = real play odds) joined with the segmented LUT (criteria per book).

v4: all 5 modes; per-feature frequency and RTP split (line wins / free spins /
Silver Reels). v6: pie gag frequency, Silver Reels special canisters and round
shape (from the force records); PAR_OUT=<file> overrides the output path. v5: canister collect, Premiere upgrade (from the force records),
win bands lower-inclusive ([1,5) = from the bet up to 5x) plus exact 1x. Run from math/: PYTHONPATH=.:games/slapstick python games/slapstick/tools/par_sheet.py
"""
import csv
import os
import json
import math
import sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME))
from game_config import GameConfig  # noqa: E402

LIB = GAME / "library"
OUT = Path(os.environ.get("PAR_OUT", GAME.parents[2] / "docs" / "PAR_SHEET.md"))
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


_FORCES = {}


def force_ids(mode, symbol):
    """Book ids of a mode whose force records carry symbol=<symbol>."""
    if mode not in _FORCES:
        path = LIB / "forces" / f"force_record_{mode}.json"
        _FORCES[mode] = json.loads(path.read_text()) if path.exists() else []
    ids = set()
    for rec in _FORCES[mode]:
        if any(k["name"] == "symbol" and k["value"] == symbol for k in rec["search"]):
            ids.update(rec["bookIds"])
    return ids


def upgrade_ids(mode):
    return force_ids(mode, "upgrade")


def quantile(pairs, x):
    """pairs: sorted [(win, weight)] -> weighted quantile."""
    tw, acc = sum(w for _, w in pairs), 0
    for p, w in pairs:
        acc += w
        if acc >= x * tw:
            return p
    return pairs[-1][0]


def hold_lines(mode, sid_rows, names, label):
    """v6 Silver Reels detail: share of rounds with each special canister and
    the shape of the round win. sid_rows: [(crit, weight, payout, sid)]."""
    rows = [(p, w, sid) for c, w, p, sid in sid_rows if c in names]
    tw = sum(w for _, w, _ in rows)
    out = []
    if not tw:
        return out
    parts = []
    for sym, text in (("mini", "MINI"), ("major", "MAJOR"), ("doubleFeature", "Double Feature"),
                      ("projectionist", "Projectionist"), ("fullhouse", "full house")):
        ids = force_ids(mode, sym)
        parts.append(f"{text} {sum(w for _, w, sid in rows if sid in ids) / tw * 100:.1f} %")
    special = force_ids(mode, "doubleFeature") | force_ids(mode, "projectionist")
    any_ids = special | force_ids(mode, "mini") | force_ids(mode, "major")
    out.append(f"| {label}: rounds showing | " + " / ".join(parts) + " |")
    out.append(
        f"| {label}: rounds with a Double Feature or a Projectionist / with any special canister | "
        f"{sum(w for _, w, sid in rows if sid in special) / tw * 100:.1f} % / "
        f"{sum(w for _, w, sid in rows if sid in any_ids) / tw * 100:.1f} % |"
    )
    pairs = sorted((p, w) for p, w, _ in rows)
    out.append(
        f"| {label}: round win 5 % / 10 % / 25 % / median / 75 % / 90 % / 99 % | "
        + " / ".join(f"{quantile(pairs, x):g}x" for x in (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99)) + " |"
    )
    out.append(
        f"| {label}: rounds under 5x / 8x / 10x / 20x, 50x and over, 100x and over | "
        + " / ".join(f"{sum(w for p, w in pairs if p < t) / tw * 100:.1f} %" for t in (5, 8, 10, 20))
        + " / " + " / ".join(f"{sum(w for p, w in pairs if p >= t) / tw * 100:.1f} %" for t in (50, 100)) + " |"
    )
    return out


def one_in(p):
    return f"1 in {1 / p:,.0f}" if p > 0 else "-"


def mode_section(mode, cost):
    crit = {}
    with open(LIB / "lookup_tables" / f"lookUpTableSegmented_{mode}.csv") as f:
        for sid, c, _bw, _fw in csv.reader(f):
            crit[int(sid)] = c
    rows = []
    sid_rows = []
    upg = upgrade_ids(mode)
    pie = force_ids(mode, "pie")
    with open(LIB / "publish_files" / f"lookUpTable_{mode}_0.csv") as f:
        for sid, w, pay in csv.reader(f):
            rows.append((crit[int(sid)], int(w), int(pay) / 100, int(sid) in upg))
            sid_rows.append((crit[int(sid)], int(w), int(pay) / 100, int(sid)))
    all_w = sum(w for _, w, _, _ in sid_rows)
    pie_w = sum(w for _, w, _, sid in sid_rows if sid in pie)
    pie_avg = sum(w * p for _, w, p, sid in sid_rows if sid in pie) / pie_w if pie_w else 0.0
    pie_line_w = sum(w for c, w, _, sid in sid_rows if sid in pie and c in LINE_CRIT)
    line_hit_w = sum(w for c, w, p, _ in sid_rows if c in LINE_CRIT and p > 0)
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
            f"| Pie gag (always pays) | {one_in(pie_w / all_w)} spins — avg round win {pie_avg:.1f}x bet; {pie_line_w / line_hit_w * 100:.0f} % of the line-win spins are pie wins |",
        ]
        out += hold_lines(mode, sid_rows, HOLD_CRIT, "Silver Reels (natural)")
    else:
        out.append(f"| Average feature win | {mean:.1f}x bet ({mean / cost:.3f}x cost) |")
        out.append(f"| Rounds returning less than a quarter of the cost ({cost / 4:g}x) | {sum(w for _, w, p in rows if p < cost / 4) / tw * 100:.1f} % |")
        out.append(f"| Rounds returning less than the cost | {sum(w for _, w, p in rows if p < cost) / tw * 100:.1f} % |")
        if mode == "reels":
            out += hold_lines(mode, sid_rows, HOLD_CRIT + ("wincap",), "Silver Reels (buy)")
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
        "# PAR SHEET — SLAPSTICK (math v6)",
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
