import random

from game_executables import GameExecutables
from game_events import pie_gag_event, sticky_wilds_event, hold_start_event, hold_respin_event, hold_end_event
from src.events.events import set_win_event, set_total_event, reveal_event, update_global_mult_event
from src.calculations.statistics import get_random_outcome


class GameStateOverride(GameExecutables):
    """Game-specific extensions of the universal state (v2: pie gag + sticky wilds)."""

    def reset_book(self):
        super().reset_book()
        self.sticky_wilds = []

    def assign_special_sym_function(self):
        self.special_symbol_functions = {
            "W": [self.assign_mult_property],
            "C": [self.assign_prize_value],
        }

    def assign_prize_value(self, symbol) -> None:
        """Film canister (base reels): a cash value in bet multiples."""
        symbol.assign_attribute({"prize": get_random_outcome(self.get_current_distribution_conditions()["coin_values"])})

    # ---- Board drawing (v4: canisters) ---------------------------------------
    def draw_board(self, emit_event: bool = True, trigger_symbol: str = "scatter") -> None:
        """Base boards: a natural Silver Reels board (force_hold) is drawn until
        it shows 4+ canisters and no free spins trigger; every other base board
        (losses, line wins, free spins triggers) is redrawn while it shows 4+
        canisters, so the two features never share a board."""
        if self.gametype != self.config.basegame_type:
            return super().draw_board(emit_event, trigger_symbol)
        trig = min(self.config.freespin_triggers[self.gametype].keys())
        if self.get_current_distribution_conditions().get("force_hold", False):
            while True:
                self.create_board_reelstrips()
                if (
                    self.count_special_symbols("prize") >= self.config.hold_trigger
                    and self.count_special_symbols("scatter") < trig
                ):
                    break
        else:
            while True:
                super().draw_board(emit_event=False, trigger_symbol=trigger_symbol)
                if self.count_special_symbols("prize") < self.config.hold_trigger:
                    break
        if emit_event:
            reveal_event(self)

    def check_hold_condition(self) -> bool:
        return (
            self.gametype == self.config.basegame_type
            and self.count_special_symbols("prize") >= self.config.hold_trigger
            and not self.repeat
        )

    def board_coins(self) -> list:
        """Canisters on the current board, in reel then row order."""
        return [
            {"reel": p["reel"], "row": p["row"], "value": self.board[p["reel"]][p["row"]].get_attribute("prize"), "kind": "coin"}
            for p in sorted(self.special_syms_on_board["prize"], key=lambda p: (p["reel"], p["row"]))
        ]

    # ---- Encore multiplier (Matinee free spins, v4) --------------------------
    def encore_mode(self) -> bool:
        return self.get_current_distribution_conditions().get("encore", False)

    def update_encore(self) -> None:
        """Every Wild on the board adds +1 to the Encore multiplier, which then
        applies to every win of this spin and the rest of the feature."""
        n_wilds = len(self.special_syms_on_board["wild"])
        if n_wilds:
            self.global_multiplier += n_wilds
            update_global_mult_event(self)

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
            if self.board[reel][row].name not in ("S", "W", "C")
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

    # ---- Silver Reels (hold & win buy mode) ---------------------------------
    HOLD_RESPINS = 3

    def hold_mode(self) -> bool:
        """Silver Reels bought: the hold & win feature is the whole round."""
        return self.get_current_distribution_conditions().get("hold_buy", False)

    def run_hold(self, start_coins: list = None) -> None:
        """Film canisters lock on the 3x3 screen; 3 respins, back to 3 each
        time one lands. Each canister pays its value x bet; a rare x2 canister
        doubles the total; filling all 9 cells adds the full house bonus.
        start_coins: the canisters of a natural base trigger (v4); None for
        the buy (random 3-5 starting canisters)."""
        cfg = self.get_current_distribution_conditions()["hold"]
        cap_left = self.config.wincap - self.win_manager.running_bet_win
        self.gametype = self.config.freegame_type
        self.win_manager.reset_spin_win()
        cells = [(r, w) for r in range(self.config.num_reels) for w in range(self.config.num_rows[r])]
        taken = {}

        def new_coin(cell):
            if random.random() < cfg["double_p"] and not any(c["kind"] == "double" for c in taken.values()):
                return {"reel": cell[0], "row": cell[1], "value": get_random_outcome(cfg["values"]), "kind": "double"}
            return {"reel": cell[0], "row": cell[1], "value": get_random_outcome(cfg["values"]), "kind": "coin"}

        start = []
        if start_coins is not None:
            for c in start_coins:
                taken[(c["reel"], c["row"])] = c
                start.append(c)
        else:
            start_n = get_random_outcome(cfg["start"])
            for cell in random.sample(cells, start_n):
                c = new_coin(cell)
                taken[cell] = c
                start.append(c)
        start.sort(key=lambda c: (c["reel"], c["row"]))
        respins = self.HOLD_RESPINS
        hold_start_event(self, start, respins)

        while respins > 0 and len(taken) < len(cells):
            landed = []
            for cell in cells:
                if cell not in taken and random.random() < cfg["land_p"]:
                    c = new_coin(cell)
                    taken[cell] = c
                    landed.append(c)
            respins = self.HOLD_RESPINS if landed else respins - 1
            if len(taken) == len(cells):
                respins = 0
            hold_respin_event(self, landed, respins)

        coin_total = float(sum(c["value"] for c in taken.values()))
        full_house = float(cfg["full_house"]) if len(taken) == len(cells) else 0.0
        doubled = any(c["kind"] == "double" for c in taken.values())
        total = min((coin_total + full_house) * (2 if doubled else 1), cap_left)
        self.record({"kind": len(taken), "symbol": "hold", "gametype": self.gametype})
        if full_house:
            self.record({"kind": 9, "symbol": "fullhouse", "gametype": self.gametype})
        hold_end_event(self, coin_total, full_house, doubled, total)
        self.win_manager.update_spinwin(total)
        self.win_manager.update_gametype_wins(self.gametype)
        # setWin before the wincap check: a capped round still gets its win
        # presentation (set_win_event is skipped once wincap_triggered is set)
        set_win_event(self)
        self.evaluate_wincap()
        set_total_event(self)
        self.gametype = self.config.basegame_type
