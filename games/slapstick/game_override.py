import random
from itertools import combinations

from game_executables import GameExecutables
from game_events import (
    pie_gag_event,
    sticky_wilds_event,
    hold_start_event,
    hold_respin_event,
    hold_end_event,
    double_feature_event,
    projectionist_event,
    canister_collect_event,
    premiere_upgrade_event,
)
from src.events.events import set_win_event, set_total_event, reveal_event, update_global_mult_event
from src.calculations.statistics import get_random_outcome
from hold_feature import play_hold, kind_of_value


class GameStateOverride(GameExecutables):
    """Game-specific extensions of the universal state (v2: pie gag + sticky wilds)."""

    def reset_book(self):
        super().reset_book()
        self.sticky_wilds = []
        self.upgraded = False

    def get_current_distribution_conditions(self) -> dict:
        """v5: once a Matinee retrigger upgraded the feature to the Premiere,
        the free spins use the criteria's "upgrade" conditions (FR1 strip,
        sticky x2/x3/x5 Wilds, Encore kept). Everything else is unchanged."""
        cond = super().get_current_distribution_conditions()
        if getattr(self, "upgraded", False) and self.gametype == self.config.freegame_type and "upgrade" in cond:
            return cond["upgrade"]
        return cond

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
        it shows 4+ canisters and no free spins trigger; a canister collect
        board (force_collect, v5) until it shows 1-2 scatters and 1-3
        canisters. Every other base board is redrawn while it would start one
        of those (4+ canisters, or a scatter next to a canister), and a free
        spins trigger board never shows a canister: one feature per board."""
        if self.gametype != self.config.basegame_type:
            return super().draw_board(emit_event, trigger_symbol)
        trig = min(self.config.freespin_triggers[self.gametype].keys())
        cond = self.get_current_distribution_conditions()
        if cond.get("force_hold", False):
            while True:
                self.create_board_reelstrips()
                if (
                    self.count_special_symbols("prize") >= self.config.hold_trigger
                    and self.count_special_symbols("scatter") < trig
                ):
                    break
        elif cond.get("force_collect", False):
            while True:
                self.create_board_reelstrips()
                if 1 <= self.count_special_symbols("prize") < self.config.hold_trigger and (
                    1 <= self.count_special_symbols("scatter") < trig
                ):
                    break
        else:
            while True:
                super().draw_board(emit_event=False, trigger_symbol=trigger_symbol)
                n_coins = self.count_special_symbols("prize")
                if n_coins == 0 or (n_coins < self.config.hold_trigger and self.count_special_symbols("scatter") == 0):
                    break
        if emit_event:
            reveal_event(self)

    def check_hold_condition(self) -> bool:
        return (
            self.gametype == self.config.basegame_type
            and self.count_special_symbols("prize") >= self.config.hold_trigger
            and not self.repeat
        )

    def check_collect_condition(self) -> bool:
        return (
            self.gametype == self.config.basegame_type
            and 1 <= self.count_special_symbols("prize") < self.config.hold_trigger
            and 1 <= self.count_special_symbols("scatter") < min(self.config.freespin_triggers[self.gametype].keys())
        )

    def run_canister_collect(self) -> None:
        """v5: the projector(s) on the board collect the 1-3 canisters, which
        pay their values (bet multiples) on top of the line wins."""
        coins = self.board_coins()
        amount = float(sum(c["value"] for c in coins))
        scatters = sorted(self.special_syms_on_board["scatter"], key=lambda p: (p["reel"], p["row"]))
        self.win_manager.update_spinwin(amount)
        size = "small" if self.win_manager.spin_win <= 5 else "big"
        self.record({"kind": len(coins), "symbol": "collect", "size": size, "gametype": self.gametype})
        canister_collect_event(self, scatters, coins, amount)
        set_win_event(self)
        set_total_event(self)

    def board_coins(self) -> list:
        """Canisters on the current board, in reel then row order."""
        return [
            {
                "reel": p["reel"],
                "row": p["row"],
                "value": self.board[p["reel"]][p["row"]].get_attribute("prize"),
                # v6: a canister showing a fixed prize value is a MINI / MAJOR
                "kind": kind_of_value(self.board[p["reel"]][p["row"]].get_attribute("prize"), self.config.hold_prizes),
            }
            for p in sorted(self.special_syms_on_board["prize"], key=lambda p: (p["reel"], p["row"]))
        ]

    # ---- Encore multiplier (Matinee free spins, v4) --------------------------
    def encore_mode(self) -> bool:
        return self.get_current_distribution_conditions().get("encore", False)

    def update_encore(self, n_wilds: int = None) -> None:
        """Every Wild that lands adds +1 to the Encore multiplier, which then
        applies to every win of this spin and the rest of the feature.
        n_wilds: Wilds that just landed (after a Premiere upgrade the sticky
        ones already counted); default = every Wild on the board."""
        if n_wilds is None:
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
    def pie_options(self, n_cells: int) -> list:
        """Every set of n_cells non-special cells such that, once they are
        Wilds, each of them sits on at least one winning line (v6: a pie is
        never wasted and the gag always pays)."""
        names = [[self.board[r][w].name for w in range(self.config.num_rows[r])] for r in range(self.config.num_reels)]
        candidates = [
            (r, w)
            for r in range(self.config.num_reels)
            for w in range(self.config.num_rows[r])
            if names[r][w] not in ("S", "W", "C")
        ]
        lines = list(self.config.paylines.values())
        options = []
        for cells in combinations(candidates, n_cells):
            pied = set(cells)
            covered = set()
            for line in lines:
                syms = ["W" if (r, w) in pied else names[r][w] for r, w in enumerate(line)]
                base = {x for x in syms if x != "W"}
                if len(base) <= 1 and not base & {"S", "C"}:
                    covered.update((r, w) for r, w in enumerate(line))
            if pied <= covered:
                options.append(cells)
        return options

    def apply_pie_gag(self) -> None:
        """Turn 1-3 non-special cells into Wilds (multiplier 1). v6: only
        thrown where every pie lands in a winning line (fewer pies are tried
        when the drawn count has no such placement, none if nothing works)."""
        n_cells = get_random_outcome(self.get_current_distribution_conditions()["pie_gag"])
        options = []
        while n_cells > 0:
            options = self.pie_options(n_cells)
            if options:
                break
            n_cells -= 1
        if not options:
            return
        positions = [{"reel": r, "row": w} for r, w in sorted(random.choice(options))]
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

    def upgrade_to_premiere(self) -> None:
        """v5: a retrigger inside the Matinee upgrades the rest of the feature
        (remaining + added spins) to the Premiere: FR1 strip, Wilds landing
        from the next spin stick with x2/x3/x5, the Encore multiplier carries on."""
        self.upgraded = True
        self.record({"kind": 1, "symbol": "upgrade", "gametype": self.gametype})
        premiere_upgrade_event(self)

    def lock_new_wilds(self) -> list:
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
        return new_wilds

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
            cond = self.get_current_distribution_conditions()
            min_win, max_win = cond.get("min_win"), cond.get("max_win")
            if (min_win is not None and self.final_win < min_win) or (max_win is not None and self.final_win > max_win):
                self.repeat = True
                return

    # ---- Silver Reels (hold & win buy mode) ---------------------------------
    HOLD_RESPINS = 3

    def hold_mode(self) -> bool:
        """Silver Reels bought: the hold & win feature is the whole round."""
        return self.get_current_distribution_conditions().get("hold_buy", False)

    def run_hold(self, start_coins: list = None) -> None:
        """Film canisters lock on the 3x3 screen; 3 respins, back to 3 each
        time one lands. Each canister pays its value x bet; filling all 9
        cells adds the full house bonus. v6 (rules in hold_feature.py): MINI /
        MAJOR fixed prizes, the Double Feature doubles the values of its row
        when it lands, the Projectionist collects every value on the screen.
        start_coins: the canisters of a natural base trigger (v4); None for
        the buy (random 3-5 starting canisters)."""
        cfg = self.get_current_distribution_conditions()["hold"]
        cap_left = self.config.wincap - self.win_manager.running_bet_win
        self.gametype = self.config.freegame_type
        self.win_manager.reset_spin_win()
        res = play_hold(cfg, self.config.num_reels, self.config.num_rows[0], start_coins)
        hold_start_event(self, res["start"], self.HOLD_RESPINS)
        for step in res["respins"]:
            hold_respin_event(self, step["landed"], step["respins_left"])
            for action in step["actions"]:
                if action["type"] == "doubleFeature":
                    double_feature_event(self, action)
                else:
                    projectionist_event(self, action)

        total = min(res["total"], cap_left)
        kinds = [c["kind"] for c in res["coins"]]
        self.record({"kind": len(kinds), "symbol": "hold", "gametype": self.gametype})
        for kind in ("mini", "major", "doubleFeature", "projectionist"):
            if kind in kinds:
                self.record({"kind": kinds.count(kind), "symbol": kind, "gametype": self.gametype})
        if res["full_house"]:
            self.record({"kind": 9, "symbol": "fullhouse", "gametype": self.gametype})
        hold_end_event(self, res["coins"], res["coin_total"], res["full_house"], total)
        self.win_manager.update_spinwin(total)
        self.win_manager.update_gametype_wins(self.gametype)
        # setWin before the wincap check: a capped round still gets its win
        # presentation (set_win_event is skipped once wincap_triggered is set)
        set_win_event(self)
        self.evaluate_wincap()
        set_total_event(self)
        self.gametype = self.config.basegame_type
