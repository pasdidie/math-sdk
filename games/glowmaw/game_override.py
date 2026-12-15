from game_executables import GameExecutables
from src.calculations.statistics import get_random_outcome
from src.events.events import fs_trigger_event


class GameStateOverride(GameExecutables):
    def reset_book(self):
        super().reset_book()
        self.tumble_win = 0
        self.lure = 0

    def reset_fs_spin(self):
        super().reset_fs_spin()
        self.lure = self.config.lure_start.get(getattr(self, "betmode", "base"), 0)

    def update_freespin_amount(self, scatter_key: str = "scatter"):
        """ABYSS FEAST plays a fixed short round whatever the scatter count (retriggers stay +5)."""
        fixed = self.config.fs_fixed.get(getattr(self, "betmode", "base"))
        if fixed and self.gametype == self.config.basegame_type:
            self.tot_fs = fixed
            fs_trigger_event(self, basegame_trigger=True, freegame_trigger=False)
            return
        super().update_freespin_amount(scatter_key)

    def assign_special_sym_function(self):
        self.special_symbol_functions = {"M": [self.assign_mult_property]}

    def assign_mult_property(self, symbol):
        value = get_random_outcome(self.get_current_distribution_conditions()["mult_values"][self.gametype])
        symbol.assign_attribute({"multiplier": value})

    def check_game_repeat(self):
        if self.repeat is False:
            win_criteria = self.get_current_betmode_distributions().get_win_criteria()
            if win_criteria is not None and self.final_win != win_criteria:
                self.repeat = True
