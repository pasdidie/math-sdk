"""SLAPSTICK-specific book events (v2)."""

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
