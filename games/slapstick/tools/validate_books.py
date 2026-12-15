"""Book validator (math v6): replays every published book and checks it
against the game rules.

Checked on every book of every mode:
- event indexes are sequential; the book ends with finalWin; payoutMultiplier
  = finalWin = last setTotalWin = the lookup-table payout; never above the
  wincap; no win under the bet (base bet multiples >= 1x or 0).
- one feature per round: at most one of free spins / Silver Reels / canister
  collect; base boards never show a combination that should have started one.
- pie gag: directly after the base reveal, only on plain cells, every pie in a
  winning line (so it always pays) and the line wins recomputed from the
  board (+ pies) match winInfo.
- canister collect: 1-2 scatters and 1-3 canisters, coins = the board's
  canisters, kinds (MINI / MAJOR) and amount = sum of values.
- Silver Reels, full replay: starting canisters (natural = the board's 4+
  canisters, buy = 3-5), respin counter, landing cells, kinds and values,
  Double Feature arithmetic (every other value of its row doubled, at least
  one target), Projectionist arithmetic (collects every value on screen),
  event order (holdRespin -> doubleFeature* -> projectionist*), final
  canisters, coin total, full house, amount (capped at the wincap).
- free spins: running setTotalWin, at most one premiereUpgrade, right after a
  retrigger, stickyWilds only in the Premiere.

Run from math/: PYTHONPATH=.:games/slapstick python games/slapstick/tools/validate_books.py [modes] [--lib DIR]
Exit code 1 on the first 20 errors per mode.
"""
import csv
import io
import json
import sys
from collections import Counter
from pathlib import Path

import zstandard

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME))
from game_config import GameConfig  # noqa: E402

CFG = GameConfig()
CAP = int(round(CFG.wincap * 100))
PRIZES = CFG.hold_prizes
FULL_HOUSE = CFG.hold_full_house
PAY = {sym: int(round(v * 100)) for (_, sym), v in CFG.paytable.items()}
LINES = list(CFG.paylines.values())
CASH = {1, 2, 3, 5, 8, 10}
SPIN_MODES = ("base", "ante")


class Bad(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Bad(msg)


def visible(board):
    """reveal board (padded) -> 3x3 visible cells, client rows 1..3."""
    return {(r, w): board[r][w] for r in range(3) for w in (1, 2, 3)}


def line_wins(names):
    """names: {(reel, client_row): symbol name} -> total line win x100 (base game, no multipliers)."""
    total, covered = 0, set()
    for line in LINES:
        cells = [(r, w + 1) for r, w in enumerate(line)]
        syms = [names[c] for c in cells]
        base = {s for s in syms if s != "W"}
        if len(base) > 1 or base & {"S", "C"}:
            continue
        sym = base.pop() if base else "W"
        # the SDK pays the best of "wilds as wilds" / "wilds as the symbol"
        total += max(PAY[sym], PAY["W"] if all(s == "W" for s in syms) else 0)
        covered.update(cells)
    return total, covered


def check_hold(events, i, start_expected, line_win, stats):
    """Replay holdStart..holdEnd starting at events[i]; returns (next index, amount)."""
    ev = events[i]
    need(ev["type"] == "holdStart", "holdStart expected")
    need(ev["respins"] == 3, "respins != 3")
    grid = {}
    for c in ev["coins"]:
        cell = (c["reel"], c["row"])
        need(cell not in grid and 0 <= c["reel"] < 3 and 1 <= c["row"] <= 3, "bad start cell")
        need(c["kind"] in ("coin", "mini", "major"), f"start kind {c['kind']}")
        grid[cell] = dict(c)
    if start_expected is not None:
        need(sorted(grid) == sorted(start_expected), "holdStart coins != board canisters")
        for cell, value in start_expected.items():
            need(grid[cell]["value"] == value, "holdStart value != board prize")
        need(len(grid) >= CFG.hold_trigger, "natural hold with fewer than 4 canisters")
    else:
        need(3 <= len(grid) <= 5, "buy start not 3-5 canisters")
    for c in grid.values():
        check_value(c, landing=True)
    need(ev["coins"] == sorted(ev["coins"], key=lambda c: (c["reel"], c["row"])), "start order")
    respins = 3
    i += 1
    while respins > 0 and len(grid) < 9:
        ev = events[i]
        need(ev["type"] == "holdRespin", f"holdRespin expected, got {ev['type']}")
        landed = ev["newCoins"]
        for c in landed:
            cell = (c["reel"], c["row"])
            need(cell not in grid and 0 <= c["reel"] < 3 and 1 <= c["row"] <= 3, "landing on a taken cell")
            check_value(c, landing=True)
            if c["kind"] == "doubleFeature":
                need(
                    any(o["row"] == c["row"] and o["value"] > 0 for o in grid.values()),
                    "Double Feature landed on a row without a value",
                )
            grid[cell] = dict(c)
        respins = 3 if landed else respins - 1
        if len(grid) == 9:
            respins = 0
        need(ev["respinsLeft"] == respins, f"respinsLeft {ev['respinsLeft']} != {respins}")
        i += 1
        for c in landed:
            if c["kind"] != "doubleFeature":
                continue
            ev = events[i]
            need(ev["type"] == "doubleFeature" and (ev["reel"], ev["row"]) == (c["reel"], c["row"]), "doubleFeature event missing")
            targets = [
                o for cell, o in sorted(grid.items()) if o["row"] == c["row"] and cell != (c["reel"], c["row"]) and o["value"] > 0
            ]
            need(targets, "doubleFeature without target")
            need(len(ev["targets"]) == len(targets), "doubleFeature targets")
            for t, o in zip(ev["targets"], targets):
                need((t["reel"], t["row"]) == (o["reel"], o["row"]), "doubleFeature target cell")
                need(t["from"] == o["value"] and t["to"] == 2 * o["value"], "doubleFeature arithmetic")
                o["value"] = t["to"]
            stats["doubleFeature events"] += 1
            i += 1
        for c in landed:
            if c["kind"] != "projectionist":
                continue
            ev = events[i]
            need(ev["type"] == "projectionist" and (ev["reel"], ev["row"]) == (c["reel"], c["row"]), "projectionist event missing")
            others = [o for cell, o in sorted(grid.items()) if cell != (c["reel"], c["row"]) and o["value"] > 0]
            need(others, "projectionist without anything to collect")
            need(
                [(t["reel"], t["row"], t["value"]) for t in ev["collected"]] == [(o["reel"], o["row"], o["value"]) for o in others],
                "projectionist collected list",
            )
            need(ev["value"] == sum(o["value"] for o in others), "projectionist arithmetic")
            grid[(c["reel"], c["row"])]["value"] = ev["value"]
            stats["projectionist events"] += 1
            i += 1
    ev = events[i]
    need(ev["type"] == "holdEnd", f"holdEnd expected, got {ev['type']}")
    final = [grid[cell] for cell in sorted(grid)]
    need(ev["coins"] == final, "holdEnd coins != replayed canisters")
    coin_total = sum(c["value"] for c in final) * 100
    full = FULL_HOUSE * 100 if len(final) == 9 else 0
    need(ev["coinTotal"] == min(coin_total, CAP), "coinTotal")
    need(ev["fullHouse"] == full, "fullHouse")
    need(ev["doubled"] is False, "doubled must be false (v6)")
    need(ev["amount"] == min(coin_total + full, CAP - line_win), "holdEnd amount")
    stats["hold rounds"] += 1
    return i + 1, ev["amount"]


def check_value(c, landing):
    kind, value = c["kind"], c["value"]
    if kind in PRIZES:
        need(value == PRIZES[kind], f"{kind} value {value}")
    elif kind == "projectionist":
        need(value == 0, "projectionist must land empty")
    elif kind in ("coin", "doubleFeature"):
        need(value in CASH, f"{kind} value {value}")
    else:
        raise Bad(f"unknown kind {kind}")


def check_tail(types, name):
    """After a feature's last event: setWin, [wincap], setTotalWin, finalWin."""
    need([t for t in types if t != "wincap"] == ["setWin", "setTotalWin", "finalWin"], f"{name} tail {types}")


def check_book(mode, book, lut_payout, stats):
    events = book["events"]
    for n, ev in enumerate(events):
        need(ev["index"] == n, "event index")
    types = [e["type"] for e in events]
    pay = book["payoutMultiplier"]
    need(pay == lut_payout, "payoutMultiplier != lookup table")
    need(types[-1] == "finalWin" and events[-1]["amount"] == pay, "finalWin != payoutMultiplier")
    need(0 <= pay <= CAP, "payout above the wincap")
    need(pay == 0 or pay >= 100, "win under the bet")
    need(pay % 100 == 0, "payout not a whole bet multiple")
    totals = [e["amount"] for e in events if e["type"] == "setTotalWin"]
    need(totals and totals[-1] == pay and totals == sorted(totals), "setTotalWin does not reconcile")
    n_feat = ("freeSpinTrigger" in types) + ("holdStart" in types) + ("canisterCollect" in types)
    need(n_feat <= 1, "two features in one round")
    need(types.count("holdStart") <= 1 and types.count("canisterCollect") <= 1 and types.count("holdEnd") == types.count("holdStart"), "feature repeated")
    need(types.count("premiereUpgrade") <= 1, "two Premiere upgrades")
    if "wincap" in types:
        need(pay == CAP, "wincap event without the max win")
    for n, t in enumerate(types):
        if t == "premiereUpgrade":
            need(types[n - 1] == "freeSpinRetrigger", "premiereUpgrade not after a retrigger")
            need(mode != "super", "upgrade in the Premiere buy")
            stats["premiere upgrades"] += 1
        if t in ("doubleFeature", "projectionist"):
            need("holdStart" in types[:n] and "holdEnd" in types[n:], f"{t} outside Silver Reels")
    if "stickyWilds" in types:
        need(mode == "super" or types.index("stickyWilds") > types.index("premiereUpgrade"), "stickyWilds outside the Premiere")

    if mode == "reels":
        end, amount = check_hold(events, 0, None, 0, stats)
        check_tail(types[end:], "reels")
        need(amount == pay, "reels amount != payout")
        return

    need(types[0] == "reveal" and events[0]["gameType"] == "basegame", "first event must be the base reveal")
    cells = visible(events[0]["board"])
    names = {c: s["name"] for c, s in cells.items()}
    canisters = {c: s["prize"] for c, s in cells.items() if s["name"] == "C"}
    for col in events[0]["board"]:
        for s in col:
            if s["name"] == "C":
                need(s.get("prize") in CASH | set(PRIZES.values()), f"canister prize {s.get('prize')}")
    n_scat = sum(1 for s in names.values() if s == "S")
    i = 1
    if types[i] == "pieGag":
        pos = [(p["reel"], p["row"]) for p in events[i]["positions"]]
        need(1 <= len(pos) <= 3 and len(set(pos)) == len(pos), "pie count")
        for p in pos:
            need(names[p] not in ("S", "W", "C"), "pie on a special symbol")
            names[p] = "W"
        _, covered = line_wins(names)
        need(set(pos) <= covered, "a pie is not part of a winning line")
        stats["pie gags"] += 1
        i += 1
    need("pieGag" not in types[i:], "pieGag not right after the base reveal")
    line_win, _ = line_wins(names)
    if line_win:
        need(types[i] == "winInfo" and events[i]["totalWin"] == line_win, "base line wins != winInfo")
        need(types[i + 1] == "setWin" and events[i + 1]["amount"] == line_win, "base setWin")
        i += 2
    need(types[i] == "setTotalWin" and events[i]["amount"] == line_win, "base setTotalWin")
    i += 1

    is_fs = n_scat >= 3
    is_hold = len(canisters) >= CFG.hold_trigger and not is_fs
    is_collect = 1 <= len(canisters) < CFG.hold_trigger and 1 <= n_scat < 3
    need(not (is_fs and canisters), "free spins trigger board shows a canister")
    need(("freeSpinTrigger" in types) == is_fs, "free spins trigger mismatch")
    need(("holdStart" in types) == is_hold, "Silver Reels trigger mismatch")
    need(("canisterCollect" in types) == is_collect, "collect mismatch")

    if is_collect:
        ev = events[i]
        need(ev["type"] == "canisterCollect", "canisterCollect expected")
        need(sorted((c["reel"], c["row"]) for c in ev["coins"]) == sorted(canisters), "collect coins != board")
        for c in ev["coins"]:
            need(c["value"] == canisters[(c["reel"], c["row"])], "collect value")
            kind = next((k for k, v in PRIZES.items() if v == c["value"]), "coin")
            need(c["kind"] == kind, "collect kind")
        need(sorted((p["reel"], p["row"]) for p in ev["scatters"]) == sorted(c for c, s in names.items() if s == "S"), "collect scatters")
        need(ev["amount"] == 100 * sum(canisters.values()), "collect amount")
        check_tail(types[i + 1 :], "collect")
        need(pay == line_win + ev["amount"], "collect payout")
        stats["collects"] += 1
    elif is_hold:
        end, amount = check_hold(events, i, canisters, line_win, stats)
        check_tail(types[end:], "hold")
        need(pay == line_win + amount, "hold payout")
    elif is_fs:
        need(types[i] == "freeSpinTrigger", "freeSpinTrigger expected")
        need(types[-2] == "freeSpinEnd" or "freeSpinEnd" in types, "freeSpinEnd missing")
        stats["free spins"] += 1
    else:
        need(types[i:] == ["finalWin"], f"plain round tail {types[i:]}")
        need(pay == line_win, "plain round payout")
    if mode in ("bonus", "super"):
        need(is_fs, "buy without free spins")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    lib = GAME / "library"
    if "--lib" in sys.argv:
        lib = Path(sys.argv[sys.argv.index("--lib") + 1])
        args = [a for a in args if a != str(lib)]
    modes = args[0].split(",") if args else [bm.get_name() for bm in CFG.bet_modes]
    failed = False
    for mode in modes:
        lut = {}
        with open(lib / "publish_files" / f"lookUpTable_{mode}_0.csv") as f:
            for sid, _w, pay in csv.reader(f):
                lut[int(sid)] = int(pay)
        stats, errors, n = Counter(), [], 0
        with open(lib / "publish_files" / f"books_{mode}.jsonl.zst", "rb") as fh:
            for line in io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(fh), encoding="utf-8"):
                book = json.loads(line)
                n += 1
                try:
                    need(book["id"] in lut, "book id missing from the lookup table")
                    check_book(mode, book, lut[book["id"]], stats)
                except (Bad, KeyError, IndexError) as exc:
                    if len(errors) < 20:
                        errors.append(f"book {book['id']}: {exc!r}")
        if n != len(lut):
            errors.append(f"{n} books but {len(lut)} lookup rows")
        print(f"[{mode}] {n} books, {len(errors)} error(s); " + ", ".join(f"{k}: {v}" for k, v in sorted(stats.items())))
        for e in errors:
            print("   ", e)
        failed = failed or bool(errors)
    print("BOOKS INVALID" if failed else "All books valid.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
