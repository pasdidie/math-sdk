"""SLAPSTICK-specific book events (v2-v5).

v4 additions (no new event types):
- reveal boards (base / Double Chance / free spins trigger boards) may show
  film canisters {"name": "C", "prize": <bet multiple>}; they pay nothing on lines.
- 4+ canisters on a base board: holdStart/holdRespin/holdEnd follow the base
  reveal's win events in the same book (the board's canisters are the held ones).
- Matinee free spins: the SDK event updateGlobalMult {"globalMult": N} follows a
  reveal with Wilds (+1 per visible Wild, N = new Encore multiplier, starts at 1
  each feature); winInfo meta.globalMult carries it, meta.multiplier = line x global.
"""

PIE_GAG = "pieGag"
STICKY_WILDS = "stickyWilds"


def _client_row(gamestate, row: int) -> int:
    return row + 1 if gamestate.config.include_padding else row


def pie_gag_event(gamestate, positions: list) -> None:
    """Base game random feature: Monsieur Pip throws a cream pie at the screen
    and the splattered cells become Wilds. Sent right after the reveal, before
    any win event, so the client can play the gag then swap the cells."""
    event = {
        "index": len(gamestate.book.events),
        "type": PIE_GAG,
        "positions": [{"reel": p["reel"], "row": _client_row(gamestate, p["row"])} for p in positions],
    }
    gamestate.book.add_event(event)


def sticky_wilds_event(gamestate, new_wilds: list) -> None:
    """Premiere free spins: Wilds that just landed lock in place (with their
    multiplier) for the rest of the feature. Sent after the reveal; all the
    previously locked Wilds are already part of that reveal's board."""
    event = {
        "index": len(gamestate.book.events),
        "type": STICKY_WILDS,
        "newWilds": [
            {"reel": w["reel"], "row": _client_row(gamestate, w["row"]), "multiplier": w["multiplier"]}
            for w in new_wilds
        ],
        "totalSticky": len(gamestate.sticky_wilds),
    }
    gamestate.book.add_event(event)


HOLD_START = "holdStart"
HOLD_RESPIN = "holdRespin"
HOLD_END = "holdEnd"


def _coins(gamestate, coins: list) -> list:
    return [
        {"reel": c["reel"], "row": _client_row(gamestate, c["row"]), "value": c["value"], "kind": c["kind"]}
        for c in coins
    ]


def hold_start_event(gamestate, coins: list, respins: int) -> None:
    """Silver Reels (buy, or natural trigger from 4+ canisters on a base
    board): the film canisters that open the feature lock on the 3x3 screen. value = multiple of the bet; the x2 canister
    (kind "double") also pays its value and doubles the total at the end."""
    gamestate.book.add_event(
        {"index": len(gamestate.book.events), "type": HOLD_START, "coins": _coins(gamestate, coins), "respins": respins}
    )


def hold_respin_event(gamestate, new_coins: list, respins_left: int) -> None:
    """One respin: the canisters that just landed (may be empty) and the
    respins left after it (back to 3 when something landed)."""
    gamestate.book.add_event(
        {
            "index": len(gamestate.book.events),
            "type": HOLD_RESPIN,
            "newCoins": _coins(gamestate, new_coins),
            "respinsLeft": respins_left,
        }
    )


def hold_end_event(gamestate, coin_total: float, full_house: float, doubled: bool, total: float) -> None:
    """Collect: canister sum, full house bonus, x2, total (all x100 like the
    SDK amounts). amount is capped so the round total never exceeds the wincap
    (a natural trigger may already hold line wins)."""
    cap = gamestate.config.wincap
    gamestate.book.add_event(
        {
            "index": len(gamestate.book.events),
            "type": HOLD_END,
            "coinTotal": int(round(min(coin_total, cap) * 100)),
            "fullHouse": int(round(full_house * 100)),
            "doubled": doubled,
            "amount": int(round(min(total, cap) * 100)),
        }
    )


# ---- v5 ---------------------------------------------------------------------
CANISTER_COLLECT = "canisterCollect"
PREMIERE_UPGRADE = "premiereUpgrade"


def canister_collect_event(gamestate, scatters: list, coins: list, amount: float) -> None:
    """Base / Double Chance: 1-2 projector scatters landed next to 1-3 film
    canisters (no feature triggered); the projector collects the canisters.
    Sent after the reveal's line win events (winInfo/setWin/setTotalWin), then
    followed by setWin (lines + collect) and setTotalWin. amount x100."""
    gamestate.book.add_event(
        {
            "index": len(gamestate.book.events),
            "type": CANISTER_COLLECT,
            "scatters": [{"reel": p["reel"], "row": _client_row(gamestate, p["row"])} for p in scatters],
            "coins": [
                {"reel": c["reel"], "row": _client_row(gamestate, c["row"]), "value": c["value"]} for c in coins
            ],
            "amount": int(round(amount * 100)),
        }
    )


def premiere_upgrade_event(gamestate) -> None:
    """Matinee retrigger (3 scatters during the free spins): after the SDK
    freeSpinTrigger (+4), the rest of the feature becomes the Premiere: Wilds
    landing from the next spin stick with x2/x3/x5, the Encore multiplier
    (globalMult) carries on and still grows +1 per newly landed Wild.
    spinsLeft = remaining + added spins."""
    gamestate.book.add_event(
        {
            "index": len(gamestate.book.events),
            "type": PREMIERE_UPGRADE,
            "spinsLeft": gamestate.tot_fs - gamestate.fs,
            "globalMult": int(gamestate.global_multiplier),
        }
    )
