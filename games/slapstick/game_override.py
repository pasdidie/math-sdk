import random

from game_executables import GameExecutables
from game_events import pie_gag_event, sticky_wilds_event
from src.calculations.statistics import get_random_outcome


class GameStateOverride(GameExecutables):
    """Game-specific extensions of the universal state (v2: pie gag + sticky wilds)."""

    def reset_book(self):
        super().reset_book()
        self.sticky_wilds = []

    def assign_special_sym_function(self):
        self.special_symbol_functions = {
            "W": [self.assign_mult_property],
        }

    def assign_mult_property(self, symbol) -> dict:
        """Assign multiplier value to Wild symbol in freegame."""
        multiplier_value = 1
        if self.gametype == self.config.freegame_type:
            multiplier_value = get_random_outcome(
                self.get_current_distribution_conditions()["mult_values"][self.gametype]
            )
        symbol.assign_attribute({"multiplier": multiplier_value})

    # ---- Pie gag (base game random feature) ---------------------------------
    def apply_pie_gag(self) -> None:
        """Turn 0-3 random non-scatter cells into Wilds (multiplier 1)."""
        n_cells = get_random_outcome(self.get_current_distribution_conditions()["pie_gag"])
        if n_cells == 0:
            return
        candidates = [
            {"reel": reel, "row": row}
            for reel in range(self.config.num_reels)
            for row in range(self.config.num_rows[reel])
            if self.board[reel][row].name not in ("S", "W")
        ]
        if not candidates:
            return
        positions = random.sample(candidates, min(n_cells, len(candidates)))
        positions.sort(key=lambda p: (p["reel"], p["row"]))
        for p in positions:
            self.board[p["reel"]][p["row"]] = self.create_symbol("W")
        self.get_special_symbols_on_board()
        self.record({"kind": len(positions), "symbol": "pie", "gametype": self.gametype})
        pie_gag_event(self, positions)

    # ---- Sticky wilds (Premiere free spins) ---------------------------------
    def sticky_mode(self) -> bool:
        return self.get_current_distribution_conditions().get("sticky_wilds", False)

    def overlay_sticky_wilds(self) -> None:
        """Put every locked Wild back on the freshly drawn board."""
        for w in self.sticky_wilds:
            sym = self.create_symbol("W")
            sym.assign_attribute({"multiplier": w["multiplier"]})
            self.board[w["reel"]][w["row"]] = sym
        self.get_special_symbols_on_board()

    def lock_new_wilds(self) -> None:
        locked = {(w["reel"], w["row"]) for w in self.sticky_wilds}
        new_wilds = []
        for reel in range(self.config.num_reels):
            for row in range(self.config.num_rows[reel]):
                sym = self.board[reel][row]
                if sym.name == "W" and (reel, row) not in locked:
                    new_wilds.append({"reel": reel, "row": row, "multiplier": sym.get_attribute("multiplier")})
        if new_wilds:
            self.sticky_wilds.extend(new_wilds)
            sticky_wilds_event(self, new_wilds)

    def check_repeat(self):
        super().check_repeat()
        if self.repeat is False:
            win_criteria = self.get_current_betmode_distributions().get_win_criteria()
            if win_criteria is not None and self.final_win != win_criteria:
                self.repeat = True
                return
            if win_criteria is None and self.final_win == 0:
                self.repeat = True
                return
