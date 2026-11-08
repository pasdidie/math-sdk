"""Custom GLOWMAW book events."""

BOARD_MULT_INFO = "boardMultiplierInfo"
LURE_COLLECT = "lureCollect"
LURE_APPLY = "lureApply"


def _positions(gamestate, info):
    pad = 1 if gamestate.config.include_padding else 0
    return [{"reel": m["reel"], "row": m["row"] + pad, "multiplier": m["value"]} for m in info]


def _cents(gamestate, x):
    return int(round(min(x, gamestate.config.wincap) * 100))


def board_mult_info_event(gamestate, board_mult, info, base_win, new_win):
    """Base game: orbs on the board are added together and multiply the tumble sequence win."""
    gamestate.book.add_event(
        {
            "index": len(gamestate.book.events),
            "type": BOARD_MULT_INFO,
            "multInfo": {"positions": _positions(gamestate, info)},
            "winInfo": {
                "tumbleWin": _cents(gamestate, base_win),
                "boardMult": int(board_mult),
                "totalWin": _cents(gamestate, new_win),
            },
        }
    )


def lure_collect_event(gamestate, added, info):
    """Free spins: Maw swallows every orb on the board; values join the Lure meter."""
    gamestate.book.add_event(
        {
            "index": len(gamestate.book.events),
            "type": LURE_COLLECT,
            "positions": _positions(gamestate, info),
            "added": int(added),
            "lure": int(gamestate.lure),
        }
    )


def lure_apply_event(gamestate, base_win, new_win):
    """Free spins: the Lure meter multiplies this spin's win."""
    gamestate.book.add_event(
        {
            "index": len(gamestate.book.events),
            "type": LURE_APPLY,
            "lure": int(gamestate.lure),
            "baseWin": _cents(gamestate, base_win),
            "totalWin": _cents(gamestate, new_win),
        }
    )
