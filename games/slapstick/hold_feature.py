"""Silver Reels (hold & win) round logic, v6.

Pure function (only uses the global `random`, like the rest of the SDK) so the
game state, the book validator and the tuning script share the same rules.

Canister kinds:
- "coin"           cash value (bet multiple).
- "mini" / "major" fixed prizes, shown as MINI / MAJOR (values in cfg["prizes"]).
- "doubleFeature"  Double Feature (the v3-v5 x2 canister, reworked): pays its
                   own cash value; when it lands, every other value already in
                   its row is doubled, once. It only lands on a row that
                   already holds a value, so it always doubles something.
- "projectionist"  Projectionist (collector): lands empty and collects the sum
                   of every value on the screen into itself. The collected
                   canisters keep their values. A later Projectionist collects
                   the earlier ones too.

v6 removes the end-of-round x2 (kind "double"): the doubling is now a visible
event at landing time. Order inside one respin: every canister lands, then the
Double Features resolve (reel, then row order), then the Projectionists (same
order).
"""

import random

SPECIAL_KINDS = ("doubleFeature", "projectionist")
HOLD_RESPINS = 3


def _choice(weights: dict):
    keys = list(weights.keys())
    return random.choices(keys, weights=[weights[k] for k in keys])[0]


def kind_of_value(value, prizes: dict) -> str:
    """Base board canisters: a prize value is shown as MINI / MAJOR."""
    for kind, v in prizes.items():
        if v == value:
            return kind
    return "coin"


def _new_canister(cfg: dict, cell: tuple, taken: dict, kinds: dict, row_has_value: bool) -> dict:
    kind = _choice(kinds)
    present = [c["kind"] for c in taken.values()]
    if kind == "projectionist" and present.count("projectionist") >= cfg.get("max_pj", 9):
        kind = "coin"
    elif kind == "doubleFeature" and (not row_has_value or present.count("doubleFeature") >= cfg.get("max_df", 9)):
        kind = "coin"
    if kind in cfg["prizes"]:
        value = cfg["prizes"][kind]
    elif kind == "projectionist":
        value = 0
    else:
        value = _choice(cfg["values"])
    return {"reel": cell[0], "row": cell[1], "value": value, "kind": kind}


def play_hold(cfg: dict, num_reels: int, num_rows: int, start_coins: list = None) -> dict:
    """Play one Silver Reels round.

    start_coins: canisters of a natural base trigger ({"reel","row","value","kind"});
    None for the buy (cfg["start"] random canisters, cfg["start_kinds"]).
    Returns {"start": [...], "respins": [step, ...], "coins": final canisters,
    "coin_total", "full_house", "total" (uncapped)} where a step is
    {"landed": [canisters as they land], "respins_left": n, "actions": [...]},
    an action being {"type": "doubleFeature", "reel", "row", "targets":
    [{"reel","row","from","to"}]} or {"type": "projectionist", "reel", "row",
    "collected": [{"reel","row","value"}], "value"}.
    """
    cells = [(r, w) for r in range(num_reels) for w in range(num_rows)]
    taken = {}
    start = []
    if start_coins is not None:
        for c in start_coins:
            c = dict(c)
            taken[(c["reel"], c["row"])] = c
            start.append(dict(c))
    else:
        for cell in random.sample(cells, _choice(cfg["start"])):
            c = _new_canister(cfg, cell, taken, cfg["start_kinds"], False)
            taken[cell] = c
            start.append(dict(c))
    start.sort(key=lambda c: (c["reel"], c["row"]))

    steps = []
    respins = HOLD_RESPINS
    while respins > 0 and len(taken) < len(cells):
        landed = []
        for cell in cells:
            if cell not in taken and random.random() < cfg["land_p"]:
                # a Double Feature needs a value already held on its row
                row_has_value = any(c["row"] == cell[1] and c["value"] > 0 for c in taken.values())
                c = _new_canister(cfg, cell, taken, cfg["kinds"], row_has_value)
                taken[cell] = c
                landed.append(c)
        respins = HOLD_RESPINS if landed else respins - 1
        if len(taken) == len(cells):
            respins = 0
        step = {"landed": [dict(c) for c in landed], "respins_left": respins, "actions": []}
        for c in landed:
            if c["kind"] == "doubleFeature":
                targets = []
                for t in sorted(taken.values(), key=lambda t: (t["reel"], t["row"])):
                    if t is not c and t["row"] == c["row"] and t["value"] > 0:
                        targets.append({"reel": t["reel"], "row": t["row"], "from": t["value"], "to": t["value"] * 2})
                        t["value"] *= 2
                step["actions"].append({"type": "doubleFeature", "reel": c["reel"], "row": c["row"], "targets": targets})
        for c in landed:
            if c["kind"] == "projectionist":
                collected = [
                    {"reel": t["reel"], "row": t["row"], "value": t["value"]}
                    for t in sorted(taken.values(), key=lambda t: (t["reel"], t["row"]))
                    if t is not c and t["value"] > 0
                ]
                c["value"] = sum(t["value"] for t in collected)
                step["actions"].append(
                    {"type": "projectionist", "reel": c["reel"], "row": c["row"], "collected": collected, "value": c["value"]}
                )
        steps.append(step)

    coins = sorted((dict(c) for c in taken.values()), key=lambda c: (c["reel"], c["row"]))
    coin_total = float(sum(c["value"] for c in coins))
    full_house = float(cfg["full_house"]) if len(coins) == len(cells) else 0.0
    return {
        "start": start,
        "respins": steps,
        "coins": coins,
        "coin_total": coin_total,
        "full_house": full_house,
        "total": coin_total + full_house,
    }
